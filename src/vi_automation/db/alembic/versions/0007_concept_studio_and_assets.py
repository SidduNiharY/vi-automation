"""Concept Studio generation_jobs and pgvector reusable_media_assets tables (U20, U21).

Revision ID: 0007_concept_studio_and_assets
Revises: 0006_channel_style_exemplars
Create Date: 2026-12-31 00:00:07+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from vi_automation.db.grants import build_role_grant_ddl
from vi_automation.db.models import BIGINT_PK, VectorType

revision: str = "0007_concept_studio_and_assets"
down_revision: str | Sequence[str] | None = "0006_channel_style_exemplars"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _grant_role(role: str, privileges: str, table: str) -> None:
    op.execute(build_role_grant_ddl(role, privileges, table))


def upgrade() -> None:
    op.create_table(
        "generation_jobs",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("job_id", sa.String(128), nullable=False, unique=True),
        sa.Column("episode_id", sa.String(128), nullable=True),
        sa.Column("channel_profile_id", sa.String(128), nullable=False),
        sa.Column("source_kind", sa.String(32), nullable=False),
        sa.Column("concept_title", sa.String(512), nullable=False),
        sa.Column("concept_payload_json", sa.JSON(), nullable=False),
        sa.Column("recipe_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("current_stage", sa.String(64), nullable=False, server_default="queued"),
        sa.Column("hook_candidates_json", sa.JSON(), nullable=False),
        sa.Column("selected_hook_idx", sa.Integer(), nullable=True),
        sa.Column("owner_overrides_json", sa.JSON(), nullable=False),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(128), nullable=False, server_default="owner"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_generation_jobs_episode_id", "generation_jobs", ["episode_id"])
    op.create_index(
        "ix_generation_jobs_channel_profile_id", "generation_jobs", ["channel_profile_id"]
    )
    op.create_index("ix_generation_jobs_status", "generation_jobs", ["status"])
    op.create_index("ix_generation_jobs_created_at", "generation_jobs", ["created_at"])
    op.create_index(
        "ix_generation_jobs_status_created", "generation_jobs", ["status", "created_at"]
    )

    op.create_table(
        "reusable_media_assets",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("sha256", sa.String(64), nullable=False, unique=True),
        sa.Column("asset_kind", sa.String(32), nullable=False),
        sa.Column("cache_rel_path", sa.String(1024), nullable=False),
        sa.Column("mime_type", sa.String(128), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("duration_s", sa.Float(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("fps", sa.Float(), nullable=True),
        sa.Column("style_kit", sa.String(64), nullable=True),
        sa.Column("semantic_caption", sa.Text(), nullable=False, server_default=""),
        sa.Column("tags_json", sa.JSON(), nullable=False),
        sa.Column("embedding", VectorType(1024), nullable=True),
        sa.Column("license_code", sa.String(64), nullable=False),
        sa.Column("commercial_cleared", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("attribution_line", sa.Text(), nullable=True),
        sa.Column("reuse_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_pinned", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_reusable_media_assets_asset_kind", "reusable_media_assets", ["asset_kind"])
    op.create_index("ix_reusable_media_assets_style_kit", "reusable_media_assets", ["style_kit"])
    op.create_index("ix_reusable_media_assets_is_pinned", "reusable_media_assets", ["is_pinned"])
    op.create_index(
        "ix_reusable_media_assets_last_used_at", "reusable_media_assets", ["last_used_at"]
    )
    op.create_index(
        "ix_reusable_media_assets_kind_cleared",
        "reusable_media_assets",
        ["asset_kind", "commercial_cleared"],
    )

    if _is_postgres():
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS ix_reusable_media_assets_embedding_hnsw
            ON reusable_media_assets USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 200)
            """
        )
        for table in ("generation_jobs", "reusable_media_assets"):
            _grant_role("vi_app", "SELECT, INSERT, UPDATE, DELETE", table)
            _grant_role("vi_ro", "SELECT", table)


def downgrade() -> None:
    if _is_postgres():
        op.execute("DROP INDEX IF EXISTS ix_reusable_media_assets_embedding_hnsw")
    op.drop_table("reusable_media_assets")
    op.drop_table("generation_jobs")
