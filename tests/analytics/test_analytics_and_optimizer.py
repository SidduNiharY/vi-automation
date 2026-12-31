"""Tests for YouTube Analytics, Instagram Unified Insights, and EWMA Thompson Sampling."""

from __future__ import annotations

import random
from datetime import UTC, datetime
from typing import Any

import pytest

from vi_automation.analytics import (
    DEPRECATED_INSTAGRAM_METRICS,
    DeprecatedMetricError,
    InstagramInsightsClient,
    ThompsonSamplingOptimizer,
    YouTubeAnalyticsClient,
    compute_episode_reward,
    update_ewma_template_score,
    validate_instagram_metrics,
)
from vi_automation.analytics.clients import (
    RetentionCurveBin,
    parse_youtube_retention_curve,
)
from vi_automation.analytics.cliff_attribution import attribute_beat_retention_cliffs
from vi_automation.analytics.optimizer import (
    ContextualArmKey,
    ContextualBanditOptimizer,
    ExemplarCandidate,
    promote_weekly_few_shot_exemplars,
)
from vi_automation.schemas.analytics import (
    AnalyticsWindow,
    EpisodeMetricsSnapshot,
    TemplatePerformanceScore,
)
from vi_automation.schemas.publish import Platform, PublishReceipt
from vi_automation.schemas.story_spec import StoryBeat, VisualGrammar


class FakeJsonGetTransport:
    def __init__(self, response_payload: dict[str, Any]) -> None:
        self.response_payload = response_payload
        self.requested_urls: list[str] = []

    async def get_json(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        self.requested_urls.append(url)
        return self.response_payload


@pytest.mark.parametrize("deprecated_metric", sorted(DEPRECATED_INSTAGRAM_METRICS))
def test_deprecated_instagram_plays_and_impressions_are_hard_rejected(
    deprecated_metric: str,
) -> None:
    with pytest.raises(DeprecatedMetricError, match="deprecated by Meta"):
        validate_instagram_metrics(["views", deprecated_metric])

    with pytest.raises(DeprecatedMetricError):
        InstagramInsightsClient(
            transport=FakeJsonGetTransport({}),
            access_token="ig-tok",
            metrics=["views", deprecated_metric],
        )


async def test_youtube_analytics_and_instagram_unified_insights_clients() -> None:
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)

    yt_transport = FakeJsonGetTransport(
        {"rows": [["yt_vid_1", "VIDEO_ON_DEMAND", 12_000, 72_000.0, 360.0, 62.5, 210, 114.0]]}
    )
    yt_client = YouTubeAnalyticsClient(
        transport=yt_transport,
        access_token_provider=lambda: _async_val("yt-oauth-tok"),
    )
    yt_receipt = PublishReceipt(
        receipt_id="rcpt-yt-1",
        outbox_id="out-1",
        episode_id="ep-long-01",
        platform=Platform.YOUTUBE_LONG,
        artifact_sha256="1" * 64,
        idempotency_key="ep-long-01:youtube_long:" + ("1" * 64),
        remote_id="yt_vid_1",
        privacy_status="public",
        contains_synthetic_media=False,
        published_at=now,
    )
    yt_snap = await yt_client.fetch_metrics(yt_receipt, AnalyticsWindow.T_7D)
    assert "creatorContentType" in yt_transport.requested_urls[0]
    assert yt_snap.creator_content_type == "VIDEO_ON_DEMAND"
    assert yt_snap.views == 12_000
    assert yt_snap.average_view_percentage == 62.5
    assert yt_snap.estimated_revenue_usd == 114.0

    ig_transport = FakeJsonGetTransport(
        {
            "data": [
                {"name": "views", "values": [{"value": 48_000}]},
                {"name": "reach", "values": [{"value": 36_000}]},
                {"name": "saved", "values": [{"value": 1_800}]},
                {"name": "shares", "values": [{"value": 1_080}]},
                {"name": "ig_reels_avg_watch_time", "values": [{"value": 39_500}]},
                {"name": "reels_skip_rate", "values": [{"value": 17.5}]},
            ]
        }
    )
    ig_client = InstagramInsightsClient(
        transport=ig_transport,
        access_token="ig-tok",
    )
    ig_receipt = PublishReceipt(
        receipt_id="rcpt-ig-1",
        outbox_id="out-2",
        episode_id="ep-reel-01",
        platform=Platform.INSTAGRAM_REEL,
        artifact_sha256="2" * 64,
        idempotency_key="ep-reel-01:instagram_reel:" + ("2" * 64),
        remote_id="ig_media_88",
        privacy_status="public",
        contains_synthetic_media=False,
        published_at=now,
    )
    ig_snap = await ig_client.fetch_metrics(ig_receipt, AnalyticsWindow.T_7D)
    requested_url = ig_transport.requested_urls[0]
    assert "metric=views" in requested_url
    assert "reels_skip_rate" in requested_url
    assert "plays" not in requested_url
    assert "impressions" not in requested_url
    assert ig_snap.views == 48_000
    assert ig_snap.reels_skip_rate == pytest.approx(0.175)
    assert ig_snap.ig_reels_avg_watch_time_s == pytest.approx(39.5)

    # Verify composite rewards stay strictly in [0.0, 1.0]
    r_long = compute_episode_reward(yt_snap)
    r_short = compute_episode_reward(ig_snap)
    assert 0.70 < r_long <= 1.0
    assert 0.75 < r_short <= 1.0


