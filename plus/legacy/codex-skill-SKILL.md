---
name: rtk
description: Use selectively enabled, locally repaired RTK filters to reduce repetitive shell output while preserving diagnostics, structured data and execution results.
---

# RTK

Preserve diagnostic meaning before saving tokens.
Write ordinary shell commands; the configured hook selects reviewed filters.
Unreviewed command forms and shell expressions run natively.
Eligibility is command-specific, not approval of every flag in a tool family.

For byte-exact source, patches, inventories or structured data, prefix the
original command with `RTK_DISABLED=1`, or use
`~/.local/share/rtk-codex/rtk bypass <command>`.
This does not disable filters explicitly nested inside that command.

Expand `@N` using the dictionary printed in the output.
In CTest, `@next` means the complete name in the immediately following result.
For grouped tests, combine the shared file/outcome header with each test suffix.

If output is incomplete or suspicious, inspect its emitted raw-log/recall
reference or use a scoped read-only query. An empty summary proves no absence.
Never rerun a mutation or a test with possible side effects to recover output.

For filter changes, route expansion, upgrades or troubleshooting, read
[FILTER_CONTRACTS.md](../docs/filter-contracts.md); consult
[FILTER_EXAMPLES.md](../docs/filter-examples.md) when an output format needs explanation.
Run `python3 ~/.codex/skills/rtk/scripts/check.py` after integration changes.
New/changed hook definitions need review in Codex `/hooks`; confirm live routing.
