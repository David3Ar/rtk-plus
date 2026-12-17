# rtk-plus

**RTK, das nur kürzt, was man nicht braucht.**

rtk-plus ist ein Fork von [RTK](https://github.com/rtk-ai/rtk) auf Basis von **v1.3.0**.
RTK hängt sich als Hook in Coding-Agents wie Claude Code und Codex, schreibt Shell-Befehle um
(`git status` → `rtk git status`) und kürzt ihre Ausgabe, damit der Agent weniger Tokens liest.
rtk-plus folgt dabei einer Regel:

> **Erst die Information, dann die Ersparnis.** Fehlermeldungen, `Datei:Zeile`, Testnamen,
> Zähler und Exitcodes bleiben erhalten. Lieber 0 % sparen als eine Diagnose verlieren.

## Was anders ist als upstream RTK v1.3.0

Upstream fasst sehr aggressiv zusammen und verweist für den Rest auf `rtk recall`.
rtk-plus ersetzt die Filter, bei denen upstream gemessen Information verliert, und
übernimmt upstream überall dort, wo es gleich gut oder besser ist.

**Eigene oder erweiterte Filter** (gemessen auf identischen Testprojekten, `plus/compare/`):

| Befehl | Upstream 1.3.0 verliert | rtk-plus |
|---|---|---|
| `cargo test` mit Fehlschlag | Testname, Assertion, `--nocapture`-Ausgabe | erhalten |
| `pytest` (`-v`, Warnung/Skip, Collection-Fehler) | Testnamen, Warn- und Skip-Gründe, Zeilennummer | erhalten |
| `node --test` (TAP) | Fehlermeldung, expected/actual, Zähler | erhalten |
| vitest, auch hinter `npm test` und den test-Skripten von pnpm/yarn/bun | Fehlschläge (upstreams JSON-Reporter schreibt seit vitest 5 in eine Datei) | jeder Fehlschlag mit Titel, Ort, Meldung |
| Gradle `test`/`check`/`build` mit Testlauf | Fehlschläge | jeder Fehlschlag aus den JUnit-Reports |
| `eslint` | Fundstellen (Zeile:Spalte); `--format json` wird zur Zusammenfassung | erhalten, JSON byte-gleich |
| `npm/pnpm run lint` | startet eslint statt des Skripts | führt das Skript aus |
| `docker ps` | Port-Bindungen (`[9000]` statt `9000:9000`) | `host:container` |
| `wc`, `ls -l` mit Sonderzeichen im Namen | Dateinamen | erhalten |
| `rtk err make` / `clang++` | die eigentliche Fehlermeldung | byte-gleich |

**Verlustfrei durchgereicht**, weil upstream dort gemessen Inhalte verliert:
`git status --short`/`-sb`, `rg -n`, C/C++-Compiler, make/ninja, `cmake --build`, Gradle,
`tsc`/`deno check`, `go build`/`go vet`, `ruff check --output-format concise` und die
build/lint-Skripte von npm/pnpm/yarn/bun.

**Bei upstream geblieben**, weil gleich gut oder besser: `cargo build`/`check`/`clippy`, Maven,
`deno test`, `go test`, ctest, vite, `find`, Paket-Installs und alles, was oben nicht steht.

Wie ein Filter gewählt wird (Prüfmarker vor der Messung, kürzeste Ausgabe mit allen Markern,
Stil des Tools), steht als Filterregel in [`plus/docs/regeln.md`](plus/docs/regeln.md), die Entscheidung
pro Befehl mit Messwerten in [`plus/docs/filter.md`](plus/docs/filter.md).
Eine Nachprüfung aller bisherigen Filter nach dieser Regel läuft noch.

**Sonst anders:**
- gebaut als reine Apache-2.0-Edition, ohne die BUSL-1.1-Engine (`--no-default-features`),
- eigenes Installationsskript nach `~/.local/bin`, verträgt sich mit einem Homebrew-RTK.

## Einrichtung

Voraussetzungen: macOS oder Linux, `git`, Rust (`cargo`, z. B. über [rustup](https://rustup.rs)).

```sh
git clone https://github.com/David3Ar/rtk-plus.git && cd rtk-plus
plus/install.sh                # baut (~2 min) und installiert ~/.local/bin/rtk
rtk init -g --auto-patch       # globaler Hook für Claude Code
rtk init -g --codex            # globaler Hook für Codex (optional)
```

Liegt die Konfiguration nicht in `~/.claude` bzw. `~/.codex`, gibt man den Ordner per Variable an.
Dieselbe Variable gilt dann auch für `--show` und `--uninstall`:

```sh
CLAUDE_CONFIG_DIR=~/.claude-work rtk init -g --auto-patch   # Claude Code mit eigenem Konfig-Ordner
CODEX_HOME=~/.codex-work rtk init -g --codex                # Codex mit eigenem Konfig-Ordner
```

Der Hook sitzt global in der Agent-Konfiguration und greift bei **jedem** Shell-Befehl des
Agenten, in jedem Projekt. Der Agent muss davon nichts wissen und nichts aufrufen; ein Skill
ist dafür nicht nötig.

`~/.local/bin` muss im `PATH` vor einem anderen `rtk` stehen (z. B. `/opt/homebrew/bin`),
weil der Hook `rtk` über den `PATH` aufruft.

**Prüfen:**

```sh
rtk init --show      # [ok] bei Hook und settings.json
printf '%s' '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"git status"}}' | rtk hook claude
                     # erwartet: "command":"rtk git status"
```

**Update:** `git pull && plus/install.sh`. Die Hooks bleiben bestehen.
**Deinstallation:** `rtk init -g --uninstall` (und `--codex`), dann `plus/install.sh --uninstall`.

`plus/install.sh` ändert keine Agent-Konfiguration, das macht nur `rtk init`. Eine vorhandene
`~/.local/bin/rtk` wird zu `rtk.previous`, Build-Infos stehen in `~/.local/share/rtk-plus/build.json`.
Optionen: `--prefix DIR`, `--uninstall`.

## Benutzung

Nach der Einrichtung läuft alles automatisch. Bewusst **nicht** umgeschrieben werden
Pipes, Umleitungen, `;`/`&&`, `$(…)` und maschinenlesbare Ausgaben (`--json`, `--porcelain`, …).

| Bedarf | Befehl |
|---|---|
| Rohausgabe eines Befehls | `rtk bypass <befehl>` |
| Einen Aufruf nie umschreiben | `RTK_DISABLED=1 <befehl>` |
| Gekürzten Rest nachlesen | `rtk recall <hash>` (Hinweis steht in der Ausgabe) |
| Ersparnis und Verlauf | `rtk gain`, `rtk gain --history` |

Telemetrie ist ohne ausdrückliche Zustimmung aus (`rtk telemetry status`).

## Eigene Filter

Für Befehle ohne eingebauten Filter nimmt rtk TOML-Filter: global in
`~/Library/Application Support/rtk/filters.toml` (macOS) bzw. `~/.config/rtk/filters.toml`,
pro Projekt in `.rtk/filters.toml`.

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

Danach `rtk trust` ausführen; jede Änderung braucht ein neues `rtk trust`. Die Inline-Tests
laufen mit `rtk verify --filter mytool`, `RTK_TOML_DEBUG=1 rtk mytool …` zeigt, ob der Filter greift.
TOML-Filter arbeiten zeilenweise; mehrzeilige Blöcke, Zählen oder JSON können sie nicht.

Optional gibt es einen Skill (`plus/skill/rtk-plus/`, nur auf Aufruf mit `/rtk-plus`), der den
Agenten beim Prüfen der Installation und beim Anlegen eines Filters anleitet:
`plus/install.sh --skill claude|codex|all`.

## Aufbau des Repos

Der Repo-Root ist der Upstream-Quellcode (`src/cmds/<familie>/` = Filter pro Tool-Familie)
plus die rtk-plus-Commits auf Branch `plus`. Alles Zusätzliche liegt unter `plus/`:

```
plus/install.sh          Build und Installation
plus/compare/            Vergleich nativ / upstream / rtk-plus, Ergebnisse
plus/docs/               Regeln (regeln.md), Filter pro Befehl (filter.md), Entwicklung
                         (entwicklung.md), offene Arbeit (roadmap.md), Messdaten (evidence/)
plus/skill/rtk-plus/     optionaler Skill
plus/legacy/             Quelle der Portierung (wird entfernt)
```

## Entwicklung

```sh
cargo build --release --no-default-features              # Build
cargo test --no-default-features -p rtk --no-fail-fast   # Tests; nicht parallel zu einem Build
python3 -I plus/compare/compare.py REF_BIN "$PWD/target/release/rtk"   # Informationserhalt
python3 -I plus/compare/routes.py REF_BIN "$PWD/target/release/rtk"    # Routen
```

Upstream-Update: `git fetch upstream --tags && git rebase vX.Y.Z`, danach Tests und beide
Vergleiche. Die Upstream-Dokumentation steht unter [`docs/`](docs/) und auf
<https://github.com/rtk-ai/rtk>.

## Lizenz

Apache-2.0 wie der Upstream-Hook-Core ([LICENSE](LICENSE)). Die Verzeichnisse `engine/`
(BUSL-1.1) und `proxy/` stammen aus upstream und gehen nicht in die rtk-plus-Binary ein.
RTK © rtk-ai und Mitwirkende.
