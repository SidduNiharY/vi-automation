"""Production orchestration worker entrypoint (`python -m vi_automation.worker.main`)."""

from __future__ import annotations

import logging
import os
import signal
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from vi_automation.db.models import Episode, EpisodeStageCheckpoint, GenerationJob
from vi_automation.db.session import build_database_url_from_env, create_sync_engine
from vi_automation.security.disk_guard import check_disk_space
from vi_automation.security.gpu_arbiter import (
    DEFAULT_BLACKOUT_WINDOWS,
    DEFAULT_TIMEZONE,
    is_in_blackout_window,
)
from vi_automation.settings import get_settings
from vi_automation.worker.pipeline_runner import LivePipelineStageRunner, generate_episode_id

logging.basicConfig(
    level=os.environ.get("VI_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [vi-worker] %(message)s",
)
logger = logging.getLogger("vi_automation.worker")

PIPELINE_STAGES: tuple[str, ...] = (
    "script_compile",
    "voice_align",
    "art_depth",
    "blender_3d",
    "music",
    "render_60fps",
    "qa_vlm",
)
RESUME_CINEMA_STAGES: tuple[str, ...] = (
    "art_depth",
    "blender_3d",
    "music",
    "render_60fps",
    "qa_vlm",
)

StageRunner = Callable[[GenerationJob, str], dict[str, Any]]


def _utcnow(now: datetime | None = None) -> datetime:
    current = now if now is not None else datetime.now(tz=UTC)
    if current.tzinfo is None:
        return current.replace(tzinfo=UTC)
    return current


def claim_next_generation_job(
    session: Session,
    *,
    now: datetime | None = None,
) -> GenerationJob | None:
    """Atomically claim the oldest queued GenerationJob (`SKIP LOCKED` on PostgreSQL)."""
    current = _utcnow(now)
    stmt = (
        select(GenerationJob)
        .where(GenerationJob.status == "queued")
        .order_by(GenerationJob.created_at.asc(), GenerationJob.id.asc())
        .limit(1)
    )
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    job = session.scalars(stmt).first()
    if job is None:
        return None

    recipe = job.recipe_json or {}
    mode = str(recipe.get("mode", "generate"))
    resuming_cinema = bool(recipe.get("cinema_approved", False)) and (
        job.current_stage == "render_cinema"
    )
    job.status = "running"
    job.started_at = current
    if mode == "preview_hooks":
        job.current_stage = "hook_preview"
    elif resuming_cinema:
        job.current_stage = RESUME_CINEMA_STAGES[0]
    else:
        job.current_stage = PIPELINE_STAGES[0]
    job.error_detail = None
    session.flush()
    session.commit()
    return job


def _upsert_stage_checkpoint(
    session: Session,
    *,
    episode_id: str | None,
    stage: str,
    status: str,
    payload: dict[str, Any] | None = None,
    error_detail: str | None = None,
    now: datetime | None = None,
) -> EpisodeStageCheckpoint | None:
    """Persist an atomic EpisodeStageCheckpoint if the referenced Episode row exists."""
    if not episode_id:
        return None
    exists = session.scalar(select(Episode.id).where(Episode.episode_id == episode_id))
    if exists is None:
        return None

    current = _utcnow(now)
    checkpoint = session.scalars(
        select(EpisodeStageCheckpoint).where(
            EpisodeStageCheckpoint.episode_id == episode_id,
            EpisodeStageCheckpoint.stage == stage,
        )
    ).first()
    if checkpoint is None:
        checkpoint = EpisodeStageCheckpoint(
            episode_id=episode_id,
            stage=stage,
            status=status,
            payload_json=dict(payload or {}),
            error_detail=error_detail,
            started_at=current,
            completed_at=current if status in {"completed", "failed"} else None,
        )
        session.add(checkpoint)
    else:
        checkpoint.status = status
        if payload is not None:
            checkpoint.payload_json = dict(payload)
        checkpoint.error_detail = error_detail
        if status in {"completed", "failed"}:
            checkpoint.completed_at = current
    session.flush()
    return checkpoint


def process_generation_job(
    session: Session,
    job: GenerationJob,
    *,
    stage_runner: StageRunner | None = None,
    timezone: str = DEFAULT_TIMEZONE,
    blackout_windows: tuple[tuple[str, str], ...] = DEFAULT_BLACKOUT_WINDOWS,
    now: datetime | None = None,
) -> GenerationJob:
    """Advance a claimed GenerationJob through hook-pick or full production stages.

    Respects VSEC-40 GPU blackout windows (re-queues cleanly without losing state) and
    persists atomic EpisodeStageCheckpoint rows whenever `job.episode_id` exists in DB.
    """
    current = _utcnow(now)
    recipe = job.recipe_json or {}
    mode = str(recipe.get("mode", "generate"))
    needs_gpu = bool(recipe.get("requires_gpu", False))

    if needs_gpu and is_in_blackout_window(
        current,
        timezone=timezone,
        blackout_windows=blackout_windows,
    ):
        job.status = "queued"
        job.current_stage = "awaiting_gpu_window"
        job.error_detail = f"Deferred for VSEC-40 blackout window ({timezone})"
        session.flush()
        session.commit()
        return job

    def _run_stage(stage: str) -> dict[str, Any]:
        if stage_runner is not None:
            return stage_runner(job, stage)
        return {"stage": stage, "status": "ok"}

    try:
        if mode == "preview_hooks" and job.selected_hook_idx is None:
            job.current_stage = "hook_preview"
            session.flush()
            result = _run_stage("hook_preview")
            candidates = result.get("hook_candidates") or list(job.hook_candidates_json or [])
            job.hook_candidates_json = candidates
            job.status = "awaiting_hook_pick"
            job.current_stage = "hook_pick"
            job.error_detail = None
            session.flush()
            session.commit()
            return job

        if not job.episode_id:
            job.episode_id = generate_episode_id(now=current)
            session.flush()
            session.commit()

        stages_to_run = (
            RESUME_CINEMA_STAGES
            if bool(recipe.get("cinema_approved", False))
            and job.current_stage in {"render_cinema", RESUME_CINEMA_STAGES[0]}
            else PIPELINE_STAGES
        )

        for stage in stages_to_run:
            job.current_stage = stage
            _upsert_stage_checkpoint(
                session,
                episode_id=job.episode_id,
                stage=stage,
                status="running",
                now=current,
            )
            session.flush()
            stage_out = _run_stage(stage)
            _upsert_stage_checkpoint(
                session,
                episode_id=job.episode_id,
                stage=stage,
                status="completed",
                payload=stage_out,
                now=current,
            )
            session.commit()

            # Mode A (`preview_first`): pause cleanly after Stage 2 for storyboard + voice review
            if stage == "voice_align" and bool(stage_out.get("pause_for_cinema_approval", False)):
                job.status = "awaiting_cinema_approval"
                job.current_stage = "storyboard_preview"
                job.error_detail = None
                session.flush()
                session.commit()
                return job

        job.status = "review_ready"
        job.current_stage = "review_ready"
        job.error_detail = None
        job.completed_at = current
        session.flush()
        session.commit()
        return job

    except Exception as exc:
        logger.exception("GenerationJob %s failed at stage %s", job.job_id, job.current_stage)
        _upsert_stage_checkpoint(
            session,
            episode_id=job.episode_id,
            stage=job.current_stage or "unknown",
            status="failed",
            error_detail=str(exc),
            now=current,
        )
        job.status = "failed"
        job.error_detail = str(exc)
        job.completed_at = current
        session.flush()
        session.commit()
        return job


def main() -> int:
    stop = False

    def _handle_signal(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    settings = get_settings()
    db_url = build_database_url_from_env()
    engine = create_sync_engine(db_url) if db_url else None
    session_factory = sessionmaker(bind=engine, expire_on_commit=False) if engine else None
    if engine is not None:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info("Connected to PostgreSQL as %s", os.environ.get("VI_DB_USER", "vi_app"))

    disk = check_disk_space(Path("/data") if Path("/data").exists() else Path("."))
    logger.info(
        "vi-worker ready (allow_cloud_ai=%s, hf_offline=%s, free_disk_gb=%.1f)",
        settings.allow_cloud_ai,
        os.environ.get("HF_HUB_OFFLINE", "1"),
        disk.free_gb,
    )

    poll_seconds = max(2, int(os.environ.get("VI_WORKER_POLL_SECONDS", "5")))
    try:
        while not stop:
            processed = False
            if session_factory is not None:
                with session_factory() as session:
                    job = claim_next_generation_job(session)
                    if job is not None:
                        processed = True
                        logger.info("Claimed job %s (%s)", job.job_id, job.current_stage)
                        live_runner = LivePipelineStageRunner(
                            session=session,
                            timezone=settings.timezone,
                            blackout_windows=settings.gpu_blackout_windows,
                        )
                        finished = process_generation_job(
                            session,
                            job,
                            stage_runner=live_runner,
                            timezone=settings.timezone,
                            blackout_windows=settings.gpu_blackout_windows,
                        )
                        logger.info(
                            "Job %s -> status=%s stage=%s episode_id=%s",
                            finished.job_id,
                            finished.status,
                            finished.current_stage,
                            finished.episode_id,
                        )
            if not processed:
                for _ in range(poll_seconds):
                    if stop:
                        break
                    time.sleep(1)
    finally:
        if engine is not None:
            engine.dispose()
        logger.info("vi-worker stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
