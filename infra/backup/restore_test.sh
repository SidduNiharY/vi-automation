#!/bin/bash
# V&I Automation monthly backup restore drill (VSEC-14).
# Restores the newest vi-postgres dump into an ephemeral database and verifies
# every non-honeytoken table row count matches the live database.
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-data/backup}"

# shellcheck disable=SC2012
NEWEST_DUMP="$(ls -1t "$BACKUP_DIR/pg"/vi-*.dump 2>/dev/null | head -n 1 || true)"

if [ -z "$NEWEST_DUMP" ] || [ ! -f "$NEWEST_DUMP" ]; then
    echo "No backup dump found in $BACKUP_DIR/pg" >&2
    exit 1
fi

cleanup() {
    docker compose exec -T vi-postgres psql -U postgres \
        -c "DROP DATABASE IF EXISTS vi_restore_test;" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker compose exec -T vi-postgres psql -U postgres \
    -c "DROP DATABASE IF EXISTS vi_restore_test;"
docker compose exec -T vi-postgres psql -U postgres \
    -c "CREATE DATABASE vi_restore_test WITH TEMPLATE template0;"

docker compose exec -T vi-postgres pg_restore -U postgres -d vi_restore_test < "$NEWEST_DUMP"

TABLES="$(docker compose exec -T vi-postgres psql -U postgres -d vi_automation -t -A \
    -c "SELECT tablename FROM pg_tables WHERE schemaname = 'vi' AND tablename != 'oauth_master_backup' ORDER BY tablename;")"

MATCH_COUNT=0
for table in $TABLES; do
    LIVE_COUNT="$(docker compose exec -T vi-postgres psql -U postgres -d vi_automation -t -A \
        -c "SELECT count(*) FROM vi.\"$table\";" | tr -d '[:space:]')"
    RESTORE_COUNT="$(docker compose exec -T vi-postgres psql -U postgres -d vi_restore_test -t -A \
        -c "SELECT count(*) FROM vi.\"$table\";" | tr -d '[:space:]')"
    if [ "$LIVE_COUNT" != "$RESTORE_COUNT" ]; then
        echo "Row count mismatch for vi.$table: live=$LIVE_COUNT, restore=$RESTORE_COUNT" >&2
        exit 1
    fi
    MATCH_COUNT=$((MATCH_COUNT + 1))
done

if [ "$MATCH_COUNT" -eq 0 ]; then
    echo "No application tables found in schema vi (run Alembic migrations first)." >&2
    exit 1
fi

echo "RESTORE OK ($MATCH_COUNT tables match from $(basename "$NEWEST_DUMP"))"
