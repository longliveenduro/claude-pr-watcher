# Claude PR Watcher 1.5 (Ubuntu 26.04 / Wayland)

Eigenständiges Python-Programm zur Überwachung eines Claude.ai-Chats. **Kein systemd-Dienst.** Start und Stop erfolgen über Shell-Skripte.

## Update aus Version 1.4

Bei einer bestehenden Installation unter `~/bin/claude-pr-watcher` oder `~/tools/claude-pr-watcher` genügt es, den Watcher zu stoppen und `app.py` zu ersetzen. Die Chrome-Anmeldung, das Browserprofil und `config.json` bleiben erhalten:

```bash
cd ~/bin/claude-pr-watcher
./stop.sh
cp app.py app.py.v1.4.bak
mkdir -p /tmp/cpw-v1.5
unzip -oq ~/Downloads/claude-pr-watcher-ubuntu-v1.5.zip -d /tmp/cpw-v1.5
cp /tmp/cpw-v1.5/claude-pr-watcher/app.py .
cp /tmp/cpw-v1.5/claude-pr-watcher/tests/test_upgrade_dialog.py tests/
cp /tmp/cpw-v1.5/claude-pr-watcher/README.md .
.venv/bin/python -m py_compile app.py
.venv/bin/python -m pytest -q
```

Zuerst mit `./start.sh --dry-run` prüfen. In diesem Modus wird ein erkannter Quota-Upgrade-Dialog protokolliert, aber **nicht** geschlossen. Für den automatischen Klick auf **„Not now“** danach `./start.sh` verwenden.

## Änderungen in Version 1.5

- Erkennt den Claude-Dialog **„Upgrade to keep chatting“** nur dann als Kontingent-Popup, wenn derselbe Dialog zusätzlich die Meldung **„You hit your 5-hour message limit. It resets at …“** sowie die beiden Aktionen **„Not now“** und **„Explore plans“** enthält.
- Schließt diesen spezifischen Quota-Dialog automatisch ausschließlich über **„Not now“**. **„Explore plans“** wird niemals angeklickt.
- Prüft vor dem Klick Sichtbarkeit, Aktivierungszustand und Playwright-Actionability mit `click(trial=True)`.
- Der Dialog wird vor der normalen Chat-Klassifizierung behandelt, damit die Modal-Überlagerung die darunterliegende Chat-Ansicht nicht verdeckt.
- Im `--dry-run` wird der Dialog nur protokolliert; es erfolgt kein Klick.
- Ist der Dialog nicht eindeutig zu erkennen oder „Not now“ nicht sicher klickbar, bleibt er offen und der Watcher klickt nicht.

## Änderungen in Version 1.4

Version 1.4 korrigiert die Freigabeerkennung für das aktuelle Kontingentbanner:

- `data-trigger-disabled` wird weiterhin protokolliert, aber **nicht mehr allein als Beweis für einen gesperrten Button** gewertet. Das Attribut kann im DOM erhalten bleiben, obwohl der Button selbst bereits aktiviert ist.
- Native Sperren (`disabled`, `aria-disabled="true"`, `inert` und `pointer-events: none`) bleiben harte Ausschlusskriterien.
- Zusätzlich führt Playwright `locator.click(trial=True)` aus. Das ist ein reiner Actionability-Test: Sichtbarkeit, Stabilität, Aktivierung und Empfang von Pointer-Events werden geprüft, ohne einen Klick auszulösen.
- Vor dem tatsächlichen Continue-Klick wird dieser Trial-Test unmittelbar erneut ausgeführt.
- Der Logeintrag unterscheidet jetzt DOM-Sperre, Wrapper-Marker und Ergebnis des Playwright-Trial-Tests.
- Unit-Tests prüfen sowohl einen erfolgreichen Trial trotz Wrapper-Marker als auch einen blockierten Trial.

## Änderungen in Version 1.3

Version 1.3 ergänzt die Erkennung des aktuellen Claude-Pausezustands aus dem vom Benutzer gelieferten DOM:

