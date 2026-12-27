"""Profile 3 Lore Bible and episode semantic dedup HNSW indexes.

Revision ID: 0003_lore_and_dedup
Revises: 0002_intake_and_sourcing
Create Date: 2026-12-26 00:00:03+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from vi_automation.db.grants import build_role_grant_ddl
from vi_automation.db.models import BIGINT_PK, VectorType

revision: str = "0003_lore_and_dedup"
down_revision: str | Sequence[str] | None = "0002_intake_and_sourcing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _grant_role(role: str, privileges: str, table: str) -> None:
    op.execute(build_role_grant_ddl(role, privileges, table))


def upgrade() -> None:
    op.create_table(
        "lore_entries",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("entry_key", sa.String(128), nullable=False, unique=True),
        sa.Column("world_slug", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("epoch", sa.String(128), nullable=True),
        sa.Column("seq_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("visual_dna_prompt", sa.Text(), nullable=True),
        sa.Column("voice_profile_id", sa.String(128), nullable=True),
        sa.Column("character_sheet_path", sa.String(1024), nullable=True),
        sa.Column("character_sheet_sha256", sa.String(64), nullable=True),
        sa.Column("canon_facts", sa.JSON(), nullable=False),
        sa.Column("is_canon", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("source_episode_id", sa.String(128), nullable=True),
        sa.Column("embedding", VectorType(1024), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_lore_entries_world_slug", "lore_entries", ["world_slug"])
    op.create_index("ix_lore_entries_kind", "lore_entries", ["kind"])
    op.create_index("ix_lore_entries_is_canon", "lore_entries", ["is_canon"])
    op.create_index(
        "ix_lore_entries_world_kind_canon", "lore_entries", ["world_slug", "kind", "is_canon"]
    )

    if _is_postgres():
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS ix_lore_entries_embedding_hnsw
            ON lore_entries USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 200)
            """
        )
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS ix_episodes_topic_embedding_hnsw
            ON episodes USING hnsw (topic_embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 200)
            """
        )
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS ix_episodes_hook_embedding_hnsw
            ON episodes USING hnsw (hook_embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 200)
            """
        )
        _grant_role("vi_app", "SELECT, INSERT, UPDATE, DELETE", "lore_entries")
        _grant_role("vi_ro", "SELECT", "lore_entries")


def downgrade() -> None:
    if _is_postgres():
        op.execute("DROP INDEX IF EXISTS ix_episodes_hook_embedding_hnsw")
        op.execute("DROP INDEX IF EXISTS ix_episodes_topic_embedding_hnsw")
        op.execute("DROP INDEX IF EXISTS ix_lore_entries_embedding_hnsw")
    op.drop_table("lore_entries")
