"""Unit tests for Studio V2 upgrades U12, U13, U14, U15, and U17 in src/vi_automation/media/."""

from __future__ import annotations

import struct
from collections import namedtuple
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.fakes import FAKE_SHA256, make_sample_story_spec
from vi_automation.compliance.licenses import BannedLicenseError
from vi_automation.media.audio import (
    AlignedTranscript,
    AudioFirstTimelineBuilder,
    BeatAudioInput,
    FunCosyVoice3Adapter,
    KokoroVoiceBlendSynthesizer,
    MicroFoleyPlanner,
    MultiSpeakerVoiceSynthesizer,
    Qwen3TTSAdapter,
    WordTimestamp,
    trim_dead_pauses,
)
from vi_automation.media.compiler import (
    DiskGuard,
    MultiFormatCompiler,
    RenderFormatSpec,
    build_audio_first_compile_plan,
)
from vi_automation.media.mastering import (
    OverlayTrackSegment,
    build_cfr60_hardware_postpass_command,
    build_ffmpeg_track_composite_command,
)
from vi_automation.media.qa_probe import (
    FiveLayerQAGate,
    VisualCritiqueReport,
    VisualDefect,
    VLMVisualCritic,
    apply_visual_critique_patches,
    has_faststart_moov_before_mdat,
    parse_ffprobe_json,
    parse_hyperframes_check_json,
)
from vi_automation.media.visuals import (
    MfluxMacSpec,
    ThreeLayerSceneSpec,
    ZImageTurboSpec,
    load_curated_registry_ui_blocks,
)
from vi_automation.schemas.profile import load_channel_profile
from vi_automation.schemas.story_spec import (
    AssetProvenance,
    StoryBeat,
    TargetFormat,
    VisualGrammar,
)

_DiskUsage = namedtuple("_DiskUsage", ["total", "used", "free"])
ROOT = Path(__file__).resolve().parents[2]
TECH_PROFILE = load_channel_profile(ROOT / "config" / "profiles" / "tech_ai_explainers.yaml")
SCIFI_PROFILE = load_channel_profile(ROOT / "config" / "profiles" / "scifi_original_shorts.yaml")


class _FakeKokoro:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def synthesize_blend(
        self,
        *,
        text: str,
        voice_spec: str,
        output_wav: Path,
        sample_rate: int = 24000,
    ) -> Path:
        self.calls.append((text, voice_spec))
        output_wav.write_bytes(b"RIFF_KOKORO")
        return output_wav


class _FakeExpressiveBackend:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def synthesize_expressive(
        self,
        *,
        text: str,
        speaker_id: str,
        voice_spec: str,
        delivery_cue: str,
        speech_rate: float,
        output_wav: Path,
        reference_wav: Path | None = None,
    ) -> Path:
        self.calls.append(
            {
                "text": text,
                "speaker_id": speaker_id,
                "voice_spec": voice_spec,
                "delivery_cue": delivery_cue,
                "speech_rate": speech_rate,
                "reference_wav": str(reference_wav) if reference_wav else None,
            }
        )
        output_wav.write_bytes(b"RIFF_EXPRESSIVE")
        return output_wav


def _write_fake_mp4(path: Path) -> Path:
    ftyp = struct.pack(">I4s", 16, b"ftyp") + b"isom\x00\x00\x02\x00"
    moov = struct.pack(">I4s", 16, b"moov") + b"\x00" * 8
    mdat = struct.pack(">I4s", 24, b"mdat") + b"\x11" * 16
    path.write_bytes(ftyp + moov + mdat)
    return path


def _cc0_sfx(asset_id: str) -> AssetProvenance:
    return AssetProvenance(
        asset_id=asset_id,
        source_name="openverse",
        license_code="CC0",
        sha256=FAKE_SHA256,
        is_audio=True,
        content_id_claim_free=True,
    )


