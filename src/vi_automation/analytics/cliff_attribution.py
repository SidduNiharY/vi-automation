"""U22 Per-Beat Retention Cliff Attribution aligning 100-bin YT/IG curves to StoryBeats."""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from vi_automation.analytics.clients import RetentionCurveBin
from vi_automation.schemas.story_spec import StoryBeat

CliffTag = Literal["hook_cliff", "mid_drop", "rewatch_spike", "stable"]

HOOK_WINDOW_S = 3.0
HOOK_WATCH_RATIO_THRESHOLD = 0.72
IG_HOOK_SKIP_RATE_THRESHOLD = 0.35
MID_DROP_SIGMA_MULTIPLIER = 2.0
MID_DROP_REL_PERF_THRESHOLD = 0.40


@dataclass(frozen=True, slots=True)
class BeatCliffAttribution:
    """Retention attribution and cliff classification for one StoryBeat window."""

    beat_id: str
    beat_index: int
    start_s: float
    end_s: float
    retention_start_ratio: float
    retention_end_ratio: float
    drop_velocity_per_s: float
    relative_perf_avg: float | None
    cliff_tag: CliffTag
    visual_grammar: str | None = None
    registry_block_id: str | None = None


def _interpolate_watch_ratio(bins: Sequence[RetentionCurveBin], target_ratio: float) -> float:
    """Linearly interpolate `audience_watch_ratio` at `target_ratio` in [0.0, 1.0]."""
    if not bins:
        return 1.0
    t = max(0.0, min(1.0, target_ratio))
    if t <= bins[0].elapsed_ratio:
        return bins[0].audience_watch_ratio
    if t >= bins[-1].elapsed_ratio:
        return bins[-1].audience_watch_ratio

    for idx in range(len(bins) - 1):
        left = bins[idx]
        right = bins[idx + 1]
        if left.elapsed_ratio <= t <= right.elapsed_ratio:
            span = right.elapsed_ratio - left.elapsed_ratio
            if span <= 1e-9:
                return right.audience_watch_ratio
            alpha = (t - left.elapsed_ratio) / span
            return left.audience_watch_ratio + alpha * (
                right.audience_watch_ratio - left.audience_watch_ratio
            )
    return bins[-1].audience_watch_ratio


def _avg_relative_perf(
    bins: Sequence[RetentionCurveBin],
    start_ratio: float,
    end_ratio: float,
) -> float | None:
    vals = [
        b.relative_retention_performance
        for b in bins
        if b.relative_retention_performance is not None
        and (
            (start_ratio == 0.0 and start_ratio <= b.elapsed_ratio <= end_ratio)
            or (start_ratio > 0.0 and start_ratio < b.elapsed_ratio <= end_ratio)
        )
    ]
    if vals:
        return sum(vals) / len(vals)
    # Fallback to nearest bin with relative performance if narrow beat fell between bins.
    mid = 0.5 * (start_ratio + end_ratio)
    candidates = [b for b in bins if b.relative_retention_performance is not None]
    if not candidates:
        return None
    nearest = min(candidates, key=lambda b: abs(b.elapsed_ratio - mid))
    return nearest.relative_retention_performance


