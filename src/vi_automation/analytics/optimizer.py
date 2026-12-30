"""Weekly EWMA + 80/20 Thompson Sampling Closed-Loop Retention Optimizer (VD25)."""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from vi_automation.schemas.analytics import EpisodeMetricsSnapshot, TemplatePerformanceScore
from vi_automation.schemas.publish import Platform


def _clamp01(value: float) -> float:
    return min(1.0, max(0.0, value))


def compute_short_composite_reward(snapshot: EpisodeMetricsSnapshot) -> float:
    """Compute bounded `[0, 1]` composite reward `R_short` for Shorts and Instagram Reels.

    Formula (Track 3 §5.3):
      0.40 * norm(AVP) + 0.25 * (1 - skip_rate_3s) + 0.25 * norm((saved+shares)/reach)
      + 0.10 * norm(subs/views)
    """
    if snapshot.average_view_percentage is not None:
        norm_avp = _clamp01(snapshot.average_view_percentage / 100.0)
    elif snapshot.ig_reels_avg_watch_time_s is not None:
        norm_avp = _clamp01(snapshot.ig_reels_avg_watch_time_s / 45.0)
    else:
        norm_avp = 0.5

    skip_rate = snapshot.reels_skip_rate if snapshot.reels_skip_rate is not None else 0.25
    hook_hold = _clamp01(1.0 - skip_rate)

    denom_reach = max(1, snapshot.reach or snapshot.views)
    save_share_ratio = (snapshot.saved + snapshot.shares) / denom_reach
    norm_save_share = _clamp01(save_share_ratio / 0.08)  # 8%+ save+share saturates 1.0

    denom_views = max(1, snapshot.views)
    sub_ratio = snapshot.subscribers_gained / denom_views
    norm_subs = _clamp01(sub_ratio / 0.015)  # 1.5%+ sub conversion saturates 1.0

    reward = 0.40 * norm_avp + 0.25 * hook_hold + 0.25 * norm_save_share + 0.10 * norm_subs
    return round(_clamp01(reward), 6)


def compute_longform_composite_reward(
    snapshot: EpisodeMetricsSnapshot,
    *,
    target_duration_s: float = 480.0,
) -> float:
    """Compute bounded `[0, 1]` composite reward `R_long` for 16:9 YouTube Long-Form.

    Formula (Track 3 §5.3):
      0.35 * norm(AVP) + 0.25 * norm(AVD) + 0.25 * norm(RPM) + 0.15 * norm(subs/views)
    """
    norm_avp = _clamp01((snapshot.average_view_percentage or 50.0) / 70.0)

    if (
        snapshot.estimated_minutes_watched is not None
        and snapshot.views > 0
        and target_duration_s > 0
    ):
        avd_s = (snapshot.estimated_minutes_watched * 60.0) / snapshot.views
        norm_avd = _clamp01(avd_s / target_duration_s)
    else:
        norm_avd = norm_avp

    if snapshot.estimated_revenue_usd is not None and snapshot.views > 0:
        rpm_usd = (snapshot.estimated_revenue_usd / snapshot.views) * 1000.0
        norm_rpm = _clamp01(rpm_usd / 12.0)  # $12+ Global English RPM saturates 1.0
    else:
        norm_rpm = 0.5

    denom_views = max(1, snapshot.views)
    norm_subs = _clamp01((snapshot.subscribers_gained / denom_views) / 0.02)

    reward = 0.35 * norm_avp + 0.25 * norm_avd + 0.25 * norm_rpm + 0.15 * norm_subs
    return round(_clamp01(reward), 6)


def compute_episode_reward(snapshot: EpisodeMetricsSnapshot) -> float:
    """Dispatch composite reward calculation by platform (`R_long` vs `R_short`)."""
    if snapshot.platform == Platform.YOUTUBE_LONG:
        return compute_longform_composite_reward(snapshot)
    return compute_short_composite_reward(snapshot)


