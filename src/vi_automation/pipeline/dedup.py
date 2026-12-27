"""4-Tier Semantic Deduplication engine compatible with BAAI/bge-m3 1024-dim vectors.

Tiers (VD10):
- L1: Canonical URL / SHA-256 exact match -> skip immediately.
- L2: Raw cluster cosine >= 0.90 (14-day window) -> merge into existing StoryCluster.
- L3: Cross-episode topic cosine >= 0.82 (180-day window) -> block duplicate topic.
- L4: Opening hook cosine >= 0.78 (or > 25% 3-gram overlap) -> require hook rewrite.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Protocol, runtime_checkable
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from vi_automation.db.models import CleanDocument, Episode, RawDocument, StoryCluster

L2_CLUSTER_THRESHOLD = 0.90
L2_WINDOW_DAYS = 14
L3_TOPIC_BLOCK_THRESHOLD = 0.82
L3_SEQUEL_BAND_MIN = 0.75
L3_COOLDOWN_DAYS = 180
L4_HOOK_BLOCK_THRESHOLD = 0.78
L4_TRIGRAM_OVERLAP_THRESHOLD = 0.25

_TRACKING_PARAM_PREFIXES = ("utm_", "mc_", "fbclid", "gclid", "ref", "si")
_WORD_RE = re.compile(r"[a-z0-9]+")


class DedupAction(StrEnum):
    """Action returned by the 4-tier deduplication engine."""

    ALLOW = "allow"
    SKIP = "skip"
    MERGE_CLUSTER = "merge_cluster"
    BLOCK_TOPIC = "block_topic"
    REQUIRE_SEQUEL_DELTA = "require_sequel_delta"
    REWRITE_HOOK = "rewrite_hook"


class DedupDecision(BaseModel):
    """Structured result from evaluating one deduplication tier."""

    model_config = ConfigDict(extra="forbid")

    tier: str = Field(min_length=2)
    action: DedupAction
    similarity: float = Field(default=0.0, ge=0.0, le=1.0001)
    matched_id: str | None = None
    reason: str = ""


@dataclass(frozen=True, slots=True)
class VectorRecord:
    """Single stored vector candidate with metadata for cosine similarity search."""

    record_id: str
    embedding: tuple[float, ...]
    created_at: datetime
    channel_profile_id: str | None = None
    text: str = ""


@runtime_checkable
class VectorStoreBackend(Protocol):
    """Abstraction supporting pure-Python SQLite/in-memory math and pgvector queries."""

    def find_exact_raw(self, canonical_url: str, sha256: str) -> str | None: ...

    def list_cluster_vectors(self, *, since: datetime) -> list[VectorRecord]: ...

    def list_episode_topic_vectors(
        self, *, channel_profile_id: str, since: datetime
    ) -> list[VectorRecord]: ...

    def list_recent_hook_vectors(
        self, *, channel_profile_id: str, limit: int = 30
    ) -> list[VectorRecord]: ...


def canonicalize_url(url: str) -> str:
    """Strip tracking query params and fragments while normalizing scheme and host."""
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    filtered_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not any(k.lower().startswith(prefix) for prefix in _TRACKING_PARAM_PREFIXES)
    ]
    filtered_params.sort()
    clean_query = urlencode(filtered_params)
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((scheme, netloc, path, "", clean_query, ""))


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Pure-Python cosine similarity compatible with 1024-dim BAAI/bge-m3 vectors."""
    if len(vec_a) != len(vec_b) or not vec_a:
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for x, y in zip(vec_a, vec_b, strict=True):
        dot += x * y
        norm_a += x * x
        norm_b += y * y
    denom = math.sqrt(norm_a) * math.sqrt(norm_b)
    if denom == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / denom))


def trigram_overlap(text_a: str, text_b: str) -> float:
    """Return fraction of 3-grams in `text_a` appearing in `text_b`."""
    tokens_a = _WORD_RE.findall(text_a.lower())
    tokens_b = _WORD_RE.findall(text_b.lower())
    if len(tokens_a) < 3 or len(tokens_b) < 3:
        return 0.0
    grams_a = {tuple(tokens_a[i : i + 3]) for i in range(len(tokens_a) - 2)}
    grams_b = {tuple(tokens_b[i : i + 3]) for i in range(len(tokens_b) - 2)}
    if not grams_a:
        return 0.0
    return len(grams_a & grams_b) / len(grams_a)


