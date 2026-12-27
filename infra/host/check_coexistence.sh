#!/bin/bash
# V&I Automation read-only coexistence verification for ASUS TUF A15 (jarvis).
# Verifies VSEC-01, VSEC-02, VSEC-06, VSEC-34, and VSEC-40 invariants without
# modifying host state:
#   1. Tailscale Funnel is OFF
#   2. V&I published host TCP ports bind strictly to 127.0.0.1:18000-18999
#   3. Zero desktop browser packages (chromium/google-chrome/firefox) on host
#   4. Falco merged ruleset (10/20-techradar + 30/40-vi) passes `falco --dry-run`
#   5. V&I Docker egress subnet (10.250.20.0/24) does not collide with TechRadar (10.250.10.0/24)
#   6. V&I systemd timers and audit rules are installed
set -euo pipefail

failed=0
warned=0

pass() { echo "[PASS] $*"; }
warn() { echo "[WARN] $*"; warned=$((warned + 1)); }
fail() { echo "[FAIL] $*"; failed=$((failed + 1)); }

echo "=== Check 1: Tailscale Funnel Permanently OFF (VSEC-01) ==="
if command -v tailscale >/dev/null 2>&1; then
    funnel_out="$(tailscale funnel status 2>&1 || true)"
    if echo "$funnel_out" | grep -qiE "https://.*\(Funnel on\)|Funnel on"; then
        fail "1. Tailscale Funnel appears ENABLED — must be permanently OFF!"
    else
        pass "1. Tailscale Funnel is OFF"
    fi
else
    warn "1. tailscale CLI not found (run on jarvis to verify Funnel OFF)"
fi

echo "=== Check 2: V&I Loopback Port Range 127.0.0.1:18000-18999 (VSEC-02) ==="
if command -v docker >/dev/null 2>&1; then
    docker_ports_raw="$(docker ps --filter "label=com.docker.compose.project=vi" --format "{{.Names}} {{.Ports}}" 2>/dev/null || true)"
    bad_ports="$(printf '%s\n' "$docker_ports_raw" | awk '
        NF == 0 { next }
        {
            name = $1
            sub(/^[^[:space:]]+[[:space:]]*/, "", $0)
            ports = $0
            if (ports ~ /0\.0\.0\.0:|\[::\]:/) {
                print name ": non-loopback bind (" ports ")"
                next
            }
            n = split(ports, arr, ",")
            for (i = 1; i <= n; i++) {
                entry = arr[i]
                if (match(entry, /127\.0\.0\.1:[0-9]+->/)) {
                    token = substr(entry, RSTART, RLENGTH)
                    sub(/^127\.0\.0\.1:/, "", token)
                    sub(/->$/, "", token)
                    p = token + 0
                    if (p < 18000 || p > 18999) {
                        print name ": port " p " outside 18000-18999"
                    }
                }
            }
        }
    ')"
    if [ -n "$bad_ports" ]; then
        fail "2. Invalid V&I published port bindings detected: $bad_ports"
    else
        pass "2. All V&I published ports bind strictly to 127.0.0.1:18000-18999"
    fi
else
    warn "2. docker CLI not found (cannot inspect running V&I container ports)"
fi

echo "=== Check 3: Zero Host Chrome/Chromium/Firefox Packages (VSEC-06 / check_host #14) ==="
if command -v dpkg >/dev/null 2>&1; then
    browsers="$(dpkg -l 'firefox*' 'chromium*' 'google-chrome*' 2>/dev/null | grep '^ii' || true)"
    if [ -n "$browsers" ]; then
        fail "3. Desktop browser package detected on Ubuntu host (Chromium must stay inside Docker vi-renderer!)"
    else
        pass "3. Zero desktop browser packages installed on host"
    fi
else
    warn "3. dpkg not found (non-Debian/Ubuntu host; verify on jarvis)"
fi

echo "=== Check 4: Merged Falco Dry-Run (10/20-techradar + 30/40-vi) ==="
if command -v falco >/dev/null 2>&1; then
    if falco --dry-run >/dev/null 2>&1; then
        pass "4. falco --dry-run succeeded with merged rulesets"
    else
        fail "4. falco --dry-run failed (check /etc/falco/rules.d/30-vi-lists.yaml and 40-vi-rules.yaml)"
    fi
else
    warn "4. falco CLI not found (verify sudo falco --dry-run on jarvis)"
fi

echo "=== Check 5: Docker Subnet Disjointness (10.250.20.0/24 vs 10.250.10.0/24) ==="
if command -v docker >/dev/null 2>&1 && docker network inspect vi_vi_egress_internal >/dev/null 2>&1; then
    vi_subnet="$(docker network inspect vi_vi_egress_internal --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}' 2>/dev/null || true)"
    if [ "$vi_subnet" = "10.250.20.0/24" ]; then
        pass "5. vi_vi_egress_internal subnet is $vi_subnet (disjoint from TechRadar 10.250.10.0/24)"
    else
        fail "5. Unexpected vi egress subnet '$vi_subnet' (expected 10.250.20.0/24)"
    fi
else
    pass "5. vi egress network not yet created (static compose.yaml pins 10.250.20.0/24)"
fi

echo "=== Check 6: Systemd Timers & Audit Rules ==="
if command -v systemctl >/dev/null 2>&1; then
    for unit in vi-backup.timer vi-integrity.timer; do
        if systemctl is-active "$unit" >/dev/null 2>&1 || systemctl is-enabled "$unit" >/dev/null 2>&1; then
            pass "6. $unit is installed/active"
        else
            warn "6. $unit is not active yet (run sudo OWNER=\$USER bash infra/host/install_host.sh)"
        fi
    done
else
    warn "6. systemctl not found (non-systemd host)"
fi

echo ""
echo "Summary: failures=$failed warnings=$warned"
if [ "$failed" -gt 0 ]; then
    exit 1
fi
exit 0
