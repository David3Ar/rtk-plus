# Yarn/Bun/Poetry evidence

These are archival captures, not portable setup scripts. Original commands,
streams, failures and temporary paths remain recorded. Do not execute archived
one-shot audit scripts in a populated fixture directory. Use the maintained
`rtk/scripts/manager_checks.py` with fresh temporary fixtures for future checks;
its docstring lists optional isolated-binary environment overrides.

Final independent results:

- `verify-yarn/results.json`: 36 cases; alias adjustments from yarn.js to the
  actual yarn CLI name are explicit, not an enabled yarn.js route.
- `verify-bun/results.json`: 29 cases; the superseded raw-only replay is
  explicitly invalidated. Corrected replay preserves the bun basename and
  compares encoded bytes, not just reconstruction.
- `verify-poetry/verdict-corrected.json` and
  `verify-poetry/sol-replay-and-boundaries-corrected.json`: 7 corrected adapter
  replays. Earlier verdict/replay files are superseded; see replay-incident.json.
- `sol/results.json`: 111 phase records, including 43 fresh captures and 68
  frozen audit replays. `final-frozen-check.json` recomputes their encoded bytes
  using the final source without invoking any tool.
- `live-routing.json`: ordinary active-host calls, combined tool display output.
  Other phase records check separate stdout/stderr bytes.

Temporary replay working directories can differ from removed native fixture
paths; reports identify this substitution. Shim execution proves adapter behavior
and invokes no package-manager jobs. Version-specific native behavior comes from
real captures. Unique/short logs can have zero savings; token measurements use
`o200k_base` and repeated diagnostic fixtures, not general workload rates.

Poetry setup briefly created a user-bin symlink because UV_TOOL_BIN_DIR was
omitted. Root removed exactly the audit-owned link after checking its target.
The corrected audit file preserves this incident. No user project was changed.

The task issue records completion, final checks, limitations and source hashes.
