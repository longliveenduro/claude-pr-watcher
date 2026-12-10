#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$HOME/.local/share/claude-pr-watcher"
PROFILE_DIR="$APP_DIR/chrome-profile"
STATE_DIR="$HOME/.local/state/claude-pr-watcher"
BROWSER_LOG="$STATE_DIR/chrome-login.log"

CHROME_BIN="${CHROME_BIN:-}"
if [[ -z "$CHROME_BIN" ]]; then
  CHROME_BIN="$(command -v google-chrome-stable || command -v google-chrome || true)"
fi
if [[ -z "$CHROME_BIN" ]]; then
  echo "Google Chrome Stable wurde nicht gefunden." >&2
  echo "Installiere Google Chrome oder setze CHROME_BIN auf den Chrome-Pfad." >&2
  exit 1
fi

mkdir -p "$PROFILE_DIR" "$STATE_DIR"

# Wichtig: bewusst OHNE Remote-Debugging-Port und ohne Playwright starten.
nohup "$CHROME_BIN" \
  --user-data-dir="$PROFILE_DIR" \
  --no-first-run \
  --no-default-browser-check \
  --new-window "https://claude.ai/" \
  >>"$BROWSER_LOG" 2>&1 </dev/null &

echo "Normales Google Chrome wurde mit dem separaten Watcher-Profil gestartet."
echo "Bitte jetzt manuell bei Claude anmelden und den gewünschten Issue-Chat öffnen."
echo "Danach Chrome vollständig schließen und erst dann ./open-browser.sh starten."
echo "Browser-Startprotokoll: $BROWSER_LOG"
