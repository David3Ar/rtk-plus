# RTK filter contracts and findings

Established: 2026-10-31. Applies to this skill's local filters and routing.

> rtk-plus: This file records the legacy Python routes. rtk-plus ported only
> the forms where they beat upstream 1.3.0 in `plus/compare/routes.py`; cargo,
> Maven, `deno test`, `vite build`, `ruff format --check`, default `ruff check`,
> `go test` without `-v`, installs, `test`/`typecheck` scripts and pytest
> wrappers stay with upstream. The current scope is in [filters.md](filters.md).

See [before/after examples](filter-examples.md) from the recorded experiments.

## Priority and scope

Preserve information needed to understand results, diagnose failures and choose
the next action. Optimize tokens only after that contract passes. Zero savings
is acceptable when compacting would weaken the evidence.

Prefer shared definitions for repeated information over deleting records.
A stored raw log or recall reference does not substitute for presenting relevant
information to the model. Passing fixtures establish coverage, not universal
losslessness across versions, plugins or reporters.

## Findings from the experiments

The initial audit covered 78 synthetic cases across shell tools, JS/TS, Python,
Rust, Go, Java, C and C++, plus archive, text and HTTP tools. Some commands were
tested through bypass rather than filters; this was not 78 approved filters.
Maven, Gradle and CMake/CTest were unavailable in that initial audit; subsequent
follow-ups below validate them with real toolchains and temporary projects.

| Failure observed | Required behavior / implemented correction |
|---|---|
| pytest lost warnings and skip reasons | Preserve diagnostic sections and original arguments; group recognized verbose records only. |
| Cargo lost nocapture assertions | Preserve assertions, stdout diagnostics, complete stderr and all test identities; remove failure-count caps. |
| Node TAP lost assertion detail and counts | Remove only immediately duplicated successful subtest headers; retain all results, YAML, stacks and counters. |
| ESLint JSON became text; readable output lost locations/messages | Explicit formatters stay native; preserve every readable diagnostic and use shared definitions for repeated messages. |
| wc / ls damaged unusual filenames | Repair filename handling; wc retains full names. Keep ls outside automatic routing because other inventory limits remain. |
| Generic err lost C++ linker symbols, make diagnostics and counts | Pass arbitrary diagnostics through completely; error-keyword heuristics are insufficient. |
| Generic test merged streams | Preserve unknown reporter output and separate stderr. |
| Diff summaries removed patch context | Keep exact patches native. |
| Go vet moved stderr | Keep the unreviewed route native; initial Go cache failures were environment issues, not filter evidence. |

Disabling all filtering was an interim containment step. The resulting design
uses repaired filters selectively and retains useful compression.

## Output contracts

- **Tests:** retain every test identity, outcome, relevant count, duration,
  warning, skip/xfail reason, assertion and backtrace exposed by the original
  command. Preserve unknown output. Do not silently change reporter arguments.
- **pytest grouping:** share a consecutive file/outcome header; retain ordered
  test suffixes and percentage values. Header plus suffix must identify each
  original test. Do not group inside diagnostic sections.
- **ESLint grouping:** define repeated severity/rule/full-message combinations
  once, with explicit IDs. Keep every occurrence's full file path and line/column.
  Avoid dictionary overhead when messages do not repeat. Preserve explicit
  formatter output as requested.
- **Git / rg:** a prefix dictionary may replace repeated path text. Keep every
  record, its status or line number, content and order. `expand()` must reproduce
  the original stdout bytes exactly. Unknown formats stay raw.
- **Execution:** preserve exit status and complete stderr (reviewed builds may use the
  reversible dictionary described below, without moving it to stdout). Do not collapse
  unknown output into an inferred success or failure. Run the command once;
  never replay a real mutation or a test with unknown side effects for better logs.
- **Exact interfaces:** source, contracts, patches, JSON, NUL and porcelain output
  require native output or bypass. Presentation compression is not a machine API.

