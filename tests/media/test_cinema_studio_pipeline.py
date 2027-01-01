"""Phase 12 Cinema Studio tests: U32 Kokoro voice, U34 Blender, U36 Foley/Score, U37 Dual-Mode."""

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

from vi_automation.db.models import Base, Episode, GenerationJob, ViKgEdge, ViKgNode
from vi_automation.media.foley_mixer import (
    FoleyMixBeatEvent,
    build_cinema_audio_mix_command,
    mix_cinema_audio,
)
from vi_automation.media.voice_worker import (
    _patch_kokoro_input_dtypes,
    process_voice_request,
    resolve_inter_beat_pause_sec,
    resolve_kokoro_voice,
)
from vi_automation.media.voice_worker import scan_once as voice_scan_once
from vi_automation.worker.main import (
    RESUME_CINEMA_STAGES,
    claim_next_generation_job,
    process_generation_job,
)
from vi_automation.worker.pipeline_runner import LivePipelineStageRunner

# Make scripts/ importable for testing blender_scene_compiler & blender_worker cleanly
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[2] / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import blender_scene_compiler  # noqa: E402
import blender_worker  # noqa: E402
import build_3d_asset_catalog  # noqa: E402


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


class _FakeKokoroStudio:
    def __init__(self) -> None:
        self.calls: list[tuple[str, float, str]] = []

    def create(self, text: str, *, voice: str, speed: float, lang: str) -> tuple[list[float], int]:
        self.calls.append((voice, speed, lang))
        return [0.04 if i % 2 == 0 else -0.04 for i in range(4800)], 24000


