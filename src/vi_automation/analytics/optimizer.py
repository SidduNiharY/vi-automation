"""Weekly EWMA + 80/20 Thompson Sampling Closed-Loop Retention Optimizer (VD25)."""

from __future__ import annotations

import math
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


# ---------------------------------------------------------------------------
# U22 RL Layer 1: Pure-Python Contextual Bandit (Bayesian Linear TS + LinUCB)
# ---------------------------------------------------------------------------


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _mat_vec(mat: Sequence[Sequence[float]], vec: Sequence[float]) -> list[float]:
    return [_dot(row, vec) for row in mat]


def _identity_matrix(dim: int, scale: float = 1.0) -> list[list[float]]:
    return [[scale if r == c else 0.0 for c in range(dim)] for r in range(dim)]


def _sherman_morrison_update(
    a_inv: list[list[float]],
    x: Sequence[float],
) -> list[list[float]]:
    """Rank-1 Sherman-Morrison inverse update: (A + x x^T)^-1 in O(d^2) pure Python."""
    ax = _mat_vec(a_inv, x)
    denom = 1.0 + _dot(x, ax)
    if denom <= 1e-12:
        return [list(row) for row in a_inv]
    inv_denom = 1.0 / denom
    dim = len(x)
    return [[a_inv[r][c] - (ax[r] * ax[c]) * inv_denom for c in range(dim)] for r in range(dim)]


def _cholesky_lower(mat: Sequence[Sequence[float]]) -> list[list[float]]:
    """Compute lower-triangular Cholesky factor L of SPD matrix `mat` in pure Python."""
    dim = len(mat)
    lower = [[0.0] * dim for _ in range(dim)]
    for i in range(dim):
        for j in range(i + 1):
            acc = sum(lower[i][k] * lower[j][k] for k in range(j))
            if i == j:
                diag = mat[i][i] - acc
                lower[i][j] = math.sqrt(max(diag, 1e-9))
            else:
                lower[i][j] = (mat[i][j] - acc) / max(lower[j][j], 1e-9)
    return lower


@dataclass(frozen=True, slots=True)
class ContextualArmKey:
    """Identifies one discrete `(visual_grammar_key, hook_archetype, style_kit)` arm."""

    visual_grammar_key: str
    hook_archetype: str
    style_kit: str = "cobalt-studio"

    @property
    def arm_id(self) -> str:
        return f"{self.visual_grammar_key}|{self.hook_archetype}|{self.style_kit}"


@dataclass
class _LinearArmPosterior:
    arm: ContextualArmKey
    a_inv: list[list[float]]
    b_vec: list[float]
    sample_count: int = 0

    def theta_mean(self) -> list[float]:
        return _mat_vec(self.a_inv, self.b_vec)

    def predict_mean_and_std(self, context: Sequence[float]) -> tuple[float, float]:
        theta = self.theta_mean()
        mean = _dot(theta, context)
        var = max(1e-9, _dot(context, _mat_vec(self.a_inv, context)))
        return mean, math.sqrt(var)


@dataclass(frozen=True, slots=True)
class ContextualBanditDecision:
    """Selected contextual arm with predicted reward, UCB/TS score, and explore/exploit mode."""

    arm: ContextualArmKey
    mode: Literal["exploit", "explore"]
    algorithm: Literal["lin_ts", "lin_ucb"]
    predicted_reward: float
    decision_score: float


