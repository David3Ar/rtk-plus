# rtk-plus – Entscheidungen und Fahrplan

Arbeitsstand des Forks. Was erledigt ist, steht im Git-Log (`git log v1.3.0..plus`).
Hier steht, **warum** es so gebaut ist und **was noch fehlt**.

## Entscheidungen

| Thema | Entscheidung |
|---|---|
| Basis | Upstream `v1.3.0` (Remote `upstream`, Branch `plus`). Build `--no-default-features`, also nur Apache-2.0-Teile. |
| Layout | Repo-Root ist der Upstream-Quellbaum. Alles Eigene liegt in `plus/`: `install.sh`, `skill/`, `compare/`, `docs/`, `legacy/`. |
| Filterwahl | Siehe Abschnitt „Filterregel“ (2026-12-17). Sie ersetzt die frühere Regel „unserer bleibt, wenn er mehr Information erhält“. |
| Ort der Filter | Alle Filter mit Messnachweis kommen nach Rust, einsortiert nach Tool-Familie (`src/cmds/<familie>/`). Eigene Filter von Usern sind TOML-Filter (upstream). |
| Testläufe | Ein Testaufruf soll zeigen, wie viele Tests liefen und ob alle grün sind. Grün heißt: eine Zeile mit den Zählern. Bei Fehlschlägen kommen Titel, Ort und Meldung jedes fehlgeschlagenen Tests dazu. Die Namen grüner Tests gehören nicht in die Ausgabe, außer der Aufruf fragt ausdrücklich danach (z. B. `pytest -v`). Die Rohausgabe bleibt über `rtk recall` erreichbar. |
| Nutzen vor Bau | Ein Filter oder Rewrite wird nur gebaut, wenn die Form im Alltag eines Agenten vorkommt (Standardaufruf, aktuelle Tool-Version). Gemessene Ersparnis an einer Form, die niemand aufruft, ist kein Grund. |
| Commits | Ein Commit pro Filter oder Familie, mit Präfix `plus(<name>)`. |
| Hook-Policy | Upstream-Rewrites bleiben aktiv. Unsere Filter ersetzen die gemessenen Formen. Die Sperrliste schaltet Upstream-Rewrites nur für Formen ab, die kein Agent im Alltag aufruft und bei denen upstream Prüfmarker verliert (Filterregel, Punkt 3). |
| Skill | Nur auf Aufruf durch den User (`disable-model-invocation: true`). Er erklärt zwei Dinge: wie man prüft, ob RTK aktiv ist, und wie man eigene Filter einbindet. |
| Eigene Filter | Upstreams TOML-Filter (`.rtk/filters.toml` oder global, Freigabe per `rtk trust`, SHA-256 pro Datei). Python ist gestrichen (2026-12-17): Alle Filter, die Zustand brauchen, sind in Rust, und TOML deckt Filter auf Zeilenebene ab. Ein `script`-Schlüssel (Ausgabe per stdin an `python3 -I`, Skript-Hash im Trust, fail-open) kommt erst, wenn ein echter Befehl mehrzeilige Blöcke, Zählen oder Parsen braucht. |

Gründe:
- Die Filter waren auf den Rust-Patch und den Python-Hook verteilt.
- Der Python-Hook kostet etwa 43 ms pro Bash-Aufruf. Eine Python-Route kostet etwa 50 ms zusätzlich.
- Upstream 1.3.0 verliert in 13 von 14 gemessenen Fällen Information (`plus/compare/results/`).

## Filterregel

Entschieden am 2026-12-17. Gilt für jeden Filter, eigene wie übernommene.

