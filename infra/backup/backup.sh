#!/bin/bash
# V&I Automation nightly database backup & weekly encrypted Restic snapshot (VSEC-14).
# Scheduled at 05:05 IST via vi-backup.timer. Excludes honeytoken table/files so
# backup runs never trip vi_honey audit watches or pgaudit canary alerts.
set -euo pipefail
umask 077

BACKUP_DIR="${BACKUP_DIR:-data/backup}"
SCRIPTS_DIR="${SCRIPTS_DIR:-data/scripts}"
STORYBOARDS_DIR="${STORYBOARDS_DIR:-data/storyboards}"
TEMPLATES_DIR="${TEMPLATES_DIR:-data/brand-templates}"
STATUS_DIR="${STATUS_DIR:-data/status}"
SECRETS_DIR="${SECRETS_DIR:-secrets}"
RESTIC_REPOSITORY="${RESTIC_REPOSITORY:-/mnt/backup/restic-vi}"
RESTIC_PASSWORD_FILE="${RESTIC_PASSWORD_FILE:-$SECRETS_DIR/restic_password}"
export RESTIC_PASSWORD_FILE

DUMP_TMP=""
STATUS_TMP=""
BACKUP_OK=0

write_status() {
    local ok="$1"
    local at
    at="$(date -u +"%Y-%m-%dT%H:%M:%S+00:00")"
    mkdir -p "$STATUS_DIR"
    STATUS_TMP="$STATUS_DIR/.backup.json.tmp.$$"
    printf '{"ok": %s, "at": "%s"}\n' "$ok" "$at" > "$STATUS_TMP"
    mv -f "$STATUS_TMP" "$STATUS_DIR/backup.json"
    STATUS_TMP=""
}

cleanup() {
    if [ -n "$DUMP_TMP" ]; then
        rm -f "$DUMP_TMP"
    fi
    if [ -n "$STATUS_TMP" ]; then
        rm -f "$STATUS_TMP"
    fi
    if [ "$BACKUP_OK" -eq 0 ]; then
        write_status "false" 2>/dev/null || true
    fi
}
trap cleanup EXIT

# 1. Nightly vi-postgres dump (atomic temp file; excludes honeytoken table data).
mkdir -p "$BACKUP_DIR/pg"
TS="$(date -u +"%Y%m%d_%H%M%SZ")"
DUMP_FILE="$BACKUP_DIR/pg/vi-${TS}.dump"
DUMP_TMP="${DUMP_FILE}.tmp.$$"

if ! docker compose exec -T vi-postgres pg_dump -Fc -U vi_migrator \
    --exclude-table-data=vi.oauth_master_backup \
    -d vi_automation > "$DUMP_TMP"; then
    echo "ERROR: pg_dump failed" >&2
    exit 1
fi
if [ ! -s "$DUMP_TMP" ]; then
    echo "ERROR: pg_dump produced an empty dump file" >&2
    exit 1
fi
mv -f "$DUMP_TMP" "$DUMP_FILE"
DUMP_TMP=""

# Rotate local dumps: keep newest 14 nightly snapshots.
# shellcheck disable=SC2012
ls -1t "$BACKUP_DIR/pg"/vi-*.dump 2>/dev/null | tail -n +15 | xargs -r rm -f

# 2. Weekly Sunday encrypted Restic backup (creative IP, DB dumps, secrets minus honeytokens).
if [ "$(date +%u)" -eq 7 ] && [ -d "$RESTIC_REPOSITORY" ] && [ -f "$RESTIC_PASSWORD_FILE" ]; then
    targets=("$BACKUP_DIR/pg" "$SECRETS_DIR")
    for optional_dir in "$SCRIPTS_DIR" "$STORYBOARDS_DIR" "$TEMPLATES_DIR"; do
        if [ -d "$optional_dir" ]; then
            targets+=("$optional_dir")
        fi
    done

    restic -r "$RESTIC_REPOSITORY" backup "${targets[@]}" \
        --exclude-file infra/backup/restic-excludes.txt
    restic -r "$RESTIC_REPOSITORY" forget --keep-weekly 8 --keep-monthly 12 --prune
fi

# 3. Optional encrypted Cloudflare R2 cold-archive sync (U21 / §4.3 — no-op when unset).
if [ -n "${VI_R2_RESTIC_REPO:-}" ]; then
    R2_PW_FILE="${VI_R2_RESTIC_PASSWORD_FILE:-$RESTIC_PASSWORD_FILE}"
    if [ -f "$R2_PW_FILE" ]; then
        r2_targets=("$BACKUP_DIR/pg")
        for optional_dir in "$SCRIPTS_DIR" "$STORYBOARDS_DIR" "$TEMPLATES_DIR" "data/approved-exports"; do
            if [ -d "$optional_dir" ]; then
                r2_targets+=("$optional_dir")
            fi
        done
        RESTIC_PASSWORD_FILE="$R2_PW_FILE" restic -r "$VI_R2_RESTIC_REPO" backup "${r2_targets[@]}" \
            --exclude-file infra/backup/restic-excludes.txt
        RESTIC_PASSWORD_FILE="$R2_PW_FILE" restic -r "$VI_R2_RESTIC_REPO" forget \
            --keep-weekly 8 --keep-monthly 12 --prune
    else
        echo "WARN: VI_R2_RESTIC_REPO is set but password file '$R2_PW_FILE' is missing; skipping R2 archive." >&2
    fi
fi

write_status "true"
BACKUP_OK=1
