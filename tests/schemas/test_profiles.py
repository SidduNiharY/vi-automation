"""Tests for starter channel profile YAML configs."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from vi_automation.schemas.profile import (
    JitterMinutes,
    SourcingMode,
    VoiceBlendComponent,
    VoiceBlendConfig,
    load_channel_profile,
)

PROFILES_DIR = Path(__file__).resolve().parent.parent.parent / "config" / "profiles"


def test_all_three_starter_profiles_load_with_autopublish_disabled() -> None:
    expected = [
        "tech_ai_explainers.yaml",
        "history_psych_stories.yaml",
        "scifi_original_shorts.yaml",
    ]
    for filename in expected:
        profile = load_channel_profile(PROFILES_DIR / filename)
        assert profile.language_code == "en-US"
        assert profile.autopublish_enabled is False
        assert profile.max_8gram_overlap == 0.15
        assert 15 <= profile.jitter_minutes.min_minutes <= profile.jitter_minutes.max_minutes <= 45
        assert abs(sum(c.weight for c in profile.voice_blend.components) - 1.0) <= 0.01


def test_scifi_profile_is_airgapped_sourcing_mode() -> None:
    profile = load_channel_profile(PROFILES_DIR / "scifi_original_shorts.yaml")
    assert profile.sourcing_mode == SourcingMode.LOCAL_LORE_AIRGAPPED
    assert "ai_core" in profile.voice_blend.speaker_map


def test_voice_blend_rejects_invalid_weight_sum() -> None:
    with pytest.raises(ValidationError, match=r"sum to 1\.0"):
        VoiceBlendConfig(
            models=["Kokoro-82M-ONNX"],
            components=[
                VoiceBlendComponent(voice_id="af_heart", weight=0.5),
                VoiceBlendComponent(voice_id="af_bella", weight=0.2),
            ],
        )


def test_jitter_rejects_inverted_bounds() -> None:
    with pytest.raises(ValidationError, match="cannot exceed"):
        JitterMinutes(min_minutes=45, max_minutes=15)
