# RTK: Live-Hook und gemessene Tokens

Status: Abgeschlossen; fünf automatische Routen live bestätigt, acht Messfälle bestanden
Datum: 2026-10-31

## Live-Nachweis

In Session `01a17373-5a96-7c02-b7bb-ab96aa5bb0dd` wurden gewöhnliche
`tools.exec_command`-Aufrufe ohne RTK-Präfix ausgeführt: wc, ESLint, cargo test,
pytest und node --test. Alle fünf zeigten die reparierte Formatter-Ausgabe:
wc mit Σ-Summe, ESLint mit vollständigen kompakten Diagnosen, Cargo mit PASS-Zeilen,
pytest mit kompakter Ergebniszeile, TAP ohne doppelte erfolgreiche Subtest-Header.
Die letzte TAP-Fehlerüberschrift und vollständige Assertion blieben erhalten.
Exitcodes waren 0/1 wie erwartet. Die tatsächlichen Tool-Rückgaben stehen in
[live-probes.json](../evidence/repairs-2026-10-31/live-probes.json).
Dieser Nachweis beruht auf Ausführung, nicht nur Konfiguration oder Standalone-Hook.
Keine Trust-Dateien bearbeitet und kein Trust-Bypass verwendet.

## Methode

`rtk/scripts/measure_tokens.py` erzeugt ausschließlich synthetische Fixtures.
Ein echter nativer Lauf wird mit stdout, stderr und Exitcode aufgezeichnet und
über ein temporäres ausführbares Replay in den installierten reparierten Filter
eingespeist. So verändern unterschiedliche Laufzeiten oder Prozess-IDs das
Ergebnis nicht. Für den normalen ESLint-Filter wird auch dessen internes JSON
eingefroren; der Vergleich erfolgt gegen die echte native lesbare Ausgabe.
Cargo wird vor Messbeginn kompiliert. Befehle echter Projekte werden nicht wiederholt.

Gezählt wird mit `tiktoken 0.14.0`, getrennt pro Stream und anschließend summiert.
Keine Byte/4-Schätzung, keine RTK-Summenzähler. Beide Stream-Inhalte sind als
Nachweise archiviert. Modellnachrichten, Tool-Umschläge, Befehlspräfixe, Hook-
Kontext und spätere erneute Kontextnutzung sind nicht Teil dieser Inhaltsmessung.
Der Tokenizer enthält keine Zuordnung für GPT-6.1; daher keine Behauptung exakt
abgerechneter Tokens des laufenden Modells. Zwei benannte Encodings erlauben
eine nachvollziehbare Messung und Sensitivitätskontrolle.

## Ergebnis mit o200k_base

| Synthetischer Fall | Native Tokens | Filter-Tokens | Gespart |
|---|---:|---:|---:|
| pytest: 30 erfolgreiche Testnamen | 589 | 580 | 1,53 % |
| pytest: Warnung, Skip, Assertion | 217 | 217 | 0 % |
| Cargo: 30 erfolgreiche Testnamen | 305 | 265 | 13,11 % |
| Cargo: nocapture-Assertion | 197 | 196 | 0,51 % |
| Node TAP: 30 Erfolge, 1 Fehler | 1391 | 1151 | 17,25 % |
| ESLint: vollständige lesbare Diagnosen | 72 | 71 | 1,39 % |
| ESLint JSON: exakte Streams | 211 | 211 | 0 % |
| wc: vollständige Dateinamen/Zähler | 19 | 14 | 26,32 % |
| **Summe** | **3001** | **2705** | **296 Tokens / 9,86 %** |

Diese Gewichtung gilt nur für diese acht Fixtures. Kein allgemeiner Praxiswert,
keine Rechnungsersparnis; die Untersuchung selbst kostet ebenfalls Kontext.
Die früheren Bytewerte überschätzten insbesondere die Tokenersparnis von ESLint.
Mit cl100k_base: 2985 → 2692, also 293 Tokens / 9,82 %.

## Informationserhalt

Alle acht Fälle bestanden; alle 30 erfolgreichen Testidentitäten wurden geprüft.
TAP wurde zeilenweise gegen die native Ausgabe verglichen, mit ausschließlich
der beabsichtigten Headerentfernung und Laufzeitnormalisierung. Sämtliche anderen
Zeilen, YAML-Fehlerdetails, Stacks, Zähler und Direktiven blieben erhalten.
Cargo-stderr wurde vollständig verglichen, unter Normalisierung von Laufzeit/PID;
pytest-Diagnosen vollständig unter Laufzeitnormalisierung. Bei ESLint wurden
alle JSON-Diagnosen gegen die lesbare Ausgabe geprüft: vollständiger Dateipfad,
Meldung, Regel, Schweregrad und Fundstelle. JSON-Streams waren bytegleich;
wc-Namen und alle Zähler sowie sämtliche Exitcodes stimmten überein.

Erste strengere Cargo-Prüfung schlug wegen unterschiedlicher nativer Prozess-IDs
fehl; der Diff zeigte dieselbe vollständige Assertion. Die endgültige Replay-
Messung beseitigt diese Messverzerrung. Kein Produktfehler dabei festgestellt.
Dies belegt die geprüften Ausgabeformate; unbekannte Formate bleiben weiterhin
auf vollständige Ausgabe angewiesen.

Reproduktion: tiktoken in einer isolierten Umgebung installieren, pytest/cargo/
node/eslint im PATH bereitstellen, dann
`python rtk/scripts/measure_tokens.py /tmp/rtk-live-token-measure`.
Der Ausgabepfad beeinflusst die absoluten Tokenzahlen. Der Build-Hash und die
benannten Encodings sind in [tokens.json](../evidence/repairs-2026-10-31/token-measurement/tokens.json)
festgehalten; benachbarte Dateien enthalten vollständige native/gefilterte Streams.

Offizielle Grundlage zur Tool-Abdeckung: [OpenAI Hooks](https://learn.chatgpt.com/docs/hooks)
bestätigt, dass Unified Exec als Bash gematcht und auch aus Code Mode umgeschrieben
wird. Der Live-Nachweis oben wurde unabhängig davon lokal ausgeführt.