1. **Prüfmarker zuerst.** Pro Form (Befehl und Lage, z. B. `go test` rot, `find -type f`) wird vor jeder Messung festgelegt, was drin sein muss: Texte aus der nativen Ausgabe und der Exit-Code. Die Liste steht in `plus/compare/route_cases.py` und wird committet, bevor ein Kandidat gemessen ist. Nach der Messung werden Marker nicht angepasst.
2. **Sollausgabe.** Pro Form ist das Ziel die kürzeste Ausgabe, die alle Prüfmarker enthält und im Stil des Tools bleibt. Es wird nicht nach „kurz genug“ entschieden, es gibt keine Größengrenzen. Kürzen mit `rtk recall`-Hinweis ist erlaubt, solange alle Marker sichtbar sind.
3. **Weg dorthin.**
   - Erreicht upstream die Sollausgabe, nehmen wir upstream. Bei Gleichstand ebenso.
   - Kommt upstream nah dran, ergänzen wir upstreams Filter um das Fehlende (Beispiel pytest).
   - Überzeugt kein Kandidat, bauen wir einen eigenen Filter, der genau die Sollausgabe liefert.
   - Die Sperrliste (native Ausgabe) gibt es nur für Formen, die kein Agent im Alltag aufruft und bei denen upstream Marker verliert. Gesperrt wird nur nach Messung.
4. **Stil des Tools.** Kürzen und umformulieren ist erlaubt. Man muss aber erkennen, woher die Ausgabe kommt: Schlüsselwörter, Zeichen und Format kommen vom Tool (`--- FAIL:`, `failed | passed (N)`, `error[E0308]`). Erfundene Zeichen, die das Tool nie druckt, kommen nicht hinein.
   - Maßstab, erfüllt: `Vitest: 1 failed | 20 passed (21), 5 files, 136ms`. Eine eigene Zeile, aber mit vitests Vokabular.
   - Verstoß: upstreams `go test` mit `[FAIL] TestTable/sub_case_0`. Go druckt keine eckigen Klammern, `--- FAIL:` geht verloren.
5. **Zeiten** fallen weg, außer sie sind auffällig: Ein Test oder Paket mit 1 s oder mehr behält seine Zeit (`--- FAIL: TestX (2.31s)`).
6. **Messung** machen Sonnet-Subagents. Sie bauen, führen `routes.py`/`compare.py` aus und melden nur eine Tabelle: Form, Bytes je Kandidat, fehlende Marker, Stilverstöße, Abstand zur Sollausgabe.

## Stand

