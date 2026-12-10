# Claude PR Watcher 1.7 (Ubuntu 26.04 / Wayland)

Eigenständiges Python-Programm zur Überwachung eines Claude.ai-Chats. **Kein systemd-Dienst.** Start und Stop erfolgen über Shell-Skripte.

## Update aus Version 1.6

Version 1.7 behebt eine Folge von zwei Kontingent-Popups. In den Live-Logs wurde zuerst `Upgrade to keep chatting` geschlossen. Fünf Sekunden später erschien `Keep chatting with Claude Pro`; dieser zweite Dialog blieb offen, weil Version 1.6 mit `quota_dialog_click_attempted` nur einen Dialogklick pro Hauptschleife erlaubte.

Die globale Ein-Klick-Sperre wurde entfernt. Nach jedem erfolgreichen `Not now`-Klick überwacht der Watcher die Seite für ein konfigurierbares kurzes Nachlauf-Fenster mit engerem Polling. Erscheint in dieser Zeit ein weiteres, unabhängig verifiziertes Kontingent-Popup, wird auch dieses über sein eigenes `Not now` geschlossen. Die Überwachung endet erst nach einem dialogfreien Ruhefenster oder wenn eine Sicherheitsgrenze erreicht wird.

Standardwerte in `config.json`:

```json
{
  "quota_dialog_followup_window_seconds": 6.0,
  "quota_dialog_followup_poll_seconds": 0.5,
  "quota_dialog_max_dismissals_per_window": 5
}
```

- `quota_dialog_followup_window_seconds`: Wie lange nach dem letzten geschlossenen Popup auf weitere Dialoge gewartet wird.
- `quota_dialog_followup_poll_seconds`: Prüfintervall während dieses Nachlaufs.
- `quota_dialog_max_dismissals_per_window`: Sicherheitsgrenze gegen eine unerwartete Endlosschleife. Ein darüber hinaus sichtbarer Dialog bleibt offen und wird protokolliert.
- Der normale `poll_seconds`-Wert bleibt für die übrige Überwachung unverändert.
- Wenn `Not now` nicht eindeutig oder nicht sicher anklickbar ist, wird nicht geklickt. Wenn der Dialog nach dem Klick nicht verschwindet, gibt es keinen Wiederholungsklick auf denselben Dialog.
- Im `--dry-run` werden Popups weiterhin nur erkannt und protokolliert.

Die konkrete Ursache war ein Zustandsfehler, kein falscher Button-Selektor: In Version 1.6 setzte der erste erfolgreiche Klick `quota_dialog_click_attempted=True`. Beim zweiten Popup war diese Variable noch gesetzt, deshalb wurde der zweite erkannte Dialog nicht bearbeitet. Version 1.7 verarbeitet jedes nacheinander sichtbar werdende Popup separat.

### Update-Befehl aus Version 1.6

```bash
cd ~/bin/claude-pr-watcher
./stop.sh
cp app.py app.py.v1.6.bak
mkdir -p /tmp/cpw-v1.7
unzip -oq ~/Downloads/claude-pr-watcher-ubuntu-v1.7.zip -d /tmp/cpw-v1.7
cp /tmp/cpw-v1.7/claude-pr-watcher/app.py .
cp /tmp/cpw-v1.7/claude-pr-watcher/tests/test_upgrade_dialog_chain.py tests/
cp /tmp/cpw-v1.7/claude-pr-watcher/README.md .
.venv/bin/python -m py_compile app.py
.venv/bin/python -m pytest -q
./start.sh --dry-run
```

Erst wenn die Logausgabe im Dry-Run passt, den normalen Betrieb mit `./start.sh` starten.

## Änderungen in Version 1.7

- Entfernt die globale Sperre, die nach dem Schließen eines ersten Quota-Popups alle weiteren Popups bis zum nächsten Zyklus blockiert hatte.
- Erkennt und schließt aufeinanderfolgende Varianten (`Upgrade to keep chatting` und `Keep chatting with Claude Pro`) jeweils separat.
- Überwacht nach dem ersten Schließen standardmäßig sechs Sekunden lang alle 0,5 Sekunden auf verspätet erscheinende Folge-Popups.
- Begrenzt die Anzahl der Schließversuche standardmäßig auf fünf pro Folge.
- Ein fehlgeschlagener Close-Versuch oder ein Dialog, der nach „Not now“ sichtbar bleibt, führt nicht zu einem schnellen Wiederholungsklick.
- Ergänzt Regressionstests für einen zweiten Dialog, der erst ungefähr fünf Sekunden nach dem ersten erscheint, für die Sicherheitsgrenze und für Dry-Run.

