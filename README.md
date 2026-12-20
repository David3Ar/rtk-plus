# rtk-plus

[RTK](https://github.com/rtk-ai/rtk) hooks into coding agents (Claude Code, Codex), rewrites their
shell commands (`git status` → `rtk git status`) and compresses the output to save tokens.

rtk-plus is RTK v1.3.0 with filters that keep what an agent needs to act on a result: test names,
assertion messages, `file:line`. Output that RTK 1.3.0 passes through at full size (`git status`,
`rg`, build and lint diagnostics) is compressed losslessly.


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
    Note over R: filter keeps what the agent needs<br/>(the only part rtk-plus changes)
  end
  R-->>A: condensed output
  Note over A,R: full output on demand: rtk recall #lt;hash#gt;
```

> [!IMPORTANT]
> **Staging fork.** Filter changes are measured here and proposed upstream as pull requests.
> Whether upstream takes them is open; for changes it takes, this fork is no longer needed.
> rtk-plus changes filters only: its earlier hook changes were removed, so hooks,
> `rtk init` and custom filters are upstream RTK, unchanged. Exception: rtk-plus sends no
> telemetry; its builds contain no endpoint, so `rtk init` asks for no consent.
>
> The repo is upstream's tree plus the commits on branch `plus`; additions live in `plus/`.
> Docs: [rules](plus/docs/rules.md) (how filters are chosen and measured),
> [filters](plus/docs/filters.md), [development](plus/docs/development.md).
> Upstream docs: [`docs/`](docs/).

<br />

---

<br />

## What differs from RTK 1.3.0

### More detail

| Command | Kept |
|---|---|
| `cargo test` | Failing test name, assertion (`left` / `right`), `--nocapture` output |
| `pytest` | Skip reasons (`-ra`), warning count, file and line of collection errors |
| `vitest`, `node --test` | Every failure with test name, location and message; also via `npm` / `pnpm` / `yarn` / `bun test` |
| Gradle `test` / `check` / `build` | Failure message and location, read from the JUnit reports |
| `eslint` | `line:col` of each problem; `--format json` stays byte-identical |
| `docker ps` | Published ports as `host:container` (`9000:9000`), not just `9000` |
| `wc`, `ls -l` | Filenames with spaces or line breaks |

### Different routing

| Command | Behavior |
|---|---|
| `npm run lint`, `pnpm run lint` | Runs the project's lint script, not `eslint` |
| `rtk err make`, `rtk err clang++` | Shows the compiler error |
| `python -m pytest`, `.venv/bin/pytest` | Runs as typed, with the interpreter in the command; output goes through the pytest filter ([details](#upstream-prs-carried-ahead)) |

### Compressed losslessly

RTK 1.3.0 passes these through at full size; rtk-plus folds repeated paths (`@N`) and drops no
line. Size relative to raw output.

| Command | RTK 1.3.0 | rtk-plus |
|---|---|--:|
| `git status --short` / `-sb` | no savings | −68 % |
| `rg -n` | no savings | −42 % |
| C/C++ compilers, `ninja`, `cmake --build` | not filtered | −28 to −41 % |
| `make` | no savings | −32 % |
| `tsc` | 2 % larger | −43 % |
| `deno check` | no savings | −39 % |
| `go build`, `go vet` | no savings | −42 %, −33 % |
| `ruff check --output-format concise` | drops a diagnostic | −48 % |
| build scripts via `npm` / `bun` | no savings | −42 % |

### Same as RTK 1.3.0

Everything else, e.g. `cargo build`, Maven, `go test`, ctest, `find`, package installs.

<br />

---

<br />

## How it works

`rtk init` installs the hook and writes `RTK.md` next to the agent's global config, imported from
`CLAUDE.md` / `AGENTS.md`. The hook runs on every shell command the agent issues, in every project, with no skill or prompt needed.
When lines were dropped, the output ends with its recovery path, e.g.
`[full output: rtk recall 303c88093e620432]`.
Details: [upstream docs](docs/usage/FEATURES.md#hook-system).

<br />

---

<br />

## Install

<!-- install:begin (written by plus/release.sh) -->
```sh
curl -fsSLo /tmp/rtk-plus-install.sh https://github.com/David3Ar/rtk-plus/releases/download/plus-v1.3.0.1-85eb9b54/install.sh
echo "f74cdf6a1b30c7cc482d0efcbc468d808bceaa0d10f769ada6ce84d41f2de450  /tmp/rtk-plus-install.sh" | shasum -a 256 -c - && sh /tmp/rtk-plus-install.sh
```
<!-- install:end -->

The second line runs the installer only if its SHA-256 matches; the installer in turn checks the
binary against the checksum built into it.

```mermaid
%%{init: {"theme": "base", "themeVariables": { "fontFamily": "ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif", "fontSize": "14px", "primaryColor": "#eef2ff", "primaryBorderColor": "#818cf8", "primaryTextColor": "#1e1b4b", "lineColor": "#64748b", "clusterBkg": "#f8fafc", "clusterBorder": "#cbd5e1", "edgeLabelBackground": "#ffffff", "tertiaryTextColor": "#334155" }}}%%
flowchart LR
  accTitle: What install.sh changes
  accDescr: install.sh downloads the binary to ~/.local/bin, checks PATH, and runs rtk init, which writes the hook, RTK.md and the @RTK.md import into the agent's config directory.

  I(["install.sh"])

  subgraph BIN["~/.local/bin"]
    B["rtk<br/>pinned release, checksum verified"]
  end
  P["PATH<br/>~/.local/bin first, else shows the fix"]

  subgraph CFG["agent config dir: ~/.claude or ~/.codex"]
    H["settings.json / hooks.json<br/>hook: rtk hook claude / codex"]
    C["CLAUDE.md / AGENTS.md<br/>+ @RTK.md"]
    M["RTK.md<br/>how to read condensed output"]
  end

  subgraph META["~/.local/share/rtk-plus"]
    U["uninstall.sh, build.json"]
  end

  I -->|download| B
  I -.->|checks| P
  I -->|rtk init -g| CFG
  I --> META
  C -.->|imports| M
  H -.->|calls rtk via| P

  class I script
  classDef script fill:#ecfdf5,stroke:#10b981,stroke-width:2px,color:#064e3b
```

Downloads the [release](https://github.com/David3Ar/rtk-plus/releases) named in the command
(macOS, Apple silicon), installs `~/.local/bin/rtk` and registers the hook. `RTK_AGENT=codex` for Codex,
`RTK_CONFIG_DIR=DIR` for a config directory other than `~/.claude` / `~/.codex`:

```sh
RTK_AGENT=codex RTK_CONFIG_DIR=~/.codex-work sh /tmp/rtk-plus-install.sh
```

The installer ends with what it changed and what to do next. The hook calls `rtk` from `PATH`;
if another `rtk` comes first, it shows the command that puts `~/.local/bin` first in your shell
profile. To update, run the install command from the current README; an older one reinstalls its
own release, or fails once that release is deleted.
Other platforms: build from source ([development](plus/docs/development.md)).

Uninstall: `sh ~/.local/share/rtk-plus/uninstall.sh` removes all hooks and the binary and restores
a previously installed `rtk`; with `--agent claude|codex` it removes one hook only.

<br />

---

<br />

## Usage

Automatic once the hook is installed. Pipes, redirects, `;` / `&&`, `$(…)` and machine-readable
output (`--json`, `--porcelain`, …) are never rewritten.

| To get | Run |
|---|---|
| raw output | `rtk bypass <cmd>` |
| no rewrite, once | `RTK_DISABLED=1 <cmd>` |
| full output of a compressed run | `rtk recall <hash>` |
| token savings | `rtk gain` |

<br />

---

<br />

## Custom filters

Commands without a built-in filter can use RTK's TOML filters, unchanged from upstream:
[configuration › custom filters](docs/guide/getting-started/configuration.md#custom-filters).

Optional: a skill that walks you through this and checks the install. It runs only when you
invoke it (`/rtk-plus` in Claude Code, `$rtk-plus` in Codex); agents don't see it otherwise.
Copy `plus/skill/rtk-plus` into the agent's `skills/` directory to install it.

<br />

---

<br />

## Concepts

> [!NOTE]
> Real output from the fixtures in `plus/compare/`. Sizes in bytes; `…` marks shortened paths or
> omitted lines.

| Case | Raw | RTK 1.3.0 | rtk-plus |
|---|--:|--:|--:|
| [`pytest` with a syntax error](#pytest-with-a-syntax-error) | 2026 | 396 (−80 %) | 313 (−85 %) |
| [Gradle test failure](#gradle-test-failure) | 1062 | 315 (−70 %) | 417 (−61 %) |
| [`pnpm run lint` running ruff](#pnpm-run-lint-running-ruff) | 3096 | 80 (−97 %) | 1695 (−45 %) |

RTK 1.3.0 is smaller in the last two cases because it drops the failure details.

### `pytest` with a syntax error

Shorter and more precise. RTK 1.3.0 keeps a standard-library traceback frame (cut off) and
shortens the test file name; rtk-plus drops the frame and keeps file and line instead.

```text
# RTK 1.3.0
Pytest: 0 passed, 0 failed, 1 error in 0.07s

Failures:
1. [ERROR] collecting test_collection.py
     /opt/homebrew/Cellar/python@3.14/3.14.7/Frameworks/Python.framework/Versions/3.14/lib/python3.14/...
     E     File "/private…/python/collect/t...
     E       def test_broken(:
     E                       ^
     E   SyntaxError: invalid syntax
[full output: rtk recall 42003f889cbb7f98]

# rtk-plus
Pytest: 0 passed, 0 failed, 1 error in 0.08s

Failures:
1. [ERROR] collecting test_collection.py
     E     File "/private…/python/collect/test_collection.py", line 2
     E       def test_broken(:
     E                       ^
     E   SyntaxError: invalid syntax
[full output: rtk recall 8c1df5d27c598828]
```

### Gradle test failure

More precise, about 100 bytes larger. RTK 1.3.0 lists only the failing tests; rtk-plus adds
message and location from the JUnit reports.

```text
# RTK 1.3.0
BrokenTest > totals() FAILED
BrokenTest > names() FAILED
2 actionable tasks: 2 executed
27 tests completed, 2 failed
> There were failing tests. See the report at: file:///…/index.html
BUILD FAILED in 2s
[full output: rtk recall 303c88093e620432]

# rtk-plus
Gradle test: 25 passed, 2 failed (BUILD FAILED in 2s)

BrokenTest > totals() FAILED
    org.opentest4j.AssertionFailedError: GRADLE_FAIL_MARKER totals ==> expected: <42> but was: <41>
        at BrokenTest.java:5
BrokenTest > names() FAILED
    org.opentest4j.AssertionFailedError: GRADLE_FAIL_MARKER names ==> expected: <true> but was: <false>
        at BrokenTest.java:6
[full output: rtk recall 303c88093e620432]
```

### `pnpm run lint` running ruff

Correct, and 45 % smaller than raw. The script is `ruff check`. RTK 1.3.0 routes `lint` scripts
to its eslint filter, which doesn't fit a ruff project, and returns none of the diagnostics.
rtk-plus runs the script and keeps every diagnostic; only the repeated paths are folded into `@N`,
which is where the savings come from.

```text
# raw (exit 1)
…
workspace/packages/core-engine/src/modules/diagnostics/lint/a.py:1:1: I001 [*] Import block is un-sorted or un-formatted
workspace/packages/core-engine/src/modules/diagnostics/lint/a.py:1:8: F401 [*] `module_0` imported but unused
…

# RTK 1.3.0 (exit 2)
ESLint output (JSON parse failed: EOF while parsing a value at line 1 column 0)

# rtk-plus (exit 1)
RTK-PREFIX-v1 ruff (expand @N: at line start; other lines unchanged)
@0="workspace/packages/core-engine/src/modules/diagnostics/lint/a.py:"
@1="workspace/packages/core-engine/src/modules/diagnostics/lint/b.py:"
@0:1:1: I001 [*] Import block is un-sorted or un-formatted
@0:1:8: F401 [*] `module_0` imported but unused
…
```

<br />

---

<br />

## Upstream PRs carried ahead

Open upstream pull requests that rtk-plus already includes: the problem each one solves and what
rtk-plus took from it.

### pytest from a virtualenv · [#5116](https://github.com/rtk-ai/rtk/pull/5116)

**Problem.** RTK 1.3.0 does not rewrite `.venv/bin/python -m pytest` or `.venv/bin/pytest`, so a
whole suite comes back raw. It rewrites `python -m pytest` to `rtk pytest`, which runs
whichever `pytest` is first on PATH: another interpreter, other imports, or not found
(upstream [#1053](https://github.com/rtk-ai/rtk/issues/1053),
[#3108](https://github.com/rtk-ai/rtk/issues/3108),
[#5168](https://github.com/rtk-ai/rtk/issues/5168), direction in
[#4315](https://github.com/rtk-ai/rtk/issues/4315)).

**Taken.** The PR's mechanism: the command runs as typed, and only its output goes through the
pytest filter (`rtk run --filter pytest -- <command>`).

<br />

**Added in rtk-plus.**
- A path to a pytest executable (`.venv/bin/pytest`, `/opt/venv/bin/pytest`) takes the same
  route. The PR covers only `python -m pytest`.
- The directory may be a variable (`$VENV/bin/pytest`, `"$VIRTUAL_ENV/bin/python" -m pytest`),
  because the shell expands it and the command runs as typed. A variable file name
  (`$PYTEST`) is still skipped, since it could be any program.
- The report flags `rtk pytest` adds (`--tb=short -q -rxX`) also go after the typed
  `-m pytest`, unless the command sets them. The PR leaves them out, which would drop the
  XPASS report.

<br />

---

<br />

## License

Apache-2.0 ([LICENSE](LICENSE)). RTK © rtk-ai and contributors.

`engine/` (BUSL-1.1) and `proxy/` come from upstream and are not part of the rtk-plus binary. The
engine runs RTK's optional `pipeline.toml` rules (custom pipelines, delegation to a cheaper model);
hooks and filters work without it.
