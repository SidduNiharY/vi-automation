"""Phase 14 tests: Stage 3D compiler, Rhubarb cue parser, v3.0 worker dispatch & pipeline."""

from __future__ import annotations

import hashlib
import json
import sys
import threading
import time
import wave
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from vi_automation.db.models import Base, Episode, GenerationJob
from vi_automation.media.voice_worker import process_voice_request
from vi_automation.media.voice_worker import scan_once as voice_scan_once
from vi_automation.pipeline.stage_blocking import SET_ANCHORS as PIPELINE_SET_ANCHORS
from vi_automation.worker.main import claim_next_generation_job, process_generation_job
from vi_automation.worker.pipeline_runner import LivePipelineStageRunner

_SCRIPTS_DIR = str(Path(__file__).resolve().parents[2] / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import blender_cast_and_sets  # noqa: E402
import blender_nla_and_lipsync  # noqa: E402
import blender_prop_builders  # noqa: E402
import blender_stage_compiler  # noqa: E402
import blender_worker  # noqa: E402


def _make_session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    return factory()


def _write_test_wav(path: Path, duration_sec: float = 0.4, sample_rate: int = 48000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = max(1, round(duration_sec * sample_rate))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x10\x00\x10\x00" * frames)
    return path


def _make_fake_sfx_pack(pack_dir: Path) -> Path:
    pack_dir.mkdir(parents=True, exist_ok=True)
    files_meta = []
    for name in (
        "score_zack_pulse",
        "score_fern_mystery",
        "score_kurzgesagt_wonder",
        "score_thriller_tension",
        "hook_riser",
        "whoosh_fast",
        "impact_sub",
        "heartbeat_thud",
        "ui_pop",
        "tension_tick",
        "reveal_chime",
        "bass_drop",
    ):
        dur = 2.0 if name.startswith("score_") else 0.25
        wav_path = _write_test_wav(pack_dir / f"{name}.wav", duration_sec=dur)
        files_meta.append(
            {
                "id": name,
                "file": wav_path.name,
                "license": "CC0-1.0",
                "duration_sec": dur,
            }
        )
    (pack_dir / "manifest.json").write_text(
        json.dumps({"license": "CC0-1.0", "files": files_meta}, indent=2),
        encoding="utf-8",
    )
    return pack_dir


class _FakeKokoroStage:
    def create(self, text: str, *, voice: str, speed: float, lang: str) -> tuple[list[float], int]:
        return [0.04 if i % 2 == 0 else -0.04 for i in range(4800)], 24000


def test_cast_sets_and_prop_contracts_match_stage_blocking() -> None:
    # Exact anchor parity between Blender set builder and pipeline StageBlockingDSL
    assert set(blender_cast_and_sets.SET_ANCHORS) == set(PIPELINE_SET_ANCHORS)
    for set_id, anchors in PIPELINE_SET_ANCHORS.items():
        assert set(blender_cast_and_sets.SET_ANCHORS[set_id]) == set(anchors)
        for anchor in anchors:
            x, y, z, yaw = blender_cast_and_sets.resolve_anchor_transform(set_id, anchor)
            assert isinstance(x, float) and isinstance(y, float)
            assert isinstance(z, float) and isinstance(yaw, float)

    assert set(blender_cast_and_sets.CHARACTER_RIG_SPECS) == {
        "stylized_male_a",
        "stylized_female_a",
        "stylized_male_b",
        "explainer_mannequin",
    }
    assert set(blender_cast_and_sets.OUTFIT_PALETTES) == {
        "casual_hoodie",
        "sport_runner",
        "smart_shirt",
        "lab_coat",
        "holiday_sweater",
        "suit_dark",
    }
    assert len(blender_prop_builders.SUPPORTED_PROP_TYPES) == 13
    assert len(blender_prop_builders.SUPPORTED_PROP_MOTIONS) == 8
    assert len(blender_nla_and_lipsync.SUPPORTED_ACTION_CLIPS) == 11


def test_rhubarb_cue_parser_and_synthetic_fallback(tmp_path: Path) -> None:
    cues_file = tmp_path / "beat_beat-01_cues.json"
    cues_file.write_text(
        json.dumps(
            {
                "metadata": {"soundFile": "beat_beat-01.wav", "duration": 1.2},
                "mouthCues": [
                    {"start": 0.0, "end": 0.14, "value": "X"},
                    {"start": 0.14, "end": 0.38, "value": "D"},
                    {"start": 0.38, "end": 0.62, "value": "H"},
                    {"start": 0.62, "end": 0.90, "value": "invalid_viseme"},
                ],
            }
        ),
        encoding="utf-8",
    )
    parsed = blender_nla_and_lipsync.parse_rhubarb_cues(cues_file)
    assert len(parsed) == 4
    assert [c["viseme"] for c in parsed] == ["X", "D", "H", "X"]
    assert parsed[1]["start"] == 0.14 and parsed[1]["end"] == 0.38

    fallback = blender_nla_and_lipsync.build_synthetic_viseme_cues(
        1.0,
        word_timestamps=[
            {"word": "Hello", "start_ms": 0, "end_ms": 400},
            {"word": "world", "start_ms": 400, "end_ms": 950},
        ],
    )
    assert len(fallback) == 4
    assert all(c["viseme"] in blender_nla_and_lipsync.VISEME_MOUTH_PROFILES for c in fallback)


def test_stage_compiler_validation_and_9x16_camera_framing() -> None:
    validated = blender_stage_compiler.validate_stage_job(
        {
            "episode_id": "ep-20270101-stage01",
            "title": "New Year Flight",
            "studio_style": "explainer_3d",
            "width": 1080,
            "height": 1920,
            "fps": 24,
            "shots": [
                {
                    "beat_id": "beat-01",
                    "start_s": 0.0,
                    "end_s": 2.4,
                    "set_id": "set_world_map_aerial",
                    "lighting_preset": "daylight_aerial",
                    "camera_shot_type": "aerial_chase",
                    "camera_motion": "dolly_track",
                    "focus_target": "prop_jet",
                    "props": [
                        {
                            "prop_id": "prop_jet",
                            "asset_type": "jet_airliner",
                            "position_anchor": "flight_path_start",
                            "motion": "fly_bezier_path",
                        }
                    ],
                },
                {
                    "beat_id": "beat-02",
                    "start_s": 2.4,
                    "end_s": 5.0,
                    "set_id": "unknown_set",
                    "camera_shot_type": "unknown_shot",
                    "camera_motion": "unknown_motion",
                },
            ],
        }
    )
    assert validated["schema_version"] == "3.0"
    assert validated["shots"][0]["set_id"] == "set_world_map_aerial"
    assert validated["shots"][0]["duration_sec"] == 2.4
    assert validated["shots"][1]["set_id"] == "set_studio_limbo"
    assert validated["shots"][1]["camera_shot_type"] == "medium_single"
    assert validated["shots"][1]["camera_motion"] == "slow_push_in"

    for shot_type in blender_stage_compiler.SUPPORTED_SHOT_TYPES:
        cam_pos, look_at, lens_mm = blender_stage_compiler.compute_camera_rig_pose(
            shot_type=shot_type,
            target_xyz=(0.0, 0.0, 1.45),
            is_vertical=True,
        )
        assert len(cam_pos) == 3 and len(look_at) == 3
        assert 24.0 <= lens_mm <= 85.0
        # 9:16 vertical caption clearance keeps camera aimed slightly below face/prop center
        if shot_type != "low_angle_hero":
            assert look_at[2] <= 1.45


def test_blender_worker_v3_stage_3d_dispatch_runs_rhubarb_and_opengl_backend(
    tmp_path: Path,
) -> None:
    bundles_dir = tmp_path / "bundles"
    out_root = tmp_path / "render-out"
    ep_dir = bundles_dir / "ep-20270101-stage3d"
    ep_dir.mkdir(parents=True)

    # Place per-beat WAV slice + v3.0 stage_3d blender_job.json
    _write_test_wav(ep_dir / "beat_beat-01.wav", duration_sec=0.5)
    (ep_dir / "blender_job.json").write_text(
        json.dumps(
            {
                "schema_version": "3.0",
                "compiler": "stage_3d",
                "episode_id": "ep-20270101-stage3d",
                "render_mode": "stage_3d",
                "shots": [{"beat_id": "beat-01", "set_id": "set_living_room_warm"}],
            }
        ),
        encoding="utf-8",
    )

    recorded_cmds: list[tuple[list[str], float]] = []

    def _fake_runner(argv: list[str], timeout_s: float) -> tuple[int, str, str]:
        recorded_cmds.append((argv, timeout_s))
        if argv[0] == "rhubarb":
            out_idx = argv.index("-o") + 1
            Path(argv[out_idx]).write_text(
                json.dumps({"mouthCues": [{"start": 0.0, "end": 0.3, "value": "D"}]}),
                encoding="utf-8",
            )
            return 0, "", ""
        out_dir = Path(argv[-1])
        out_dir.mkdir(parents=True, exist_ok=True)
        mp4 = out_dir / "beat_beat-01_3d.mp4"
        mid = out_dir / "beat_beat-01_mid.png"
        mp4.write_bytes(b"\x00\x00\x00\x20ftypisomEEVEE_NEXT_CLIP")
        mid.write_bytes(b"\x89PNG\r\n\x1a\nEEVEE_MID")
        (out_dir / "blender_result.json").write_text(
            json.dumps(
                {
                    "status": "ok",
                    "schema_version": "3.0",
                    "episode_id": "ep-20270101-stage3d",
                    "compiler": "stage_3d",
                    "engine": "BLENDER_EEVEE_NEXT",
                    "gpu_renderer": "NVIDIA GeForce RTX 3060 Laptop GPU/PCIe/SSE2",
                    "shot_count": 1,
                    "shots": [
                        {
                            "beat_id": "beat-01",
                            "filename": mid.name,
                            "video_filename": mp4.name,
                            "set_id": "set_living_room_warm",
                            "shot_type": "close_up_face",
                            "lipsync_cues_used": 1,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        return 0, "ok", ""

    done = blender_worker.scan_once(
        bundles_dir=bundles_dir,
        out_root=out_root,
        rhubarb_bin="rhubarb",
        gpu_lock_path=tmp_path / "no-lock" / "gpu.lock",
        runner=_fake_runner,
    )
    assert done == ["ep-20270101-stage3d"]
    assert len(recorded_cmds) == 2

    rhubarb_argv, _ = recorded_cmds[0]
    assert rhubarb_argv[:5] == ["rhubarb", "-f", "json", "--extendedShapes", "GHX"]
    # Rhubarb MUST write into writable render-out/<ep>/ (never read-only render-bundles/:ro!)
    cues_out_file = out_root / "ep-20270101-stage3d" / "beat_beat-01_cues.json"
    assert cues_out_file.is_file()
    assert not (ep_dir / "beat_beat-01_cues.json").exists()
    resolved_cues, resolved_src = blender_stage_compiler._resolve_lipsync_cues(
        ep_dir,
        out_root / "ep-20270101-stage3d",
        {"beat_id": "beat-01", "duration_sec": 1.0, "audio_track_ref": "beat_beat-01.wav"},
        {"speaks": True},
    )
    assert resolved_src == "rhubarb"
    assert len(resolved_cues) == 1 and resolved_cues[0]["viseme"] == "D"

    blender_argv, blender_timeout = recorded_cmds[1]
    assert blender_argv[:6] == [
        "blender",
        "--background",
        "--factory-startup",
        "--disable-autoexec",
        "--gpu-backend",
        "opengl",
    ]
    assert str(blender_worker.DEFAULT_STAGE_COMPILER_SCRIPT) in blender_argv
    assert blender_timeout >= 1200.0

    # Verify GPU startup probe helper
    gpu_str = blender_worker.probe_blender_gpu(
        runner=lambda argv, _t: (0, "NVIDIA GeForce RTX 3060 Laptop GPU\n", "")
    )
    assert "NVIDIA" in gpu_str


def test_voice_worker_exports_per_beat_wavs_for_rhubarb(tmp_path: Path) -> None:
    ep_dir = tmp_path / "bundles" / "ep-20270101-wavs01"
    ep_dir.mkdir(parents=True)
    req_path = ep_dir / "voice_request.json"
    req_path.write_text(
        json.dumps(
            {
                "episode_id": "ep-20270101-wavs01",
                "studio_style": "character_story_3d",
                "beats": [
                    {"beat_id": "beat-01", "speaker_id": "narrator", "narration": "Open the box!"},
                    {
                        "beat_id": "beat-02",
                        "speaker_id": "challenger",
                        "narration": "Wait, is that a jet ticket?",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    res = process_voice_request(
        req_path,
        voice_out_dir=tmp_path / "voice-out",
        models_dir=tmp_path / "models",
        kokoro_engine=_FakeKokoroStage(),
    )
    assert res["beat_wav_files"] == {
        "beat-01": "beat_beat-01.wav",
        "beat-02": "beat_beat-02.wav",
    }
    ep_out = tmp_path / "voice-out" / "ep-20270101-wavs01"
    assert (ep_out / "beat_beat-01.wav").is_file()
    assert (ep_out / "beat_beat-02.wav").is_file()


def test_pipeline_runner_audio_first_stage_blocking_and_shorts_clean_captions(
    tmp_path: Path,
) -> None:
    session = _make_session()
    bundles_dir = tmp_path / "render-bundles"
    voice_out_dir = tmp_path / "voice-out"
    render_out_dir = tmp_path / "render-out"
    review_out_dir = tmp_path / "review-out"
    asset_cache_dir = tmp_path / "asset-cache"
    sfx_pack_dir = _make_fake_sfx_pack(tmp_path / "sfx-pack")

    job = GenerationJob(
        job_id="job-phase14-stage-1",
        channel_profile_id="tech_ai_explainers",
        source_kind="custom_prompt",
        concept_title="How To Extend New Year's Eve Across Time Zones",
        concept_payload_json={"notes": "Jet from Buffalo, cabin clock 11:59, treadmill runner"},
        recipe_json={
            "mode": "generate",
            "target_format": "youtube_short",
            "studio_style": "explainer_3d",
            "cast_preset": "solo_host",
            "starting_set": "set_world_map_aerial",
            "diegetic_brand_text": "V&I STUDIO",
            "production_mode": "full_autopilot",
            "requires_gpu": False,
        },
        status="queued",
        current_stage="queued",
        hook_candidates_json=[
            {
                "idx": 0,
                "archetype": "contrarian_stat",
                "text": "You can celebrate New Year's Eve twice in one night if you fly west.",
            }
        ],
        selected_hook_idx=0,
        owner_overrides_json={},
        created_by="owner",
    )
    session.add(job)
    session.commit()

    stop_flag = threading.Event()
    fake_kokoro = _FakeKokoroStage()
    fake_master = b"\x00\x00\x00\x20ftypisomSTAGE3D_60FPS_MASTER"
    fake_proxy = b"\x00\x00\x00\x20ftypisomSTAGE3D_720P_PROXY"
    seen_art_jobs: list[Path] = []
    seen_blender_jobs: list[dict[str, object]] = []
    seen_render_jobs: list[dict[str, object]] = []

    def _daemon_sim() -> None:
        while not stop_flag.is_set():
            voice_scan_once(
                bundles_dir=bundles_dir,
                voice_out_dir=voice_out_dir,
                models_dir=tmp_path / "models",
                kokoro_engine=fake_kokoro,
            )
            if bundles_dir.exists():
                for aj in bundles_dir.glob("*/art_job.json"):
                    seen_art_jobs.append(aj)
                for bj in bundles_dir.glob("*/blender_job.json"):
                    ep_id = bj.parent.name
                    out_ep = render_out_dir / ep_id
                    res_p = out_ep / "blender_result.json"
                    if res_p.exists():
                        continue
                    spec = json.loads(bj.read_text(encoding="utf-8"))
                    seen_blender_jobs.append(spec)
                    out_ep.mkdir(parents=True, exist_ok=True)
                    rendered = []
                    for shot in spec["shots"]:
                        bid = shot["beat_id"]
                        vname = f"beat_{bid}_3d.mp4"
                        mname = f"beat_{bid}_mid.png"
                        (out_ep / vname).write_bytes(b"\x00\x00\x00\x20ftypisomSTAGE3D_CLIP")
                        (out_ep / mname).write_bytes(b"\x89PNG\r\n\x1a\nSTAGE3D_MID")
                        rendered.append(
                            {
                                "beat_id": bid,
                                "filename": mname,
                                "video_filename": vname,
                                "set_id": shot.get("set_id", "set_studio_limbo"),
                                "shot_type": shot.get("camera_shot_type", "medium_single"),
                                "lipsync_cues_used": 4,
                            }
                        )
                    res_p.write_text(
                        json.dumps(
                            {
                                "status": "ok",
                                "schema_version": "3.0",
                                "compiler": "stage_3d",
                                "engine": "BLENDER_EEVEE_NEXT",
                                "episode_id": ep_id,
                                "shot_count": len(rendered),
                                "shots": rendered,
                            }
                        ),
                        encoding="utf-8",
                    )

                for rj in bundles_dir.glob("*/render_job.json"):
                    ep_id = rj.parent.name
                    out_ep = render_out_dir / ep_id
                    res_p = out_ep / "render_result.json"
                    if res_p.exists():
                        continue
                    spec = json.loads(rj.read_text(encoding="utf-8"))
                    seen_render_jobs.append(spec)
                    prefix = spec["variant_prefix"]
                    out_ep.mkdir(parents=True, exist_ok=True)
                    (out_ep / f"{prefix}_master.mp4").write_bytes(fake_master)
                    (out_ep / f"{prefix}_proxy.mp4").write_bytes(fake_proxy)
                    (out_ep / "review-beats.jpg").write_bytes(b"\xff\xd8\xff\xe0BEATS")
                    (out_ep / "review-phone.jpg").write_bytes(b"\xff\xd8\xff\xe0PHONE")
                    anim_used = sum(1 for b in spec["beats"] if b.get("blender_video_path"))
                    res_p.write_text(
                        json.dumps(
                            {
                                "status": "ok",
                                "episode_id": ep_id,
                                "fps": 60,
                                "duration_sec": 28.0,
                                "blender_shots_used": anim_used,
                                "animated_blender_clips_used": anim_used,
                                "word_synced_captions_burned": True,
                                "master_sha256": hashlib.sha256(fake_master).hexdigest(),
                                "proxy_sha256": hashlib.sha256(fake_proxy).hexdigest(),
                            }
                        ),
                        encoding="utf-8",
                    )
            time.sleep(0.05)

    sim = threading.Thread(target=_daemon_sim, daemon=True)
    sim.start()
    safe_utc = datetime(2027, 1, 1, 4, 0, tzinfo=UTC)
    try:
        runner = LivePipelineStageRunner(
            session=session,
            bundles_dir=bundles_dir,
            voice_out_dir=voice_out_dir,
            render_out_dir=render_out_dir,
            review_out_dir=review_out_dir,
            asset_cache_dir=asset_cache_dir,
            sfx_pack_dir=sfx_pack_dir,
            ollama_base_url="",
            voice_timeout_s=10.0,
            blender_timeout_s=10.0,
            render_timeout_s=10.0,
            poll_interval_s=0.05,
            now_fn=lambda: safe_utc,
        )
        claimed = claim_next_generation_job(session, now=safe_utc)
        assert claimed is not None
        finished = process_generation_job(session, claimed, stage_runner=runner, now=safe_utc)
    finally:
        stop_flag.set()
        sim.join(timeout=2.0)

    assert finished.status == "review_ready"
    assert finished.episode_id is not None

    bundle_dir = bundles_dir / finished.episode_id
    # 1. Per-beat WAVs copied into bundle_dir + stage_blocking.json in BOTH bundle & review-out!
    assert list(bundle_dir.glob("beat_*.wav")), "Expected per-beat WAV slices in bundle_dir"
    assert (bundle_dir / "stage_blocking.json").is_file()
    assert (review_out_dir / finished.episode_id / "stage_blocking.json").is_file()
    blocking = json.loads((bundle_dir / "stage_blocking.json").read_text(encoding="utf-8"))
    assert blocking["schema_version"] == "3.0"
    assert blocking["render_mode"] == "stage_3d"
    assert len(blocking["shots"]) >= 8

    # 2. Z-Image-Turbo static plate art_job.json was SKIPPED for full-motion stage_3d!
    assert seen_art_jobs == []

    # 3. blender_job.json dispatched v3.0 stage_3d compiler
    assert len(seen_blender_jobs) == 1
    assert seen_blender_jobs[0]["compiler"] == "stage_3d"
    assert seen_blender_jobs[0]["schema_version"] == "3.0"
    assert seen_blender_jobs[0]["stage_blocking_path"] == "stage_blocking.json"

    # 4. render_job.json received shorts_clean caption style + Montserrat ExtraBold + all 3D clips
    assert len(seen_render_jobs) == 1
    rj = seen_render_jobs[0]
    assert rj["caption_style"] == "shorts_clean"
    assert rj["caption_font"] == "Montserrat ExtraBold"
    assert rj["caption_words_per_chunk"] == 2
    render_beats = rj["beats"]
    assert all(b.get("blender_video_path", "").endswith("_3d.mp4") for b in render_beats)  # type: ignore[attr-defined]

    ep_row = session.scalars(
        select(Episode).where(Episode.episode_id == finished.episode_id)
    ).first()
    assert ep_row is not None
    assert ep_row.story_spec_json["studio_style"] == "explainer_3d"
    assert ep_row.story_spec_json["render_mode"] == "stage_3d"
    assert ep_row.story_spec_json["render_metadata_json"]["art_engine"] == "stage_3d_cgi"
