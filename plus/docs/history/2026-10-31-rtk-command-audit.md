# RTK: Command-Audit mit Luna und Sol

Aktualisierung: Die folgende Abschaltung ist ein historischer Zwischenstand.
[Echte Filterreparaturen und selektiver Hook](2026-10-31-rtk-filter-repairs.md)
sind inzwischen installiert und geprüft; Live-Hook-Vertrauen bleibt separat.

Status: Abgeschlossen; vollständige Ausgabe ist Standard
Datum: 2026-10-31

## Management-Ergebnis

**Informationserhalt geht vor Einsparung.** Fünf Luna-Subagents prüften 78
Vergleichsfälle in isolierten Fixtures. Drei Sol-Subagents überprüften Befunde,
setzten lokale Schutzmaßnahmen um und ergänzten Regressionstests. Auch bei
korrektem Exit-Code konnten relevante Informationen verschwinden. Deshalb ist
der automatische RTK-Rewrite entfernt; native Ausgabe bzw. `rtk bypass` ist der
Standard. Explizite verlustbehaftete Filter benötigen einen für den konkreten
Aufruf geprüften Ausgabevertrag. Eine Liste vermeintlich sicherer Programme
würde unbekannte Warnungen/Diagnoseformate nicht zuverlässig schützen.

Die installierten Upstream-Formatter wurden **nicht repariert**. Behoben ist
unser automatischer und angeleiteter Nutzungsweg: Er wendet diese Formatter
nicht mehr ungefragt an. Ein Recall-Hinweis gilt nicht als Ersatz für tatsächlich
gelesene relevante Informationen.

## Abdeckung

| Luna-Suite | Vergleichsfälle | Tatsächlich geprüfte Bereiche |
|---|---:|---|
| Shell | 19 | Git status/diff/log, Porcelain/NUL, rg Kontext/JSON/Counts/Fehler, find, ls, wc, Sonderzeichen in Dateinamen |
| JS/TS | 11 | npm Scripts, TypeScript, ESLint inkl. JSON, Prettier, Shell-Pipelines/pipefail |
| Sprachen/Compiler | 12 | pytest Fehler/Warnungen/Skips/Collection/Argumente, Cargo, Go, clang, ShellCheck |
| Java/C/C++ | 15 | javac, java Runtime-Fehler, C Warnungen/Fehler, C++ Typ-/Linker-/Assertion-Fehler, make |
| CLI | 21 | jq, JSON, curl gegen lokalen HTTP-Server, tar/unzip/zipinfo, diff, sed/awk/sort/uniq, ausgewählte synthetische env-Werte, ShellCheck, make |
| **Gesamt** | **78** | Native Aufrufe gegen explizite Filter oder Bypass, je nach verfügbarer Route |

Zwei Go-Fälle der ersten Runde waren zunächst wegen der Umgebung nicht fachlich
bewertbar. Sol prüfte sie separat mit lokalem temporärem Cache nach; Testassertion
und vet-Diagnose blieben erhalten. Diese Wiederholungen erhöhen die Zahl der
unterschiedlichen Vergleichsfälle nicht.

Maven, Gradle, CMake und CTest waren in der verwendeten Umgebung nicht verfügbar
und bleiben ungetestet. Keine Pakete installiert, keine externen Netzaufrufe,
keine echten Projekte verändert. Untersuchte Archive/HTTP-Antworten waren
synthetisch. Der HTTP-Server wurde beendet.

## Auffälligkeiten und lokale Lösung

| Beobachtung | Relevante Folge | Umsetzung/Prüfung |
|---|---|---|
| `rtk wc` verkürzt Dateinamen mit Leerzeichen | Zählwert wird einem falschen Namen zugeordnet | wc zusätzlich aus Rewrite ausgeschlossen; automatischer Rewrite insgesamt entfernt; bytegenauer Bypass-Test |
| `rtk ls` verkürzt Dateinamen mit Zeilenumbruch | Dateiname unvollständig | Native/Bypass als Standard, NUL-sichere Verarbeitung bei maschineller Enumeration |
| ESLint JSON wird Textzusammenfassung | JSON-Verarbeitung bricht, Detailfelder fehlen | Bypass-Regression prüft JSON, Regel und Fehlerzahl sowie identische Streams |
| ESLint-Übersicht verliert konkrete Fundstellen/Meldungen | Reparaturgrundlage fehlt | Diagnostik vollständig von Anfang an; bei bestehendem Summary nur tatsächliches Recall/Rohlog lesen |
| Cargo-Test mit `--nocapture` verliert Assertion/Panic-Kontext | Fehlerursache nicht sichtbar | Bypass-Regression prüft Testname, Assertion und Quelldatei |
| pytest verliert Warnung/Skip-Grund | Trotz Zählern fehlt entscheidender Kontext | Bypass-Regression prüft beide Inhalte |
| C++-Linker über `rtk err` verliert Symbolnamen | Unklar, welches Symbol fehlt | Bypass-Regression prüft fehlendes Symbol |
| make über `rtk err` verliert eigene Erfolg-/Fehlermeldung | Bedeutungsvolle Programmausgabe fehlt | Bypass-Regression mit identischem stdout/stderr und Fehlercode |
| javac über `rtk err` verliert Fehleranzahl | Vollständige Ergebniszusammenfassung fehlt | Compiler-Ausgabe nativ/Bypass, keine globale Freigabe für generischen err-Filter |
| `rtk diff` verliert Header/Hunk-Kontext | Kein vollständiger Patch/Review-Kontext | CLI-Fixture belegt bytegleichen `rtk bypass diff -u` |
| Go test/vet zunächst nicht bewertbar | Infrastrukturfehler statt fachlichem Test | Temporärer GOCACHE behebt den Testweg; Ursache im Standardcache bleibt ungeklärt |
| `rtk go vet` verschiebt stderr nach stdout | Stream-Semantik verändert | Native/Bypass bei Diagnosen und Verarbeitung; Inhalt blieb im Nachtest vorhanden |

