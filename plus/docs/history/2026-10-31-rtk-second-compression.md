# RTK: stärkere Darstellung und Git/rg

Status: Abgeschlossen; geprüfter Release installiert, Git/rg live bestätigt
Datum: 2026-10-31

Nachtrag: Erkenntnisse, Reparaturen, Messgrenzen und Abnahmekriterien sind im
[Filterverträge und Erkenntnisse](../filter-contracts.md) dauerhaft im Skill festgehalten.
Der Skill verweist bei Änderungen und Erweiterungen darauf.

## Umsetzung

pytest gruppiert aufeinanderfolgende gleiche Datei-/Ergebnis-Präfixe. Jede
Testidentität, Reihenfolge und Prozentanzeige bleibt vorhanden. Diagnoseblöcke
werden nicht gruppiert. ESLint definiert wiederholte Regel-/Schweregrad-/Meldungs-
Kombinationen einmal und erhält jede einzelne Zeile:Spalte unter vollständigem
Dateipfad. Ohne Wiederholung bleibt das bisherige Format.

Die lokalen Git/rg-Adapter in rtk/scripts/exact_routes.py führen den Originalbefehl
exakt einmal aus. Ein lesbares RTK-PREFIX-v1-Wörterbuch ersetzt wiederholte Pfade;
expand() rekonstruiert stdout bytegenau. Keine Treffer- oder Dateilimits. stderr
und Exitcode bleiben vollständig. Ungültiges UTF-8, unbekannte Formate oder nicht
lohnende Kompression bleiben roh. Unicode-NEL/U+2028 bleiben Inhaltszeichen.

Automatisch freigegeben: git status --short / -sb und rg -n / --line-number,
optional -F/--fixed-strings und -i/--ignore-case. Alle übrigen Git-Befehle und
rg-Kontext-/Heading-/JSON-Formate bleiben nativ. Dies ist eine erste geprüfte
Abdeckung, keine pauschale Freigabe aller Upstream-Git-/rg-Filter.

## Messungen

Mit tiktoken o200k_base, Ausgabeinhalt ohne Nachrichten-/Befehlsoverhead:

| Fixture | Native Tokens | Neue Darstellung | Ersparnis |
|---|---:|---:|---:|
| pytest, 30 erfolgreiche Tests | 589 | 376 | 36,16 % |
| ESLint, 40 gleiche Diagnosen | 829 | 368 | 55,61 % |
| ESLint, zwei verschiedene Diagnosen | 72 | 71 | 1,39 % |
| Git, 30 Pfade mit gemeinsamem Verzeichnis | 360 | 299 | 16,94 % |
| rg, 90 Treffer in 30 Dateien | 1440 | 1130 | 21,53 % |

pytest vorher: 580 Tokens (1,53 %). Der neue ESLint-Wert bezieht sich bewusst
auf Wiederholungen; bei einzigartigen Meldungen gibt es keine solche Ersparnis.
Keine universellen Praxiswerte oder exakt abgerechneten GPT-6.1-Tokens behauptet;
der Tokenizer hat weiterhin keine GPT-6.1-Zuordnung.

## Prüfungen

Neue pytest-/ESLint-Regressionsfälle zuerst rot, anschließend 18 pytest- und
19 Lint-Modultests grün. Neun Release-Messfälle mit Inhaltsprüfungen bestanden. 13 lokale Hook-/Git-/rg-Tests grün, einschließlich
bytegenauer Rekonstruktion, unbekannter Formate, Sonderzeichen, Fehlercodes
und vollständigem stderr. Die Messung nutzt eingefrorene echte Ausgabe für
pytest/ESLint; alle Testnamen und sämtliche Diagnosen werden geprüft.
Git/rg-Messung prüft vollständigen Byte-Roundtrip, nicht nur Markerausschnitte.
Git und rg wurden in dieser Session zusätzlich ohne Wrapper-Präfix live auf dem
synthetischen /tmp/rtk-prefix-live-Fixture ausgeführt; die Wörterbuchdarstellung
kam tatsächlich über den Hook zurück. Keine Projekte des Nutzers ausgeführt.

Nachweise: [Rohdaten](../evidence/repairs-2026-10-31/second-pass/).
Source-Patch bleibt auf demselben Upstream-Commit reproduzierbar; Anwendbarkeit
auf sauberem Upstream geprüft. Homebrew bleibt separat. Dokumentierte globale
Summenzähler werden nicht als Session-Ersparnis ausgegeben.

Dokumentationsnachtrag: in FILTER_CONTRACTS.md umbenannt; FILTER_EXAMPLES.md
enthält wörtliche Vorher-/Nachher-Ausschnitte mit Links zu vollständigen Rohdaten.
