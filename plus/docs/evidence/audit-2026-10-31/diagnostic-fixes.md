# Diagnose-Erhalt: Integrationsregressionen

Status: abgeschlossen, 2026-10-31. Keine Änderung am RTK-Binary oder an dessen Filtern.

`rtk/scripts/check.py` prüft jetzt, dass `~/.codex/hooks.json` keinen
RTK-Kommandohandler enthält; andere Integrationen bleiben erlaubt. Der direkte
Aufruf von `rtk hook codex` bleibt als ausdrücklich separater Fähigkeitstest
erhalten. Er aktiviert keinen Hook und belegt keinen laufenden Codex-Zustand.
Die vorherigen Binärdaten-/Exit-7- und wc-Dateinamenregressionen bleiben erhalten.

Das zusammenhängende Modul `rtk/scripts/diagnostic_checks.py` ergänzt fünf kleine
native/BYPASS-Vergleiche. Alle Quellen, Build-Produkte und Testdateien liegen in
einem automatisch entfernten temporären Verzeichnis. Cargo läuft offline ohne
Abhängigkeiten; keine Installation und kein Netzwerk sind erforderlich. Fehlende
Werkzeuge werden ausdrücklich als SKIP ausgegeben.

| Fixture | Geprüfter Vertrag | Ergebnis lokal |
|---|---|---|
| C++ Linkerfehler | `CPP_LINK_MARKER` und Exit 1 in beiden Läufen | PASS |
| make-Fehler | `MAKE_FAIL_MARKER`, Exit 2, stdout/stderr bytegleich | PASS |
| Cargo `test -- --nocapture` | Testname, `assertion marker rust`, Quellort, Exit 101 | PASS |
| pytest mit Warnung und Skip | Warnungstext und Skip-Grund, Exit 0 | PASS |
| ESLint `--format json` | stdout/stderr bytegleich, gültige JSON-Liste, Regel `no-undef`, Fehlerzahl 1, Exit 1 | PASS |

Compiler- und Testrunnerausgaben können temporäre Linkerpfade, Build-Cache-Status
oder Laufzeiten enthalten. Dort werden die relevanten Diagnosen und Exits
verglichen; dies ist kein Anspruch auf vollständige Bytegleichheit.

Verifikation:

- Bestehendes `python3 rtk/scripts/check.py` vor der Änderung: PASS.
- Neues `rtk bypass python3 rtk/scripts/check.py`: alle fünf Fixtures PASS,
  kein SKIP; keine konfigurierte RTK-Automatik; Binär-/wc-Verträge PASS.
- Synthetische Hook-Konfiguration mit CodeGraph-Kommando: akzeptiert.
  Dieselbe Prüfung mit RTK-PreToolUse-Kommando: erwarteter AssertionError.
  Dafür wurde nur HOME auf ein temporäres Verzeichnis gesetzt; keine globale
  Konfiguration wurde durch diesen Test verändert.
- `python3 -m py_compile rtk/scripts/check.py rtk/scripts/diagnostic_checks.py`: PASS.
- `git diff --check`: PASS.

Verbleibend upstream: Explizites `rtk err` verliert in den dokumentierten Fällen
Linkersymbol und make-Stderr; `rtk cargo test` verliert Assertiondetails;
`rtk pytest` verliert Warnungs-/Skipdetails; `rtk lint --format json` ersetzt JSON
durch Text. Die bestehenden Audits dokumentieren außerdem Informationsverluste
bei wc, diff und weiteren CLI-/Shellfällen. Diese Filter wurden nicht repariert.
Der Schutz ist der vollständige Bypass-Standard mit deaktivierter Automatik.
Die kleinen Regressionen belegen diese Integrationsgrenzen, nicht die universelle
Verlustfreiheit von Filtern. Bereits geladene Hooks müssen in Codex separat
neu geladen/geprüft werden.