def test_u12_format_aware_pause_trimming_and_audio_first_timeline() -> None:
    words = [
        WordTimestamp(word="Zero", start_s=0.0, end_s=0.25),
        WordTimestamp(word="trust", start_s=0.65, end_s=0.95),  # 0.40s gap
        WordTimestamp(word="sandboxes", start_s=1.55, end_s=2.00),  # 0.60s gap
    ]

    # Shorts profile trims >0.22s -> 0.12s (trims both 0.40s and 0.60s gaps!)
    s_words, s_saved = trim_dead_pauses(words, format_profile="shorts")
    assert s_saved == pytest.approx((0.40 - 0.12) + (0.60 - 0.12), abs=1e-4)
    assert s_words[1].start_s == pytest.approx(0.37, abs=1e-4)

    # Long-form profile trims >0.45s -> 0.25s (keeps 0.40s natural breath, trims only 0.60s!)
    lf_words, lf_saved = trim_dead_pauses(words, format_profile="long_form")
    assert lf_saved == pytest.approx(0.60 - 0.25, abs=1e-4)
    assert lf_words[1].start_s == pytest.approx(0.65, abs=1e-4)

    builder = AudioFirstTimelineBuilder()
    timeline = builder.build(
        episode_id="ep-u12",
        target_format=TargetFormat.YOUTUBE_SHORT,
        beat_inputs=[
            BeatAudioInput(
                beat_id="b0",
                wav_path="voice/b0.wav",
                raw_duration_s=2.20,
                transcript=AlignedTranscript(words=words, total_duration_s=2.00),
                emphasis_words=["trust"],
                sfx_cue_type="riser",
            ),
            BeatAudioInput(
                beat_id="b1",
                wav_path="voice/b1.wav",
                raw_duration_s=4.20,
                transcript=AlignedTranscript(
                    words=[
                        WordTimestamp(word="Next", start_s=0.0, end_s=0.4),
                        WordTimestamp(word="layer", start_s=1.8, end_s=2.2),
                        WordTimestamp(word="locks", start_s=3.5, end_s=4.0),
                    ],
                    total_duration_s=4.0,
                ),
                emphasis_words=["locks"],
                sfx_cue_type="whoosh",
            ),
        ],
        music_beat_times_s=[1.0, 1.35, 2.0, 3.0, 4.0],
    )
    assert timeline.pause_profile == "shorts"
    assert len(timeline.beats) == 2
    assert timeline.total_seconds_trimmed > 0.5
    assert timeline.beats[0].start_s == 0.0
    assert timeline.beats[1].start_s == timeline.beats[0].end_s
    assert timeline.beats[0].emphasis_markers[0].word == "trust"

    # U12 + U17 AudioFirstCompilePlan locks 60fps CFR and inserts word-locked interrupts
    plan = build_audio_first_compile_plan(
        timeline=timeline,
        source_clip_fps=[60, 60],
    )
    assert plan.format_spec.fps == 60
    assert plan.continuous_motion_coverage == 1.0
    assert plan.max_interrupt_gap_s <= 3.0
    assert len(plan.pattern_interrupts) >= 3

    # Mismatched 30fps clip inside 60fps target is rejected to prevent Chromium <video> judder
    with pytest.raises(ValueError, match="U17 FPS mismatch"):
        build_audio_first_compile_plan(timeline=timeline, source_clip_fps=[30, 60])


