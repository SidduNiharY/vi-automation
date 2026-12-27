"""Closed-loop analytics snapshots and Thompson Sampling template scores."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from vi_automation.schemas.publish import Platform


class AnalyticsWindow(StrEnum):
    """Standard post-publish snapshot intervals."""

    T_24H = "T+24h"
    T_7D = "T+7d"
    T_28D = "T+28d"


class EpisodeMetricsSnapshot(BaseModel):
    """Unified YouTube Analytics & Instagram Insights metrics (no deprecated plays/impressions)."""

    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(min_length=1)
    episode_id: str = Field(min_length=1)
    platform: Platform
    window: AnalyticsWindow
    creator_content_type: str | None = None
    views: int = Field(ge=0)
    estimated_minutes_watched: float | None = Field(default=None, ge=0.0)
    average_view_percentage: float | None = Field(default=None, ge=0.0)
    subscribers_gained: int = Field(default=0, ge=0)
    estimated_revenue_usd: float | None = Field(default=None, ge=0.0)
    reels_skip_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    ig_reels_avg_watch_time_s: float | None = Field(default=None, ge=0.0)
    reach: int | None = Field(default=None, ge=0)
    saved: int = Field(default=0, ge=0)
    shares: int = Field(default=0, ge=0)
    captured_at: datetime


class TemplatePerformanceScore(BaseModel):
    """EWMA + Beta bandit parameters guiding 80/20 exploit/explore visual variety."""

    model_config = ConfigDict(extra="forbid")

    profile_id: str = Field(min_length=1)
    visual_grammar_key: str = Field(min_length=1)
    hook_archetype: str = Field(min_length=1)
    alpha: float = Field(default=1.0, gt=0.0)
    beta: float = Field(default=1.0, gt=0.0)
    ewma_reward: float = Field(default=0.5, ge=0.0, le=1.0)
    sample_count: int = Field(default=0, ge=0)
    updated_at: datetime
