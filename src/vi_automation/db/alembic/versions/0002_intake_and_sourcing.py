"""Intake and sourcing tables: raw_documents, clean_documents, verified_claims + HNSW.

Revision ID: 0002_intake_and_sourcing
Revises: 0001_initial_core
Create Date: 2026-12-26 00:00:02+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from vi_automation.db.grants import build_role_grant_ddl
from vi_automation.db.models import BIGINT_PK, VectorType

revision: str = "0002_intake_and_sourcing"
down_revision: str | Sequence[str] | None = "0001_initial_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _grant_role(role: str, privileges: str, table: str) -> None:
    op.execute(build_role_grant_ddl(role, privileges, table))


def upgrade() -> None:
    op.create_table(
        "raw_documents",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("canonical_url", sa.String(2048), nullable=False, unique=True),
        sa.Column("raw_url", sa.String(2048), nullable=False),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column("registrable_domain", sa.String(255), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False, unique=True),
        sa.Column("mime_type", sa.String(128), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("raw_path", sa.String(1024), nullable=False),
        sa.Column("etag", sa.String(255), nullable=True),
        sa.Column("last_modified", sa.String(255), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_raw_documents_source_name", "raw_documents", ["source_name"])
    op.create_index("ix_raw_documents_registrable_domain", "raw_documents", ["registrable_domain"])

    op.create_table(
        "clean_documents",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("doc_id", sa.String(128), nullable=False, unique=True),
        sa.Column(
            "raw_document_id",
            BIGINT_PK,
            sa.ForeignKey("raw_documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "story_cluster_id",
            BIGINT_PK,
            sa.ForeignKey("story_clusters.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("source_url", sa.String(2048), nullable=False),
        sa.Column("registrable_domain", sa.String(255), nullable=False),
        sa.Column("mime_type", sa.String(128), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("verdict", sa.String(32), nullable=False),
        sa.Column("clean_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("injection_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("pattern_hits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("clamav_status", sa.String(64), nullable=False, server_default="clean"),
        sa.Column("yara_hits", sa.JSON(), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("embedding", VectorType(1024), nullable=True),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_clean_documents_story_cluster_id", "clean_documents", ["story_cluster_id"])
    op.create_index(
        "ix_clean_documents_registrable_domain", "clean_documents", ["registrable_domain"]
    )
    op.create_index("ix_clean_documents_sha256", "clean_documents", ["sha256"])
    op.create_index("ix_clean_documents_verdict", "clean_documents", ["verdict"])
    op.create_index("ix_clean_documents_ingested_at", "clean_documents", ["ingested_at"])

    op.create_table(
        "verified_claims",
        sa.Column("id", BIGINT_PK, sa.Identity(always=False), primary_key=True),
        sa.Column("claim_id", sa.String(128), nullable=False, unique=True),
        sa.Column(
            "story_cluster_id",
            BIGINT_PK,
            sa.ForeignKey("story_clusters.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "episode_id",
            BIGINT_PK,
            sa.ForeignKey("episodes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("subject_key", sa.String(255), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("verbatim_quote", sa.Text(), nullable=False),
        sa.Column("source_urls", sa.JSON(), nullable=False),
        sa.Column("registrable_domains", sa.JSON(), nullable=False),
        sa.Column(
            "is_official_primary_source",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("is_controversial", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("verified_by", sa.String(128), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "superseded_by_id",
            BIGINT_PK,
            sa.ForeignKey("verified_claims.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_verified_claims_story_cluster_id", "verified_claims", ["story_cluster_id"])
    op.create_index("ix_verified_claims_episode_id", "verified_claims", ["episode_id"])
    op.create_index("ix_verified_claims_subject_key", "verified_claims", ["subject_key"])

    if _is_postgres():
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS ix_clean_documents_embedding_hnsw
            ON clean_documents USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 200)
            """
        )
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS ix_story_clusters_centroid_hnsw
            ON story_clusters USING hnsw (centroid_embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 200)
            """
        )
        for table in ("raw_documents", "clean_documents", "verified_claims"):
            _grant_role("vi_app", "SELECT, INSERT, UPDATE, DELETE", table)
            _grant_role("vi_ro", "SELECT", table)


def downgrade() -> None:
    if _is_postgres():
        op.execute("DROP INDEX IF EXISTS ix_story_clusters_centroid_hnsw")
        op.execute("DROP INDEX IF EXISTS ix_clean_documents_embedding_hnsw")
    op.drop_table("verified_claims")
    op.drop_table("clean_documents")
    op.drop_table("raw_documents")
