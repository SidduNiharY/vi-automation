"""Canonical StorySpec and media provenance Pydantic v2 schemas."""

from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

VERTICAL_CAPTION_MAX_Y = 1248
VERTICAL_CAPTION_MIN_X = 120
VERTICAL_CAPTION_MAX_X = 888
SHORTS_MAX_DURATION_S = 180.0
SHORTS_CLAIM_FREE_THRESHOLD_S = 60.0

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class VisualGrammar(StrEnum):
    """Distinct visual presentation grammars used for anti-template rotation."""

    ARCHIFY_CHOREOGRAPHY = "archify_choreography"
    HYPERFRAMES_KINETIC = "hyperframes_kinetic"
    PARALLAX_25D = "parallax_25d"
    ARCHIVAL_BROLL = "archival_broll"
    AI_VIDEO_CLIP = "ai_video_clip"
    ANIMATED_MAP = "animated_map"
    PROCEDURAL_3D = "procedural_3d"


class TargetFormat(StrEnum):
    """Supported multi-format output targets compiled from a single StorySpec."""

    YOUTUBE_LONG = "youtube_long"
    YOUTUBE_SHORT = "youtube_short"
    INSTAGRAM_REEL = "instagram_reel"


class AssetProvenance(BaseModel):
    """Immutable provenance and commercial license metadata for any media/model asset."""

    model_config = ConfigDict(extra="forbid")

    asset_id: str = Field(min_length=1)
    source_name: str = Field(min_length=1)
    license_code: str = Field(min_length=1)
    source_url: str | None = None
    sha256: str = Field(min_length=64, max_length=64)
    commercial_cleared: bool = True
    share_alike_required: bool = False
    attribution_required: bool = False
    attribution_text: str | None = None
    is_audio: bool = False
    content_id_claim_free: bool = True
    is_synthetic_realistic: bool = False
    model_id: str | None = None

    @field_validator("sha256")
    @classmethod
    def _validate_sha256(cls, value: str) -> str:
        if not _SHA256_RE.match(value):
            raise ValueError("sha256 must be a 64-character hexadecimal digest")
        return value.lower()


class FactClaim(BaseModel):
    """Verified factual claim backed by verbatim quote and registrable domains."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1)
    statement: str = Field(min_length=1)
    verbatim_quote: str = Field(min_length=1)
    source_urls: list[str] = Field(min_length=1)
    registrable_domains: list[str] = Field(min_length=1)
    is_official_primary_source: bool = False
    verified_by: str = Field(min_length=1)
    flagged_untrusted: bool = False


class StoryProvenance(BaseModel):
    """Aggregate claims, assets, and disclosure flags attached to a StorySpec."""

    model_config = ConfigDict(extra="forbid")

    claims: list[FactClaim] = Field(default_factory=list)
    media_assets: list[AssetProvenance] = Field(default_factory=list)
    contains_realistic_synthetic_media: bool = False
    all_audio_claim_free: bool = True
    source_excerpts: list[str] = Field(default_factory=list)


class StoryBeat(BaseModel):
    """Single timeline beat compiled into Archify, HyperFrames, and voiceover tracks."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=1)
    order: int = Field(ge=0)
    narration_text: str = Field(min_length=1)
    duration_hint_s: float = Field(gt=0.0)
    visual_grammar: VisualGrammar
    speaker_id: str = Field(default="narrator", min_length=1)
    archify_spec_ref: str | None = None
    image_prompt: str | None = None
    asset_ids: list[str] = Field(default_factory=list)
    caption_y: int = Field(default=1120, ge=0, le=1920)
    caption_x_min: int = Field(default=120, ge=0, le=1080)
    caption_x_max: int = Field(default=888, ge=0, le=1080)
    caption_emphasis_words: list[str] = Field(default_factory=list)
    sfx_cue: str | None = None
    bgm_energy: float = Field(default=0.3, ge=0.0, le=1.0)
    has_opening_motion: bool = False
    pattern_interrupt: bool = False
    is_filler_intro: bool = False
    chapter_title: str | None = None
    # U11-U17 Studio-Quality Local SLM optional fields
    registry_block_id: str | None = None
    camera_motion: str | None = None
    delivery_cue: str | None = None
    speech_rate: float = Field(default=1.0, ge=0.80, le=1.25)
    image_prompt_styled: str | None = None
    sfx_cue_type: str | None = None
    visual_layers: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_caption_bounds(self) -> StoryBeat:
        if self.caption_x_min >= self.caption_x_max:
            raise ValueError(
                f"Beat {self.beat_id}: caption_x_min ({self.caption_x_min}) "
                f"must be less than caption_x_max ({self.caption_x_max})"
            )
        return self