def test_ewma_updates_and_80_20_thompson_sampling_with_diversity_cooldown() -> None:
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    arm_high = TemplatePerformanceScore(
        profile_id="tech_ai_explainers",
        visual_grammar_key="archify_60fps+parallax_25d+kinetic",
        hook_archetype="contrarian_stat",
        updated_at=now,
    )
    arm_mid = TemplatePerformanceScore(
        profile_id="tech_ai_explainers",
        visual_grammar_key="animated_map+archival+kinetic",
        hook_archetype="mystery_reveal",
        updated_at=now,
    )
    arm_fresh = TemplatePerformanceScore(
        profile_id="tech_ai_explainers",
        visual_grammar_key="procedural_3d+archify_60fps+parallax_25d",
        hook_archetype="visual_paradox",
        updated_at=now,
    )

    for _ in range(10):
        arm_high = update_ewma_template_score(arm_high, 0.92, now=now)
    for _ in range(5):
        arm_mid = update_ewma_template_score(arm_mid, 0.62, now=now)

    assert arm_high.sample_count == 10
    assert arm_high.ewma_reward > 0.90
    assert arm_high.alpha > arm_high.beta

    optimizer = ThompsonSamplingOptimizer(
        exploit_probability=0.80,
        rng=random.Random(20261226),  # noqa: S311
    )

    # Cooldown window prevents picking arm_high when it was just used in the previous episode
    cooled = optimizer.recommend_next(
        [arm_high, arm_mid, arm_fresh],
        recent_visual_grammar_keys=[arm_high.visual_grammar_key],
        cooldown_window=1,
    )
    assert cooled.visual_grammar_key != arm_high.visual_grammar_key

    # Across 400 draws, verify empirical ~80% exploit / ~20% explore split
    modes = [
        optimizer.recommend_next([arm_high, arm_mid, arm_fresh], cooldown_window=0).mode
        for _ in range(400)
    ]
    exploit_ratio = modes.count("exploit") / len(modes)
    assert 0.73 <= exploit_ratio <= 0.87


async def _async_val(val: str) -> str:
    return val


def test_promote_weekly_few_shot_exemplars_selects_top3_winners_and_bottom3_antipatterns() -> None:
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)

    def _make_cand(
        profile: str,
        ep: str,
        avp: float,
        skip: float,
        views: int = 10_000,
    ) -> ExemplarCandidate:
        snap = EpisodeMetricsSnapshot(
            snapshot_id=f"snap-{ep}",
            episode_id=ep,
            platform=Platform.YOUTUBE_SHORT,
            window=AnalyticsWindow.T_7D,
            views=views,
            average_view_percentage=avp,
            subscribers_gained=int(views * 0.01),
            reels_skip_rate=skip,
            reach=views,
            saved=int(views * 0.03),
            shares=int(views * 0.02),
            captured_at=now,
        )
        return ExemplarCandidate(
            channel_profile_id=profile,
            episode_id=ep,
            hook_text=f"Hook for {ep}",
            script_excerpt=f"Script excerpt for {ep}",
            snapshot=snap,
        )

    candidates = [
        _make_cand("tech_ai_explainers", "ep-1", avp=96.0, skip=0.10),
        _make_cand("tech_ai_explainers", "ep-2", avp=91.0, skip=0.14),
        _make_cand("tech_ai_explainers", "ep-3", avp=88.0, skip=0.16),
        _make_cand("tech_ai_explainers", "ep-4", avp=65.0, skip=0.35),
        _make_cand("tech_ai_explainers", "ep-5", avp=42.0, skip=0.55),
        _make_cand("tech_ai_explainers", "ep-6", avp=31.0, skip=0.68),
        _make_cand("tech_ai_explainers", "ep-7", avp=22.0, skip=0.79),
        _make_cand("history_psych_stories", "hist-1", avp=93.0, skip=0.12),
        _make_cand("history_psych_stories", "hist-2", avp=28.0, skip=0.70),
    ]

    promoted = promote_weekly_few_shot_exemplars(candidates, top_k=3, bottom_k=3, now=now)
    assert set(promoted.keys()) == {"tech_ai_explainers", "history_psych_stories"}

    tech = promoted["tech_ai_explainers"]
    assert [w.episode_id for w in tech.winner_hooks] == ["ep-1", "ep-2", "ep-3"]
    assert [w.episode_id for w in tech.winner_beats] == ["ep-1", "ep-2", "ep-3"]
    assert [a.episode_id for a in tech.anti_patterns] == ["ep-7", "ep-6", "ep-5"]
    assert {w.episode_id for w in tech.winner_hooks}.isdisjoint(
        {a.episode_id for a in tech.anti_patterns}
    )
    assert all(w.kind == "winner_hook" for w in tech.winner_hooks)
    assert all(a.kind == "anti_pattern" for a in tech.anti_patterns)

    # Small profile with 2 episodes: top_k=3 yields 2 winners and 0 overlapping anti-patterns
    hist = promoted["history_psych_stories"]
    assert [w.episode_id for w in hist.winner_hooks] == ["hist-1", "hist-2"]
    assert hist.anti_patterns == ()