- **Teil A** (alter Rust-Patch → 1.3.0) ist fertig: runner (err/test/TAP/stderr), pytest, cargo test, eslint, wc und ls. `compare.py` besteht 17 von 17 Fällen.
- **Teil B** (Python-Routen → Rust) ist fertig. Alle Familien laufen über `src/core/prefix_codec/` (Codec und `run.rs`, ein Lauf-Helper mit Signal-Relay). `routes.py` besteht 31 von 31 Fällen. yarn und poetry sind lokal nicht installiert und nur per Unit-Test geprüft. Ergebnis: `plus/compare/results/routes-1.3.0-vs-plus.json`.
  - Entscheidungsregel bis 2026-12-17 (`routes.py`): Behält upstream alle Marker und den Exit-Code und ist nicht größer als unsere verlustfreie Route, nimmt rtk-plus upstream. Die Marker wurden dabei teils erst nach der Messung gesetzt. Seit 2026-12-17 gilt die Filterregel oben; alle Fälle werden danach neu bewertet (Phase 3).
  - Eigene Routen (Einstiege):
    - git status `--short`/`-sb` und `rg -n` in `cmds/git/exact_cmd.rs`
    - C/C++, make, ninja und `cmake --build` in `cmds/cpp/` (Fallback vor clap)
    - Gradle, tsc, `deno check`, `go build`/`go vet` und `ruff check --output-format concise` in ihren Upstream-Handlern
    - Gradle-Testläufe (`test`, `check`, `--tests`; Testlauf-Regel, 2026-12-16) in `cmds/jvm/test_report.rs`: grün eine Zeile (`Gradle test: 24 passed (BUILD SUCCESSFUL in 2s)`, 660 → 48 Bytes), rot jeder Fehlschlag mit Meldung und `at Datei:Zeile` (1062 → 417 Bytes). Gradle druckt weder die Zahl grüner Tests noch die Meldung (Standard-`exceptionFormat`), beides kommt aus den JUnit-XML-Reports, die dieser Lauf unter `build/test-results` geschrieben hat (nach Änderungszeit). Upstream (315 Bytes) verliert Meldung und Ort. Läuft der Test-Task nicht (`UP-TO-DATE`, `FROM-CACHE`), steht das in der Zeile.
    - `gradle build` und andere verlustfreie Gradle-Läufe, in denen Tests liefen (Testlauf-Regel, 2026-12-17): Hat der Lauf JUnit-XML-Reports geschrieben, gilt er als Testlauf und geht durch `test_report` (rot 1097 → 417 Bytes, grün 717 → 48), sonst bleibt er verlustfrei über den Codec (Compile-Fehler 3856 → 2935). Vorher war die verlustfreie Route rot größer als nativ (1149 gegen 1127) und ohne Meldung.
    - `vitest run` (Testlauf-Regel, 2026-12-16) ist ein eigener Filter über vitests Standard-Reporter in `cmds/js/vitest_cmd.rs` (`filter_vitest_default`), weil upstreams `--reporter=json` seit vitest 5 in eine Datei schreibt und rtk dann nur „All parsing tiers failed“ zeigt. Grün eine Zeile (`Vitest: 20 passed (20), 4 files, 100ms`, 221 → 39 Bytes), rot die Abschnitte `Failed Tests`/`Failed Suites`/`Unhandled Errors` wie vitest sie druckt (971 → 573 Bytes). In `route_cases.py` haben Testläufe `summary=True`: dort reicht „kept“.
    - Paket-Wrapper (`run build`/`run lint` bei npm/pnpm/yarn/bun, `pnpm build`/`pnpm lint`, `pnpm exec tsc`, `poetry run`/`uv run` mit ruff) über `plus_verbatim_route` in `lib.rs`, also vor clap
  - Bei upstream gelassen, weil upstream gemessen gleich gut oder besser ist (Bytes upstream gegen verlustfrei):
    - cargo check, clippy und build: 3435/1067/1624 gegen 3662/3667/1753
    - Maven: 3062 gegen 3451
    - `deno test`: 716 gegen 1807
    - `ruff check` ohne `concise`: 2271 gegen 9413
    - `go test` ohne `-v`: 506 gegen 589
    - `ctest` (Testlauf-Regel, 2026-12-16): grün 181 gegen 5285 (`ctest: 40/40 passed`), rot mit `--output-on-failure` 267 gegen 5432, mit Name und Ausgabe jedes Fehlschlags. Die verlustfreie ctest-Route ist entfernt.
    - `go test -v` (Testlauf-Regel, 2026-12-16): grün 33 gegen 880 (`Go test: 11 passed in 1 packages`), rot 506 gegen 1203 mit Name, `file:line` und Meldung jedes Fehlschlags
    - Test-Skripte (`npm test`, `npm run test`, `pnpm test`, `yarn test`, `bun run test`; Testlauf-Regel, 2026-12-17) in `cmds/packages/mod.rs`: npm-Kopf und Wrapper-Zeilen (`$ vitest run`, ELIFECYCLE, bun-/yarn-Trailer) fallen weg, der Rest geht durch den Vitest- oder `node --test`-Filter. Vitest rot 573 gegen 1005 Bytes, grün 39 gegen 243 (`Vitest: 20 passed (20), 4 files, …`), `pnpm test` 625 gegen 1088, `node --test` rot 590 gegen 1183. Andere Runner bleiben, wie sie drucken.
    - `ruff format --check` und `vite build`: gleiche Bytes, also kein Grund für eine eigene Route
    - Installs (`install`, `ci`, `sync`, `pip install`): Ihre Ausgabe ist Progress und Banner, die alte Route gab alles aus (`pnpm install`: 410 Bytes nativ gegen 41)
  - Ungemessen und deshalb bei upstream: `typecheck`-Skripte, pytest hinter `poetry run`/`uv run`, und formatändernde Flags (`tsc --pretty`, `tsc --build --verbose`, `vitest --color`, Gradle `-i`/`-d`/`-s`/`-S`).
  - Rewrites: Reviewte Formen gehen wörtlich an `rtk <cmd>`. In einer Pipe, mit Umleitung oder bei `exclude_commands` bleiben sie nativ, weil sonst das Dictionary im Ziel landen würde. `uv run` und `pnpm exec` behalten das Upstream-Rewrite des inneren Tools.
  - Angepasste Upstream-Tests, jeweils mit Begründung im Test:
    - `vitest run` wird mit `--bail 1` getestet
    - `npm/pnpm run lint`, `pnpm lint` und `pnpm build` laufen über die verlustfreie Route. Upstream schickt `npm run lint` an `rtk lint`, das eslint statt des Skripts startet (gemessen mit einem ruff-Skript: Exit 2 statt 1, Diagnosen weg).

