# Shorten the RTK entry point

Status: Complete
Date: 2026-10-31

Reduced rtk/SKILL.md from 136 to 30 lines, including frontmatter. Kept normal
command use, exact-output bypass, dictionary/group interpretation, evidence
recovery, the no-replay rule and conditional maintenance references. Removed
per-tool inventories and implementation details already covered by code and
the filter contracts. Moved unique runtime/configuration/build/helper details
into the existing FILTER_CONTRACTS.md; no new reference file was introduced.

Preserved the user's removal of the Homebrew prefix warning. Prose-only change.
Verified line count, skill metadata, local reference paths, workspace TOML and
diff whitespace. No executable integration changed, so builds were not rerun.
