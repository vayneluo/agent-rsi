#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
RSI_CLI="$SCRIPT_DIR/rsi.py"

AGENTS="auto"
DRY_RUN=""

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dry-run) DRY_RUN="--dry-run"; shift ;;
    --agents) AGENTS="${2:?missing value for --agents}"; shift 2 ;;
    --agents=*) AGENTS="${1#--agents=}"; shift ;;
    -h|--help)
      printf 'Usage: %s [--dry-run] [--agents auto|all|agy,codex,claude,cursor]\n' "$0"
      exit 0
      ;;
    *) printf 'Unknown option: %s\n' "$1" >&2; exit 2 ;;
  esac
done

if command -v python3 >/dev/null 2>&1; then
  PY="python3"
elif command -v python >/dev/null 2>&1; then
  PY="python"
else
  printf 'Error: Python 3.10+ is required.\n' >&2
  exit 1
fi

"$PY" "$RSI_CLI" bootstrap --agents "$AGENTS" ${DRY_RUN:+$DRY_RUN}
if [ -z "$DRY_RUN" ]; then
  "$PY" "$RSI_CLI" selftest
fi
"$PY" "$RSI_CLI" status