def test_u32_kokoro_style_voice_routing_and_dramatic_pauses(tmp_path: Path) -> None:
    assert resolve_kokoro_voice(speaker_id="narrator", studio_style="zack_3d")[0] == "am_michael"
    assert (
        resolve_kokoro_voice(speaker_id="narrator", studio_style="fern_mystery")[0] == "bm_george"
    )
    assert (
        resolve_kokoro_voice(speaker_id="narrator", studio_style="kurzgesagt_visual")[0]
        == "af_bella"
    )
    assert (
        resolve_kokoro_voice(speaker_id="narrator", studio_style="cinematic_thriller")[0]
        == "am_adam"
    )
    assert resolve_kokoro_voice(speaker_id="challenger", studio_style="zack_3d")[0] == "af_heart"
    assert resolve_kokoro_voice(speaker_id="expert", studio_style="fern_mystery")[0] == "bm_daniel"

    # Rapid 120ms Zack cut vs 320ms pre-twist silence drop pause
    assert (
        resolve_inter_beat_pause_sec(
            studio_style="zack_3d",
            current_beat={"emotion": "neutral"},
            next_beat={"emotion": "intense", "music_state": "pulse", "act": "escalation"},
        )
        == 0.12
    )
    assert (
        resolve_inter_beat_pause_sec(
            studio_style="zack_3d",
            current_beat={"emotion": "intense"},
            next_beat={"emotion": "twist", "music_state": "silence_drop", "act": "climax"},
        )
        == 0.32
    )

    ep_dir = tmp_path / "bundles" / "ep-20261231-kokoro01"
    ep_dir.mkdir(parents=True)
    req_path = ep_dir / "voice_request.json"
    req_path.write_text(
        json.dumps(
            {
                "episode_id": "ep-20261231-kokoro01",
                "studio_style": "fern_mystery",
                "beats": [
                    {
                        "beat_id": "beat-01",
                        "speaker_id": "narrator",
                        "emotion": "ominous",
                        "music_state": "rise",
                        "narration": "At midnight the signal vanished from every radar screen.",
                    },
                    {
                        "beat_id": "beat-02",
                        "speaker_id": "challenger",
                        "emotion": "twist",
                        "music_state": "silence_drop",
                        "act": "climax",
                        "narration": "Yet the receiver kept recording one impossible frequency.",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    fake_kokoro = _FakeKokoroStudio()
    res = process_voice_request(
        req_path,
        voice_out_dir=tmp_path / "voice-out",
        models_dir=tmp_path / "models",
        kokoro_engine=fake_kokoro,
    )
    assert res["engine"] == "kokoro-onnx"
    assert res["license_code"] == "Apache-2.0"
    assert fake_kokoro.calls[0][0] == "bm_george"
    assert fake_kokoro.calls[0][2] == "en-gb"
    assert fake_kokoro.calls[1][0] == "af_heart"

    timings = json.loads(
        (tmp_path / "voice-out" / "ep-20261231-kokoro01" / "beats_timing.json").read_text(
            encoding="utf-8"
        )
    )
    assert timings["beats"][0]["pause_after_sec"] == 0.32


def test_u32_kokoro_float32_speed_dtype_patch(monkeypatch: object) -> None:
    """Verify kokoro-onnx 0.4.9 speed input is coerced to float32 for v1.0 ONNX graphs."""
    import types

    class _FakeArr:
        def __init__(self, data: object, dtype: str) -> None:
            self.data = data
            self.dtype = dtype
            self.ndim = 2 if isinstance(data, list) and data and isinstance(data[0], list) else 1

        def reshape(self, *_shape: int) -> _FakeArr:
            return self

        def __len__(self) -> int:
            return len(self.data) if isinstance(self.data, list) else 0

        def __iter__(self) -> object:
            return iter(self.data) if isinstance(self.data, list) else iter(())

    fake_np = types.SimpleNamespace(
        int64="int64",
        float32="float32",
        array=lambda data, dtype="float32": _FakeArr(data, dtype),
        asarray=lambda data, dtype="float32": _FakeArr(data, dtype),
    )
    monkeypatch.setitem(sys.modules, "numpy", fake_np)  # type: ignore[attr-defined]

    captured: dict[str, _FakeArr] = {}

    class _Inp:
        def __init__(self, name: str, typ: str) -> None:
            self.name = name
            self.type = typ

    class _FakeSess:
        def get_inputs(self) -> list[_Inp]:
            return [
                _Inp("input_ids", "tensor(int64)"),
                _Inp("style", "tensor(float)"),
                _Inp("speed", "tensor(float)"),
            ]

        def run(self, _out: object, inputs: dict[str, _FakeArr]) -> list[object]:
            captured.update(inputs)
            return [[0.0, 0.1, -0.1]]

    class _FakeTok:
        def tokenize(self, _ph: str) -> list[int]:
            return [10, 20, 30]

    class _FakeEngine:
        sess = _FakeSess()
        tokenizer = _FakeTok()

        def _create_audio(self, _ph: str, _voice: object, _speed: float) -> tuple[object, int]:
            raise AssertionError("unpatched _create_audio should not be called")

    engine = _FakeEngine()
    _patch_kokoro_input_dtypes(engine)
    voice = [[[0.0] * 256] for _ in range(10)]
    audio, sr = engine._create_audio("test", voice, 1.04)
    assert sr == 24000
    assert isinstance(audio, _FakeArr)
    assert captured["speed"].dtype == "float32"
    assert captured["input_ids"].dtype == "int64"
    assert captured["style"].dtype == "float32"


def test_u36_foley_mixer_builds_and_executes_cinema_bus_with_silence_drop(tmp_path: Path) -> None:
    sfx_pack = _make_fake_sfx_pack(tmp_path / "sfx-pack")
    narration = _write_test_wav(tmp_path / "narration.wav", duration_sec=3.0)
    mixed_out = tmp_path / "mixed_master.wav"

    beats = [
        FoleyMixBeatEvent(
            beat_id="beat-01",
            start_sec=0.0,
            duration_sec=1.0,
            sfx_cue="hook_riser",
            music_state="rise",
        ),
        FoleyMixBeatEvent(
            beat_id="beat-02",
            start_sec=1.1,
            duration_sec=0.9,
            sfx_cue="whoosh_fast",
            music_state="pulse",
        ),
        FoleyMixBeatEvent(
            beat_id="beat-03",
            start_sec=2.1,
            duration_sec=0.9,
            sfx_cue="bass_drop",
            music_state="silence_drop",
        ),
    ]

    argv, score_name, sfx_count, silence_windows = build_cinema_audio_mix_command(
        narration_wav=narration,
        output_wav=mixed_out,
        beats=beats,
        studio_style="fern_mystery",
        sfx_pack_dir=sfx_pack,
    )
    assert score_name == "score_fern_mystery"
    assert sfx_count == 3
    assert silence_windows == [(1.7, 2.1)]
    fc = argv[argv.index("-filter_complex") + 1]
    assert "sine=frequency=110" not in fc
    assert "sidechaincompress=" in fc
    assert "volume=0:enable='between(t,1.700,2.100)'" in fc
    # Non-causal whoosh_fast stays exact at 1100ms; causal bass_drop shifts +33ms to 2133ms
    assert "adelay=1100|1100" in fc
    assert "adelay=2133|2133" in fc
    assert "loudnorm=I=-14:TP=-1.2:LRA=11" in fc

    result = mix_cinema_audio(
        narration_wav=narration,
        output_wav=mixed_out,
        beats=beats,
        studio_style="fern_mystery",
        sfx_pack_dir=sfx_pack,
    )
    assert Path(result.output_wav).is_file()
    assert Path(result.output_wav).stat().st_size > 44
    assert result.score_track == "score_fern_mystery"
    assert result.sfx_placed_count == 3


def test_u34_blender_scene_compiler_validation_and_worker_roundtrip(tmp_path: Path) -> None:
    validated = blender_scene_compiler.validate_blender_job(
        {
            "episode_id": "ep-20261231-blend01",
            "width": 1080,
            "height": 1920,
            "shots": [
                {
                    "beat_id": "beat-01",
                    "stage": "zack_clinical",
                    "primary_prop": "cutaway_chamber",
                    "camera_rail": "dolly_push_in",
                    "accent_color": "#38bdf8",
                    "cutaway": True,
                },
                {
                    "beat_id": "beat-02",
                    "stage": "unknown_stage",
                    "primary_prop": "not_a_prop",
                    "camera_rail": "invalid_rail",
                },
            ],
        }
    )
    assert validated["shots"][0]["stage"] == "zack_clinical"
    assert validated["shots"][0]["cutaway"] is True
    assert validated["shots"][1]["stage"] in blender_scene_compiler.SUPPORTED_STAGES
    assert validated["shots"][1]["primary_prop"] in blender_scene_compiler.SUPPORTED_PROPS
    assert validated["shots"][1]["camera_rail"] in blender_scene_compiler.SUPPORTED_CAMERA_RAILS

    bundles_dir = tmp_path / "bundles"
    out_root = tmp_path / "render-out"
    ep_dir = bundles_dir / "ep-20261231-blend01"
    ep_dir.mkdir(parents=True)
    job_path = ep_dir / "blender_job.json"
    job_path.write_text(json.dumps(validated), encoding="utf-8")

    recorded_cmds: list[list[str]] = []

    def _fake_blender_run(argv: list[str], _timeout: float) -> tuple[int, str, str]:
        recorded_cmds.append(argv)
        out_dir = Path(argv[-1])
        out_dir.mkdir(parents=True, exist_ok=True)
        shot_png = out_dir / "beat_beat-01_3d.png"
        shot_png.write_bytes(b"\x89PNG\r\n\x1a\nFAKE_BLENDER_3D_PNG")
        (out_dir / "blender_result.json").write_text(
            json.dumps(
                {
                    "status": "ok",
                    "episode_id": "ep-20261231-blend01",
                    "shot_count": 1,
                    "shots": [
                        {
                            "beat_id": "beat-01",
                            "filename": shot_png.name,
                            "media_path": str(shot_png),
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
        gpu_lock_path=tmp_path / "no-lock" / "gpu.lock",
        runner=_fake_blender_run,
    )
    assert done == ["ep-20261231-blend01"]
    assert recorded_cmds[0][:4] == [
        "blender",
        "--background",
        "--factory-startup",
        "--disable-autoexec",
    ]
    assert (out_root / "ep-20261231-blend01" / "blender_result.json").is_file()
    # Second scan skips already-completed episode
    assert blender_worker.scan_once(bundles_dir=bundles_dir, out_root=out_root) == []


def test_u34_zimage_art_worker_builds_cuda_command_and_emits_art_result(tmp_path: Path) -> None:
    models_dir = tmp_path / "models"
    zdir = models_dir / "z-image-turbo-q4-k-m"
    zdir.mkdir(parents=True)
    (zdir / "z_image_turbo-Q4_K.gguf").write_bytes(b"GGUF")
    (zdir / "Qwen3-4B-Instruct-2507-Q4_K_M.gguf").write_bytes(b"GGUF")
    (zdir / "ae.safetensors").write_bytes(b"SAFETENSORS")

    bundles_dir = tmp_path / "bundles"
    out_root = tmp_path / "render-out"
    ep_dir = bundles_dir / "ep-20261231-art01"
    ep_dir.mkdir(parents=True)
    (ep_dir / "art_job.json").write_text(
        json.dumps(
            {
                "episode_id": "ep-20261231-art01",
                "width": 576,
                "height": 1024,
                "steps": 8,
                "shots": [
                    {
                        "beat_id": "beat-01",
                        "prompt": "Moody 1983 radar bunker, volumetric fog, amber screens, no text",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    recorded: list[list[str]] = []

    def _fake_sd_cli(argv: list[str], _timeout: float) -> tuple[int, str, str]:
        recorded.append(argv)
        out_png = Path(argv[argv.index("-o") + 1])
        out_png.write_bytes(b"\x89PNG\r\n\x1a\nFAKE_ZIMAGE_FRAME")
        return 0, "done", ""

    done = blender_worker.scan_once(
        bundles_dir=bundles_dir,
        out_root=out_root,
        models_dir=models_dir,
        sd_cli_bin="sd-cli",
        gpu_lock_path=tmp_path / "no-lock" / "gpu.lock",
        runner=_fake_sd_cli,
    )
    assert done == ["ep-20261231-art01"]
    assert recorded[0][0] == "sd-cli"
    assert "--offload-to-cpu" in recorded[0]
    assert "--diffusion-fa" in recorded[0]
    assert "--vae-tiling" in recorded[0]
    res = json.loads((out_root / "ep-20261231-art01" / "art_result.json").read_text())
    assert res["status"] == "ok"
    assert res["engine"] == "z-image-turbo-gguf"
    assert res["license_code"] == "Apache-2.0"
    assert res["shot_count"] == 1


def test_u37_dual_mode_preview_first_pause_and_resume_to_cinema_episode(tmp_path: Path) -> None:
    session = _make_session()
    bundles_dir = tmp_path / "render-bundles"
    voice_out_dir = tmp_path / "voice-out"
    render_out_dir = tmp_path / "render-out"
    review_out_dir = tmp_path / "review-out"
    asset_cache_dir = tmp_path / "asset-cache"
    sfx_pack_dir = _make_fake_sfx_pack(tmp_path / "sfx-pack")

    job = GenerationJob(
        job_id="job-cinema-preview-1",
        channel_profile_id="tech_ai_explainers",
        source_kind="custom_prompt",
        concept_title="Why Zero-Trust Sandboxes Stop AI Leaks",
        concept_payload_json={"notes": "Air-gapped containers + Squid egress"},
        recipe_json={
            "mode": "generate",
            "target_format": "youtube_short",
            "studio_style": "zack_3d",
            "production_mode": "preview_first",
            "requires_gpu": False,
        },
        status="queued",
        current_stage="queued",
        hook_candidates_json=[
            {
                "idx": 0,
                "archetype": "contrarian_stat",
                "text": "One unguarded shell command can leak every API key in under two seconds.",
            }
        ],
        selected_hook_idx=0,
        owner_overrides_json={},
        created_by="owner",
    )
    session.add(job)
    session.commit()

    stop_flag = threading.Event()
    fake_kokoro = _FakeKokoroStudio()
    fake_master = b"\x00\x00\x00\x20ftypisomCINEMA_60FPS_MASTER"
    fake_proxy = b"\x00\x00\x00\x20ftypisomCINEMA_720P_PROXY"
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
                for bj in bundles_dir.glob("*/blender_job.json"):
                    ep_id = bj.parent.name
                    out_ep = render_out_dir / ep_id
                    res_p = out_ep / "blender_result.json"
                    if res_p.exists():
                        continue
                    spec = json.loads(bj.read_text(encoding="utf-8"))
                    out_ep.mkdir(parents=True, exist_ok=True)
                    rendered_shots = []
                    for shot in spec["shots"]:
                        fname = f"beat_{shot['beat_id']}_3d.png"
                        (out_ep / fname).write_bytes(b"\x89PNG\r\n\x1a\nBLENDER_3D_FRAME")
                        rendered_shots.append({"beat_id": shot["beat_id"], "filename": fname})
                    res_p.write_text(
                        json.dumps(
                            {
                                "status": "ok",
                                "episode_id": ep_id,
                                "shot_count": len(rendered_shots),
                                "shots": rendered_shots,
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
                    blender_used = sum(1 for b in spec["beats"] if b.get("blender_media_path"))
                    res_p.write_text(
                        json.dumps(
                            {
                                "status": "ok",
                                "episode_id": ep_id,
                                "fps": 60,
                                "duration_sec": 34.0,
                                "blender_shots_used": blender_used,
                                "master_sha256": hashlib.sha256(fake_master).hexdigest(),
                                "proxy_sha256": hashlib.sha256(fake_proxy).hexdigest(),
                            }
                        ),
                        encoding="utf-8",
                    )
            time.sleep(0.05)

    sim = threading.Thread(target=_daemon_sim, daemon=True)
    sim.start()
    safe_utc = datetime(2026, 12, 31, 4, 0, tzinfo=UTC)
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

        # Phase 1 (Mode A): runs script_compile + voice_align, then pauses for cinema approval!
        claimed = claim_next_generation_job(session, now=safe_utc)
        assert claimed is not None
        paused = process_generation_job(session, claimed, stage_runner=runner, now=safe_utc)
        assert paused.status == "awaiting_cinema_approval"
        assert paused.current_stage == "storyboard_preview"
        assert paused.episode_id is not None
        assert int(paused.recipe_json["viral_critic_score"]) >= 82
        assert (review_out_dir / paused.episode_id / "storyboard-preview.jpg").is_file()
        assert (review_out_dir / paused.episode_id / "narration.wav").is_file()
        assert len(seen_render_jobs) == 0

        # Simulate owner clicking "Approve & Render Full Cinema Video"
        updated_recipe = dict(paused.recipe_json or {})
        updated_recipe["cinema_approved"] = True
        paused.recipe_json = updated_recipe
        paused.status = "queued"
        paused.current_stage = "render_cinema"
        session.commit()

        # Phase 2: resumes cleanly from Stage 3 (art_depth -> blender_3d -> music -> render -> qa)
        resumed_claim = claim_next_generation_job(session, now=safe_utc)
        assert resumed_claim is not None
        assert resumed_claim.current_stage == RESUME_CINEMA_STAGES[0]
        runner2 = LivePipelineStageRunner(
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
        finished = process_generation_job(
            session, resumed_claim, stage_runner=runner2, now=safe_utc
        )
    finally:
        stop_flag.set()
        sim.join(timeout=2.0)

    assert finished.status == "review_ready"
    assert finished.episode_id is not None
    assert len(seen_render_jobs) == 1
    assert seen_render_jobs[0]["audio_wav"] == "mixed_master.wav"
    assert seen_render_jobs[0]["audio_already_mastered"] is True

    ep_row = session.scalars(
        select(Episode).where(Episode.episode_id == finished.episode_id)
    ).first()
    assert ep_row is not None
    assert ep_row.status == "awaiting_ticket"
    assert ep_row.story_spec_json["studio_style"] == "zack_3d"
    assert ep_row.story_spec_json["viral_critic_score"] >= 82
    assert ep_row.story_spec_json["voice_engine"] == "kokoro-onnx"
    assert ep_row.story_spec_json["render_metadata_json"]["blender_shots_used"] >= 1
    assert ep_row.story_spec_json["render_metadata_json"]["score_track"] == "score_zack_pulse"


def test_phase13_3d_asset_catalog_manifest_has_8_multipart_assemblies(tmp_path: Path) -> None:
    assert len(build_3d_asset_catalog.ASSET_DEFINITIONS) == 8
    out_dir = tmp_path / "assets-3d"
    out_dir.mkdir()
    # Create dummy GLB payloads so manifest computes real SHA-256 digests without bpy
    for defn in build_3d_asset_catalog.ASSET_DEFINITIONS:
        (out_dir / f"{defn['id']}.glb").write_bytes(b"glTF" + defn["id"].encode("ascii"))

    manifest = build_3d_asset_catalog.build_catalog_manifest(out_dir, require_files=True)
    assert (out_dir / "catalog.json").is_file()
    assert manifest["asset_count"] == 8
    ids = {a["id"] for a in manifest["assets"]}
    assert {
        "heart_assembly",
        "jet_engine",
        "gpu_cluster",
        "vault_sandbox",
        "radar_bunker",
        "rocket_vehicle",
        "clock_mechanism",
        "brain_network",
    } == ids
    for entry in manifest["assets"]:
        assert entry["license"] == "ORIGINAL"
        assert entry["commercial_cleared"] is True
        assert entry["outer_mesh"] == "OuterShell"
        assert len(entry["inner_meshes"]) >= 2
        assert all(name.startswith("Inner_") for name in entry["inner_meshes"])
        assert len(entry["sha256"]) == 64


def test_phase13_blender_compiler_5_genre_packs_22_primitives_and_animation_mode(
    tmp_path: Path,
) -> None:
    assert set(blender_scene_compiler.GENRE_PACKS) == {
        "medical-anatomy",
        "mechanical-engineering",
        "space-physics",
        "cs-systems-ai",
        "history-diorama",
    }
    assert len(blender_scene_compiler.CAMERA_PRIMITIVES) == 6
    assert len(blender_scene_compiler.PHYSICAL_PRIMITIVES) == 16
    assert len(blender_scene_compiler.ALL_MOTION_PRIMITIVES) == 22

    validated = blender_scene_compiler.validate_blender_job(
        {
            "episode_id": "ep-20261231-anim01",
            "genre_pack": "mechanical-engineering",
            "render_mode": "animation",
            "width": 1080,
            "height": 1920,
            "fps": 24,
            "shots": [
                {
                    "beat_id": "beat-01",
                    "genre_pack": "medical-anatomy",
                    "primary_prop": "heart_assembly",
                    "motion_primitives": ["dolly_dive", "boolean_cutaway", "pulse_organ"],
                    "cutaway": True,
                    "duration_sec": 2.4,
                },
                {
                    "beat_id": "beat-02",
                    "primary_prop": "jet_engine",
                    "motion_primitives": ["orbit_reveal", "exploded_assembly", "rotate_gears"],
                    "cutaway": False,
                    "duration_sec": 2.6,
                },
            ],
        }
    )
    assert validated["render_mode"] == "animation"
    assert validated["genre_pack"] == "mechanical-engineering"
    assert validated["shots"][0]["genre_pack"] == "medical-anatomy"
    assert validated["shots"][0]["motion_primitives"] == [
        "dolly_dive",
        "boolean_cutaway",
        "pulse_organ",
    ]
    assert validated["shots"][1]["genre_pack"] == "mechanical-engineering"

    bundles_dir = tmp_path / "bundles"
    out_root = tmp_path / "render-out"
    ep_dir = bundles_dir / "ep-20261231-anim01"
    ep_dir.mkdir(parents=True)
    (ep_dir / "blender_job.json").write_text(json.dumps(validated), encoding="utf-8")

    def _fake_animated_blender(argv: list[str], _timeout: float) -> tuple[int, str, str]:
        assert "--disable-autoexec" in argv
        out_dir = Path(argv[-1])
        out_dir.mkdir(parents=True, exist_ok=True)
        mp4 = out_dir / "beat_beat-01_3d.mp4"
        mid = out_dir / "beat_beat-01_mid.png"
        mp4.write_bytes(b"\x00\x00\x00\x20ftypisomANIMATED_3D_CLIP")
        mid.write_bytes(b"\x89PNG\r\n\x1a\nMID_FRAME")
        (out_dir / "blender_result.json").write_text(
            json.dumps(
                {
                    "status": "ok",
                    "episode_id": "ep-20261231-anim01",
                    "render_mode": "animation",
                    "shot_count": 1,
                    "shots": [
                        {
                            "beat_id": "beat-01",
                            "filename": mid.name,
                            "video_filename": mp4.name,
                            "media_path": str(mid),
                            "video_path": str(mp4),
                            "render_mode": "animation",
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
        gpu_lock_path=tmp_path / "no-lock" / "gpu.lock",
        runner=_fake_animated_blender,
    )
    assert done == ["ep-20261231-anim01"]
    res = json.loads((out_root / "ep-20261231-anim01" / "blender_result.json").read_text())
    assert res["shots"][0]["video_filename"] == "beat_beat-01_3d.mp4"
    assert res["shots"][0]["filename"] == "beat_beat-01_mid.png"


def test_phase13_voice_word_timestamps_beat_manifest_and_animated_3d_handoff(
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
        job_id="job-phase13-anim-1",
        channel_profile_id="tech_ai_explainers",
        source_kind="custom_prompt",
        concept_title="Inside a Turbofan Jet Engine Meltdown",
        concept_payload_json={"notes": "Cutaway compressor + turbine blades"},
        recipe_json={
            "mode": "generate",
            "target_format": "youtube_short",
            "studio_style": "zack_3d",
            "genre_pack": "mechanical-engineering",
            "render_mode": "animation",
            "production_mode": "full_autopilot",
            "requires_gpu": False,
        },
        status="queued",
        current_stage="queued",
        hook_candidates_json=[
            {
                "idx": 0,
                "archetype": "contrarian_stat",
                "text": "One loose turbine blade rips a jet engine apart in forty milliseconds.",
            }
        ],
        selected_hook_idx=0,
        owner_overrides_json={},
        created_by="owner",
    )
    session.add(job)
    session.commit()

    stop_flag = threading.Event()
    fake_kokoro = _FakeKokoroStudio()
    fake_master = b"\x00\x00\x00\x20ftypisomPHASE13_60FPS_MASTER"
    fake_proxy = b"\x00\x00\x00\x20ftypisomPHASE13_720P_PROXY"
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
                        (out_ep / vname).write_bytes(b"\x00\x00\x00\x20ftypisomCLIP3D")
                        (out_ep / mname).write_bytes(b"\x89PNG\r\n\x1a\nMID3D")
                        rendered.append(
                            {
                                "beat_id": bid,
                                "filename": mname,
                                "video_filename": vname,
                                "render_mode": "animation",
                            }
                        )
                    res_p.write_text(
                        json.dumps(
                            {
                                "status": "ok",
                                "episode_id": ep_id,
                                "render_mode": "animation",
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
                                "duration_sec": 30.0,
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
    safe_utc = datetime(2026, 12, 31, 4, 0, tzinfo=UTC)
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
            art_timeout_s=0.1,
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

    # 1. Verify beats_timing.json has word-level timestamps & BeatManifest was emitted
    bundle_dir = bundles_dir / finished.episode_id
    timings = json.loads((bundle_dir / "beats_timing.json").read_text(encoding="utf-8"))
    assert timings["schema_version"] == "1.2"
    assert len(timings["beats"][0]["word_timestamps"]) >= 4
    manifest = json.loads((bundle_dir / "beat_manifest.json").read_text(encoding="utf-8"))
    assert manifest["genre_pack"] == "mechanical-engineering"
    assert len(manifest["beats"]) >= 8

    # 2. Verify blender_job.json received genre_pack, render_mode="animation", motion_primitives
    assert len(seen_blender_jobs) == 1
    assert seen_blender_jobs[0]["genre_pack"] == "mechanical-engineering"
    assert seen_blender_jobs[0]["render_mode"] == "animation"
    assert len(seen_blender_jobs[0]["shots"][0]["motion_primitives"]) >= 1  # type: ignore[index]

    # 3. Verify render_job.json received animated blender_video_path + word_timestamps
    assert len(seen_render_jobs) == 1
    assert seen_render_jobs[0]["genre_pack"] == "mechanical-engineering"
    render_beats = seen_render_jobs[0]["beats"]
    assert any(b.get("blender_video_path", "").endswith("_3d.mp4") for b in render_beats)  # type: ignore[attr-defined]
    assert all(len(b.get("word_timestamps") or []) >= 1 for b in render_beats)  # type: ignore[attr-defined]

    # 4. Verify Episode row persisted Phase 13 metadata
    ep_row = session.scalars(
        select(Episode).where(Episode.episode_id == finished.episode_id)
    ).first()
    assert ep_row is not None
    assert ep_row.story_spec_json["genre_pack"] == "mechanical-engineering"
    assert ep_row.story_spec_json["render_metadata_json"]["animated_blender_clips_used"] >= 1
    assert ep_row.story_spec_json["render_metadata_json"]["word_synced_captions_burned"] is True

    # 5. Verify episode was deterministically indexed into the Concept Graph (vi_kg_nodes/edges)
    kg_nodes = list(session.scalars(select(ViKgNode)).all())
    kg_edges = list(session.scalars(select(ViKgEdge)).all())
    assert any(n.kind == "episode" and n.source_ref == finished.episode_id for n in kg_nodes)
    assert len(kg_edges) >= 2
