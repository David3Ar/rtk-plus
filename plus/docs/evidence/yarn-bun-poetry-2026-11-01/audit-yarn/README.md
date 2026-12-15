# Isolated Yarn RTK audit

All files, Yarn package installs, fixture projects, caches, homes, and captured streams are under this directory. No global Yarn or Corepack setup was added.

- `audit.json` is the untouched first pass. It contains each original native command's full stdout/stderr, exit status, argv, counters, and codec candidate. It also retains the first fixture errors: Classic build used CommonJS in an ESM package; Berry first lacked its cache directory.
- `audit-fixed.json` is a distinct corrected-fixture pass. Classic 1.22.22 succeeds; its Berry attempt still records immutable-lock failure under `CI=1`.
- `audit-berry-final.json` is a separate fresh Yarn 4.18.1 fixture with network disabled and lock creation permitted. It includes successful lifecycle install and script runs.
- `audit-no-separator.json` records distinct invocations of both script-argument forms, with complete streams.
- `audit-lifecycle-fail.json` captures fresh failing postinstall fixtures. Classic exits 23 and Berry exits 1; both retain the lifecycle stdout/warning markers and increment the counter once.
- `audit-final.json` aggregates all runs and keeps each run labelled; it does not replace the original raw audit.
- `audit_yarn.py`, `audit_yarn_fixed.py`, `audit_berry_final.py`, and `audit_no_separator.py` are the one-shot command scripts. Do not rerun them in this populated directory: they execute installs/scripts. Recreate in a fresh audit root and preserve each generated JSON immediately.

For the measured candidate savings, `package_routes.compact` processed only frozen real Yarn output; `exact_routes.expand` reconstructed each original stream exactly. Current RTK hook eligibility remains false for Yarn, so these are candidate measurements only.
