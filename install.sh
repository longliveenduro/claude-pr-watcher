#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Python wurde nicht gefunden: $PYTHON_BIN" >&2
  exit 1
fi

CHROME_BIN="${CHROME_BIN:-}"
if [[ -z "$CHROME_BIN" ]]; then
  CHROME_BIN="$(command -v google-chrome-stable || command -v google-chrome || true)"
fi
if [[ -z "$CHROME_BIN" ]]; then
  echo "Google Chrome Stable wurde nicht gefunden." >&2
  echo "Bitte zuerst Google Chrome Stable installieren oder CHROME_BIN setzen." >&2
  exit 1
fi

echo "Verwende Google Chrome: $CHROME_BIN"
if [[ ! -d .venv ]]; then
  "$PYTHON_BIN" -m venv .venv
fi
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

mkdir -p "$HOME/.local/share/claude-pr-watcher/chrome-profile"          "$HOME/.local/state/claude-pr-watcher"
chmod +x login-browser.sh open-browser.sh start.sh stop.sh

echo
echo "Installation abgeschlossen."
echo "1. ./login-browser.sh         # normales Chrome ohne Debug-Port starten"
echo "2. Bei Claude manuell anmelden, dann alle Fenster schließen"
echo "3. ./open-browser.sh          # dasselbe Profil mit lokalem CDP-Port starten"
echo "4. ./start.sh --dry-run       # zuerst ohne Klicks testen"