No Top-N omission, generic diagnostic truncation or missing-record summary is
acceptable in these routes. Tool-level output truncation remains a separate
evidence gap and must be resolved before drawing conclusions from missing text.

## Reviewed implementation and routing

The separately installed repaired binary handles pytest, cargo test, normal
ESLint, wc and Node tests. The Homebrew binary is not the repaired implementation.
The checked-in patch and build script reproduce the local CLI build; installed
`build.json` records source revision, local revision and patch/binary hashes.

The Python adapter additionally enables `git status --short` / `git status -sb`
and `rg -n` / `rg --line-number`, optionally with fixed-string/ignore-case flags.
It uses readable `RTK-PREFIX-v1` definitions, not the audited upstream summaries.
Git branch metadata, renames and unusual names may cause a full raw fallback.

Direct `c++` / `g++` / `clang++` and C `cc` / `gcc` / `clang` calls,
including numeric version suffixes and absolute paths, also use the
Python adapter. Plain `file:line[:column]: severity: message` records may share
repeated filenames in an explicit `RTK-PREFIX-v1 cpp` dictionary. stdout and stderr
are processed separately, even on failure; `expand()` reconstructs each original
stream exactly. Other lines retain their text and position, including excerpts,
carets, notes, template stacks, linker symbols and counts. Literal dictionary
markers, invalid UTF-8, CR/NUL/ANSI, missing final newline and nonprofitable
output cause raw fallback. Preprocessing/dependency modes, explicit diagnostic
formats, stdout artifacts, response files and frontend passthrough stay native.
No compiler arguments are added or replaced.

Human CMake configure/build calls reuse this diagnostic filter for each stream.
Utility/script/install/trace/listing modes and backend passthrough after `--`
remain native. CTest ordinary runs use `RTK-CTEST-v1`: only a Start name matching
the immediately following result's number/name may become `@next`. The result
line and all other text stay literal. `expand()` reconstructs every stdout byte;
stderr remains raw. This preserves parallel/interleaved and verbose output,
failures, skip reasons, disabled results, timing, counts and unknown reporter text.
Literal Start `@next`, invalid UTF-8, CR/NUL/ANSI, incomplete final lines and
nonprofitable changes fall back to raw output. JSON/JUnit/show-only and
dashboard/script modes remain native.

Finite direct make/gmake/Ninja builds reuse the compiler dictionary independently
on each stream, even on failure. Reviewed directory/file/job/target forms are
enabled; dry-run, make databases and Ninja tool/debug modes remain native.
The local `prefix_output.py` codec is shared by C++, Java and Vite; existing C++
snapshots remain byte-identical after extracting it. Matched regex groups must
concatenate to the original complete line; raw fallbacks and per-stream exact
reconstruction apply to all new dictionaries.

Maven/mvnw and Gradle/gradlew support finite reviewed build/test goals, including
Unix local/absolute wrapper paths. Maven shares repeated `.java:` diagnostic
prefixes; Gradle additionally recognizes repeated test-class prefixes. Full
test output, skips, assertions, stacks and unknown lines remain. Unreviewed
goals/flags, listing, publishing, rich/structured output and continuous builds
remain native. Vite direct build and local `npx --no-install vite build` share
only repeated asset-directory prefixes. Every chunk name/size/gzip size,
duration, warning and error stays reconstructible. Dev/preview/watch stay native.

Complex shell expressions, unreviewed commands, machine formats and ESLint
autofix stay native. Eligibility is command-form specific, not approval of every
subcommand or flag in a tool family. See [SKILL.md](SKILL.md) for operational use.

## Language checks and package-manager wrappers

Finite human Cargo build/check/clippy and Go build/test/vet use exact Rust/Go
diagnostic-prefix dictionaries. Verbose Go subtests may share their parent-name
prefix, retaining every outcome, identity, duration and log. Cargo test keeps
its previously repaired route; Cargo/Go JSON and rustfmt patch output stay native.

