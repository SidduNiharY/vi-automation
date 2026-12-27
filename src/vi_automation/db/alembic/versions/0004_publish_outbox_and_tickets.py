"""Publish outbox, confirmation tickets, publish receipts, and OAuth token state.

Revision ID: 0004_publish_outbox_and_tickets
Revises: 0003_lore_and_dedup
Create Date: 2026-12-26 00:00:04+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from vi_automation.db.grants import build_role_grant_ddl
from vi_automation.db.models import BIGINT_PK

revision: str = "0004_publish_outbox_and_tickets"
down_revision: str | Sequence[str] | None = "0003_lore_and_dedup"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _grant_role(role: str, privileges: str, table: str) -> None:
    op.execute(build_role_grant_ddl(role, privileges, table))


def upgrade() -> None:
    op.create_table(
        "confirmation_tickets",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("ticket_id", sa.String(128), nullable=False, unique=True),
        sa.Column("episode_id", sa.String(128), nullable=False),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=False),
        sa.Column("privacy_status", sa.String(32), nullable=False, server_default="private"),
        sa.Column("approved_by", sa.String(128), nullable=False),
        sa.Column("signature", sa.String(256), nullable=False),
        sa.Column("consumed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_confirmation_tickets_episode_id", "confirmation_tickets", ["episode_id"])
    op.create_index("ix_confirmation_tickets_consumed", "confirmation_tickets", ["consumed"])

    op.create_table(
        "publish_outbox",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("outbox_id", sa.String(128), nullable=False, unique=True),
        sa.Column("episode_id", sa.String(128), nullable=False),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("artifact_path", sa.String(1024), nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=False),
        sa.Column("idempotency_key", sa.String(256), nullable=False, unique=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="awaiting_approval"),
        sa.Column(
            "ticket_id",
            sa.String(128),
            sa.ForeignKey("confirmation_tickets.ticket_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=True),
        sa.Column("jitter_applied_minutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "contains_synthetic_media", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("tags_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "episode_id",
            "platform",
            "artifact_sha256",
            name="uq_publish_outbox_ep_platform_sha",
        ),
    )
    op.create_index("ix_publish_outbox_episode_id", "publish_outbox", ["episode_id"])
    op.create_index("ix_publish_outbox_status", "publish_outbox", ["status"])

    op.create_table(
        "publish_receipts",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("receipt_id", sa.String(128), nullable=False, unique=True),
        sa.Column(
            "outbox_id",
            sa.String(128),
            sa.ForeignKey("publish_outbox.outbox_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("episode_id", sa.String(128), nullable=False),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=False),
        sa.Column("idempotency_key", sa.String(256), nullable=False, unique=True),
        sa.Column("remote_id", sa.String(256), nullable=False),
        sa.Column("remote_url", sa.String(2048), nullable=True),
        sa.Column("privacy_status", sa.String(32), nullable=False),
        sa.Column(
            "contains_synthetic_media", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "episode_id",
            "platform",
            "artifact_sha256",
            name="uq_publish_receipts_ep_platform_sha",
        ),
    )
    op.create_index("ix_publish_receipts_outbox_id", "publish_receipts", ["outbox_id"])
    op.create_index("ix_publish_receipts_episode_id", "publish_receipts", ["episode_id"])

    op.create_table(
        "oauth_token_states",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("provider", sa.String(64), nullable=False, unique=True),
        sa.Column("mode", sa.String(32), nullable=False, server_default="production"),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("refresh_at_day", sa.Integer(), nullable=True),
        sa.Column("needs_refresh", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("warning_message", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    if _is_postgres():
        # Least-privilege grants per VSEC-12 / Z3-Pub isolation
        for table in (
            "confirmation_tickets",
            "publish_outbox",
            "publish_receipts",
            "oauth_token_states",
        ):
            _grant_role("vi_ro", "SELECT", table)
        _grant_role("vi_app", "SELECT, INSERT, UPDATE", "publish_outbox")
        _grant_role("vi_app", "SELECT, INSERT", "confirmation_tickets")
        _grant_role("vi_app", "SELECT", "publish_receipts")
        _grant_role("vi_app", "SELECT", "oauth_token_states")

        _grant_role("vi_bot", "SELECT, INSERT, UPDATE", "confirmation_tickets")
        _grant_role("vi_bot", "SELECT, UPDATE", "publish_outbox")

        _grant_role("vi_publisher", "SELECT, UPDATE", "publish_outbox")
        _grant_role("vi_publisher", "SELECT, UPDATE", "confirmation_tickets")
        _grant_role("vi_publisher", "SELECT, INSERT", "publish_receipts")
        _grant_role("vi_publisher", "SELECT, INSERT, UPDATE", "oauth_token_states")


def downgrade() -> None:
    op.drop_table("oauth_token_states")
    op.drop_table("publish_receipts")
    op.drop_table("publish_outbox")
    op.drop_table("confirmation_tickets")
