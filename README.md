# rtk-plus

**RTK, das nur kürzt, was man nicht braucht.**

rtk-plus ist ein Fork von [RTK](https://github.com/rtk-ai/rtk). RTK hängt sich als Hook
in Coding-Agents wie Claude Code und Codex, schreibt Shell-Befehle um
(`git status` → `rtk git status`) und kürzt ihre Ausgabe, damit der Agent weniger
Tokens liest. rtk-plus folgt einer Regel:

> **Erst die Information, dann die Ersparnis.** Fehlermeldungen, `Datei:Zeile`, Testnamen,
> Zähler und Exitcodes bleiben erhalten. Lieber 0 % sparen als eine Diagnose verlieren.

## Warum ein Fork

Upstream RTK fasst sehr aggressiv zusammen und verweist für den Rest auf `rtk recall`.
Gemessen auf identischen Testprojekten (`plus/compare/`, Stand 2026-12-15):

| Fall | Upstream 1.3.0 verliert | rtk-plus |
|---|---|---|
| `cargo test` mit Fehlschlag | Testname, Assertion, `--nocapture`-Ausgabe | alles erhalten |
| `node --test` (TAP) | Fehlermeldung, expected/actual, Zähler | alles erhalten |
| `eslint` | Fundstellen (Zeile:Spalte); `--format json` wird zur Zusammenfassung | alles erhalten, JSON byte-gleich |
| `pytest -v`, Warnung/Skip, Collection-Fehler | Testnamen, Warn- und Skip-Gründe, Zeilennummer | alles erhalten |
| `rtk err make` / `clang++` | die eigentliche Fehlermeldung | byte-gleich |
| `wc`, `ls -l` mit Sonderzeichen im Namen | Dateinamen | alles erhalten |

Pro Filter gilt: **Ist Upstream gleich gut oder besser, nimmt rtk-plus die Upstream-Version.**
Eigene Filter bleiben nur mit Messbeleg.

## Status

Basis ist Upstream **v1.3.0**, gebaut als Apache-2.0-Edition (ohne BUSL-Engine).

| Baustein | Stand |
|---|---|
| Fork, Build, Installation, Skill | ✅ fertig |
| Vergleichs-Harness gegen Upstream (`plus/compare/`) | ✅ fertig |
| Informationserhaltende Filter: pytest, cargo test, TAP, eslint, wc, `ls -l`, err/stderr | ✅ auf 1.3.0 portiert (`compare.py`: 17/17) |
| Verlustfreie Routen aus der Codex-Phase, wo sie upstream schlagen (git status, rg, C/C++, make/ninja, `cmake --build`, Gradle, tsc/`deno check`, `go build`/`go vet`, `ruff check --output-format concise`, `build`/`lint`-Skripte von npm/pnpm/yarn/bun) | ✅ in Rust portiert (`routes.py`: 42/42, yarn/poetry lokal nicht messbar). Testläufe folgen der Testlauf-Regel (grün eine Zeile, rot jeder Fehlschlag mit Titel, Ort und Meldung): pytest, cargo test, `node --test` und vitest mit eigenen Filtern, auch hinter `npm test` und den test-Skripten von pnpm/yarn/bun, Gradle `test`/`check` und `build` mit Testlauf über die JUnit-Reports, `go test` und ctest bei upstream. cargo, Maven, `deno test`, vite und Installs bleiben bei upstream, weil upstream dort gemessen gleich gut oder besser ist |
| Sperrliste nach der Filterregel (Phase 3) | 🔶 `docker ps` mit vollen Port-Bindungen (`host:container`) statt Sperre, `routes.py` docker 2/2. `find` vorerst nativ, Entscheidung über die Marker offen. `tree` ungemessen, bleibt bei upstream |
| Nachprüfung der bisherigen Filter nach der Filterregel (Prüfmarker, Stil des Tools) | ⏳ offen, nach der Sperrliste |
| Eigene Python-Filter (`rtk custom`) | ⏳ geplant |

Entscheidungen, offene Schritte und Fallstricke: [`plus/docs/roadmap.md`](plus/docs/roadmap.md).

## Installation

Voraussetzungen: macOS oder Linux, `git`, Rust (`cargo`, z. B. über [rustup](https://rustup.rs)).

```sh
git clone <dieses-repo> ~/Projects/repos/rtk-plus
cd ~/Projects/repos/rtk-plus
plus/install.sh --skill claude        # baut (~2 min) und installiert ~/.local/bin/rtk
rtk init -g --auto-patch              # Hook für Claude Code
rtk init -g --codex                   # Hook für Codex (optional)
rtk init --show                       # prüfen
```

`plus/install.sh` …
- baut mit `cargo build --locked --release --no-default-features`,
- installiert nach `~/.local/bin/rtk`. Eine vorhandene Datei dort wird zu `rtk.previous`.
- schreibt `~/.local/share/rtk-plus/build.json` mit Version, Commit und SHA-256,
- warnt, wenn `rtk` im `PATH` auf eine andere Installation zeigt (z. B. Homebrew),
- ändert **keine** Agent-Konfiguration. Hooks richtet nur `rtk init` ein.

| Option | Wirkung |
|---|---|
| `--prefix DIR` | installiert nach `DIR/bin/rtk` statt `~/.local/bin/rtk` |
| `--skill claude\|codex\|all` | kopiert den Skill nach `$CLAUDE_CONFIG_DIR/skills` bzw. `$CODEX_HOME/skills` (Standard `~/.claude`, `~/.codex`) |
| `--uninstall` | entfernt Binary, `build.json` und mit `--skill` den Skill, stellt `rtk.previous` wieder her |

**Neben Homebrew-RTK:** `~/.local/bin` muss im `PATH` vor `/opt/homebrew/bin` stehen.
Die Hooks rufen `rtk` über den `PATH` auf. Alternativ: `brew uninstall rtk`.

**Update:** `git pull && plus/install.sh`. Die Hooks bleiben bestehen.

**Deinstallation:** `rtk init -g --uninstall` (und `--codex`), dann `plus/install.sh --uninstall --skill all`.

## Prüfen, ob es läuft

| Frage | Befehl | Erwartung |
|---|---|---|
| Welche Binary? | `command -v rtk; cat ~/.local/share/rtk-plus/build.json` | `~/.local/bin/rtk`, Datei vorhanden |
| Hook eingerichtet? | `rtk init --show` | `[ok]` bei Hook und settings.json |
| Hook intakt? | `rtk verify` | keine Integritätsfehler |
| Umschreibung korrekt? | `printf '%s' '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"git status"}}' \| rtk hook claude` | `"command":"rtk git status"` |
| Im Agent live? | `rtk gain --history` vor und nach einem `git status` des Agents | neuer Eintrag |

Der Skill `/rtk-plus` lässt den Agenten genau diese Prüfung durchführen.

## Benutzung

Nach `rtk init` passiert alles automatisch. Bewusst **nicht** umgeschrieben werden
Pipes, Umleitungen, `;`/`&&`, `$(…)` und maschinenlesbare Ausgaben (`--json`, `--porcelain`, …).

| Bedarf | Befehl |
|---|---|
| Rohausgabe eines Befehls | `rtk bypass <befehl>` |
| Einen Aufruf nie umschreiben | `RTK_DISABLED=1 <befehl>` |
| Gekürzten Rest nachlesen | `rtk recall <hash>` (Hinweis steht in der Ausgabe) |
| Ersparnis und Verlauf | `rtk gain`, `rtk gain --history` |

Telemetrie ist ohne ausdrückliche Zustimmung aus (`rtk telemetry status`).

## Eigene Filter

### TOML-Filter (verfügbar)

Für Regeln auf Zeilenebene, also Zeilen behalten, entfernen oder ersetzen und Anfang oder Ende abschneiden.
Global in `~/Library/Application Support/rtk/filters.toml` (macOS) bzw.
`~/.config/rtk/filters.toml`, pro Projekt in `.rtk/filters.toml`.

```toml
schema_version = 1

[filters.mytool]
description = "mytool: nur Ergebniszeilen"
match_command = "^mytool\\b"
keep_lines_matching = ["^RESULT", "error", "warning"]
on_empty = "mytool: keine Ergebnisse"

[[tests.mytool]]
name = "behält Ergebnisse"
input = "noise\nRESULT 42\n"
expected = "RESULT 42\n"
```

Danach `rtk trust` ausführen. Erst dann wird der Filter angewendet, und jede Änderung braucht
ein neues `rtk trust`, weil es auf dem SHA-256 der Datei basiert. Die Inline-Tests einer Projektdatei
laufen mit `rtk verify --filter mytool`. Einen globalen Filter prüft man durch Vergleich von
`rtk mytool …` mit `rtk bypass mytool …`.
Bevor du filterst: [Filterverträge](plus/docs/filter-contracts.md). Sie legen fest, was immer erhalten bleiben muss.

### Python-Filter (geplant)

Für Ausgaben, die man parsen muss, etwa zum Gruppieren, Zählen oder für mehrzeilige Einträge. Geplanter Aufbau:

- Ein **globales Manifest** ordnet einem Argument-Präfix (z. B. `["foo", "build"]`) ein
  Python-Skript zu. Projektordner werden nie gelesen.
- Der Rust-Hook prüft das Manifest. Nur bei einem Treffer startet überhaupt Python, sonst gibt es keinen Overhead.
- **rtk führt den Befehl selbst aus.** Das Skript bekommt nur die Ausgabe auf stdin und gibt
  Text zurück. Es kann weder den Befehl noch den Exitcode ändern.
- Python läuft mit `-I`, damit keine Module aus dem Arbeitsordner geladen werden. Bei Absturz, Timeout oder ungültiger
  Ausgabe sieht der Agent die Rohausgabe.
- Wie bei TOML-Filtern: SHA-256-Trust für Manifest und Skripte, jede Änderung muss neu bestätigt werden.
  Das schützt vor untergeschobenen Filtern, ist aber keine Sandbox.

Verfügbar, sobald `rtk custom --help` funktioniert.

## Der Skill

`plus/skill/rtk-plus/SKILL.md` wird **nur auf Aufruf** geladen (`/rtk-plus` in Claude Code,
`disable-model-invocation: true`). Er erklärt dem Agenten zwei Dinge: wie er prüft, ob RTK
aktiv ist, und wie man einen eigenen Filter anlegt. Installation über `plus/install.sh --skill …`.

## Aufbau des Repos

Der Repo-Root ist der unveränderte Upstream-Quellcode (`src/cmds/<familie>/` = Filter pro
Tool-Familie). Alles, was rtk-plus ergänzt, liegt unter `plus/`, damit Upstream-Updates
konfliktarm bleiben.

```
src/, tests/, …          Upstream RTK + rtk-plus-Commits auf Branch `plus`
plus/install.sh          Build und Installation
plus/skill/rtk-plus/     Skill (nur auf Aufruf)
plus/compare/            Vergleich nativ / Referenz-Binary / neue Binary, Ergebnisse
plus/docs/               Fahrplan (roadmap.md), Filterverträge, Beispiele, Entstehung (history/), Messdaten (evidence/)
plus/legacy/             Quelle der Portierung: alter v1.0.1-Patch und Python-Routen
                         (wird nach erfolgreichem Port entfernt)
```

## Entwicklung

```sh
cargo build --release --no-default-features          # Build
cargo test --no-default-features -p rtk --no-fail-fast   # alle Tests; nicht parallel zu einem Build
python3 -I plus/compare/compare.py REF_BIN target/release/rtk   # Informationserhalt prüfen
```

Neuer oder geänderter Filter:
1. Fall mit Pflicht-Markern in `plus/compare/compare.py` ergänzen.
2. Filter in `src/cmds/<familie>/` ändern und Rust-Tests ergänzen.
3. `compare.py` muss für rtk-plus bestehen. Gewinnt Upstream oder ist gleich gut, bleibt Upstream.
4. Ein Commit pro Filter.

Upstream-Update:

```sh
git fetch upstream --tags
git rebase vX.Y.Z           # Branch `plus`; Konflikt in README.md → rtk-plus-Version behalten
cargo test --no-default-features -p rtk && python3 -I plus/compare/compare.py …
```

Die Upstream-Dokumentation (alle Befehle, Agents, Konfiguration) steht unter [`docs/`](docs/)
und auf <https://github.com/rtk-ai/rtk>.

## Lizenz

Apache-2.0, wie der Upstream-Hook-Core ([LICENSE](LICENSE)). rtk-plus wird ohne die
BUSL-1.1-lizenzierte Engine gebaut (`--no-default-features`). Die Verzeichnisse `engine/` und
`proxy/` stammen aus Upstream und gehen nicht in die Binary ein.
RTK © rtk-ai und Mitwirkende.