Direct finite TypeScript tsc checks/builds, Vitest run and Deno check/test use
exact path dictionaries independently on stdout/stderr. Short/nonprofitable and
ANSI output stays raw. Explicit Vitest reporters/JSON and watch/dev modes stay
native. Configured human verbose Vitest output is tested. The unreviewed binary's
Vitest stream merging and Deno test-record omissions are not used by these routes.

Ruff check (including explicit human concise output) and format --check use an
exact Python diagnostic dictionary. JSON, autofix and ordinary format mutations
stay native. npm/pnpm project/local installs and reviewed build/test/lint/typecheck
scripts, npm test, pnpm script shorthands/tsc exec, uv sync/run pytest/Ruff, and
pip/uv-pip local installs are selectively enabled. Flags are allowlisted; named
registry-package additions and other unreviewed operations remain native.

Wrappers execute the ORIGINAL outer argv exactly once, preserving lifecycle,
environment, selectors, stdout/stderr and child exit status. They never replace
the package manager with its inner tool. Each exact codec sees the same original
stream; only the shortest single encoding is chosen. Ordinary unique install
logs can therefore save zero tokens. Literal protocol-looking output is protected
before selection, even when that necessary envelope increases its byte size.

Native text beginning with RTK protocol magic uses a visible
`@raw: literal bytes follow` envelope. Expand exactly ONE level and leave its
contents literal; this covers cross-kind, nested, binary and incomplete payloads.
Unknown/malformed decoder headers fall back to raw. Ordinary dictionary and CTest
bytes remain unchanged. A valid unprotected encoded-looking payload is decoded
by design; protection at the encoder boundary resolves the native-text ambiguity.

This wave was audited by Luna, implemented by Sol, then cross-verified by Luna.
Jest/other bundlers, mypy/Pyright, .NET and Swift were not enabled without real
tool-specific evidence. See the [phase evidence and limits](../.issues/2026-10-31-rtk-language-package-expansion.md).

## Yarn, Bun and Poetry wrappers

Yarn Classic 1.22.22, Yarn Berry 4.18.1, Bun 1.4.4 and Poetry 2.5.1 were
subsequently audited with real isolated projects. Finite Yarn/Bun installs and
`run build|test|lint|typecheck`, Yarn `test`, Poetry `install`/`sync`, and Poetry
`run pytest`/`run ruff` reuse the same exact package codecs. Only reviewed flags
and literal script selectors qualify. The original outer invocation, including
`--`, is retained: Classic and Berry interpret that separator differently.

Explicit machine reporters, unknown flags, package additions/publishing and
watch/dev modes stay native. Direct Bun test/check/build commands stay native;
only the reviewed package-manager forms are enabled. Lifecycle policy remains
the manager's own: trusted and untrusted Bun installs were tested separately.
Unique/short install logs can save zero tokens; repeated TypeScript/Ruff paths
are the demonstrated opportunity. The [audit and verification record](../.issues/2026-11-01-rtk-yarn-bun-poetry.md)
states tested versions, exact forms and fixture limitations.

## Acceptance gate for changes and upgrades

1. Define preserved fields, recognized formats and raw fallback boundaries.
2. Reproduce the information-loss bug with a failing regression where practical.
3. Test success, nonzero exit, warnings, skipped tests, unknown lines, long/many
   diagnostics, unusual filenames and relevant structured output.
4. Check all records and fields, not just the exit code or a few markers. Use
   byte equality / reconstruction for exact contracts and structural comparison
   for presentation formats. State any normalization explicitly.
5. Measure token counts from frozen real output replayed through the filter;
   normalize measurement noise without deleting diagnostic meaning. Never use
   replay as a recovery strategy for application commands.
6. Build and validate the actual candidate release before installation. Verify
   clean patch application, metadata hashes and existing integration checks.
7. Confirm automatic routing with ordinary unprefixed calls in the active host.
   A standalone hook response or configuration file does not prove live use.
