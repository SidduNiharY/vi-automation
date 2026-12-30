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
from vi_automation.analytics.optimizer import (
    ExemplarCandidate,
    promote_weekly_few_shot_exemplars,
)
from vi_automation.schemas.analytics import (
    AnalyticsWindow,
    EpisodeMetricsSnapshot,
    TemplatePerformanceScore,
)
from vi_automation.schemas.publish import Platform, PublishReceipt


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
