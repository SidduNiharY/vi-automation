"""Deterministic per-host token-bucket rate limiter and YouTube 30-day cache TTL guard."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

YOUTUBE_CACHE_TTL_SECONDS = 30 * 24 * 3600


class RateLimitExceededError(RuntimeError):
    """Raised when a non-blocking rate-limit acquisition fails."""

    def __init__(self, host: str, retry_after_s: float) -> None:
        self.host = host
        self.retry_after_s = retry_after_s
        super().__init__(f"Rate limit exceeded for {host}; retry after {retry_after_s:.2f}s")


class CacheTTLError(ValueError):
    """Raised when cached YouTube API data exceeds the 30-day Developer Policy TTL."""


@dataclass(frozen=True, slots=True)
class HostRateRule:
    """Verified primary-source rate-limit & cache-TTL rule for one upstream host."""

    host: str
    max_tokens: float
    refill_per_second: float
    min_interval_s: float = 0.0
    max_concurrency: int = 4
    cache_ttl_seconds: int | None = None


DEFAULT_HOST_RATE_RULES: dict[str, HostRateRule] = {
    # Profile 1 — Tech & AI
    "export.arxiv.org": HostRateRule(
        host="export.arxiv.org",
        max_tokens=1.0,
        refill_per_second=1.0 / 3.0,
        min_interval_s=3.0,
        max_concurrency=1,
    ),
    "arxiv.org": HostRateRule(
        host="arxiv.org",
        max_tokens=1.0,
        refill_per_second=1.0 / 3.0,
        min_interval_s=3.0,
        max_concurrency=1,
    ),
    "api.openalex.org": HostRateRule(
        host="api.openalex.org",
        max_tokens=30.0,
        refill_per_second=30.0,
        min_interval_s=0.0,
        max_concurrency=5,
    ),
    "api.crossref.org": HostRateRule(
        host="api.crossref.org",
        max_tokens=3.0,
        refill_per_second=3.0,
        min_interval_s=0.0,
        max_concurrency=3,
    ),
    "hacker-news.firebaseio.com": HostRateRule(
        host="hacker-news.firebaseio.com",
        max_tokens=5.0,
        refill_per_second=5.0,
        min_interval_s=0.0,
        max_concurrency=4,
    ),
    "api.github.com": HostRateRule(
        host="api.github.com",
        max_tokens=5.0,
        refill_per_second=1.0,
        min_interval_s=0.2,
        max_concurrency=4,
    ),
    "github.com": HostRateRule(
        host="github.com",
        max_tokens=2.0,
        refill_per_second=0.5,
        min_interval_s=1.0,
        max_concurrency=2,
    ),
    "huggingface.co": HostRateRule(
        host="huggingface.co",
        max_tokens=5.0,
        refill_per_second=3.0,
        min_interval_s=0.2,
        max_concurrency=3,
    ),
    # Profile 2 — History, Psychology & Data
    "www.loc.gov": HostRateRule(
        host="www.loc.gov",
        max_tokens=15.0,
        refill_per_second=15.0 / 60.0,
        min_interval_s=4.0,
        max_concurrency=1,
    ),
    "tile.loc.gov": HostRateRule(
        host="tile.loc.gov",
        max_tokens=10.0,
        refill_per_second=150.0 / 60.0,
        min_interval_s=0.4,
        max_concurrency=2,
    ),
    "api.si.edu": HostRateRule(
        host="api.si.edu",
        max_tokens=10.0,
        refill_per_second=1000.0 / 3600.0,
        min_interval_s=0.5,
        max_concurrency=3,
    ),
    "eutils.ncbi.nlm.nih.gov": HostRateRule(
        host="eutils.ncbi.nlm.nih.gov",
        max_tokens=3.0,
        refill_per_second=3.0,
        min_interval_s=0.1,
        max_concurrency=3,
    ),
    "pmc.ncbi.nlm.nih.gov": HostRateRule(
        host="pmc.ncbi.nlm.nih.gov",
        max_tokens=3.0,
        refill_per_second=3.0,
        min_interval_s=0.2,
        max_concurrency=2,
    ),
    "en.wikipedia.org": HostRateRule(
        host="en.wikipedia.org",
        max_tokens=10.0,
        refill_per_second=200.0 / 60.0,
        min_interval_s=0.3,
        max_concurrency=3,
    ),
    "api.wikimedia.org": HostRateRule(
        host="api.wikimedia.org",
        max_tokens=10.0,
        refill_per_second=200.0 / 60.0,
        min_interval_s=0.3,
        max_concurrency=3,
    ),
    "commons.wikimedia.org": HostRateRule(
        host="commons.wikimedia.org",
        max_tokens=10.0,
        refill_per_second=200.0 / 60.0,
        min_interval_s=0.3,
        max_concurrency=3,
    ),
    "api.worldbank.org": HostRateRule(
        host="api.worldbank.org",
        max_tokens=4.0,
        refill_per_second=2.0,
        min_interval_s=0.5,
        max_concurrency=2,
    ),
    "ourworldindata.org": HostRateRule(
        host="ourworldindata.org",
        max_tokens=4.0,
        refill_per_second=2.0,
        min_interval_s=0.5,
        max_concurrency=2,
    ),
    # Trends & Archival Media
    "trends.google.com": HostRateRule(
        host="trends.google.com",
        max_tokens=1.0,
        refill_per_second=1.0 / 60.0,
        min_interval_s=60.0,
        max_concurrency=1,
    ),
    "www.googleapis.com": HostRateRule(
        host="www.googleapis.com",
        max_tokens=10.0,
        refill_per_second=5.0,
        min_interval_s=0.2,
        max_concurrency=3,
        cache_ttl_seconds=YOUTUBE_CACHE_TTL_SECONDS,
    ),
    "images-api.nasa.gov": HostRateRule(
        host="images-api.nasa.gov",
        max_tokens=4.0,
        refill_per_second=2.0,
        min_interval_s=0.5,
        max_concurrency=2,
    ),
    "api.openverse.org": HostRateRule(
        host="api.openverse.org",
        max_tokens=10.0,
        refill_per_second=100.0 / 60.0,
        min_interval_s=0.6,
        max_concurrency=2,
    ),
    "api.pexels.com": HostRateRule(
        host="api.pexels.com",
        max_tokens=5.0,
        refill_per_second=200.0 / 3600.0,
        min_interval_s=1.0,
        max_concurrency=2,
    ),
}

_FALLBACK_RULE = HostRateRule(
    host="*",
    max_tokens=2.0,
    refill_per_second=1.0,
    min_interval_s=1.0,
    max_concurrency=2,
)


@dataclass
class _BucketState:
    tokens: float
    last_refill: float
    last_request: float | None = None


def is_cache_entry_fresh(
    fetched_at: datetime,
    *,
    max_ttl_seconds: int = YOUTUBE_CACHE_TTL_SECONDS,
    now: datetime | None = None,
) -> bool:
    """Return True if cached upstream data is within its legal TTL (e.g. YouTube 30d)."""
    current = now or datetime.now(UTC)
    if fetched_at.tzinfo is None:
        fetched_at = fetched_at.replace(tzinfo=UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    return (current - fetched_at) < timedelta(seconds=max_ttl_seconds)


class TokenBucketRateLimiter:
    """Deterministic per-host token bucket + minimum-interval rate limiter."""

    def __init__(
        self,
        rules: dict[str, HostRateRule] | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._rules: dict[str, HostRateRule] = dict(DEFAULT_HOST_RATE_RULES)
        if rules:
            self._rules.update({k.lower(): v for k, v in rules.items()})
        self._clock = clock
        self._sleeper = sleeper
        self._buckets: dict[str, _BucketState] = {}

    def rule_for(self, host: str) -> HostRateRule:
        """Return configured rate rule for a hostname (case-insensitive)."""
        return self._rules.get(host.lower(), _FALLBACK_RULE)

    def _get_bucket(self, host: str, now: float) -> tuple[HostRateRule, _BucketState]:
        key = host.lower()
        rule = self.rule_for(key)
        bucket = self._buckets.get(key)
        if bucket is None:
            bucket = _BucketState(tokens=rule.max_tokens, last_refill=now, last_request=None)
            self._buckets[key] = bucket
        else:
            elapsed = max(0.0, now - bucket.last_refill)
            bucket.tokens = min(rule.max_tokens, bucket.tokens + elapsed * rule.refill_per_second)
            bucket.last_refill = now
        return rule, bucket

    @staticmethod
    def _wait_for_bucket(rule: HostRateRule, bucket: _BucketState, now: float) -> float:
        wait_tokens = 0.0
        if bucket.tokens < 1.0:
            deficit = 1.0 - bucket.tokens
            wait_tokens = deficit / rule.refill_per_second
        wait_interval = 0.0
        if bucket.last_request is not None and rule.min_interval_s > 0.0:
            elapsed_since_last = now - bucket.last_request
            if elapsed_since_last < rule.min_interval_s:
                wait_interval = rule.min_interval_s - elapsed_since_last
        return max(wait_tokens, wait_interval)

    def compute_wait_seconds(self, host: str) -> float:
        """Return how many seconds must elapse before `host` can issue a request."""
        now = self._clock()
        rule, bucket = self._get_bucket(host, now)
        return self._wait_for_bucket(rule, bucket, now)

    def try_acquire(self, host: str) -> None:
        """Attempt immediate token acquisition or raise RateLimitExceededError."""
        now = self._clock()
        rule, bucket = self._get_bucket(host, now)
        wait_s = self._wait_for_bucket(rule, bucket, now)
        if wait_s > 0.0:
            raise RateLimitExceededError(host=host, retry_after_s=wait_s)
        bucket.tokens = max(0.0, bucket.tokens - 1.0)
        bucket.last_request = now

    async def acquire(self, host: str) -> float:
        """Wait deterministically if needed, then consume one token; returns seconds waited."""
        total_waited = 0.0
        while True:
            wait_s = self.compute_wait_seconds(host)
            if wait_s <= 0.0:
                now = self._clock()
                _, bucket = self._get_bucket(host, now)
                bucket.tokens = max(0.0, bucket.tokens - 1.0)
                bucket.last_request = now
                return total_waited
            await self._sleeper(wait_s)
            total_waited += wait_s

    def enforce_cache_ttl(
        self, host: str, fetched_at: datetime, now: datetime | None = None
    ) -> None:
        """Raise CacheTTLError if a cached entry for `host` exceeded its mandatory TTL."""
        rule = self.rule_for(host)
        if rule.cache_ttl_seconds is None:
            return
        if not is_cache_entry_fresh(fetched_at, max_ttl_seconds=rule.cache_ttl_seconds, now=now):
            raise CacheTTLError(
                f"Cached entry for {host} fetched at {fetched_at.isoformat()} exceeded "
                f"mandatory TTL of {rule.cache_ttl_seconds}s"
            )
