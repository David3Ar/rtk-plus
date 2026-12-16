"""Compare RTK binaries on self-contained fixtures: information retained and bytes emitted.

Usage: python3 -I compare.py OLD_BIN NEW_BIN [--json OUT]

For each case the native command and both binaries run on the same fixture.
A binary passes a case when it keeps every required marker and the native exit
code (and, for exact cases, stdout/stderr byte-for-byte). Bytes are counted
after stripping ANSI escapes. Nothing outside a temporary directory is written.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLBOX = Path.home() / ".agents/harness-skills/toolbox"
ANSI = re.compile(rb"\x1b\[[0-?]*[ -/]*[@-~]")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def fixtures(root):
    py = root / "python"
    write(py / "test_pass.py",
          "import pytest\n\n@pytest.mark.parametrize('n', range(30))\n"
          "def test_double(n):\n    assert n * 2 == n + n\n")
    write(py / "test_mix.py",
          "import pytest, warnings\n"
          "def test_pass(): assert True\n"
          "def test_skip(): pytest.skip('intentional skip marker')\n"
          "@pytest.mark.xfail(reason='expected marker')\n"
          "def test_xfail(): assert False, 'xfail assertion marker'\n"
          "def test_warn(): warnings.warn('warning marker', UserWarning)\n"
          "def test_fail(): assert 4 == 9, 'assertion marker distinctive'\n")
    write(py / "collect" / "test_collection.py", "def test_good(): pass\ndef test_broken(:\n    pass\n")

    for name, body in {
        "rust-pass": "".join(f"    #[test]\n    fn addition_{i}() {{ assert_eq!({i} + {i}, {2 * i}); }}\n"
                             for i in range(30)),
        "rust-fail": "    #[test]\n    fn distinctive_failure() {\n"
                     "        println!(\"nocapture output marker\");\n"
                     "        assert_eq!(41, 42, \"assertion marker rust\");\n    }\n"
                     "    #[test]\n    fn passing_neighbour() { assert!(true); }\n",
    }.items():
        crate = root / name
        write(crate / "Cargo.toml", f'[package]\nname = "{name.replace("-", "_")}"\n'
              'version = "0.1.0"\nedition = "2021"\n\n[dependencies]\n')
        write(crate / "src/lib.rs", f"#[cfg(test)]\nmod tests {{\n{body}}}\n")

    node = root / "node"
    write(node / "pass.test.mjs",
          "import test from 'node:test';\nimport assert from 'node:assert/strict';\n"
          + "".join(f"test('addition {i}', () => assert.equal({i} + {i}, {2 * i}));\n" for i in range(30)))
    write(node / "fail.test.mjs",
          "import test from 'node:test';\nimport assert from 'node:assert/strict';\n"
          "test('invoice total', () => assert.equal(41, 42, 'INVOICE_TOTAL_MISMATCH'));\n")
    write(node / "eslint.config.mjs",
          "export default [{ files: ['**/*.js'], languageOptions: { sourceType: 'module', globals: {} },\n"
          "  rules: { 'no-undef': 'error', 'no-unused-vars': 'warn' } }];\n")
    write(node / "bad.js",
          "export function total(items) {\n  const unusedValue = 1;\n"
          "  return items.length + missingAmount;\n}\n"
          "export function other() {\n  return missingAmount * 2;\n}\n")

    shell = root / "shell"
    write(shell / "normal.txt", "alpha\nbeta\ngamma\n")
    write(shell / "untracked file.txt", "one\ntwo\n")
    write(shell / "line\nbreak.txt", "newline fixture\n")
    write(shell / "diagnostic.sh",
          "printf 'UNKNOWN_STDOUT_MARKER\\n'; printf 'UNKNOWN_STDERR_MARKER\\n' >&2; exit 7\n")
    write(shell / "Makefile", "bad:\n\t@printf 'MAKE_FAIL_MARKER\\n' >&2; exit 7\n")
    write(shell / "link.cpp", "void CPP_LINK_MARKER();\nint main(){CPP_LINK_MARKER();}\n")


# name, cwd, native argv, rtk argv, markers, exact, derived marker extractor
def cases(root, env):
    py, node, shell = root / "python", root / "node", root / "shell"
    subprocess.run(["clang++", "-c", "link.cpp", "-o", "link.o"], cwd=shell, env=env,
                   check=True, capture_output=True)
    line_col = lambda raw: set(re.findall(rb"\b\d+:\d+\b", raw))
    tap_names = lambda raw: set(re.findall(rb"(?:ok|not ok) \d+ - ([^\n#]+)", raw))
    return [
        ("pytest-verbose-green", py, ["pytest", "-v", "test_pass.py"], ["pytest", "-v", "test_pass.py"],
         ["30 passed"], False, None),
        # -ra asks for skip and xfail reasons; the warning is counted, its text is on recall.
        ("pytest-fail-skip-xfail", py, ["pytest", "-q", "-ra", "test_mix.py"], ["pytest", "-q", "-ra", "test_mix.py"],
         ["test_fail", "test_mix.py:7", "assertion marker distinctive", "intentional skip marker", "expected marker",
          "1 failed", "1 warning"], False, None),
        ("pytest-collection-error", py / "collect", ["pytest", "-q"], ["pytest", "-q"],
         ["test_collection.py", "SyntaxError", "line 2"], False, None),
        ("cargo-test-nocapture", root / "rust-fail", ["cargo", "test", "--offline", "--", "--nocapture"],
         ["cargo", "test", "--offline", "--", "--nocapture"],
         ["distinctive_failure", "assertion marker rust", "nocapture output marker", "1 passed", "1 failed"], False, None),
        ("cargo-test-fail", root / "rust-fail", ["cargo", "test", "--offline"], ["cargo", "test", "--offline"],
         ["distinctive_failure", "assertion marker rust", "nocapture output marker", "src/lib.rs:6", "1 failed"],
         False, None),
        ("cargo-test-green", root / "rust-pass", ["cargo", "test", "--offline"], ["cargo", "test", "--offline"],
         ["30 passed"], False, None),
        ("node-tap", node, ["node", "--test", "--test-reporter=tap", "pass.test.mjs", "fail.test.mjs"],
         ["test", "node", "--test", "--test-reporter=tap", "pass.test.mjs", "fail.test.mjs"],
         ["addition 0", "addition 29", "INVOICE_TOTAL_MISMATCH", "expected: 42", "actual: 41", "# tests 31"], False, tap_names),
        # spec, node's default reporter since node 23: a test run is its counters,
        # plus title, location and error of every failing test.
        ("node-spec-fail", node, ["node", "--test", "pass.test.mjs", "fail.test.mjs"],
         ["test", "node", "--test", "pass.test.mjs", "fail.test.mjs"],
         ["invoice total", "INVOICE_TOTAL_MISMATCH", "fail.test.mjs:3", "tests 31", "pass 30", "fail 1"], False, None),
        ("node-spec-green", node, ["node", "--test", "pass.test.mjs"], ["test", "node", "--test", "pass.test.mjs"],
         ["tests 30", "pass 30", "fail 0"], False, None),
        ("eslint-json-exact", node, ["eslint", "bad.js", "--format", "json"], ["lint", "bad.js", "--format", "json"],
         ["filePath", "ruleId", "missingAmount"], True, None),
        ("eslint-readable", node, ["eslint", "bad.js"], ["lint", "bad.js"],
         ["missingAmount", "no-undef", "no-unused-vars", "unusedValue"], False, line_col),
        ("wc-filenames", shell, ["wc", "-l", "normal.txt", "untracked file.txt"],
         ["wc", "-l", "normal.txt", "untracked file.txt"], ["untracked file.txt", "normal.txt"], False, None),
        ("ls-problematic-names", shell, ["ls"], ["ls"], ["normal.txt", "untracked file.txt", "break.txt"], False, None),
        ("ls-long-problematic-names", shell, ["ls", "-l"], ["ls", "-l"],
         ["normal.txt", "untracked file.txt", "break.txt", "Makefile"], False, None),
        ("err-cpp-linker", shell, ["clang++", "link.o", "-o", "x"], ["err", "clang++", "link.o", "-o", "x"],
         ["CPP_LINK_MARKER"], True, None),
        ("err-make", shell, ["make", "bad"], ["err", "make", "bad"], ["MAKE_FAIL_MARKER"], True, None),
        ("test-unknown-reporter", shell, ["sh", "diagnostic.sh"], ["test", "sh", "diagnostic.sh"],
         ["UNKNOWN_STDOUT_MARKER", "UNKNOWN_STDERR_MARKER"], True, None),
    ]


def run(argv, cwd, env):
    try:
        p = subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, b"", str(e).encode()


def judge(native, result, markers, exact, derive):
    code, out, err = result
    raw = ANSI.sub(b"", out + err)
    missing = [m for m in markers if m.encode() not in raw]
    if derive:
        missing += sorted(x.decode(errors="replace") for x in derive(ANSI.sub(b"", native[1] + native[2])) - derive(raw))
    problems = [f"missing {m!r}" for m in missing]
    if code != native[0]:
        problems.append(f"exit {code} != native {native[0]}")
    if exact and (out, err) != (native[1], native[2]):
        problems.append("not byte-exact")
    return {"pass": not problems, "problems": problems, "bytes": len(raw), "exit": code}


def main():
    old, new = sys.argv[1], sys.argv[2]
    out_json = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    with tempfile.TemporaryDirectory(prefix="rtk-plus-compare-") as tmp:
        root = Path(tmp)
        env = {**os.environ, "NO_COLOR": "1", "CARGO_TERM_COLOR": "never",
               "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "RTK_TELEMETRY_DISABLED": "1",
               "RTK_DB_PATH": str(root / "rtk-state/history.db"), "RTK_TEE_DIR": str(root / "rtk-state/tee"),
               "PATH": os.pathsep.join([str(TOOLBOX / "python/.venv/bin"),
                                        str(TOOLBOX / "node/node_modules/.bin"), os.environ["PATH"]])}
        env.pop("FORCE_COLOR", None)
        (root / "rtk-state/tee").mkdir(parents=True)
        fixtures(root)
        rows = []
        for name, cwd, native_argv, rtk_argv, markers, exact, derive in cases(root, env):
            native = run(native_argv, cwd, env)
            row = {"case": name, "native_exit": native[0], "native_bytes": len(ANSI.sub(b"", native[1] + native[2]))}
            for label, binary in (("old", old), ("new", new)):
                row[label] = judge(native, run([binary, *rtk_argv], cwd, env), markers, exact, derive)
            rows.append(row)
            print(f"{name:28} native={row['native_bytes']:6}  "
                  f"old={'PASS' if row['old']['pass'] else 'FAIL'} {row['old']['bytes']:6}  "
                  f"new={'PASS' if row['new']['pass'] else 'FAIL'} {row['new']['bytes']:6}", flush=True)
            for label in ("old", "new"):
                for problem in row[label]["problems"]:
                    print(f"    {label}: {problem}")
    if out_json:
        Path(out_json).write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