class ContextualBanditOptimizer:
    """U22 Disjoint Bayesian Linear Thompson Sampling & LinUCB with >=20% exploration floor."""

    def __init__(
        self,
        *,
        context_dim: int,
        arms: Sequence[ContextualArmKey],
        algorithm: Literal["lin_ts", "lin_ucb"] = "lin_ts",
        ridge_lambda: float = 1.0,
        ucb_alpha: float = 0.65,
        ts_noise_scale: float = 0.20,
        min_exploration_floor: float = 0.20,
        rng: random.Random | None = None,
    ) -> None:
        if context_dim < 1:
            raise ValueError("context_dim must be >= 1.")
        if not arms:
            raise ValueError("ContextualBanditOptimizer requires at least one arm.")
        if min_exploration_floor < 0.20 or min_exploration_floor > 1.0:
            raise ValueError(
                "U22 anti-collapse guardrail requires min_exploration_floor in [0.20, 1.0]."
            )
        if ridge_lambda <= 0.0:
            raise ValueError("ridge_lambda must be > 0.0.")

        self.context_dim = context_dim
        self.algorithm = algorithm
        self.ridge_lambda = ridge_lambda
        self.ucb_alpha = ucb_alpha
        self.ts_noise_scale = ts_noise_scale
        self.min_exploration_floor = min_exploration_floor
        self._rng = rng or random.Random()  # noqa: S311
        self._posteriors: dict[str, _LinearArmPosterior] = {
            arm.arm_id: _LinearArmPosterior(
                arm=arm,
                a_inv=_identity_matrix(context_dim, scale=1.0 / ridge_lambda),
                b_vec=[0.0] * context_dim,
            )
            for arm in arms
        }

    def _validate_context(self, context: Sequence[float]) -> list[float]:
        if len(context) != self.context_dim:
            raise ValueError(
                f"Expected context vector of dim={self.context_dim}, got len={len(context)}"
            )
        return [float(v) for v in context]

    def update(self, arm_id: str, context: Sequence[float], reward: float) -> None:
        """Update per-arm Bayesian linear posterior using Sherman-Morrison rank-1 update."""
        if arm_id not in self._posteriors:
            raise KeyError(f"Unknown contextual arm_id {arm_id!r}")
        x = self._validate_context(context)
        y = _clamp01(reward)
        post = self._posteriors[arm_id]
        post.a_inv = _sherman_morrison_update(post.a_inv, x)
        post.b_vec = [b_i + y * x_i for b_i, x_i in zip(post.b_vec, x, strict=True)]
        post.sample_count += 1

    def select_arm(
        self,
        context: Sequence[float],
        *,
        recent_visual_grammar_keys: Sequence[str] = (),
        cooldown_window: int = 2,
    ) -> ContextualBanditDecision:
        """Select optimal arm for `context` honoring rotation cooldown & >=20% exploration."""
        x = self._validate_context(context)
        blocked = (
            set(list(recent_visual_grammar_keys)[-cooldown_window:])
            if cooldown_window > 0
            else set()
        )
        all_posts = list(self._posteriors.values())
        eligible = [p for p in all_posts if p.arm.visual_grammar_key not in blocked]
        pool = eligible if eligible else all_posts

        # Enforce mandatory >=20% exploration floor (favoring under-sampled arms).
        if self._rng.random() < self.min_exploration_floor:
            weights = [1.0 / (1.0 + p.sample_count) for p in pool]
            chosen = self._rng.choices(pool, weights=weights, k=1)[0]
            pred_mean, _ = chosen.predict_mean_and_std(x)
            return ContextualBanditDecision(
                arm=chosen.arm,
                mode="explore",
                algorithm=self.algorithm,
                predicted_reward=round(_clamp01(pred_mean), 6),
                decision_score=round(_clamp01(pred_mean), 6),
            )

        best_post = pool[0]
        best_score = -1e9
        best_pred = 0.0
        for post in pool:
            mean, std = post.predict_mean_and_std(x)
            if self.algorithm == "lin_ucb":
                score = mean + self.ucb_alpha * std
            else:
                # Bayesian Linear Thompson Sampling: theta ~ N(theta_hat, v^2 * A^-1)
                theta_hat = post.theta_mean()
                chol = _cholesky_lower(post.a_inv)
                z = [self._rng.gauss(0.0, 1.0) for _ in range(self.context_dim)]
                noise = _mat_vec(chol, z)
                theta_sample = [
                    t + self.ts_noise_scale * n for t, n in zip(theta_hat, noise, strict=True)
                ]
                score = _dot(theta_sample, x)
            if score > best_score:
                best_score = score
                best_post = post
                best_pred = mean

        return ContextualBanditDecision(
            arm=best_post.arm,
            mode="exploit",
            algorithm=self.algorithm,
            predicted_reward=round(_clamp01(best_pred), 6),
            decision_score=round(best_score, 6),
        )
