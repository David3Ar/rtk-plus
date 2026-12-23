# rtk-plus – Rules and decisions

What applies to every filter and every change to rtk-plus. Which command gets which filter is
in [`filters.md`](filters.md); how to work on it is in [`development.md`](development.md).

## Principles

| Topic | Decision |
|---|---|
| Base | Upstream `v1.4.0` (remote `upstream`, branch `plus`). Built with `--no-default-features`, so only the Apache-2.0 parts, without the BUSL-1.1 engine. |
| Layout | The repo root is the upstream source tree. Everything of our own lives in `plus/`: `install.sh`, `uninstall.sh`, `skill/`, `compare/`, `docs/`, `legacy/`. |
| Filter choice | Per the filter rule below. |
| Where filters live | Filters with measured evidence are written in Rust, grouped by tool family (`src/cmds/<family>/`). Custom user filters are upstream's TOML filters. |
| Test runs | A test invocation shows how many tests ran and whether all passed. Green: one line with the counts. On failures, add title, location and message of each failed test. Names of passing tests only if the invocation explicitly asks for them (e.g. `pytest -v`). The raw output stays reachable via `rtk recall`. |
| Value before build | A filter or rewrite is only built if the form occurs in an agent's everyday work (default invocation, current tool version). Savings on a form nobody calls are no reason. |
| Hook policy | Upstream rewrites stay active; our filters replace the measured forms. The blocklist (`PLUS_BLOCKLIST` in `src/core/config.rs`) disables rewrites only for forms no agent calls in everyday work and where upstream loses check markers (filter rule, point 3). It is currently empty. |
| Skill | Optional and only on explicit user invocation (Claude Code: `disable-model-invocation: true`; Codex: `agents/openai.yaml` with `allow_implicit_invocation: false`). It explains how to check whether RTK is active and how to add custom filters. Not needed for operation; the hook always applies. |
| Custom filters | Upstream's TOML filters (`.rtk/filters.toml` or global, approved via `rtk trust`, SHA-256 per file). No Python: filters that need state are written in Rust, TOML covers line-level filters. A `script` key (output piped via stdin to `python3 -I`, script hash in the trust record, fail-open) comes only once a real command needs multi-line blocks, counting or parsing. |
| Telemetry | Off. rtk-plus builds compile in no endpoint (`plus/release.sh` and `plus-linux.yml` clear `RTK_TELEMETRY_URL`; upstream sets it only in its release workflow), so nothing is sent, and `rtk init` asks no consent question (`consent_asked` in `src/hooks/init/mod.rs`). |
| Commits | One commit per filter or family, prefix `plus(<name>)`. The author address is the GitHub noreply address, never a real email (see `development.md`). |

Why a fork instead of the old setup: the filters were split between a Rust patch and a Python
hook. The Python hook cost about 43 ms per Bash call, a Python route about 50 ms on top.
Upstream 1.3.0 lost information in 13 of 14 measured cases (`plus/compare/results/`).

Goal: rtk-plus is a staging area, not a competitor. Every change should become a pull request
to rtk-ai/rtk; once they are merged, the fork is closed.

## Filter rule

Applies to every filter, our own and adopted ones.

1. **Check markers first.** For each form (command and situation, e.g. `go test` red,
   `find -type f`), what must be present is fixed before any measurement: strings from the
   native output and the exit code, each with a one-sentence reason. The list lives in
   `plus/compare/route_cases.py` or `compare.py` and is committed before a candidate is
   measured. After measuring, markers change only by a decision of the user.
2. **Target output.** The goal is the shortest output that contains all check markers and stays
   in the tool's style. There is no "short enough" and no size limits. Truncating with an
   `rtk recall` hint is allowed as long as all markers stay visible.
3. **Getting there.**
   - If upstream reaches the target output or is on par, we take upstream.
   - If upstream comes close, we extend upstream's filter with what is missing (example: pytest).
   - If no candidate convinces, we build our own filter that produces exactly the target output.
   - The blocklist (native output) exists only for forms no agent calls in everyday work and
     where upstream loses markers, and only after measurement. An everyday form is repaired,
     not blocked. Example: `docker ps` was briefly blocked because an image marker was too
     strict; the right fix was repairing upstream's port rendering.
4. **Tool style.** Shortening and rephrasing are allowed, but the output's origin must be
   recognizable: keywords, characters and format come from the tool (`--- FAIL:`,
   `failed | passed (N)`, `error[E0308]`). Characters the tool never prints do not go in.
   - Met: `Vitest: 1 failed | 20 passed (21), 5 files, 136ms` – a line of our own, but with
     vitest's vocabulary.
   - Violated: upstream's `go test` with `[FAIL] TestTable/sub_case_0`. Go prints no square
     brackets, and `--- FAIL:` is lost.
5. **Timings** are dropped unless notable: a test or package taking 1 s or more keeps its time
   (`--- FAIL: TestX (2.31s)`).
6. **Measurement** is done by subagents (Sonnet). They build, run `routes.py`/`compare.py` and
   report only a table: form, bytes per candidate, missing markers, style violations, distance
   to the target output.
