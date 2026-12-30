"""Canonical StorySpec -> Multi-Format Compiler (VD12, U12 Audio-First, U17 60fps CFR)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from vi_automation.compliance.disclosure import evaluate_synthetic_disclosure
from vi_automation.compliance.licenses import validate_story_spec_compliance
from vi_automation.compliance.pacing import lint_story_pacing
from vi_automation.media.audio import AudioFirstTimeline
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

SHORTS_DEFAULT_FPS = 60
LONGFORM_DEFAULT_FPS = 30
SHORTS_INTERRUPT_MIN_INTERVAL_S = 1.8
SHORTS_INTERRUPT_MAX_INTERVAL_S = 3.0


class RenderFormatSpec(BaseModel):
    """Target canvas geometry and safe-zone constraints for one compiled render output."""

    model_config = ConfigDict(extra="forbid")

    target_format: TargetFormat
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    fps: int = Field(default=60, ge=24, le=60)
    aspect_ratio: str = Field(min_length=3)
    caption_y_max: int | None = None
    caption_x_min: int | None = None
    caption_x_max: int | None = None
    recomposed_natively: bool = True
    center_cropped: bool = False
    cfr_enforced: bool = True
    zero_video_seek_judder: bool = True


class PatternInterruptCue(BaseModel):
    """U12/U17 word-locked visual pattern interrupt scheduled every 1.8-3.0s on Shorts/Reels."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=1)
    timestamp_s: float = Field(ge=0.0)
    kind: Literal["emphasis_pop", "zoom_punch", "registry_ui_reveal", "beat_cut"]
    trigger_word: str | None = None