def attribute_beat_retention_cliffs(
    beats: Sequence[StoryBeat],
    curve_bins: Sequence[RetentionCurveBin],
    *,
    total_duration_s: float | None = None,
    ig_reels_skip_rate: float | None = None,
) -> list[BeatCliffAttribution]:
    """Align 100-bin retention curve to StoryBeat spans and classify cliff tags (U22).

    Classification rules:
    - `hook_cliff`: beat overlaps `t <= 3.0s` AND (`watch_ratio(min(3s, end)/T) < 0.72`
      OR `ig_reels_skip_rate > 0.35`).
    - `rewatch_spike`: `drop_velocity_per_s < 0.0` (retention climbed during the beat).
    - `mid_drop`: post-hook beat where `drop_velocity_per_s > median + 2.0 * sigma`
      AND (`relative_perf_avg is None` or `relative_perf_avg < 0.40`).
    - `stable`: otherwise.
    """
    if not beats:
        return []

    ordered = sorted(beats, key=lambda b: b.order)
    sorted_bins = sorted(curve_bins, key=lambda b: b.elapsed_ratio)
    duration_total = total_duration_s or sum(b.duration_hint_s for b in ordered)
    if duration_total <= 0.0:
        raise ValueError("total_duration_s must be > 0.0")

    spans: list[tuple[StoryBeat, int, float, float, float, float, float, float | None]] = []
    cursor = 0.0
    for idx, beat in enumerate(ordered):
        start_s = cursor
        end_s = min(duration_total, cursor + beat.duration_hint_s)
        cursor = end_s
        beat_dur = max(1e-6, end_s - start_s)

        start_ratio = start_s / duration_total
        end_ratio = end_s / duration_total

        ret_start = _interpolate_watch_ratio(sorted_bins, start_ratio)
        ret_end = _interpolate_watch_ratio(sorted_bins, end_ratio)
        drop_vel = (ret_start - ret_end) / beat_dur
        rel_perf = _avg_relative_perf(sorted_bins, start_ratio, end_ratio)
        spans.append((beat, idx, start_s, end_s, ret_start, ret_end, drop_vel, rel_perf))

    # Compute median and population stdev of drop velocities across post-hook beats
    # (excluding the 0-3s hook drop so steep hook churn doesn't mask mid-episode cliffs).
    post_hook_velocities = [item[6] for item in spans if item[2] >= HOOK_WINDOW_S]
    velocities = post_hook_velocities if len(post_hook_velocities) >= 2 else [i[6] for i in spans]
    med_vel = statistics.median(velocities)
    if len(velocities) >= 2:
        mean_v = sum(velocities) / len(velocities)
        sigma_vel = math.sqrt(sum((v - mean_v) ** 2 for v in velocities) / len(velocities))
    else:
        sigma_vel = 0.0
    mid_drop_threshold = med_vel + MID_DROP_SIGMA_MULTIPLIER * sigma_vel

    # Evaluate hook watch ratio at t = min(3.0s, total_duration_s).
    hook_probe_ratio = min(HOOK_WINDOW_S, duration_total) / duration_total
    hook_watch_at_3s = _interpolate_watch_ratio(sorted_bins, hook_probe_ratio)
    ig_hook_failed = (
        ig_reels_skip_rate is not None and ig_reels_skip_rate > IG_HOOK_SKIP_RATE_THRESHOLD
    )

    attributions: list[BeatCliffAttribution] = []
    for beat, idx, start_s, end_s, ret_start, ret_end, drop_vel, rel_perf in spans:
        is_hook_beat = start_s < HOOK_WINDOW_S
        tag: CliffTag = "stable"

        if is_hook_beat and (hook_watch_at_3s < HOOK_WATCH_RATIO_THRESHOLD or ig_hook_failed):
            tag = "hook_cliff"
        elif drop_vel < -1e-6:
            tag = "rewatch_spike"
        elif (
            not is_hook_beat
            and sigma_vel > 0.0
            and drop_vel > mid_drop_threshold
            and (rel_perf is None or rel_perf < MID_DROP_REL_PERF_THRESHOLD)
        ):
            tag = "mid_drop"

        attributions.append(
            BeatCliffAttribution(
                beat_id=beat.beat_id,
                beat_index=idx,
                start_s=round(start_s, 4),
                end_s=round(end_s, 4),
                retention_start_ratio=round(ret_start, 6),
                retention_end_ratio=round(ret_end, 6),
                drop_velocity_per_s=round(drop_vel, 6),
                relative_perf_avg=round(rel_perf, 6) if rel_perf is not None else None,
                cliff_tag=tag,
                visual_grammar=beat.visual_grammar.value,
                registry_block_id=beat.registry_block_id,
            )
        )

    return attributions
