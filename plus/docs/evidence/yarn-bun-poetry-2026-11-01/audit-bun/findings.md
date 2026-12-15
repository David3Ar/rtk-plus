# RTK Bun first audit — 2026-11-01

## Evidence and setup

Bun was absent from PATH. I downloaded the official pinned Bun v1.4.4 macOS ARM64 release into this directory, without changing global config: [Bun installation docs](https://bun.sh/docs/installation). Version/revision: `1.4.4`, `1.4.4+38afee6c8`. Binary SHA-256 and current `package_routes.py`, `prefix_output.py`, `hook.py`, and `exact_routes.py` hashes are in `audit.json`.

All fixtures, package-manager caches, install roots, counters, and replays are under `/tmp/rtk-bun-audit-20261101`. Install tests used only `file:` dependencies and `--offline`; no registry dependencies were fetched. `audit.json` contains complete stdout and stderr bytes (base64), exact argv/cwd/status, versions, counters, the JUnit XML artifact, codec comparisons, and replay results. Native commands ran once and persisted immediately. A separate first counter probe had an intentionally recorded wrong relative `file:` path and failed resolution; a corrected-path probe ran once and confirmed the intended lifecycle behavior.

## Results

- **Local install:** `bun install --offline` returned 0 for both local-package fixtures. Bun did not run an untrusted dependency's `postinstall`; it printed `Blocked 1 postinstall` on stdout, and the corrected counter probe confirms no counter file was created. With the dependency listed in `trustedDependencies`, the postinstall counter was exactly one. Its marker output did not appear in captured streams. A missing local dependency returned 1 with its resolution diagnostic on stdout and stderr.
- **Package scripts:** `bun run build`, `test`, `lint`, and `typecheck` returned 0. Each preserved two outer arguments, the environment marker, cwd and one invocation counter; Bun's `$ bun scripts/...` preamble and child warning stayed on stderr. A child failure propagated exit 23 and retained stdout/stderr diagnostics.
- **Bun test runner:** the human reporter returned 0 for two pass cases plus one skip and returned 1 for the assertion failure. Custom stdout and stderr, pass/skip identities, failure source excerpt, assertion, and summary were retained in separate streams. The `junit` reporter returned 0 and its XML file is in the JSON; the `dots` reporter returned 0. `--reporter=json` is unsupported in 1.4.4 and returned 1 with the available formats named in stderr. Bun documents JUnit and dots as reporters: [Bun test reporters](https://bun.sh/docs/test/reporters).
- **Direct check:** `bun --check` returned 0 on the clean TypeScript file and 1 on the type error. This is exploratory evidence, not an active package-manager route.
- **Routing:** every Bun install/run/test command, reporter, `--watch` form, and server-shaped probe is currently ineligible in `package_routes.py` and the hook. Watch/server commands were only checked for eligibility, never launched. Bun documents watch behavior for test and script commands: [Bun watch mode](https://bun.sh/docs/runtime/watch-mode).

All 19 native records matched expected statuses. Nine frozen full-hook-argv adapter replays preserved each selected command's exact streams/status; every replay explicitly replaced the absolute Bun executable with an absolute one-shot shim and recorded a single shim execution.

## Compression and conservative route scope

The existing package candidate codecs left every Bun stream byte-identical. Across the frozen outputs, `o200k_base` measured **1,609 native tokens → 1,609 candidate tokens**, with exact roundtrips. These fixtures show no safe compression opportunity. Keep Bun output raw unless a future Bun-specific codec demonstrates an exact reconstruction and token gain.

If Sol adds a Bun route, the narrowest candidates supported by this audit are finite `bun install` and `bun run build|test|lint|typecheck` calls with only literal positional script arguments. Execute the original Bun wrapper exactly once with its original environment, cwd, and argv; preserve exit status and both streams. Do not extend to unknown script names/flags, install modes that can fetch remote packages, workspaces, watch/hot modes, servers, or explicit reporters. Keep direct `bun test`, JUnit/dots, and `bun --check` native until a Bun output format has a separately verified lossless, token-positive codec. The new route can remain fully pass-through; this audit validates wrapper semantics, not a filter for Bun's test format.

## Reproduction files

- `audit.py`: builds local fixtures and records each native command once.
- `replay_frozen.py`: replays persisted output through the complete adapter argv with absolute one-shot shims.
- `recompute_codecs.py`: recomputes existing-codec/token comparisons from saved streams; executes no Bun commands.
- `probe-json-once.py` and `probe_untrusted_counter_once.py`: supplemental single-command captures.