async def test_youtube_100bin_retention_curve_and_beat_cliff_attribution() -> None:
    now = datetime(2026, 12, 31, 10, 0, tzinfo=UTC)
    # Build a synthetic 20-second Short with:
    # - Beat 0 (0-3s): hook_cliff (watchRatio drops from 1.00 -> 0.62 < 0.72)
    # - Beat 1 (3-8s): stable (0.62 -> 0.60)
    # - Beat 2 (8-12s): rewatch_spike (0.60 -> 0.66, negative drop velocity)
    # - Beat 3 (12-16s): mid_drop (0.66 -> 0.30, huge drop velocity + relPerf=0.25 < 0.40)
    # - Beat 4 (16-20s): stable (0.30 -> 0.28)
    raw_rows = [
        [0.00, 1.00, 0.80],
        [0.15, 0.62, 0.30],  # t=3s
        [0.40, 0.60, 0.65],  # t=8s
        [0.60, 0.66, 0.90],  # t=12s (rewatch!)
        [0.80, 0.30, 0.25],  # t=16s (steep mid drop!)
        [1.00, 0.28, 0.55],  # t=20s
    ]
    transport = FakeJsonGetTransport({"rows": raw_rows})
    yt_client = YouTubeAnalyticsClient(
        transport=transport,
        access_token_provider=lambda: _async_val("yt-tok"),
    )
    receipt = PublishReceipt(
        receipt_id="rcpt-curve-1",
        outbox_id="out-curve-1",
        episode_id="ep-curve-1",
        platform=Platform.YOUTUBE_SHORT,
        artifact_sha256="3" * 64,
        idempotency_key="ep-curve-1:youtube_short:" + ("3" * 64),
        remote_id="yt_curve_vid",
        privacy_status="public",
        contains_synthetic_media=False,
        published_at=now,
    )
    bins = await yt_client.fetch_retention_curve(receipt)
    assert "elapsedVideoTimeRatio" in transport.requested_urls[0]
    assert len(bins) == 6
    assert isinstance(bins[0], RetentionCurveBin)
    assert parse_youtube_retention_curve({"rows": list(reversed(raw_rows))}) == bins

    beats = [
        StoryBeat(
            beat_id="b0",
            order=0,
            narration_text="Hook beat.",
            duration_hint_s=3.0,
            visual_grammar=VisualGrammar.HYPERFRAMES_KINETIC,
            registry_block_id="frame-macos-notification",
        ),
        StoryBeat(
            beat_id="b1",
            order=1,
            narration_text="Setup beat.",
            duration_hint_s=5.0,
            visual_grammar=VisualGrammar.ARCHIFY_CHOREOGRAPHY,
        ),
        StoryBeat(
            beat_id="b2",
            order=2,
            narration_text="Key diagram rewatch beat.",
            duration_hint_s=4.0,
            visual_grammar=VisualGrammar.PROCEDURAL_3D,
        ),
        StoryBeat(
            beat_id="b3",
            order=3,
            narration_text="Slow exposition beat.",
            duration_hint_s=4.0,
            visual_grammar=VisualGrammar.PARALLAX_25D,
        ),
        StoryBeat(
            beat_id="b4",
            order=4,
            narration_text="Closing payoff.",
            duration_hint_s=4.0,
            visual_grammar=VisualGrammar.HYPERFRAMES_KINETIC,
        ),
    ]
    # Add extra flat tail beats so 2.0-sigma threshold cleanly isolates b3's huge cliff
    beats.extend(
        [
            StoryBeat(
                beat_id=f"b{i}",
                order=i,
                narration_text="Steady closing beat.",
                duration_hint_s=4.0,
                visual_grammar=VisualGrammar.ARCHIFY_CHOREOGRAPHY,
            )
            for i in range(5, 8)
        ]
    )
    extended_bins = [
        RetentionCurveBin(0.00, 1.00, 0.80),
        RetentionCurveBin(3.0 / 32.0, 0.62, 0.30),
        RetentionCurveBin(8.0 / 32.0, 0.60, 0.65),
        RetentionCurveBin(12.0 / 32.0, 0.66, 0.90),
        RetentionCurveBin(16.0 / 32.0, 0.24, 0.22),
        RetentionCurveBin(20.0 / 32.0, 0.23, 0.55),
        RetentionCurveBin(24.0 / 32.0, 0.22, 0.55),
        RetentionCurveBin(28.0 / 32.0, 0.21, 0.55),
        RetentionCurveBin(1.00, 0.20, 0.55),
    ]
    attributed = attribute_beat_retention_cliffs(beats, extended_bins, total_duration_s=32.0)
    by_id = {a.beat_id: a for a in attributed}
    assert by_id["b0"].cliff_tag == "hook_cliff"
    assert by_id["b1"].cliff_tag == "stable"
    assert by_id["b2"].cliff_tag == "rewatch_spike"
    assert by_id["b3"].cliff_tag == "mid_drop"
    assert by_id["b4"].cliff_tag == "stable"


