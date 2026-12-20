# RTK: CMake, CTest and real GCC

Status: Complete
Date: 2026-10-31

Add selective human CMake configure/build and CTest execution routes. Reuse
reversible compiler diagnostic compression for CMake. Share only immediately
duplicated CTest test names with exact reconstruction; retain all output,
stream separation, arguments, exit/signal status and exactly-once execution.
Keep utilities, dashboard/script modes and machine interfaces native.

Install missing CMake/CTest and GNU GCC via Homebrew, support version-suffixed
compiler executable names, and verify real success/warning/compiler/linker,
CMake configure/build failures and CTest pass/fail/skip/disabled/unknown output.
Run regressions, frozen-stream checks/measurements and ordinary live calls.

## Implementation and verification

- Installed CMake/CTest 4.4.5 and genuine Homebrew GNU GCC 16.2.0. Apple g++
  remains Clang; tests explicitly used g++-16 and CMake identified GNU 16.2.0.
- Numeric compiler suffixes, including absolute paths, now share the existing
  compiler route. CMake configure/build uses its exact diagnostic dictionary.
- CTest replaces only a Start name immediately duplicated in the matching
  result with @next. All results, timing, counters, unknown output and stderr
  remain intact; expand() reconstructs stdout exactly. Literal references,
  binary/control output and nonprofitable cases remain raw.
- 27 local regressions passed. New route/once-only/roundtrip tests were red
  first. Coverage includes parallel/interleaved tests, Unicode names, failed,
  skipped and disabled results, raw structured modes and unknown output.
- Six real GCC cases passed: success, 30 warnings, eight compile errors,
  unresolved linker symbol, template instantiation diagnostics and SARIF.
  GCC 16 rejects -fdiagnostics-format=json; structured validation therefore
  uses its actual supported sarif-stderr format and parses the JSON document.
- Nine real CMake/CTest cases passed: configure/warning, successful warning
  build, passing tests, mixed fail/skip/disabled tests, verbose skip reason,
  native JSON test inventory, compiler-error build, linker-error build and
  fatal configure error. Exact exit codes 0/1/2/8 and all per-stream bytes were
  compared with frozen output. No user project was run or replayed.
- The complete existing integration check passed too: 18 C++ cases across
  Apple Clang aliases and real GCC, nine CMake/CTest cases, plus existing
  routing, bypass and diagnostic checks.
- Ordinary unprefixed cmake configure/build, ctest and g++-16 calls were run
  live in this chat. Deep-path GCC warnings showed RTK-PREFIX-v1 through both
  CMake and direct GCC. CTest showed RTK-CTEST-v1 and retained a failure
  assertion and status 8. Shorter compiler paths correctly stayed raw when
  dictionary overhead failed the compression threshold.
- Skill metadata, TOML/local links and diff whitespace validated. No hook
  definition/trust configuration or Rust CLI binary/patch was modified.

## Frozen evidence and token measurements

[CMake/CTest results and final adapter hashes](../evidence/cmake-gcc-2026-10-31/cmake/results.json)
and [real GCC results](../evidence/cmake-gcc-2026-10-31/gcc/results.json) retain full
native/filtered nonempty streams alongside their JSON. Empty streams are
listed explicitly in each result file. Final adapters reproduced every frozen
filtered stream identically and reconstructed every native byte.
Scoped .gitattributes preserves native trailing whitespace/blank lines in
stdout/stderr fixtures while retaining ordinary source whitespace checks.

With tiktoken 0.14.0 / o200k_base, summing stdout and stderr:

| Fixture | Native → filtered | Reduction |
|---|---:|---:|
| GCC warnings | 4570 → 3174 | 30.55% |
| GCC errors | 1232 → 914 | 25.81% |
| CMake/GCC build warnings | 4667 → 3242 | 30.53% |
| CMake/GCC build errors | 3147 → 2222 | 29.39% |
| CTest, 30 passes | 1264 → 1104 | 12.66% |
| CTest, mixed results | 1408 → 1248 | 11.36% |

Configure, linker/template, verbose CTest and explicit SARIF/JSON fixtures had
zero reduction. Long repeated paths/names favor these examples. Temporary
paths and durations vary between runs; these are output-content estimates,
not universal rates or billed savings.

## Limits

Direct make/Ninja, MSVC, CMake utility/script/install/trace modes, backend
passthrough and CTest dashboard/script modes remain outside filtering. Only
GCC 16.2.0 and CMake/CTest 4.4.5 were verified in this follow-up.
