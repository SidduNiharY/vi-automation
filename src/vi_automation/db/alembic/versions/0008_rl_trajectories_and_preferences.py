"""RL trajectories, human preferences, and per-beat retention curves (U22-U24).

Revision ID: 0008_rl_trajectories_and_preferences
Revises: 0007_concept_studio_and_assets
Create Date: 2026-12-31 00:00:08+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from vi_automation.db.grants import build_role_grant_ddl
from vi_automation.db.models import BIGINT_PK

revision: str = "0008_rl_trajectories_and_preferences"
down_revision: str | Sequence[str] | None = "0007_concept_studio_and_assets"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _grant_role(role: str, privileges: str, table: str) -> None:
    op.execute(build_role_grant_ddl(role, privileges, table))


def upgrade() -> None:
    op.create_table(
        "episode_trajectories",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column(
            "episode_id",
            sa.String(128),
            sa.ForeignKey("episodes.episode_id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("channel_profile_id", sa.String(128), nullable=False),
        sa.Column("policy_version", sa.String(64), nullable=False, server_default="v1"),
        sa.Column("bandit_mode", sa.String(32), nullable=False, server_default="exploit"),
        sa.Column("context_vector_json", sa.JSON(), nullable=False),
        sa.Column("action_arm_json", sa.JSON(), nullable=False),
        sa.Column("prompt_messages_json", sa.JSON(), nullable=False),
        sa.Column("proxy_reward_json", sa.JSON(), nullable=False),
        sa.Column("proxy_reward_scalar", sa.Float(), nullable=True),
        sa.Column("real_reward_24h", sa.Float(), nullable=True),
        sa.Column("real_reward_7d", sa.Float(), nullable=True),
        sa.Column("real_reward_28d", sa.Float(), nullable=True),
        sa.Column("reflection_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_episode_trajectories_channel_profile_id",
        "episode_trajectories",
        ["channel_profile_id"],
    )
    op.create_index("ix_episode_trajectories_created_at", "episode_trajectories", ["created_at"])
    op.create_index(
        "ix_episode_trajectories_profile_policy",
        "episode_trajectories",
        ["channel_profile_id", "policy_version"],
    )

    op.create_table(
        "human_preferences",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("pref_id", sa.String(128), nullable=False, unique=True),
        sa.Column("channel_profile_id", sa.String(128), nullable=False),
        sa.Column("comparison_kind", sa.String(64), nullable=False),
        sa.Column("prompt_context", sa.Text(), nullable=False, server_default=""),
        sa.Column("chosen_ref", sa.String(256), nullable=False),
        sa.Column("chosen_payload", sa.JSON(), nullable=False),
        sa.Column("rejected_ref", sa.String(256), nullable=True),
        sa.Column("rejected_payload", sa.JSON(), nullable=True),
        sa.Column("rating_1_to_5", sa.Integer(), nullable=True),
        sa.Column("reason_tags_json", sa.JSON(), nullable=False),
        sa.Column("reason_text", sa.Text(), nullable=True),
        sa.Column("elo_delta", sa.Float(), nullable=True),
        sa.Column("labeled_by", sa.String(128), nullable=False, server_default="owner"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_human_preferences_channel_profile_id", "human_preferences", ["channel_profile_id"]
    )
    op.create_index(
        "ix_human_preferences_comparison_kind", "human_preferences", ["comparison_kind"]
    )
    op.create_index("ix_human_preferences_created_at", "human_preferences", ["created_at"])
    op.create_index(
        "ix_human_preferences_profile_kind_created",
        "human_preferences",
        ["channel_profile_id", "comparison_kind", "created_at"],
    )

    op.create_table(
        "beat_retention_curves",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column(
            "episode_id",
            sa.String(128),
            sa.ForeignKey("episodes.episode_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("window", sa.String(16), nullable=False),
        sa.Column("beat_id", sa.String(128), nullable=False),
        sa.Column("beat_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("start_s", sa.Float(), nullable=False),
        sa.Column("end_s", sa.Float(), nullable=False),
        sa.Column("retention_start_ratio", sa.Float(), nullable=False),
        sa.Column("retention_end_ratio", sa.Float(), nullable=False),
        sa.Column("drop_velocity_per_s", sa.Float(), nullable=False),
        sa.Column("relative_perf_avg", sa.Float(), nullable=True),
        sa.Column("cliff_tag", sa.String(32), nullable=False, server_default="stable"),
        sa.Column("visual_grammar", sa.String(64), nullable=True),
        sa.Column("registry_block_id", sa.String(128), nullable=True),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "episode_id",
            "platform",
            "window",
            "beat_id",
            name="uq_beat_retention_ep_plat_win_beat",
        ),
    )
    op.create_index("ix_beat_retention_curves_episode_id", "beat_retention_curves", ["episode_id"])
    op.create_index("ix_beat_retention_curves_cliff_tag", "beat_retention_curves", ["cliff_tag"])
    op.create_index(
        "ix_beat_retention_ep_cliff", "beat_retention_curves", ["episode_id", "cliff_tag"]
    )

    if _is_postgres():
        for table in ("episode_trajectories", "human_preferences", "beat_retention_curves"):
            _grant_role("vi_app", "SELECT, INSERT, UPDATE, DELETE", table)
            _grant_role("vi_ro", "SELECT", table)


def downgrade() -> None:
    op.drop_table("beat_retention_curves")
    op.drop_table("human_preferences")
    op.drop_table("episode_trajectories")