class AudioFirstCompilePlan(BaseModel):
    """U12/U17 audio-driven compilation plan locking beats to speech and matching 60fps CFR."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=1)
    format_spec: RenderFormatSpec
    timeline: AudioFirstTimeline
    pattern_interrupts: list[PatternInterruptCue] = Field(default_factory=list)
    source_clip_fps: list[int] = Field(default_factory=list)
    continuous_motion_coverage: float = Field(default=1.0, ge=1.0, le=1.0)
    max_interrupt_gap_s: float = Field(default=0.0, ge=0.0)

    @model_validator(mode="after")
    def _validate_matched_fps(self) -> AudioFirstCompilePlan:
        if self.format_spec.zero_video_seek_judder and self.source_clip_fps:
            mismatched = [f for f in self.source_clip_fps if f != self.format_spec.fps]
            if mismatched:
                raise ValueError(
                    f"U17 FPS mismatch: source clips {mismatched} do not match target "
                    f"CFR {self.format_spec.fps} fps (prevents <video> seek judder)."
                )
        return self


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
    audio_first_plan: AudioFirstCompilePlan | None = None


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


def _format_spec_for(
    target_format: TargetFormat,
    *,
    fps: int | None = None,
) -> RenderFormatSpec:
    if target_format == TargetFormat.YOUTUBE_LONG:
        resolved_fps = fps if fps is not None else LONGFORM_DEFAULT_FPS
        return RenderFormatSpec(
            target_format=target_format,
            width=1920,
            height=1080,
            fps=resolved_fps,
            aspect_ratio="16:9",
            recomposed_natively=True,
            center_cropped=False,
        )
    resolved_fps = fps if fps is not None else SHORTS_DEFAULT_FPS
    return RenderFormatSpec(
        target_format=target_format,
        width=1080,
        height=1920,
        fps=resolved_fps,
        aspect_ratio="9:16",
        caption_y_max=VERTICAL_CAPTION_MAX_Y,
        caption_x_min=VERTICAL_CAPTION_MIN_X,
        caption_x_max=VERTICAL_CAPTION_MAX_X,
        recomposed_natively=True,
        center_cropped=False,
    )


def build_audio_first_compile_plan(
    *,
    timeline: AudioFirstTimeline,
    fps: int | None = None,
    source_clip_fps: Sequence[int] = (),
    interrupt_interval_s: float = 2.4,
) -> AudioFirstCompilePlan:
    """U12/U17: Lock visual plan to audio-first beats, word-locked interrupts, and matched FPS."""
    is_short_target = timeline.target_format != TargetFormat.YOUTUBE_LONG
    in_bounds = (
        SHORTS_INTERRUPT_MIN_INTERVAL_S <= interrupt_interval_s <= (SHORTS_INTERRUPT_MAX_INTERVAL_S)
    )
    if is_short_target and not in_bounds:
        raise ValueError(
            f"Shorts/Reels interrupt_interval_s ({interrupt_interval_s}) must lie within "
            f"[{SHORTS_INTERRUPT_MIN_INTERVAL_S}, {SHORTS_INTERRUPT_MAX_INTERVAL_S}]s"
        )

    format_spec = _format_spec_for(timeline.target_format, fps=fps)
    cues: list[PatternInterruptCue] = []
    max_gap = 0.0
    last_interrupt_t = 0.0

    for beat in timeline.beats:
        # Beat cut / Frame-0 entry always counts as a visual interrupt anchor.
        cues.append(
            PatternInterruptCue(
                beat_id=beat.beat_id,
                timestamp_s=beat.start_s,
                kind="beat_cut",
                trigger_word=beat.words[0].word if beat.words else None,
            )
        )
        max_gap = max(max_gap, round(beat.start_s - last_interrupt_t, 4))
        last_interrupt_t = beat.start_s

        # Schedule word-locked emphasis pops first.
        for marker in sorted(beat.emphasis_markers, key=lambda m: m.global_start_s):
            if marker.global_start_s - last_interrupt_t >= 0.9:
                cues.append(
                    PatternInterruptCue(
                        beat_id=beat.beat_id,
                        timestamp_s=marker.global_start_s,
                        kind="emphasis_pop",
                        trigger_word=marker.word,
                    )
                )
                max_gap = max(max_gap, round(marker.global_start_s - last_interrupt_t, 4))
                last_interrupt_t = marker.global_start_s

        # Guarantee no Shorts/Reels gap exceeds `interrupt_interval_s` (1.8-3.0s) by inserting
        # word-locked zoom punches / UI reveals whenever speech spans longer than target cadence.
        if timeline.target_format != TargetFormat.YOUTUBE_LONG:
            while beat.end_s - last_interrupt_t > SHORTS_INTERRUPT_MAX_INTERVAL_S:
                target_t = round(last_interrupt_t + interrupt_interval_s, 4)
                # Lock onto nearest spoken word inside the beat if available.
                nearest_word = None
                if beat.words:
                    nearest_word = min(beat.words, key=lambda w: abs(w.start_s - target_t))
                    if last_interrupt_t + 0.8 <= nearest_word.start_s <= beat.end_s - 0.15:
                        target_t = nearest_word.start_s
                cues.append(
                    PatternInterruptCue(
                        beat_id=beat.beat_id,
                        timestamp_s=target_t,
                        kind="zoom_punch" if len(cues) % 2 == 0 else "registry_ui_reveal",
                        trigger_word=nearest_word.word if nearest_word else None,
                    )
                )
                max_gap = max(max_gap, round(target_t - last_interrupt_t, 4))
                last_interrupt_t = target_t

    max_gap = max(max_gap, round(timeline.total_duration_s - last_interrupt_t, 4))
    cues.sort(key=lambda c: c.timestamp_s)

    return AudioFirstCompilePlan(
        episode_id=timeline.episode_id,
        format_spec=format_spec,
        timeline=timeline,
        pattern_interrupts=cues,
        source_clip_fps=list(source_clip_fps),
        continuous_motion_coverage=1.0,
        max_interrupt_gap_s=round(max_gap, 4),
    )


class MultiFormatCompiler:
    """Compiles StorySpec into 16:9, standalone 9:16 (60fps default), & derived Shorts."""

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
        fps: int | None = None,
        audio_timeline: AudioFirstTimeline | None = None,
        source_clip_fps: Sequence[int] = (),
    ) -> MultiFormatCompilationResult:
        """Validate compliance/pacing/disk space and compile all target format manifests."""
        self.disk_guard.ensure_free_space(output_dir)

        attributions = validate_story_spec_compliance(spec)
        pacing_notes = lint_story_pacing(spec)
        disclosure = evaluate_synthetic_disclosure(spec)
        lut_preset = profile.color_lut_preset if profile is not None else "neutral-studio"

        long_form_manifest: CompiledRenderManifest | None = None
        standalone_vertical: list[CompiledRenderManifest] = []
        derived_shorts: list[CompiledRenderManifest] = []

        if TargetFormat.YOUTUBE_LONG in spec.target_formats:
            lf_plan = (
                build_audio_first_compile_plan(
                    timeline=audio_timeline,
                    fps=fps,
                    source_clip_fps=source_clip_fps,
                )
                if audio_timeline is not None
                and audio_timeline.target_format == TargetFormat.YOUTUBE_LONG
                else None
            )
            long_form_manifest = CompiledRenderManifest(
                episode_id=spec.episode_id,
                variant_id=f"{spec.episode_id}-16x9",
                format_spec=_format_spec_for(TargetFormat.YOUTUBE_LONG, fps=fps),
                is_derived_short=False,
                story_spec=spec,
                total_duration_s=(
                    lf_plan.timeline.total_duration_s if lf_plan else spec.total_duration_s
                ),
                attributions=attributions,
                pacing_notes=pacing_notes,
                color_lut_preset=lut_preset,
                disclosure_required=disclosure.youtube_contains_synthetic_media,
                audio_first_plan=lf_plan,
            )

        for vertical_fmt in (TargetFormat.YOUTUBE_SHORT, TargetFormat.INSTAGRAM_REEL):
            if vertical_fmt in spec.target_formats:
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

                v_plan = (
                    build_audio_first_compile_plan(
                        timeline=audio_timeline,
                        fps=fps,
                        source_clip_fps=source_clip_fps,
                    )
                    if audio_timeline is not None and audio_timeline.target_format == vertical_fmt
                    else None
                )
                standalone_vertical.append(
                    CompiledRenderManifest(
                        episode_id=spec.episode_id,
                        variant_id=f"{spec.episode_id}-{vertical_fmt.value}",
                        format_spec=_format_spec_for(vertical_fmt, fps=fps),
                        is_derived_short=False,
                        story_spec=vertical_spec,
                        total_duration_s=(
                            v_plan.timeline.total_duration_s
                            if v_plan
                            else vertical_spec.total_duration_s
                        ),
                        attributions=attributions,
                        pacing_notes=lint_story_pacing(vertical_spec),
                        color_lut_preset=lut_preset,
                        disclosure_required=disclosure.youtube_contains_synthetic_media,
                        audio_first_plan=v_plan,
                    )
                )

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
