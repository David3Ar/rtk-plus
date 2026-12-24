# rtk-plus – Filters per command

Which command gets which filter, where it lives in the code, and what the measurement showed.
The rules behind it are in [`rules.md`](rules.md). Measurements: `plus/compare/compare.py`
(information retention, 17 cases) and `plus/compare/routes.py` (routes), results in
`plus/compare/results/`. Bytes are given as "native → rtk-plus" or "upstream vs. lossless".

## Custom or extended filters

| Command | Location | Behavior | Measured |
|---|---|---|---|
| `rtk err`/`test`, TAP, stderr | runner | ported from the old Rust patch | `compare.py` |
| `cargo test` | upstream handler, extended | Test-run rule: green is one line (`cargo test: 30 passed (2 suites, 0.00s)`, as upstream), red is the block of each failed test plus the total with failure count. Repeated titles (`test x ... FAILED`, `failures:`, name list) are dropped when the block names the test. With `--nocapture` there are no blocks, so they stay. Cargo progress (`Compiling`, `Running`, `Doc-tests`) is dropped; warnings, panics and test output stay. | green 40 (upstream 40), red 433 (upstream 442), `--nocapture` 472 (upstream loses name and assertion) |
| pytest | upstream's filter with four additions | Skip reasons when the invocation asks for them with `-rs`/`-ra`; warning count in the summary line; a `FAILED`/`ERROR` entry in the short summary is dropped if its failure block is already shown; `E` and location lines are never truncated, frames from pytest, pluggy and the standard library do not count as a location | upstream → rtk-plus: green with `-v` 27 → 27, red with `-ra` 404 (without skip reason and warning count) → 394, collection error 451 (without `line 2`) → 382 |
| `python -m unittest` | `cmds/python/unittest_cmd.rs`, via `rtk run --filter unittest` | Test-run rule: green is one line (`Ran 40 tests, OK`), red adds each failure block (title, traceback without unittest's own frames, message). With `-v` the lines of passing tests stay. The tests' own prints and log records are dropped. The typed interpreter runs, so a venv keeps its Python. Output without unittest's summary stays whole; `--durations`, `-h`, a pipe or a redirect other than `2>&1` stay native. | red 5574 → 631, green 4719 → 17; 762 real outputs from the session review: 2.02 MB → 0.86 MB, no failure title, error message or outcome lost |
| `node --test` | `rtk test` | only with the spec reporter (default since Node 23, checked with Node 24–26): counts in one line, on failures node's "failing tests" section with title, location, message and stack lines outside node. Passing single tests and suite headings are dropped, console output stays. Other reporters, `--test-reporter-destination` and `--watch` stay native. An earlier TAP approach was reverted because since Node 23 nobody gets TAP without a flag. | green 972 → 56, red 1697 → 624 |
| `vitest run` | `cmds/js/vitest_cmd.rs` (`filter_vitest_default`) | own filter over vitest's default reporter, because upstream 1.4.0 rewrites the summary as `PASS (20) FAIL (1)`: the total (`20 passed (21)`) is lost and the format is not vitest's. Green is one line (`Vitest: 20 passed (20), 4 files, 100ms`), red the `Failed Tests`/`Failed Suites`/`Unhandled Errors` sections as vitest prints them | green 221 → 39, red 971 → 573 |
| Test scripts (`npm test`, `npm run test`, `pnpm test`, `yarn test`, `bun run test`; pnpm also with one workspace filter, `pnpm --filter <pkg> test`/`-F <pkg> run test`) | `cmds/packages/mod.rs` | npm header and wrapper lines (`$ vitest run`, ELIFECYCLE, bun/yarn trailers) are dropped, the rest goes through the Vitest or `node --test` filter. Other runners stay as they print. Several filters, `-r`/`--recursive` and `--watch` stay native, as with upstream. | Vitest red 1005 → 573, green 243 → 39, `pnpm test` 1088 → 625, `pnpm --filter … test` 1227 → 757, `node --test` red 1183 → 590 |
| Gradle `test`/`check`/`--tests` | `cmds/jvm/test_report.rs` | green is one line (`Gradle test: 24 passed (BUILD SUCCESSFUL in 2s)`), red each failure with message and `at file:line`. Gradle prints neither the number of passing tests nor the message (default `exceptionFormat`); both come from the JUnit XML reports this run wrote under `build/test-results` (by modification time). If the test task does not run (`UP-TO-DATE`, `FROM-CACHE`), the line says so. | green 660 → 48, red 1062 → 417 (upstream 315, without message and location) |
| `gradle build` etc. with a test run | `cmds/jvm/test_report.rs` | if the run wrote JUnit reports, it counts as a test run (as above), otherwise lossless via the codec | red 1097 → 417, green 717 → 48, compile error 3856 → 2935 |
| `glab ci trace` | upstream's filter in `cmds/git/glab_cmd.rs`, extended | the timestamped job log (GitLab Runner 17+, `<time> <stream><O|E> ` before each line, `+` for a continuation) is first turned into the plain log: prefixes go, continuations are joined. Timestamps and the stdout/stderr mark are dropped (timings rule), the text is untouched; the result is the filter output of the same log without timestamps. Upstream's patterns are anchored at line start and miss nearly every line of such a log. | 14 real traces from the session review: native 287 607, upstream 278 737, rtk-plus 186 979; no command or error line lost |
| `tea` views (issues, pulls, comments, labels, repos, logins and other lists) | `src/filters/tea.toml` | only layout goes: the 2-column margin and the padding to 78 columns of tea's markdown views, the OSC 8 escapes around links (tea prints every link target as text as well, wrapped over lines), and cell padding; a table border line becomes an empty line, so every line keeps its number. Text, line breaks and relative indentation stay. `--help`, `-o`/`--output` and `tea api` stay native. Being `line_preserving`, it also runs in a pipe before `cat`, `head`, `tail` and `sed -n 'a,bp'`, which get the same lines; any other stage (`grep`, `cut`, other sed scripts) reads the text and gets native output, since tea names a CI run in some lines only inside the link escape. Repeated blank lines stay, the TOML DSL works line by line. | `routes.py` (real tea against `plus/compare/tea_mock.py`, same text after layout): list 2352 → 758, issue with comments 3599 → 1101; piped `head -n 5` 1400 → 370, list `sed -n '6,7p'` 336 → 248, issue `sed -n '19,21p'` 237 → 106, `tail -n 4` 238 → 119, `grep -v` native. 48 real renders from the session review with unchanged text, the 12 unpiped ones 31 754 → 18 391; of the 36 piped ones the hook now filters 26 (17 `head`, 6 `sed`, 3 `tail`) |
| `eslint` | runner | findings with line:column stay, `--format json` byte-identical | `compare.py` |
| `wc`, `ls`/`ls -l` | upstream handler, replaced | file names with special characters are preserved | `compare.py` |
| `docker ps` | `compact_ports` in `src/cmds/cloud/container.rs` | extends upstream's filter: ports of running containers as `host:container` (`[9000:9000]`), internal-only ports as a number (`[5432]`), bind address and `/tcp` are dropped, `/udp` stays, IPv4/IPv6 duplicates are merged, no truncation after three ports. Stopped containers have no ports. Upstream showed `127.0.0.1:9000->9000/tcp` and `9000/tcp` both as `9000`. Markers (user decision): ID, name, start of status, ports of running containers; image registry, bind address, ports of stopped containers not required. | native / upstream / rtk-plus: `docker ps` 767 / 336 (loses marker) / 337, `docker ps -a` 4622 / 1577 (loses marker) / 1578 |

## Passed through losslessly

Here upstream measurably loses content. The output reaches the agent losslessly (folded via the
codec in `src/core/prefix_codec/`, with `run.rs` as the run helper with signal relay).

| Command | Entry point |
|---|---|
| `git status --short`/`-sb`, `rg -n`, `git grep -n` (simple flags `-i -F -E -I -w -e` only) | `cmds/git/exact_cmd.rs` |
| C/C++ compilers, make, ninja, `cmake --build` | `cmds/cpp/` (fallback before clap) |
| Gradle without a test run, `tsc`, `deno check`, `go build`/`go vet`, `ruff check --output-format concise` | respective upstream handlers |
| `run build`/`run lint` with npm/pnpm/yarn/bun, `pnpm build`/`pnpm lint`, `pnpm exec tsc`, `poetry run`/`uv run` with ruff | `plus_verbatim_route` in `lib.rs`, before clap |

`git status` output stays native as a whole when one line is no plain record: the `##` branch line
(so `-sb` always), a rename, a quoted name or a file at the repository root.

`npm/pnpm run lint` deliberately runs through the script: upstream sends `npm run lint` to `rtk lint`,
which starts eslint instead of the script (measured with a ruff script: exit 2 instead of 1, diagnostics gone).

## Left to upstream

Upstream is measured as equally good or better here (bytes upstream vs. lossless):

| Command | Measurement |
|---|---|
| `cargo check`/`clippy`/`build` | 3435/1067/1624 vs. 3662/3667/1753 |
| Maven | 3062 vs. 3451 |
| `deno test` | 716 vs. 1807 |
| `ruff check` without `concise` | 2271 vs. 9413 |
| `go test` | without `-v` 506 vs. 589; `-v` green 33 vs. 880, red 506 vs. 1203, with name, `file:line` and message of each failure |
| `ctest` | green 181 vs. 5285, red with `--output-on-failure` 267 vs. 5432, with name and output of each failure |
| `ruff format --check`, `vite build` | identical bytes |
| Installs (`install`, `ci`, `sync`, `pip install`) | output is progress and banner; lossless would be everything (`pnpm install` native 410 vs. 41) |
| `git log`/`diff`/`show` | upstream limits the size (10 commits with a hint, diffs to 500 lines): native up to 248 KB on the last 12 commits, upstream at most 22 KB |
| `find` | user decision: grouping `dir/ a.py b.py`, prefix `...` and relative start path are fine. Markers: every subdirectory and every file name. native / upstream 2622 / 531, 3036 / 677, 3630 / 530, all markers present |

Unmeasured and therefore left to upstream: `tree`, `typecheck` scripts, pytest behind
`poetry run`/`uv run`, and format-changing flags (`tsc --pretty`, `tsc --build --verbose`,
`vitest --color`, Gradle `-i`/`-d`/`-s`/`-S`).

## Rewrites

- Reviewed forms go verbatim to `rtk <cmd>`. In a pipe, with a redirect of stdout or under
  `exclude_commands` they stay native, because otherwise the codec's dictionary would end up in the target.
  A redirect of stderr alone (`2>/dev/null`, `2>&1`, `2>>err.log`) keeps the route: stdout still
  reaches the agent.
- In a pipe, upstream runs no TOML filter. rtk-plus runs one marked `line_preserving` (tea)
  before stages that only show lines or pick them by number: `cat`, `head`, `tail` without
  `-f`, `sed -n 'a,bp'`. Rust filters keep upstream's rule (`cat`/`head`/`tail` only); they
  condense lines, so `sed -n` behind them stays native. The check reads the match rules the bare
  command reads, so `python3 x.py | head` costs what `python3 x.py` costs (about 2.5 ms more than
  upstream's pipe).
- `uv run` and `pnpm exec` keep the upstream rewrite of the inner tool.
- A ruff given by path (`.venv/bin/ruff check .`) runs as typed through `rtk run --filter ruff`
  and gets bare ruff's routes: `rtk ruff` would start the ruff on PATH, another version or none.
- Adjusted upstream tests, each with a reason in the test: `vitest run` is tested with
  `--bail 1`; `npm/pnpm run lint`, `pnpm lint` and `pnpm build` go through the lossless route.
