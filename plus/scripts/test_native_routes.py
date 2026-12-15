"""Conservative native build routes and exact diagnostic dictionaries."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cpp_routes
import native_routes as route


class NativeRoutes(unittest.TestCase):
    def test_finite_human_forms(self):
        for args in [["cargo", "build"], ["/usr/bin/cargo", "check", "--offline", "--color", "never"],
                     ["cargo", "clippy", "--all-targets"], ["cargo", "build", "-p", "fixture"],
                     ["go", "build", "./..."], ["go", "test", "-v", "-count=1", "./..."],
                     ["/usr/local/bin/go", "vet", "./..."]]:
            self.assertTrue(route.eligible(args), args)
            self.assertIn(route.kind(args), {"rust", "go"})

    def test_exact_and_unknown_forms_stay_native(self):
        for args in [[], ["cargo"], ["cargo", "test"], ["cargo", "fmt", "--", "--check"],
                     ["cargo", "check", "--message-format=json"], ["cargo", "build", "--future-flag"],
                     ["cargo", "build", "--color", "always"], ["cargo", "clippy", "--", "-D", "warnings"],
                     ["cargo", "check", "--manifest-path"], ["cargo", "build", "@flags"],
                     ["go", "test", "-json", "./..."], ["go", "test", "-args", "-json"],
                     ["go", "build", "-o", "-", "./..."], ["go", "test", "-future-flag"],
                     ["go", "fmt", "./..."], ["go", "test", "-run"],
                     ["go", "test", "-coverprofile=coverage.out"], ["other", "build"]]:
            self.assertFalse(route.eligible(args), args)

    def test_diagnostics_roundtrip_preserves_every_record(self):
        for family, suffix, leader in [("rust", "rs", "  --> "), ("go", "go", "")]:
            raw = ("unrecognized header\n" + "".join(
                f"{leader}/very long/project directory/long_source_directory/diagnostics.{suffix}:{i}:3: "
                f"warning: marker_{i}\n    | source excerpt {i}\n    | ^~~~~\n" for i in range(40))
                + "tail marker: failed, skipped, 3.15s\n").encode()
            packed = route.compact(raw, family)
            self.assertLess(len(packed), len(raw))
            self.assertEqual(route.expand(packed, family), raw)
            self.assertIn(b"marker_39", packed)
            for special in [b"@0:literal\n", b"@0=literal\n", b"\xff\n", b"\x00\n",
                            b"\x1b[0m\n", b"\r\n", b"missing newline"]:
                self.assertEqual(route.compact(raw + special, family), raw + special)
            for unknown in [b"", b"unrecognized\n", b'{"reason":"compiler-message"}\n']:
                self.assertEqual(route.compact(unknown, family), unknown)

    def test_c_compiler_aliases_share_existing_exact_boundaries(self):
        for compiler in ["cc", "gcc", "clang", "gcc-16", "clang-21.1", "/usr/bin/cc"]:
            self.assertTrue(cpp_routes.eligible([compiler, "-Wall", "-c", "source.c"]))
            for flag in ["-E", "-MMD", "-fdiagnostics-format=json", "@args.rsp", "--version"]:
                self.assertFalse(cpp_routes.eligible([compiler, flag, "source.c"]))
        for compiler in ["gcc-wrapper", "clang-cl", "ccache", "gcc-16foo"]:
            self.assertFalse(cpp_routes.is_compiler(compiler))

    def test_go_nested_tests_preserve_all_names_outcomes_and_timings(self):
        parent = "TestRepeatedLongParentSuiteNameForExactPrefixSharingEvidence"
        raw = ("".join(f"=== RUN   {parent}/case_{i}\n"
                       f"    --- {outcome}: {parent}/case_{i} (0.01s)\n"
                       for i, outcome in enumerate(["PASS", "FAIL", "SKIP"] * 20))
               + "GO_ASSERTION_MARKER\nGO_SKIP_REASON\nFAIL\n").encode()
        packed = route.compact(raw, "go")
        self.assertLess(len(packed), len(raw))
        self.assertEqual(route.expand(packed, "go"), raw)
        self.assertIn(b"case_59 (0.01s)", packed)

    def test_wrapper_runs_once_and_preserves_both_streams_and_nonzero_exit(self):
        adapter = Path(__file__).with_name("exact_routes.py")
        with tempfile.TemporaryDirectory(prefix="rtk-native-wrapper-") as directory:
            root = Path(directory)
            for tool, family, suffix, exact in [("cargo", "rust", "rs", "--message-format=json"),
                                                ("go", "go", "go", "-json")]:
                raw = (f"/very/long/project path/repeated_filename.{suffix}:1:3: warning: marker\n" * 40).encode()
                shim = root / tool
                count = root / "runs"
                shim.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nimport os\n"
                                f"p=Path({str(count)!r}); p.write_text(p.read_text()+'x')\n"
                                f"os.write(1,{raw!r}); os.write(2,{raw!r})\nraise SystemExit(7)\n")
                shim.chmod(0o755)
                for options in [[], [exact]]:
                    count.write_text("")
                    result = subprocess.run([sys.executable, str(adapter), str(shim),
                                             "check" if tool == "cargo" else "test", *options],
                                            capture_output=True, env={**os.environ, "RTK_DISABLED": "1"})
                    self.assertEqual(count.read_text(), "x")
                    self.assertEqual(result.returncode, 7)
                    for packed in [result.stdout, result.stderr]:
                        self.assertEqual(route.expand(packed, family), raw)
                        self.assertEqual(packed == raw, bool(options))


if __name__ == "__main__":
    unittest.main()
