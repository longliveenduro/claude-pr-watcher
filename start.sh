#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

if [[ ! -x .venv/bin/python ]]; then
  echo "Bitte zuerst ./install.sh ausführen." >&2
  exit 1
fi

STATE_DIR="$HOME/.local/state/claude-pr-watcher"
PID_FILE="$STATE_DIR/watcher.pid"
mkdir -p "$STATE_DIR"

if [[ -f "$PID_FILE" ]]; then
  old_pid="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [[ -n "$old_pid" ]] && kill -0 "$old_pid" 2>/dev/null; then
    echo "Claude PR Watcher läuft bereits (PID $old_pid)." >&2
    exit 1
  fi
  rm -f "$PID_FILE"
fi

exec .venv/bin/python app.py "$@"
