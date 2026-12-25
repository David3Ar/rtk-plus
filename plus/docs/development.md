# rtk-plus – Development

## Build and test

```sh
cargo build --release --no-default-features
cargo test --no-default-features -p rtk --no-fail-fast
cargo clippy --no-default-features --all-targets
cargo fmt
```

- Always run tests with `--no-fail-fast`. Without it, cargo aborts at the first failing test binary.
- Do not start tests in parallel with a build. The watch test in `ng_build` otherwise times
  out, although it is green on its own.
- Upstream treats dead code as an error. When replacing a filter, also delete the orphaned
  variants and helper functions.

Use a local build instead of the release (also for platforms without a prebuilt binary):

```sh
cp target/release/rtk ~/.local/bin/rtk
rtk init -g --agent claude --auto-patch   # Codex: rtk init -g --codex
```

## Comparisons

```sh
python3 -I plus/compare/compare.py REF_BIN "$PWD/target/release/rtk"
python3 -I plus/compare/routes.py  REF_BIN "$PWD/target/release/rtk" [--only FAMILY] [--dump DIR]
```

- `REF_BIN` is an upstream binary (e.g. from `git worktree add /tmp/up v1.4.0`, built with
  `--no-default-features`). Give both paths as absolute paths.
- `compare.py` checks information retention, `routes.py` checks the routes using the cases in
  `route_cases.py`. Fixtures are created under `/tmp/rtk-plus-routes/<case>`.
- A case is lost (LOST) as soon as a check marker is missing or the exit code differs.
  Test runs have `summary=True`: there "kept" is enough, the output need not be lossless.
- The development machine has no yarn or poetry; those families have fixture tests only.
- Do not run the old evidence scripts in `plus/legacy/scripts/` unchanged; they write to
  `~/.codex/skills/.issues/`.
- Old baseline for comparisons: `v1.0.1` plus `plus/legacy/patches/`.

## New or changed filter

1. Define check markers with a reason in `route_cases.py` or `compare.py` and commit them
   before measuring ([`rules.md`](rules.md), filter rule).
2. Measure upstream. If it reaches the target output, upstream stays.
3. Otherwise extend or build a filter in `src/cmds/<family>/`, with Rust tests.
4. Measure, and record the result in [`filters.md`](filters.md).
5. One commit per filter or family, prefix `plus(<name>)`.

## Commits and publishing

- Commit only with the GitHub noreply address, never with a real email. Once in each clone:
  `git config user.email "57985927+David3Ar@users.noreply.github.com"`.
- Do not commit local paths or usernames in measurement logs (`~` instead of `/Users/…`).
- Public repo: <https://github.com/David3Ar/rtk-plus>, fork of `rtk-ai/rtk`,
  default branch `plus`.

## Release

```sh
plus/release.sh plus-v1.4.0.1 [--only]
```

Builds `--no-default-features` for this machine (`aarch64-apple-darwin`). The workflow
[`plus-linux.yml`](../../.github/workflows/plus-linux.yml) builds `x86_64-unknown-linux-musl` and
`aarch64-unknown-linux-musl` from the same commit on native runners: tests first, then a
statically linked binary. The script pushes the branch, dispatches the workflow and waits for it;
if the workflow fails, nothing is tagged or released. It publishes `rtk-plus-<target>.tar.gz` per
target (binary, skill, `uninstall.sh`, `LICENSE`, `release.json`), `install.sh` with the
release's tag and checksums built in, and `checksums.txt`. It tags HEAD, pushes the tag, creates
the release as latest, then writes the install command of each agent with the SHA-256 of that
`install.sh` into `README.md`, between `<!-- install:begin claude … -->` or `… codex …` and
`<!-- install:end -->`, and commits and pushes it; if one of the two blocks is missing or doubled,
it stops before the build. `--only` finally deletes all other `plus-*` releases and tags. Never
reuse a tag: GitHub's CDN keeps serving the old asset under the same URL, and the checksum check
fails.
Tags start with `plus-`, never `v`, so they don't collide with upstream's.

## Upstream update

```sh
git fetch upstream --tags
git rebase vX.Y.Z            # branch plus; conflict in README.md → keep the rtk-plus version
cargo test --no-default-features -p rtk --no-fail-fast
python3 -I plus/compare/compare.py … && python3 -I plus/compare/routes.py …
```

During the rebase: our solution stays only if it is better or broader than upstream's;
otherwise upstream's is taken (filter rule, point 3).