8. Record coverage, results and limitations. Preserve unrelated hooks and keep
   unvalidated routes native while repairing failures.

## Measurements and interpretation

Final fixtures, counted with tiktoken `o200k_base`:

| Fixture | Native → filtered tokens | Reduction |
|---|---:|---:|
| pytest, 30 successful tests | 589 → 376 | 36.16% |
| ESLint, 40 identical diagnostics | 829 → 368 | 55.61% |
| ESLint, two different diagnostics | 72 → 71 | 1.39% |
| Git status, 30 files sharing a directory | 360 → 299 | 16.94% |
| rg, 90 matches across 30 files | 1440 → 1130 | 21.53% |
| C++ Clang, 30 warnings with repeated long filename | 2744 → 1348 | 50.87% |
| C++ Clang, 8 errors with repeated long filename | 732 → 414 | 43.44% |

C++ fixtures used Apple Clang 21 through c++/g++/clang++; these are aliases on
this host, not three compiler implementations. Linker output was unchanged
(64 tokens). GCC-shaped diagnostics with/without columns use synthetic
roundtrip fixtures; a real GCC release, CMake and CTest were unavailable then.
The C++ source filename includes a temporary directory, so counts vary between
runs. Frozen streams and adapter hashes are in the [C++ evidence](../.issues/rtk-cpp-2026-10-31/results.json).

Follow-up with Homebrew GNU GCC 16.2.0 and CMake/CTest 4.4.5 (o200k_base):

| Fixture | Native → filtered tokens | Reduction |
|---|---:|---:|
| GCC, 30 warnings | 4570 → 3174 | 30.55% |
| GCC, 8 errors | 1232 → 914 | 25.81% |
| CMake/GCC build, 30 warnings | 4667 → 3242 | 30.53% |
| CMake/GCC build, 20 errors | 3147 → 2222 | 29.39% |
| CTest, 30 passes | 1264 → 1104 | 12.66% |
| CTest, 30 passes plus fail/skip/disabled | 1408 → 1248 | 11.36% |

Configure output, linker/template diagnostics, verbose CTest and explicit
CTest JSON/GCC SARIF had zero reduction in these fixtures. Every stream passed
full byte reconstruction. GCC 16 rejects the old JSON diagnostic format; the
real structured fixture uses SARIF stderr instead. These are frozen synthetic
outputs with long paths/names and varying temporary paths/timings; they are not
general savings rates. See [the follow-up evidence](../.issues/2026-10-31-rtk-cmake-ctest-gcc.md).

Further finite build coverage: GNU Make 3.81, Ninja 1.13.2, Maven 3.10.0,
Gradle 9.8.2 (Temurin Java 23.0.2), Vite 8.3.1 (Node 26.7.0).
Frozen fixtures with tiktoken/o200k_base:

| Fixture | Native → filtered tokens | Reduction |
|---|---:|---:|
| make/GCC warnings | 4666 → 3212 | 31.16% |
| Ninja/GCC warnings | 4710 → 3256 | 30.87% |
| make/GCC compile errors | 3184 → 2240 | 29.65% |
| Ninja/GCC compile errors | 3316 → 2372 | 28.47% |
| Maven compile errors | 7766 → 3052 | 60.70% |
| Gradle compile errors | 7978 → 3565 | 55.31% |
| Vite, 30 chunks | 1047 → 833 | 20.44% |

Every stream/status passed full reconstruction. Ordinary success/linker output
and Vite errors had no reduction; Java test output saved 0–0.49%. These fixtures
favor repeated long paths and do not establish universal or billed savings.
The [build-tool evidence](../.issues/2026-10-31-rtk-build-tools.md) records all
native/filtered streams, versions and adapter hashes. Gradle needs an approved
local socket on this sandbox even when its dependency cache is under /tmp.