async def test_u14_multi_speaker_router_cosyvoice3_qwen3_and_micro_foley(tmp_path: Path) -> None:
    kokoro_backend = _FakeKokoro()
    kokoro = KokoroVoiceBlendSynthesizer(kokoro_backend)
    expressive_backend = _FakeExpressiveBackend()
    cosy = FunCosyVoice3Adapter(
        expressive_backend,
        reference_voices={"narrator": tmp_path / "ref_narrator.wav"},
    )
    qwen = Qwen3TTSAdapter(expressive_backend, model_id="Qwen3-TTS-1.7B")
    assert qwen.license_code == "Apache-2.0"

    router = MultiSpeakerVoiceSynthesizer(kokoro=kokoro, expressive_adapter=cosy)

    b0 = StoryBeat(
        beat_id="b0",
        order=0,
        narration_text="Stop trusting raw RSS feeds.",
        duration_hint_s=3.0,
        visual_grammar=VisualGrammar.PARALLAX_25D,
        speaker_id="narrator",
        delivery_cue="urgent_hook",
        speech_rate=1.08,
        has_opening_motion=True,
    )
    b1 = StoryBeat(
        beat_id="b1",
        order=1,
        narration_text="Here is the counter-example.",
        duration_hint_s=3.0,
        visual_grammar=VisualGrammar.HYPERFRAMES_KINETIC,
        speaker_id="analyst",
        delivery_cue="neutral",
        speech_rate=0.96,
        pattern_interrupt=True,
    )

    outputs = await router.synthesize_episode([b0, b1], tmp_path / "vo", TECH_PROFILE)
    assert len(outputs) == 2
    assert outputs[0].engine_id == "Fun-CosyVoice3-0.5B-2512"
    assert outputs[0].delivery_cue == "urgent_hook"
    assert outputs[0].speech_rate == 1.08
    assert outputs[1].engine_id == "kokoro-onnx"
    assert outputs[1].speaker_id == "analyst"
    assert outputs[1].voice_spec == "am_fenrir"

    # Qwen3TTSAdapter VSEC-19 offline enforcement
    with pytest.raises(ValueError, match="VSEC-19"):
        Qwen3TTSAdapter(expressive_backend, trust_remote_code=True)

    # MicroFoleyPlanner validates CC0 assets and rejects Pixabay Audio
    planner = MicroFoleyPlanner(
        {
            "riser": _cc0_sfx("sfx-riser"),
            "whoosh": _cc0_sfx("sfx-whoosh"),
            "ui_click": _cc0_sfx("sfx-click"),
            "low_hit": _cc0_sfx("sfx-hit"),
        }
    )
    timeline = AudioFirstTimelineBuilder().build(
        episode_id="ep-foley",
        target_format=TargetFormat.INSTAGRAM_REEL,
        beat_inputs=[
            BeatAudioInput(
                beat_id="b0",
                wav_path="b0.wav",
                raw_duration_s=2.0,
                transcript=AlignedTranscript(words=[]),
                sfx_cue_type="riser",
            ),
            BeatAudioInput(
                beat_id="b1",
                wav_path="b1.wav",
                raw_duration_s=2.0,
                transcript=AlignedTranscript(words=[]),
                sfx_cue_type="ui_click",
            ),
        ],
    )
    plan = planner.plan_for_timeline(timeline)
    assert [c.cue_type for c in plan.cues] == ["riser", "ui_click"]

    with pytest.raises(BannedLicenseError):
        MicroFoleyPlanner(
            {
                "whoosh": AssetProvenance(
                    asset_id="bad-sfx",
                    source_name="pixabay_audio",
                    license_code="CC0",
                    sha256=FAKE_SHA256,
                    is_audio=True,
                    content_id_claim_free=True,
                )
            }
        )


def test_u13_z_image_turbo_mflux_and_three_layer_scene_vsec39() -> None:
    z_spec = ZImageTurboSpec(
        prompt="Close-up engineer inspecting a glowing fiber-optic rack, 35mm cinematic lighting",
        steps=9,
        cfg_scale=1.0,
    )
    assert z_spec.license_code == "Apache-2.0"
    assert z_spec.cfg_scale == 1.0

    # VSEC-39 rejects PuLID, InsightFace, IP-Adapter-FaceID, FLUX.1-dev
    for banned in ("PuLID-v1", "InsightFace-buffalo", "IP-Adapter-FaceID-Plus", "FLUX.1-dev"):
        with pytest.raises((BannedLicenseError, ValidationError)):
            ZImageTurboSpec(prompt="portrait", ip_adapter_model_id=banned)
        with pytest.raises((BannedLicenseError, ValidationError)):
            ZImageTurboSpec(prompt="portrait", model_id=banned)

    mflux = MfluxMacSpec(prompt="Editorial portrait in obsidian studio")
    assert mflux.model_id == "flux-2-klein-4b"
    assert mflux.quantize_bits == 4
    with pytest.raises((BannedLicenseError, ValidationError)):
        MfluxMacSpec(prompt="test", model_id="FLUX.1-dev")

    # Curated registry UI kit loaded from packages/media-runner/presets/registry-ui-kit.json
    blocks = load_curated_registry_ui_blocks()
    assert "frame-macos-notification" in blocks
    assert "caption-clip-wipe" in blocks

    scene = ThreeLayerSceneSpec(
        scene_id="s01",
        background_asset_path="assets/b01-human.png",
        background_kind="human_photo",
        background_model_id="z-image-turbo-gguf-q4-k-m",
        ui_registry_block_id="frame-macos-notification",
        ui_headline="ZERO TRUST BREACH BLOCKED",
        foreground_cutout_path="assets/b01-cutout.png",
    )
    assert scene.continuous_motion_coverage == 1.0

    # Unknown / raw CSS block rejected
    with pytest.raises(ValidationError, match="U13 violation"):
        ThreeLayerSceneSpec(
            scene_id="s-bad",
            background_asset_path="assets/b01.png",
            ui_registry_block_id="custom-raw-css-box",
            ui_headline="BAD",
            foreground_cutout_path="assets/fg.png",
        )


