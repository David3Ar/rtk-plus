# rtk-plus

A fork of [RTK](https://github.com/rtk-ai/rtk) v1.3.0 that only cuts what an agent doesn't need.

RTK hooks into coding agents (Claude Code, Codex), rewrites shell commands (`git status` →
`rtk git status`) and compresses their output to save tokens. Upstream compresses aggressively
and sometimes drops the information the agent needed. rtk-plus keeps errors, `file:line`,
test names, counts and exit codes, and uses upstream wherever upstream is as good or better.

## Before / after

Real output from the fixtures in `plus/compare/`. `…` marks shortened paths or omitted lines.

**vitest, one failing test.** Upstream expects the JSON reporter, which writes to a file since vitest 5.

```text
# upstream 1.3.0
JSON report written to …/.vitest/json/output.json
[RTK:PASSTHROUGH] vitest parser: All parsing tiers failed

# rtk-plus
Vitest: 1 failed | 20 passed (21), 5 files, 106ms
…
 FAIL  tests/…/broken.test.js > VITEST_FAIL_MARKER
AssertionError: expected 1 to be 2 // Object.is equality
- Expected
+ Received
- 2
+ 1
 ❯ tests/…/broken.test.js:2:44
      2| test('VITEST_FAIL_MARKER', () => expect(1).toBe(2));
…
```

**`cargo test -- --nocapture`, one failing test.**

```text
# upstream 1.3.0
test result: FAILED. 1 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

# rtk-plus
nocapture output marker
test tests::distinctive_failure ... FAILED
…
cargo test: 1 passed, 1 failed (1 suite, 0.00s)
…
thread 'tests::distinctive_failure' (10185341) panicked at src/lib.rs:6:9:
assertion `left == right` failed: assertion marker rust
  left: 41
 right: 42
…
```

**`pnpm run lint` where the script is `ruff check`.** Upstream runs eslint instead of the script.

```text
# upstream 1.3.0 (exit 2)
ESLint output (JSON parse failed: EOF while parsing a value at line 1 column 0)

# rtk-plus (exit 1, every diagnostic; repeated paths are folded into @N)
RTK-PREFIX-v1 ruff (expand @N: at line start; other lines unchanged)
@0="…/lint/a.py:"
@0:1:1: I001 [*] Import block is un-sorted or un-formatted
@0:1:8: F401 [*] `module_0` imported but unused
…
```

## What differs from upstream v1.3.0

| Command | Upstream 1.3.0 | rtk-plus |
|---|---|---|
| `cargo test` | drops test name, assertion, `--nocapture` output | keeps them |
| `pytest` | drops skip reasons (`-ra`), warning count, collection error line | keeps them |
| `node --test`, vitest (also via `npm test` / pnpm / yarn / bun) | drops failures | each failure with title, location, message |
| Gradle `test` / `check` / `build` | drops failure message and location | read from the run's JUnit reports |
| `eslint` | drops `line:col`; `--format json` becomes a summary | kept; JSON byte-identical |
| `npm` / `pnpm run lint` | runs eslint instead of the script | runs the script |
| `docker ps` | `[9000]` for published ports | `[9000:9000]` (`host:container`) |
| `wc`, `ls -l` | drop filenames with special characters | kept |
| `rtk err make` / `clang++` | drops the actual error | byte-identical |

Passed through losslessly (upstream drops content): `git status --short`/`-sb`, `rg -n`,
C/C++ compilers, make/ninja, `cmake --build`, Gradle, `tsc`, `deno check`, `go build`/`go vet`,
`ruff check --output-format concise`, build/lint scripts of npm/pnpm/yarn/bun.

Everything else uses upstream's filter (e.g. `cargo build`, Maven, `go test`, ctest, `find`, installs).

Also: Apache-2.0 build only (no BUSL engine), installs to `~/.local/bin`.
How filters are chosen and measured: [`plus/docs/regeln.md`](plus/docs/regeln.md) (German).
A re-check of all filters against these rules is in progress.

## Install

Requires macOS or Linux, `git` and Rust.

```sh
git clone https://github.com/David3Ar/rtk-plus.git && cd rtk-plus
plus/install.sh                # builds (~2 min), installs ~/.local/bin/rtk
rtk init -g --auto-patch       # global hook for Claude Code
rtk init -g --codex            # global hook for Codex (optional)
rtk init --show                # verify
```

The hook runs on every shell command the agent issues, in every project. No skill or prompt needed.
`~/.local/bin` must come before any other `rtk` in `PATH`.

Custom config dir: `CLAUDE_CONFIG_DIR=~/.claude-work rtk init -g --auto-patch` or
`CODEX_HOME=~/.codex-work rtk init -g --codex` (same variable for `--show` / `--uninstall`).

Update: `git pull && plus/install.sh`. Uninstall: `rtk init -g --uninstall`, then `plus/install.sh --uninstall`.

## Usage

Automatic once the hook is installed. Pipes, redirects, `;`/`&&`, `$(…)` and machine-readable
output (`--json`, `--porcelain`, …) are never rewritten.

| | |
|---|---|
| raw output | `rtk bypass <cmd>` |
| skip rewriting once | `RTK_DISABLED=1 <cmd>` |
| full output of a compressed run | `rtk recall <hash>` |
| savings | `rtk gain` |

## Custom filters

Commands without a built-in filter can use upstream's TOML filters
(`.rtk/filters.toml`, or `~/.config/rtk/filters.toml` / `~/Library/Application Support/rtk/filters.toml`):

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
shows which filter matched. An optional skill (`plus/install.sh --skill claude|codex|all`,
invoked with `/rtk-plus`) walks an agent through this.

## Development

```sh
cargo build --release --no-default-features
cargo test --no-default-features -p rtk --no-fail-fast
python3 -I plus/compare/compare.py UPSTREAM_BIN "$PWD/target/release/rtk"
python3 -I plus/compare/routes.py  UPSTREAM_BIN "$PWD/target/release/rtk"
```

The repo root is upstream's tree plus the commits on branch `plus`; additions live in `plus/`.
Docs (German): [`plus/docs/`](plus/docs/). Upstream docs: [`docs/`](docs/).

## License

Apache-2.0 ([LICENSE](LICENSE)). `engine/` (BUSL-1.1) and `proxy/` come from upstream and are not
part of the rtk-plus binary. RTK © rtk-ai and contributors.
