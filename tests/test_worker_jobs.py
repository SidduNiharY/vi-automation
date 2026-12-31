"""Unit tests for vi-worker Postgres GenerationJob consumer (U20)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from vi_automation.db.models import Base, Episode, EpisodeStageCheckpoint, GenerationJob
from vi_automation.worker.main import (
    PIPELINE_STAGES,
    claim_next_generation_job,
    process_generation_job,
)


def _make_session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    return factory()


def test_claim_and_process_preview_hooks_job() -> None:
    session = _make_session()
    job = GenerationJob(
        job_id="job-hook-1",
        channel_profile_id="tech_ai_explainers",
        source_kind="cluster",
        concept_title="Zero-Trust Agent Sandboxes",
        concept_payload_json={"topic": "sandboxes"},
        recipe_json={"mode": "preview_hooks"},
        status="queued",
        current_stage="queued",
        hook_candidates_json=[],
        owner_overrides_json={},
        created_by="owner",
    )
    session.add(job)
    session.commit()

    claimed = claim_next_generation_job(session)
    assert claimed is not None
    assert claimed.job_id == "job-hook-1"
    assert claimed.status == "running"
    assert claimed.current_stage == "hook_preview"

    # Second claim sees empty queue
    assert claim_next_generation_job(session) is None

    def _runner(_job: GenerationJob, stage: str) -> dict[str, object]:
        assert stage == "hook_preview"
        return {"hook_candidates": [{"idx": 0, "text": "Your agent just leaked a key."}]}

    updated = process_generation_job(session, claimed, stage_runner=_runner)
    assert updated.status == "awaiting_hook_pick"
    assert updated.current_stage == "hook_pick"
    assert len(updated.hook_candidates_json) == 1


def test_process_full_job_records_stage_checkpoints_and_reaches_review_ready() -> None:
    session = _make_session()
    ep = Episode(
        episode_id="ep-worker-001",
        channel_profile_id="tech_ai_explainers",
        title="Worker Test Episode",
        narrative_archetype="explainer_reveal",
        hook_archetype="contrarian_question",
        status="draft",
    )
    job = GenerationJob(
        job_id="job-gen-1",
        episode_id="ep-worker-001",
        channel_profile_id="tech_ai_explainers",
        source_kind="custom_prompt",
        concept_title="Worker Test Episode",
        concept_payload_json={},
        recipe_json={"mode": "generate", "requires_gpu": False},
        status="queued",
        current_stage="queued",
        hook_candidates_json=[],
        selected_hook_idx=0,
        owner_overrides_json={},
        created_by="owner",
    )
    session.add_all([ep, job])
    session.commit()

    seen_stages: list[str] = []

    def _runner(_job: GenerationJob, stage: str) -> dict[str, object]:
        seen_stages.append(stage)
        return {"ok": True, "stage": stage}

    claimed = claim_next_generation_job(session)
    assert claimed is not None
    finished = process_generation_job(session, claimed, stage_runner=_runner)

    assert finished.status == "review_ready"
    assert finished.current_stage == "review_ready"
    assert finished.completed_at is not None
    assert tuple(seen_stages) == PIPELINE_STAGES

    checkpoints = list(
        session.scalars(
            select(EpisodeStageCheckpoint).where(
                EpisodeStageCheckpoint.episode_id == "ep-worker-001"
            )
        ).all()
    )
    assert {c.stage for c in checkpoints} == set(PIPELINE_STAGES)
    assert all(c.status == "completed" for c in checkpoints)


def test_process_job_defers_during_vsec40_blackout_and_handles_failure() -> None:
    session = _make_session()
    # 20:30 UTC == 02:00 IST (inside 01:00-05:00 IST TechRadarBrain blackout)
    blackout_utc = datetime(2026, 12, 31, 20, 30, tzinfo=UTC)

    gpu_job = GenerationJob(
        job_id="job-gpu-blackout",
        channel_profile_id="tech_ai_explainers",
        source_kind="cluster",
        concept_title="GPU Deferred Job",
        concept_payload_json={},
        recipe_json={"mode": "generate", "requires_gpu": True},
        status="queued",
        current_stage="queued",
        hook_candidates_json=[],
        owner_overrides_json={},
        created_by="owner",
    )
    session.add(gpu_job)
    session.commit()

    claimed = claim_next_generation_job(session, now=blackout_utc)
    assert claimed is not None
    deferred = process_generation_job(session, claimed, now=blackout_utc)
    assert deferred.status == "queued"
    assert deferred.current_stage == "awaiting_gpu_window"
    assert deferred.error_detail is not None
    assert "VSEC-40" in deferred.error_detail

    # Failure marks job failed with error detail
    def _boom(_job: GenerationJob, _stage: str) -> dict[str, object]:
        raise RuntimeError("synthetic stage failure")

    safe_utc = datetime(2026, 12, 31, 0, 0, tzinfo=UTC)  # 05:30 IST (primary render window)
    reclaimed = claim_next_generation_job(session, now=safe_utc)
    assert reclaimed is not None
    failed = process_generation_job(session, reclaimed, stage_runner=_boom, now=safe_utc)
    assert failed.status == "failed"
    assert "synthetic stage failure" in (failed.error_detail or "")
