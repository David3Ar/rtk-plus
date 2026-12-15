"""Bounded synthetic regressions for information-preserving RTK bypass paths."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def check_diagnostics(rtk):
    with tempfile.TemporaryDirectory(prefix="rtk-diagnostics-") as directory:
        root = Path(directory)
        environment = {**os.environ, "NO_COLOR": "1", "CARGO_TERM_COLOR": "never",
                       "CARGO_TARGET_DIR": str(root / "target"),
                       "PYTEST_ADDOPTS": "", "PYTEST_PLUGINS": "",
                       "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}

        def put(name, text):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

        def pair(name, command, expected, markers, exact=False):
            if shutil.which(command[0]) is None:
                print(f"SKIP: {name}: {command[0]} unavailable")
                return None
            runs = [subprocess.run(argv, cwd=root, env=environment,
                                   capture_output=True, timeout=30)
                    for argv in (command, [rtk, "bypass", *command])]
            for result in runs:
                assert result.returncode == expected, (name, result)
                output = result.stdout + result.stderr
                for marker in markers:
                    assert marker.encode() in output, (name, marker, result)
            if exact:
                assert (runs[0].stdout, runs[0].stderr) == (
                    runs[1].stdout, runs[1].stderr), (name, runs)
            print(f"PASS: {name}: native/bypass exit {expected}, diagnostics preserved"
                  + (", exact stdout/stderr" if exact else ""))
            return runs

        put("link.cpp", "void CPP_LINK_MARKER();\nint main(){CPP_LINK_MARKER();}\n")
        pair("C++ unresolved linker symbol",
             ["c++", "link.cpp", "-o", "missing-link"], 1,
             ["CPP_LINK_MARKER"])

        put("Makefile", "bad:\n\t@printf 'MAKE_FAIL_MARKER\\n' >&2; exit 7\n")
        pair("make custom stderr", ["make", "bad"], 2,
             ["MAKE_FAIL_MARKER"], exact=True)

        put("Cargo.toml", '[package]\nname="rtk_diagnostic_fixture"\n'
            'version="0.0.0"\nedition="2021"\n')
        put("src/lib.rs", '#[test]\nfn distinctive_failure() {\n'
            ' assert!(false, "assertion marker rust");\n}\n')
        pair("Cargo nocapture assertion",
             ["cargo", "test", "--offline", "--color", "never", "--",
              "--nocapture"], 101,
             ["distinctive_failure", "assertion marker rust", "src/lib.rs"])

        put("test_diagnostics.py", 'import warnings\nimport pytest\n'
            'def test_warning():\n warnings.warn("warning marker", UserWarning)\n'
            '@pytest.mark.skip(reason="intentional skip marker")\n'
            'def test_skip():\n pass\n')
        pair("pytest warnings and skip reason",
             ["pytest", "-q", "-rs", "-W", "always::UserWarning",
              "test_diagnostics.py"], 0,
             ["UserWarning: warning marker", "intentional skip marker"])

        put("eslint.config.mjs", 'export default [{rules:{"no-undef":"error"}}];\n')
        put("lint-error.js", "unknownGlobal();\n")
        runs = pair("ESLint JSON", ["eslint", "lint-error.js", "--format", "json"],
                    1, ["filePath", "ruleId", "errorCount"], exact=True)
        if runs:
            for result in runs:
                report = json.loads(result.stdout)
                assert len(report) == 1 and report[0]["errorCount"] == 1, report
                assert report[0]["messages"][0]["ruleId"] == "no-undef", report
