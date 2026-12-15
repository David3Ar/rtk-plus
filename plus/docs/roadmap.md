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
- **Teil B** (Python-Routen → Rust) hat begonnen. `src/core/prefix_codec.rs` ist geschrieben, aber noch nicht in `src/core/mod.rs` registriert.

## Nächste Schritte

1. **Teil B, Codec**: `prefix_codec` registrieren und testen. Der Codec ist ein Port von `plus/legacy/scripts/prefix_output.py`. Der Go-Pattern nutzt Lookahead, das die `regex`-Crate nicht kann. Deshalb nimmt der Codec eine Split-Funktion statt eines Patterns.
2. **Teil B, Harness**: `plus/compare/routes.py` schreiben. Es vergleicht drei Varianten: native Ausgabe, die alte Python-Route und rtk-plus. Fixtures lassen sich aus `plus/legacy/scripts/*_checks.py` übernehmen.
3. **Teil B, Familien**: jede Familie einzeln portieren. Die Zulassungsregeln stehen in `plus/legacy/scripts/*_routes.py` und `package_args.py`.
   - git `status --short/-sb` und `rg -n`: eigener Header aus `exact_routes.py`
   - C/C++-Diagnosen (gcc, clang, cc, c++, g++, clang++)
   - make, gmake, ninja
   - cmake und ctest: Codec `RTK-CTEST-v1`
   - Maven und Gradle
   - vite build
   - tsc, vitest run, deno check und deno test
   - cargo build/check/clippy, go build/test/vet
   - ruff check und ruff format --check
   - npm, pnpm, yarn, bun, poetry, pip, uv: kleinster Kandidat aus `package_routes.py`
4. **Phase 3, Routing**: Upstream schreibt diese Formen bisher **nicht** um, wir müssen Rewrites ergänzen:
   - clang, ninja, `cmake --build`
   - `vite build`
   - `npm test/install/ci`, `pnpm test`
   - yarn, poetry
   - `node --test` (soll auf `rtk test node --test` gehen)

   Danach die Sperrliste anwenden. Sie ist gegen 1.3.0 validiert, Details in `plus/compare/blocklist/report.md`:
   - `git log`, außer mit `--oneline`, `-p`, `--stat`, `--format=` oder `--pretty=`: Subject wird gekürzt, Body und Trailer fehlen, Hash nur noch 7 Zeichen, keine E-Mail
   - `git diff`, außer mit `--stat`, `--name-only` oder `--name-status`: Patch-Header fehlen, der Patch ist nicht mehr anwendbar
   - `git show`, außer mit `--stat`, `--format=` oder `--pretty=`: Body und Patch-Header fehlen
   - `find`: absolute Pfade werden relativ
   - `docker ps`: Spalten COMMAND und CREATED fehlen, Host-Bindung der Ports fehlt
   - `tree`: vorsorglich gesperrt, weil ungetestet (tree ist nicht installiert)
5. **Phase 4**: `rtk custom` für Python-Filter, nach dem Design aus der Tabelle oben.
6. **Phase 5**: neu messen und installieren. Erst danach den Hook umstellen und die alten Pfade aufräumen, und beides nur nach Rücksprache:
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
