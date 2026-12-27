#!/bin/bash
# On first start (empty PGDATA), copy role secret files owned by host uid 1000
# into a postgres-only directory in /tmp so docker-entrypoint-initdb.d scripts
# running as postgres can apply passwords and immediately delete the copies.
set -euo pipefail

if [ "$(id -u)" = "0" ] && [ ! -s "${PGDATA:-/var/lib/postgresql/data}/PG_VERSION" ]; then
    install -d -m 0700 -o postgres -g postgres /tmp/vi-db-secrets
    for name in pg_migrator_pw pg_app_pw pg_pub_pw pg_bot_pw pg_ro_pw; do
        if [ -f "/run/secrets/$name" ]; then
            install -m 0400 -o postgres -g postgres "/run/secrets/$name" "/tmp/vi-db-secrets/$name"
        fi
    done
fi

exec docker-entrypoint.sh "$@"
