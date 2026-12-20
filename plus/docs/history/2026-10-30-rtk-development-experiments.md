# RTK: Entwicklungscommand-Experimente

Status: Abgeschlossen, 2026-10-30

## Methode

RTK 1.0.1, 15 synthetische Fälle in Python, JavaScript, TypeScript, Rust und Go. Jeder Fall wurde nativ und explizit über RTK ausgeführt. Keine Pakete installiert, keine echten Projekte verändert. Rust offline, Go ohne Proxy; Testfixtures ohne externe Abhängigkeiten. Cargo-/Go-Caches vor Messungen aufgewärmt. Finale Messung in frischer Codex-workspace-write-Sandbox mit funktionierendem Recall. Pytest-Plugin-Autoload deaktiviert, Ruff mit --isolated, ESLint mit Fixture-Konfiguration.

Gemessen: stdout+stderr, Exit-Codes und bewusst eingebaute Fehlermarker. Tabelle entfernt ANSI-Steuersequenzen vor dem Bytevergleich. Keine echten Modell-Tokens, Kosten- oder belastbaren Laufzeitbenchmarks. Positive Prozentwerte bedeuten weniger Ausgabe; negative mehr. Timing-Zahlen in den Daten sind einzelne Beobachtungen, kein Geschwindigkeitsnachweis.

| Fall | Nativ Bytes | RTK Bytes | Reduktion | Exit nativ/RTK |
|---|---:|---:|---:|---:|
| pytest-pass | 2815 | 27 | 99.0 % | 0/0 |
| pytest-fail | 3403 | 254 | 92.5 % | 1/1 |
| ruff-fail | 838 | 459 | 45.2 % | 1/1 |
| ruff-pass | 19 | 22 | -15.8 % | 0/0 |
| node-test-pass | 2902 | 101 | 96.5 % | 0/0 |
| node-test-fail | 3610 | 140 | 96.1 % | 1/1 |
| eslint-fail | 299 | 200 | 33.1 % | 1/1 |
| tsc-fail | 154 | 186 | -20.8 % | 1/1 |
| tsc-pass | 0 | 28 | nicht definiert | 0/0 |
| cargo-test-pass | 1119 | 40 | 96.4 % | 0/0 |
| cargo-test-fail | 1351 | 392 | 71.0 % | 101/101 |
| clippy-fail | 742 | 742 | 0.0 % | 101/101 |
| go-test-pass | 1760 | 33 | 98.1 % | 0/0 |
| go-test-fail | 1889 | 205 | 89.1 % | 1/1 |
| go-vet-fail | 71 | 71 | 0.0 % | 1/1 |

## Bewertung

- Alle 15 Exit-Codes stimmen zwischen nativ und RTK überein. Fehler blieben Fehler, Erfolg blieb Erfolg.
- pytest, Cargo-Test und Go-Test: Eingebaute Testnamen, Fehlermeldungen und Soll-/Istwerte bei Fehlschlägen vorhanden. Gute Kandidaten für Routinefilterung.
- Ruff: Regelcodes, Variablennamen und Fundstellen erhalten. Clippy und go vet: Diagnosen erhalten, in diesen kleinen Fällen keine Reduktion.
- TypeScript: beide Fehler TS2322 samt Datei/Position und Typkonflikt erhalten. Fehlerausgabe um 20,8 % größer, erfolgreicher leerer Output erhält 28 Bytes Bestätigung.
- ESLint: Regeln, Datei und Fehleranzahl bleiben; konkrete Variable/Fundstelle fehlen in der kompakten Ansicht. Recall liefert hier den vollständigen JSON-Output, einschließlich missingAmount sowie Zeile 2 / Spalte 13.
- Node-TAP über generisches `rtk test`: nur letzte fünf Summary-Zeilen plus Recall-Hinweis. Fehlertest und Assertion verschwinden; sogar die Testanzahl fehlt im Erfolgsfall. Der native Hook schreibt `node --test ...` in der geprüften Form ohnehin nicht um. Nicht manuell pauschal in `rtk test` verpacken.
- Beide untersuchten Recall-Hinweise funktionieren. Der erste ESLint-Fundstellencheck erwartete Textformat; korrekterweise ist das gespeicherte Format JSON. Der angepasste Check bestätigt line=2 und column=13.

## Management-Fazit und Monitoring

Gesamt: 20.972 sichtbare Rohbytes gegenüber 2.900 RTK-Bytes, also 86,2 % Reduktion. Zwei diagnostisch nötige vollständige Recalls liefern weitere 4.501 Bytes: zusammen 7.401 Bytes beziehungsweise etwa 64,7 % Reduktion. Das ist nur diese synthetische Mischung, keine Prognose für echte Projekte. Recall-Request-Tokens und Modellkosten sind nicht enthalten.

In zwei der neun absichtlich fehlschlagenden Fälle fehlten vorher ausgewählte Diagnoseinformationen in der Erstansicht. Das ist eine manuell überprüfte Fixture-Beobachtung, keine automatische allgemeine Qualitätsquote.

Empfehlung: spezielle Testfilter nutzen; Node-TAP nicht generisch filtern; ESLint nur als Übersicht mit gezieltem Recall oder raw bei der konkreten Reparatur. Kleine Ausgaben nicht zwanghaft komprimieren. Monitoring sollte Reduktion, Nachlesebedarf und erhaltene Diagnoseinformationen gemeinsam bewerten; keine Gut/Schlecht-Ampel allein aus der Einsparung.

## Artefakte

- Messdaten: [results.json](../evidence/experiments-2026-10-30/results.json)
- Recall-Prüfung: [recovery.json](../evidence/experiments-2026-10-30/recovery.json)
- Temporäre Fixtures, Skripte und vollständige synthetische Logs: `/tmp/rtk-dev-experiments/` (nicht dauerhaft garantiert).
- Bestehende RTK-Konfiguration und Dashboard nicht verändert. Automatische Hook-Aktivierung im Desktop wurde durch diese expliziten Wrapper-Tests nicht geprüft.
