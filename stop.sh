#!/usr/bin/env bash
set -euo pipefail
PID_FILE="$HOME/.local/state/claude-pr-watcher/watcher.pid"
if [[ ! -f "$PID_FILE" ]]; then
  echo "Kein laufender Claude PR Watcher gefunden."
  exit 0
fi
pid="$(cat "$PID_FILE" 2>/dev/null || true)"
if [[ -z "$pid" ]] || ! kill -0 "$pid" 2>/dev/null; then
  rm -f "$PID_FILE"
  echo "Veraltete PID-Datei entfernt."
  exit 0
fi
kill -TERM "$pid"
echo "Stop-Signal an Claude PR Watcher gesendet (PID $pid). Chrome bleibt geöffnet."
