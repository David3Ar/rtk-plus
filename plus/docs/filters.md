# rtk-plus – Filter pro Befehl

Welcher Befehl welchen Filter bekommt, wo er im Code steht und was die Messung ergab.
Die Regeln dahinter stehen in [`regeln.md`](regeln.md). Messungen: `plus/compare/compare.py`
(Informationserhalt, 17 Fälle) und `plus/compare/routes.py` (Routen), Ergebnisse in
`plus/compare/results/`. Bytes sind als „nativ → rtk-plus“ oder „upstream gegen verlustfrei“ angegeben.

## Eigene oder erweiterte Filter

| Befehl | Ort | Verhalten | Gemessen |
|---|---|---|---|
| `rtk err`/`test`, TAP, stderr | runner | aus dem alten Rust-Patch portiert | `compare.py` |
| `cargo test` | upstream-Handler, erweitert | Testlauf-Regel: grün eine Zeile (`cargo test: 30 passed (2 suites, 0.00s)`, wie upstream), rot der Block jedes fehlgeschlagenen Tests und die Summe mit Fehlerzahl. Wiederholte Titel (`test x ... FAILED`, `failures:`, Namensliste) fallen weg, wenn der Block den Test nennt. Bei `--nocapture` gibt es keine Blöcke, dann bleiben sie. Cargo-Fortschritt (`Compiling`, `Running`, `Doc-tests`) fällt weg, Warnungen, Panics und Testausgabe bleiben. | grün 40 (upstream 40), rot 433 (upstream 442), `--nocapture` 472 (upstream verliert Name und Assertion) |
| pytest | upstreams Filter mit vier Ergänzungen | Skip-Gründe, wenn der Aufruf sie mit `-rs`/`-ra` verlangt; Warnungszahl in der Summenzeile; ein `FAILED`/`ERROR`-Eintrag der Kurzübersicht entfällt, wenn sein Fehlerblock schon gezeigt wird; `E`- und Ortszeilen werden nie gekürzt, Frames aus pytest, pluggy und Standardbibliothek gelten nicht als Ort | upstream → rtk-plus: grün mit `-v` 27 → 27, rot mit `-ra` 404 (ohne Skip-Grund und Warnungszahl) → 394, Sammelfehler 451 (ohne `line 2`) → 382 |
| `node --test` | `rtk test` | nur mit dem spec-Reporter (Standard seit Node 23, geprüft mit Node 24–26): Zähler in einer Zeile, bei Fehlschlägen node's Abschnitt „failing tests“ mit Titel, Ort, Meldung und Stack-Zeilen außerhalb von node. Grüne Einzeltests und Suite-Überschriften fallen weg, Konsolenausgabe bleibt. Andere Reporter, `--test-reporter-destination` und `--watch` bleiben nativ. Ein früherer TAP-Ansatz ist zurückgenommen, weil TAP seit Node 23 niemand ohne Flag bekommt. | grün 972 → 56, rot 1697 → 624 |
| `vitest run` | `cmds/js/vitest_cmd.rs` (`filter_vitest_default`) | eigener Filter über vitests Standard-Reporter, weil upstreams `--reporter=json` seit vitest 5 in eine Datei schreibt und rtk dann nur „All parsing tiers failed“ zeigt. Grün eine Zeile (`Vitest: 20 passed (20), 4 files, 100ms`), rot die Abschnitte `Failed Tests`/`Failed Suites`/`Unhandled Errors` wie vitest sie druckt | grün 221 → 39, rot 971 → 573 |
| Test-Skripte (`npm test`, `npm run test`, `pnpm test`, `yarn test`, `bun run test`) | `cmds/packages/mod.rs` | npm-Kopf und Wrapper-Zeilen (`$ vitest run`, ELIFECYCLE, bun-/yarn-Trailer) fallen weg, der Rest geht durch den Vitest- oder `node --test`-Filter. Andere Runner bleiben, wie sie drucken. | Vitest rot 1005 → 573, grün 243 → 39, `pnpm test` 1088 → 625, `node --test` rot 1183 → 590 |
| Gradle `test`/`check`/`--tests` | `cmds/jvm/test_report.rs` | grün eine Zeile (`Gradle test: 24 passed (BUILD SUCCESSFUL in 2s)`), rot jeder Fehlschlag mit Meldung und `at Datei:Zeile`. Gradle druckt weder die Zahl grüner Tests noch die Meldung (Standard-`exceptionFormat`), beides kommt aus den JUnit-XML-Reports, die dieser Lauf unter `build/test-results` geschrieben hat (nach Änderungszeit). Läuft der Test-Task nicht (`UP-TO-DATE`, `FROM-CACHE`), steht das in der Zeile. | grün 660 → 48, rot 1062 → 417 (upstream 315, ohne Meldung und Ort) |
| `gradle build` u. a. mit Testlauf | `cmds/jvm/test_report.rs` | hat der Lauf JUnit-Reports geschrieben, gilt er als Testlauf (wie oben), sonst verlustfrei über den Codec | rot 1097 → 417, grün 717 → 48, Compile-Fehler 3856 → 2935 |
| `eslint` | runner | Fundstellen mit Zeile:Spalte bleiben, `--format json` byte-gleich | `compare.py` |
| `wc`, `ls`/`ls -l` | upstream-Handler, ersetzt | Dateinamen mit Sonderzeichen bleiben erhalten | `compare.py` |
| `docker ps` | `compact_ports` in `src/cmds/cloud/container.rs` | upstreams Filter ergänzt: Ports laufender Container als `host:container` (`[9000:9000]`), nur intern offene als Nummer (`[5432]`), Bind-Adresse und `/tcp` fallen weg, `/udp` bleibt, IPv4/IPv6-Doppel fallen zusammen, keine Kürzung nach drei Ports. Gestoppte Container ohne Ports. Upstream zeigte `127.0.0.1:9000->9000/tcp` und `9000/tcp` beide als `9000`. Marker (User-Entscheidung): ID, Name, Status-Anfang, Ports laufender Container; Image-Registry, Bind-Adresse, Ports gestoppter Container nicht nötig. | nativ / upstream / rtk-plus: `docker ps` 767 / 336 (verliert Marker) / 337, `docker ps -a` 4622 / 1577 (verliert Marker) / 1578 |