def test_u17_compiler_defaults_60fps_shorts_and_hardware_postpass_and_composite(
    tmp_path: Path,
) -> None:
    assert (
        RenderFormatSpec(
            target_format=TargetFormat.YOUTUBE_SHORT,
            width=1080,
            height=1920,
            aspect_ratio="9:16",
        ).fps
        == 60
    )

    spec = make_sample_story_spec(
        episode_id="ep-short-60",
        target_formats=[TargetFormat.YOUTUBE_SHORT],
    )
    guard = DiskGuard(
        min_free_gb=25,
        usage_fn=lambda _p: _DiskUsage(500 * 1024**3, 300 * 1024**3, 200 * 1024**3),
    )
    res = MultiFormatCompiler(disk_guard=guard).compile(spec, output_dir=tmp_path)
    assert res.standalone_vertical[0].format_spec.fps == 60

    # Hardware 60fps CFR post-pass (NVENC, VideoToolbox, libx264) with LUT/grain/vignette
    nvenc_cmd = build_cfr60_hardware_postpass_command(
        tmp_path / "in.mp4",
        tmp_path / "out.mp4",
        encoder="h264_nvenc",
        lut3d_cube_path=tmp_path / "cobalt.cube",
        grain_strength=4,
        vignette_angle=0.35,
        video_bitrate_mbps=10,
    )
    assert "-fps_mode" in nvenc_cmd and nvenc_cmd[nvenc_cmd.index("-fps_mode") + 1] == "cfr"
    assert "-r" in nvenc_cmd and nvenc_cmd[nvenc_cmd.index("-r") + 1] == "60"
    assert "h264_nvenc" in nvenc_cmd
    assert "-movflags" in nvenc_cmd and "+faststart" in nvenc_cmd
    assert "-map_metadata" in nvenc_cmd and nvenc_cmd[nvenc_cmd.index("-map_metadata") + 1] == "0"
    vf_str = nvenc_cmd[nvenc_cmd.index("-vf") + 1]
    assert "lut3d=" in vf_str and "noise=" in vf_str and "vignette=" in vf_str

    vt_cmd = build_cfr60_hardware_postpass_command(
        tmp_path / "in.mp4",
        tmp_path / "out-mac.mp4",
        encoder="h264_videotoolbox",
    )
    assert "h264_videotoolbox" in vt_cmd and "-allow_sw" in vt_cmd

    # Native FFmpeg track composite replacing Chromium <video> seek
    comp_cmd = build_ffmpeg_track_composite_command(
        tmp_path / "base.mp4",
        [
            OverlayTrackSegment(
                clip_path=str(tmp_path / "archify.mp4"),
                start_s=6.0,
                end_s=14.0,
                x_px=124,
                y_px=512,
                width_px=652,
                height_px=380,
            )
        ],
        tmp_path / "composited.mp4",
        encoder="h264_nvenc",
        fps=60,
    )
    fc_str = comp_cmd[comp_cmd.index("-filter_complex") + 1]
    assert "overlay=x=124:y=512:enable='between(t,6.0000,14.0000)'" in fc_str
    assert "-fps_mode" in comp_cmd and "cfr" in comp_cmd


