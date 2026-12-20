# RTK: Yarn, Bun and Poetry

Status: complete

## Scope

Audit real Yarn, Bun and Poetry commands with Luna, implement finite reviewed
routes and fixes with Sol, then verify independently with Luna. Preserve original
outer argv, execution count, separate streams and exit status; exact decoding
must recover both original streams. Keep unreviewed forms native and retain the
user's unrelated SKILL.md edit.

## Verification

Luna audits → Sol implementation → independent Luna verification completed.

## Audit findings

- Luna tested Yarn Classic 1.22.22 and Berry 4.18.1 in isolated local fixtures.
  Both install lifecycles ran once. Script arguments and environment survived;
  Classic strips the explicit `--` separator while Berry forwards it. Preserve
  the outer argv rather than normalizing this difference. Existing exact codecs
  reduced frozen TypeScript diagnostics; short logs offered no useful saving.
- Luna tested Bun 1.4.4 (38afee6c8): local trusted/untrusted dependency lifecycle,
  script environment/arguments/counters, child failure status 23, and direct
  tests including pass/skip/failure and reporter boundaries.
- Luna tested Poetry 2.5.1: install/sync, pytest assertions/warnings/skips,
  environment and selection, Ruff human/JSON output and invalid options.
  Initial short fixtures roundtripped exactly but did not shrink.

Installations and fixtures are under /tmp. The Poetry setup omitted
`UV_TOOL_BIN_DIR`, temporarily creating `~/.local/bin/poetry` pointing to its
/tmp tool. Root detected and removed exactly that newly created symlink after
checking its target, restoring command availability. Future isolated setup must
set both `UV_TOOL_DIR` and `UV_TOOL_BIN_DIR`. No user project was changed. Baseline fixture/setup errors are retained as
failed attempts, distinct from corrected fresh fixtures. Bun's first replay had
a shebang escape error (status 126); only frozen replay was corrected.


## Implementation and integration

Sol added finite forms to the existing package routes, reusing the exact codecs.
Maintained manager fixtures persist native bytes before assertions and explicitly
replace the absolute executable when replaying. All original outer arguments,
streams and exit statuses are retained; counters verify one execution.

Root completed the full `rtk/scripts/check.py` with real available toolchains,
76 final local unittests, skill metadata/TOML validation and whitespace checks. Its
manager stage skipped missing PATH Yarn/Bun and found the temporary Poetry link
before cleanup. Sol separately exercised both Yarn versions, Bun and Poetry via
explicit isolated binaries. Root's ordinary unprefixed active-host Yarn/Bun
TypeScript and Poetry/Ruff calls emitted the expected dictionaries. Deliberate
compiler/lint errors returned status 1; both JavaScript counters were exactly 1.
Live-tool records are combined display output; frozen checks validate streams
separately. The skill entry remains 30 lines and its user edit is preserved.

Root recomputed all 111 Sol frozen records from the final source and compared
encoded bytes as well as both decoders against originals. This is 43 fresh
captures (including versions/setup failures) plus 68 prior Luna captures replayed
without invoking their actual tools again; these are not 111 independent builds.

During independent Luna review, root found a verifier-only bug: a renamed shim
basename caused the adapter to bypass its family route. A raw roundtrip alone
had passed trivially. The corrected verifier retains the original tool basename,
checks replay eligibility and compares actual output with the expected encoded
bytes, in addition to expansion. Superseded results remain identified explicitly.

## Independent Luna verification

- Yarn: 36 records, 22 routed and 14 native controls; real Classic/Berry CLI
  aliases distinguished from ineligible yarn.js. Encoded bytes, both decoders,
  full argv, statuses (including 23), and all execution counters passed.
- Bun: 29 records, 19 routed and 10 native; 34 routing and 8 codec probes.
  Corrected replay matched all Sol filtered stream hashes; 25-error TypeScript
  saved 1,788 bytes. Ten removed fixture directories required explicitly marked
  replay cwd substitutions; this does not re-exercise original manager behavior.
- Poetry: 7 corrected adapter replays, 12 routing and 9 codec probes, plus
  verification of the 15 original native recordings. Ruff's actual payload was
  2,508 → 1,085 bytes (the initially quoted 3,344 → 1,448 were base64 characters).
  Native evidence covers Poetry 2.5.1 only; no new native jobs were needed.

Frozen fixture token counts (o200k_base; not general/billed savings):

| Fixture | Native → filtered | Reduction |
|---|---:|---:|
| Yarn Classic, 25 TypeScript errors | 1116 → 855 | 23.39% |
| Yarn Berry, 25 TypeScript errors | 925 → 664 | 28.22% |
| Bun run typecheck, 25 errors | 987 → 726 | 26.44% |
| Poetry run Ruff, 20 errors | 679 → 440 | 35.20% |

Short install/test output often saved zero. Direct Bun test/check/build,
machine reporters, unreviewed flags and operations remain native. No universal
coverage of future versions, plugins or reporters is claimed.

[Archived phase evidence and final-report index](../evidence/yarn-bun-poetry-2026-11-01/README.md).


The final maintained replay helper also rejects a raw bypass explicitly. Its new
regression failed before Sol's guard, then passed. Luna independently exercised
the final helper with a frozen Bun TypeScript case; expected compact bytes,
separate stream decoding, exit 1 and counter 1 all passed. Root reran the full
76-test suite after this assertion-only harness change; the actual routes and
codecs did not change after the full integration check.

Task changes are committed separately; the user's four-line SKILL.md indentation
change is intentionally excluded. Temporary audit tools/fixtures are removed
after evidence preservation; the audit-created Poetry user-bin link is absent.