def update_ewma_template_score(
    current: TemplatePerformanceScore,
    reward: float,
    *,
    ewma_weight: float = 0.30,
    now: datetime | None = None,
) -> TemplatePerformanceScore:
    """Update EWMA reward and Beta(alpha, beta) bandit parameters for a template arm."""
    if not (0.0 < ewma_weight <= 1.0):
        raise ValueError("ewma_weight must be in (0.0, 1.0].")
    bounded = _clamp01(reward)
    ts = now or datetime.now(UTC)

    next_ewma = (
        bounded
        if current.sample_count == 0
        else (ewma_weight * bounded) + ((1.0 - ewma_weight) * current.ewma_reward)
    )
    return current.model_copy(
        update={
            "alpha": round(current.alpha + bounded, 6),
            "beta": round(current.beta + (1.0 - bounded), 6),
            "ewma_reward": round(_clamp01(next_ewma), 6),
            "sample_count": current.sample_count + 1,
            "updated_at": ts,
        }
    )


@dataclass(frozen=True, slots=True)
class BanditRecommendation:
    """Selected hook + visual-grammar arm with explicit exploit/explore provenance."""

    visual_grammar_key: str
    hook_archetype: str
    mode: Literal["exploit", "explore"]
    sampled_score: float
    ewma_reward: float


class ThompsonSamplingOptimizer:
    """80% Exploit / 20% Explore recommender bounded by anti-template diversity rules."""

    def __init__(
        self,
        *,
        exploit_probability: float = 0.80,
        rng: random.Random | None = None,
    ) -> None:
        if not (0.0 <= exploit_probability <= 1.0):
            raise ValueError("exploit_probability must be between 0.0 and 1.0.")
        self.exploit_probability = exploit_probability
        self._rng = rng or random.Random()  # noqa: S311

    def recommend_next(
        self,
        arms: Sequence[TemplatePerformanceScore],
        *,
        recent_visual_grammar_keys: Sequence[str] = (),
        cooldown_window: int = 2,
    ) -> BanditRecommendation:
        """Select next template arm while avoiding repeating the most recent grammar mixes."""
        if not arms:
            raise ValueError("Cannot recommend from an empty arms sequence.")

        blocked_keys = (
            set(list(recent_visual_grammar_keys)[-cooldown_window:])
            if cooldown_window > 0
            else set()
        )
        eligible = [arm for arm in arms if arm.visual_grammar_key not in blocked_keys]
        pool = eligible if eligible else list(arms)

        draw = self._rng.random()
        is_exploit = draw < self.exploit_probability

        if is_exploit:
            # Thompson sample from posterior Beta(alpha, beta) blended with EWMA mean.
            best_arm = pool[0]
            best_sample = -1.0
            for arm in pool:
                posterior_draw = self._rng.betavariate(arm.alpha, arm.beta)
                blended = 0.65 * arm.ewma_reward + 0.35 * posterior_draw
                if blended > best_sample:
                    best_sample = blended
                    best_arm = arm
            return BanditRecommendation(
                visual_grammar_key=best_arm.visual_grammar_key,
                hook_archetype=best_arm.hook_archetype,
                mode="exploit",
                sampled_score=round(best_sample, 6),
                ewma_reward=best_arm.ewma_reward,
            )

        # 20% Explore: favor under-sampled arms (`1 / (1 + sample_count)`) to discover fresh hooks.
        weights = [1.0 / (1.0 + arm.sample_count) for arm in pool]
        chosen = self._rng.choices(pool, weights=weights, k=1)[0]
        return BanditRecommendation(
            visual_grammar_key=chosen.visual_grammar_key,
            hook_archetype=chosen.hook_archetype,
            mode="explore",
            sampled_score=round(chosen.ewma_reward, 6),
            ewma_reward=chosen.ewma_reward,
        )


ExemplarKind = Literal["winner_hook", "winner_beat", "anti_pattern"]


@dataclass(frozen=True, slots=True)
class ExemplarCandidate:
    """Episode analytics + script payload evaluated for U16 few-shot exemplar promotion."""

    channel_profile_id: str
    episode_id: str
    hook_text: str
    script_excerpt: str
    snapshot: EpisodeMetricsSnapshot


@dataclass(frozen=True, slots=True)
class PromotedExemplar:
    """Promoted U16 winner or anti-pattern record ready for DB storage & SLM prompt injection."""

    exemplar_key: str
    channel_profile_id: str
    episode_id: str
    kind: ExemplarKind
    hook_text: str
    script_excerpt: str
    retention_score: float
    skip_rate: float | None
    promoted_at: datetime


