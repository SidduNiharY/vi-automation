"""Programmatic synthetic-media disclosure evaluator (YouTube & Instagram)."""

from __future__ import annotations

from dataclasses import dataclass

from vi_automation.schemas.story_spec import StorySpec, VisualGrammar


@dataclass(frozen=True, slots=True)
class DisclosureDecision:
    """Platform disclosure flags derived deterministically from StorySpec provenance."""

    youtube_contains_synthetic_media: bool
    instagram_is_ai_generated: bool
    reasons: tuple[str, ...]


def evaluate_synthetic_disclosure(spec: StorySpec) -> DisclosureDecision:
    """Determine whether YouTube/Instagram AI-disclosure flags must be enabled."""
    reasons: list[str] = []

    if spec.contains_realistic_synthetic_media:
        reasons.append("story_spec.contains_realistic_synthetic_media=True")
    if spec.provenance.contains_realistic_synthetic_media:
        reasons.append("provenance.contains_realistic_synthetic_media=True")

    for asset in spec.provenance.media_assets:
        if asset.is_synthetic_realistic:
            reasons.append(f"asset:{asset.asset_id}:is_synthetic_realistic=True")

    if any(beat.visual_grammar == VisualGrammar.AI_VIDEO_CLIP for beat in spec.beats):
        # AI video clips trigger disclosure when any photorealistic asset or top-level flag is set,
        # or conservatively whenever explicitly declared as AI video clip.
        reasons.append("visual_grammar:ai_video_clip_present")

    required = bool(reasons)
    return DisclosureDecision(
        youtube_contains_synthetic_media=required,
        instagram_is_ai_generated=required,
        reasons=tuple(reasons),
    )
