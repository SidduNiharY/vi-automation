"""Allowlisted PostgreSQL role-grant DDL builder for Alembic migrations (VSEC-12)."""

from __future__ import annotations

ALLOWED_ROLES: frozenset[str] = frozenset({"vi_app", "vi_publisher", "vi_bot", "vi_ro"})

ALLOWED_PRIVILEGES: frozenset[str] = frozenset(
    {
        "SELECT",
        "SELECT, INSERT",
        "SELECT, UPDATE",
        "SELECT, INSERT, UPDATE",
        "SELECT, INSERT, UPDATE, DELETE",
    }
)

ALLOWED_TABLES: frozenset[str] = frozenset(
    {
        "raw_documents",
        "clean_documents",
        "story_clusters",
        "verified_claims",
        "media_asset_ledger",
        "lore_entries",
        "episodes",
        "episode_stage_checkpoints",
        "confirmation_tickets",
        "publish_outbox",
        "publish_receipts",
        "episode_metrics_snapshots",
        "template_performance_scores",
        "visual_rotation_history",
        "oauth_token_states",
        "channel_style_exemplars",
        "generation_jobs",
        "reusable_media_assets",
        "episode_trajectories",
        "human_preferences",
        "beat_retention_curves",
        "vi_kg_nodes",
        "vi_kg_edges",
    }
)


def build_role_grant_ddl(role: str, privileges: str, table: str) -> str:
    """Build a guarded PostgreSQL DO $$ GRANT $$ DDL block after strict allowlist validation."""
    if role not in ALLOWED_ROLES:
        raise ValueError(f"Disallowed Postgres role in migration grant: {role!r}")
    if privileges not in ALLOWED_PRIVILEGES:
        raise ValueError(f"Disallowed Postgres privileges in migration grant: {privileges!r}")
    if table not in ALLOWED_TABLES:
        raise ValueError(f"Disallowed Postgres table in migration grant: {table!r}")

    return (
        "DO $$\n"  # noqa: S608
        "BEGIN\n"
        f"    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN\n"
        f"        GRANT {privileges} ON TABLE {table} TO {role};\n"
        "    END IF;\n"
        "END $$"
    )
