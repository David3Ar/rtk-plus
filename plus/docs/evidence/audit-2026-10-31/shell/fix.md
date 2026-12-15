# Shell audit mitigation

## Confirmed defect and local protection

A fresh two-file fixture reproduces RTK 1.0.1's `wc -l` filename corruption:
native output reports `4 normal.txt`, `2 untracked file.txt`, and `6 total`;
explicit `rtk wc` reports `4 normal.txt`, `2 file.txt`, and `Σ 6`.
All three routes (native, explicit RTK, bypass) exit 0 with empty stderr.
`rtk bypass wc -l ...` preserves native stdout byte for byte, including the
complete filename, counts, total, and padding.

The local mitigation adds `wc` to the installed native hook's command exclusions
(configuration and skill guidance maintained by the parent task). This prevents
automatic routing into the defective formatter. It is not an upstream parser fix:
explicit `rtk wc` still truncates the spaced filename in the installed binary.
No upstream source or release was changed.

## Regression evidence

`rtk/scripts/check.py` now checks that the Codex hook leaves both `wc -l` with
a spaced filename and `wc -c` unchanged. Its temporary fixture compares native
and bypass stdout bytes and independently checks full filenames and counts
4, 2, and total 6. It retains the existing binary stdout, stderr, and exit-7 checks.

Before the configuration change, `rtk bypass python3 rtk/scripts/check.py` failed
with exit 1 at `AssertionError: wc -l normal.txt 'untracked file.txt'`.
After the parent task added the exclusion, the same command exited 0:
`PASS: rewrite, exclusions, binary/wc bypass, filtered failure, exit 7.`
The scoped `git diff --check` also passed.

## Review of existing shell evidence

The 19-case recorded suite has no exit-code or stderr mismatch. Its tested Git
NUL formats and rg JSON preserve data (JSON timing fields naturally vary).
The existing `ls_all` evidence needs a narrower reading than findings.md:
for the newline-containing `line\nbreak.txt`, RTK prints `644  line  24B` and
drops `break.txt`; it does not merely split the whole name across display lines.
The recorded find/diff displays do split the full name. These lossy summaries
remain unsuitable for exact enumeration, metadata, or patch evidence; use bypass
for those purposes. No broad additional suite was run, and the local wc exclusion
does not repair these other formatters or establish desktop hook activation.
