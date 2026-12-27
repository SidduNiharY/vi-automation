#!/bin/bash
# Install V&I Automation host coexistence rules, systemd timers, auditd rules,
# Falco drop-ins (30/40-vi-*.yaml), and GPU arbiter directory on jarvis.
#
# Never overwrites any TechRadarBrain file (10/20-techradar-*, techradar.rules,
# techradar-*.timer). Supports DESTDIR dry-run for CI/local testing:
#   sudo OWNER="$USER" bash infra/host/install_host.sh
#   DESTDIR=/tmp/vi-host REPO=/srv/vi OWNER=alice bash infra/host/install_host.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${REPO:-$(cd "$HERE/../.." && pwd)}"
OWNER="${OWNER:-${SUDO_USER:-}}"
DESTDIR="${DESTDIR:-}"

if [ -z "$OWNER" ] || [ "$OWNER" = "root" ]; then
    echo "Set OWNER to the non-root account that owns the repository." >&2
    exit 1
fi
if [ -z "$DESTDIR" ] && [ "$(id -u)" -ne 0 ]; then
    echo "Run with sudo (or set DESTDIR for a dry-run installation)." >&2
    exit 1
fi

escape_sed_repl() {
    # Escape backslash, ampersand, and delimiter '#' for safe sed replacement.
    printf '%s' "$1" | sed -e 's/[\\&#]/\\&/g'
}

REPO_SED="$(escape_sed_repl "$REPO")"
OWNER_SED="$(escape_sed_repl "$OWNER")"

render() {
    local src="$1" dest="$2" mode="$3"
    mkdir -p "$(dirname "$dest")"
    sed -e "s#/home/igniter_sid/vi-automation#${REPO_SED}#g" \
        -e "s#^User=igniter_sid\$#User=${OWNER_SED}#" \
        "$src" > "$dest"
    chmod "$mode" "$dest"
}

UNIT_DIR="$DESTDIR/etc/systemd/system"
for unit in "$HERE"/timers/*.service "$HERE"/timers/*.timer; do
    render "$unit" "$UNIT_DIR/$(basename "$unit")" 0644
done

# Auditd drop-in (strictly separate from techradar.rules)
render "$HERE/audit/vi.rules" "$DESTDIR/etc/audit/rules.d/vi.rules" 0640

# Falco drop-ins (30/40 load cleanly after TechRadarBrain's 10/20)
FALCO_DIR="$HERE/../falco"
render "$FALCO_DIR/30-vi-lists.yaml" "$DESTDIR/etc/falco/rules.d/30-vi-lists.yaml" 0644
render "$FALCO_DIR/40-vi-rules.yaml" "$DESTDIR/etc/falco/rules.d/40-vi-rules.yaml" 0644

# Shared GPU coexistence allowlist (install only if absent to avoid clobbering owner edits)
GPU_ALLOW="$DESTDIR/etc/hostsec/approved-gpu-containers.json"
if [ ! -f "$GPU_ALLOW" ]; then
    render "$HERE/timers/approved-gpu-containers.example.json" "$GPU_ALLOW" 0644
fi

if [ -n "$DESTDIR" ]; then
    echo "Wrote V&I host files under $DESTDIR (dry-run; nothing enabled)."
    exit 0
fi

# Create runtime directories safely
install -d -m 0750 -o "$OWNER" -g "$OWNER" /var/lib/vi-alerter
install -d -m 0700 -o root -g root /var/lib/vi-honey
install -d -m 0770 -o "$OWNER" -g "$OWNER" /run/gpu-arbiter
sudo -u "$OWNER" mkdir -p "$REPO/data/incidents" "$REPO/data/status"

# Load auditd rules
if command -v augenrules >/dev/null 2>&1; then
    augenrules --load
fi

# Validate merged Falco ruleset (TechRadar 10/20 + V&I 30/40) before restarting Falco
if command -v falco >/dev/null 2>&1 && systemctl cat falco-modern-bpf.service >/dev/null 2>&1; then
    falco --dry-run
    systemctl restart falco-modern-bpf.service
else
    echo "Falco service not installed yet; 30/40-vi-*.yaml staged in /etc/falco/rules.d/."
fi

systemctl daemon-reload
systemctl enable --now vi-backup.timer vi-integrity.timer
if [ -x "$REPO/.venv/bin/python" ]; then
    systemctl enable --now vi-alerter.service
    systemctl restart vi-alerter.service
else
    echo "Skipping vi-alerter.service enable until $REPO/.venv is built."
fi

echo ""
echo "Installed V&I Automation host units for OWNER=$OWNER REPO=$REPO."
echo "IMPORTANT: Re-initialize TechRadarBrain AIDE DB before the 03:15 IST run:"
echo "  sudo aide --init --config /etc/aide/techradar.conf"
echo "  sudo mv /var/lib/aide/techradar.db.new /var/lib/aide/techradar.db"
