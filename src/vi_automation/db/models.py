"""SQLAlchemy 2 declarative models for V&I Automation (PostgreSQL 18 + pgvector & SQLite)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator, UserDefinedType

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

BIGINT_PK = BigInteger().with_variant(Integer, "sqlite")


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class _PGVectorRawType(UserDefinedType[list[float]]):
    """Lightweight PostgreSQL VECTOR(dim) DDL type avoiding hard pgvector import on Mac."""

    cache_ok = True

    def __init__(self, dim: int = 1024) -> None:
        self.dim = dim

    def get_col_spec(self, **_kw: Any) -> str:
        return f"VECTOR({self.dim})"


class VectorType(TypeDecorator[list[float]]):
    """Cross-dialect 1024-dim embedding column (JSON on SQLite, VECTOR(dim) on Postgres)."""

    impl = JSON
    cache_ok = True

    def __init__(self, dim: int = 1024) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(_PGVectorRawType(self.dim))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value: list[float] | None, dialect: Dialect) -> Any:
        if value is None:
            return None
        floats = [float(v) for v in value]
        if dialect.name == "postgresql":
            return "[" + ",".join(f"{v:.8g}" for v in floats) + "]"
        return floats

    def process_result_value(self, value: Any, dialect: Dialect) -> list[float] | None:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip().lstrip("[").rstrip("]")
            if not stripped:
                return []
            return [float(part) for part in stripped.split(",")]
        return [float(v) for v in value]


class Base(DeclarativeBase):
    """Declarative base with consistent constraint naming."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class RawDocument(Base):
    """Raw external payload captured by vi-fetcher before vi-intake-parser."""

    __tablename__ = "raw_documents"

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    canonical_url: Mapped[str] = mapped_column(String(2048), nullable=False, unique=True)
    raw_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    source_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    registrable_domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    raw_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    etag: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_modified: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    clean_documents: Mapped[list[CleanDocument]] = relationship(back_populates="raw_document")