## Verlustfrei durchgereicht

Hier verliert upstream gemessen Inhalte. Die Ausgabe geht verlustfrei (gefaltet über den
Codec in `src/core/prefix_codec/`, mit `run.rs` als Lauf-Helper mit Signal-Relay) an den Agenten.

| Befehl | Einstieg |
|---|---|
| `git status --short`/`-sb`, `rg -n` | `cmds/git/exact_cmd.rs` |
| C/C++-Compiler, make, ninja, `cmake --build` | `cmds/cpp/` (Fallback vor clap) |
| Gradle ohne Testlauf, `tsc`, `deno check`, `go build`/`go vet`, `ruff check --output-format concise` | jeweilige Upstream-Handler |
| `run build`/`run lint` bei npm/pnpm/yarn/bun, `pnpm build`/`pnpm lint`, `pnpm exec tsc`, `poetry run`/`uv run` mit ruff | `plus_verbatim_route` in `lib.rs`, vor clap |

`npm/pnpm run lint` läuft bewusst über das Skript: Upstream schickt `npm run lint` an `rtk lint`,
das eslint statt des Skripts startet (gemessen mit einem ruff-Skript: Exit 2 statt 1, Diagnosen weg).

## Bei upstream

Upstream ist hier gemessen gleich gut oder besser (Bytes upstream gegen verlustfrei):

| Befehl | Messung |
|---|---|
| `cargo check`/`clippy`/`build` | 3435/1067/1624 gegen 3662/3667/1753 |
| Maven | 3062 gegen 3451 |
| `deno test` | 716 gegen 1807 |
| `ruff check` ohne `concise` | 2271 gegen 9413 |
| `go test` | ohne `-v` 506 gegen 589; `-v` grün 33 gegen 880, rot 506 gegen 1203, mit Name, `file:line` und Meldung jedes Fehlschlags |
| `ctest` | grün 181 gegen 5285, rot mit `--output-on-failure` 267 gegen 5432, mit Name und Ausgabe jedes Fehlschlags |
| `ruff format --check`, `vite build` | gleiche Bytes |
| Installs (`install`, `ci`, `sync`, `pip install`) | Ausgabe ist Progress und Banner; verlustfrei wäre alles (`pnpm install` nativ 410 gegen 41) |
| `git log`/`diff`/`show` | upstream begrenzt die Größe (10 Commits mit Hinweis, Diffs auf 500 Zeilen): nativ bis 248 KB an den letzten 12 Commits, upstream höchstens 22 KB |
| `find` | User-Entscheidung: Gruppierung `dir/ a.py b.py`, Präfix `...` und relativer Startpfad sind in Ordnung. Marker: jedes Unterverzeichnis und jeder Dateiname. nativ / upstream 2622 / 531, 3036 / 677, 3630 / 530, alle Marker da |

Ungemessen und deshalb bei upstream: `tree`, `typecheck`-Skripte, pytest hinter
`poetry run`/`uv run` und formatändernde Flags (`tsc --pretty`, `tsc --build --verbose`,
`vitest --color`, Gradle `-i`/`-d`/`-s`/`-S`).

## Rewrites

- Reviewte Formen gehen wörtlich an `rtk <cmd>`. In einer Pipe, mit Umleitung oder bei
  `exclude_commands` bleiben sie nativ, weil sonst das Dictionary des Codecs im Ziel landen würde.
- `uv run` und `pnpm exec` behalten das Upstream-Rewrite des inneren Tools.
- Angepasste Upstream-Tests, jeweils mit Begründung im Test: `vitest run` wird mit `--bail 1`
  getestet; `npm/pnpm run lint`, `pnpm lint` und `pnpm build` laufen über die verlustfreie Route.
