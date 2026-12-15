# RTK-Regeln für Node-TAP und ESLint

Status: Abgeschlossen
Datum: 2026-10-31

## Auftrag und Änderung

Die Ergebnisse der Entwicklungscommand-Experimente in gezielte Regeln überführen.

- Node-TAP explizit per Bypass ausführen, auch bei vorgeschalteten Package-Skripten.
  Kein generisches `rtk test`; ein äußerer Bypass entfernt keine inneren Filter.
- ESLint-Kompaktausgabe als Übersicht verwenden. Vor Diagnose/Reparatur die
  Fundstelle, Regel und volle Meldung aus Recall/Rohlog lesen; JSON ist möglich.
- Ohne Recovery nur einen gezielten, nicht verändernden Raw-Lint-Check ausführen.
  Autofix niemals allein für bessere Logs wiederholen.
- Für direkte ESLint-Diagnose von Anfang an Bypass wählen.
- Keine globale Abschaltung von ESLint und keine neue Hook-Implementierung.

## Verifikation

- Grundlage: 15 dokumentierte Experimente vom 2026-10-30 einschließlich
  erfolgreicher Wiederherstellung der Node-/ESLint-Details per Recall.
- Node-TAP-Bypass mit bestehender synthetischer Fehlerfixture geprüft:
  Testname, Assertion-Meldung, Soll-/Istwerte und Exit-Code 1 erhalten.
- Skill-Metadaten validiert und Diff auf Whitespace geprüft.
