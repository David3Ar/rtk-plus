"""C++ routing must retain all diagnostic bytes and run the compiler once."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest

import exact_routes as route
import hook


class CppRoutes(unittest.TestCase):
    def test_compilers_and_absolute_paths(self):
        for compiler in ["c++", "g++", "clang++", "/usr/bin/clang++"]:
            command = compiler + " -Wall -Wextra -std=c++20 -c 'source file.cpp'"
            self.assertTrue(hook.eligible(command), command)
            payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                       "permission_mode": "default", "tool_input": {
                           "command": command, "timeout": 123}}
            result = hook.process(payload)["hookSpecificOutput"]["updatedInput"]
            self.assertTrue(result["command"].endswith("exact_routes.py " + command))
            self.assertEqual(result["timeout"], 123)
            payload["permission_mode"] = "unknown"
            self.assertEqual(hook.process(payload), {})

    def test_exact_interfaces_remain_native(self):
        for suffix in ["-E x.cpp", "-M x.cpp", "-MMD x.cpp", "-MJ deps.json x.cpp",
                       "-fdiagnostics-format=json x.cpp", "-fdiagnostics-format=sarif x.cpp",
                       "--serialize-diagnostics=x.dia x.cpp", "-Xclang -ast-dump x.cpp",
                       "--version", "-dumpmachine", "-print-search-dirs", "@flags.rsp",
                       "-E x.cpp", "--preprocess x.cpp", "-S -o - x.cpp", "-S -o- x.cpp",
                       "-cc1 -ast-dump=json x.cpp", "--output=- x.cpp",
                       "-fdiagnostics-parseable-fixits x.cpp",
                       "-fdiagnostics-print-source-range-info x.cpp"]:
            args = ["clang++", *suffix.split()]
            self.assertFalse(route.eligible(args), args)
            self.assertFalse(hook.eligible("clang++ " + suffix), suffix)
        for command in ["clang++ x.cpp | tail", "clang++ x.cpp > log",
                        "RTK_DISABLED=1 clang++ x.cpp", "cmake -E echo raw", "ctest -N"]:
            self.assertFalse(hook.eligible(command), command)

    def test_all_diagnostics_roundtrip_with_unknown_lines(self):
        for location in ["12:3", "12"]:  # Clang/GCC with and without columns.
            raw = ("In file included from dependency.hpp:1:\n" + "".join(
                f"/long/project directory/src/complicated_template_file.cpp:{location}: "
                f"{kind}: diagnostic {i} std::vector<std::string>\n"
                "  12 | invalid_call();\n     | ^~~~~~~~~~~~\n"
                for i, kind in enumerate(["warning", "error", "note", "fatal error"] * 20))
                + "ld: undefined symbol CPP_LINK_MARKER\n80 diagnostics generated.\n").encode()
            packed = route.compact(raw, "cpp")
            self.assertLess(len(packed), len(raw))
            self.assertEqual(route.expand(packed), raw)
            self.assertIn(b"diagnostic 79", packed)
            self.assertIn(b"CPP_LINK_MARKER", packed)

    def test_unknown_and_exact_bytes_pass_through(self):
        repeated = b"/long/repeated/path/file.cpp:1:2: warning: hello\n" * 40
        for raw in [b"", b"unknown linker output\n", b"x.cpp:1:2: error: x\n",
                    repeated + b"@0:literal source content\n",
                    repeated + b"@0=literal source content\n",
                    repeated + b"\xff\n", repeated + b"\x1b[0m\n",
                    repeated + b"\x00\n", repeated + b"\r\n", repeated + b"tail"]:
            self.assertEqual(route.compact(raw, "cpp"), raw)
            self.assertEqual(route.expand(raw), raw)

    def test_unicode_content_and_multiple_file_dictionaries(self):
        raw = "".join(f"/project with spaces/long path/{name}.cpp:{i}:3: note: "
                      "one\u0085two\u2028three\n"
                      for i in range(50) for name in ['quote"name', "colon:name"]).encode()
        packed = route.compact(raw, "cpp")
        self.assertNotEqual(packed, raw)
        self.assertEqual(route.expand(packed), raw)

    @unittest.skipUnless(os.name == "posix", "POSIX signal status")
    def test_signal_exit_is_preserved(self):
        with tempfile.TemporaryDirectory(prefix="rtk-cpp-signal-") as directory:
            compiler = Path(directory) / "clang++"
            compiler.write_text(f"#!{sys.executable}\nimport os, signal\n"
                                "os.write(2, b'signal marker\\n')\n"
                                "os.kill(os.getpid(), signal.SIGTERM)\n")
            compiler.chmod(0o755)
            result = subprocess.run([sys.executable, route.__file__, str(compiler), "x.cpp"],
                                    capture_output=True)
            self.assertEqual(result.returncode, -signal.SIGTERM)
            self.assertEqual(result.stderr, b"signal marker\n")

    def test_missing_and_nonexecutable_compiler_exit_codes(self):
        with tempfile.TemporaryDirectory(prefix="rtk-cpp-missing-") as directory:
            compiler = Path(directory) / "clang++"
            for expected in [127, 126]:
                if expected == 126:
                    compiler.write_text("not executable\n")
                    compiler.chmod(0o644)
                result = subprocess.run([sys.executable, route.__file__, str(compiler), "x.cpp"],
                                        capture_output=True)
                self.assertEqual(result.returncode, expected)
                self.assertEqual(result.stdout, b"")
                self.assertIn(str(compiler).encode(), result.stderr)

    def test_once_separate_streams_nonzero_and_machine_fallback(self):
        script = Path(route.__file__).resolve()
        with tempfile.TemporaryDirectory(prefix="rtk-cpp-test-") as directory:
            root = Path(directory)
            diagnostic = ("/project/long directory/source.cpp:4:9: warning: hello\n" * 40).encode()
            (root / "clang++").write_text(
                f"#!{sys.executable}\nfrom pathlib import Path\nimport os\n"
                "p=Path('runs'); p.write_text(p.read_text()+'x' if p.exists() else 'x')\n"
                f"os.write(1, {diagnostic!r}); os.write(2, {diagnostic!r})\n"
                "raise SystemExit(7)\n")
            (root / "clang++").chmod(0o755)
            env = {**os.environ, "PATH": directory + os.pathsep + os.environ["PATH"]}
            for args in [["clang++", "-c", "x.cpp"],
                         ["clang++", "-fdiagnostics-format=json", "x.cpp"]]:
                (root / "runs").unlink(missing_ok=True)
                result = subprocess.run([sys.executable, str(script), *args],
                                        cwd=root, env=env, capture_output=True)
                self.assertEqual((root / "runs").read_text(), "x")
                self.assertEqual(result.returncode, 7)
                self.assertEqual(route.expand(result.stdout), diagnostic)
                self.assertEqual(route.expand(result.stderr), diagnostic)
                if "-c" in args:
                    self.assertNotEqual(result.stderr, diagnostic)
                else:
                    self.assertEqual((result.stdout, result.stderr), (diagnostic, diagnostic))


if __name__ == "__main__":
    unittest.main()
