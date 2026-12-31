"""End-to-end tests for Phase 11C live pipeline runner, offline voice_worker & render handoff."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from vi_automation.db.models import Base, Episode, EpisodeStageCheckpoint, GenerationJob
from vi_automation.media.voice_worker import process_voice_request
from vi_automation.media.voice_worker import scan_once as voice_scan_once
from vi_automation.worker.main import (
    PIPELINE_STAGES,
    claim_next_generation_job,
    process_generation_job,
)
from vi_automation.worker.pipeline_runner import LivePipelineStageRunner, generate_episode_id


def _make_session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    return factory()


class _FakeKokoro:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def create(self, text: str, *, voice: str, speed: float, lang: str) -> tuple[list[float], int]:
        self.calls.append((voice, text))
        # Emit 0.15s of simple audio @ 24 kHz
        return [0.05 if i % 2 == 0 else -0.05 for i in range(3600)], 24000


def test_voice_worker_synthesizes_multi_speaker_kokoro_and_fallback(tmp_path: Path) -> None:
    bundles_dir = tmp_path / "bundles"
    voice_out_dir = tmp_path / "voice-out"
    ep_id = "ep-20261231-aabbccdd"
    ep_bundle = bundles_dir / ep_id
    ep_bundle.mkdir(parents=True)

    req_path = ep_bundle / "voice_request.json"
    req_path.write_text(
        json.dumps(
            {
                "episode_id": ep_id,
                "pause_ms": 180,
                "beats": [
                    {
                        "beat_id": "b01",
                        "speaker_id": "narrator",
                        "narration": "Zero trust sandboxes block silent egress.",
                        "duration_hint_s": 1.5,
                    },
                    {
                        "beat_id": "b02",
                        "speaker_id": "challenger",
                        "narration": "Wait — does that slow down rendering?",
                        "duration_hint_s": 1.4,
                    },
                    {
                        "beat_id": "b03",
                        "speaker_id": "quote",
                        "narration": "Measured overhead is under two milliseconds.",
                        "duration_hint_s": 1.5,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    fake_kokoro = _FakeKokoro()
    res = process_voice_request(
        req_path,
        voice_out_dir=voice_out_dir,
        models_dir=tmp_path / "models",
        kokoro_engine=fake_kokoro,
    )
    assert res["status"] == "ok"
    assert res["engine"] == "kokoro-onnx"
    assert res["license_code"] == "Apache-2.0"
    assert res["beat_count"] == 3
    assert [voice for voice, _ in fake_kokoro.calls] == ["am_michael", "af_heart", "bm_george"]

    ep_out = voice_out_dir / ep_id
    assert (ep_out / "narration.wav").exists()
    assert (ep_out / "beats_timing.json").exists()
    assert (ep_out / "voice_result.json").exists()

    timings = json.loads((ep_out / "beats_timing.json").read_text(encoding="utf-8"))
    assert len(timings["beats"]) == 3
    assert timings["beats"][1]["start_sec"] > timings["beats"][0]["end_sec"]

    # Second scan_once skips already-completed episode
    assert voice_scan_once(bundles_dir=bundles_dir, voice_out_dir=voice_out_dir) == []


def test_live_pipeline_runner_end_to_end_with_ollama_voice_renderer_and_postgres(
    tmp_path: Path,
) -> None:
    session = _make_session()
    bundles_dir = tmp_path / "render-bundles"
    voice_out_dir = tmp_path / "voice-out"
    render_out_dir = tmp_path / "render-out"
    review_out_dir = tmp_path / "review-out"
    asset_cache_dir = tmp_path / "asset-cache"
    approved_exports_dir = tmp_path / "approved-exports"
    approved_exports_dir.mkdir(parents=True)

    job = GenerationJob(
        job_id="job-live-e2e-1",
        channel_profile_id="tech_ai_explainers",
        source_kind="custom_prompt",
        concept_title="How Local 60fps Video Pipelines Work",
        concept_payload_json={"notes": "Ollama + Kokoro + air-gapped Chromium"},
        recipe_json={"mode": "generate", "target_format": "youtube_short", "requires_gpu": False},
        status="queued",
        current_stage="queued",
        hook_candidates_json=[
            {
                "idx": 0,
                "archetype": "contrarian_stat",
                "text": "You do not need cloud GPUs to render crisp 60fps videos.",
            },
            {
                "idx": 1,
                "archetype": "mystery_reveal",
                "text": "Six gigabytes of VRAM can run an entire AI video studio.",
            },
        ],
        selected_hook_idx=1,
        owner_overrides_json={},
        created_by="owner",
    )
    session.add(job)
    session.commit()

    # Fake Ollama transport returning valid 6-beat script JSON + VLM score JSON
    ollama_calls: list[dict[str, Any]] = []

    def _mock_ollama_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "qwen3.5:9b"}, {"name": "gemma4:e4b"}]}
            )
        body = json.loads(request.content.decode("utf-8"))
        ollama_calls.append(body)
        if body["model"].startswith("qwen3.5"):
            beats_payload = {
                "beats": [
                    {
                        "beat_id": f"beat-{i:02d}",
                        "act": (
                            "hook"
                            if i == 1
                            else "mystery"
                            if i <= 3
                            else "escalation"
                            if i <= 8
                            else "climax"
                            if i <= 11
                            else "twist_loop"
                        ),
                        "speaker_id": "challenger" if i in {3, 6, 9} else "narrator",
                        "emotion": "intense",
                        "narration": (
                            f"Therefore stage {i} triggers a hard causal shift in the pipeline."
                        ),
                        "on_screen_caption": f"STAGE {i} SHIFT",
                        "visual_engine": "blender_3d" if i % 2 == 1 else "depth_25d",
                        "scene_3d": {
                            "stage": "tech_macro",
                            "primary_prop": "gpu_cluster",
                            "action": f"reveal stage {i}",
                            "camera_rail": "dolly_push_in" if i % 2 == 1 else "orbit_arc",
                            "accent_color": "#38bdf8",
                            "cutaway": True,
                        },
                        "illustration_prompt": f"Cinema macro 3D render of stage {i}, zero text.",
                        "sfx_cue": "hook_riser" if i == 1 else "whoosh_fast",
                        "music_state": "silence_drop" if i == 10 else "pulse",
                        "target_duration_sec": 2.8,
                    }
                    for i in range(1, 13)
                ]
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(beats_payload)}})
        return httpx.Response(
            200,
            json={"message": {"content": json.dumps({"score": 9.1, "summary": "Sharp contrast."})}},
        )

    fake_http = httpx.Client(transport=httpx.MockTransport(_mock_ollama_handler))

    # Background thread simulating `vi-voice` and `vi-renderer` file handoffs
    stop_flag = threading.Event()
    fake_kokoro = _FakeKokoro()
    fake_master_bytes = b"\x00\x00\x00\x20ftypisomFAKE_60FPS_MASTER_MP4"
    fake_proxy_bytes = b"\x00\x00\x00\x20ftypisomFAKE_720P_PROXY_MP4"

    def _daemon_sim() -> None:
        while not stop_flag.is_set():
            voice_scan_once(
                bundles_dir=bundles_dir,
                voice_out_dir=voice_out_dir,
                models_dir=tmp_path / "models",
                kokoro_engine=fake_kokoro,
            )
            if bundles_dir.exists():
                for rj in bundles_dir.glob("*/render_job.json"):
                    ep_id = rj.parent.name
                    out_ep = render_out_dir / ep_id
                    res_path = out_ep / "render_result.json"
                    if res_path.exists():
                        continue
                    spec = json.loads(rj.read_text(encoding="utf-8"))
                    prefix = spec["variant_prefix"]
                    out_ep.mkdir(parents=True, exist_ok=True)
                    (out_ep / f"{prefix}_master.mp4").write_bytes(fake_master_bytes)
                    (out_ep / f"{prefix}_proxy.mp4").write_bytes(fake_proxy_bytes)
                    (out_ep / "review-beats.jpg").write_bytes(b"\xff\xd8\xff\xe0FAKE_BEATS_JPG")
                    (out_ep / "review-phone.jpg").write_bytes(b"\xff\xd8\xff\xe0FAKE_PHONE_JPG")
                    res_path.write_text(
                        json.dumps(
                            {
                                "status": "ok",
                                "episode_id": ep_id,
                                "variant_prefix": prefix,
                                "fps": 60,
                                "duration_sec": 18.0,
                                "master_sha256": hashlib.sha256(fake_master_bytes).hexdigest(),
                                "proxy_sha256": hashlib.sha256(fake_proxy_bytes).hexdigest(),
                            }
                        ),
                        encoding="utf-8",
                    )
            time.sleep(0.05)

    sim_thread = threading.Thread(target=_daemon_sim, daemon=True)
    sim_thread.start()
    try:
        safe_utc = datetime(2026, 12, 31, 4, 0, tzinfo=UTC)  # 09:30 IST (outside blackout)
        runner = LivePipelineStageRunner(
            session=session,
            bundles_dir=bundles_dir,
            voice_out_dir=voice_out_dir,
            render_out_dir=render_out_dir,
            review_out_dir=review_out_dir,
            asset_cache_dir=asset_cache_dir,
            ollama_base_url="http://ollama.local:11435",
            gpu_lock_path=tmp_path / "lock-dir" / "gpu.lock",
            voice_timeout_s=10.0,
            blender_timeout_s=0.15,
            render_timeout_s=10.0,
            poll_interval_s=0.05,
            http_client=fake_http,
            now_fn=lambda: safe_utc,
        )

        claimed = claim_next_generation_job(session, now=safe_utc)
        assert claimed is not None
        finished = process_generation_job(session, claimed, stage_runner=runner, now=safe_utc)
    finally:
        stop_flag.set()
        sim_thread.join(timeout=2.0)
        fake_http.close()

    assert finished.status == "review_ready"
    assert finished.current_stage == "review_ready"
    assert finished.episode_id is not None and finished.episode_id.startswith("ep-20261231-")

    # Verify real Episode row created in Postgres with exact master SHA-256 and selected hook
    ep_row = session.scalars(
        select(Episode).where(Episode.episode_id == finished.episode_id)
    ).first()
    assert ep_row is not None
    assert ep_row.status == "awaiting_ticket"
    assert ep_row.hook_text == "Six gigabytes of VRAM can run an entire AI video studio."
    assert (
        ep_row.story_spec_json["artifact_sha256"] == hashlib.sha256(fake_master_bytes).hexdigest()
    )
    assert ep_row.story_spec_json["script_source"].startswith("writers_room:qwen3.5:9b")
    assert ep_row.story_spec_json["fps"] == 60
    assert ep_row.story_spec_json["viral_critic_score"] >= 82

    # Verify Ollama calls enforced keep_alive=0 and think=False
    assert len(ollama_calls) >= 2
    assert all(call["keep_alive"] == 0 and call["think"] is False for call in ollama_calls)

    # Verify review-out promoted cleanly while approved-exports stays untouched (VSEC-38)
    review_ep = review_out_dir / finished.episode_id
    assert (review_ep / "short_9x16_proxy.mp4").exists()
    assert (review_ep / "short_9x16_master.mp4").exists()
    assert (review_ep / "review-beats.jpg").exists()
    assert (review_ep / "review-phone.jpg").exists()
    assert list(approved_exports_dir.iterdir()) == []

    # Verify qa_vlm checkpoint persisted once Episode row existed
    checkpoints = list(
        session.scalars(
            select(EpisodeStageCheckpoint).where(
                EpisodeStageCheckpoint.episode_id == finished.episode_id
            )
        ).all()
    )
    assert any(cp.stage == "qa_vlm" and cp.status == "completed" for cp in checkpoints)
    assert set(PIPELINE_STAGES) == {
        "script_compile",
        "voice_align",
        "art_depth",
        "blender_3d",
        "music",
        "render_60fps",
        "qa_vlm",
    }
    assert generate_episode_id(now=safe_utc).startswith("ep-20261231-")
