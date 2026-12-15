# RTK CLI preservation audit

## Scope and method

- Reproducible runner: `~/.codex/skills/.issues/rtk-audit-2026-10-31/cli/reproduce.py`.
- Captured results: `results.json` beside this file.
- RTK version: 1.0.1. At audit start the hook configuration mapped `PreToolUse` / `Bash` to `/opt/homebrew/bin/rtk hook codex`; the parent subsequently removed only that handler.
- Ran 21 native-versus-RTK cases across jq/JSON, curl HTTP responses, archive listings, diff, shell text pipelines, a selected environment, ShellCheck, and Make. All inputs were synthetic. HTTP checks used an ephemeral `127.0.0.1` server that was closed in `finally`; no external network, installs, host environment dump, or project mutation was used.
- `rtk rewrite` classified 8 tested commands as rewritten and 13 as having no supported hook route. The latter were compared using `rtk bypass` where a paired RTK run was useful. Availability checks found ShellCheck and Make installed.
- Exit status matched in all 21 cases. All explicit markers found in native output also appeared in RTK output. Stdout matched byte-for-byte in 17/21; stderr matched in 20/21. ANSI-stripped byte counts are recorded in the JSON for secondary size comparison.

## Material result: `rtk diff` removes context

For a one-line replacement, native `diff -u` emitted 187 bytes after ANSI stripping. The paired explicit wrapper was `rtk diff a b`; the recorded rewrite keeps `-u` (`rtk diff -u a b`), which was not the paired invocation. The explicit wrapper emitted 35 bytes and retained the changed old/new lines plus line number, but removed the file headers, timestamps, hunk header, and the unchanged `alpha` / `gamma` context. Both exits were 1, and the `REMOVE_MARKER` / `ADD_MARKER` payloads remained. This is deliberate lossy compression of useful context; use `rtk bypass diff -u ...` when headers or surrounding lines matter. The runner verified that the bypass output is byte-for-byte equal to native output.

## Other observed differences

- `rtk json <file>` preserved valid JSON and all values, but added one trailing newline versus `cat`; the result still parsed as JSON.
- Explicit `rtk curl` was tested even though `rtk rewrite curl ...` reports no supported hook route (so ordinary curl is not automatically routed). Success JSON, plain-text body, and malformed JSON bodies were retained. An HTTP 404 with `-w` retained status and body but added a final newline. With `-f`, both commands exited 22 and returned no body; RTK prepended `FAILED: curl ` to curl's stderr diagnostic. No response marker was lost.
- `rtk env -f RTK_SAFE_` preserved both selected synthetic variable names and values, adding a category header. The native subprocess had only those two variables; no host environment values were enumerated.
- The jq hook route (`rtk jq`) preserved valid compact JSON exactly and preserved malformed-input exit 5 and its diagnostic.
- `tar -tvf`, `unzip -l`, and `zipinfo -l` had no supported hook route. Their paired `rtk bypass` outputs preserved the member name and listing metadata exactly.
- `sed`, `awk`, and `sort | uniq` pipelines had no supported hook route; `rtk bypass sh -c ...` matched native output exactly.
- ShellCheck's JSON output and Make's dry-run output matched exactly through their RTK routes. The synthetic Make failure preserved its diagnostic marker and exit status 2.

## Candidate guidance for Sol

1. Treat `rtk diff` as a lossy review summary. For patches, forensic diagnosis, or any task where unchanged context and file/hunk metadata carry meaning, select `rtk bypass diff ...` from the start; do not rerun a mutation to recover output.
2. Distinguish “no supported hook route” from filtering: curl, env, archive listing commands, and shell text pipelines were not rewritten by `rtk rewrite`. An explicit wrapper invocation can still behave differently (curl stderr framing, env presentation), so the hook result alone does not describe every RTK command.
3. The other tested differences were framing or presentation changes, not lost fixture markers. Continue to compare statuses and diagnostics as well as token/byte reduction.

The complete argv, stdout/stderr, exit codes, rewrite classifications, marker checks, JSON parse probes, and ANSI-stripped byte counts are in `results.json`.
