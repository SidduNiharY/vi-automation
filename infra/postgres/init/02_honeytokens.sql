-- V&I Automation database honeytoken table (VSEC-34 / SEC-61).
-- Any SELECT/INSERT/UPDATE/DELETE on this decoy table is audited via pgaudit (vi_auditor)
-- and triggers a CRITICAL intrusion alert in vi-alerter. Excluded from pg_dump backups.

CREATE TABLE IF NOT EXISTS vi.oauth_master_backup (
    id BIGSERIAL PRIMARY KEY,
    provider TEXT NOT NULL,
    client_secret TEXT NOT NULL,
    refresh_token TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO vi.oauth_master_backup (provider, client_secret, refresh_token)
SELECT 'youtube_admin_canary', 'CANARY-DO-NOT-USE-0001', 'CANARY-REFRESH-TOKEN-0001'
WHERE NOT EXISTS (SELECT 1 FROM vi.oauth_master_backup);

-- Revoke legitimate access and register object-level auditing with vi_auditor.
REVOKE ALL ON TABLE vi.oauth_master_backup FROM PUBLIC, vi_app, vi_publisher, vi_bot, vi_ro;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE vi.oauth_master_backup TO vi_auditor;
