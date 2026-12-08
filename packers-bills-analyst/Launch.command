#!/bin/bash
set -e
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$APP_DIR"

PYTHON_BIN=""
for candidate in python3.13 python3.12 python3.11; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v "$candidate")"
    break
  fi
done
if [ -z "$PYTHON_BIN" ] && command -v python3 >/dev/null 2>&1 && python3 -c 'import sys; raise SystemExit(sys.version_info < (3, 11))'; then
  PYTHON_BIN="$(command -v python3)"
fi
CODEX_PYTHON="${HOME}/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"
if [ -z "$PYTHON_BIN" ] && [ -x "$CODEX_PYTHON" ] && "$CODEX_PYTHON" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))'; then
  PYTHON_BIN="$CODEX_PYTHON"
fi
if [ -z "$PYTHON_BIN" ]; then
  osascript -e 'display dialog "This app needs Python 3.11 or newer. Install it, then double-click Launch.command again." buttons {"OK"} default button "OK"'
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  "$PYTHON_BIN" -m venv --copies --system-site-packages .venv
fi
VENV_PY="$APP_DIR/.venv/bin/python"
if ! "$VENV_PY" -c 'import gbtool, pandas, fastapi' >/dev/null 2>&1; then
  echo "Installing the app's pinned Python packages..."
  "$VENV_PY" -m pip install --upgrade pip
  "$VENV_PY" -m pip install -e '.[dev]'
fi

if [ ! -f data/cache/plays.parquet ]; then
  echo "Running the required nflverse data verification..."
  "$VENV_PY" -m gbtool verify-data
  open docs/verification_report.json 2>/dev/null || true
  echo "Review docs/verification_report.json before the first data pull."
  read -r -p "After reviewing it, continue to download the configured nflverse data? [y/N] " answer
  case "$answer" in y|Y|yes|YES) ;; *) exit 0 ;; esac
  "$VENV_PY" -m gbtool ingest
  "$VENV_PY" -m gbtool build
fi

APP_PORT="$("$VENV_PY" - <<'PY'
import socket
for port in range(8000, 8011):
    sock = socket.socket()
    try:
        sock.bind(("127.0.0.1", port))
    except OSError:
        sock.close()
        continue
    sock.close()
    print(port)
    break
else:
    raise SystemExit("No free local app port between 8000 and 8010")
PY
)"
echo "Starting the local app at http://127.0.0.1:$APP_PORT"
ALLOW_ARGS=()
read -r -p "If the staff check is not verified, start anyway with a visible UNVERIFIED STAFF warning? [y/N] " answer
case "$answer" in y|Y|yes|YES) ALLOW_ARGS=(--allow-unverified) ;; esac
"$VENV_PY" -m gbtool serve "${ALLOW_ARGS[@]}" --port "$APP_PORT" &
SERVER_PID=$!
for attempt in {1..30}; do
  if curl --silent --fail "http://127.0.0.1:$APP_PORT/health" >/dev/null; then
    open "http://127.0.0.1:$APP_PORT" 2>/dev/null || true
    break
  fi
  sleep 1
done
wait "$SERVER_PID"
