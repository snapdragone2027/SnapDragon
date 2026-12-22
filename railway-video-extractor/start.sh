#!/bin/sh
set -eu

node /opt/bgutil-ytdlp-pot-provider/server/build/main.js --host 127.0.0.1 --port 4416 &
POT_PID=$!
sleep 2
kill -0 "$POT_PID" || exit 1
uvicorn main:app --host 0.0.0.0 --port "\${PORT:-8080}" --workers 1 &
APP_PID=$!

shutdown() {
  kill "$APP_PID" 2>/dev/null || true
  kill "$POT_PID" 2>/dev/null || true
}
trap shutdown EXIT INT TERM
wait "$APP_PID"
