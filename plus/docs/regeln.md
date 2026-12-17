# rtk-plus – Regeln und Entscheidungen

Was für jeden Filter und jede Änderung an rtk-plus gilt. Welcher Befehl welchen Filter
bekommt, steht in [`filter.md`](filter.md), wie man daran arbeitet in [`entwicklung.md`](entwicklung.md).

## Grundsätze

| Thema | Entscheidung |
|---|---|
| Basis | Upstream `v1.3.0` (Remote `upstream`, Branch `plus`). Build `--no-default-features`, also nur Apache-2.0-Teile, ohne die BUSL-1.1-Engine. |
| Layout | Repo-Root ist der Upstream-Quellbaum. Alles Eigene liegt in `plus/`: `install.sh`, `skill/`, `compare/`, `docs/`, `legacy/`. |
| Filterwahl | Nach der Filterregel unten. |
| Ort der Filter | Filter mit Messnachweis sind in Rust, einsortiert nach Tool-Familie (`src/cmds/<familie>/`). Eigene Filter von Usern sind upstreams TOML-Filter. |
| Testläufe | Ein Testaufruf zeigt, wie viele Tests liefen und ob alle grün sind. Grün: eine Zeile mit den Zählern. Bei Fehlschlägen dazu Titel, Ort und Meldung jedes fehlgeschlagenen Tests. Namen grüner Tests nur, wenn der Aufruf ausdrücklich danach fragt (z. B. `pytest -v`). Die Rohausgabe bleibt über `rtk recall` erreichbar. |
| Nutzen vor Bau | Ein Filter oder Rewrite wird nur gebaut, wenn die Form im Alltag eines Agenten vorkommt (Standardaufruf, aktuelle Tool-Version). Ersparnis an einer Form, die niemand aufruft, ist kein Grund. |
| Hook-Policy | Upstream-Rewrites bleiben aktiv, unsere Filter ersetzen die gemessenen Formen. Die Sperrliste (`PLUS_BLOCKLIST` in `src/core/config.rs`) schaltet Rewrites nur für Formen ab, die kein Agent im Alltag aufruft und bei denen upstream Prüfmarker verliert (Filterregel, Punkt 3). Sie ist derzeit leer. |
| Skill | Optional und nur auf Aufruf durch den User (`disable-model-invocation: true`). Er erklärt, wie man prüft, ob RTK aktiv ist, und wie man eigene Filter einbindet. Für den Betrieb ist er nicht nötig, der Hook greift immer. |
| Eigene Filter | Upstreams TOML-Filter (`.rtk/filters.toml` oder global, Freigabe per `rtk trust`, SHA-256 pro Datei). Kein Python: Filter, die Zustand brauchen, sind in Rust, TOML deckt Filter auf Zeilenebene ab. Ein `script`-Schlüssel (Ausgabe per stdin an `python3 -I`, Skript-Hash im Trust, fail-open) kommt erst, wenn ein echter Befehl mehrzeilige Blöcke, Zählen oder Parsen braucht. |
| Commits | Ein Commit pro Filter oder Familie, Präfix `plus(<name>)`. Autor-Adresse ist die GitHub-noreply-Adresse, nie eine echte Mail (siehe `entwicklung.md`). |

Warum ein Fork statt des alten Aufbaus: Die Filter waren auf einen Rust-Patch und einen
Python-Hook verteilt. Der Python-Hook kostete etwa 43 ms pro Bash-Aufruf, eine Python-Route
etwa 50 ms zusätzlich. Upstream 1.3.0 verlor in 13 von 14 gemessenen Fällen Information
(`plus/compare/results/`).

## Filterregel

Gilt für jeden Filter, eigene wie übernommene.

1. **Prüfmarker zuerst.** Pro Form (Befehl und Lage, z. B. `go test` rot, `find -type f`) wird
   vor jeder Messung festgelegt, was drin sein muss: Texte aus der nativen Ausgabe und der
   Exit-Code, je mit einem Satz Begründung. Die Liste steht in `plus/compare/route_cases.py`
   bzw. `compare.py` und wird committet, bevor ein Kandidat gemessen ist. Nach der Messung
   werden Marker nur durch eine Entscheidung des Users geändert.
2. **Sollausgabe.** Ziel ist die kürzeste Ausgabe, die alle Prüfmarker enthält und im Stil des
   Tools bleibt. Es gibt kein „kurz genug“ und keine Größengrenzen. Kürzen mit
   `rtk recall`-Hinweis ist erlaubt, solange alle Marker sichtbar sind.
3. **Weg dorthin.**
   - Erreicht upstream die Sollausgabe oder ist gleichauf, nehmen wir upstream.
   - Kommt upstream nah dran, ergänzen wir upstreams Filter um das Fehlende (Beispiel pytest).
   - Überzeugt kein Kandidat, bauen wir einen eigenen Filter, der genau die Sollausgabe liefert.
   - Die Sperrliste (native Ausgabe) gibt es nur für Formen, die kein Agent im Alltag aufruft
     und bei denen upstream Marker verliert, und nur nach Messung. Eine Alltagsform wird
     repariert, nicht gesperrt. Beispiel: `docker ps` war kurz gesperrt, weil ein Image-Marker
     zu streng war; richtig war, upstreams Port-Darstellung zu reparieren.
4. **Stil des Tools.** Kürzen und umformulieren ist erlaubt, aber man muss erkennen, woher die
   Ausgabe kommt: Schlüsselwörter, Zeichen und Format kommen vom Tool (`--- FAIL:`,
   `failed | passed (N)`, `error[E0308]`). Zeichen, die das Tool nie druckt, kommen nicht hinein.
   - Erfüllt: `Vitest: 1 failed | 20 passed (21), 5 files, 136ms` – eine eigene Zeile, aber
     mit vitests Vokabular.
   - Verstoß: upstreams `go test` mit `[FAIL] TestTable/sub_case_0`. Go druckt keine eckigen
     Klammern, `--- FAIL:` geht verloren.
5. **Zeiten** fallen weg, außer sie sind auffällig: Ein Test oder Paket mit 1 s oder mehr
   behält seine Zeit (`--- FAIL: TestX (2.31s)`).
6. **Messung** machen Subagents (Sonnet). Sie bauen, führen `routes.py`/`compare.py` aus und
   melden nur eine Tabelle: Form, Bytes je Kandidat, fehlende Marker, Stilverstöße, Abstand
   zur Sollausgabe.
