"""CMake/CTest route boundaries and exact retention, including failing tests."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import exact_routes as route
import hook
import cmake_routes
import prefix_output


class BuildRoutes(unittest.TestCase):
    def test_ctest_reserved_native_output_is_protected(self):
        for raw in [cmake_routes.HEADER.encode() + b"literal unfiltered output\n",
                    cmake_routes.HEADER.encode() + b"binary\xff\x00",
                    prefix_output.header("go").encode() + b'@0="native:"\n@0:literal\n',
                    prefix_output.header("rust").encode() + b"tail without newline"]:
            packed = cmake_routes.compact(raw)
            self.assertNotEqual(packed, raw)
            self.assertTrue(packed.endswith(raw))
            self.assertEqual(cmake_routes.expand(packed), raw)
            self.assertEqual(route.expand(packed), raw)
            nested = cmake_routes.compact(packed)
            self.assertEqual(cmake_routes.expand(nested), packed)
            self.assertEqual(route.expand(nested), packed)

    def test_ctest_dictionary_snapshot_and_nested_encoding(self):
        raw = "".join(f"    Start {i}: very_long_descriptive_test_identity_for_snapshot_{i}\n"
                      f"{i}/40 Test #{i}: very_long_descriptive_test_identity_for_snapshot_{i} .... Passed 0.01 sec\n"
                      for i in range(1, 41)).encode()
        expected = (cmake_routes.HEADER + "".join(
            f"    Start {i}: @next\n"
            f"{i}/40 Test #{i}: very_long_descriptive_test_identity_for_snapshot_{i} .... Passed 0.01 sec\n"
            for i in range(1, 41))).encode()
        self.assertEqual(cmake_routes.compact(raw), expected)
        self.assertEqual(cmake_routes.expand(expected), raw)
        nested = cmake_routes.compact(expected)
        self.assertEqual(cmake_routes.expand(nested), expected)
        self.assertEqual(route.expand(nested), expected)

    def test_ctest_malformed_encoded_output_stays_raw(self):
        for tail in [b"literal\n", b"\xff\n", b"tail", b"Start 1: @next\n",
                     b"Start 1: @next\n1/1 Test #2: other .... Passed\n"]:
            raw = cmake_routes.HEADER.encode() + tail
            self.assertEqual(cmake_routes.expand(raw), raw)
            self.assertEqual(route.expand(raw), raw)

    def test_reviewed_commands(self):
        for command in ["cmake -S . -B build", "cmake .", "cmake --build build -j 2",
                        "/opt/homebrew/bin/cmake --build 'build dir' --target app",
                        "ctest --test-dir build --output-on-failure", "ctest -V -R sample",
                        "/opt/homebrew/bin/ctest --parallel 2", "g++-16 -Wall -c x.cpp"]:
            self.assertTrue(hook.eligible(command), command)
            payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                       "permission_mode": "default", "tool_input": {
                           "command": command, "timeout": 321}}
            updated = hook.process(payload)["hookSpecificOutput"]["updatedInput"]
            self.assertTrue(updated["command"].endswith("exact_routes.py " + command))
            self.assertEqual(updated["timeout"], 321)

    def test_native_interfaces(self):
        for command in ["cmake -E echo hi", "cmake -P script.cmake", "cmake -Pscript.cmake", "cmake --version",
                        "cmake --help", "cmake --build build -- -j2", "cmake -LAH build",
                        "cmake -S . -B build --trace-format=json-v1", "cmake --install build",
                        "ctest --show-only=json-v1", "ctest -N", "ctest --output-junit=x.xml",
                        "ctest -T Test", "ctest -D Experimental", "ctest -DExperimental",
                        "ctest -S dashboard.cmake", "ctest --list-presets",
                        "ctest --build-and-test . build", "ctest | tail", "ctest > log"]:
            self.assertFalse(hook.eligible(command), command)

    def test_ctest_every_byte_and_result_is_retained(self):
        raw = "Test project /project with spaces/build\n" + "".join(
            f"      Start {i:2}: descriptive_test_name_with_shared_long_identity_{i}\n"
            f"{i:2}/40 Test #{i:2}: descriptive_test_name_with_shared_long_identity_{i} "
            f"........... {outcome}  0.01 sec\n"
            for i, outcome in enumerate(["Passed", "***Failed", "***Skipped", "***Not Run (Disabled)"] * 10, 1))
        raw = (raw + "ASSERT marker\nstack.cpp:4\nSKIP_REASON marker\n"
               "50% tests passed, 20 tests failed out of 40\nTotal Test time = 0.40 sec\n").encode()
        packed = route.compact(raw, "ctest")
        self.assertLess(len(packed), len(raw))
        self.assertEqual(route.expand(packed), raw)
        for marker in [b"ASSERT marker", b"SKIP_REASON marker", b"40/40", b"Disabled", b"0.40 sec"]:
            self.assertIn(marker, packed)

    def test_ctest_unknown_interleaved_and_special_output_stays_raw(self):
        for raw in [b"unknown reporter\n", b"    Start 1: same\ncustom output\n1/1 Test #1: same .... Passed\n",
                    b"    Start 1: other\n1/1 Test #1: same .... Passed\n",
                    b"\xff\n", b"a\r\n", b"tail", b"\x1b[0m\n", b"\x00\n"]:
            self.assertEqual(route.compact(raw, "ctest"), raw)
            self.assertEqual(route.expand(raw), raw)

    def test_parallel_results_and_unicode_names_roundtrip(self):
        raw = ("    Start 1: first\n    Start 2: second\n"
               "1/2 Test #2: second .... Passed 0.00 sec\n"
               "2/2 Test #1: first .... Passed 0.00 sec\n" + "".join(
                   f"    Start {i}: long_unicode_test_name_with spaces_\u0085\u2028_{i}\n"
                   f"{i}/40 Test #{i}: long_unicode_test_name_with spaces_\u0085\u2028_{i} .... Passed 0.00 sec\n"
                   for i in range(3, 41))).encode()
        packed = route.compact(raw, "ctest")
        self.assertNotEqual(packed, raw)
        self.assertEqual(route.expand(packed), raw)
        self.assertIn(b"Start 1: first", packed)
        self.assertIn(b"2/2 Test #1: first .... Passed 0.00 sec", packed)
        collision = raw + b"    Start 41: @next\n41/41 Test #41: literal .... Passed\n"
        self.assertEqual(route.compact(collision, "ctest"), collision)

    def test_ctest_wrapper_executes_once_and_retains_stderr_and_status(self):
        with tempfile.TemporaryDirectory(prefix="rtk-ctest-test-") as directory:
            root = Path(directory)
            raw = "".join(f"    Start {i}: very_descriptive_long_test_identity_{i}\n"
                          f"{i}/40 Test #{i}: very_descriptive_long_test_identity_{i} .... ***Failed 0.01 sec\n"
                          for i in range(1, 41)).encode()
            executable = root / "ctest"
            executable.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nimport os\n"
                                  "p=Path('runs'); p.write_text(p.read_text()+'x' if p.exists() else 'x')\n"
                                  f"os.write(1, {raw!r}); os.write(2,b'complete stderr\\n')\n"
                                  "raise SystemExit(8)\n")
            executable.chmod(0o755)
            result = subprocess.run([sys.executable, route.__file__, str(executable)], cwd=root,
                                    capture_output=True)
            self.assertEqual(result.returncode, 8)
            self.assertEqual(result.stderr, b"complete stderr\n")
            self.assertEqual(route.expand(result.stdout), raw)
            self.assertNotEqual(result.stdout, raw)
            self.assertEqual((root / "runs").read_text(), "x")


if __name__ == "__main__":
    unittest.main()
