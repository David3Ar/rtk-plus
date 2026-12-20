# RTK: make, Ninja, Gradle, Maven and Vite

Status: Complete
Date: 2026-10-31

Continue make/Ninja integration and add requested Gradle/Maven build/test and
finite Vite build coverage. Reuse exact prefix dictionaries, preserve all
stdout/stderr bytes on expansion, run commands once and retain status/signals.
Keep diagnostic/database/tool/structured modes and persistent servers/watch
native. Validate real synthetic projects, errors/warnings/test outcomes, route
boundaries, regression suite and live ordinary calls. No user project replay.

## Implementation

- make/gmake and Ninja direct builds reuse the compiler dictionary. Known
  database/tool/debug/dry-run modes remain native; directory/file/job flags
  and ordinary targets preserve their original argv.
- Maven/mvnw and Gradle/gradlew finite build/test goals share repeated Java
  diagnostic prefixes. Unknown goals, publication, continuous/rich/structured
  output remain outside routing. Local/absolute Unix wrappers are recognized.
- Vite build and local npx --no-install vite build share repeated asset paths.
  No Dev/Preview/Watch interception. Every chunk size/gzip size and timing stays.
- Extracted the existing compiler dictionary into prefix_output.py for these
  routes; existing frozen C++ snapshots remain byte-identical. Every matched
  prefix+tail must reconstruct the complete original line. Both streams and
  all unknown text remain separate and complete, including on failure.
- No Rust binary/source patch or hook definition/trust setting changed.

## Real verification

38 local regressions passed, including regression-first new route tests.
The full scripts/check.py suite passed: prior C++/CMake/CTest/routing/diagnostic
checks plus 18 new real synthetic build/test cases:

- GNU Make 3.81 and Ninja 1.13.2 with GNU GCC 16.2.0: success, 30 warnings,
  20 compile errors and missing linker symbol for each. Status 0/2 for make and
  0/1 for Ninja, and every stdout/stderr byte, survived the adapter.
- Maven 3.10.0 and Gradle 9.8.2 with Temurin Java 23.0.2 and JUnit5: passing
  tests including an explicit skip marker, 40 compiler errors and assertion
  failure for each. Status 0/1, skip output, test IDs, assertions and stacks
  retained with exact per-stream reconstruction.
- Vite 8.3.1 / Node 26.7.0: 30-chunk success, local npx build, plugin warning
  and missing-import failure. Every asset identity/size/gzip and all error
  text retained. Status 0/1 and complete streams reconstructed exactly.

All builds ran only in generated temporary projects. Each original build ran
once; the adapter check replayed only that frozen synthetic output. Final
adapters reproduced every stored filtered stream exactly.

Ordinary unprefixed make/Ninja, Maven/Gradle and Vite calls returned the new
dictionaries live in this chat/team's checks. Live Maven/Gradle compile failures
retained all diagnostics and status1. Real read-only Ninja compdb JSON and make
-n were additionally byte-identical through the explicit adapter.

Gradle's file-lock socket requires sandbox escalation on this host, even with
GRADLE_USER_HOME under /tmp. Approved elevated real checks passed; no socket or
trust restrictions were bypassed. Homebrew installed missing Ninja/Maven/Gradle
and their dependencies; Java checks explicitly used the existing Java23 runtime.
Dependency caches are isolated at /tmp/rtk-java-deps for subsequent checks.

## Frozen evidence and measurement

Full stream strings, versions, statuses, token counts and final adapter hashes:
[make/Ninja](../evidence/build-tools-2026-10-31/make-ninja.json),
[Maven/Gradle](../evidence/build-tools-2026-10-31/java.json),
[Vite](../evidence/build-tools-2026-10-31/vite.json).

With tiktoken0.14.0 / o200k_base, stdout+stderr combined:

| Fixture | Native → filtered | Reduction |
|---|---:|---:|
| make warnings | 4666 → 3212 | 31.16% |
| make compile errors | 3184 → 2240 | 29.65% |
| Ninja warnings | 4710 → 3256 | 30.87% |
| Ninja compile errors | 3316 → 2372 | 28.47% |
| Maven compile errors | 7766 → 3052 | 60.70% |
| Gradle compile errors | 7978 → 3565 | 55.31% |
| Vite 30 chunks | 1047 → 833 | 20.44% |

Success/linker output without repeated paths and Vite error output saved zero;
Java test fixtures saved 0–0.49%. These frozen examples favor repeated long
paths and do not predict general workloads or billed savings. Future versions,
other reporters/flags and persistent servers need separate evidence.
