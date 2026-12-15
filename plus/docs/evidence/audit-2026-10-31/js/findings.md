# RTK 1.0.1 JS/TS and shell audit

## Scope and method

Ran 11 synthetic cases in `/tmp/rtk-luna-js` using installed Node 26.7.0, npm 11.19.0, TypeScript 7.0.2, ESLint 10.11.0, and Prettier 3.9.9. `run_suite.py` rebuilds the fixtures and compares direct executable calls with explicit RTK wrappers. Outputs were ANSI-stripped and byte-counted; exit status and diagnostic markers were recorded in `results.json`. No install or network access was used.

## Findings

- All 11 direct-versus-wrapper cases preserved the expected exit status: npm success/failure, tsc errors/success, ESLint mixed and warning-only, ESLint JSON, Prettier success/failure, and shell pipeline/pipefail boundaries.
- `rtk npm run build` and the synthetic npm script failure removed npm's package header while retaining emitted output, failure text, path, and exit 7.
- `rtk tsc` retained both TypeScript diagnostic lines and added counts. Clean TypeScript exits 0.
- `rtk lint` is intentionally an overview: in the mixed case it drops per-diagnostic message/position details such as “Missing semicolon” while retaining file/rule counts. Use bypass when those details are needed.
- **Confirmed lossy machine-output behavior:** `rtk lint src/lint-error.js --format json` returns RTK's text summary (152 bytes in this fixture) instead of ESLint JSON (1,099 bytes); the JSON keys `filePath`, `ruleId`, and `errorCount` are absent. `rtk hook check --agent codex eslint ... --format json` maps to the same wrapper, so automation expecting JSON must use `rtk bypass eslint ... --format json`. Candidate fix: pass through machine-readable ESLint formats, or explicitly bypass them.
- `rtk prettier --check` preserves the observed exit statuses; its passing output is summarized, while the failing case retains Prettier's diagnostic.
- `rtk run` preserved shell pipeline status and `pipefail` behavior in these cases.

## Integration and infrastructure

- `rtk hook check --agent codex` successfully produced RTK rewrites for npm, tsc, and eslint. The nested exec command runner did not appear to apply those rewrites to direct shell invocations, so these measurements compare explicit wrappers to direct commands; they do not establish runtime Codex hook activation.
- `rtk bypass` was used for exact file access and suite invocation. `rtk gain --format json` failed before reporting because the sandbox blocks opening RTK's tracking database (`Error code 14: Unable to open the database file`). This is infrastructure access, not a filter result. Hook check itself exited 0 for all three commands.
