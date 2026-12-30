"""Channel style few-shot exemplars table for U16 closed-loop SLM prompt promotion.

Revision ID: 0006_channel_style_exemplars
Revises: 0005_analytics_and_rotation
Create Date: 2026-12-30 00:00:06+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from vi_automation.db.grants import build_role_grant_ddl
from vi_automation.db.models import BIGINT_PK

revision: str = "0006_channel_style_exemplars"
down_revision: str | Sequence[str] | None = "0005_analytics_and_rotation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _grant_role(role: str, privileges: str, table: str) -> None:
    op.execute(build_role_grant_ddl(role, privileges, table))


def upgrade() -> None:
    op.create_table(
        "channel_style_exemplars",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("exemplar_key", sa.String(128), nullable=False, unique=True),
        sa.Column("channel_profile_id", sa.String(128), nullable=False),
        sa.Column("episode_id", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("hook_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("script_excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("retention_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("skip_rate", sa.Float(), nullable=True),
        sa.Column("promoted_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_channel_style_exemplars_channel_profile_id",
        "channel_style_exemplars",
        ["channel_profile_id"],
    )
    op.create_index(
        "ix_channel_style_exemplars_episode_id",
        "channel_style_exemplars",
        ["episode_id"],
    )
    op.create_index(
        "ix_channel_style_exemplars_kind",
        "channel_style_exemplars",
        ["kind"],
    )
    op.create_index(
        "ix_channel_style_exemplars_promoted_at",
        "channel_style_exemplars",
        ["promoted_at"],
    )
    op.create_index(
        "ix_channel_style_exemplars_profile_kind_promoted",
        "channel_style_exemplars",
        ["channel_profile_id", "kind", "promoted_at"],
    )

    if _is_postgres():
        _grant_role("vi_app", "SELECT, INSERT, UPDATE, DELETE", "channel_style_exemplars")
        _grant_role("vi_ro", "SELECT", "channel_style_exemplars")


def downgrade() -> None:
    op.drop_table("channel_style_exemplars")
