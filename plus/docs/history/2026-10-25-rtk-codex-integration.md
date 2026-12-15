# RTK für Codex einrichten

Aktualisierung: Die folgende Abschaltung ist ein historischer Zwischenstand.
[Echte Filterreparaturen und selektiver Hook](2026-10-31-rtk-filter-repairs.md)
sind inzwischen installiert und geprüft; Live-Hook-Vertrauen bleibt separat.

Status: Am 2026-10-31 auf vollständige Ausgabe als Standard umgestellt; automatischer RTK-Hook entfernt
Datum: 2026-10-25

## Aktueller Stand 2026-10-31

Der breite Command-Audit bestätigte relevante Informationsverluste. Auf ausdrückliche
Priorität des Nutzers (Informationserhalt vor Einsparung) ist der automatische RTK-
Rewrite entfernt. Native Ausgabe/Bypass ist Standard; explizite Filter nur bei
validiertem Ausgabevertrag. Andere Hooks bleiben erhalten. Die folgende Einrichtung
vom 2026-10-30 dokumentiert den historischen Stand. Details: siehe
[Command-Audit](2026-10-31-rtk-command-audit.md).

## Ziel und vereinbarter Ablauf

- RTK möglichst umfassend in lokalen Codex-Projekten nutzen.
- Vor dem Schreiben eines Skills und vor Konfigurationsänderungen die Einrichtung gemeinsam im Interview planen.
- RTK auf ausdrücklichen Wunsch zunächst über Homebrew aktualisieren.

## Erledigt und geprüft

- Homebrew-Upgrade von RTK 0.49.0 auf 1.0.1 erfolgreich.
- `rtk --version`, `rtk hook --help`, `rtk git status` und `rtk gain` funktionieren.
- `rtk init --global --codex --dry-run` bietet jetzt die native Codex-Hook-Einrichtung an: `RTK.md`, Verweis in `AGENTS.md` und `hooks.json`.
- Telemetrie ist ausgeschaltet; die installierte Ausgabe hat keinen Telemetrie-Endpunkt.
- Kein RTK-Skill geschrieben und keine Codex-Hook-Konfiguration aktiviert.

## Umsetzung 2026-10-30

Der Nutzer hat die Einrichtung nach dem Vergleich mit KISS freigegeben.

- Kleiner Skill `rtk/SKILL.md`, mit globalem Verweis in `~/.codex/AGENTS.md`.
- Native `PreToolUse`-Integration in `~/.codex/hooks.json`: Matcher `Bash`,
  `/opt/homebrew/bin/rtk hook codex`, Timeout 5 Sekunden.
- RTK 1.0.1; Konfiguration in `~/Library/Application Support/rtk/config.toml`.
- Automatische Ausnahmen: cat, head, tail, curl. Exakte Diffs, JSON/NUL,
  maschinenlesbare Daten und vollständige Diagnose bewusst per `rtk bypass`.
- Recall SQLite, 30 Tage, 200 Einträge, 10 MiB pro Eintrag; Telemetrie aus.
  Ausgabelimits bleiben zunächst bei den Upstream-Defaults.
- Kein eigener DSH-Filter, keine universelle Rohdatenarchivierung behauptet.
- Ausschließlich den RTK-Datenordner als zusätzlichen workspace-write-Pfad in
  globaler Codex-Konfiguration eingetragen. Vorhandene globale Dateien gesichert.

## Verifikation

- `python3 rtk/scripts/check.py`: Umschreibung, vier Ausnahmen, kompletter
  Pipeline-Bypass, binäres stdout, getrenntes stderr und Exit 7 erhalten.
  Auch gefilterter fehlgeschlagener Test behält Diagnose und Exit 7.
- Der Ausnahme-Test schlug vor Installation erwartungsgemäß bei `cat` fehl.
- Skill-Metadaten, TOML-Dateien und Hook-JSON validiert.
- Neuer Prozess unter `codex sandbox -c 'sandbox_mode="workspace-write"'`
  kann `rtk gain --format json` mit der ergänzten Konfiguration ausführen.
- Diese laufende Session behält ihre alten Sandbox-Rechte. Direkte Statistik-
  Zugriffe scheitern hier weiterhin ohne Eskalation; kein RTK-Parserfehler.
- Noch offen: Nutzer bestätigt exakte Hook-Definition in Codex `/hooks`,
  danach neue/neu geladene Session und echter Bash-Aufruf. Standalone-Test
  bestätigt den Hook-Vertrag, nicht die Aktivierung im Desktop.

## Monitoring: geprüfter Integrationsvorschlag

Untersucht: `~/Projects/repos/codex-session-dashboard`, Issue
`issues/034-custom-usage-stats.md`, `web/usage-view.js`, `plugin/catalog.py`.
Custom Stats sind dort noch in Planung; keine set-stat-API vorhanden.
Dieser Auftrag prüft die mögliche Kennzahl; der Stats-Konfigurator und die
laufende Dashboard-Planung wurden nicht verändert.

Empfohlene Anzeige: **RTK-Ausgabereduktion** plus **Nachlesequote**, jeweils
mit Messumfang und Stichprobengröße; Filter-Fallbacks als ergänzende Zahl.
Keinen unbelegten Gut/Schlecht-Score oder willkürliche Ampel verwenden.

- Reduktion: `1 - SUM(output_tokens) / SUM(input_tokens)` aus RTK `commands`.
  Gewichtete Summen, kein Mittelwert einzelner Prozentwerte. Als Schätzung
  beschriften, keine Aussage über Rechnungsersparnis. Leerer/Null-Nenner ist
  nicht verfügbar. Bypass-Aufrufe sind gesondert zu behandeln.
- Nachlesequote: `SUM(recalls) / SUM(elisions)` aus `recall_stats`, getrennt
  nach Filter und Modus, nur bei positivem Nenner. SQLite-Recall misst erfasste
  Rückgriffe; manuelles Nachlesen fehlt. Viele Recalls sind Untersuchungsbedarf,
  kein automatischer Beweis schlechter Antworten. Null Recalls beweisen keine
  Vollständigkeit. Retention und Zählsemantik im Adapter berücksichtigen.
- Fallbacks: Einträge in `parse_failures`, nicht normale Bypass-Nutzung oder
  fehlgeschlagene Tests als RTK-Fehler zählen.
- Tatsächlich geprüftes DB-Schema: `commands` enthält KEINE Session-ID.
  `hook_decisions` enthält `session_id` und `tool_use_id`, aber keine
  Ausgabengrößen. `recall_stats` enthält Filter/Modus und kumulative Zähler,
  keine Session oder Zeitachse. Deshalb Reduktion/Nachlesequote zunächst nur
  **RTK lokal, alle erfassten Aufrufe**, nicht unter Sessionfiltern umetikettieren.
- Pro Session sind Hook-Entscheidungen messbar, aber ein Rewrite-Vorschlag ist
  kein Beweis einer erfolgreichen Ausführung. Echte Session-Ersparnis benötigt
  eine durchgehende ID-Verknüpfung bis zur erfassten Befehlsausgabe; CWD und
  Zeitnähe genügen bei parallelen Sessions nicht.

Kleinste spätere Dashboard-Erweiterung: lokaler, nur lesender RTK-Adapter,
Backend-Query und feste RTK-Zeile in Usage. Keine neue allgemeine Stats-API
nötig. Fehlende/gesperrte DB, Null-Nenner, gewichtete Summen, getrennte
Geltungsbereiche und Recall-Zählung mit Fixtures testen. Bestehende historischen
Zahlen enthalten Einrichtungs-/Testaufrufe und sind noch keine Praxisbewertung.
