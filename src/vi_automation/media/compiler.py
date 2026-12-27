"""Canonical StorySpec -> Multi-Format Compiler (VD12: 16:9, standalone 9:16, derived Shorts)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from vi_automation.compliance.disclosure import evaluate_synthetic_disclosure
from vi_automation.compliance.licenses import validate_story_spec_compliance
from vi_automation.compliance.pacing import lint_story_pacing
from vi_automation.schemas.profile import ChannelProfile
from vi_automation.schemas.story_spec import (
    VERTICAL_CAPTION_MAX_X,
    VERTICAL_CAPTION_MAX_Y,
    VERTICAL_CAPTION_MIN_X,
    DerivedShortCandidate,
    StoryBeat,
    StorySpec,
    TargetFormat,
    VisualGrammar,
)
from vi_automation.security.disk_guard import DEFAULT_MIN_FREE_DISK_GB, DiskStatus, check_disk_space
from vi_automation.settings import get_settings


class RenderFormatSpec(BaseModel):
    """Target canvas geometry and safe-zone constraints for one compiled render output."""

    model_config = ConfigDict(extra="forbid")

    target_format: TargetFormat
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    fps: int = Field(default=30, ge=24, le=60)
    aspect_ratio: str = Field(min_length=3)
    caption_y_max: int | None = None
    caption_x_min: int | None = None
    caption_x_max: int | None = None
    recomposed_natively: bool = True
    center_cropped: bool = False


class CompiledRenderManifest(BaseModel):
    """Self-contained multi-format render manifest emitted for HyperFrames / Archify."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=1)
    variant_id: str = Field(min_length=1)
    format_spec: RenderFormatSpec
    is_derived_short: bool = False
    story_spec: StorySpec
    total_duration_s: float = Field(gt=0.0)
    attributions: list[str] = Field(default_factory=list)
    pacing_notes: list[str] = Field(default_factory=list)
    color_lut_preset: str = Field(default="neutral-studio")
    disclosure_required: bool = False


