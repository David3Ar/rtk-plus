# rtk-plus

A fork of [RTK](https://github.com/rtk-ai/rtk) v1.3.0 with a few filter changes I've been using
since RTK v1.1.0. They keep some details an agent needs to act on a result (test names, assertion
messages, `file:line`). Everything else is RTK as released.

This is not meant as an alternative to RTK. The changes are here to be tried and measured before
proposing them upstream; once they are merged, this fork goes away. Hooks, `rtk init` and custom
filters are RTK's own and unchanged.

RTK hooks into coding agents (Claude Code, Codex), rewrites their shell commands
(`git status` → `rtk git status`) and compresses the output to save tokens.

## Before / after

Real output from the fixtures in `plus/compare/`. Sizes in bytes; `…` marks shortened paths or
omitted lines.

**Shorter and more precise: `pytest` with a syntax error** (raw 2026 · RTK 1.3.0 396 · rtk-plus 313)

RTK 1.3.0 keeps the interpreter path and shortens the test file name; rtk-plus keeps file and line instead.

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

**More precise: Gradle test failure** (raw 1062 · RTK 1.3.0 315 · rtk-plus 417)

RTK 1.3.0 lists the failing tests; rtk-plus adds message and location from the JUnit reports.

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

**Correct, and still smaller than raw: `pnpm run lint` where the script is `ruff check`**
(raw 3096 · RTK 1.3.0 80 · rtk-plus 1695)

RTK 1.3.0 routes `lint` scripts to its eslint filter, which doesn't fit a ruff project. rtk-plus
runs the script and keeps every diagnostic; repeated paths are folded into `@N`.

```text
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

## What differs from RTK 1.3.0

**More detail**

- `cargo test`: the failing test's name, the assertion (`left` / `right`) and `--nocapture` output.
- `pytest`: skip reasons (`-ra`), the warning count, file and line of collection errors.
- vitest and `node --test`, also via `npm` / `pnpm` / `yarn` / `bun test`: every failure with
  test name, location and message.
- Gradle `test` / `check` / `build`: failure message and location, read from the JUnit reports.
- `eslint`: `line:col` of each problem; `--format json` stays byte-identical.
- `docker ps`: published ports as `host:container` (`9000:9000`), not just `9000`.
- `wc`, `ls -l`: filenames with spaces or line breaks.

**Different routing**

- `npm` / `pnpm run lint` runs the project's lint script, not eslint.
- `rtk err make` / `rtk err clang++` shows the compiler error.

**Passed through unchanged** (filtering lost details in our measurements; the output is short anyway)

`git status --short` / `-sb`, `rg -n`, C/C++ compilers, make, ninja, `cmake --build`, `tsc`,
`deno check`, `go build`, `go vet`, `ruff check --output-format concise`, build and lint scripts
run via npm / pnpm / yarn / bun.

**Same as RTK 1.3.0**: everything else, e.g. `cargo build`, Maven, `go test`, ctest, `find`,
package installs.

The binary is built without the BUSL-licensed engine (Apache-2.0 parts only). How filters are
chosen and measured: [`plus/docs/rules.md`](plus/docs/rules.md).

## How the agent knows

`rtk init` writes a short `RTK.md` next to the agent's config and links it from `CLAUDE.md` /
`AGENTS.md`, so every session starts with:

> Command output here is condensed to save tokens, keeping every signal and dropping costly noise.
> Treat it as the complete result […] Truncated results state their recovery path in their own
> output. Re-run a command as `rtk bypass <cmd>` only when its result is unusable […]

When lines were dropped, the output ends with that recovery path, e.g.
`[full output: rtk recall 303c88093e620432]`.

## Install

Requires macOS or Linux, `git` and Rust.

```sh
git clone https://github.com/David3Ar/rtk-plus.git && cd rtk-plus
plus/install.sh                # builds (~2 min), installs ~/.local/bin/rtk
rtk init -g --auto-patch       # global hook for Claude Code
rtk init -g --codex            # global hook for Codex (optional)
rtk init --show                # verify
```

This is RTK's own hook setup: it runs on every shell command the agent issues, in every project.
No skill or prompt needed. The hook code is unchanged from RTK 1.3.0; it replaces the separate
Python hook I used with RTK 1.1.0. `~/.local/bin` must come before any other `rtk` on `PATH`.

> [!NOTE]
> **Custom config directory.** Set the variable for `rtk init`, `--show` and `plus/uninstall.sh`
> alike:
>
> ```sh
> CLAUDE_CONFIG_DIR=~/.claude-work rtk init -g --auto-patch
> CODEX_HOME=~/.codex-work rtk init -g --codex
> ```

### Update

```sh
git pull && plus/install.sh
```

### Uninstall

```sh
plus/uninstall.sh               # hooks, skills, binary; restores a previously installed rtk
plus/uninstall.sh --keep-hooks  # binary and skills only
```

## Usage

Automatic once the hook is installed. Pipes, redirects, `;` / `&&`, `$(…)` and machine-readable
output (`--json`, `--porcelain`, …) are never rewritten.

| To get | Run |
|---|---|
| raw output | `rtk bypass <cmd>` |
| no rewrite, once | `RTK_DISABLED=1 <cmd>` |
| full output of a compressed run | `rtk recall <hash>` |
| token savings | `rtk gain` |

## Custom filters

Commands without a built-in filter can use RTK's TOML filters (`.rtk/filters.toml`, or
`~/.config/rtk/filters.toml` / `~/Library/Application Support/rtk/filters.toml`):

```toml
schema_version = 1

[filters.mytool]
match_command = "^mytool\\b"
keep_lines_matching = ["^RESULT", "error", "warning"]

[[tests.mytool]]
name = "keeps results"
input = "noise\nRESULT 42\n"
expected = "RESULT 42\n"
```

Run `rtk trust` after every change. Test with `rtk verify --filter mytool`; `RTK_TOML_DEBUG=1`
shows which filter matched.

Optional: a skill that walks you through this and checks the install. It runs only when you
invoke it (`/rtk-plus` in Claude Code, `$rtk-plus` in Codex); agents don't see it otherwise.
Install with `plus/install.sh --skill claude|codex|all`.

## Development

```sh
cargo build --release --no-default-features
cargo test --no-default-features -p rtk --no-fail-fast
python3 -I plus/compare/compare.py UPSTREAM_BIN "$PWD/target/release/rtk"
python3 -I plus/compare/routes.py  UPSTREAM_BIN "$PWD/target/release/rtk"
```

The repo is upstream's tree plus the commits on branch `plus`; additions live in `plus/`.
Docs: [rules](plus/docs/rules.md), [filters](plus/docs/filters.md),
[development](plus/docs/development.md). Upstream docs: [`docs/`](docs/).

## License

Apache-2.0 ([LICENSE](LICENSE)). `engine/` (BUSL-1.1) and `proxy/` come from upstream and are not
part of the rtk-plus binary. RTK © rtk-ai and contributors.