Earlier retained examples: Cargo successes ~13%, TAP ~17%; pytest warning/skip
diagnostics and ESLint JSON had zero reduction. Repeated text determines the
opportunity; unique diagnostics may offer little saving.

Bytes are not tokens: the initial ESLint byte reduction overstated token savings.
Count both streams and identify the tokenizer, workload and build. These figures
exclude message/tool overhead and are not billed savings or general workload
averages. The tokenizer used had no GPT-6.1 mapping. For aggregates, divide summed
saved tokens by summed native tokens, not an average of per-command percentages.

Monitoring must show coverage and information-preservation results alongside
reduction. Zero recalls do not prove correctness. Do not assign global RTK
statistics to a session without an explicit link to that session's executions.

## Local operation and maintenance

`~/.codex/hooks.json` runs this skill's `scripts/hook.py`; the repaired runtime
is `~/.local/share/rtk-codex/rtk`. Confirm changed routing with an ordinary
unprefixed call; standalone checks do not prove live host activation.

RTK config is `~/Library/Application Support/rtk/config.toml`. Telemetry is off;
SQLite recall is bounded to 30 days, 200 entries and 10 MiB per entry. Recall
is not a complete archive, and stored raw output still needs inspection.
Managed sessions may require access to the configured data directory.
For a complete shell expression, bypass its original shell, for example
`~/.local/share/rtk-codex/rtk bypass sh -c 'git diff --binary'`.

`patches/v1.0.1-information-preservation.patch` and `scripts/build-local.sh`
reproduce the pinned repaired CLI. The script prints a candidate path; validate
it before installation. Installed `~/.local/share/rtk-codex/build.json` records
source revisions and patch/binary hashes. Preserve the verified build when
upgrading until its replacement passes the acceptance gate above.

The synthetic helpers `scripts/cpp_checks.py`, `scripts/cmake_checks.py`,
`scripts/build_checks.py`, `scripts/java_checks.py` and `scripts/vite_checks.py`
accept an optional evidence directory and check the respective real toolchains.
Optional tiktoken measures frozen real output. Versioned GNU compilers on PATH
are discovered automatically; structured checks probe SARIF support and
otherwise use JSON. Java dependencies use `/tmp/rtk-java-deps`; initial resolution
needs network, and Gradle's local locking socket may need sandbox escalation.
`scripts/native_checks.py`, `scripts/js_checks.py` and `scripts/package_checks.py`
add real Rust/Go/C, TS/Vitest/Deno and local package/Python fixtures. The JS helper
can also replay a saved Luna audit JSON without rerunning those original jobs.
`scripts/manager_checks.py` adds optional Yarn/Bun/Poetry fixtures; its docstring
lists isolated-binary environment overrides and reviewed forms.

Use the repaired binary's `gain --format json`, `gain --recalls` and
`gain --failures` as supplementary metrics under the interpretation rules above.

## Evidence and maintenance

- [Broad audit and reproductions](../.issues/2026-10-31-rtk-command-audit.md)
- [Initial source repairs](../.issues/2026-10-31-rtk-filter-repairs.md)
- [Live routing and tokenizer method](../.issues/2026-10-31-rtk-live-token-measurement.md)
- [Further compression and Git/rg evidence](../.issues/2026-10-31-rtk-second-compression.md)
- [C++ routes, live checks and limits](../.issues/2026-10-31-rtk-cpp.md)
- [CMake/CTest and real GCC](../.issues/2026-10-31-rtk-cmake-ctest-gcc.md)
- [make/Ninja, Java builds and Vite](../.issues/2026-10-31-rtk-build-tools.md)
- [Luna/Sol language and package-manager expansion](../.issues/2026-10-31-rtk-language-package-expansion.md)

Run the relevant module regressions, local `scripts/test_*.py` tests and
`scripts/check.py` for executable changes. Use `scripts/measure_tokens.py` for
synthetic output measurements. Revalidate new upstream versions and reporters
before expanding routing; update this standard when verified evidence changes.