class DerivedShortCandidate(BaseModel):
    """Self-contained vertical Short/Reel window derived from a Long-Form episode."""

    model_config = ConfigDict(extra="forbid")

    short_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    start_beat_id: str = Field(min_length=1)
    end_beat_id: str = Field(min_length=1)
    hook_narration: str = Field(min_length=1)
    payoff_cta: str = Field(min_length=1)
    estimated_duration_s: float = Field(gt=0.0, le=SHORTS_MAX_DURATION_S)
    seamless_loop: bool = False


class StorySpec(BaseModel):
    """Canonical multi-format episode specification validated before rendering."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.0")
    episode_id: str = Field(min_length=1)
    channel_profile_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    language_code: str = Field(default="en-US", min_length=2)
    target_formats: list[TargetFormat] = Field(min_length=1)
    narrative_archetype: str = Field(min_length=1)
    hook_archetype: str = Field(min_length=1)
    visual_grammar_plan: list[VisualGrammar] = Field(min_length=1)
    beats: list[StoryBeat] = Field(min_length=1)
    provenance: StoryProvenance
    derived_short_candidates: list[DerivedShortCandidate] = Field(default_factory=list)
    contains_realistic_synthetic_media: bool = False
    seamless_loop: bool = False
    require_factual_claims: bool = False

    @property
    def total_duration_s(self) -> float:
        return sum(beat.duration_hint_s for beat in self.beats)

    @property
    def distinct_visual_grammars(self) -> set[VisualGrammar]:
        return {beat.visual_grammar for beat in self.beats}

    @model_validator(mode="after")
    def _validate_spec_invariants(self) -> StorySpec:
        is_long_form = TargetFormat.YOUTUBE_LONG in self.target_formats
        min_grammars = 3 if is_long_form else 2
        if len(self.distinct_visual_grammars) < min_grammars:
            label = "Long-Form" if is_long_form else "Shorts/Reels"
            raise ValueError(
                f"{label} StorySpec requires >= {min_grammars} distinct visual grammars "
                f"(found {len(self.distinct_visual_grammars)}: "
                f"{sorted(g.value for g in self.distinct_visual_grammars)})"
            )

        targets_vertical = (
            TargetFormat.YOUTUBE_SHORT in self.target_formats
            or TargetFormat.INSTAGRAM_REEL in self.target_formats
            or bool(self.derived_short_candidates)
        )
        if targets_vertical:
            for beat in self.beats:
                if beat.caption_y > VERTICAL_CAPTION_MAX_Y:
                    raise ValueError(
                        f"Beat {beat.beat_id}: vertical caption_y={beat.caption_y} "
                        f"exceeds safe-zone max {VERTICAL_CAPTION_MAX_Y}"
                    )
                if (
                    beat.caption_x_min < VERTICAL_CAPTION_MIN_X
                    or beat.caption_x_max > VERTICAL_CAPTION_MAX_X
                ):
                    raise ValueError(
                        f"Beat {beat.beat_id}: vertical caption x range "
                        f"[{beat.caption_x_min}, {beat.caption_x_max}] must stay within "
                        f"[{VERTICAL_CAPTION_MIN_X}, {VERTICAL_CAPTION_MAX_X}]"
                    )

        # Reject any untrusted/flagged claims outright (CaMeL/VSEC-36 invariant).
        for claim in self.provenance.claims:
            if claim.flagged_untrusted:
                raise ValueError(
                    f"Claim {claim.claim_id} is flagged_untrusted and cannot enter StorySpec"
                )

        if self.require_factual_claims and not self.provenance.claims:
            raise ValueError("StorySpec with require_factual_claims=True must include >= 1 claim")

        # Validate derived short candidate references exist.
        beat_ids = {beat.beat_id for beat in self.beats}
        for candidate in self.derived_short_candidates:
            if candidate.start_beat_id not in beat_ids or candidate.end_beat_id not in beat_ids:
                raise ValueError(
                    f"DerivedShortCandidate {candidate.short_id} references unknown beat_id"
                )

        # Synthetic media disclosure cannot be downgraded relative to provenance.
        if (
            self.provenance.contains_realistic_synthetic_media
            and not self.contains_realistic_synthetic_media
        ):
            raise ValueError(
                "contains_realistic_synthetic_media cannot be False when provenance flag is True"
            )

        # Duration > 60s on standalone Shorts/Reels requires claim-free audio.
        standalone_vertical = not is_long_form and targets_vertical
        if (
            standalone_vertical
            and self.total_duration_s > SHORTS_CLAIM_FREE_THRESHOLD_S
            and not self.provenance.all_audio_claim_free
        ):
            raise ValueError(
                f"Standalone Short/Reel duration {self.total_duration_s:.1f}s > 60s requires "
                "all_audio_claim_free=True to prevent global Content ID blocks"
            )

        return self
