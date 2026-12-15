# rtk-plus – Entscheidungen und Fahrplan

Arbeitsstand des Forks. Was erledigt ist, steht im Git-Log (`git log v1.3.0..plus`).
Hier steht, **warum** es so gebaut ist und **was noch fehlt**.

## Entscheidungen

| Thema | Entscheidung |
|---|---|
| Basis | Upstream `v1.3.0` (Remote `upstream`, Branch `plus`). Build `--no-default-features`, also nur Apache-2.0-Teile. |
| Layout | Repo-Root ist der Upstream-Quellbaum. Alles Eigene liegt in `plus/`: `install.sh`, `skill/`, `compare/`, `docs/`, `legacy/`. |
| Filterwahl | Pro Filter gilt: unserer bleibt nur, wenn er mehr Information erhält oder mehr abdeckt als Upstream. Sonst übernehmen wir Upstream. Nachweis über `plus/compare/`. |
| Ort der Filter | Alle Filter mit Messnachweis kommen nach Rust, einsortiert nach Tool-Familie (`src/cmds/<familie>/`). Python bleibt nur als Erweiterung für eigene Filter. |
| Commits | Ein Commit pro Filter oder Familie, mit Präfix `plus(<name>)`. |
| Hook-Policy | Upstream-Rewrites bleiben aktiv. Unsere Filter ersetzen die gemessenen Formen. Eine Sperrliste schaltet Upstream-Rewrites ab, die nachweislich Information verlieren. Die Sperrliste wird gegen 1.3.0 neu validiert (`plus/compare/blocklist/`). |
| Skill | Nur auf Aufruf durch den User (`disable-model-invocation: true`). Er erklärt zwei Dinge: wie man prüft, ob RTK aktiv ist, und wie man eigene Filter einbindet. |
| Python-Filter | Ein Manifest, global oder pro Projekt. Der Rust-Hook gleicht das argv-Präfix ab, rtk führt den Befehl aus und gibt die Ausgabe an ein `python3 -I`-Skript weiter. Freigabe per SHA-256 (`rtk trust`). Schlägt der Filter fehl, kommt die Rohausgabe durch (fail-open). |

Gründe:
- Die Filter waren auf den Rust-Patch und den Python-Hook verteilt.
- Der Python-Hook kostet etwa 43 ms pro Bash-Aufruf. Eine Python-Route kostet etwa 50 ms zusätzlich.
- Upstream 1.3.0 verliert in 13 von 14 gemessenen Fällen Information (`plus/compare/results/`).

## Stand

- **Teil A** (alter Rust-Patch → 1.3.0) ist fertig: runner (err/test/TAP/stderr), pytest, cargo test, eslint, wc und ls. `compare.py` besteht 14 von 14 Fällen.
- **Teil B** (Python-Routen → Rust) ist fertig. Alle Familien laufen über `src/core/prefix_codec/` (Codec und `run.rs`, ein Lauf-Helper mit Signal-Relay). `routes.py` besteht 29 von 29 Fällen. yarn und poetry sind lokal nicht installiert und nur per Unit-Test geprüft. Ergebnis: `plus/compare/results/routes-1.3.0-vs-plus.json`.
  - Einstiege: git/rg in `cmds/git/exact_cmd.rs`. C/C++, make, ninja, cmake und ctest in `cmds/cpp/` (Fallback vor clap). cargo, go, ruff, tsc, vitest, deno, Maven und Gradle in ihren Upstream-Handlern. Paket-Wrapper und `vite build` laufen über `plus_verbatim_route` in `lib.rs`, also vor clap.
  - Rewrites: Reviewte Formen gehen wörtlich an `rtk <cmd>`. In einer Pipe, mit Umleitung oder bei `exclude_commands` bleiben sie nativ, weil sonst das Dictionary im Ziel landen würde. `uv run` und `pnpm exec` behalten das Upstream-Rewrite des inneren Tools.
  - Angepasste Upstream-Tests, jeweils mit Begründung im Test:
    - `ruff check` wird mit `--fix` getestet
    - `vitest run` wird mit `--bail 1` getestet
    - `npm/pnpm run lint`, `pnpm lint` und `pnpm build` laufen über die verlustfreie Route
  - Entscheidung Installs: `install`, `ci`, `sync` und `pip install` bleiben bei den Upstream-Filtern. Ihre Ausgabe ist Progress und Banner. Die alte Route gab alles aus (`pnpm install`: 410 Bytes nativ gegen 41 bei upstream, Fehlermeldungen bleiben in beiden erhalten).
  - Offene Abwägung: Bei `cargo clippy` steht unsere exakte Route mit 3667 Bytes gegen 1067 Bytes „kept“ bei upstream.

## Nächste Schritte

1. **Phase 3, Routing**: Die Rewrites für C/C++, ninja, cmake, `vite build`, `npm test`, `pnpm test`, yarn- und poetry-Skripte sind mit Teil B gekommen. Es fehlt noch:
   - `node --test` (soll auf `rtk test node --test` gehen)

   Danach die Sperrliste anwenden. Sie ist gegen 1.3.0 validiert, Details in `plus/compare/blocklist/report.md`:
   - `git log`, außer mit `--oneline`, `-p`, `--stat`, `--format=` oder `--pretty=`: Subject wird gekürzt, Body und Trailer fehlen, Hash nur noch 7 Zeichen, keine E-Mail
   - `git diff`, außer mit `--stat`, `--name-only` oder `--name-status`: Patch-Header fehlen, der Patch ist nicht mehr anwendbar
   - `git show`, außer mit `--stat`, `--format=` oder `--pretty=`: Body und Patch-Header fehlen
   - `find`: absolute Pfade werden relativ
   - `docker ps`: Spalten COMMAND und CREATED fehlen, Host-Bindung der Ports fehlt
   - `tree`: vorsorglich gesperrt, weil ungetestet (tree ist nicht installiert)
2. **Phase 4**: `rtk custom` für Python-Filter, nach dem Design aus der Tabelle oben.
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