- Erkennt `div[data-testid="message-warning"]` mit dem Text „Paused when your free usage ran out. Continue to pick up where Claude stopped.“.
- Erkennt damit auch den Kontingentstopp, wenn der letzte Assistant-Turn keinen normalen Antworttext und keinen `Retry: Usage limit reached`-Button enthält.
- Verwendet ausschließlich den exakten `Continue`-Button innerhalb dieses `message-warning`-Banners. Ein anderer `Continue`-Button an anderer Stelle wird nicht als Fortsetzungsaktion verwendet.
- Erfasst `data-trigger-disabled` als Diagnoseinformation. Version 1.4 ersetzt die harte Sperrwirkung dieses Markers durch einen Playwright-Actionability-Test.

## Änderungen in Version 1.2

Diese Version berücksichtigt die tatsächliche Claude-DOM-Struktur aus einem vom Benutzer bereitgestellten Chat-Beispiel:

- Der letzte Assistant-Turn wird über `article[data-transcript-row="true"][data-perf-row="assistant"]` und `[data-testid="assistant-message"]` ausgelesen.
- Anhänge werden nur aus den `data-testid="file-card-block"`-Karten des letzten Assistant-Turns ausgewertet. `PATCH` und `Document · MD` werden als Dateitypen erkannt.
- **Patch + PR-Body sind nicht mehr allein ausreichend, um den Auftrag als fertig zu markieren.** Zusätzlich verlangt der Watcher standardmäßig eine erkennbare Abschlusszusammenfassung und mindestens zwei konfigurierte Abschlussabschnitte, z. B. `Umsetzung`, `Absicherung`, `Befehle` und `Reihenfolge der Tickets`.
- Solange die Kontingentmeldung sichtbar ist, wird ein vorhandenes Dateipaket nicht als `DONE` eingestuft.
- Wenn die sichtbare Antwort mit einem Zwischenstand wie „Jetzt die UI-Tests im Endzustand“ endet, lautet der Zustand `WAITING_FOR_QUOTA` bzw. nach Ende der Kontingentmeldung `ARTIFACTS_PENDING_FINAL` – nicht `DONE`.
- Ein rate-limit-spezifischer Retry-Button wird über `data-testid="action-bar-retry"` nur dann als Fortsetzungsaktion betrachtet, wenn sein zugänglicher Name ausdrücklich `Usage limit reached` (oder eine entsprechende Rate-Limit-Kennzeichnung) enthält. Ein generischer Retry-Button wird nicht angeklickt.
- Der aktuelle Pausenbanner `data-testid="message-warning"` wird separat erkannt. Die tatsächliche Klickbarkeit wird mit Playwright `click(trial=True)` geprüft; ein eventuell zurückgebliebener Wrapper-Marker wird nur protokolliert.
- `Continue` und ein rate-limit-spezifischer `Retry` werden getrennt protokolliert und vor dem Klick erneut auf Sichtbarkeit und Aktivierung geprüft.
- Rückfragen und Multiple-Choice-Auswahl haben weiterhin Vorrang. Es wird keine Antwort ausgewählt oder eingegeben.
- Unit-Tests sichern insbesondere den Fall „Patch und Bodyfile schon vorhanden, aber Claude liefert noch keinen Abschlussbericht“ ab.

## Warum Version 1.1 reguläres Google Chrome verwendet

Die erste Version startete den von Playwright heruntergeladenen Browser **Chrome for Testing**. Google kann Anmeldungen in nicht unterstützten bzw. automatisierten Browser-Kontexten ablehnen. Version 1.1 startete deshalb das auf Ubuntu installierte **Google Chrome Stable** selbst. Du meldest dich in diesem normalen Browserfenster manuell bei Claude an. Erst danach verbindet sich der Watcher über CDP mit dem bereits laufenden Browser.

Der Chrome-Debugging-Endpunkt wird ausschließlich an `127.0.0.1` gebunden. Es wird ein eigenes Browserprofil verwendet; dein normales Chrome-Profil bleibt unberührt. Den Debugging-Port `9222` nicht auf `0.0.0.0` oder eine externe Netzwerkschnittstelle legen.

## Voraussetzungen

- Ubuntu 26.04 mit grafischer Sitzung (Wayland wird unterstützt, da der Browser regulär geöffnet wird).
- Installiertes Google Chrome Stable (`google-chrome-stable` oder `google-chrome`).
- Python 3 und `python3-venv`.
- `curl` für die Prüfung des lokalen CDP-Endpunkts (`sudo apt install curl`).

## Installation

