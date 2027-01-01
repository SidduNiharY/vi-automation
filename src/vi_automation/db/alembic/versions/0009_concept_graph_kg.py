"""Offline Postgres Concept Graph tables vi_kg_nodes and vi_kg_edges (Phase 13).

Revision ID: 0009_concept_graph_kg
Revises: 0008_rl_trajectories_prefs
Create Date: 2027-01-01 00:00:09+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from vi_automation.db.grants import build_role_grant_ddl
from vi_automation.db.models import BIGINT_PK

revision: str = "0009_concept_graph_kg"
down_revision: str | Sequence[str] | None = "0008_rl_trajectories_prefs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _grant_role(role: str, privileges: str, table: str) -> None:
    op.execute(build_role_grant_ddl(role, privileges, table))


def upgrade() -> None:
    op.create_table(
        "vi_kg_nodes",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("slug", sa.String(128), nullable=False, unique=True),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False, server_default="concept"),
        sa.Column("channel_profile_id", sa.String(128), nullable=True),
        sa.Column("source_ref", sa.String(256), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("flagged", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind IN ('concept', 'entity', 'episode', 'note', 'topic', 'event', 'mechanism')",
            name="ck_vi_kg_nodes_vi_kg_nodes_kind",
        ),
    )
    op.create_index("ix_vi_kg_nodes_slug", "vi_kg_nodes", ["slug"])
    op.create_index("ix_vi_kg_nodes_kind", "vi_kg_nodes", ["kind"])
    op.create_index("ix_vi_kg_nodes_channel_profile_id", "vi_kg_nodes", ["channel_profile_id"])
    op.create_index("ix_vi_kg_nodes_source_ref", "vi_kg_nodes", ["source_ref"])
    op.create_index("ix_vi_kg_nodes_flagged", "vi_kg_nodes", ["flagged"])
    op.create_index("ix_vi_kg_nodes_kind_flagged", "vi_kg_nodes", ["kind", "flagged"])

    op.create_table(
        "vi_kg_edges",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column(
            "src_id",
            BIGINT_PK,
            sa.ForeignKey("vi_kg_nodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "dst_id",
            BIGINT_PK,
            sa.ForeignKey("vi_kg_nodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("relation", sa.String(32), nullable=False, server_default="relates_to"),
        sa.Column("weight", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("source_ref", sa.String(256), nullable=False, server_default=""),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("flagged", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "relation IN ('explains', 'depends_on', 'causes', 'contrasts_with', "
            "'part_of', 'covers', 'relates_to')",
            name="ck_vi_kg_edges_vi_kg_edges_relation",
        ),
        sa.CheckConstraint(
            "weight >= 0.0 AND weight <= 10.0",
            name="ck_vi_kg_edges_vi_kg_edges_weight",
        ),
        sa.UniqueConstraint(
            "src_id",
            "dst_id",
            "relation",
            "source_ref",
            name="uq_vi_kg_edges_src_dst_rel_src",
        ),
    )
    op.create_index("ix_vi_kg_edges_src_id", "vi_kg_edges", ["src_id"])
    op.create_index("ix_vi_kg_edges_dst_id", "vi_kg_edges", ["dst_id"])
    op.create_index("ix_vi_kg_edges_relation", "vi_kg_edges", ["relation"])
    op.create_index("ix_vi_kg_edges_flagged", "vi_kg_edges", ["flagged"])
    op.create_index("ix_vi_kg_edges_src_flagged", "vi_kg_edges", ["src_id", "flagged"])
    op.create_index("ix_vi_kg_edges_dst_flagged", "vi_kg_edges", ["dst_id", "flagged"])

    if _is_postgres():
        for table in ("vi_kg_nodes", "vi_kg_edges"):
            _grant_role("vi_app", "SELECT, INSERT, UPDATE, DELETE", table)
            _grant_role("vi_ro", "SELECT", table)


def downgrade() -> None:
    op.drop_table("vi_kg_edges")
    op.drop_table("vi_kg_nodes")
