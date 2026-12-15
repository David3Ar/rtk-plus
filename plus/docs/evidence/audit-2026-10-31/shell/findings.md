# RTK 1.0.1 shell wrapper audit

Ran 19 synthetic, read-only wrapper comparisons across Git, ripgrep, find, ls, and wc. Fixtures are under `/tmp/rtk-luna-shell/fixture`; the runner recreates them. Each result records native/RTK stdout, stderr, exit status, and ANSI-stripped output byte counts in `results.json`.

## Confirmed issue

`rtk wc -l normal.txt 'untracked file.txt'` preserves counts but corrupts the second filename in the displayed summary:

- Native: `       2 untracked file.txt`
- RTK: `2 file.txt`

Reproduction: run `python3 reproduce.py`, then in `/tmp/rtk-luna-shell/fixture`, run `/opt/homebrew/bin/rtk wc -l normal.txt 'untracked file.txt'`. The native hook rewrite probe also rewrites `wc -l normal.txt` to `rtk wc -l normal.txt` (rewrite exit 3), so this behavior is on the hook's routing path when active. For exact output, `/opt/homebrew/bin/rtk bypass wc -l normal.txt 'untracked file.txt'` returns native output including the full filename.

## Results and intentional summaries

- 19 comparisons; zero exit-code mismatches and zero stderr differences.
- Git status porcelain v1 `-z` and porcelain v2 `-z` outputs, Git NUL-delimited log format, rg JSON, rg context (including a newline-containing path), rg match count, no-match exit 1, and invalid-pattern exit 2 were preserved in these fixtures.
- `rtk find` deliberately summarizes/filter-limits broad output (including `.git` entries), and `rtk ls -la` emits a compact listing. These are lossy summaries; use `rtk bypass` when complete enumeration or native metadata matters. In `find`, newline-containing filenames appear split across display lines. In `ls`, the newline filename is actually truncated (`line\nbreak.txt` loses `break.txt`); see the Sol correction in `fix.md`.
- `rtk git diff` summarizes headers/statistics while retaining the tested changed hunks; it renders newline-containing filenames across lines in its summary. Use `rtk bypass git diff ...` for exact patch evidence.
- Across this small suite, RTK stdout was 1,623 ANSI-stripped bytes shorter in aggregate; this includes wc and is not a general savings estimate.

`results.json` includes nine `rtk rewrite` probes. All returned exit 3 with an RTK command, including machine-oriented Git, rg JSON, find, ls, and wc commands. This confirms rewrite routing, not that the desktop hook is active in every runtime context.
