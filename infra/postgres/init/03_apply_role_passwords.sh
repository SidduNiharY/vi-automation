#!/bin/bash
# Apply mounted role passwords staged by vi-entrypoint.sh and wipe temporary copies.
set -euo pipefail

SECRETS_TMP="/tmp/vi-db-secrets"
if [ ! -d "$SECRETS_TMP" ]; then
    exit 0
fi

apply_pw() {
    local role="$1"
    local file="$SECRETS_TMP/$2"
    if [ -f "$file" ]; then
        local pw
        pw="$(tr -d '\r\n' < "$file")"
        if [ -n "$pw" ]; then
            psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
                -v role="$role" -v pw="$pw" \
                -c "ALTER ROLE :\"role\" WITH PASSWORD :'pw';" >/dev/null
        fi
    fi
}

apply_pw "vi_migrator"  "pg_migrator_pw"
apply_pw "vi_app"       "pg_app_pw"
apply_pw "vi_publisher" "pg_pub_pw"
apply_pw "vi_bot"       "pg_bot_pw"
apply_pw "vi_ro"        "pg_ro_pw"

rm -rf "$SECRETS_TMP"