Entpacke das ZIP beispielsweise nach `~/tools/claude-pr-watcher`, dann:

```bash
cd ~/tools/claude-pr-watcher
chmod +x install.sh login-browser.sh open-browser.sh start.sh stop.sh
./install.sh
```

Das Installationsskript erstellt ein lokales Python-Venv und installiert Playwright als CDP-Client. Es lädt **keinen** zusätzlichen Browser herunter.

## Erster Start und Google-Anmeldung

1. Normales Google Chrome mit dem separaten Watcher-Profil starten – ohne Debugging-Port:

   ```bash
   ./login-browser.sh
   ```

2. Im geöffneten Fenster bei `claude.ai` anmelden. Bei Google-Anmeldung Zugangsdaten manuell eingeben und den Vorgang vollständig abschließen.
3. Den gewünschten Issue-Chat öffnen und anschließend alle Fenster dieses separaten Chrome-Profils vollständig schließen. Der Browserprozess muss beendet sein, damit dasselbe Profil mit dem CDP-Port neu gestartet werden kann.
4. Dasselbe Profil mit lokalem Debugging-Endpunkt starten:

   ```bash
   ./open-browser.sh
   ```

5. In einem zweiten Terminal zuerst im Testmodus starten:

   ```bash
   ./start.sh --dry-run
   ```

Der Watcher verbindet sich mit dem lokal laufenden Chrome. Im `--dry-run` werden Zustände erkannt und protokolliert, aber **keine Continue- oder Retry-Klicks** ausgeführt. Mit `Ctrl+C` beenden; Chrome bleibt geöffnet.

Logdatei ansehen:

```bash
tail -f ~/.local/state/claude-pr-watcher/watcher.log
```

## Normaler Betrieb

Wenn der Testmodus die Zustände korrekt erkennt:

```bash
./start.sh
```

Stoppen:

```bash
./stop.sh
```

Alternativ `Ctrl+C` im Startterminal. Chrome bleibt dabei geöffnet.

## Erkannte Zustände

| Zustand | Bedeutung | Verhalten |
|---|---|---|
| `WORKING` | Claude generiert | Weiter überwachen |
| `QUOTA_UPGRADE_DIALOG` | Eindeutiger 5-Stunden-Kontingent-Upgrade-Dialog | Im Normalbetrieb ausschließlich „Not now“ klicken; im Dry-Run nur protokollieren |
| `WAITING_FOR_QUOTA` | Kontingent erschöpft, kein per Playwright-Trial bestätigter Fortsetzungsbutton | Warten |
| `QUOTA_READY` | Eindeutiger aktivierter `Continue` | Nach Stabilitätsprüfung einmal klicken |
| `QUOTA_READY_RETRY` | Rate-limit-spezifischer Retry ist aktiviert | Nach Stabilitätsprüfung einmal klicken, sofern aktiviert |
| `NEEDS_USER` | Rückfrage / Auswahl erkannt | Pausieren und Desktop-Benachrichtigung |
| `ARTIFACTS_PENDING_FINAL` | Patch + Body vorhanden, Abschlussbericht fehlt | Nicht beenden, weiter überwachen und benachrichtigen |
| `DONE` | Patch + Body + Download-all + Abschlussbericht; keine Kontingentsperre, keine Rückfrage, keine Generierung | Watcher beendet sich |

## Konfiguration

`config.json`:

- `poll_seconds`: Prüfintervall (Standard 5 Sekunden).
- `continue_stability_seconds`: Wartezeit vor der zweiten Prüfung eines Fortsetzungsbuttons.
- `auto_click_continue`: `true` aktiviert Continue-Klicks.
- `auto_click_quota_retry`: `true` erlaubt den Klick auf einen explizit als Rate-Limit-Retry beschrifteten Button. Ein generischer `Retry` wird nie angeklickt.
- `completion_require_download_all`: verlangt `Download all` im letzten Assistant-Turn.
- `completion_require_final_summary`: verlangt einen erkennbaren Abschlusssatz (Standard `true`).
- `completion_min_sections`: Mindestzahl erkannter Abschlussabschnitte (Standard `2`).
- `completion_sections`: Abschnittsnamen, die in deiner üblichen Abschlussantwort vorkommen.
- `stop_when_pr_package_ready`: beendet das Programm bei sicher erkanntem Abschluss.
- `cdp_url`: lokaler CDP-Endpunkt (Standard `http://127.0.0.1:9222`).

