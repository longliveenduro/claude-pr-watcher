#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$HOME/.local/share/claude-pr-watcher"
PROFILE_DIR="$APP_DIR/chrome-profile"
STATE_DIR="$HOME/.local/state/claude-pr-watcher"
BROWSER_LOG="$STATE_DIR/chrome.log"
CDP_HOST="127.0.0.1"
CDP_PORT="9222"
CDP_URL="http://${CDP_HOST}:${CDP_PORT}"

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

if ! command -v curl >/dev/null 2>&1; then
  echo "curl fehlt. Bitte installieren: sudo apt install curl" >&2
  exit 1
fi

if curl -fsS "$CDP_URL/json/version" >/dev/null 2>&1; then
  echo "Chrome stellt bereits einen lokalen Debugging-Endpunkt unter $CDP_URL bereit."
  echo "Verwende das bereits laufende Browserfenster."
  exit 0
fi

if pgrep -af -- "--user-data-dir=$PROFILE_DIR" >/dev/null 2>&1; then
  echo "Chrome verwendet das Watcher-Profil noch ohne CDP-Port." >&2
  echo "Bitte alle Fenster dieses separaten Chrome-Profils vollständig schließen" >&2
  echo "und danach ./open-browser.sh erneut ausführen." >&2
  exit 1
fi

printf 'Starte reguläres Google Chrome: %s\n' "$CHROME_BIN"
printf 'Separates Profil: %s\n' "$PROFILE_DIR"
printf 'CDP nur lokal gebunden: %s\n' "$CDP_URL"

nohup "$CHROME_BIN" \
  --user-data-dir="$PROFILE_DIR" \
  --remote-debugging-address="$CDP_HOST" \
  --remote-debugging-port="$CDP_PORT" \
  --no-first-run \
  --no-default-browser-check \
  --new-window "https://claude.ai/" \
  >>"$BROWSER_LOG" 2>&1 </dev/null &

for _ in $(seq 1 40); do
  if curl -fsS "$CDP_URL/json/version" >/dev/null 2>&1; then
    echo
    echo "Chrome ist bereit."
    echo "Bitte jetzt im geöffneten Chrome-Fenster manuell bei Claude anmelden."
    echo "Danach in einem zweiten Terminal ./start.sh --dry-run ausführen."
    exit 0
  fi
  sleep 0.25
done

echo "Chrome wurde gestartet, aber der CDP-Endpunkt antwortet nicht." >&2
echo "Protokoll: $BROWSER_LOG" >&2
exit 1