## Nächste Schritte

1. **Phase 3, Routing**: Die Rewrites für C/C++, ninja, cmake, yarn- und poetry-Skripte sind mit Teil B gekommen.
   - `node --test` geht an `rtk test`, aber nur mit dem spec-Reporter (seit Node 23 der Standard, geprüft mit Node 24, 25 und 26). Ein Testlauf zeigt die Zähler in einer Zeile, bei Fehlschlägen dazu node's Abschnitt „failing tests“ mit Titel, Ort, Meldung und Stack-Zeilen außerhalb von node. Grüne Einzeltests und Suite-Überschriften fallen weg, Konsolenausgabe der Tests bleibt. Gemessen (`compare.py`): grün 972 → 56 Bytes, rot 1697 → 624 Bytes. Andere Reporter, `--test-reporter-destination` und `--watch` bleiben nativ. Ein früherer Ansatz (nur TAP, verlustfrei gefaltet, c8faf087) ist zurückgenommen, weil TAP seit Node 23 niemand mehr ohne Flag bekommt.
   - `cargo test` folgt der Testlauf-Regel: grün eine Zeile (`cargo test: 30 passed (2 suites, 0.00s)`, wie upstream), rot der Block jedes fehlgeschlagenen Tests und die Summe mit Fehlerzahl. Wiederholte Titel (`test x ... FAILED`, `failures:`, Namensliste) fallen weg, wenn der Block den Test schon nennt. Bei `--nocapture` gibt es keine Blöcke, dann bleiben sie. Cargo-Fortschritt auf stderr (`Compiling`, `Running`, `Doc-tests`) fällt weg, Warnungen, Panics und Testausgabe bleiben. Gemessen: grün 40 Bytes (upstream 40), rot 433 (upstream 442), `--nocapture` 472 (upstream verliert Name und Assertion).
   - pytest ist upstreams Filter mit vier Ergänzungen (Entscheidung 2026-12-16: upstream war kürzer und brauchte nur, was ihm fehlte): Skip-Gründe, wenn der Aufruf sie mit `-rs`/`-ra` verlangt; die Warnungszahl in der Summenzeile; ein `FAILED`/`ERROR`-Eintrag der Kurzübersicht entfällt, wenn sein Fehlerblock schon gezeigt wird; `E`- und Ortszeilen werden nie gekürzt, und Frames aus pytest, pluggy und der Standardbibliothek gelten nicht als Ort. Gemessen (upstream → rtk-plus): grün mit `-v` 27 → 27, rot mit `-ra` 404 (ohne Skip-Grund und Warnungszahl) → 394, Sammelfehler 451 (ohne `line 2`) → 382 Bytes.

   Phase 3 geht nach der Filterregel weiter. Neue Arbeit folgt ab jetzt der Regel, die Nachprüfung des Bestehenden kommt danach (Entscheidung 2026-12-17):
   1. **Sperrliste** (2026-12-17). Prüfmarker vor der Messung in `route_cases.py` (Familien `find`, `docker`), mit Begründung je Marker.
      - `docker ps` bleibt umgeschrieben, upstreams Filter ist ergänzt (`compact_ports` in `src/cmds/cloud/container.rs`): Ports laufender Container stehen als `host:container` (`[9000:9000]`), nur intern offene als Nummer (`[5432]`), IPv4/IPv6-Doppel fallen zusammen, keine Kürzung nach drei Ports. Upstream zeigte `127.0.0.1:9000->9000/tcp` und `9000/tcp` beide als `9000`. Marker (User-Entscheidung): ID, Name, Status-Anfang, Ports laufender Container; Image-Registry, Bind-Adresse und Ports gestoppter Container sind nicht nötig. Gemessen nativ / upstream / rtk-plus: `docker ps` 767 / 336 (LOST) / 337, `docker ps -a` 4622 / 1577 (LOST) / 1578. Offener Stilpunkt für die Nachprüfung: `[docker] 3 containers:` und die Klammern um Image und Ports druckt docker nie.
      - Fehler auf dem Weg, als Lehre: Zuerst war `docker ps` gesperrt, weil der Image-Marker zu streng war und die Sperre als Abkürzung genommen wurde. Bei einer Alltagsform wird der Filter repariert, nicht gesperrt (Filterregel, Punkt 3).
      - `find` bleibt bei upstream (User-Entscheidung): Die Gruppierung `dir/ a.py b.py`, das Präfix `...` und der relative Startpfad sind in Ordnung. Marker: jedes Unterverzeichnis und jeder Dateiname. Gemessen nativ / upstream: 2622 / 531, 3036 / 677, 3630 / 530 Bytes, alle Marker da. Die Sperrliste (`PLUS_BLOCKLIST` in `src/core/config.rs`) ist damit leer, der Mechanismus bleibt.
      - `tree` ist ungemessen (nicht installiert) und bleibt bis zur Messung bei upstream.
   2. **Nachprüfung offen:** Alles vor dem 2026-12-17 Gebaute oder Übernommene ist noch nicht nach der Filterregel geprüft. Das betrifft alle Fälle in `route_cases.py` und `compare.py` (Teil A, Teil B, Testläufe) und die Entscheidungen für upstream (`git log`/`diff`/`show`, cargo, Maven, `deno test`, vite, Installs). Vorgehen:
      - die Prüfmarker aller Fälle nach der Regel neu festlegen und committen, bevor gemessen wird
      - ein Sonnet-Subagent misst alle Familien neu (Marker, Stil, Bytes) und liefert die Abweichungen von der Sollausgabe
      - die Abweichungen beheben. Bekannt ist `go test`: upstream ersetzt `--- FAIL:` durch `[FAIL]`. Ziel sind `--- FAIL:`-Zeilen mit Ortszeilen und die Summe `FAIL pkg`/`ok pkg`.
   - `git log`, `git diff` und `git show` blieben am 2026-12-16 bei upstream, weil upstream die Größe bremst (10 Commits mit Hinweis, Diffs auf 500 Zeilen; nativ bis 248 KB an den letzten 12 Commits, upstream höchstens 22 KB).