def text_to_deterministic_vector(text: str, dim: int = 1024) -> list[float]:
    """Deterministic normalized bag-of-words projection for offline tests/fallback."""
    vec = [0.0] * dim
    tokens = _WORD_RE.findall(text.lower())
    if not tokens:
        return vec
    for token in tokens:
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class InMemoryVectorBackend:
    """In-memory VectorStoreBackend ideal for fast isolated unit tests."""

    def __init__(self) -> None:
        self.raw_urls: dict[str, str] = {}
        self.raw_hashes: dict[str, str] = {}
        self.cluster_vectors: list[VectorRecord] = []
        self.episode_topic_vectors: list[VectorRecord] = []
        self.hook_vectors: list[VectorRecord] = []

    def add_raw(self, raw_id: str, url: str, sha256: str) -> None:
        self.raw_urls[canonicalize_url(url)] = raw_id
        self.raw_hashes[sha256.lower()] = raw_id

    def find_exact_raw(self, canonical_url: str, sha256: str) -> str | None:
        if canonical_url in self.raw_urls:
            return self.raw_urls[canonical_url]
        return self.raw_hashes.get(sha256.lower())

    def list_cluster_vectors(self, *, since: datetime) -> list[VectorRecord]:
        cutoff = _ensure_utc(since)
        return [r for r in self.cluster_vectors if _ensure_utc(r.created_at) >= cutoff]

    def list_episode_topic_vectors(
        self, *, channel_profile_id: str, since: datetime
    ) -> list[VectorRecord]:
        cutoff = _ensure_utc(since)
        return [
            r
            for r in self.episode_topic_vectors
            if r.channel_profile_id == channel_profile_id and _ensure_utc(r.created_at) >= cutoff
        ]

    def list_recent_hook_vectors(
        self, *, channel_profile_id: str, limit: int = 30
    ) -> list[VectorRecord]:
        filtered = [r for r in self.hook_vectors if r.channel_profile_id == channel_profile_id]
        filtered.sort(key=lambda r: _ensure_utc(r.created_at), reverse=True)
        return filtered[:limit]


