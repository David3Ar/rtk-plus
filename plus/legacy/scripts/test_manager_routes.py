"""Reviewed Yarn/Bun/Poetry forms retain the complete outer invocation."""
from pathlib import Path
import base64
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import hook
import package_routes as route
from manager_evidence import Evidence


class ManagerRoutes(unittest.TestCase):
    def test_replay_rejects_raw_bypass_even_when_expansion_matches(self):
        raw = b"long_shared_source_directory/repeated_diagnostic_filename.py:1:8: F401 marker\n" * 30
        self.assertNotEqual(route.compact(raw), raw)
        with tempfile.TemporaryDirectory(prefix="rtk-manager-replay-test-") as directory:
            proof = Evidence(directory)
            row = {"case": "raw-bypass", "command": ["/tmp/original/bun", "run", "lint"],
                   "cwd": directory, "exit": 0, "native_route": False,
                   "streams": {stream: {"native_b64": base64.b64encode(data).decode()}
                               for stream, data in [("stdout", raw), ("stderr", b"")]}}
            proof.data["cases"].append(row)

            def bypass(argv, **kwargs):
                (Path(argv[2]).parent / "runs").write_text("x")
                return subprocess.CompletedProcess(argv, 0, stdout=raw, stderr=b"")

            with patch("manager_evidence.subprocess.run", side_effect=bypass):
                with self.assertRaises(AssertionError):
                    proof.replay(row)

    def test_failed_expectation_keeps_complete_native_capture(self):
        with tempfile.TemporaryDirectory(prefix="rtk-manager-capture-test-") as directory:
            proof = Evidence(directory)
            args = [sys.executable, "-c", "import os;os.write(1,b'out\\xff');os.write(2,b'error');raise SystemExit(23)"]
            with self.assertRaises(AssertionError):
                proof.capture("failed-expectation", args, directory, os.environ, expected=0, native=True)
            row = json.loads((Path(directory) / "results.json").read_text())["cases"][0]
            self.assertEqual(row["command"], args)
            self.assertEqual(row["exit"], 23)
            self.assertEqual(base64.b64decode(row["streams"]["stdout"]["native_b64"]), b"out\xff")
            self.assertEqual(base64.b64decode(row["streams"]["stderr"]["native_b64"]), b"error")

    def test_reviewed_manager_forms(self):
        for args in [["yarn", "install"], ["yarn", "install", "--offline", "--non-interactive"],
                     ["yarn", "test"], ["yarn", "run", "build", "ONE", "TWO"],
                     ["yarn", "run", "typecheck", "--", "ONE"], ["yarn", "run", "lint"],
                     ["bun", "install", "--offline", "--no-progress", "--cache-dir", "/tmp/cache"],
                     ["bun", "install"], ["bun", "run", "test", "ARG"], ["bun", "run", "build", "--", "ARG"],
                     ["poetry", "install"], ["poetry", "sync"],
                     ["poetry", "run", "pytest", "-v", "-ra", "-W", "default", "tests"],
                     ["/tmp/bin/poetry", "run", "ruff", "check", "--output-format", "concise", "bad.py"]]:
            self.assertTrue(route.eligible(args), args)
            self.assertTrue(hook.eligible(shlex.join(args)), args)

    def test_machine_unknown_registry_and_live_forms_stay_native(self):
        for args in [["yarn", "add", "pkg"], ["bun", "add", "pkg"], ["poetry", "add", "pkg"],
                     ["yarn", "publish"], ["bun", "publish"], ["poetry", "publish"],
                     ["yarn", "install", "--json"], ["yarn", "install", "--immutable"],
                     ["bun", "install", "--dry-run"], ["poetry", "install", "--dry-run"],
                     ["yarn", "run", "unknown"], ["bun", "run", "dev"], ["yarn", "run", "build", "--watch"],
                     ["bun", "run", "test", "--", "--reporter=json"], ["yarn", "test", "--watch"],
                     ["bun", "build", "entry.ts"], ["bun", "--check", "entry.ts"],
                     ["bun", "test"], ["bun", "test", "--timeout=5000", "./test/test.ts"],
                     ["bun", "test", "--watch"], ["bun", "test", "--reporter=junit"],
                     ["bun", "test", "--reporter=dots"], ["bun", "test", "--reporter=json"],
                     ["bun", "test", "--timeout"], ["bun", "test", "--future-flag"],
                     ["poetry", "run", "pytest", "--junitxml=out.xml"],
                     ["poetry", "run", "pytest", "--future-flag"], ["poetry", "run", "ruff", "check", "--fix"],
                     ["poetry", "run", "ruff", "check", "--output-format=json"],
                     ["yarn.js", "run", "build"], ["yarn.cjs", "install"], ["poetry", "run", "python", "script.py"]]:
            self.assertFalse(route.eligible(args), args)
            self.assertFalse(hook.eligible(shlex.join(args)), args)

    def test_absolute_outer_argv_environment_streams_status_and_once(self):
        diagnostic = b"long_shared_source_directory/diagnostics_with_repeated_long_filename.py:1:8: F401 marker\n" * 30
        with tempfile.TemporaryDirectory(prefix="rtk-managers-test-") as directory:
            root = Path(directory)
            for name, tail in [("yarn", ["run", "build", "--", "ONE", "TWO"]),
                               ("yarn", ["run", "build", "ONE", "TWO"]),
                               ("bun", ["run", "typecheck", "ONE", "TWO"]),
                               ("poetry", ["run", "ruff", "check", "--output-format", "concise", "bad.py"])]:
                executable = root / name
                args = [str(executable), *tail]
                raw = diagnostic + b"ENV_MARKER\n"
                executable.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nimport os,sys\n"
                                      f"assert sys.argv[1:]=={tail!r}\n"
                                      "assert os.environ['RTK_MANAGER_TEST']=='ENV_MARKER'\n"
                                      "p=Path('runs');p.write_text(p.read_text()+'x')\n"
                                      f"os.write(1,{raw!r});os.write(2,{raw!r})\nraise SystemExit(23)\n")
                executable.chmod(0o755)
                (root / "runs").write_text("")
                payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "permission_mode": "default",
                           "tool_input": {"command": shlex.join(args), "timeout": 99}}
                updated = hook.process(payload)["hookSpecificOutput"]["updatedInput"]
                self.assertEqual(updated["timeout"], 99)
                argv = shlex.split(updated["command"])
                self.assertEqual(argv[2:], args)
                result = subprocess.run(argv, cwd=root, capture_output=True,
                                        env={**os.environ, "RTK_MANAGER_TEST": "ENV_MARKER"})
                self.assertEqual(result.returncode, 23)
                self.assertEqual((root / "runs").read_text(), "x")
                for packed in [result.stdout, result.stderr]:
                    self.assertLess(len(packed), len(raw))
                    self.assertEqual(route.expand(packed), raw)


if __name__ == "__main__":
    unittest.main()
