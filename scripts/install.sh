#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
RSI_CLI="$SCRIPT_DIR/rsi.py"

AGENTS="auto"
DRY_RUN=""
CONTEXT_MODE=""

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dry-run) DRY_RUN="--dry-run"; shift ;;
    --with-context-mode) CONTEXT_MODE="--with-context-mode"; shift ;;
    --agents) AGENTS="${2:?missing value for --agents}"; shift 2 ;;
    --agents=*) AGENTS="${1#--agents=}"; shift ;;
    -h|--help)
      printf 'Usage: %s [--dry-run] [--with-context-mode] [--agents auto|all|agy,codex,claude,cursor]\n' "$0"
      exit 0
      ;;
    *) printf 'Unknown option: %s\n' "$1" >&2; exit 2 ;;
  esac
done

if python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
  PY="python3"
elif python -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
  PY="python"
else
  printf 'Error: Python 3.10+ is required.\n' >&2
  exit 1
fi

"$PY" "$RSI_CLI" bootstrap --agents "$AGENTS" ${DRY_RUN:+$DRY_RUN} ${CONTEXT_MODE:+$CONTEXT_MODE}
if [ -z "$DRY_RUN" ]; then
  "$PY" "$RSI_CLI" selftest
fi
"$PY" "$RSI_CLI" status