class MultiFormatCompilationResult(BaseModel):
    """Full compilation output for a canonical StorySpec."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str
    long_form: CompiledRenderManifest | None = None
    standalone_vertical: list[CompiledRenderManifest] = Field(default_factory=list)
    derived_shorts: list[CompiledRenderManifest] = Field(default_factory=list)

    @property
    def all_manifests(self) -> list[CompiledRenderManifest]:
        items: list[CompiledRenderManifest] = []
        if self.long_form is not None:
            items.append(self.long_form)
        items.extend(self.standalone_vertical)
        items.extend(self.derived_shorts)
        return items


class DiskGuard:
    """Object-oriented G1 disk-space guard enforcing >= 25 GB free before rendering."""

    def __init__(
        self,
        *,
        min_free_gb: int | None = None,
        usage_fn: Callable[[Path], Any] | None = None,
    ) -> None:
        self.min_free_gb = (
            min_free_gb if min_free_gb is not None else get_settings().min_free_disk_gb
        )
        if self.min_free_gb < 1:
            self.min_free_gb = DEFAULT_MIN_FREE_DISK_GB
        self._usage_fn = usage_fn

    def ensure_free_space(self, path: Path) -> DiskStatus:
        """Raise InsufficientDiskSpaceError if free space at `path` is below threshold."""
        target = path if path.exists() else path.parent
        if not target.exists():
            target = Path(".")
        return check_disk_space(
            target,
            min_free_gb=self.min_free_gb,
            usage_fn=self._usage_fn,
            raise_on_low=True,
        )


def _clamp_vertical_beat(beat: StoryBeat, *, order: int, is_first: bool = False) -> StoryBeat:
    """Re-compose a beat natively for 9:16 vertical safe zones (never center-cropped)."""
    safe_y = min(beat.caption_y, VERTICAL_CAPTION_MAX_Y)
    safe_x_min = max(beat.caption_x_min, VERTICAL_CAPTION_MIN_X)
    safe_x_max = min(beat.caption_x_max, VERTICAL_CAPTION_MAX_X)
    if safe_x_min >= safe_x_max:
        safe_x_min = VERTICAL_CAPTION_MIN_X
        safe_x_max = VERTICAL_CAPTION_MAX_X
    # Ensure derived short beats respect Shorts U8 max static gap (<= 7.0s per beat).
    capped_duration = min(beat.duration_hint_s, 6.5)
    return beat.model_copy(
        update={
            "order": order,
            "duration_hint_s": capped_duration,
            "caption_y": safe_y,
            "caption_x_min": safe_x_min,
            "caption_x_max": safe_x_max,
            "has_opening_motion": True if is_first else beat.has_opening_motion,
            "is_filler_intro": False if is_first else beat.is_filler_intro,
            "pattern_interrupt": True if not is_first else beat.pattern_interrupt,
        }
    )


def _format_spec_for(target_format: TargetFormat, *, fps: int = 30) -> RenderFormatSpec:
    if target_format == TargetFormat.YOUTUBE_LONG:
        return RenderFormatSpec(
            target_format=target_format,
            width=1920,
            height=1080,
            fps=fps,
            aspect_ratio="16:9",
            recomposed_natively=True,
            center_cropped=False,
        )
    return RenderFormatSpec(
        target_format=target_format,
        width=1080,
        height=1920,
        fps=fps,
        aspect_ratio="9:16",
        caption_y_max=VERTICAL_CAPTION_MAX_Y,
        caption_x_min=VERTICAL_CAPTION_MIN_X,
        caption_x_max=VERTICAL_CAPTION_MAX_X,
        recomposed_natively=True,
        center_cropped=False,
    )


class MultiFormatCompiler:
    """Compiles a validated StorySpec into 16:9, standalone 9:16, and 3-5 derived 9:16 manifests."""

    def __init__(self, *, disk_guard: DiskGuard | None = None) -> None:
        self.disk_guard = disk_guard or DiskGuard()

    def _build_derived_short_spec(
        self,
        parent: StorySpec,
        candidate: DerivedShortCandidate,
    ) -> StorySpec:
        ordered_beats = sorted(parent.beats, key=lambda b: b.order)
        id_to_index = {b.beat_id: idx for idx, b in enumerate(ordered_beats)}
        start_idx = id_to_index[candidate.start_beat_id]
        end_idx = id_to_index[candidate.end_beat_id]
        if start_idx > end_idx:
            start_idx, end_idx = end_idx, start_idx

        slice_beats = ordered_beats[start_idx : end_idx + 1]
        recomposed_beats: list[StoryBeat] = []

        # Frame-0 vertical hook beat (always has_opening_motion=True, distinct visual grammar).
        first_slice_grammar = slice_beats[0].visual_grammar
        hook_grammar = (
            VisualGrammar.HYPERFRAMES_KINETIC
            if first_slice_grammar != VisualGrammar.HYPERFRAMES_KINETIC
            else VisualGrammar.PARALLAX_25D
        )
        recomposed_beats.append(
            StoryBeat(
                beat_id=f"{candidate.short_id}-hook",
                order=0,
                narration_text=candidate.hook_narration,
                duration_hint_s=2.5,
                visual_grammar=hook_grammar,
                speaker_id=slice_beats[0].speaker_id,
                caption_y=1100,
                caption_x_min=VERTICAL_CAPTION_MIN_X,
                caption_x_max=VERTICAL_CAPTION_MAX_X,
                has_opening_motion=True,
                pattern_interrupt=False,
                is_filler_intro=False,
            )
        )

        for offset, beat in enumerate(slice_beats, start=1):
            recomposed_beats.append(
                _clamp_vertical_beat(
                    beat.model_copy(update={"beat_id": f"{candidate.short_id}-{beat.beat_id}"}),
                    order=offset,
                    is_first=False,
                )
            )

        # Payoff / CTA closing beat (choosing a contrasting grammar to guarantee >= 2 grammars).
        payoff_grammar = (
            VisualGrammar.ARCHIFY_CHOREOGRAPHY
            if recomposed_beats[-1].visual_grammar != VisualGrammar.ARCHIFY_CHOREOGRAPHY
            else VisualGrammar.HYPERFRAMES_KINETIC
        )
        recomposed_beats.append(
            StoryBeat(
                beat_id=f"{candidate.short_id}-payoff",
                order=len(recomposed_beats),
                narration_text=candidate.payoff_cta,
                duration_hint_s=3.5,
                visual_grammar=payoff_grammar,
                speaker_id=slice_beats[-1].speaker_id,
                caption_y=1140,
                caption_x_min=VERTICAL_CAPTION_MIN_X,
                caption_x_max=VERTICAL_CAPTION_MAX_X,
                has_opening_motion=False,
                pattern_interrupt=True,
                is_filler_intro=False,
            )
        )

        return StorySpec(
            schema_version=parent.schema_version,
            episode_id=f"{parent.episode_id}-{candidate.short_id}",
            channel_profile_id=parent.channel_profile_id,
            title=candidate.title,
            language_code=parent.language_code,
            target_formats=[TargetFormat.YOUTUBE_SHORT, TargetFormat.INSTAGRAM_REEL],
            narrative_archetype=parent.narrative_archetype,
            hook_archetype=f"derived:{parent.hook_archetype}",
            visual_grammar_plan=[b.visual_grammar for b in recomposed_beats],
            beats=recomposed_beats,
            provenance=parent.provenance,
            derived_short_candidates=[],
            contains_realistic_synthetic_media=parent.contains_realistic_synthetic_media,
            seamless_loop=candidate.seamless_loop,
            require_factual_claims=parent.require_factual_claims,
        )

    def compile(
        self,
        spec: StorySpec,
        *,
        output_dir: Path,
        profile: ChannelProfile | None = None,
        fps: int = 30,
    ) -> MultiFormatCompilationResult:
        """Validate compliance/pacing/disk space and compile all target format manifests."""
        # G1: Hard stop if NVMe free space < 25 GB.
        self.disk_guard.ensure_free_space(output_dir)

        # VSEC-39 & U8 pre-render compliance checks.
        attributions = validate_story_spec_compliance(spec)
        pacing_notes = lint_story_pacing(spec)
        disclosure = evaluate_synthetic_disclosure(spec)
        lut_preset = profile.color_lut_preset if profile is not None else "neutral-studio"

        long_form_manifest: CompiledRenderManifest | None = None
        standalone_vertical: list[CompiledRenderManifest] = []
        derived_shorts: list[CompiledRenderManifest] = []

        if TargetFormat.YOUTUBE_LONG in spec.target_formats:
            long_form_manifest = CompiledRenderManifest(
                episode_id=spec.episode_id,
                variant_id=f"{spec.episode_id}-16x9",
                format_spec=_format_spec_for(TargetFormat.YOUTUBE_LONG, fps=fps),
                is_derived_short=False,
                story_spec=spec,
                total_duration_s=spec.total_duration_s,
                attributions=attributions,
                pacing_notes=pacing_notes,
                color_lut_preset=lut_preset,
                disclosure_required=disclosure.youtube_contains_synthetic_media,
            )

        for vertical_fmt in (TargetFormat.YOUTUBE_SHORT, TargetFormat.INSTAGRAM_REEL):
            if vertical_fmt in spec.target_formats:
                # Re-compose beats natively for vertical safe zones if parent is also long-form.
                if long_form_manifest is not None:
                    vertical_beats = [
                        _clamp_vertical_beat(b, order=idx, is_first=(idx == 0))
                        for idx, b in enumerate(sorted(spec.beats, key=lambda item: item.order))
                    ]
                    vertical_spec = spec.model_copy(
                        update={
                            "target_formats": [vertical_fmt],
                            "beats": vertical_beats,
                            "derived_short_candidates": [],
                        }
                    )
                else:
                    vertical_spec = spec
                standalone_vertical.append(
                    CompiledRenderManifest(
                        episode_id=spec.episode_id,
                        variant_id=f"{spec.episode_id}-{vertical_fmt.value}",
                        format_spec=_format_spec_for(vertical_fmt, fps=fps),
                        is_derived_short=False,
                        story_spec=vertical_spec,
                        total_duration_s=vertical_spec.total_duration_s,
                        attributions=attributions,
                        pacing_notes=lint_story_pacing(vertical_spec),
                        color_lut_preset=lut_preset,
                        disclosure_required=disclosure.youtube_contains_synthetic_media,
                    )
                )

        # Auto-derive 3-5 vertical Shorts/Reels from derived_short_candidates[].
        for candidate in spec.derived_short_candidates:
            derived_spec = self._build_derived_short_spec(spec, candidate)
            derived_attr = validate_story_spec_compliance(derived_spec)
            derived_notes = lint_story_pacing(derived_spec)
            derived_disclosure = evaluate_synthetic_disclosure(derived_spec)
            derived_shorts.append(
                CompiledRenderManifest(
                    episode_id=spec.episode_id,
                    variant_id=f"{spec.episode_id}-{candidate.short_id}-9x16",
                    format_spec=_format_spec_for(TargetFormat.YOUTUBE_SHORT, fps=fps),
                    is_derived_short=True,
                    story_spec=derived_spec,
                    total_duration_s=derived_spec.total_duration_s,
                    attributions=derived_attr,
                    pacing_notes=derived_notes,
                    color_lut_preset=lut_preset,
                    disclosure_required=derived_disclosure.youtube_contains_synthetic_media,
                )
            )

        return MultiFormatCompilationResult(
            episode_id=spec.episode_id,
            long_form=long_form_manifest,
            standalone_vertical=standalone_vertical,
            derived_shorts=derived_shorts,
        )
