---
name: rtk-plus
description: Check whether RTK (rtk-plus) is installed and its hook is active, and add a custom output filter. Only run when the user invokes it.
disable-model-invocation: true
---

# rtk-plus

RTK rewrites shell commands (`git status` → `rtk git status`) through an agent
hook and compacts their output. rtk-plus is a fork that keeps the information
needed to act on a result. This skill covers two tasks: **checking RTK** and
**adding a custom filter**. Ask which one the user wants if it is unclear.

## A. Check that RTK is active

Run the steps in order. Stop at the first failure and report it with the exact
output and the fix shown next to the step. Do not change any config without asking.

1. **Binary.** Run `command -v rtk; rtk --version; cat ~/.local/share/rtk-plus/build.json`.
   The path must be the rtk-plus install (default `~/.local/bin/rtk`) and
   `build.json` must exist. If the path is `/opt/homebrew/bin/rtk` or similar,
   another RTK shadows rtk-plus on `PATH`. Fix: reinstall rtk-plus
   (`plus/install.sh`) or put its bin directory first on `PATH`.
2. **Hook configured.**
   - Claude Code: `rtk init --show`. It must show `[ok]` for Hook and settings.json.
     Fix: `rtk init -g --auto-patch`.
   - Codex: `grep -n "rtk hook codex" "${CODEX_HOME:-$HOME/.codex}/hooks.json"`.
     Fix: `rtk init -g --codex`.
3. **Hook integrity.** Run `rtk verify`. It must report no integrity failure.
4. **Rewrite works** (offline, no side effects):
   ```sh
   printf '%s' '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"git status"}}' | rtk hook claude
   ```
   Use `rtk hook codex` for Codex. Expect `"updatedInput":{"command":"rtk git status"}`.
5. **Hook live in this session.** Note the newest entry of `rtk gain --history`, run
   `git status` in a git repository, then check `rtk gain --history` again.
   A new `git status` entry means the hook is live. If there is none while steps 1–4
   pass, the agent has not loaded the hook: Claude Code needs `/hooks` review or a
   restart; Codex needs a restart.

Report as a short table: step, result, fix.

### Expected non-rewrites (not failures)

- Pipes, redirections, `;`, `&&`, `$(...)` and machine-readable modes (`--json`,
  `--porcelain`, …) run natively on purpose.
- Commands that start with `RTK_DISABLED=1` are never rewritten.
- To see raw output, use `rtk bypass <command>`. If filtered output shows
  `[full output: rtk recall <hash>]`, `rtk recall <hash>` prints what was left out.

## B. Add a custom filter

Pick the kind first:

| Kind | Use when | Status |
|---|---|---|
| **TOML filter** | Dropping, keeping or rewriting lines by regex; head, tail or line caps | available |
| **Python filter** | Parsing that needs state (grouping, counting, multi-line records) | planned: available only if `rtk custom --help` succeeds |

If the user needs a Python filter and `rtk custom --help` fails, say that this
rtk-plus build does not support it yet. Offer a TOML filter if regex rules suffice.
Do not build a separate hook as a workaround.

### Preserve before you compress

A filter changes what every later agent sees. Before writing one, collect a real
output sample (`rtk bypass <command>`) and list what must survive: failures,
file:line locations, counts, names and exit status. Keep anything you are unsure
about. Read `plus/docs/filter-contracts.md` in the rtk-plus repo for the full rules.

### TOML filter steps

1. **Location.**
   - Global: `~/Library/Application Support/rtk/filters.toml` on macOS
     (`$XDG_CONFIG_HOME/rtk/filters.toml` or `~/.config/rtk/filters.toml` elsewhere).
   - One project: `.rtk/filters.toml` in that repository.

   Append to an existing file and never overwrite it.
2. **Write the filter.** `schema_version = 1` is required once per file:
   ```toml
   schema_version = 1

   [filters.mytool]
   description = "mytool: keep result lines"
   match_command = "^mytool\\b"          # regex on the command line
   keep_lines_matching = ["^IMPORTANT", "error", "warning"]
   on_empty = "mytool: no results"

   [[tests.mytool]]
   name = "keeps results"
   input = """
   noise
   IMPORTANT x
   """
   expected = """
   IMPORTANT x
   """
   ```
   Other fields: `strip_ansi`, `strip_lines_matching`, `replace = [{ pattern, replacement }]`,
   `match_output = [{ pattern, message, unless }]`, `truncate_lines_at`, `head_lines`,
   `tail_lines`, `max_lines`, `filter_stderr`. Unknown fields are rejected.
   Use `strip_lines_matching` or `keep_lines_matching`, not both.
3. **Trust.** The user must run `rtk trust` in the directory (it covers the project file
   and the global file). Trust is a SHA-256 of the content, so every edit needs
   `rtk trust` again. Until then the filter is silently skipped. This is a deliberate
   consent step: ask the user to run it and do not pass `--yes` on their behalf.
4. **Test.**
   - Project file: `rtk verify --filter mytool` runs the inline tests.
   - Global file: `rtk verify` does not run its inline tests. Compare `rtk mytool …`
     with `rtk bypass mytool …` instead.
5. **Check routing.** Pipe the hook payload from step A4 with `"command":"mytool …"`.
   Expect `rtk mytool …`.

### Python filter steps (only if `rtk custom --help` succeeds)

Follow `rtk custom --help` and the "Eigene Filter" section of the rtk-plus README.
Summary of the design:

- A global manifest maps an argv prefix to a script. Project directories are never read.
- rtk runs the command itself and passes only the captured output on stdin. The
  script prints the filtered text. It never runs the command and cannot change the
  exit code.
- Python runs with `-I`. A crash, timeout or invalid output falls back to the raw output.
- New or edited scripts stay inactive until the user trusts them.