## Update aus Version 1.5

Bei einer bestehenden Installation unter `~/bin/claude-pr-watcher` oder `~/tools/claude-pr-watcher` genügt es, den Watcher zu stoppen und `app.py` zu ersetzen. Die Chrome-Anmeldung, das Browserprofil und `config.json` bleiben erhalten:

```bash
cd ~/bin/claude-pr-watcher
./stop.sh
cp app.py app.py.v1.5.bak
mkdir -p /tmp/cpw-v1.6
unzip -oq ~/Downloads/claude-pr-watcher-ubuntu-v1.6.zip -d /tmp/cpw-v1.6
cp /tmp/cpw-v1.6/claude-pr-watcher/app.py .
cp /tmp/cpw-v1.6/claude-pr-watcher/tests/test_upgrade_dialog.py tests/
cp /tmp/cpw-v1.6/claude-pr-watcher/README.md .
.venv/bin/python -m py_compile app.py
.venv/bin/python -m pytest -q
```

Zuerst mit `./start.sh --dry-run` prüfen. In diesem Modus wird ein erkannter Quota-Upgrade-Dialog protokolliert, aber **nicht** geschlossen. Für den automatischen Klick auf **„Not now“** danach `./start.sh` verwenden.

## Änderungen in Version 1.6

Version 1.6 ergänzt eine zweite, inzwischen beobachtete Variante des Kontingent-Upgrade-Dialogs:

- Überschrift: `Keep chatting with Claude Pro`.
- Kontingenttext: `Your free messages return at 5:40 PM, or keep going now with Pro.` (die Uhrzeit ist variabel).
- `Not now` ist hier kein natives `<button>`, sondern ein klickbares Textelement mit `data-cds="TextLink"`, `role="button"` und `tabindex="0"`.
- Die anderen sichtbaren Aktionen heißen `Upgrade to Pro` (nativer Button) und `See all plans` (ebenfalls `role="button"`).
- Der Watcher verwendet für `Not now` deshalb den semantischen Playwright-Rollen-Locator `get_by_role("button", name="Not now", exact=True)`. Damit werden sowohl native Buttons als auch Elemente mit `role="button"` unterstützt.
- Die Identifikation verlangt Überschrift, beide Teile des Kontingenttexts und die drei erwarteten Aktionsnamen im selben Dialogcontainer. Ein allgemeiner Pro-Upsell ohne die Reset-Zeit wird nicht automatisch geschlossen.
- Ausschließlich `Not now` wird angeklickt. `Upgrade to Pro` und `See all plans` werden niemals ausgewählt.

Die ältere Variante bleibt unterstützt: `Upgrade to keep chatting`, `You hit your 5-hour message limit. It resets at …`, sowie `Not now` und `Explore plans`.

Vor dem Klick werden Sichtbarkeit, Aktivierung und Playwright-Actionability mit `click(trial=True)` geprüft. Vor dem echten Klick wird der Dialog erneut lokalisiert. Der Dialog wird vor der normalen Chat-Klassifizierung bearbeitet, damit er nicht die darunterliegende Chat-Ansicht verdeckt. Im `--dry-run` wird nur protokolliert. Bei mehrdeutiger oder unvollständiger Struktur bleibt der Dialog offen.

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

Die Paketversion 1.7 enthält 22 Unit-Tests. Für die zweite Variante liegt ein reduziertes, anonymisiertes DOM-Fixture unter `tests/fixtures/keep-chatting-with-claude-pro.html`. Beide beobachteten Dialogvarianten wurden zusätzlich in einer lokalen Chromium-Integration mit repräsentativen DOM-Strukturen geprüft: „Not now“ wurde jeweils genau einmal ausgelöst und der Dialog verschwand; „Explore plans“, „Upgrade to Pro“ und „See all plans“ blieben unberührt.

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

