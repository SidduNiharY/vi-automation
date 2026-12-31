"""Tests for VSEC-39 commercial license and Content ID enforcer."""

from __future__ import annotations

import pytest

from tests.fakes import FAKE_SHA256, make_sample_story_spec
from vi_automation.compliance.licenses import (
    BannedLicenseError,
    validate_asset_provenance,
    validate_model_license,
    validate_story_spec_compliance,
)
from vi_automation.schemas.story_spec import AssetProvenance, TargetFormat


@pytest.mark.parametrize(
    ("model_id", "license_code"),
    [
        ("k2-fsa/OmniVoice", "CC-BY-NC-4.0"),
        ("Breeze-TTS-2", "Apache-2.0"),
        ("Llama-OuteTTS", "Apache-2.0"),
        ("Drama-3-GGUF", "Apache-2.0"),
        ("F5-TTS", "CC-BY-NC-4.0"),
        ("edge-tts", "MIT"),
        ("ElevenLabs Free", "COMMERCIAL-API"),
        ("facebook/musicgen-small", "CC-BY-NC-4.0"),
        ("AudioCraft", "MIT"),
        ("pixabay_audio", "CC0"),
        ("FLUX.1-dev", "Apache-2.0"),
        ("sdxl-turbo", "MIT"),
        ("depth-anything-v2-base", "CC-BY-NC-4.0"),
        ("depth-anything-v2-large", "CC-BY-NC-4.0"),
        ("depth-anything-v2-giant", "CC-BY-NC-4.0"),
        ("PuLID", "Apache-2.0"),
        ("InsightFace", "MIT"),
        ("IP-Adapter-FLUX", "Apache-2.0"),
        ("IP-Adapter-FaceID", "Apache-2.0"),
        ("Higgsfield Free", "COMMERCIAL-API"),
        ("Higgsfield Lite", "COMMERCIAL-API"),
        ("sora-2", "COMMERCIAL-API"),
        ("reddit_free", "COMMERCIAL-API"),
        ("pytrends", "Apache-2.0"),
        # Track 4 (U19) newly blocked models & non-commercial tiers
        ("hunyuanvideo", "Apache-2.0"),
        ("framepack-hunyuan", "Apache-2.0"),
        ("hallo2", "MIT"),
        ("jixiaozhong-sonic", "MIT"),
        ("sonic-lipsync", "Apache-2.0"),
        ("tripo-free", "COMMERCIAL-API"),
        ("tripo3d-free", "COMMERCIAL-API"),
        ("liveportrait-insightface", "MIT"),
        ("invideo", "COMMERCIAL-API"),
        # Phase 12 (U38) newly blocked non-commercial / restricted models & APIs
        ("flux-2-klein-9b", "Apache-2.0"),
        ("flux2-klein-9b", "Apache-2.0"),
        ("cogvideox-5b", "Apache-2.0"),
        ("skyreels-v2", "SKYWORK-COMMUNITY"),
        ("qwen-image-2-1", "Apache-2.0"),
        ("freesound-api", "CC0"),
        ("freesound-org-apiv2", "CC0"),
    ],
)
def test_banned_models_and_sources_raise(model_id: str, license_code: str) -> None:
    with pytest.raises(BannedLicenseError):
        validate_model_license(model_id, license_code)


def test_depth_anything_small_and_approved_licenses_pass() -> None:
    validate_model_license("Depth-Anything-V2-Small", "Apache-2.0")
    validate_model_license("Kokoro-82M-ONNX", "Apache-2.0")
    validate_model_license("ACE-Step-1.5-2B", "MIT")
    validate_model_license("FLUX.1-schnell", "Apache-2.0")
    validate_model_license("Parakeet-TDT-0.6B", "CC-BY-4.0")
    # U13 / U14 Studio-Quality Apache 2.0 & cleared stock video assets
    validate_model_license("z-image-turbo", "Apache-2.0")
    validate_model_license("flux-2-klein-4b", "Apache-2.0")
    validate_model_license("fun-cosyvoice3-0.5b", "Apache-2.0")
    validate_model_license("qwen3-tts", "Apache-2.0")
    validate_model_license("pexels-video", "PEXELS")
    validate_model_license("pixabay-video", "PIXABAY-VIDEO")
    # Track 4 (U19) approved commercial / conditional community codes
    validate_model_license("echomimic", "Apache-2.0")
    validate_model_license("musetalk", "MIT")
    validate_model_license("gemma4", "APACHE-2.0")
    validate_model_license("tripo-paid", "COMMERCIAL-API")
    validate_model_license("kling-paid", "COMMERCIAL-API")
    validate_model_license("veo-3.1", "COMMERCIAL-API")
    validate_model_license("ltx-2-distilled", "LTX-2-COMMUNITY")