Die früher bestätigte Node-TAP-Problematik bleibt durch dieselbe Regel abgedeckt:
kein generischer `rtk test`-Filter für TAP, vollständige Ausgabe von Anfang an.
Keine wiederholte Mutation und kein Test mit unbekannten Nebenwirkungen nur für
bessere Logs. Upstream-Probleme bleiben bei ausdrücklich aufgerufenen Filtern
reproduzierbar und werden nicht als dort behoben dargestellt.

## Installierte Änderung und Verifikation

- Ausschließlich `/opt/homebrew/bin/rtk hook codex` aus globalem `PreToolUse`
  entfernt. Vorher gesichert; andere CodeGraph-Lifecycle-Hooks erhalten.
- Globaler AGENTS-Verweis und RTK-Skill auf Informationserhalt/native Ausgabe
  umgestellt. wc-Ausnahme bleibt als zusätzliche Absicherung bestehen.
- `rtk/scripts/check.py`: prüft das Fehlen eines RTK-Command-Hooks, akzeptiert
  andere Integrationen, testet Binary-/wc-Bypass und fünf Diagnose-Fixtures.
- `rtk/scripts/diagnostic_checks.py`: C++-Linker, make, Cargo, pytest und ESLint
  JSON. Alle fünf tatsächlich ausgeführt, keine fehlenden Werkzeuge übersprungen.
- Skill-Metadaten validiert, Diff auf Whitespace geprüft.
- Dateiprüfung bestätigt Konfiguration, nicht den Zustand eines schon laufenden
  Codex-Prozesses. Hooks gegebenenfalls neu laden; native/Bypass-Anweisung gilt
  bereits. Keine universelle Verlustfreiheitsgarantie: Auch das umgebende Tool
  kann Ausgaben begrenzen. Trunkierung muss als Evidenzlücke behandelt werden.

## Interpretation und Usage

Kompressionswerte stehen nur ergänzend in den Rohdaten. Keine pauschale
Einsparungsquote über die gemischten Suites: Manche Fälle prüfen Bypass oder
unterschiedliche Formatter, nicht automatische Hook-Ausführung. Ebenso ist
korrekter Exit-Code kein Beweis vollständiger Diagnosen.

Nach Abschaltung automatischer Filter ist niedrige RTK-Nutzung beabsichtigt,
nicht automatisch eine Fehlfunktion. Monitoring muss Modus und Messumfang
anzeigen. Session-Ersparnisse sind weiterhin nicht belastbar aus globalen
RTK-Summenzählern ableitbar.

Usage-Snapshots: vor Start 77 %, vor Abschluss 79 % des Wochenlimits verbraucht.
Das Limit ist accountweit; die Differenz ist keine exakte Kostenabrechnung dieses
Audits und kann parallele Chats enthalten. Es wurde kein Reset ausgelöst.

## Nachweise und Reproduktion

- [Shell](../evidence/audit-2026-10-31/shell/findings.md)
- [JS/TS](../evidence/audit-2026-10-31/js/findings.md)
- [Sprachen/Compiler](../evidence/audit-2026-10-31/languages/findings.md)
- [Java/C/C++](../evidence/audit-2026-10-31/native/findings.md)
- [CLI](../evidence/audit-2026-10-31/cli/findings.md)
- [Sol: Informationsregeln](../evidence/audit-2026-10-31/information-fixes.md)
- [Sol: wc und Dateinamen](../evidence/audit-2026-10-31/shell/fix.md)
- [Sol: Diagnose-Regressionsprüfungen](../evidence/audit-2026-10-31/diagnostic-fixes.md)
- [Sol: Go-Umgebung](../evidence/audit-2026-10-31/languages/go-followup.md)

Jeder Suite-Ordner enthält results.json und einen reproduzierbaren Runner.
Temporäre Fixtures liegen unter `/tmp/rtk-luna-*`; dauerhafte Nachweise liegen
hier im Repository. Laufzeiten einzelner Durchläufe sind kein Benchmark.
