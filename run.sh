#!/usr/bin/env bash
# macOS / Linux launcher
cd "$(dirname "$0")"

VENV_PY=".venv/bin/python"

deps_ok() {
    [ -x "$VENV_PY" ] && "$VENV_PY" -c "import uvicorn, fastapi, multipart, websockets, openpyxl" >/dev/null 2>&1
}

if ! deps_ok; then
    echo "=========================================="
    echo "Salary Raise System - first-time setup"
    echo "=========================================="
    echo

    if [ -d ".venv" ]; then
        # Existing .venv has missing deps (likely from an older version whose
        # requirements.txt didn't include a newer package) -> remove and recreate
        # it from scratch to avoid a stale/incomplete environment.
        echo "Found existing .venv with missing dependencies (likely from a previous version)."
        echo "Removing and recreating it..."
        rm -rf .venv
    fi

    PY=""
    for cmd in python3.13 python3.12 python3.11 python3.10 python3 python; do
        if command -v "$cmd" >/dev/null 2>&1; then
            VER=$("$cmd" -c 'import sys;print(int(sys.version_info>=(3,10)))' 2>/dev/null||echo 0)
            [ "$VER" = "1" ] && { PY="$cmd"; break; }
        fi
    done
    if [ -z "$PY" ]; then
        osascript -e 'display alert "Python 3.10+ not found" message "Install from python.org"' 2>/dev/null
        echo "ERROR: Python 3.10+ not found"; exit 1
    fi
    echo "[1/3] Using Python: $PY"
    echo "[2/3] Creating virtual environment..."
    "$PY" -m venv .venv
    echo "[3/3] Installing dependencies..."
    echo "      This may take a moment on first run..."
    "$VENV_PY" -m pip install --quiet --upgrade pip
    "$VENV_PY" -m pip install -r requirements.txt || {
        echo
        echo "ERROR: Failed to install dependencies"
        echo "Try running manually: $VENV_PY -m pip install -r requirements.txt"
        exit 1
    }
    if ! deps_ok; then
        echo
        echo "ERROR: Installed but still cannot import all dependencies"
        echo "Try running manually to see the full error:"
        echo "  $VENV_PY -m pip install -r requirements.txt"
        exit 1
    fi
    echo "[OK] Setup complete. Starting server..."
    echo
fi

# ---- check whether an instance is already running on this port ----
# (e.g. user ran the launcher again without noticing the old terminal/tab is
# still open). If the old one is still healthy, REUSE it - just open another
# browser tab and exit - instead of killing it or failing to bind the port.
# Only kill it if it's a stale/unresponsive leftover (e.g. terminal closed
# last time without closing the browser, leaving a dead process on the port).
APP_PORT=8781
prev=""
for arg in "$@"; do
    if [ "$prev" = "--port" ]; then
        APP_PORT="$arg"
    fi
    prev="$arg"
done

if command -v lsof >/dev/null 2>&1; then
    EXISTING_PID=$(lsof -ti tcp:"$APP_PORT" -sTCP:LISTEN 2>/dev/null | head -n1)
elif command -v fuser >/dev/null 2>&1; then
    EXISTING_PID=$(fuser "$APP_PORT"/tcp 2>/dev/null | awk '{print $1}')
else
    EXISTING_PID=""
fi

if [ -n "$EXISTING_PID" ]; then
    HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" --max-time 2 "http://127.0.0.1:$APP_PORT/" 2>/dev/null)
    if [ "$HTTP_CODE" = "200" ]; then
        echo "[i] Already running on port $APP_PORT (PID $EXISTING_PID) - reusing it."
        if command -v open >/dev/null 2>&1; then open "http://127.0.0.1:$APP_PORT/"; \
        elif command -v xdg-open >/dev/null 2>&1; then xdg-open "http://127.0.0.1:$APP_PORT/"; fi
        exit 0
    else
        echo "[i] Found a leftover (unresponsive) instance on port $APP_PORT (PID $EXISTING_PID) - stopping it..."
        kill -9 "$EXISTING_PID" 2>/dev/null
        sleep 1
    fi
fi

echo "=========================================="
echo "Salary Raise System running"
echo "http://127.0.0.1:$APP_PORT"
echo "Close browser to stop server"
echo "=========================================="
echo

PYTHONUTF8=1 exec "$VENV_PY" main.py "$@"