## Entwicklungswissen und Praxisfälle – Übergabe ohne Chat-Kontext

Dieses Kapitel fasst die bei der Entwicklung und beim Betrieb beobachteten Anforderungen und Claude-DOM-Fälle zusammen. Es ist als technische Übergabe für spätere Änderungen gedacht. Die DOM-Attribute stammen aus konkreten Benutzerbeispielen vom 10. Dezember 2026; sie sind keine garantierte oder öffentliche Claude-Schnittstelle und müssen nach UI-Änderungen erneut geprüft werden.

### 1. Zweck und fachlicher Ablauf

Der Watcher unterstützt einen manuellen GitHub-Issue-zu-PR-Workflow mit Claude.ai. Der Benutzer gibt Claude einen Issue-Link und fordert typischerweise:

1. Issue und lokales Repository untersuchen sowie notwendige externe Dokumentation lesen.
2. Bei Unklarheiten zuerst Rückfragen stellen und auf die Antwort des Benutzers warten.
3. Die Lösung als vorbereiteten Patch und PR-Body-Datei bereitstellen, nicht selbstständig in das lokale Repository einspielen oder einen PR veröffentlichen.
4. Tests und gegebenenfalls `test_complexity.py` bzw. die Komplexitätsmessung berücksichtigen.
5. Wenn weitere Tickets entstehen, Abhängigkeiten in sinnvoller Reihenfolge dokumentieren, `Blocked by` auch für empfohlene Reihenfolgen setzen, abhängige Tickets mit einer Sektion „Vorbedingung(en)“ versehen und ein `gh`-Skript zum Anlegen der Tickets liefern.

Typische lokale Annahmen aus dem Prompt sind:

- Patch und PR-Body liegen nach dem Download unter `~/Downloads/files/`.
- Das Repository liegt unter `~/prj/ai-batch-ui`.
- `git am` soll den Patch-Autor erhalten; **niemals `--reset-author` vorschlagen**.

Der Watcher führt diese Git-/GitHub-Arbeit ausdrücklich nicht selbst aus. Er überwacht nur den Claude-Chat, die Kontingentfortsetzung, Rückfragen und die Lieferung der erwarteten Dateien samt Abschlussbericht. Diese Trennung ist eine Sicherheits- und Zuständigkeitsgrenze.

### 2. Browser- und Laufzeitarchitektur

- Zielsystem ist Ubuntu 26.04 mit grafischer Wayland-Sitzung.
- Start und Stop erfolgen bewusst über `start.sh` und `stop.sh`; es soll **keine systemd-Service-Unit** eingerichtet werden.
- Playwright verbindet sich als CDP-Client mit einem bereits laufenden, regulär installierten Google Chrome Stable.
- Das Watcher-Profil ist separat: `~/.local/share/claude-pr-watcher/chrome-profile`. Das normale Chrome-Profil bleibt unberührt.
- Google-Anmeldung erfolgt manuell in regulärem Chrome. Der von Playwright heruntergeladene „Chrome for Testing“-Browser führte beim Google-Login zu einer Ablehnung und soll nicht für die interaktive Anmeldung verwendet werden.
- Der CDP-Endpunkt ist ausschließlich `http://127.0.0.1:9222`; niemals an `0.0.0.0` oder eine LAN-Schnittstelle binden. CDP gewährt weitreichende Kontrolle über die Browser-Sitzung.
- Der Bildschirm darf ausgeschaltet sein. Suspend/Standby oder das Beenden der Chrome-Sitzung unterbrechen die Überwachung.
- `ydotool`, `/dev/uinput` und die Gruppenmitgliedschaft `input` gehörten zum ersten Koordinatenklick-Prototyp. Sie sind für die Playwright-/CDP-Version nicht mehr erforderlich und sollen nicht als aktuelle Abhängigkeit dokumentiert oder installiert werden.

Typischer Ablauf:

```bash
./login-browser.sh       # separates Profil, normales Chrome, kein CDP-Port
# manuell bei Claude anmelden, Issue-Chat öffnen, Chrome vollständig schließen
./open-browser.sh        # dasselbe Profil mit CDP auf 127.0.0.1:9222
./start.sh --dry-run     # zuerst nur erkennen und protokollieren
./start.sh               # erst nach erfolgreicher Prüfung automatisch handeln
./stop.sh                # Watcher stoppen; Chrome bleibt geöffnet
```

