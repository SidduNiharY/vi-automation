"""Official YouTube Analytics v2 (`creatorContentType`) & Instagram Unified Insights clients."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from urllib.parse import urlencode

from vi_automation.schemas.analytics import AnalyticsWindow, EpisodeMetricsSnapshot
from vi_automation.schemas.publish import Platform, PublishReceipt

YOUTUBE_REPORTS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
INSTAGRAM_GRAPH_BASE = "https://graph.facebook.com/v27.0"

YOUTUBE_RETENTION_CURVE_METRICS: tuple[str, ...] = (
    "audienceWatchRatio",
    "relativeRetentionPerformance",
)


@dataclass(frozen=True, slots=True)
class RetentionCurveBin:
    """Single YouTube Analytics v2 `elapsedVideoTimeRatio` retention curve bin (100-bin curve)."""

    elapsed_ratio: float
    audience_watch_ratio: float
    relative_retention_performance: float | None = None


def parse_youtube_retention_curve(payload: dict[str, Any]) -> list[RetentionCurveBin]:
    """Parse YouTube Analytics v2 100-bin `elapsedVideoTimeRatio` JSON report into sorted bins."""
    rows = payload.get("rows") or []
    bins: list[RetentionCurveBin] = []
    for row in rows:
        if not isinstance(row, list | tuple) or len(row) < 2:
            continue
        elapsed = max(0.0, min(1.0, float(row[0])))
        watch_ratio = max(0.0, float(row[1]))
        rel_perf = (
            max(0.0, min(1.0, float(row[2]))) if len(row) >= 3 and row[2] is not None else None
        )
        bins.append(
            RetentionCurveBin(
                elapsed_ratio=elapsed,
                audience_watch_ratio=watch_ratio,
                relative_retention_performance=rel_perf,
            )
        )
    bins.sort(key=lambda b: b.elapsed_ratio)
    return bins


YOUTUBE_ANALYTICS_METRICS: tuple[str, ...] = (
    "views",
    "estimatedMinutesWatched",
    "averageViewDuration",
    "averageViewPercentage",
    "subscribersGained",
    "estimatedRevenue",
)

# Meta 2025-2026 breaking change: `plays`, `reel_replays`, `reel_initial_plays`, and
# organic `impressions` throw Graph API Error #100. Always use unified `views`!
DEPRECATED_INSTAGRAM_METRICS: frozenset[str] = frozenset(
    {
        "plays",
        "impressions",
        "reel_replays",
        "reel_initial_plays",
        "clips_replays_count",
    }
)

INSTAGRAM_UNIFIED_REELS_METRICS: tuple[str, ...] = (
    "views",
    "reach",
    "saved",
    "shares",
    "ig_reels_avg_watch_time",
    "reels_skip_rate",
)


class DeprecatedMetricError(ValueError):
    """Raised if deprecated Instagram `plays` or `impressions` metrics are requested (VD25)."""


class JsonGetTransport(Protocol):
    """Injected Squid-routed HTTPS GET JSON transport (satisfies VSEC-05 & offline tests)."""

    async def get_json(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]: ...


def validate_instagram_metrics(metrics: Sequence[str]) -> tuple[str, ...]:
    """Ensure requested Instagram Insights metrics exclude deprecated `plays`/`impressions`."""
    if not metrics:
        raise ValueError("Instagram metrics list must not be empty.")
    cleaned: list[str] = []
    for raw in metrics:
        metric = raw.strip().lower()
        if metric in DEPRECATED_INSTAGRAM_METRICS:
            raise DeprecatedMetricError(
                f"VD25 violation: Instagram metric {raw!r} is deprecated by Meta (Error #100); "
                "use unified 'views' and 'reels_skip_rate' instead."
            )
        cleaned.append(metric)
    return tuple(cleaned)


class YouTubeAnalyticsClient:
    """Queries YouTube Analytics API v2 segmented by `video,creatorContentType`."""

    def __init__(
        self,
        *,
        transport: JsonGetTransport,
        access_token_provider: Any,
    ) -> None:
        self._transport = transport
        self._token_provider = access_token_provider

    def build_report_url(
        self,
        *,
        video_id: str,
        start_date: str,
        end_date: str,
    ) -> str:
        params = {
            "ids": "channel==MINE",
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": "video,creatorContentType",
            "filters": f"video=={video_id}",
            "metrics": ",".join(YOUTUBE_ANALYTICS_METRICS),
        }
        return f"{YOUTUBE_REPORTS_URL}?{urlencode(params)}"

    def build_retention_curve_url(
        self,
        *,
        video_id: str,
        start_date: str,
        end_date: str,
    ) -> str:
        """Build YouTube Analytics v2 100-bin `elapsedVideoTimeRatio` retention curve URL (U22)."""
        params = {
            "ids": "channel==MINE",
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": "elapsedVideoTimeRatio",
            "filters": f"video=={video_id};audienceType==ORGANIC",
            "metrics": ",".join(YOUTUBE_RETENTION_CURVE_METRICS),
            "sort": "elapsedVideoTimeRatio",
        }
        return f"{YOUTUBE_REPORTS_URL}?{urlencode(params)}"

    async def fetch_retention_curve(
        self,
        receipt: PublishReceipt,
    ) -> list[RetentionCurveBin]:
        """Fetch and parse 100-bin organic retention curve for a published YouTube video."""
        now = datetime.now(UTC)
        start_dt = receipt.published_at.astimezone(UTC).date()
        end_dt = max(start_dt, (now + timedelta(days=1)).date())
        token = (
            await self._token_provider()
            if callable(self._token_provider)
            else str(self._token_provider)
        )
        url = self.build_retention_curve_url(
            video_id=receipt.remote_id,
            start_date=start_dt.isoformat(),
            end_date=end_dt.isoformat(),
        )
        payload = await self._transport.get_json(
            url,
            headers={"Authorization": f"Bearer {token}"},
        )
        return parse_youtube_retention_curve(payload)

    async def fetch_metrics(
        self,
        receipt: PublishReceipt,
        window: AnalyticsWindow,
    ) -> EpisodeMetricsSnapshot:
        """Fetch YouTube retention & monetization snapshot for *receipt* at *window*."""
        now = datetime.now(UTC)
        start_dt = receipt.published_at.astimezone(UTC).date()
        end_dt = max(start_dt, (now + timedelta(days=1)).date())

        token = (
            await self._token_provider()
            if callable(self._token_provider)
            else str(self._token_provider)
        )
        url = self.build_report_url(
            video_id=receipt.remote_id,
            start_date=start_dt.isoformat(),
            end_date=end_dt.isoformat(),
        )
        payload = await self._transport.get_json(
            url,
            headers={"Authorization": f"Bearer {token}"},
        )

        rows = payload.get("rows") or []
        default_type = "SHORTS" if receipt.platform == Platform.YOUTUBE_SHORT else "VIDEO_ON_DEMAND"
        if not rows:
            return EpisodeMetricsSnapshot(
                snapshot_id=f"yt-snap-{uuid.uuid4().hex[:12]}",
                episode_id=receipt.episode_id,
                platform=receipt.platform,
                window=window,
                creator_content_type=default_type,
                views=0,
                estimated_minutes_watched=0.0,
                average_view_percentage=0.0,
                subscribers_gained=0,
                estimated_revenue_usd=0.0,
                captured_at=now,
            )

        # Columns: [video, creatorContentType, views, estimatedMinutesWatched,
        #           averageViewDuration, averageViewPercentage, subscribersGained, estimatedRevenue]
        row = rows[0]
        content_type = str(row[1]) if len(row) > 1 else default_type
        views = int(row[2]) if len(row) > 2 else 0
        est_minutes = float(row[3]) if len(row) > 3 else 0.0
        avg_view_pct = float(row[5]) if len(row) > 5 else 0.0
        subs_gained = max(0, int(row[6])) if len(row) > 6 else 0
        est_rev = max(0.0, float(row[7])) if len(row) > 7 else 0.0

        return EpisodeMetricsSnapshot(
            snapshot_id=f"yt-snap-{uuid.uuid4().hex[:12]}",
            episode_id=receipt.episode_id,
            platform=receipt.platform,
            window=window,
            creator_content_type=content_type,
            views=views,
            estimated_minutes_watched=est_minutes,
            average_view_percentage=avg_view_pct,
            subscribers_gained=subs_gained,
            estimated_revenue_usd=est_rev,
            captured_at=now,
        )


class InstagramInsightsClient:
    """Queries Instagram Graph Insights using unified `views` and `reels_skip_rate`."""

    def __init__(
        self,
        *,
        transport: JsonGetTransport,
        access_token: str,
        metrics: Sequence[str] = INSTAGRAM_UNIFIED_REELS_METRICS,
    ) -> None:
        self.metrics = validate_instagram_metrics(metrics)
        self._transport = transport
        self._access_token = access_token

    def build_insights_url(self, *, media_id: str) -> str:
        validated = validate_instagram_metrics(self.metrics)
        query = urlencode({"metric": ",".join(validated)})
        return f"{INSTAGRAM_GRAPH_BASE}/{media_id}/insights?{query}"

    def build_retention_curve_url(
        self,
        *,
        video_id: str,
        start_date: str,
        end_date: str,
    ) -> str:
        """Build YouTube Analytics v2 100-bin `elapsedVideoTimeRatio` retention curve URL (U22)."""
        params = {
            "ids": "channel==MINE",
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": "elapsedVideoTimeRatio",
            "filters": f"video=={video_id};audienceType==ORGANIC",
            "metrics": ",".join(YOUTUBE_RETENTION_CURVE_METRICS),
            "sort": "elapsedVideoTimeRatio",
        }
        return f"{YOUTUBE_REPORTS_URL}?{urlencode(params)}"

    async def fetch_retention_curve(
        self,
        receipt: PublishReceipt,
    ) -> list[RetentionCurveBin]:
        """Fetch and parse 100-bin organic retention curve for a published YouTube video."""
        now = datetime.now(UTC)
        start_dt = receipt.published_at.astimezone(UTC).date()
        end_dt = max(start_dt, (now + timedelta(days=1)).date())
        token = (
            await self._token_provider()
            if callable(self._token_provider)
            else str(self._token_provider)
        )
        url = self.build_retention_curve_url(
            video_id=receipt.remote_id,
            start_date=start_dt.isoformat(),
            end_date=end_dt.isoformat(),
        )
        payload = await self._transport.get_json(
            url,
            headers={"Authorization": f"Bearer {token}"},
        )
        return parse_youtube_retention_curve(payload)

    async def fetch_metrics(
        self,
        receipt: PublishReceipt,
        window: AnalyticsWindow,
    ) -> EpisodeMetricsSnapshot:
        """Fetch unified Instagram Reels performance snapshot without deprecated metrics."""
        url = self.build_insights_url(media_id=receipt.remote_id)
        payload = await self._transport.get_json(
            url,
            headers={"Authorization": f"Bearer {self._access_token}"},
        )

        values_by_name: dict[str, float] = {}
        for item in payload.get("data") or []:
            name = str(item.get("name", "")).strip().lower()
            vals = item.get("values") or []
            if name and vals and isinstance(vals[0], dict):
                raw_val = vals[0].get("value", 0)
                if isinstance(raw_val, int | float):
                    values_by_name[name] = float(raw_val)

        views = int(values_by_name.get("views", 0.0))
        reach = int(values_by_name.get("reach", 0.0))
        saved = int(values_by_name.get("saved", 0.0))
        shares = int(values_by_name.get("shares", 0.0))

        # Meta returns ig_reels_avg_watch_time in milliseconds; normalize to seconds.
        raw_watch_ms = values_by_name.get("ig_reels_avg_watch_time", 0.0)
        avg_watch_s = raw_watch_ms / 1000.0 if raw_watch_ms > 200.0 else raw_watch_ms

        # Meta returns reels_skip_rate as percentage (0..100) or ratio (0..1); normalize to [0, 1].
        raw_skip = values_by_name.get("reels_skip_rate", 0.0)
        skip_ratio = raw_skip / 100.0 if raw_skip > 1.0 else raw_skip
        skip_ratio = min(1.0, max(0.0, skip_ratio))

        return EpisodeMetricsSnapshot(
            snapshot_id=f"ig-snap-{uuid.uuid4().hex[:12]}",
            episode_id=receipt.episode_id,
            platform=Platform.INSTAGRAM_REEL,
            window=window,
            creator_content_type="REELS",
            views=views,
            reach=reach,
            saved=saved,
            shares=shares,
            reels_skip_rate=skip_ratio,
            ig_reels_avg_watch_time_s=avg_watch_s,
            captured_at=datetime.now(UTC),
        )
