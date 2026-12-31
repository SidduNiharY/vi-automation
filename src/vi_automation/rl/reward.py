"""U23 Dual Reward Shaping: Instant Pre-Publish R_proxy & Delayed Post-Publish R_real."""

from __future__ import annotations

import math
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from vi_automation.schemas.publish import Platform

DEFAULT_PROXY_WEIGHTS: dict[str, float] = {
    "hook_judge": 0.25,
    "vlm_visual_punch": 0.25,
    "pacing_sync": 0.20,
    "human_elo": 0.30,
}


def _clamp01(value: float) -> float:
    return min(1.0, max(0.0, float(value)))


class ProxyRewardInput(BaseModel):
    """Instant pre-publish signals scored at render/review time before platform upload."""

    model_config = ConfigDict(extra="forbid")

    hook_judge_score_10: float = Field(ge=0.0, le=10.0)
    vlm_visual_punch_10: float = Field(ge=0.0, le=10.0)
    pacing_sync_score: float = Field(ge=0.0, le=1.0)
    human_elo_norm: float = Field(default=0.5, ge=0.0, le=1.0)


class ProxyRewardBreakdown(BaseModel):
    """Decomposed R_proxy components persisted in episode_trajectories.proxy_reward_json."""

    model_config = ConfigDict(extra="forbid")

    hook_judge: float = Field(ge=0.0, le=1.0)
    vlm_visual_punch: float = Field(ge=0.0, le=1.0)
    pacing_sync: float = Field(ge=0.0, le=1.0)
    human_elo: float = Field(ge=0.0, le=1.0)
    scalar: float = Field(ge=0.0, le=1.0)


class RealRewardInput(BaseModel):
    """Delayed post-publish ground-truth platform metrics at T+24h, T+7d, or T+28d."""

    model_config = ConfigDict(extra="forbid")

    platform: Platform
    average_view_percentage: float = Field(ge=0.0)
    views: int = Field(ge=0)
    subscribers_gained: int = Field(default=0, ge=0)
    # Shorts / Reels specific
    skip_rate_3s: float | None = Field(default=None, ge=0.0, le=1.0)
    saved: int = Field(default=0, ge=0)
    shares: int = Field(default=0, ge=0)
    reach: int | None = Field(default=None, ge=0)
    relative_retention_30pct: float | None = Field(default=None, ge=0.0, le=1.0)
    # Long-Form specific
    average_view_duration_s: float | None = Field(default=None, ge=0.0)
    target_duration_s: float = Field(default=480.0, gt=0.0)
    watch_ratio_30s: float | None = Field(default=None, ge=0.0, le=1.5)
    estimated_revenue_usd: float | None = Field(default=None, ge=0.0)


def compute_proxy_reward(
    signals: ProxyRewardInput,
    *,
    weights: dict[str, float] | None = None,
) -> ProxyRewardBreakdown:
    """Compute bounded [0, 1] pre-publish proxy reward R_proxy (06 §5.2)."""
    w = weights or DEFAULT_PROXY_WEIGHTS
    total_w = sum(w.values())
    if total_w <= 0.0:
        raise ValueError("Proxy reward weights must sum to > 0.0")

    hook = _clamp01(signals.hook_judge_score_10 / 10.0)
    vlm = _clamp01(signals.vlm_visual_punch_10 / 10.0)
    pacing = _clamp01(signals.pacing_sync_score)
    elo = _clamp01(signals.human_elo_norm)

    raw = (
        w.get("hook_judge", 0.25) * hook
        + w.get("vlm_visual_punch", 0.25) * vlm
        + w.get("pacing_sync", 0.20) * pacing
        + w.get("human_elo", 0.30) * elo
    ) / total_w

    return ProxyRewardBreakdown(
        hook_judge=round(hook, 6),
        vlm_visual_punch=round(vlm, 6),
        pacing_sync=round(pacing, 6),
        human_elo=round(elo, 6),
        scalar=round(_clamp01(raw), 6),
    )


