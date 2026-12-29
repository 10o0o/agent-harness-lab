#!/usr/bin/env bash
# 0ms Linux bubblewrap (`bwrap`) workspace sandbox wrapper for `pi-lean`.
# - Mounts host root `/` read-only
# - Grants read-write access ONLY to the current workspace, `/tmp`, and `~/.pi`
# - Masks `.env` and `.env.*` secret files (except `.env.example`) with `/dev/null`
set -euo pipefail

SCRIPT_PATH="$(readlink -f "${BASH_SOURCE[0]}")"
SCRIPT_DIR="$(cd "$(dirname "${SCRIPT_PATH}")" && pwd)"
EXT_ENTRY="$(cd "${SCRIPT_DIR}/.." && pwd)/index.ts"
WORKSPACE="$(pwd -P)"
PI_DIR="${HOME}/.pi"
if [[ -n "${PI_BIN:-}" ]]; then
  RESOLVED_PI_BIN="${PI_BIN}"
elif command -v pi >/dev/null 2>&1; then
  RESOLVED_PI_BIN="$(command -v pi)"
elif [[ -x "${HOME}/.local/bin/pi" ]]; then
  RESOLVED_PI_BIN="${HOME}/.local/bin/pi"
else
  echo "[pi-lean-bwrap] error: 'pi' binary not found in PATH or ~/.local/bin/pi." >&2
  echo "Install Pi first: npm install -g --prefix ~/.local --ignore-scripts @earendil-works/pi-coding-agent" >&2
  exit 127
fi

if ! command -v bwrap >/dev/null 2>&1; then
  echo "[pi-lean-bwrap] error: 'bwrap' (bubblewrap) is not installed." >&2
  exit 127
fi

mkdir -p "${PI_DIR}"

BWRAP_ARGS=(
  --die-with-parent
  --ro-bind / /
  --dev /dev
  --proc /proc
  --tmpfs /tmp
  --bind "${PI_DIR}" "${PI_DIR}"
  --bind "${WORKSPACE}" "${WORKSPACE}"
  --chdir "${WORKSPACE}"
)

# Mask secret `.env*` files inside the workspace while leaving `.env.example` readable.
SCAN_DEPTH=4
if [[ "${WORKSPACE}" == "$(cd "${HOME}" && pwd -P)" ]]; then
  SCAN_DEPTH=1
fi
while IFS= read -r -d '' env_file; do
  base="$(basename "${env_file}")"
  case "${base}" in
    .env.example|.env.sample|.env.template) continue ;;
  esac
  BWRAP_ARGS+=(--ro-bind /dev/null "${env_file}")
done < <(find "${WORKSPACE}" -maxdepth "${SCAN_DEPTH}" -type f \( -name '.env' -o -name '.env.*' \) -print0 2>/dev/null || true)

exec bwrap "${BWRAP_ARGS[@]}" "${RESOLVED_PI_BIN}" -e "${EXT_ENTRY}" "$@"