### 3. DOM-Beobachtungen und bevorzugte Selektoren

Die Beispiele unten stammen aus vom Benutzer bereitgestellten DOM-Ausschnitten. Dynamische IDs wie `_r_7d_`, `base-ui-_r_2n_`, Klassen wie `_lvj0g` oder komplette CSS-Klassenketten sind nicht stabil und dürfen nicht als Selektorgrundlage dienen. Bevorzuge zugängliche Rollen und Namen sowie gezielte `data-testid`-Attribute. Auch `data-testid` und interne `data-*`-Attribute können sich ändern; Änderungen deshalb mit gespeicherten Fixtures und einem Live-Dry-Run absichern.

**Transcript und Assistant-Turn**

- Transcript-Zeilen wurden als `article[data-transcript-row="true"]` beobachtet.
- Assistant-Zeilen zusätzlich als `[data-perf-row="assistant"]`.
- Der eigentliche Antwortcontainer war `[data-testid="assistant-message"]`.
- Der Streaming-Status lag auf `data-is-streaming` (`"true"`/`"false"`); `data-reply-tail` hatte unter anderem die Werte `activity`, `text` und `card`.
- `data-is-streaming="false"` allein beweist keine abgeschlossene Aufgabe. Ein Turn kann wegen eines Kontingentstopps oder einer Unterbrechung ebenfalls nicht streamen.

**Dateianhänge**

- Anhangkarten wurden innerhalb des letzten Assistant-Turns mit `[data-testid="file-card-block"]` beobachtet.
- Eine Patchkarte enthielt als Typ `PATCH`.
- Die PR-Body-Datei erschien als `Document · MD` bzw. mit `.md`-Dateinamen.
- Die Schaltfläche `Download all` lag ebenfalls beim Assistant-Turn.
- Anhänge aus älteren Assistant-Turns dürfen nicht ungeprüft als Lieferung der aktuellen Aufgabe gewertet werden. Für die Abschlussbewertung sind Patch, Markdown-Body und – sofern in der Konfiguration verlangt – `Download all` im relevanten letzten Assistant-Turn zusammen zu betrachten.

**Kontingent-Pausebanner**

Ein beobachteter aktueller Quota-Zustand war:

```html
<div data-testid="message-warning" role="status">
  Paused when your free usage ran out.
  Continue to pick up where Claude stopped.
  <button type="button">Continue</button>
</div>
```

Wichtige Regeln:

- Das Banner über `[data-testid="message-warning"]` erkennen und seinen sichtbaren Text auf die Quota-Phrasen prüfen.
- Den exakten Button `Continue` ausschließlich innerhalb dieses Banners suchen. Nicht irgendeinen globalen `Continue`-Button verwenden.
- Es muss genau ein sichtbarer passender Button existieren. Bei null oder mehreren Kandidaten nicht klicken.
- Ein `Continue`-Button im Quota-Banner ist von generischen Buttons und dem Retry-Button in der Toolbar zu unterscheiden.

**Widersprüchlicher `data-trigger-disabled`-Wrapper**

Im echten Browser wurde nach Ablauf der Sperre diese Kombination beobachtet:

```json
{
  "disabled": false,
  "ariaDisabled": null,
  "triggerDisabled": true,
  "pointerEvents": "auto",
  "visible": true
}
```

Der Wrapper hatte weiterhin `data-trigger-disabled=""`, obwohl der Button selbst sichtbar und anklickbar war. Deshalb gilt:

- `data-trigger-disabled` nur als Diagnoseinformation protokollieren, nicht allein als Sperrbeweis verwenden.
- Native Sperren (`button.disabled`, `aria-disabled="true"`, `inert`-Vorfahren und `pointer-events: none`) bleiben harte Ausschlusskriterien.
- Playwright `locator.click(trial=True)` ist der maßgebliche Actionability-Test, ohne einen Klick auszuführen.
- Vor einem echten Klick erneut den Zustand lesen und den Trial-Test wiederholen. Danach nur einmal klicken und den Folgezustand beobachten.
- Bei Timeout, Mehrdeutigkeit oder widersprüchlichen Merkmalen niemals auf Koordinatenklicks ausweichen.

