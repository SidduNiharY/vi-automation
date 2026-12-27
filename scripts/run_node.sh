#!/usr/bin/env bash
set -euo pipefail

# Always execute Node >= 22.19 (pinned to v22.21.1 for HyperFrames & Archify).
resolve_node() {
  if [[ -n "${VI_NODE_BIN:-}" ]]; then
    if [[ -x "${VI_NODE_BIN}" ]]; then
      printf '%s\n' "${VI_NODE_BIN}"
      return 0
    fi
    echo "ERROR: VI_NODE_BIN is set to '${VI_NODE_BIN}' but is not executable." >&2
    return 1
  fi

  local nvm_node="${HOME}/.nvm/versions/node/v22.21.1/bin/node"
  if [[ -x "${nvm_node}" ]]; then
    printf '%s\n' "${nvm_node}"
    return 0
  fi

  if command -v node >/dev/null 2>&1; then
    command -v node
    return 0
  fi

  echo "ERROR: Could not locate Node.js >= 22.19 (expected ${nvm_node})." >&2
  return 1
}

NODE_BIN="$(resolve_node)"
NODE_VERSION="$("${NODE_BIN}" -v)"

# Strip leading 'v' and parse major.minor
CLEAN_VER="${NODE_VERSION#v}"
MAJOR="${CLEAN_VER%%.*}"
REST="${CLEAN_VER#*.}"
MINOR="${REST%%.*}"

if ! [[ "${MAJOR}" =~ ^[0-9]+$ && "${MINOR}" =~ ^[0-9]+$ ]]; then
  echo "ERROR: Unable to parse Node.js version '${NODE_VERSION}' from ${NODE_BIN}." >&2
  exit 1
fi

if (( MAJOR < 22 || (MAJOR == 22 && MINOR < 19) )); then
  echo "ERROR: Node.js >= 22.19 required for HyperFrames & Archify, found ${NODE_VERSION} at ${NODE_BIN}." >&2
  exit 1
fi

exec "${NODE_BIN}" "$@"
