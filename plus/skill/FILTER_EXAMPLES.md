# RTK: recorded before/after examples

These are literal excerpts of real command output from synthetic fixtures on
2026-10-31. They are not invented illustrations. Excerpts omit other records
only for this document; the filters retained them. Token counts refer to the
complete fixture outputs, not these excerpts, using `o200k_base`.

The [filter contracts](FILTER_CONTRACTS.md) define preservation requirements,
routing and measurement limits.

## pytest: share file and outcome

Command: `pytest -v test_pass.py`. Full fixture: **589 → 376 tokens (36.16%)**.

Before — three consecutive records:

```text
test_pass.py::test_identity_00 PASSED                                    [  3%]
test_pass.py::test_identity_01 PASSED                                    [  6%]
test_pass.py::test_identity_02 PASSED                                    [ 10%]
```

[Full recorded output](../.issues/rtk-repairs-2026-10-31/second-pass/pytest-pass.native.stdout)

After — the corresponding header and records:

```text
test_pass.py:: PASSED
  test_identity_00 [3%]
  test_identity_01 [6%]
  test_identity_02 [10%]
```

[Full recorded output](../.issues/rtk-repairs-2026-10-31/second-pass/pytest-pass.filtered.stdout)

`test_pass.py::` plus each suffix reconstructs the full test ID. PASSED applies
to every record in this consecutive group. Order and percentages remain explicit.

## ESLint: define a repeated diagnostic once

Command: `eslint repeated.js`. Full fixture: **829 → 368 tokens (55.61%)**.

Before — path and first three diagnostics:

```text
/private/tmp/rtk-more-token-measure/fixture/repeated.js
   1:1  error  'missingAmount' is not defined  no-undef
   2:1  error  'missingAmount' is not defined  no-undef
   3:1  error  'missingAmount' is not defined  no-undef
```

[Full recorded output](../.issues/rtk-repairs-2026-10-31/second-pass/eslint-repeated.native.stdout)

After — shared definition, path and first three locations:

```text
ESLint: 40 errors, 0 warnings in 1 files
Diagnostics:
@1 error [no-undef] 'missingAmount' is not defined.
/private/tmp/rtk-more-token-measure/fixture/repeated.js
  1:1 @1
  2:1 @1
  3:1 @1
```

[Full recorded output](../.issues/rtk-repairs-2026-10-31/second-pass/eslint-repeated.filtered.stdout)

Each `@1` means the complete error/rule/message definition above it; no location
is dropped. The full output lists all 40. The period in the definition comes
from ESLint JSON used internally. Two different diagnostics saved only 1.39%;
the repeated-diagnostic result is not a general ESLint savings rate.

## Git: share directory prefixes

Command: `git status --short`. Full fixture: **360 → 299 tokens (16.94%)**.

Before — first three staged additions:

```text
A  long_directory/another_directory/file_0.txt
A  long_directory/another_directory/file_1.txt
A  long_directory/another_directory/file_10.txt
```

[Full recorded output](../.issues/rtk-repairs-2026-10-31/second-pass/git.native)

After — dictionary and corresponding records:

```text
RTK-PREFIX-v1 git (expand @N after Git status columns; before rg line)
@0="long_directory/another_directory/"
A  @0:file_0.txt
A  @0:file_1.txt
A  @0:file_10.txt
```

[Full recorded output](../.issues/rtk-repairs-2026-10-31/second-pass/git.filtered)

`A  ` remains the Git status. Substitute the defined prefix for `@0:` to
recover each complete original line. All 30 records remain in order.

## rg: share filenames, retain every match

Command: `rg -n marker .`. Full fixture: **1440 → 1130 tokens (21.53%)**.

Before — three hits in the first file:

```text
./long_directory/another_directory/file_16.txt:1:match marker
./long_directory/another_directory/file_16.txt:2:match marker
./long_directory/another_directory/file_16.txt:3:match marker
```

[Full recorded output](../.issues/rtk-repairs-2026-10-31/second-pass/rg.native)

After — header and first dictionary definition:

```text
RTK-PREFIX-v1 rg (expand @N after Git status columns; before rg line)
@0="./long_directory/another_directory/file_16.txt:"
```

The corresponding three records (other dictionary definitions occur before them):

```text
@0:1:match marker
@0:2:match marker
@0:3:match marker
```

[Full recorded output](../.issues/rtk-repairs-2026-10-31/second-pass/rg.filtered)

The prefix includes its colon. Expanding `@0:` preserves the filename, line
number and entire matching text. All 90 matches remain. Both Git and rg
representations passed exact byte reconstruction through `expand()`.

## C++: share diagnostic filenames in stderr

Command: `clang++ -fsyntax-only <fixture.cpp> -o <fixture>`.
Eight errors: **732 → 414 tokens (43.44%)**; every source/caret line remains.
The fixture path is long and repeated, so this is not a general savings rate.

Before — first diagnostic:

```text
/var/folders/4c/gd1fkq4s74x_w3dx9s8r_6k40000gn/T/rtk-cpp-check-tthiyjyw/project with spaces/long_directory/compiler_diagnostics.cpp:1:18: error: use of undeclared identifier 'MISSING_0'
    1 | void error_0() { MISSING_0(); }
      |                  ^~~~~~~~~
```

After — dictionary and corresponding diagnostic:

```text
RTK-PREFIX-v1 cpp (expand @N: at line start; other lines unchanged)
@0="/var/folders/4c/gd1fkq4s74x_w3dx9s8r_6k40000gn/T/rtk-cpp-check-tthiyjyw/project with spaces/long_directory/compiler_diagnostics.cpp:"
@0:1:18: error: use of undeclared identifier 'MISSING_0'
    1 | void error_0() { MISSING_0(); }
      |                  ^~~~~~~~~
```

[Full native stderr](../.issues/rtk-cpp-2026-10-31/clang++-errors.native.stderr) /
[full filtered stderr](../.issues/rtk-cpp-2026-10-31/clang++-errors.filtered.stderr).
Replace `@0:` at the start of each reference line with the defined prefix;
all other lines are literal. `expand()` reconstructs both streams exactly.
The adapter preserves failure status 1 and does not merge stderr into stdout.

## CTest: share the Start name with its result

Command: `ctest --test-dir <fixture-build> -R descriptive`.
Thirty passes: **1264 → 1104 tokens (12.66%)**, using real CTest 4.4.5.

Before — first pair:

```text
      Start  1: descriptive_successful_test_identity_number_00
 1/30 Test  #1: descriptive_successful_test_identity_number_00 ...   Passed    0.90 sec
```

After — format definition and first pair:

```text
RTK-CTEST-v1 (Start @next = the following result's complete test name)
      Start  1: @next
 1/30 Test  #1: descriptive_successful_test_identity_number_00 ...   Passed    0.90 sec
```

Only an immediately matching number/name pair can share the name. All result
text and spacing remain; expanding @next reconstructs the original Start line.
Interleaved/verbose output stays literal unless a matching adjacent pair exists.
[Full native stdout](../.issues/rtk-cmake-gcc-2026-10-31/cmake/ctest-pass.native.stdout) /
[full filtered stdout](../.issues/rtk-cmake-gcc-2026-10-31/cmake/ctest-pass.filtered.stdout).

## Deliberately unchanged information

pytest warning/skip/assertion output and explicit ESLint JSON had zero reduction
in the earlier measurement. JSON streams were byte-identical. Compression is
accepted only alongside the preservation checks in the contracts; storage or
a summary count is not a replacement for a complete diagnostic.