def test_contextual_bandit_lin_ts_and_lin_ucb_learn_context_and_enforce_exploration() -> None:
    arms = [
        ContextualArmKey("archify+parallax", "contrarian_stat", "cobalt-studio"),
        ContextualArmKey("map+archival", "curiosity_gap", "warm-archival"),
        ContextualArmKey("3d+kinetic", "visual_contrast", "amber-cinema"),
    ]
    # Exploration floor < 0.20 MUST be rejected!
    with pytest.raises(ValueError, match="min_exploration_floor"):
        ContextualBanditOptimizer(context_dim=4, arms=arms, min_exploration_floor=0.10)

    # Train LinUCB where context_a favors arm[0] and context_b favors arm[1]
    bandit = ContextualBanditOptimizer(
        context_dim=4,
        arms=arms,
        algorithm="lin_ucb",
        min_exploration_floor=0.20,
        rng=random.Random(42),  # noqa: S311
    )
    ctx_tech = [1.0, 0.0, 0.2, 0.1]
    ctx_hist = [0.0, 1.0, 0.2, 0.1]
    for _ in range(25):
        bandit.update(arms[0].arm_id, ctx_tech, 0.92)
        bandit.update(arms[1].arm_id, ctx_tech, 0.25)
        bandit.update(arms[2].arm_id, ctx_tech, 0.30)
        bandit.update(arms[0].arm_id, ctx_hist, 0.22)
        bandit.update(arms[1].arm_id, ctx_hist, 0.90)
        bandit.update(arms[2].arm_id, ctx_hist, 0.28)

    # Across 250 draws on ctx_tech, verify exploit picks arm[0] and >=20% explore holds
    tech_decisions = [bandit.select_arm(ctx_tech, cooldown_window=0) for _ in range(250)]
    exploit_choices = [d.arm.arm_id for d in tech_decisions if d.mode == "exploit"]
    explore_ratio = sum(1 for d in tech_decisions if d.mode == "explore") / len(tech_decisions)
    assert exploit_choices.count(arms[0].arm_id) / len(exploit_choices) > 0.95
    assert explore_ratio >= 0.15  # statistical bound around 0.20 floor

    # Rotation cooldown prevents repeating arms[0].visual_grammar_key
    cooled = bandit.select_arm(
        ctx_tech,
        recent_visual_grammar_keys=[arms[0].visual_grammar_key],
        cooldown_window=1,
    )
    assert cooled.arm.visual_grammar_key != arms[0].visual_grammar_key

    # Also verify Bayesian Linear Thompson Sampling learns ctx_hist -> arm[1]
    ts_bandit = ContextualBanditOptimizer(
        context_dim=4,
        arms=arms,
        algorithm="lin_ts",
        min_exploration_floor=0.20,
        rng=random.Random(99),  # noqa: S311
    )
    for _ in range(25):
        ts_bandit.update(arms[0].arm_id, ctx_hist, 0.15)
        ts_bandit.update(arms[1].arm_id, ctx_hist, 0.93)
        ts_bandit.update(arms[2].arm_id, ctx_hist, 0.20)
    ts_exploits = [
        d.arm.arm_id
        for d in (ts_bandit.select_arm(ctx_hist, cooldown_window=0) for _ in range(80))
        if d.mode == "exploit"
    ]
    assert ts_exploits.count(arms[1].arm_id) / len(ts_exploits) > 0.85
