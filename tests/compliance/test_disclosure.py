"""Tests for synthetic-media disclosure evaluator."""

from __future__ import annotations

from tests.fakes import FAKE_SHA256, make_sample_story_spec
from vi_automation.compliance.disclosure import evaluate_synthetic_disclosure
from vi_automation.schemas.story_spec import AssetProvenance, VisualGrammar


def test_non_synthetic_spec_requires_no_disclosure() -> None:
    spec = make_sample_story_spec(contains_realistic_synthetic_media=False)
    decision = evaluate_synthetic_disclosure(spec)
    assert decision.youtube_contains_synthetic_media is False
    assert decision.instagram_is_ai_generated is False


def test_realistic_asset_or_ai_video_triggers_disclosure() -> None:
    asset = AssetProvenance(
        asset_id="hero-clip",
        source_name="higgsfield-api",
        model_id="higgsfield-api",
        license_code="COMMERCIAL-API",
        sha256=FAKE_SHA256,
        is_synthetic_realistic=True,
    )
    spec = make_sample_story_spec(
        grammars=[VisualGrammar.AI_VIDEO_CLIP, VisualGrammar.HYPERFRAMES_KINETIC],
        media_assets=[asset],
    )
    decision = evaluate_synthetic_disclosure(spec)
    assert decision.youtube_contains_synthetic_media is True
    assert decision.instagram_is_ai_generated is True
    assert any("ai_video_clip" in r for r in decision.reasons)
