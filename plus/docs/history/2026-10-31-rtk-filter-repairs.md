# RTK: echte Filterreparaturen und selektive Integration

Status: Lokaler Release installiert und geprüft; fünf Routen inzwischen live bestätigt
Datum: 2026-10-31

Nachprüfung: [Live-Hook und tatsächliche Tokenzählung](2026-10-31-rtk-live-token-measurement.md)
bestätigt automatische Umschreibung aller fünf Routen. Acht Messfälle sparen
9,86 % Ausgabe-Tokens mit o200k_base, bei bestandenen Inhaltsprüfungen.

## Ergebnis

Die zwischenzeitliche vollständige Abschaltung aus dem Command-Audit ist abgelöst.
Drei Sol-Agents reparierten tatsächlich den RTK-Quellcode. Die Homebrew-Version
bleibt unverändert; der separate Build liegt unter
`~/.local/share/rtk-codex/rtk`, mit Binary- und Patch-Hashes in `build.json`.
Der selektive Python-Hook ist in `~/.codex/hooks.json` eingetragen. Andere Hooks
bleiben erhalten. Änderungen an globalen Dateien wurden vorher gesichert.

Automatisch vorgesehen sind direkte Aufrufe von pytest, cargo test, normalem
ESLint, wc und node --test. Ungeprüfte Befehle, komplexe Shell-Ausdrücke,
explizite ESLint-Formatter/Autofix und erkannte Maschinenformate bleiben nativ.
Ein neuer Hook muss gegebenenfalls unter `/hooks` geprüft und neu geladen werden;
Standalone-Tests beweisen nicht seine Aktivierung in einer laufenden Session.

## Tatsächliche Reparaturen

- pytest respektiert originale Argumente; Warnungen, Skip-/Xfail-Gründe,
  Assertions und Testnamen bleiben erhalten. Nur redundante Darstellung entfällt.
- Cargo behält Assertions, nocapture-Ausgaben, beliebig viele Fehler und sämtliche
  erfolgreichen Testnamen. stderr bleibt getrennt und vollständig; stdout wird
  nach Prozessende dargestellt.
- TAP entfernt ausschließlich unmittelbar doppelte Subtest-Überschriften bei
  gewöhnlichen erfolgreichen Tests. Ergebniszeilen, Namen, YAML-Diagnosen,
  Direktiven und Zähler bleiben erhalten. Unbekannte Reporter bleiben roh.
- ESLint behält sämtliche Fundstellen, Regeln, Schweregrade und Meldungen;
  explizite Formatter bleiben bytegetreu, unbekannte Formate fallen auf roh zurück.
- wc erhält vollständige Dateinamen mit Leerzeichen. ls maskiert problematische
  Namen und fällt bei Parserproblemen zurück, bleibt wegen anderer Inventarlimits
  aber außerhalb der automatischen Freigabe.
- Generisches err reicht Ausgabe unverändert durch: beliebige Diagnose lässt sich
  nicht zuverlässig anhand von Schlüsselwörtern reduzieren. Gemeinsames stderr
  wird nicht mehr gekappt. Unbekannte Testausgabe behält stdout, stderr und Exitcode.

## Messung am endgültigen Release

11/11 direkte Vergleichsfälle bestanden. Dies sind **Byte-Ersparnisse an Fixtures**,
keine gemessenen Modelltoken oder garantierte Rechnungseinsparungen.

| Fall | Native Bytes | Reparierte Bytes | Reduktion |
|---|---:|---:|---:|
| pytest verbose, alle 30 Namen | 2815 | 2680 | 4,8 % |
| pytest Warnung/Skip/Assertion | 1215 | 1215 | 0 % |
| Cargo nocapture-Assertion | 646 | 644 | 0,3 % |
| Cargo, alle 30 erfolgreichen Namen | 1119 | 948 | 15,3 % |
| Node TAP, 30 erfolgreich + 1 Fehler | 3615 | 2927 | 19,0 % |
| ESLint JSON | 882 | 882 | 0 % |
| ESLint lesbar | 299 | 264 | 11,7 % |
| wc mit vollständigen Dateinamen | 63 | 39 | 38,1 % |
| C++-Linker | 233 | 233 | 0 % |
| make-Fehler | 41 | 41 | 0 % |
| Unbekannter Reporter, getrennte Streams | 44 | 44 | 0 % |

Für exakte Fälle wurden beide Streams byteweise und Exitcodes verglichen; bei
formatierten Fällen relevante Marker, Testidentitäten und Exitcodes. Diese
gezielten Regressionen sind keine universelle Vollständigkeitsgarantie.

Weitere bestandene Agent-Prüfungen: 82 Cargo-, 17 pytest-, 18 ESLint-, 18 wc-
und 56 ls-Modultests. Die finale Runner-Prüfung umfasste 41 Integrationstests.
Lokal bestanden außerdem fünf Hook-Tests, die installierte Integrationsprüfung
mit fünf Diagnose-Fixtures sowie Skill-Metadatenprüfung.

## Reproduktion und Grenzen

- Patch: `rtk/patches/v1.0.1-information-preservation.patch`.
- Build: `sh rtk/scripts/build-local.sh`; prüft den gepinnten Commit und baut
  ohne optionale Engine. Patch-Anwendbarkeit auf sauberem Quellstand geprüft.
- Vergleiche: [verify.py](../evidence/repairs-2026-10-31/verify.py),
  [Rohresultate](../evidence/repairs-2026-10-31/verification.json).
  Der Vergleich benötigt die temporären Fixtures aus den dauerhaften Runnern
  des vorigen [Audits](2026-10-31-rtk-command-audit.md).
- Java, C, weitere CLI-Werkzeuge und noch ungeprüfte Formatter bleiben nativ;
  deren unmodifizierte Ausgabe ist keine behauptete RTK-Ersparnis.
- Tool-Trunkierung bleibt eine separate Evidenzlücke. Recall ersetzt keine
  bereits benötigte Diagnose; Mutationen werden zur Wiederherstellung nie wiederholt.
- Monitoring sollte Reduktion nur neben Filterversion, Fallzahl und bestandenen
  Informationserhalt-Prüfungen zeigen. Null Recalls beweisen keine Vollständigkeit.
  Session-Zuordnung der globalen RTK-Zähler ist weiterhin nicht belastbar.
