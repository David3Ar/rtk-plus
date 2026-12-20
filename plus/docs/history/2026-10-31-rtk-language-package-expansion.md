# RTK language and package-manager expansion

Status: Complete
Date: 2026-10-31

User-requested workflow: Luna agents run real synthetic experiments, Sol agents
implement evidence-backed filters/fixes, and separate Luna agents verify them.
Priorities: JS/TS checks/tests, Rust/Go/direct C, Python checks, and package
manager install/script/tool wrappers. Other missing ecosystems are inventoried.

Preserve every diagnostic, unknown record, stream and exit/signal status.
Prefer reversible existing dictionaries; machine interfaces and unvalidated
forms stay native. Execute outer package-manager wrappers exactly once.
No user projects or side-effecting commands are replayed for log recovery.

Existing local edits to rtk/SKILL.md belong to the user and are outside this task.
Keep the entry point at its established short length. Root owns integration,
contracts/evidence, regression checks, final review and commits.

## Phases

- Luna audits: JS/TS, compiled languages, package managers.
- Sol implementation from frozen outputs and reproducible cases.
- Independent Luna real-tool verification and regressions.
- Root integration, complete checks and final evidence/limits.

## Implemented scope

- Rust Cargo build/check/clippy, Go build/test/vet, direct C compiler aliases.
- TypeScript checks/builds, finite Vitest run, Deno check/test.
- Ruff checks and format --check.
- Reviewed npm/pnpm install/project-script forms and shorthands, pnpm tsc exec,
  uv sync/run pytest/Ruff, and pip/uv local installs. Every outer command runs
  once with original argv/environment/lifecycle and separate streams/status.
- New filters use exact dictionaries instead of unreviewed lossy binary routes.
  Unknown/machine/watch/autofix and unvalidated forms remain native.

## Audit findings and repairs

Luna's first phase recorded 17 native language cases, nine JS/bundler cases and
41 package/Python commands. The unreviewed binary's Vitest/Deno candidates merged
streams; Deno test dropped pass/skip/console records. Our old hook did not admit
these candidates. Sol's exact Python routes preserve the complete frozen outputs.
TypeScript's old candidate increased output size; profitable exact path sharing
was instead established on additional real long-path diagnostics.

Root reproduced a native-output/protocol-header collision: the old decoder
could mistake literal text for its own header and lose bytes. Sol added a visible
single-level literal envelope and defensive malformed/unknown decoding. Luna
independently reproduced the pre-fix failure and verified the fix, including
cross-kind/nested/binary/control payloads and unchanged ordinary dictionary bytes.
Legacy Git/rg decoding was covered too; the same boundary is applied to CTest.
Luna's final CTest follow-up passed 37 targeted vectors and retained the old
40-test dictionary snapshot byte-for-byte, including malformed @next fallback.

## Verification and artifacts

All 71 final regression tests passed. The Sol checks record 21 native,
15 JS (eight fresh + seven frozen Luna baselines)
and 36 package/Python cases: 72 full stream/status comparisons, including 65 new
real jobs. Final filters reproduce stored filtered bytes and reconstruct every
original stream exactly. The complete existing scripts/check.py suite passed
with all new real jobs included; final decoder changes use targeted regression
and frozen-output rechecks rather than replaying real mutations.

Independent cross-review:

- Luna JS auditor verified native routes with 22 real cases, 16 adapter replays,
  literal/control/boundary probes and ordinary unprefixed live Cargo routing.
- Luna package auditor verified JS with eight own real runs, live TypeScript,
  stream/record preservation and native reporter/watch boundaries. Its legacy
  follow-up passed 31 targeted vectors and 26 focused regressions.
- Luna native auditor verified all 36 package cases by independent frozen replay,
  exact outer argv, execution counter, separated streams/status, plus own actual
  npm/pnpm lifecycle/script, uv pytest selector and live Ruff probes.

The independent package harness initially mishandled absolute pip/uv executable
paths and repeated two installs inside disposable /tmp targets, then crashed
before persisting their full streams. No user environment was touched. Those
attempts remain status-only; they were not rerun for recovery. A hand-authored
uv wheel was invalid. Successful Sol wheel originals were independently replayed
through a corrected absolute one-shot shim. The flawed audit script is not
shipped; only its limitation report and safe verification entry point are kept.

All phase JSONs contain full frozen streams (text or base64), versions and status.
Recorded verifier scripts capture the experiment procedure and retain their
original temporary paths; maintained reproduction/smoke checks are the scripts
under rtk/scripts. Artifact hashes, final source hashes
and final frozen comparisons are in [manifest.json](../evidence/language-package-2026-10-31/manifest.json).

- Luna audits: [native](../evidence/language-package-2026-10-31/audit-native.json),
  [JS](../evidence/language-package-2026-10-31/audit-js.json),
  [packages](../evidence/language-package-2026-10-31/audit-packages.json).
- Sol outputs: [native](../evidence/language-package-2026-10-31/sol-native.json),
  [JS](../evidence/language-package-2026-10-31/sol-js.json),
  [packages](../evidence/language-package-2026-10-31/sol-packages.json).
- Luna verification: [native](../evidence/language-package-2026-10-31/verify-native.json),
  [JS](../evidence/language-package-2026-10-31/verify-js.json),
  [legacy](../evidence/language-package-2026-10-31/verify-legacy.json),
  [CTest](../evidence/language-package-2026-10-31/verify-ctest.json),
  [packages](../evidence/language-package-2026-10-31/verify-packages.json).

## Example measurements and limits

Output-only tokens with o200k_base; long repeated paths/names favor these fixtures:

| Real fixture | Native → filtered | Reduction |
|---|---:|---:|
| Cargo check warnings | 4405 → 3410 | 22.59% |
| Go verbose pass/skip subtests | 1420 → 727 | 48.80% |
| Clang C warnings | 2984 → 1385 | 53.59% |
| TypeScript long-path errors | 1480 → 1039 | 29.80% |
| Configured verbose Vitest | 1533 → 1200 | 21.72% |
| Deno check errors | 4278 → 1887 | 55.89% |
| npm typecheck wrapper | 1545 → 1103 | 28.61% |
| Ruff direct/uv wrapper | 1259 → 818 | 35.03% |

Unique logs, short/ANSI/structured output and several successes save zero. These
are not universal rates or billed savings. Yarn/Bun/Poetry, Jest, mypy/Pyright and
.NET were unavailable; Swift was inventoried but not exercised. They remain
outside automatic filtering. Existing user changes to the 30-line SKILL.md are
preserved outside this commit; no hook definitions/trust or Rust CLI build changed.
