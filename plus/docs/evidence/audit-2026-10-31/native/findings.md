# RTK 1.0.1 Java, C, C++ and build-tool audit

Ran 15 paired cases in synthetic fixtures with the installed Java toolchain, `/usr/bin/gcc`, `/usr/bin/clang++`, and `/usr/bin/make`. Each result records the exact argv for native and wrapper runs, exit codes, elapsed time, timeout/truncation flags, ANSI-stripped output byte counts, output, and distinctive marker checks in `results.json`. Output was capped at 12,000 bytes and each command at 15 seconds. The reproducible runner is `~/.codex/skills/.issues/rtk-audit-2026-10-31/native/reproduce.py`.

## Acceptance findings

Exit codes matched in all 15 cases. That alone does not establish safe compression: two `rtk err` cases discarded meaningful diagnostic evidence.

- **C++ linker failure loses the unresolved symbol.** Native `clang++` output (240 bytes) identifies `CPP_LINK_MARKER()` and the referencing function; `rtk err clang++ ...` output (82 bytes) keeps only the generic linker-failed line. The distinctive unresolved-symbol marker is absent. The exit code stays 1. **Acceptance failure.** Smallest mitigation: use `rtk bypass clang++ ...` when diagnosing link failures.
- **Make failure loses the command's stderr payload.** Native `make bad` output (41 bytes) includes `MAKE_FAIL_MARKER` followed by the make failure; `rtk err make bad` (24 bytes) keeps only the make failure. The marker and the failing command's output are gone. Exit stays 2. **Acceptance failure.** Smallest mitigation: use `rtk bypass make ...` when command output is part of failure evidence.
- **Java compiler error summaries are omitted.** Both `rtk err javac ...` failures retain the full diagnostic location, caret, source line, and error message, but drop javac's final `1 error` line (8 bytes). Exit stays 1. The diagnostic itself remains actionable in these cases; retain bypass as the choice when complete output is required.
- **No other meaningful diagnostic loss in the sampled failures.** Java's runtime exception and stack frame, C warning/error (including location, source, caret and warning/error text), C++ type error and runtime assertion text were retained. Their exits matched. These are sample results, not proof for all compiler diagnostics.
- **Successful `rtk err` invocations replace silent success with a generic 47-byte `[ok]` line.** For successful compiler invocations that were silent natively this adds output. Successful `make all` also loses `MAKE_PASS_MARKER` under `rtk err`. Use `rtk bypass make ...` if success output carries information.
- **`rtk test` preserved the sampled Java main output and C++ assertion output**, including the conventional shell exit 134 for the assertion process. The runner normalizes Python's negative signal return to shell's `128 + signal` representation for a fair comparison.

## Scope and hook coverage

- Java and `javac` were available through asdf shims and ran successfully. Coverage: compile success, type error, syntax error, main success, and uncaught runtime exception.
- C coverage used `/usr/bin/gcc` with warning, compile-error, and successful compile cases. Its warning and compile-error output were retained by `rtk err`.
- C++ coverage used `/usr/bin/clang++` with template compile success, type error, linker error, assertion-program compile success, and assertion execution.
- `make` was available and covered success and failure. Maven, Gradle, CMake, and CTest were absent, so they were skipped. No online builds, dependency installs, or real project sources were used.
- `rtk pipeline explain --agent codex --tool Bash --command ...` was probed for `javac`, `java`, `gcc`, `clang++`, `cmake`, `make`, and `ctest`. It resolved each as the generic Bash `rtk-rewrite` rule and reported that after-tool transforms are inert for Codex; it did not identify a language-specific hook filter. The paired `rtk err`/`rtk test` measurements above are explicit wrapper behavior and must not be read as evidence that a compiler-specific hook filter exists.

## Reproduction

Run `python3 ~/.codex/skills/.issues/rtk-audit-2026-10-31/native/reproduce.py`. The runner recreates only `/tmp/rtk-luna-native/fixtures` and writes results to this audit directory. No RTK, hook, or global configuration was changed.
