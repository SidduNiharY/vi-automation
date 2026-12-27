"""Analytics snapshots, Thompson Sampling scores, and visual rotation history.

Revision ID: 0005_analytics_and_rotation
Revises: 0004_publish_outbox_and_tickets
Create Date: 2026-12-26 00:00:05+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from vi_automation.db.grants import build_role_grant_ddl
from vi_automation.db.models import BIGINT_PK

revision: str = "0005_analytics_and_rotation"
down_revision: str | Sequence[str] | None = "0004_publish_outbox_and_tickets"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _grant_role(role: str, privileges: str, table: str) -> None:
    op.execute(build_role_grant_ddl(role, privileges, table))


def upgrade() -> None:
    op.create_table(
        "episode_metrics_snapshots",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("snapshot_id", sa.String(128), nullable=False, unique=True),
        sa.Column("episode_id", sa.String(128), nullable=False),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("window", sa.String(16), nullable=False),
        sa.Column("creator_content_type", sa.String(64), nullable=True),
        sa.Column("views", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("estimated_minutes_watched", sa.Float(), nullable=True),
        sa.Column("average_view_percentage", sa.Float(), nullable=True),
        sa.Column("subscribers_gained", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_revenue_usd", sa.Float(), nullable=True),
        sa.Column("reels_skip_rate", sa.Float(), nullable=True),
        sa.Column("ig_reels_avg_watch_time_s", sa.Float(), nullable=True),
        sa.Column("reach", sa.BigInteger(), nullable=True),
        sa.Column("saved", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("shares", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "episode_id",
            "platform",
            "window",
            name="uq_metrics_ep_platform_window",
        ),
    )
    op.create_index(
        "ix_episode_metrics_snapshots_episode_id", "episode_metrics_snapshots", ["episode_id"]
    )

    op.create_table(
        "template_performance_scores",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("profile_id", sa.String(128), nullable=False),
        sa.Column("visual_grammar_key", sa.String(255), nullable=False),
        sa.Column("hook_archetype", sa.String(128), nullable=False),
        sa.Column("alpha", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("beta", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("ewma_reward", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("sample_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "profile_id",
            "visual_grammar_key",
            "hook_archetype",
            name="uq_template_scores_profile_grammar_hook",
        ),
    )
    op.create_index(
        "ix_template_performance_scores_profile_id", "template_performance_scores", ["profile_id"]
    )

    op.create_table(
        "visual_rotation_history",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("episode_id", sa.String(128), nullable=False, unique=True),
        sa.Column("channel_profile_id", sa.String(128), nullable=False),
        sa.Column("narrative_archetype", sa.String(128), nullable=False),
        sa.Column("hook_archetype", sa.String(128), nullable=False),
        sa.Column("visual_grammar_sequence", sa.JSON(), nullable=False),
        sa.Column("layout_fingerprint", sa.String(64), nullable=False),
        sa.Column("frame_phash", sa.String(64), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_visual_rotation_history_channel_profile_id",
        "visual_rotation_history",
        ["channel_profile_id"],
    )
    op.create_index(
        "ix_visual_rotation_profile_recorded",
        "visual_rotation_history",
        ["channel_profile_id", "recorded_at"],
    )

    if _is_postgres():
        for table in (
            "episode_metrics_snapshots",
            "template_performance_scores",
            "visual_rotation_history",
        ):
            _grant_role("vi_app", "SELECT, INSERT, UPDATE, DELETE", table)
            _grant_role("vi_ro", "SELECT", table)
        _grant_role("vi_publisher", "SELECT, INSERT", "episode_metrics_snapshots")


def downgrade() -> None:
    op.drop_table("visual_rotation_history")
    op.drop_table("template_performance_scores")
    op.drop_table("episode_metrics_snapshots")