async def test_u15_vlm_visual_critic_bounded_2_retry_autopatcher_and_v2_qa_bar(
    tmp_path: Path,
) -> None:
    spec = make_sample_story_spec(
        episode_id="ep-vlm-1",
        target_formats=[TargetFormat.YOUTUBE_SHORT],
    )

    class _HealingVLMBackend:
        def __init__(self) -> None:
            self.calls = 0

        async def inspect_review_sheets(
            self,
            *,
            episode_id: str,
            review_beats_image: Path,
            review_phone_image: Path | None,
            temperature: float = 0.1,
        ) -> VisualCritiqueReport:
            self.calls += 1
            if self.calls == 1:
                return VisualCritiqueReport(
                    episode_id=episode_id,
                    hook_visual_punch_score=5,
                    defects=[
                        VisualDefect(
                            beat_id="b0",
                            severity="high",
                            category="safe_zone_overlap",
                            description="Caption drifts near bottom rail",
                            patch_directive="adjust_safe_y",
                            patch_params={"target_y": 1100},
                        ),
                        VisualDefect(
                            beat_id="b0",
                            severity="medium",
                            category="excess_whitespace",
                            description="Hero subject too small",
                            patch_directive="regenerate_hero_image",
                        ),
                    ],
                    passed=False,
                )
            return VisualCritiqueReport(
                episode_id=episode_id,
                hook_visual_punch_score=9,
                defects=[],
                passed=True,
            )

    async def _fake_render(_spec: object, attempt: int) -> tuple[Path, Path]:
        b = tmp_path / f"beats-{attempt}.jpg"
        p = tmp_path / f"phone-{attempt}.jpg"
        b.write_bytes(b"jpg")
        p.write_bytes(b"jpg")
        return b, p

    critic = VLMVisualCritic(_HealingVLMBackend(), max_retries=2)
    patched_spec, report, applied = await critic.critique_and_repair(
        spec, render_review_sheets=_fake_render
    )
    assert report.passed is True
    assert report.retry_attempt == 1
    assert report.human_review_required is False
    assert patched_spec.beats[0].caption_y == 1100
    assert any("adjust_safe_y->1100" in p for p in applied)
    assert any("regenerate_hero_image" in p for p in applied)

    # Persistent failure halts at max 2 retries and flags human_review_required=True
    class _AlwaysFailVLMBackend:
        async def inspect_review_sheets(
            self,
            *,
            episode_id: str,
            review_beats_image: Path,
            review_phone_image: Path | None,
            temperature: float = 0.1,
        ) -> VisualCritiqueReport:
            return VisualCritiqueReport(
                episode_id=episode_id,
                hook_visual_punch_score=4,
                defects=[
                    VisualDefect(
                        beat_id="b0",
                        severity="high",
                        category="text_clipping",
                        description="Headline clipped",
                        patch_directive="scale_font",
                        patch_params={"scale_factor": 0.9},
                    )
                ],
                passed=False,
            )

    strict_critic = VLMVisualCritic(_AlwaysFailVLMBackend(), max_retries=2)
    _, failed_report, _ = await strict_critic.critique_and_repair(
        spec, render_review_sheets=_fake_render
    )
    assert failed_report.passed is False
    assert failed_report.retry_attempt == 2
    assert failed_report.human_review_required is True

    # Direct apply_visual_critique_patches test
    patched2, log2 = apply_visual_critique_patches(spec, failed_report)
    assert patched2.beats[0].caption_y < spec.beats[0].caption_y
    assert any("scale_font" in item for item in log2)

    # Studio V2 QA bar enforces Shorts max_silence_s <= 0.25, cfr_60fps, and Layer 6 VLM critique
    mp4 = _write_fake_mp4(tmp_path / "v2.mp4")
    hf_ok = parse_hyperframes_check_json({"passed": True, "errors": []})
    ff_v2 = parse_ffprobe_json(
        {
            "format": {"duration": "36.0"},
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": "h264",
                    "pix_fmt": "yuv420p",
                    "width": 1080,
                    "height": 1920,
                    "r_frame_rate": "60/1",
                    "avg_frame_rate": "60/1",
                },
                {
                    "codec_type": "audio",
                    "codec_name": "aac",
                    "sample_rate": "48000",
                    "bit_rate": "192000",
                },
            ],
        },
        lufs_integrated=-14.0,
        true_peak_dbtp=-1.1,
        max_silence_s=0.18,
        faststart_enabled=has_faststart_moov_before_mdat(mp4),
    )

    gate = FiveLayerQAGate()
    qa_pass = gate.evaluate_from_probes(
        spec=spec,
        mp4_path=mp4,
        hyperframes_check=hf_ok,
        ffprobe_metrics=ff_v2,
        vlm_critique=report,
        enforce_studio_v2_bar=True,
    )
    assert qa_pass.passed is True
    assert any(c.layer == "layer6_vlm_critic" and c.passed for c in qa_pass.checks)
    assert any(c.name == "cfr_60fps" and c.passed for c in qa_pass.checks)

    # Exceeding 0.25s silence on Shorts fails Studio V2 bar
    qa_bad_silence = gate.evaluate_from_probes(
        spec=spec,
        mp4_path=mp4,
        hyperframes_check=hf_ok,
        ffprobe_metrics=ff_v2.model_copy(update={"max_silence_s": 0.40}),
        vlm_critique=report,
        enforce_studio_v2_bar=True,
    )
    assert qa_bad_silence.passed is False

    # 30fps fails cfr_60fps check under Studio V2 bar
    qa_bad_fps = gate.evaluate_from_probes(
        spec=spec,
        mp4_path=mp4,
        hyperframes_check=hf_ok,
        ffprobe_metrics=ff_v2.model_copy(update={"fps": 30.0}),
        vlm_critique=report,
        enforce_studio_v2_bar=True,
    )
    assert qa_bad_fps.passed is False