class SQLAlchemyVectorBackend:
    """Database-backed VectorStoreBackend working on both SQLite and PostgreSQL 18 + pgvector."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def find_exact_raw(self, canonical_url: str, sha256: str) -> str | None:
        row = self.session.execute(
            select(RawDocument).where(
                (RawDocument.canonical_url == canonical_url)
                | (RawDocument.sha256 == sha256.lower())
            )
        ).scalar_one_or_none()
        if row is not None:
            return str(row.id)
        clean = self.session.execute(
            select(CleanDocument).where(CleanDocument.sha256 == sha256.lower())
        ).scalar_one_or_none()
        return clean.doc_id if clean is not None else None

    def list_cluster_vectors(self, *, since: datetime) -> list[VectorRecord]:
        rows = (
            self.session.execute(
                select(StoryCluster).where(StoryCluster.created_at >= _ensure_utc(since))
            )
            .scalars()
            .all()
        )
        return [
            VectorRecord(
                record_id=row.cluster_key,
                embedding=tuple(row.centroid_embedding),
                created_at=_ensure_utc(row.created_at),
                channel_profile_id=row.channel_profile_id,
                text=row.canonical_title,
            )
            for row in rows
            if row.centroid_embedding
        ]

    def list_episode_topic_vectors(
        self, *, channel_profile_id: str, since: datetime
    ) -> list[VectorRecord]:
        rows = (
            self.session.execute(
                select(Episode).where(
                    Episode.channel_profile_id == channel_profile_id,
                    Episode.created_at >= _ensure_utc(since),
                )
            )
            .scalars()
            .all()
        )
        return [
            VectorRecord(
                record_id=row.episode_id,
                embedding=tuple(row.topic_embedding),
                created_at=_ensure_utc(row.created_at),
                channel_profile_id=row.channel_profile_id,
                text=row.title,
            )
            for row in rows
            if row.topic_embedding
        ]

    def list_recent_hook_vectors(
        self, *, channel_profile_id: str, limit: int = 30
    ) -> list[VectorRecord]:
        rows = (
            self.session.execute(
                select(Episode)
                .where(Episode.channel_profile_id == channel_profile_id)
                .order_by(Episode.created_at.desc())
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return [
            VectorRecord(
                record_id=row.episode_id,
                embedding=tuple(row.hook_embedding or ()),
                created_at=_ensure_utc(row.created_at),
                channel_profile_id=row.channel_profile_id,
                text=row.hook_text,
            )
            for row in rows
            if row.hook_embedding or row.hook_text
        ]


class DedupEngine:
    """Executes all 4 semantic & exact deduplication gates (L1, L2, L3, L4)."""

    def __init__(
        self,
        backend: VectorStoreBackend,
        *,
        l2_threshold: float = L2_CLUSTER_THRESHOLD,
        l3_threshold: float = L3_TOPIC_BLOCK_THRESHOLD,
        l4_threshold: float = L4_HOOK_BLOCK_THRESHOLD,
        cooldown_days: int = L3_COOLDOWN_DAYS,
    ) -> None:
        self.backend = backend
        self.l2_threshold = l2_threshold
        self.l3_threshold = l3_threshold
        self.l4_threshold = l4_threshold
        self.cooldown_days = cooldown_days

    def check_l1_exact(self, raw_url: str, sha256: str) -> DedupDecision:
        """L1: Exact canonical URL or byte SHA-256 match."""
        canon = canonicalize_url(raw_url)
        matched = self.backend.find_exact_raw(canon, sha256.lower())
        if matched is not None:
            return DedupDecision(
                tier="L1",
                action=DedupAction.SKIP,
                similarity=1.0,
                matched_id=matched,
                reason=f"Exact URL/SHA-256 match with record {matched!r}",
            )
        return DedupDecision(tier="L1", action=DedupAction.ALLOW, reason="No exact match")

    def check_l2_cluster(
        self,
        embedding: Sequence[float],
        *,
        now: datetime | None = None,
    ) -> DedupDecision:
        """L2: Cosine >= 0.90 against recent clusters -> merge for corroboration."""
        current = _ensure_utc(now or datetime.now(UTC))
        since = current - timedelta(days=L2_WINDOW_DAYS)
        best_sim = 0.0
        best_id: str | None = None
        for rec in self.backend.list_cluster_vectors(since=since):
            sim = cosine_similarity(embedding, rec.embedding)
            if sim > best_sim:
                best_sim = sim
                best_id = rec.record_id
        if best_sim >= self.l2_threshold and best_id is not None:
            return DedupDecision(
                tier="L2",
                action=DedupAction.MERGE_CLUSTER,
                similarity=best_sim,
                matched_id=best_id,
                reason=(
                    f"Cluster cosine {best_sim:.3f} >= {self.l2_threshold:.2f}; "
                    f"merge into {best_id}"
                ),
            )
        return DedupDecision(
            tier="L2",
            action=DedupAction.ALLOW,
            similarity=best_sim,
            matched_id=best_id,
            reason="Novel cluster",
        )

    def check_l3_topic_cooldown(
        self,
        channel_profile_id: str,
        topic_embedding: Sequence[float],
        *,
        has_verified_fact_delta: bool = False,
        now: datetime | None = None,
    ) -> DedupDecision:
        """L3: Cosine >= 0.82 within 180-day window blocks duplicate episode topic."""
        current = _ensure_utc(now or datetime.now(UTC))
        since = current - timedelta(days=self.cooldown_days)
        best_sim = 0.0
        best_id: str | None = None
        for rec in self.backend.list_episode_topic_vectors(
            channel_profile_id=channel_profile_id, since=since
        ):
            sim = cosine_similarity(topic_embedding, rec.embedding)
            if sim > best_sim:
                best_sim = sim
                best_id = rec.record_id

        if best_sim >= self.l3_threshold and best_id is not None:
            return DedupDecision(
                tier="L3",
                action=DedupAction.BLOCK_TOPIC,
                similarity=best_sim,
                matched_id=best_id,
                reason=(
                    f"180-day topic cooldown hit: cosine {best_sim:.3f} >= "
                    f"{self.l3_threshold:.2f} against episode {best_id}"
                ),
            )
        if best_sim >= L3_SEQUEL_BAND_MIN and not has_verified_fact_delta and best_id is not None:
            return DedupDecision(
                tier="L3",
                action=DedupAction.REQUIRE_SEQUEL_DELTA,
                similarity=best_sim,
                matched_id=best_id,
                reason=(
                    f"Topic cosine {best_sim:.3f} in sequel band [{L3_SEQUEL_BAND_MIN:.2f}, "
                    f"{self.l3_threshold:.2f}) without verified fact delta"
                ),
            )
        return DedupDecision(
            tier="L3",
            action=DedupAction.ALLOW,
            similarity=best_sim,
            matched_id=best_id,
            reason="Topic clears 180-day cooldown",
        )

    def check_l4_hook_collision(
        self,
        channel_profile_id: str,
        hook_text: str,
        hook_embedding: Sequence[float],
    ) -> DedupDecision:
        """L4: Opening hook cosine >= 0.78 OR > 25% 3-gram overlap forces rewrite."""
        best_sim = 0.0
        best_tri = 0.0
        best_id: str | None = None
        for rec in self.backend.list_recent_hook_vectors(channel_profile_id=channel_profile_id):
            sim = cosine_similarity(hook_embedding, rec.embedding) if rec.embedding else 0.0
            tri = trigram_overlap(hook_text, rec.text) if rec.text else 0.0
            if sim > best_sim or (sim == best_sim and tri > best_tri):
                best_sim = sim
                best_tri = tri
                best_id = rec.record_id
            elif tri > best_tri:
                best_tri = tri
                if best_id is None:
                    best_id = rec.record_id

        if best_sim >= self.l4_threshold and best_id is not None:
            return DedupDecision(
                tier="L4",
                action=DedupAction.REWRITE_HOOK,
                similarity=best_sim,
                matched_id=best_id,
                reason=(
                    f"Opening hook cosine {best_sim:.3f} >= {self.l4_threshold:.2f} "
                    f"against episode {best_id}"
                ),
            )
        if best_tri > L4_TRIGRAM_OVERLAP_THRESHOLD and best_id is not None:
            return DedupDecision(
                tier="L4",
                action=DedupAction.REWRITE_HOOK,
                similarity=best_tri,
                matched_id=best_id,
                reason=(
                    f"Opening hook 3-gram overlap {best_tri:.1%} > "
                    f"{L4_TRIGRAM_OVERLAP_THRESHOLD:.0%} against episode {best_id}"
                ),
            )
        return DedupDecision(
            tier="L4",
            action=DedupAction.ALLOW,
            similarity=best_sim,
            matched_id=best_id,
            reason="Opening hook is distinct",
        )