**Rate-Limit-Retry**

Es wurde ein Toolbar-Button `[data-testid="action-bar-retry"]` beobachtet, dessen `aria-label` beispielsweise `Retry: Usage limit reached. Resets at 12:00 PM.` enthielt. Ein einfacher `Retry`-Button gehört nicht automatisch zum Kontingent-Recovery. Nur eine ausdrücklich quota-/rate-limit-bezeichnete Retry-Aktion darf – nach separater Prüfung und gemäß `auto_click_quota_retry` – berücksichtigt werden.

### 4. Upgrade-Popups am Kontingentwechsel

Es sind zwei modale Varianten bekannt. Beide müssen durch Überschrift, Reset-/Kontingenttext und die zugehörigen Aktionen im selben Dialogcontainer eindeutig bestätigt werden.

**Variante A – klassischer Dialog**

- Überschrift: `Upgrade to keep chatting`.
- Text: `You hit your 5-hour message limit. It resets at ...`.
- Aktionen: native Buttons `Not now` und `Explore plans`.

**Variante B – Pro-Angebot mit Textlinks**

- Überschrift: `Keep chatting with Claude Pro`.
- Text: `Your free messages return at <Uhrzeit>, or keep going now with Pro.`. Die Uhrzeit ändert sich.
- `Upgrade to Pro` ist ein nativer Button.
- `See all plans` und `Not now` sind `role="button"`-Elemente (`Not now` trägt im beobachteten DOM `data-cds="TextLink"`). Es gibt in dieser Variante keinen nativen Not-now-Button.

Für beide Varianten verwendet der Watcher den semantischen Locator `get_by_role("button", name="Not now", exact=True)`. Damit muss nicht auf den konkreten HTML-Tag festgelegt werden, aber die Rolle und der exakte zugängliche Name bleiben erforderlich.

Sicherheitsregeln:

1. Nur eine der beiden ausdrücklich bekannten Kombinationen aus Dialogüberschrift, Quota-/Resettext und Aktionsnamen akzeptieren.
2. Alle Nachweise müssen innerhalb desselben sichtbaren Dialogcontainers liegen.
3. Ausschließlich das exakt benannte `Not now`-Element verwenden.
4. `Explore plans`, `Upgrade to Pro` und `See all plans` niemals anklicken.
5. Sichtbarkeit, Aktivierung und Playwright-Trial (`click(trial=True)`) für `Not now` prüfen; unmittelbar vor dem Klick den Dialog erneut lokalisieren.
6. Nach dem Klick prüfen, ob der Dialog verschwunden ist. Bei Misserfolg keinen wiederholten schnellen Klick ausführen.
7. Im `--dry-run` Dialog nur protokollieren, nicht schließen.
8. Dialogbehandlung muss vor der normalen Chat-Klassifizierung erfolgen, weil das Modal den darunterliegenden Chat überlagert.
9. Ein generischer Pro-Upsell ohne die passende Kontingent-/Resetmeldung wird nicht geschlossen.

Das Schließen mit `Not now` ist keine Zustimmung zu einem Upgrade. Alle Upgrade- und Tarifauswahlaktionen bleiben unberührt.

### 5. Rückfragen und Multiple-Choice

Claude kann vor oder während der Umsetzung Rückfragen stellen. Beispiele sind eine Frage mit nummerierten Optionen und einer letzten Freitextoption wie `Other`, `Something else`, `Sonstiges` oder `Freitext`.

- Der Zustand `NEEDS_USER` hat Vorrang vor Kontingentklicks und vor `DONE`.
- Der Watcher wählt niemals eine Option aus und gibt keinen Text ein.
- Hinweise können sichtbare Radio-/Checkbox-/Option-Controls, mehrere Listenoptionen und Frageformulierungen wie `Please choose`, `Which option`, `Would you like`, `Welche Option` oder `Bitte wähle` sein.
- Die gegenwärtige Erkennung ist heuristisch und arbeitet mit Text und sichtbaren Controls des letzten Assistant-Turns. Sie kann neue Claude-Komponenten oder anders formulierte Rückfragen übersehen. Bei Unsicherheit ist Pausieren sicherer als Fortsetzen.
- Bei einer erkannten Rückfrage Desktop-Benachrichtigung ausgeben und bis zur manuellen Antwort weiter pausieren.

