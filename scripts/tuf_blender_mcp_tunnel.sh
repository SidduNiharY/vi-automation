#!/usr/bin/env bash
# Loopback-only SSH tunnel to TUF (jarvis) Blender MCP port (VSEC-01).
# Never binds 0.0.0.0 or exposes port 9876 on LAN/Tailscale Funnel.
set -euo pipefail

SSH_TARGET="${1:-igniter_sid@jarvis}"
LOCAL_PORT="${2:-9876}"

if ! [[ "${SSH_TARGET}" =~ ^[a-zA-Z0-9_][a-zA-Z0-9._-]{0,63}@[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$ ]]; then
  echo "ERROR: Invalid SSH target '${SSH_TARGET}'." >&2
  exit 1
fi

if ! [[ "${LOCAL_PORT}" =~ ^[0-9]+$ ]] || (( LOCAL_PORT < 1024 || LOCAL_PORT > 65535 )); then
  echo "ERROR: Invalid port '${LOCAL_PORT}' (must be 1024..65535)." >&2
  exit 1
fi

echo "Opening loopback-only Blender MCP tunnel: 127.0.0.1:${LOCAL_PORT} -> ${SSH_TARGET}:127.0.0.1:${LOCAL_PORT}"
exec ssh -N -o ExitOnForwardFailure=yes -L "127.0.0.1:${LOCAL_PORT}:127.0.0.1:${LOCAL_PORT}" "${SSH_TARGET}"