def compute_real_short_reward(metrics: RealRewardInput) -> float:
    """Compute Shorts/Reels ground-truth R_real:
    0.35*AVP + 0.25*(1-skip_3s) + 0.20*save_share + 0.10*relRet_30% + 0.10*sub_conv.
    """
    norm_avp = _clamp01(metrics.average_view_percentage / 100.0)
    hook_hold = _clamp01(1.0 - (metrics.skip_rate_3s if metrics.skip_rate_3s is not None else 0.25))
    denom_reach = max(1, metrics.reach or metrics.views)
    save_share = _clamp01(((metrics.saved + metrics.shares) / denom_reach) / 0.08)
    rel_ret = _clamp01(
        metrics.relative_retention_30pct if metrics.relative_retention_30pct is not None else 0.5
    )
    sub_conv = _clamp01((metrics.subscribers_gained / max(1, metrics.views)) / 0.015)

    reward = (
        0.35 * norm_avp + 0.25 * hook_hold + 0.20 * save_share + 0.10 * rel_ret + 0.10 * sub_conv
    )
    return round(_clamp01(reward), 6)


def compute_real_long_reward(metrics: RealRewardInput) -> float:
    """Compute 16:9 Long-Form ground-truth R_real:
    0.30*AVP + 0.20*AVD + 0.15*watchRatio_30s + 0.20*RPM + 0.15*sub_conv.
    """
    norm_avp = _clamp01(metrics.average_view_percentage / 70.0)
    norm_avd = (
        _clamp01(metrics.average_view_duration_s / metrics.target_duration_s)
        if metrics.average_view_duration_s is not None
        else norm_avp
    )
    norm_30s = _clamp01(metrics.watch_ratio_30s if metrics.watch_ratio_30s is not None else 0.65)
    if metrics.estimated_revenue_usd is not None and metrics.views > 0:
        rpm_usd = (metrics.estimated_revenue_usd / metrics.views) * 1000.0
        norm_rpm = _clamp01(rpm_usd / 12.0)
    else:
        norm_rpm = 0.5
    sub_conv = _clamp01((metrics.subscribers_gained / max(1, metrics.views)) / 0.02)

    reward = 0.30 * norm_avp + 0.20 * norm_avd + 0.15 * norm_30s + 0.20 * norm_rpm + 0.15 * sub_conv
    return round(_clamp01(reward), 6)


def compute_real_reward(metrics: RealRewardInput) -> float:
    """Dispatch delayed ground-truth reward computation by platform."""
    if metrics.platform == Platform.YOUTUBE_LONG:
        return compute_real_long_reward(metrics)
    return compute_real_short_reward(metrics)


def _average_ranks(values: Sequence[float]) -> list[float]:
    n = len(values)
    indexed = sorted(enumerate(values), key=lambda pair: pair[1])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_rank = 0.5 * (i + j) + 1.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_rank
        i = j + 1
    return ranks


def spearman_rank_correlation(xs: Sequence[float], ys: Sequence[float]) -> float:
    """Compute Spearman rank correlation in pure Python for proxy-vs-real calibration."""
    if len(xs) != len(ys) or len(xs) < 2:
        raise ValueError("spearman_rank_correlation requires two equal sequences of length >= 2")
    rx = _average_ranks(xs)
    ry = _average_ranks(ys)
    mean_x = sum(rx) / len(rx)
    mean_y = sum(ry) / len(ry)
    cov = sum((a - mean_x) * (b - mean_y) for a, b in zip(rx, ry, strict=True))
    var_x = sum((a - mean_x) ** 2 for a in rx)
    var_y = sum((b - mean_y) ** 2 for b in ry)
    denom = math.sqrt(var_x * var_y)
    if denom <= 1e-12:
        return 0.0
    return round(max(-1.0, min(1.0, cov / denom)), 6)
