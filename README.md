# rtk-plus

[![Release](https://img.shields.io/github/v/release/David3Ar/rtk-plus?sort=date)](https://github.com/David3Ar/rtk-plus/releases)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Upstream](https://img.shields.io/badge/upstream-RTK_v1.4.0-informational)](https://github.com/rtk-ai/rtk/releases/tag/v1.4.0)

[RTK](https://github.com/rtk-ai/rtk) rewrites a coding agent's shell commands (`git status` →
`rtk git status`) and condenses their output to save tokens. rtk-plus is RTK v1.4.0 with filters
that keep what the agent needs to act on a result: test names, assertion messages, `file:line`.
Output that RTK passes through at full size (`git status`, `rg`, build and lint diagnostics) is
compressed losslessly.

> [!NOTE]
> **Staging fork.** Every change is measured here and proposed to RTK as a pull request; once RTK
> takes it, rtk-plus drops it. rtk-plus changes filters and their routing only: hooks, `rtk init`
> and custom filters are RTK's, except that rtk-plus sends no telemetry, so `rtk init` doesn't
> ask about it.

## Install

All agents share one binary, which the first run installs to `~/.local/bin/rtk`. **Each run sets
up one agent**: its hook and `RTK.md`.

<br />

### Claude Code

<!-- install:begin claude (written by plus/release.sh) -->
```sh
curl -fsSLo /tmp/rtk-plus-install.sh https://github.com/David3Ar/rtk-plus/releases/download/plus-v1.4.0.3/install.sh
echo "a3ea7875423d29fc0d818e8872d36291cdf8a4656bc04def49f3c60763db1ffb  /tmp/rtk-plus-install.sh" | shasum -a 256 -c - && RTK_AGENT=claude sh /tmp/rtk-plus-install.sh
```
<!-- install:end -->

### Codex

<!-- install:begin codex (written by plus/release.sh) -->
```sh
curl -fsSLo /tmp/rtk-plus-install.sh https://github.com/David3Ar/rtk-plus/releases/download/plus-v1.4.0.3/install.sh
echo "a3ea7875423d29fc0d818e8872d36291cdf8a4656bc04def49f3c60763db1ffb  /tmp/rtk-plus-install.sh" | shasum -a 256 -c - && RTK_AGENT=codex sh /tmp/rtk-plus-install.sh
```
<!-- install:end -->

*Codex runs a new or changed hook **only once you trust it**: after the restart, run `/hooks` and
trust `rtk hook codex`.*

*The second line of each command runs the installer only if its SHA-256 matches; the installer
checks the binary against a checksum built into it. Prebuilt for macOS on Apple silicon and for
Linux on x86_64 and aarch64 (statically linked; the filters expect GNU tools, not BusyBox as on
Alpine). Without `shasum`, use `sha256sum -c -`. Facing issues?
[Build from source](plus/docs/development.md).*

<br />

### Custom config directory

For another config directory, add `RTK_CONFIG_DIR=DIR`; it works for both agents. For each
further agent or directory, run the installer again.

| Agent | Variable | Default config directory |
|---|---|---|
| Claude Code | `RTK_AGENT=claude` | `$CLAUDE_CONFIG_DIR`, else `~/.claude` |
| Codex | `RTK_AGENT=codex` | `$CODEX_HOME`, else `~/.codex` |

Example:

```sh
RTK_AGENT=claude RTK_CONFIG_DIR=~/.claude-work sh /tmp/rtk-plus-install.sh
```

<br />

The installer ends with what it changed (`DIR` is the config directory):

| Path | Change |
|---|---|
| `~/.local/bin/rtk` | binary of the pinned release, shared by all agents |
| `DIR/settings.json` (Claude Code) or `DIR/hooks.json` (Codex) | hook `rtk hook claude` or `rtk hook codex` |
| `DIR/CLAUDE.md` or `DIR/AGENTS.md` | imports `DIR/RTK.md`, which tells the agent how to read condensed output |
| `~/.local/share/rtk-plus/` | `uninstall.sh`, `build.json`, `agents` (each installed agent and directory) |

If another `rtk` comes first on `PATH`, it prints the line that puts `~/.local/bin` first.

**Update:** run the install command from the current README, once per agent and directory. An
older command reinstalls its own release, or fails once that release is deleted.

**Uninstall:** `sh ~/.local/share/rtk-plus/uninstall.sh` removes the hooks of every installed agent
and directory, then the binary, and restores a previously installed `rtk`.
`--agent claude|codex [--config-dir DIR]` removes one hook and keeps the binary.

## Usage

Nothing to call: the hook rewrites every shell command the agent runs, in every project. Chained
commands (`a && b`) are rewritten one by one; a command whose output goes to a file (`> out.txt`)
or that contains a command substitution (`$(…)`) runs unchanged.

| To get | Run |
|---|---|
| raw output | `rtk bypass <cmd>` |
| no rewrite, once | `RTK_DISABLED=1 <cmd>` |
| full output of a condensed run | `rtk recall <hash>` |
| token savings | `rtk gain` |

## Custom filters

Commands without a built-in filter can use RTK's TOML filters:
[configuration › custom filters](docs/guide/getting-started/configuration.md#custom-filters).

An optional skill walks you through this and checks the install. It runs only when invoked
(`/rtk-plus` in Claude Code, `$rtk-plus` in Codex). To install it, copy `plus/skill/rtk-plus` into
the agent's `skills/` directory.

## How it works

`rtk init` installs the hook and writes `RTK.md` next to the agent's global config. rtk runs the
real command and returns the condensed output. When lines were dropped, the output ends with its
recovery path, e.g. `[full output: rtk recall 303c88093e620432]`.

```mermaid
%%{init: {"theme": "base", "sequence": {"mirrorActors": false, "actorMargin": 70, "messageMargin": 38, "noteMargin": 12}, "themeVariables": { "fontFamily": "ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif", "fontSize": "14px", "actorBkg": "#eef2ff", "actorBorder": "#818cf8", "actorTextColor": "#312e81", "actorLineColor": "#c7d2fe", "signalColor": "#64748b", "signalTextColor": "#64748b", "noteBkgColor": "#f8fafc", "noteBorderColor": "#e2e8f0", "noteTextColor": "#334155" }}}%%
sequenceDiagram
  accTitle: How rtk wraps a command
  accDescr: The hook rewrites the agent's command to rtk, rtk runs the real command, condenses its output and returns it to the agent.

  participant C as global CLAUDE.md<br/>or AGENTS.md
  participant A as Coding agent
  participant R as rtk
  participant G as git

  C->>A: session start: imports @RTK.md<br/>("output is condensed, rtk recall has the rest")
  Note over A: hook rewrites<br/>git status → rtk git status
  A->>R: rtk git status
  R->>G: git status
  G-->>R: raw output
  rect rgba(16, 185, 129, 0.16)
    Note over R: filter keeps what the agent needs<br/>(what rtk-plus changes)
  end
  R-->>A: condensed output
  Note over A,R: full output on demand: rtk recall #lt;hash#gt;
```

Details: [RTK docs › hook system](docs/usage/FEATURES.md#hook-system).

## What rtk-plus changes

> [!NOTE]
> Real output of RTK 1.4.0 and rtk-plus on the fixtures in `plus/compare/`. Sizes in bytes; `…`
> marks shortened text.

### More information

RTK 1.4.0 drops what the agent needs to act on a result. rtk-plus keeps it, even where that costs
bytes.

**Gradle, 2 of 27 tests fail:**

```text
RTK 1.4.0 · 315 B                 │ rtk-plus · 417 B
──────────────────────────────────┼───────────────────────────────────────────────────────────────
                                  │ Gradle test: 25 passed, 2 failed (BUILD FAILED in 2s)
                                  │
BrokenTest > totals() FAILED      │ BrokenTest > totals() FAILED
                                  │     …AssertionFailedError: … expected: <42> but was: <41>
                                  │         at BrokenTest.java:5
BrokenTest > names() FAILED       │ BrokenTest > names() FAILED
                                  │     …AssertionFailedError: … expected: <true> but was: <false>
                                  │         at BrokenTest.java:6
2 actionable tasks: 2 executed    │
27 tests completed, 2 failed      │
> There were failing tests. See … │
BUILD FAILED in 2s                │
[full output: rtk recall 303c…]   │ [full output: rtk recall 303c…]
```

| Command | RTK 1.4.0 | rtk-plus |
|---|---|---|
| Gradle `test` / `check` / `build` | Names of the failing tests | Also message, `file:line` and passed count; every compile error |
| `cargo test --nocapture` | Loses test name, assertion and test output | Keeps all three |
| `pytest` | Collection error without line number; no skip reasons, no warning count | Line number, skip reasons (`-ra`), warning count |
| `vitest run` | Rewrites the total as `PASS (20) FAIL (1)` | Vitest's own total, `1 failed \| 20 passed (21)` |
| `node --test` | Loses test name, message, location and counts | Keeps them |
| `eslint` | Loses `line:col` and message of each problem; changes `--format json` | Keeps them; `--format json` byte-identical |
| `wc`, `ls -l` | Drops file names with spaces or line breaks | Keeps them |
| `docker ps` | Published port as `9000` | `9000:9000` (host:container) |
| `rtk err make`, `rtk err clang++` | Drops the error message | Shows it |
| `npm run lint`, `pnpm run lint` | Runs eslint, not the script; with a ruff script: no diagnostic, exit 2 | Runs the script: every diagnostic, exit 1 |

### Condensed where RTK isn't

RTK 1.4.0 returns these at full size or nearly so. rtk-plus filters them.

**`python -m unittest`, 2 of 40 tests fail** (RTK 1.4.0 doesn't filter it; its column is the raw
output):

```text
RTK 1.4.0 · 5574 B                           │ rtk-plus · 631 B
─────────────────────────────────────────────┼───────────────────────────────────────────────────
{"event": "container.start", …}              │
… 39 more such lines                         │
WARNING:root:Keeping protected image …       │
… 39 more such lines                         │
=====…                                       │
FAIL: test_service_17 (test_service.Service… │ FAIL: test_service_17 (test_service.ServiceTests)
-----…                                       │
Traceback (most recent call last):           │ Traceback (most recent call last):
  File "…/tests/test_service.py", line 15, … │   File "…/tests/test_service.py", line 15, in test
    self.fail(f"UNITTEST_FAIL_MARKER servic… │     self.fail(f"UNITTEST_FAIL_MARKER service {i}")
AssertionError: UNITTEST_FAIL_MARKER servic… │ AssertionError: UNITTEST_FAIL_MARKER service 17
… the same for test_service_23               │ … the same for test_service_23
-----…                                       │
Ran 40 tests in 0.001s                       │ Ran 40 tests, FAILED (failures=2)
                                             │
FAILED (failures=2)                          │ [full output: rtk recall 7208…]
```

| Command | RTK 1.4.0 | rtk-plus |
|---|---|---|
| `python -m unittest` | Full size: 5574 | 631 (−89 %); green in one line, 17 B |
| `npm test`, `pnpm test`, `yarn test`, `bun run test`, `pnpm --filter <pkg> test` | Full size: 1088 (`pnpm test`) | 625 (−43 %), through the vitest or `node --test` filter |
| `tea` (Gitea CLI) | Full size: 2352 | 758 (−68 %), only the layout goes; also before `head`, `tail`, `sed -n 'a,bp'` |
| `.venv/bin/ruff check` | Full size: 9413 | 2271 (−76 %), as `ruff check` |
| `python -m pytest`, `.venv/bin/pytest` | `.venv/bin/pytest` at full size; `python -m pytest` runs the `pytest` first on `PATH` | Runs as typed, through the pytest filter ([details](#upstream-prs-carried-ahead)) |
| `glab ci trace`, GitLab Runner 17+ | −3 % (14 real traces) | −35 %, no command or error line lost |

### Smaller, nothing lost

rtk-plus keeps every line and writes a repeated path once, as `@N`.

**`git status --short`, 22 changed files in
`workspace/packages/core-engine/src/modules/diagnostics/widgets/`:**

```text
RTK 1.4.0 · 1727 B                              │ rtk-plus · 548 B
────────────────────────────────────────────────┼──────────────────────────────────────
                                                │ RTK-PREFIX-v1 git (expand @N …)
                                                │ @0="workspace/…/diagnostics/widgets/"
 M workspace/…/diagnostics/widgets/widget_0.py  │  M @0:widget_0.py
 M workspace/…/diagnostics/widgets/widget_1.py  │  M @0:widget_1.py
 M workspace/…/diagnostics/widgets/widget_10.py │  M @0:widget_10.py
… 9 more                                        │ … 9 more
?? workspace/…/diagnostics/widgets/handler_0.py │ ?? @0:handler_0.py
… 9 more                                        │ … 9 more
```

Size relative to raw output:

| Command | RTK 1.4.0 | rtk-plus |
|---|---|--:|
| `git status --short` | no savings | −68 % |
| `rg -n` | no savings | −42 % |
| `git grep -n` | not filtered | −42 % |
| C/C++ compilers, `ninja`, `cmake --build` | not filtered | −28 to −41 % |
| `make` | no savings | −32 % |
| `tsc` | 2 % larger | −43 % |
| `deno check` | no savings | −39 % |
| `go build`, `go vet` | no savings | −42 %, −33 % |
| `ruff check --output-format concise`, also via `uv run` | drops a diagnostic | −48 % |
| build scripts via `npm`, `bun` | no savings | −42 %, −41 % |

### Same as RTK 1.4.0

Everything else, e.g. `cargo build`, Maven, `go test`, ctest, `find`, package installs.

## Upstream PRs carried ahead

Open upstream pull requests that rtk-plus already includes: the problem each one solves and what
rtk-plus took from it.

### pytest from a virtualenv · [#5116](https://github.com/rtk-ai/rtk/pull/5116)

**Problem.** RTK 1.4.0 does not rewrite `.venv/bin/python -m pytest` or `.venv/bin/pytest`, so a
whole suite comes back raw. It rewrites `python -m pytest` to `rtk pytest`, which runs
whichever `pytest` is first on PATH: another interpreter, other imports, or not found
(upstream [#1053](https://github.com/rtk-ai/rtk/issues/1053),
[#3108](https://github.com/rtk-ai/rtk/issues/3108),
[#5168](https://github.com/rtk-ai/rtk/issues/5168), direction in
[#4315](https://github.com/rtk-ai/rtk/issues/4315)).

**Taken.** The PR's mechanism: the command runs as typed, and only its output goes through the
pytest filter (`rtk run --filter pytest -- <command>`).

**Added in rtk-plus.**
- A path to a pytest executable (`.venv/bin/pytest`, `/opt/venv/bin/pytest`) takes the same
  route. The PR covers only `python -m pytest`.
- The directory may be a variable (`$VENV/bin/pytest`, `"$VIRTUAL_ENV/bin/python" -m pytest`),
  because the shell expands it and the command runs as typed. A variable file name
  (`$PYTEST`) is still skipped, since it could be any program.
- The report flags `rtk pytest` adds (`--tb=short -q -rxX`) also go after the typed
  `-m pytest`, unless the command sets them. The PR leaves them out, which would drop the
  XPASS report.

## Development

The repo is RTK's tree plus the commits on branch `plus`; everything of rtk-plus lives in `plus/`.

- [rules](plus/docs/rules.md): how filters are chosen and measured
- [filters](plus/docs/filters.md): which command gets which filter
- [development](plus/docs/development.md): build, compare, release
- RTK's own docs: [`docs/`](docs/)

## License

Apache-2.0 ([LICENSE](LICENSE)). RTK © rtk-ai and contributors.

`engine/` (BUSL-1.1) and `proxy/` come from upstream and are not part of the rtk-plus binary. The
engine runs RTK's optional `pipeline.toml` rules (custom pipelines, delegation to a cheaper model);
hooks and filters work without it.
