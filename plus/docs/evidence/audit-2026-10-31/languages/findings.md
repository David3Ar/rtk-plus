# RTK 1.0.1 language and compiler edge audit

Ran 12 isolated paired native/RTK cases: pytest (mixed outcomes, collection syntax error, malformed option), clang (warning, compile error, silent success), ShellCheck, Go (build error, test, vet), and Cargo (check type error, failed test). The fixture and runner are in `~/.codex/skills/.issues/rtk-audit-2026-10-31/languages/reproduce.py`; full stdout/stderr, exit codes, ANSI-stripped byte counts, marker checks, and bypass samples are in `results.json`.

## Confirmed findings

- **Cargo test failures lose the assertion evidence.** The native failed test names `tests::distinctive_failure` and prints the panic location and `assertion marker rust`; `rtk cargo test ... -- --nocapture` only prints `test result: FAILED. 0 passed; 1 failed...`. Its exit code remains 101. Re-running through `rtk bypass cargo test ... -- --nocapture` restores the test name, panic location, and assertion text (exit 101). Smallest mitigation: use `rtk bypass cargo test ...` when diagnosing a failure; the compact summary is adequate for a routine pass.
- **Pytest summary drops warning and skip-reason details.** The mixed run retained pass/fail/skip/xfail counts, the failure assertion and xfail name, but omitted the `UserWarning: warning marker` and the skip reason `intentional skip marker`. Native and bypass output contain both. Exit status was preserved (1). Smallest mitigation: use `rtk bypass pytest ...` when warning/skip context matters.
- **No other confirmed parser/filter defects in this sample.** Exit codes matched native in all 12 cases. Pytest collection failure and malformed option kept their errors; Cargo check kept the Rust type diagnostic; clang warning/error output was unchanged; ShellCheck findings and Go build error were retained. Successful clang compilation had no native output while RTK added `[ok] Command completed successfully (no errors)` (47 bytes of overhead).

## Environment limits

- Go build error was reproducible and retained. Go test and vet reached an installed toolchain whose `GOROOT` lacked the standard `testing` package (`package testing is not in std`), so test-assertion and vet-format filtering could not be meaningfully assessed. Do not count these as RTK defects.
- No package installs or network access were used. The RTK DB write restriction in this managed sandbox means recall/usage tracking behavior was not audited; that is infrastructure, not parser behavior.

## Reproduction

`python3 ~/.codex/skills/.issues/rtk-audit-2026-10-31/languages/reproduce.py`

The runner creates only `/tmp/rtk-luna-languages/fixtures` and writes the paired data to this report folder. For any case whose omitted detail matters, use the recorded native invocation with `rtk bypass` as demonstrated in the bypass records in `results.json`.
