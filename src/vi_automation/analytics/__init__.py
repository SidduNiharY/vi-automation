"""Closed-loop YouTube Analytics & Instagram Insights clients and Thompson Sampling optimizer."""

from vi_automation.analytics.clients import (
    DEPRECATED_INSTAGRAM_METRICS,
    INSTAGRAM_UNIFIED_REELS_METRICS,
    YOUTUBE_ANALYTICS_METRICS,
    DeprecatedMetricError,
    InstagramInsightsClient,
    JsonGetTransport,
    YouTubeAnalyticsClient,
    validate_instagram_metrics,
)
from vi_automation.analytics.optimizer import (
    BanditRecommendation,
    ThompsonSamplingOptimizer,
    compute_episode_reward,
    compute_longform_composite_reward,
    compute_short_composite_reward,
    update_ewma_template_score,
)

__all__ = [
    "DEPRECATED_INSTAGRAM_METRICS",
    "INSTAGRAM_UNIFIED_REELS_METRICS",
    "YOUTUBE_ANALYTICS_METRICS",
    "BanditRecommendation",
    "DeprecatedMetricError",
    "InstagramInsightsClient",
    "JsonGetTransport",
    "ThompsonSamplingOptimizer",
    "YouTubeAnalyticsClient",
    "compute_episode_reward",
    "compute_longform_composite_reward",
    "compute_short_composite_reward",
    "update_ewma_template_score",
    "validate_instagram_metrics",
]
