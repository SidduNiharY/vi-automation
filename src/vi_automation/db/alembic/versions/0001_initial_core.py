"""Initial core tables: story_clusters, episodes, checkpoints, media_asset_ledger.

Revision ID: 0001_initial_core
Revises:
Create Date: 2026-12-26 00:00:01+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from vi_automation.db.grants import build_role_grant_ddl
from vi_automation.db.models import BIGINT_PK, VectorType

revision: str = "0001_initial_core"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _grant_role(role: str, privileges: str, table: str) -> None:
    op.execute(build_role_grant_ddl(role, privileges, table))


def upgrade() -> None:
    if _is_postgres():
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "story_clusters",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("cluster_key", sa.String(128), nullable=False, unique=True),
        sa.Column("channel_profile_id", sa.String(128), nullable=False),
        sa.Column("canonical_title", sa.String(512), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("centroid_embedding", VectorType(1024), nullable=True),
        sa.Column("document_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("distinct_domain_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(32), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_story_clusters_channel_profile_id", "story_clusters", ["channel_profile_id"]
    )
    op.create_index("ix_story_clusters_status", "story_clusters", ["status"])

    op.create_table(
        "episodes",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("episode_id", sa.String(128), nullable=False, unique=True),
        sa.Column("channel_profile_id", sa.String(128), nullable=False),
        sa.Column(
            "story_cluster_id",
            BIGINT_PK,
            sa.ForeignKey("story_clusters.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("language_code", sa.String(16), nullable=False, server_default="en-US"),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("narrative_archetype", sa.String(128), nullable=False),
        sa.Column("hook_archetype", sa.String(128), nullable=False),
        sa.Column("hook_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("topic_embedding", VectorType(1024), nullable=True),
        sa.Column("hook_embedding", VectorType(1024), nullable=True),
        sa.Column("story_spec_json", sa.JSON(), nullable=False),
        sa.Column(
            "contains_realistic_synthetic_media",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("seamless_loop", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_episodes_channel_profile_id", "episodes", ["channel_profile_id"])
    op.create_index("ix_episodes_status", "episodes", ["status"])
    op.create_index("ix_episodes_created_at", "episodes", ["created_at"])
    op.create_index("ix_episodes_published_at", "episodes", ["published_at"])

    op.create_table(
        "episode_stage_checkpoints",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column(
            "episode_id",
            sa.String(128),
            sa.ForeignKey("episodes.episode_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("stage", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("artifact_sha256", sa.String(64), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("episode_id", "stage", name="uq_episode_stage_checkpoints_ep_stage"),
    )
    op.create_index(
        "ix_episode_stage_checkpoints_episode_id", "episode_stage_checkpoints", ["episode_id"]
    )

    op.create_table(
        "media_asset_ledger",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("asset_id", sa.String(128), nullable=False, unique=True),
        sa.Column(
            "episode_id",
            BIGINT_PK,
            sa.ForeignKey("episodes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("asset_sha256", sa.String(64), nullable=False),
        sa.Column("source_platform", sa.String(128), nullable=False),
        sa.Column("source_url", sa.String(2048), nullable=True),
        sa.Column("model_id", sa.String(128), nullable=True),
        sa.Column("license_code", sa.String(64), nullable=False),
        sa.Column("commercial_cleared", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("share_alike_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("attribution_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("attribution_line", sa.Text(), nullable=True),
        sa.Column("is_audio", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("content_id_claim_free", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "is_synthetic_realistic", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column(
            "contains_identifiable_person_or_logo",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("intake_verdict", sa.String(32), nullable=False, server_default="clean"),
        sa.Column("local_path", sa.String(1024), nullable=True),
        sa.Column("downloaded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_media_asset_ledger_episode_id", "media_asset_ledger", ["episode_id"])
    op.create_index("ix_media_asset_ledger_asset_sha256", "media_asset_ledger", ["asset_sha256"])
    op.create_index(
        "ix_media_asset_ledger_source_platform", "media_asset_ledger", ["source_platform"]
    )

    if _is_postgres():
        for table in (
            "story_clusters",
            "episodes",
            "episode_stage_checkpoints",
            "media_asset_ledger",
        ):
            _grant_role("vi_app", "SELECT, INSERT, UPDATE, DELETE", table)
            _grant_role("vi_ro", "SELECT", table)
        _grant_role("vi_bot", "SELECT", "episodes")
        _grant_role("vi_publisher", "SELECT", "episodes")


def downgrade() -> None:
    op.drop_table("media_asset_ledger")
    op.drop_table("episode_stage_checkpoints")
    op.drop_table("episodes")
    op.drop_table("story_clusters")