### 6. Wann ist eine PR-Aufgabe wirklich fertig?

Ein reales Beispiel zeigte bereits vorhandene Patch- und PR-Body-Anhänge, während die letzte Antwort noch lautete: `870 schnelle Tests grün ... Jetzt die UI-Tests im Endzustand.` Das war ein Zwischenstand; Claude sollte nach Kontingentfreigabe weiterarbeiten. Daher gilt ausdrücklich:

**Patch + PR-Body allein bedeuten niemals `DONE`.**

Die derzeit konservative Abschlussregel verlangt standardmäßig:

- Patch-Anhang im letzten Assistant-Turn.
- PR-Body-Anhang (Markdown/Document) im letzten Assistant-Turn.
- `Download all`, sofern `completion_require_download_all=true`.
- Erkennbare finale Zusammenfassung, z. B. `Patch und PR-Text für #78 sind fertig` oder eine sinngleiche konfigurierte Formulierung.
- Mindestens `completion_min_sections` Abschnitte aus der konfigurierten Liste, standardmäßig `Umsetzung`, `Absicherung`, `Befehle`, `Reihenfolge der Tickets`.
- Kein aktives Kontingentbanner, keine offene Rückfrage und keine Generierung; `data-is-streaming` darf nicht `"true"` sein.

Beispiele:

- `Patchdatei und PR-Body wurden erstellt. Jetzt prüfe ich die Tests.` → kein `DONE`.
- `870 schnelle Tests grün. Jetzt die UI-Tests im Endzustand.` plus beide Dateien und Quota-Banner → `WAITING_FOR_QUOTA`, nicht `DONE`.
- `Patch und PR-Text für #78 sind fertig`, danach die abschließenden Abschnitte und Dateien, ohne Quota/Rückfrage/Generierung → kann `DONE` sein.

Die Erkennung des Abschlusstextes ist absichtlich nicht als beliebiges Schlüsselwort-Matching implementiert. Falls Claude seinen Antwortaufbau ändert, zuerst Beispieldaten sammeln und Tests ergänzen. `completion_sections` und `completion_min_sections` sind konfigurierbar; Anforderungen nicht nur deshalb lockern, damit der Watcher früher beendet.

### 7. Zustandspriorität und Sicherheitsinvarianten

Die wesentliche Priorität lautet:

1. `NEEDS_USER`: Rückfrage/Auswahl – keine automatische Interaktion.
2. `DONE`: Nur vollständig erkanntes PR-Paket und Abschlussbericht, ohne Quota, Rückfrage oder Generierung.
3. `QUOTA_UPGRADE_DIALOG`: Spezifisches 5-Stunden-Upgrade-Modal; ausschließlich `Not now`.
4. `QUOTA_READY` / `QUOTA_READY_RETRY`: Eindeutig aktivierte, spezifische Kontingentaktion; Stabilitätsprüfung und einmaliger Klick.
5. `WAITING_FOR_QUOTA`: Quota vorhanden, aber kein sicher anklickbarer Fortsetzungsbutton.
6. `WORKING`, `ARTIFACTS_PENDING_FINAL` oder `MONITORING` je nach aktuellem Inhalt.

Wichtige Invarianten für zukünftige Änderungen:

- Nie eine generische `Continue`- oder `Retry`-Schaltfläche außerhalb des passenden Kontextcontainers klicken.
- Nie `Explore plans` anklicken.
- Nie Multiple-Choice beantworten oder Freitext erfinden.
- Nie einen Zwischenstand wegen vorhandener Anhänge als fertig einstufen.
- Pro Kontingentzyklus höchstens eine Fortsetzungsaktion; erst nach erkanntem Zustandswechsel bzw. Verschwinden des Quota-Zustands zurücksetzen.
- Bei unklarem DOM, mehreren Kandidaten, Trial-Fehler oder nicht bestätigtem Folgezustand nicht klicken.
- Kein Klick per festen Bildschirmkoordinaten; DOM/Playwright ist die maßgebliche Schnittstelle.
- Im Dry-Run niemals Continue/Retry/Not-now-Klicks ausführen.

