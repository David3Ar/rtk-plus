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
     Fix: `rtk init -g --agent claude --auto-patch`.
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

Custom filters are TOML filters (upstream rtk's format). There is no Python filter:
every filter that needed state is built into rtk-plus in Rust.

A TOML filter sees one line at a time, or the whole output for a fixed message. It
cannot keep a multi-line block (a failure header plus the lines after it), count
results, group or deduplicate, or parse JSON. If the user's tool needs that, say so:
it is a candidate for a `script` key (`plus/docs/rules.md`, "Custom filters"), built only once a
real command needs it. Do not
build a separate hook or wrapper script as a workaround.

A TOML filter only applies to commands that rtk has no built-in filter for
(`git`, `cargo`, `pytest`, … are built in and never reach TOML). Check with
`RTK_TOML_DEBUG=1 rtk <command>`: it prints whether a TOML filter matched.

### Check markers first

A filter changes what every later agent sees. Follow the filter rule
("Filter rule" in `plus/docs/rules.md` of the rtk-plus repo):

1. Collect a real output sample (`rtk bypass <command>`), for a success and a failure.
2. Before writing the filter, list the check markers with the user: the texts from
   that output an agent needs (failures, `file:line`, counts, names) and the exit
   code, with one sentence each on why. Agree on them before measuring.
3. The goal is the shortest output that keeps every marker. Shortening and rewording
   are fine, but keep the tool's own words and symbols so it stays recognisable.
   Do not invent markers or brackets the tool never prints.
4. Durations go, unless one is 1 s or more.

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
   `line_preserving = true` (only with `strip_ansi` and `replace`) keeps every line
   at its number, so the filter also runs before `cat`, `head`, `tail` and
   `sed -n 'a,bp'` in a pipe.
3. **Trust.** The user must run `rtk trust` in the directory (it covers the project file
   and the global file). Trust is a SHA-256 of the content, so every edit needs
   `rtk trust` again. Until then the filter is silently skipped. This is a deliberate
   consent step: ask the user to run it and do not pass `--yes` on their behalf.
4. **Test.**
   - Project file: `rtk verify --filter mytool` runs the inline tests. Put the
     success and the failure sample in as tests, with every marker in `expected`.
   - Global file: `rtk verify` does not run its inline tests. Compare `rtk mytool …`
     with `rtk bypass mytool …` instead.
5. **Check routing.** Pipe the hook payload from step A4 with `"command":"mytool …"`.
   Expect `rtk mytool …`. Then run `RTK_TOML_DEBUG=1 rtk mytool …` and confirm
   `matched filter: 'mytool'` and that the exit code is the tool's own.