@dataclass(frozen=True, slots=True)
class WeeklyExemplarPromotionResult:
    """Per-profile weekly promotion bundle of Top-K winners and Bottom-K anti-patterns."""

    channel_profile_id: str
    winner_hooks: tuple[PromotedExemplar, ...]
    winner_beats: tuple[PromotedExemplar, ...]
    anti_patterns: tuple[PromotedExemplar, ...]

    @property
    def all_exemplars(self) -> tuple[PromotedExemplar, ...]:
        return (*self.winner_hooks, *self.winner_beats, *self.anti_patterns)


def _rank_key_for_exemplar(candidate: ExemplarCandidate) -> tuple[float, float, int]:
    """Higher retention score first, then lower skip_rate, then higher views."""
    retention = compute_episode_reward(candidate.snapshot)
    skip = (
        candidate.snapshot.reels_skip_rate
        if candidate.snapshot.reels_skip_rate is not None
        else 0.5
    )
    return (retention, -skip, candidate.snapshot.views)


def promote_weekly_few_shot_exemplars(
    candidates: Sequence[ExemplarCandidate],
    *,
    top_k: int = 3,
    bottom_k: int = 3,
    now: datetime | None = None,
) -> dict[str, WeeklyExemplarPromotionResult]:
    """U16: Promote Top-K highest-retention winners + Bottom-K anti-patterns per profile."""
    if top_k < 1 or bottom_k < 0:
        raise ValueError("top_k must be >= 1 and bottom_k must be >= 0.")

    ts = now or datetime.now(UTC)
    by_profile: dict[str, list[ExemplarCandidate]] = {}
    for cand in candidates:
        by_profile.setdefault(cand.channel_profile_id, []).append(cand)

    results: dict[str, WeeklyExemplarPromotionResult] = {}
    for profile_id, items in sorted(by_profile.items()):
        # Deduplicate by episode_id keeping the strongest snapshot if multiple windows are passed.
        best_by_ep: dict[str, ExemplarCandidate] = {}
        for item in items:
            prev = best_by_ep.get(item.episode_id)
            if prev is None or _rank_key_for_exemplar(item) > _rank_key_for_exemplar(prev):
                best_by_ep[item.episode_id] = item

        ranked = sorted(best_by_ep.values(), key=_rank_key_for_exemplar, reverse=True)
        winners = ranked[:top_k]
        winner_ids = {w.episode_id for w in winners}

        remaining = [item for item in ranked if item.episode_id not in winner_ids]
        losers = list(reversed(remaining))[:bottom_k] if bottom_k > 0 else []

        winner_hooks = tuple(
            PromotedExemplar(
                exemplar_key=f"{profile_id}:{w.episode_id}:winner_hook",
                channel_profile_id=profile_id,
                episode_id=w.episode_id,
                kind="winner_hook",
                hook_text=w.hook_text.strip(),
                script_excerpt=w.script_excerpt.strip(),
                retention_score=compute_episode_reward(w.snapshot),
                skip_rate=w.snapshot.reels_skip_rate,
                promoted_at=ts,
            )
            for w in winners
        )
        winner_beats = tuple(
            PromotedExemplar(
                exemplar_key=f"{profile_id}:{w.episode_id}:winner_beat",
                channel_profile_id=profile_id,
                episode_id=w.episode_id,
                kind="winner_beat",
                hook_text=w.hook_text.strip(),
                script_excerpt=w.script_excerpt.strip(),
                retention_score=compute_episode_reward(w.snapshot),
                skip_rate=w.snapshot.reels_skip_rate,
                promoted_at=ts,
            )
            for w in winners
        )
        anti_patterns = tuple(
            PromotedExemplar(
                exemplar_key=f"{profile_id}:{loser.episode_id}:anti_pattern",
                channel_profile_id=profile_id,
                episode_id=loser.episode_id,
                kind="anti_pattern",
                hook_text=loser.hook_text.strip(),
                script_excerpt=loser.script_excerpt.strip(),
                retention_score=compute_episode_reward(loser.snapshot),
                skip_rate=loser.snapshot.reels_skip_rate,
                promoted_at=ts,
            )
            for loser in losers
        )
        results[profile_id] = WeeklyExemplarPromotionResult(
            channel_profile_id=profile_id,
            winner_hooks=winner_hooks,
            winner_beats=winner_beats,
            anti_patterns=anti_patterns,
        )

    return results
