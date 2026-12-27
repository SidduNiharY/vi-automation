"""Tests for U1-U4 visuals and U6/U7 audio, alignment, foley bus, and BGM fallback guard."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.fakes import FAKE_SHA256
from vi_automation.compliance.licenses import BannedLicenseError
from vi_automation.media.audio import (
    AlignedTranscript,
    FoleyBusPlan,
    FoleyCue,
    KokoroVoiceBlendSynthesizer,
    WordTimestamp,
    enforce_hyperframes_bgm_override,
    format_voice_blend_spec,
    snap_cuts_to_beats,
    trim_dead_pauses,
)
from vi_automation.media.visuals import (
    DEPTH_ANYTHING_V2_SMALL_MODEL,
    MapWaypoint,
    build_animated_map_spec,
    build_depth_parallax_spec,
    build_manim_clip_spec,
    build_text_behind_subject_spec,
    get_channel_look_preset,
)
from vi_automation.schemas.profile import load_channel_profile
from vi_automation.schemas.story_spec import AssetProvenance

ROOT = Path(__file__).resolve().parents[2]
TECH_PROFILE = load_channel_profile(ROOT / "config" / "profiles" / "tech_ai_explainers.yaml")
SCIFI_PROFILE = load_channel_profile(ROOT / "config" / "profiles" / "scifi_original_shorts.yaml")


def test_visuals_depth_small_only_maps_matte_manim_and_presets() -> None:
    # Depth Anything V2 Small (24.8M, Apache 2.0) passes
    depth = build_depth_parallax_spec(
        source_image_path="assets/scene01.png",
        depth_map_path="assets/scene01_depth.png",
    )
    assert depth.model_id == DEPTH_ANYTHING_V2_SMALL_MODEL
    assert depth.hf_hub_offline is True
    assert depth.trust_remote_code is False

    # Base / Large / Giant MUST be blocked via VSEC-39
    for bad_model in (
        "depth-anything-v2-base",
        "depth-anything-v2-large",
        "depth-anything-v2-giant",
    ):
        with pytest.raises(BannedLicenseError):
            build_depth_parallax_spec(
                source_image_path="assets/a.png",
                depth_map_path="assets/d.png",
                model_id=bad_model,
                license_code="Apache-2.0",
            )

    # U2 text-behind-subject matte spec
    matte = build_text_behind_subject_spec(
        subject_image_path="assets/subject.png",
        background_image_path="assets/bg.png",
        headline_text="ZERO TRUST",
        depth_parallax=depth,
    )
    assert matte.matte_license_code == "Apache-2.0"

    # U1 offline animated map rejects remote URLs (VSEC-06)
    map_spec = build_animated_map_spec(
        scene_id="map-01",
        waypoints=[MapWaypoint(label="London", lon=-0.1276, lat=51.5072)],
    )
    assert map_spec.offline_only is True
    with pytest.raises(ValueError, match="VSEC-06"):
        build_animated_map_spec(
            scene_id="map-bad",
            waypoints=[MapWaypoint(label="NYC", lon=-74.0, lat=40.7)],
            topojson_asset_path="https://tiles.example.com/world.topo.json",
        )

    # U3 Manim (MIT) spec
    manim = build_manim_clip_spec(
        scene_class="AttentionFlowScene",
        script_path="scenes/attention.py",
        output_mp4="clips/attention.mp4",
    )
    assert manim.license_code == "MIT"

    # U4 Channel looks match channel-looks.json
    for preset_name in ("cobalt-studio", "warm-archival", "amber-cinema", "neutral-studio"):
        preset = get_channel_look_preset(preset_name)
        assert preset.preset_name == preset_name
        assert "contrast" in preset.adjustments


class _FakeKokoroBackend:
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
        output_wav.write_bytes(b"RIFF_KOKORO_WAV")
        return output_wav


async def test_audio_kokoro_blend_alignment_beats_pauses_foley_and_bgm_override(
    tmp_path: Path,
) -> None:
    # VSEC-19 offline enforcement
    with pytest.raises(ValueError, match="VSEC-19"):
        KokoroVoiceBlendSynthesizer(_FakeKokoroBackend(), trust_remote_code=True)

    backend = _FakeKokoroBackend()
    synth = KokoroVoiceBlendSynthesizer(backend)
    wav_narrator = await synth.synthesize("Hello world", tmp_path / "vo.wav", TECH_PROFILE)
    assert wav_narrator.exists()
    assert backend.calls[0][1] == format_voice_blend_spec(TECH_PROFILE, "narrator")

    # Multi-speaker resolution (U6)
    await synth.synthesize("Signal lost", tmp_path / "pilot.wav", SCIFI_PROFILE, speaker_id="pilot")
    assert backend.calls[1][1] == "af_nicole"

    # Parakeet TDT 0.6B alignment + U7 pause trimming (>0.35s -> 0.20s)
    words = [
        WordTimestamp(word="First", start_s=0.0, end_s=0.40),
        WordTimestamp(word="sentence", start_s=0.45, end_s=0.90),
        WordTimestamp(
            word="Next", start_s=1.80, end_s=2.10
        ),  # 0.90s dead pause -> trimmed to 0.20s!
    ]
    transcript = AlignedTranscript(
        engine_id="parakeet-tdt-0.6b",
        license_code="CC-BY-4.0",
        words=words,
        total_duration_s=2.10,
    )
    trimmed, saved = trim_dead_pauses(transcript.words, trigger_gap_s=0.35, target_gap_s=0.20)
    assert saved == pytest.approx(0.70, abs=1e-4)
    assert trimmed[2].start_s == pytest.approx(1.10, abs=1e-4)

    # U7 beat-sync cut snapping
    snapped = snap_cuts_to_beats(
        [1.05, 2.40, 3.92], [0.0, 1.0, 2.0, 3.0, 4.0], max_snap_window_s=0.18
    )
    assert snapped == [1.0, 2.4, 4.0]

    # U7 CC0 foley bus validates commercial claim-free audio
    clean_sfx = AssetProvenance(
        asset_id="sfx-whoosh-1",
        source_name="openverse",
        license_code="CC0",
        sha256=FAKE_SHA256,
        is_audio=True,
        content_id_claim_free=True,
    )
    plan = FoleyBusPlan(
        episode_id="ep-1",
        cues=[FoleyCue(cue_id="c1", timestamp_s=1.0, asset=clean_sfx)],
    )
    assert len(plan.cues) == 1

    bad_sfx = clean_sfx.model_copy(update={"source_name": "pixabay_audio"})
    with pytest.raises(ValidationError, match="VSEC-39"):
        FoleyCue(cue_id="c-bad", timestamp_s=1.0, asset=bad_sfx)

    # VSEC-39 HyperFrames unauthenticated MusicGen fallback & nested banned model override!
    enforce_hyperframes_bgm_override({"provider": "local", "bgm": {"mode": "none"}})
    with pytest.raises(BannedLicenseError):
        enforce_hyperframes_bgm_override({"provider": "local", "bgm": {"mode": "auto"}})
    with pytest.raises(BannedLicenseError):
        enforce_hyperframes_bgm_override(
            {"provider": "local", "bgm": {"mode": "generate", "model": "musicgen-small"}}
        )
    # Nested banned model or license inside voice/fallback dicts must also be caught!
    with pytest.raises(BannedLicenseError):
        enforce_hyperframes_bgm_override(
            {
                "voice": {"engine": "kokoro-onnx", "fallback": "OmniVoice"},
                "bgm": {"mode": "none"},
            }
        )
    with pytest.raises(BannedLicenseError):
        enforce_hyperframes_bgm_override(
            {
                "voice": {"engine": "kokoro-onnx", "license": "CC-BY-NC-4.0"},
                "bgm": {"mode": "none"},
            }
        )
    # Tier 2 lyria-4 permitted ONLY when allow_cloud_ai=True
    with pytest.raises(BannedLicenseError):
        enforce_hyperframes_bgm_override(
            {"bgm": {"mode": "generate", "provider": "lyria-4"}},
            allow_cloud_ai=False,
        )
    enforce_hyperframes_bgm_override(
        {"bgm": {"mode": "generate", "provider": "lyria-4"}},
        allow_cloud_ai=True,
    )