Die Abschlussprüfung ist absichtlich konservativ. Falls Claude deinen Antwortaufbau ändert, zuerst im `--dry-run`-Modus die Logs prüfen und anschließend `completion_sections` bzw. `completion_min_sections` anpassen. Nicht einfach die Abschlussprüfung abschalten, wenn Zwischenstände nicht als fertige PRs behandelt werden sollen.

## Sicherheitsregeln und Grenzen

- Rückfragen haben Vorrang vor Kontingentaktionen. Das Programm wählt niemals Multiple-Choice-Antworten und schreibt keine Freitextantworten.
- Bei uneindeutigem Zustand wird nicht geklickt.
- Der Upgrade-Dialog wird nur bei passender Überschrift, 5-Stunden-Kontingenttext und den beiden erwarteten Aktionen erkannt. Geklickt wird ausschließlich „Not now“, niemals „Explore plans“.
- Ein angehängtes Patch- und Bodyfile allein ist ausdrücklich **kein** Abschlusskriterium.
- Rate-limit-Retry wird nur erkannt, wenn der letzte Assistant-Turn die spezielle `action-bar-retry`-Kennzeichnung und einen Rate-Limit-Hinweis im zugänglichen Namen hat. Ein normaler Retry wird nicht automatisch ausgelöst.
- Beim aktuellen Pausenbanner wird nur der `Continue`-Button innerhalb von `[data-testid="message-warning"]` betrachtet. Ein Wrapper-Marker `data-trigger-disabled` ist Diagnoseinformation; entscheidend ist der Playwright-Trial-Test.
- Das Programm sendet keine Nachrichten an Claude und führt keine Git-/GitHub-Befehle aus.
- Die DOM-Struktur von Claude.ai kann sich ändern. Die Erkennung muss daher im `--dry-run` anhand des tatsächlichen Browser-DOMs validiert werden. Insbesondere die Rückfragen-Erkennung ist heuristisch.
- Für automatische Fortsetzungen muss der Rechner aktiv bleiben; Bildschirm-Aus ist unproblematisch, Suspend/Standby nicht.
- Das separate Chrome-Profil enthält deine Claude-/Google-Anmeldesitzung. Nicht weitergeben oder in öffentliche Backups aufnehmen.
- Der CDP-Endpunkt ermöglicht weitreichende Browserkontrolle. Er ist ausschließlich an `127.0.0.1` gebunden und darf nicht im LAN veröffentlicht werden.

## Tests

Die Paketversion 1.5 enthält 15 Unit-Tests. Der Dialog wurde zusätzlich in einer lokalen Chromium-Integration mit derselben DOM-Struktur geprüft: „Not now“ wurde genau einmal ausgelöst, der Dialog verschwand und „Explore plans“ blieb unberührt.

Nach `./install.sh`:

```bash
.venv/bin/python -m pytest -q
```

Die Tests decken unter anderem ausdrücklich das vom Benutzer gelieferte Beispiel ab: beide Dateien vorhanden, aber nur ein Zwischenstand und ein aktives Kontingentlimit – Ergebnis darf nicht `DONE` sein. Zusätzlich wird der aktuelle `Paused when your free usage ran out`-Banner erkannt. Ein zurückgebliebener `data-trigger-disabled`-Wrapper verhindert einen Klick nicht mehr, sofern Playwright die echte Actionability erfolgreich bestätigt.

## Fehlersuche

Chrome-Binary nicht gefunden:

```bash
command -v google-chrome-stable || command -v google-chrome
```

CDP-Endpunkt prüfen:

```bash
curl -s http://127.0.0.1:9222/json/version
```

Log des Watchers:

```bash
cat ~/.local/state/claude-pr-watcher/watcher.log
```

Log des Chrome-Starts:

```bash
cat ~/.local/state/claude-pr-watcher/chrome.log
```

Chrome-Profil zurücksetzen (löscht die gespeicherte Anmeldung; Chrome vorher schließen):

```bash
mv ~/.local/share/claude-pr-watcher/chrome-profile \
   ~/.local/share/claude-pr-watcher/chrome-profile.backup
```
