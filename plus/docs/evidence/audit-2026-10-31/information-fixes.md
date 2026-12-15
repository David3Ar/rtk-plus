# Information-preservation rules

Status: skill mitigation complete; installed RTK formatters remain upstream defects.
Scope: `rtk/SKILL.md` and this report only; no global configuration, hooks,
upstream source, or commits changed by this subtask.

## Decision

Information preservation is priority 1; savings are secondary. Replace automatic
lossy rewriting with native/bypass output by default. Remove only the RTK
PreToolUse command from the installed Codex hook configuration, preserving
unrelated hooks. The parent task owns that global change and verification.
A longer command exclusion list cannot protect meaningful output from unknown
formatter omissions. Do not invent an unsupported `[hooks].enabled` setting.

The skill no longer recommends pytest/Cargo/Go filters for routine runs or
ESLint summaries as a sufficient first observation. Even successful runs may
emit meaningful warnings, skip reasons, filenames, counters, or payloads.
Opt-in filtering requires validation for the actual use and inspection of every
relevant raw detail. A few passing fixtures cannot establish semantic losslessness.

Raw data retained in a database is distinct from relevant information actually
seen by the model. Recover only from an emitted recall ID/raw-log path; inspect
it before interpretation. Without recovery, use a scoped read-only query.
Never replay mutations or potentially side-effecting tests merely for output.
Treat truncation, missing logs, and unavailable recovery as evidence gaps.

## Confirmed evidence reviewed

| Route | Information omitted or changed | Safe local route |
| --- | --- | --- |
| `rtk wc -l` | `untracked file.txt` becomes `file.txt`; native counts survive but association is corrupted | Native/bypass preserves full filename, exact counts and formatting |
| `rtk ls -la` | For `line\nbreak.txt`, displayed `644  line  24B` drops `break.txt` | Native/bypass; use NUL-safe enumeration if consuming filenames |
| `rtk lint ... --format json` | ESLint JSON becomes a human summary; positions/full messages and JSON keys disappear | `rtk bypass eslint ... --format json` |
| `rtk cargo test ... -- --nocapture` | Failure name, panic location, assertion text and left/right evidence disappear | `rtk bypass cargo test ...` from the start |
| `rtk pytest` mixed outcomes | Warning content and intentional skip reason disappear | `rtk bypass pytest ...` from the start |
| `rtk err clang++ ...` linker failure | Unresolved symbol and referencing function disappear | Native/bypass compiler command |
| `rtk err make ...` | Meaningful failure payload and successful target payload disappear | Native/bypass make command |
| `rtk err javac ...` failures | Final exact `1 error` count disappears in two fixtures | Native/bypass compiler command |
| `rtk diff` | Unified patch headers, paths/context and format become a compact changed-line summary | Native/bypass original `diff -u` command |

Evidence: [shell findings](shell/findings.md), [shell correction](shell/fix.md),
[JS findings](js/findings.md), [language findings](languages/findings.md),
[native findings](native/findings.md), and `cli/results.json`.
The shell correction explicitly distinguishes dropped filenames from merely
split display lines. CLI's `diff` comparison uses `rtk diff` without `-u`, while
the recorded rewrite retains `-u`; it establishes explicit formatter behavior,
not successful execution of that exact rewritten hook command.

All reviewed suites are bounded samples, not a universal contract. Matching
exit codes and counts did not prevent the omissions above. Existing native/
bypass samples restore relevant evidence; this documentation change performs
no broad re-audit or replay of build/test mutations. The CLI samples preserve
small jq JSON payloads and archive/pipeline output; their limited size does not
justify a general filter exception or losslessness claim.

## Verification

- Read recorded stdout/stderr and paired argv for the cited findings.
- `rtk bypass python3 .system/skill-creator/scripts/quick_validate.py rtk`:
  `Skill is valid!`.
- Hook removal and integration regression checks are owned by the parent task
  and its verification agent; this subtask does not claim runtime activation
  or global protection before those checks complete.
