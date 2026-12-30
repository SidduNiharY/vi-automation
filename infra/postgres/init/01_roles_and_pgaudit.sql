-- V&I Automation PostgreSQL 18 initialization (VSEC-12).
-- Creates least-privilege roles, enables pgvector & pgaudit, and scopes schema privileges.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgaudit;

-- Auditor role used by pgaudit.role = 'vi_auditor' (object-level auditing for honeytokens & sensitive tables).
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vi_auditor') THEN
        CREATE ROLE vi_auditor NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vi_migrator') THEN
        CREATE ROLE vi_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vi_app') THEN
        CREATE ROLE vi_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vi_publisher') THEN
        CREATE ROLE vi_publisher LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vi_bot') THEN
        CREATE ROLE vi_bot LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vi_ro') THEN
        CREATE ROLE vi_ro LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
END
$$;

-- Lock down public schema and create dedicated application schema owned by vi_migrator.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE SCHEMA IF NOT EXISTS vi AUTHORIZATION vi_migrator;
REVOKE ALL ON SCHEMA vi FROM PUBLIC;

GRANT CONNECT ON DATABASE vi_automation TO vi_migrator, vi_app, vi_publisher, vi_bot, vi_ro;
GRANT USAGE, CREATE ON SCHEMA vi TO vi_migrator;
GRANT USAGE ON SCHEMA vi TO vi_app, vi_publisher, vi_bot, vi_ro;
ALTER DATABASE vi_automation SET search_path TO vi, public;

-- Default privileges for tables/sequences created by vi_migrator during Alembic upgrades.
-- Note: vi_publisher and vi_bot receive explicit table-level grants ONLY on their narrow
-- outbox/ticket/command tables in Alembic migrations (never blanket schema write grants).
ALTER DEFAULT PRIVILEGES FOR ROLE vi_migrator IN SCHEMA vi
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO vi_app;
ALTER DEFAULT PRIVILEGES FOR ROLE vi_migrator IN SCHEMA vi
    GRANT USAGE, SELECT ON SEQUENCES TO vi_app;
ALTER DEFAULT PRIVILEGES FOR ROLE vi_migrator IN SCHEMA vi
    GRANT SELECT ON TABLES TO vi_ro;