### 8. Diagnose und Entwicklungsablauf

Wenn das Log `MONITORING` meldet, obwohl im Browser ein Quota-Banner sichtbar ist, nicht sofort Selektoren ändern. Zuerst in der Chrome-Entwicklerkonsole prüfen, ob Banner und Button tatsächlich sichtbar sind und welche Attribute am Button und seinen Vorfahren stehen:

```javascript
const warning = [...document.querySelectorAll(
  '[data-testid="message-warning"]'
)].filter(e => e.getClientRects().length).at(-1);

const button = [...(warning?.querySelectorAll('button') || [])]
  .find(b => (b.innerText || '').trim() === 'Continue');

({
  warningFound: !!warning,
  warningText: warning?.innerText,
  buttonFound: !!button,
  disabled: button?.disabled,
  ariaDisabled: button?.getAttribute('aria-disabled'),
  triggerDisabled: !!button?.closest('[data-trigger-disabled]'),
  inertAncestor: !!button?.closest('[inert]'),
  pointerEvents: button && getComputedStyle(button).pointerEvents,
  visible: !!button && button.getClientRects().length > 0
});
```

Für einen Upgrade-Dialog Überschrift, Reset-Text und Aktionsnamen innerhalb desselben Dialogcontainers prüfen. Keine zufälligen dynamischen IDs aus dem DOM übernehmen.

Änderungen an der Erkennung sollten in dieser Reihenfolge erfolgen:

1. Den vom Benutzer beobachteten HTML-Fall als minimiertes Fixture festhalten (sensitive Chat-Inhalte entfernen).
2. Einen gezielten Unit-Test für den positiven Fall und mindestens einen negativen/mehrdeutigen Fall ergänzen.
3. `python -m py_compile app.py` und `.venv/bin/python -m pytest -q` ausführen.
4. Mit `./start.sh --dry-run` gegen die echte, manuell angemeldete Claude-Sitzung prüfen und die Logzeile kontrollieren.
5. Erst nach bestätigter Klassifizierung Normalbetrieb aktivieren.
6. Version und README aktualisieren, wenn sich Selektoren, Zustandsprioritäten, Konfigurationsschlüssel oder Sicherheitsinvarianten ändern.

Die aktuell mitgelieferte automatische Testsuite enthält 19 Unit-Tests in `tests/`. Ein erfolgreicher Unit-Testlauf beweist nicht, dass die aktuelle Live-Claude-Oberfläche unverändert ist; der Dry-Run gegen die echte Sitzung bleibt erforderlich.

### 9. Bekannte Grenzen und offene Entwicklungsaufgaben

- Claude.ai ist eine dynamische Webanwendung. Interne Attribute und DOM-Hierarchien können ohne Vorankündigung geändert werden.
- Die Frage-/Multiple-Choice-Erkennung ist heuristisch. Neue Beispiele für Karten, Buttons, Freitextoptionen und mehrsprachige Fragen sollten als Fixtures ergänzt werden.
- Die Abschlussprüfung hängt teilweise an Formulierungen und Abschnittsüberschriften. Eine zukünftige Verbesserung könnte eine strukturierte, aber weiterhin konservative Klassifikation ergänzen. KI darf höchstens eine zusätzliche Diagnose liefern, niemals allein einen Klick oder eine Antwort autorisieren.
- Nach einer Kontingentaktion sollte der Watcher den Übergang in einen neuen Assistant-Turn oder eine wieder aktive Generierung beobachten. Ein erfolgreich ausgelöster Klick ist noch kein Beweis, dass Claude tatsächlich fortgesetzt hat.
- Der Watcher arbeitet absichtlich nur in einem ausgewählten Claude-Tab. Vor dem Normalbetrieb sicherstellen, dass das richtige Issue und der richtige Chat geöffnet sind.
- Bei einem unerwarteten Zustand Diagnose protokollieren und pausieren; keine Fallback-Aktion mit Tastatur oder Bildschirmkoordinaten einführen.
