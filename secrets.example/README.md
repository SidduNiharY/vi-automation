# V&I Automation Secrets Directory (`secrets/`)

All runtime credentials live strictly inside `secrets/` (directory mode `0700`, files mode `0600`, owned by `1000:1000`), mounted read-only into containers via Docker Compose secrets (`VSEC-10`).

**Never commit real secrets to git, never print them to logs, and never allow coding agents or LLM prompts to read `secrets/`.**

## Required Core Secrets (Database & Internal Auth)

Create each file with `umask 077` and a single-line value (no trailing spaces):

| File | Mounted In | Purpose |
|---|---|---|
| `secrets/pg_super_pw` | `vi-postgres` | PostgreSQL 18 superuser password (`postgres`) |
| `secrets/pg_migrator_pw` | `vi-postgres`, `vi-migrate` | Alembic schema migration role (`vi_migrator`) |
| `secrets/pg_app_pw` | `vi-postgres`, `vi-fetcher`, `vi-media-fetch`, `vi-worker`, `vi-api` | Application role (`vi_app`) |
| `secrets/pg_pub_pw` | `vi-postgres`, `vi-publisher` | Least-privilege publisher role (`vi_publisher`) |
| `secrets/pg_bot_pw` | `vi-postgres`, `vi-bot` | Least-privilege Telegram bot role (`vi_bot`) |
| `secrets/pg_ro_pw` | `vi-postgres` | Read-only analytics/audit role (`vi_ro`) |
| `secrets/vi_web_token` | `vi-api`, `vi-web` | Constant-time BFF → API shared service token |
| `secrets/vi_mac_api_token` | `vi-api` | Constant-time `X-Service-Token` for MacBook Air M4 REST uploads |
| `secrets/restic_password` | Host `vi-backup.timer` only | Encryption passphrase for `/mnt/backup/restic-vi` |

## Telegram & Publishing Secrets (`Z3-Pub` Isolation)

| File | Mounted In | Purpose |
|---|---|---|
| `secrets/vi_telegram_token` | `vi-bot` ONLY | Owner-only Telegram bot token (`VI_TELEGRAM_OWNER_CHAT_ID`) |
| `secrets/yt_oauth_client` | `vi-publisher` ONLY | Google Cloud OAuth 2.0 client JSON (narrow YouTube upload/analytics scopes) |
| `secrets/yt_refresh_token` | `vi-publisher` ONLY | YouTube OAuth 2.0 refresh token |
| `secrets/ig_access_token` | `vi-publisher` ONLY | Meta Instagram Business token (`rupload.facebook.com` Path A) |

> **Dry-run mode:** In Phases 1–4 before YouTube/Instagram OAuth is provisioned, placeholder files with `chmod 0600` satisfy `docker compose` secret mounts while `vi-publisher` stays in local dry-run export mode.

## Honeytoken Canaries (Watched by `auditd` `vi_honey`)

Do **not** read, edit, or include these in backups after creation (`infra/backup/restic-excludes.txt` excludes them):
- `secrets/youtube_admin_backup_key.json`
- `.env.production` (at repo root)

## Quick Provisioning Command (Host Owner `igniter_sid`, UID 1000)

```bash
install -d -m 0700 -o 1000 -g 1000 secrets
for f in pg_super_pw pg_migrator_pw pg_app_pw pg_pub_pw pg_bot_pw pg_ro_pw vi_web_token vi_mac_api_token restic_password; do
    umask 077 && openssl rand -base64 32 > "secrets/$f"
done
umask 077 && printf '{"canary":"DO_NOT_READ"}\n' > secrets/youtube_admin_backup_key.json
chmod 0600 secrets/*
```
