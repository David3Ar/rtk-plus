import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import exact_routes as route
import prefix_output


class ExactRoutes(unittest.TestCase):
    def test_unknown_and_malformed_dictionaries_stay_raw(self):
        unknown = b'RTK-PREFIX-v1 unknown (native text)\n@0=not json\n@0:tail\n'
        self.assertEqual(route.expand(unknown), unknown)
        for kind in ["git", "rg"]:
            header = f"RTK-PREFIX-v1 {kind} (expand @N after Git status columns; before rg line)\n".encode()
            for tail in [b"", b"@0=not json\n@0:tail\n", b"@0=[]\n@0:tail\n",
                         b'@0="prefix"\n@1:tail\n', b'@0="prefix"\n@0:tail',
                         b'@0="prefix"\n@0:tail\n\xff\n', b'@0="prefix"\nliteral\n',
                         b'@0="prefix"\n@0="duplicate"\n@0:tail\n']:
                raw = header + tail
                self.assertEqual(route.expand(raw), raw, raw)

    def test_legacy_compact_protects_reserved_native_output(self):
        payloads = [prefix_output.header("go").encode() + b'@0="native prefix"\n@0:literal\n',
                    b"RTK-CTEST-v1 native lookalike\xff\x00", b"RTK-PREFIX-v1 unknown\xff",
                    prefix_output.header("git").encode() + b"literal without final newline"]
        for kind in ["git", "rg"]:
            for raw in payloads:
                packed = route.compact(raw, kind)
                self.assertNotEqual(packed, raw)
                self.assertTrue(packed.endswith(raw))
                self.assertEqual(route.expand(packed), raw)
                nested = route.compact(packed, kind)
                self.assertEqual(route.expand(nested), packed)

    def test_legacy_dictionary_bytes_remain_identical(self):
        for kind in ["git", "rg"]:
            prefix = "directory/with/a/very/long/repeated/prefix/"
            if kind == "rg":
                prefix += "file.py:"
            raw = (" M " + prefix + "file.py\n" if kind == "git"
                   else prefix + "1:content\n").encode() * 40
            header = f"RTK-PREFIX-v1 {kind} (expand @N after Git status columns; before rg line)\n"
            expected = (header + '@0="' + prefix + '"\n'
                        + (" M @0:file.py\n" if kind == "git" else "@0:1:content\n") * 40).encode()
            with patch.object(Path, "is_file", return_value=True):
                self.assertEqual(route.compact(raw, kind), expected)
                self.assertEqual(route.expand(expected), raw)

    def test_eligible(self):
        for argv in [["git", "status", "--short"], ["git", "status", "-sb"],
                     ["rg", "-n", "pattern", "."], ["rg", "-n", "-F", "--", "-flag", "."]]:
            self.assertTrue(route.eligible(argv), argv)
        for argv in [["git", "diff"], ["git", "status", "--porcelain"],
                     ["git", "status", "--short", "-z"], ["rg", "-n", "--json", "x"],
                     ["rg", "-n", "-C", "2", "x"], ["rg", "--heading", "-n", "x"]]:
            self.assertFalse(route.eligible(argv), argv)

    def test_git_roundtrip_all_names_status_and_order(self):
        raw = "".join(f"{status} directory/with/a/very/long/repeated/prefix/file {i}.txt\n"
                      for i, status in enumerate([" M", "M ", "??", "A "] * 12)).encode()
        compact = route.compact(raw, "git")
        self.assertLess(len(compact), len(raw))
        self.assertEqual(route.expand(compact), raw)

    def test_git_weird_names_and_metadata_raw(self):
        for raw in [b' M "new\\nline"\n', b'R  before -> after\n', b'## main...origin/main\n',
                    b' M file\n', b' M bad\xff\n', b' M one\ntwo\n']:
            self.assertEqual(route.compact(raw, "git"), raw)

    def test_rg_roundtrip_every_line_and_content(self):
        with patch.object(Path, "is_file", return_value=True):
            raw = "".join(f"directory/with/a/long/prefix/file name.py:{i}:@3:content:{i}\n"
                          for i in range(50)).encode()
            compact = route.compact(raw, "rg")
            self.assertLess(len(compact), len(raw))
            self.assertEqual(route.expand(compact), raw)

    def test_rg_unknown_binary_context_and_newline_raw(self):
        for raw in [b'file:1:content\n--\nfile:5:content\n', b'binary file matches\n',
                    b'a\nb:1:c\n', b'file:1:c\r\n', b'a:2:tail', b'a:\xff\n']:
            self.assertEqual(route.compact(raw, "rg"), raw)

    def test_unicode_separators_are_content_not_record_boundaries(self):
        with patch.object(Path, "is_file", return_value=True):
            raw = "".join(f"very/long/directory/name/file.py:{i}:one\u0085two\u2028three\n"
                          for i in range(40)).encode()
            compact = route.compact(raw, "rg")
            self.assertNotEqual(compact, raw)
            self.assertEqual(route.expand(compact), raw)

    def test_actual_git_rg_and_error_exit(self):
        script = Path(route.__file__).resolve()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", directory], check=True)
            for i in range(30):
                p = root / "long_directory/another_directory" / f"file {i}.txt"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("match marker\n" * 3)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            for args in [["git", "status", "--short"], ["rg", "-n", "marker", "."],
                         ["rg", "-n", "not-found", "."], ["rg", "-n", "[", "."]]:
                native = subprocess.run(args, cwd=root, capture_output=True)
                filtered = subprocess.run([os.sys.executable, str(script), *args],
                                          cwd=root, capture_output=True)
                self.assertEqual(filtered.returncode, native.returncode)
                self.assertEqual(filtered.stderr, native.stderr)
                # Separate native rg executions may enumerate files in different order.
                self.assertEqual(sorted(route.expand(filtered.stdout).splitlines()),
                                 sorted(native.stdout.splitlines()))


if __name__ == "__main__":
    unittest.main()
