"""Channel profile configuration schemas and YAML loader."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from vi_automation.schemas.story_spec import TargetFormat, VisualGrammar


class SourcingMode(StrEnum):
    """Permitted story-sourcing mode for a channel profile."""

    OFFICIAL_APIS_AND_VAULT = "official_apis_and_vault"
    ARCHIVE_AND_CURATED = "archive_and_curated"
    LOCAL_LORE_AIRGAPPED = "local_lore_airgapped"


class VoiceBlendComponent(BaseModel):
    """Single voice embedding weight used in U6 blended channel narration."""

    model_config = ConfigDict(extra="forbid")

    voice_id: str = Field(min_length=1)
    weight: float = Field(gt=0.0, le=1.0)


class VoiceBlendConfig(BaseModel):
    """Signature blended narration config and optional multi-speaker mapping."""

    model_config = ConfigDict(extra="forbid")

    engine: str = Field(default="kokoro-onnx", min_length=1)
    license_code: str = Field(default="Apache-2.0", min_length=1)
    models: list[str] = Field(min_length=1)
    components: list[VoiceBlendComponent] = Field(min_length=1)
    speaker_map: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_weights(self) -> VoiceBlendConfig:
        total = sum(item.weight for item in self.components)
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"voice_blend component weights must sum to 1.0 (got {total:.4f})")
        return self


class WarmupCadence(BaseModel):
    """Channel warm-up publish caps protecting new accounts from spam throttling."""

    model_config = ConfigDict(extra="forbid")

    max_longform_per_week: int = Field(ge=0, le=14)
    max_shorts_per_week: int = Field(ge=0, le=28)
    max_daily_uploads: int = Field(ge=1, le=5)
    ramp_weeks: int = Field(default=4, ge=1, le=16)


class JitterMinutes(BaseModel):
    """Randomized scheduling jitter window (default +/- 15..45 minutes)."""

    model_config = ConfigDict(extra="forbid")

    min_minutes: int = Field(default=15, ge=0, le=120)
    max_minutes: int = Field(default=45, ge=0, le=120)

    @model_validator(mode="after")
    def _validate_range(self) -> JitterMinutes:
        if self.min_minutes > self.max_minutes:
            raise ValueError(
                f"jitter_minutes.min_minutes ({self.min_minutes}) cannot exceed "
                f"max_minutes ({self.max_minutes})"
            )
        return self


class ChannelProfile(BaseModel):
    """Configuration defining niche, voice blend, pacing, and safety gates per channel."""

    model_config = ConfigDict(extra="forbid")

    profile_id: str = Field(min_length=1)
    display_name: str = Field(min_length=1)
    language_code: str = Field(default="en-US", min_length=2)
    niche: str = Field(min_length=1)
    default_formats: list[TargetFormat] = Field(min_length=1)
    allowed_visual_grammars: list[VisualGrammar] = Field(min_length=2)
    sourcing_mode: SourcingMode
    voice_preset: str = Field(min_length=1)
    voice_blend: VoiceBlendConfig
    warmup_cadence: WarmupCadence
    jitter_minutes: JitterMinutes = Field(default_factory=JitterMinutes)
    color_lut_preset: str = Field(default="neutral-studio", min_length=1)
    max_8gram_overlap: float = Field(default=0.15, ge=0.0, le=1.0)
    autopublish_enabled: bool = False


def load_channel_profile(path: Path) -> ChannelProfile:
    """Load and strictly validate a YAML channel profile file."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Channel profile {path} must contain a YAML mapping")
    return ChannelProfile.model_validate(raw)