class StoryCluster(Base):
    """L2 deduplicated cluster merging multi-source reports of the same story."""

    __tablename__ = "story_clusters"

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    cluster_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    channel_profile_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    canonical_title: Mapped[str] = mapped_column(String(512), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    centroid_embedding: Mapped[list[float] | None] = mapped_column(VectorType(1024), nullable=True)
    document_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    distinct_domain_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    clean_documents: Mapped[list[CleanDocument]] = relationship(back_populates="story_cluster")
    verified_claims: Mapped[list[VerifiedClaim]] = relationship(back_populates="story_cluster")
    episodes: Mapped[list[Episode]] = relationship(back_populates="story_cluster")


class CleanDocument(Base):
    """Sanitized document emitted by vi-intake-parser (network_mode: none)."""

    __tablename__ = "clean_documents"

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    raw_document_id: Mapped[int | None] = mapped_column(
        BIGINT_PK, ForeignKey("raw_documents.id", ondelete="SET NULL"), nullable=True
    )
    story_cluster_id: Mapped[int | None] = mapped_column(
        BIGINT_PK, ForeignKey("story_clusters.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    registrable_domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    verdict: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    clean_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    injection_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    pattern_hits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clamav_status: Mapped[str] = mapped_column(String(64), nullable=False, default="clean")
    yara_hits: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    embedding: Mapped[list[float] | None] = mapped_column(VectorType(1024), nullable=True)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    raw_document: Mapped[RawDocument | None] = relationship(back_populates="clean_documents")
    story_cluster: Mapped[StoryCluster | None] = relationship(back_populates="clean_documents")


class Episode(Base):
    """Canonical multi-format episode record and persisted StorySpec payload."""

    __tablename__ = "episodes"

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    episode_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    channel_profile_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    story_cluster_id: Mapped[int | None] = mapped_column(
        BIGINT_PK, ForeignKey("story_clusters.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, default="en-US")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft", index=True)
    narrative_archetype: Mapped[str] = mapped_column(String(128), nullable=False)
    hook_archetype: Mapped[str] = mapped_column(String(128), nullable=False)
    hook_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    topic_embedding: Mapped[list[float] | None] = mapped_column(VectorType(1024), nullable=True)
    hook_embedding: Mapped[list[float] | None] = mapped_column(VectorType(1024), nullable=True)
    story_spec_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    contains_realistic_synthetic_media: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    seamless_loop: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    story_cluster: Mapped[StoryCluster | None] = relationship(back_populates="episodes")
    checkpoints: Mapped[list[EpisodeStageCheckpoint]] = relationship(back_populates="episode")
    verified_claims: Mapped[list[VerifiedClaim]] = relationship(back_populates="episode")
    media_assets: Mapped[list[MediaAssetLedger]] = relationship(back_populates="episode")


class VerifiedClaim(Base):
    """Cross-family verified factual claim backed by verbatim quote and domain provenance."""

    __tablename__ = "verified_claims"

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    claim_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    story_cluster_id: Mapped[int | None] = mapped_column(
        BIGINT_PK, ForeignKey("story_clusters.id", ondelete="SET NULL"), nullable=True, index=True
    )
    episode_id: Mapped[int | None] = mapped_column(
        BIGINT_PK, ForeignKey("episodes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    subject_key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    verbatim_quote: Mapped[str] = mapped_column(Text, nullable=False)
    source_urls: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    registrable_domains: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    is_official_primary_source: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_controversial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_by: Mapped[str] = mapped_column(String(128), nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    superseded_by_id: Mapped[int | None] = mapped_column(
        BIGINT_PK, ForeignKey("verified_claims.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    story_cluster: Mapped[StoryCluster | None] = relationship(back_populates="verified_claims")
    episode: Mapped[Episode | None] = relationship(back_populates="verified_claims")


class MediaAssetLedger(Base):
    """Immutable VSEC-39 provenance ledger for every image, video, voice, and music asset."""

    __tablename__ = "media_asset_ledger"

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    asset_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    episode_id: Mapped[int | None] = mapped_column(
        BIGINT_PK, ForeignKey("episodes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    asset_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_platform: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    license_code: Mapped[str] = mapped_column(String(64), nullable=False)
    commercial_cleared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    share_alike_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attribution_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attribution_line: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_audio: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    content_id_claim_free: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_synthetic_realistic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    contains_identifiable_person_or_logo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    intake_verdict: Mapped[str] = mapped_column(String(32), nullable=False, default="clean")
    local_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    downloaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    episode: Mapped[Episode | None] = relationship(back_populates="media_assets")


class LoreEntry(Base):
    """Profile 3 air-gapped world, character, timeline, and physics canon with U5 sheet SHA-256."""

    __tablename__ = "lore_entries"
    __table_args__ = (Index("ix_lore_entries_world_kind_canon", "world_slug", "kind", "is_canon"),)

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    entry_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    world_slug: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    epoch: Mapped[str | None] = mapped_column(String(128), nullable=True)
    seq_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    visual_dna_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    voice_profile_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    character_sheet_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    character_sheet_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    canon_facts: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    is_canon: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    source_episode_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(VectorType(1024), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class EpisodeStageCheckpoint(Base):
    """Crash-safe atomic checkpoint across story -> audio -> assets -> render -> qa -> publish."""

    __tablename__ = "episode_stage_checkpoints"
    __table_args__ = (
        UniqueConstraint("episode_id", "stage", name="uq_episode_stage_checkpoints_ep_stage"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    episode_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("episodes.episode_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    artifact_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    episode: Mapped[Episode] = relationship(back_populates="checkpoints")


class ConfirmationTicketRow(Base):
    """Single-use owner publish approval ticket (VSEC-35, VSEC-38)."""

    __tablename__ = "confirmation_tickets"

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    ticket_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    episode_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    privacy_status: Mapped[str] = mapped_column(String(32), nullable=False, default="private")
    approved_by: Mapped[str] = mapped_column(String(128), nullable=False)
    signature: Mapped[str] = mapped_column(String(256), nullable=False)
    consumed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PublishOutboxRow(Base):
    """Durable publish outbox enforcing upload idempotency per (episode, platform, sha256)."""

    __tablename__ = "publish_outbox"
    __table_args__ = (
        UniqueConstraint(
            "episode_id",
            "platform",
            "artifact_sha256",
            name="uq_publish_outbox_ep_platform_sha",
        ),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    outbox_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    episode_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="awaiting_approval", index=True
    )
    ticket_id: Mapped[str | None] = mapped_column(
        String(128),
        ForeignKey("confirmation_tickets.ticket_id", ondelete="SET NULL"),
        nullable=True,
    )
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    jitter_applied_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    contains_synthetic_media: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tags_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class PublishReceiptRow(Base):
    """Immutable receipt persisted by vi-publisher after successful upload."""

    __tablename__ = "publish_receipts"
    __table_args__ = (
        UniqueConstraint(
            "episode_id",
            "platform",
            "artifact_sha256",
            name="uq_publish_receipts_ep_platform_sha",
        ),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    receipt_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    outbox_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("publish_outbox.outbox_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    episode_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    remote_id: Mapped[str] = mapped_column(String(256), nullable=False)
    remote_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    privacy_status: Mapped[str] = mapped_column(String(32), nullable=False)
    contains_synthetic_media: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class EpisodeMetricsSnapshotRow(Base):
    """Post-publish analytics snapshot at T+24h, T+7d, and T+28d."""

    __tablename__ = "episode_metrics_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "episode_id",
            "platform",
            "window",
            name="uq_metrics_ep_platform_window",
        ),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    snapshot_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    episode_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    window: Mapped[str] = mapped_column(String(16), nullable=False)
    creator_content_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    views: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    estimated_minutes_watched: Mapped[float | None] = mapped_column(Float, nullable=True)
    average_view_percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    subscribers_gained: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_revenue_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    reels_skip_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    ig_reels_avg_watch_time_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    reach: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    saved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shares: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class TemplatePerformanceScoreRow(Base):
    """EWMA + Thompson Sampling Beta bandit state for visual/hook optimization."""

    __tablename__ = "template_performance_scores"
    __table_args__ = (
        UniqueConstraint(
            "profile_id",
            "visual_grammar_key",
            "hook_archetype",
            name="uq_template_scores_profile_grammar_hook",
        ),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    profile_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    visual_grammar_key: Mapped[str] = mapped_column(String(255), nullable=False)
    hook_archetype: Mapped[str] = mapped_column(String(128), nullable=False)
    alpha: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    beta: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    ewma_reward: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class VisualRotationHistoryRow(Base):
    """Anti-template rotation ledger recording visual-grammar plans and frame pHashes."""

    __tablename__ = "visual_rotation_history"
    __table_args__ = (
        Index("ix_visual_rotation_profile_recorded", "channel_profile_id", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    episode_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    channel_profile_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    narrative_archetype: Mapped[str] = mapped_column(String(128), nullable=False)
    hook_archetype: Mapped[str] = mapped_column(String(128), nullable=False)
    visual_grammar_sequence: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    layout_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    frame_phash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class OAuthTokenStateRow(Base):
    """G2 OAuth expiry state for Google (7d testing) and Meta (60d / refresh day 45) tokens."""

    __tablename__ = "oauth_token_states"

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="production")
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    refresh_at_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    needs_refresh: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    warning_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class ChannelStyleExemplar(Base):
    """U16 few-shot golden exemplars & anti-patterns promoted weekly from analytics."""

    __tablename__ = "channel_style_exemplars"
    __table_args__ = (
        Index(
            "ix_channel_style_exemplars_profile_kind_promoted",
            "channel_profile_id",
            "kind",
            "promoted_at",
        ),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    exemplar_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    channel_profile_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    episode_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    hook_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    script_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    retention_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    skip_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    promoted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )


class GenerationJob(Base):
    """Persistent Concept Studio generation job queue consumed by vi-worker (U20)."""

    __tablename__ = "generation_jobs"
    __table_args__ = (Index("ix_generation_jobs_status_created", "status", "created_at"),)

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    episode_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    channel_profile_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    source_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    concept_title: Mapped[str] = mapped_column(String(512), nullable=False)
    concept_payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    recipe_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    current_stage: Mapped[str] = mapped_column(String(64), nullable=False, default="queued")
    hook_candidates_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    selected_hook_idx: Mapped[int | None] = mapped_column(Integer, nullable=True)
    owner_overrides_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False, default="owner")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReusableMediaAsset(Base):
    """Content-addressed semantic media cache indexed by 1024-dim bge-m3 HNSW vector (U21)."""

    __tablename__ = "reusable_media_assets"
    __table_args__ = (
        Index("ix_reusable_media_assets_kind_cleared", "asset_kind", "commercial_cleared"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    asset_kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    cache_rel_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    duration_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    style_kit: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    semantic_caption: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tags_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    embedding: Mapped[list[float] | None] = mapped_column(VectorType(1024), nullable=True)
    license_code: Mapped[str] = mapped_column(String(64), nullable=False)
    commercial_cleared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    attribution_line: Mapped[str | None] = mapped_column(Text, nullable=True)
    reuse_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class EpisodeTrajectory(Base):
    """Complete RL trajectory (context, arm, sanitized prompts, proxy/real rewards, reflections)."""

    __tablename__ = "episode_trajectories"
    __table_args__ = (
        Index("ix_episode_trajectories_profile_policy", "channel_profile_id", "policy_version"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    episode_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("episodes.episode_id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    channel_profile_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v1")
    bandit_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="exploit")
    context_vector_json: Mapped[list[float]] = mapped_column(JSON, nullable=False, default=list)
    action_arm_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    prompt_messages_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    proxy_reward_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    proxy_reward_scalar: Mapped[float | None] = mapped_column(Float, nullable=True)
    real_reward_24h: Mapped[float | None] = mapped_column(Float, nullable=True)
    real_reward_7d: Mapped[float | None] = mapped_column(Float, nullable=True)
    real_reward_28d: Mapped[float | None] = mapped_column(Float, nullable=True)
    reflection_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class HumanPreference(Base):
    """Pairwise preference and owner rating feedback feeding RL Layers 1-3 (U22-U24)."""

    __tablename__ = "human_preferences"
    __table_args__ = (
        Index(
            "ix_human_preferences_profile_kind_created",
            "channel_profile_id",
            "comparison_kind",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    pref_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    channel_profile_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    comparison_kind: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    prompt_context: Mapped[str] = mapped_column(Text, nullable=False, default="")
    chosen_ref: Mapped[str] = mapped_column(String(256), nullable=False)
    chosen_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    rejected_ref: Mapped[str | None] = mapped_column(String(256), nullable=True)
    rejected_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    rating_1_to_5: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason_tags_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    reason_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    elo_delta: Mapped[float | None] = mapped_column(Float, nullable=True)
    labeled_by: Mapped[str] = mapped_column(String(128), nullable=False, default="owner")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )


class BeatRetentionCurve(Base):
    """Per-beat retention cliff attribution aligned from YouTube 100-bin / IG curves (U22)."""

    __tablename__ = "beat_retention_curves"
    __table_args__ = (
        UniqueConstraint(
            "episode_id",
            "platform",
            "window",
            "beat_id",
            name="uq_beat_retention_ep_plat_win_beat",
        ),
        Index("ix_beat_retention_ep_cliff", "episode_id", "cliff_tag"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    episode_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("episodes.episode_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    window: Mapped[str] = mapped_column(String(16), nullable=False)
    beat_id: Mapped[str] = mapped_column(String(128), nullable=False)
    beat_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    start_s: Mapped[float] = mapped_column(Float, nullable=False)
    end_s: Mapped[float] = mapped_column(Float, nullable=False)
    retention_start_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    retention_end_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    drop_velocity_per_s: Mapped[float] = mapped_column(Float, nullable=False)
    relative_perf_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    cliff_tag: Mapped[str] = mapped_column(String(32), nullable=False, default="stable", index=True)
    visual_grammar: Mapped[str | None] = mapped_column(String(64), nullable=True)
    registry_block_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class ViKgNode(Base):
    """Offline Postgres Concept Graph node linking episodes, topics, and Second Brain notes."""

    __tablename__ = "vi_kg_nodes"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('concept', 'entity', 'episode', 'note', 'topic', 'event', 'mechanism')",
            name="vi_kg_nodes_kind",
        ),
        Index("ix_vi_kg_nodes_kind_flagged", "kind", "flagged"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    slug: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="concept", index=True)
    channel_profile_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    source_ref: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class ViKgEdge(Base):
    """Directed relationship edge inside the offline Postgres Concept Graph."""

    __tablename__ = "vi_kg_edges"
    __table_args__ = (
        CheckConstraint(
            "relation IN ('explains', 'depends_on', 'causes', 'contrasts_with', "
            "'part_of', 'covers', 'relates_to')",
            name="vi_kg_edges_relation",
        ),
        CheckConstraint("weight >= 0.0 AND weight <= 10.0", name="vi_kg_edges_weight"),
        UniqueConstraint(
            "src_id",
            "dst_id",
            "relation",
            "source_ref",
            name="uq_vi_kg_edges_src_dst_rel_src",
        ),
        Index("ix_vi_kg_edges_src_flagged", "src_id", "flagged"),
        Index("ix_vi_kg_edges_dst_flagged", "dst_id", "flagged"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, Identity(always=False), primary_key=True)
    src_id: Mapped[int] = mapped_column(
        BIGINT_PK, ForeignKey("vi_kg_nodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dst_id: Mapped[int] = mapped_column(
        BIGINT_PK, ForeignKey("vi_kg_nodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relation: Mapped[str] = mapped_column(
        String(32), nullable=False, default="relates_to", index=True
    )
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    source_ref: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