@pytest.mark.parametrize(
    "banned_audio",
    ["pixabay_audio", "pixabay audio", "pixabay.com/music/test", "pixabay.com/sound-effects/hit"],
)
def test_pixabay_audio_variants_remain_blocked(banned_audio: str) -> None:
    with pytest.raises(BannedLicenseError):
        validate_model_license(banned_audio, "CC0")


def test_cc_by_sa_and_share_alike_raise() -> None:
    with pytest.raises(BannedLicenseError):
        validate_model_license("wikimedia-photo", "CC BY-SA 4.0")

    asset = AssetProvenance(
        asset_id="img-1",
        source_name="Wikimedia Commons",
        license_code="CC-BY-4.0",
        sha256=FAKE_SHA256,
        share_alike_required=True,
    )
    with pytest.raises(BannedLicenseError, match="share_alike_required"):
        validate_asset_provenance(asset)


def test_attribution_lines_emitted_for_cc_by_assets() -> None:
    asset = AssetProvenance(
        asset_id="img-ccby",
        source_name="Our World in Data",
        license_code="CC-BY-4.0",
        sha256=FAKE_SHA256,
        attribution_required=True,
        attribution_text="Chart by Our World in Data (CC BY 4.0)",
    )
    spec = make_sample_story_spec(media_assets=[asset])
    attributions = validate_story_spec_compliance(spec)
    assert attributions == ["Chart by Our World in Data (CC BY 4.0)"]


def test_short_over_60s_with_unverified_audio_blocked() -> None:
    bad_audio = AssetProvenance(
        asset_id="bgm-1",
        source_name="Unknown Track",
        license_code="CC0",
        sha256=FAKE_SHA256,
        is_audio=True,
        content_id_claim_free=False,
    )
    spec = make_sample_story_spec(
        target_formats=[TargetFormat.YOUTUBE_SHORT],
        duration_per_beat_s=25.0,
        all_audio_claim_free=True,
        media_assets=[bad_audio],
    )
    with pytest.raises(BannedLicenseError, match="claim-free"):
        validate_story_spec_compliance(spec)


@pytest.mark.parametrize(
    ("source_name", "source_url"),
    [
        ("Reddit", "https://www.reddit.com/r/tech"),
        ("Pixabay Music", "https://pixabay.com/music/ambient-123/"),
        ("Pixabay SFX", "https://pixabay.com/sound-effects/whoosh-1/"),
        ("Pixabay CDN", "https://cdn.pixabay.com/audio/2026/01/track.mp3"),
    ],
)
def test_reddit_and_pixabay_audio_urls_blocked(source_name: str, source_url: str) -> None:
    asset = AssetProvenance(
        asset_id="src-bad",
        source_name=source_name,
        source_url=source_url,
        license_code="CC-BY-4.0",
        sha256=FAKE_SHA256,
    )
    with pytest.raises(BannedLicenseError):
        validate_asset_provenance(asset)


def test_u38_incompetech_blocked_on_shorts_over_58s_only() -> None:
    incompetech = AssetProvenance(
        asset_id="bgm-incomp",
        source_name="Incompetech (Kevin MacLeod)",
        source_url="https://incompetech.com/music/royalty-free/track.mp3",
        license_code="CC-BY-4.0",
        sha256=FAKE_SHA256,
        is_audio=True,
        content_id_claim_free=True,
        attribution_required=True,
        attribution_text="Music by Kevin MacLeod (incompetech.com)",
    )
    # Short > 58s (3 beats * 20s = 60s) must raise BannedLicenseError
    long_short = make_sample_story_spec(
        target_formats=[TargetFormat.YOUTUBE_SHORT],
        duration_per_beat_s=20.0,
        all_audio_claim_free=True,
        media_assets=[incompetech],
    )
    with pytest.raises(BannedLicenseError, match="Content-ID-registered"):
        validate_story_spec_compliance(long_short)

    # Long-form 16:9 or short <= 58s remains permitted with attribution
    short_ok = make_sample_story_spec(
        target_formats=[TargetFormat.YOUTUBE_SHORT],
        duration_per_beat_s=15.0,
        all_audio_claim_free=True,
        media_assets=[incompetech],
    )
    assert validate_story_spec_compliance(short_ok) == ["Music by Kevin MacLeod (incompetech.com)"]