2. **Phase 4** (erledigt 2026-12-17): eigene Filter über upstreams TOML-Filter. Der Skill erklärt Prüfmarker, Filter, Inline-Tests, `rtk trust` und den Routing-Check; das Skill-Beispiel ist in einem leeren HOME durchgespielt (ohne Trust übersprungen, nach `rtk trust` angewendet, `rtk verify` 1/1, Rewrite auf `rtk mytool`, Exit-Code erhalten). Kandidaten für einen `script`-Schlüssel: noch keine.
3. **Phase 5**: neu messen und installieren. Erst danach den Hook umstellen und die alten Pfade aufräumen, und beides nur nach Rücksprache:
   - `~/.local/share/rtk-codex`
   - `~/.codex/skills/rtk`
   - `~/.claude/skills/rtk`
   - der Eintrag in `~/.codex/hooks.json`

## Fallstricke

- Tests immer mit `cargo test --no-default-features -p rtk --no-fail-fast` laufen lassen. Ohne `--no-fail-fast` bricht cargo beim ersten fehlschlagenden Test-Binary ab.
- Tests nicht parallel zu einem Build starten. Der Watch-Test in `ng_build` läuft sonst in ein Timeout, obwohl er allein grün ist.
- Upstream behandelt toten Code als Fehler. Wer einen Filter ersetzt, muss die verwaisten Varianten und Hilfsfunktionen mitlöschen.
- Die alten Evidence-Skripte in `plus/legacy/scripts/` nicht unverändert starten, denn sie schreiben nach `~/.codex/skills/.issues/`.
- Referenzbäume für Vergleiche lassen sich bei Bedarf neu anlegen:
  - Upstream: `git worktree add /tmp/up v1.3.0`
  - alter Stand: `v1.0.1` plus `plus/legacy/patches/`
- Auf dem Entwicklungsrechner fehlen yarn und poetry. Für diese Familien gibt es nur Fixture-Tests.
