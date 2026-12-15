"""Python checks retain exact streams and reject mutation/machine interfaces."""
import unittest

import python_routes as route
import prefix_output


class PythonRoutes(unittest.TestCase):
    def test_reviewed_ruff_human_checks(self):
        for args in [["ruff", "check"], ["/local/bin/ruff", "check", "--output-format", "concise", "space name.py"],
                     ["ruff", "check", "--no-fix", "--select=F401", "."],
                     ["ruff", "format", "--check", "bad.py"]]:
            self.assertTrue(route.eligible(args), args)

    def test_mutation_machine_unknown_modes_are_native(self):
        for args in [[], ["mypy", "."], ["pyright"], ["ruff", "format"],
                     ["ruff", "check", "--fix"], ["ruff", "check", "--fix-only"],
                     ["ruff", "check", "--output-format=json"], ["ruff", "check", "--output-format", "full"],
                     ["ruff", "check", "--watch"], ["ruff", "check", "--show-settings"],
                     ["ruff", "check", "--output-file", "out"], ["ruff", "check", "--config", "lint.fixable=['ALL']"],
                     ["ruff", "check", "--select"], ["ruff", "format", "--check", "--diff"],
                     ["ruff", "check", "@args"], ["ruff", "check", "--", "--fix"]]:
            self.assertFalse(route.eligible(args), args)

    def test_concise_locations_roundtrip_all_diagnostics_and_unknown_text(self):
        raw = (''.join(f'project with spaces/very_long_shared_source_directory/diagnostics.py:{i}:7: F401 distinct message {i}\n'
                       for i in range(40)) + 'Found 40 errors.\nUNKNOWN warning\n').encode()
        packed = route.compact(raw)
        self.assertLess(len(packed), len(raw))
        self.assertEqual(route.expand(packed), raw)
        self.assertIn(b'Found 40 errors.\nUNKNOWN warning\n', packed)
        for i in range(40):
            self.assertIn(f'{i}:7: F401 distinct message {i}'.encode(), packed)

    def test_raw_boundaries_and_malformed_dictionary_are_raw_safe(self):
        for raw in [b'', b'All checks passed!\n', b'[]\n', b'bad\xff\n', b'ansi\x1b[0m\n',
                    b'CR\r\n', b'binary\0\n', b'incomplete', b'@0:literal\n']:
            self.assertEqual(route.compact(raw), raw)
            self.assertEqual(route.expand(raw), raw)

    def test_literal_dictionary_markers_are_protected_exactly_once(self):
        for raw in [prefix_output.header("ruff").encode() + b'@0="path:"\n@0:message\n',
                    prefix_output.header("ruff").encode() + b'literal output\n',
                    b'RTK-PREFIX-v1 unknown\nbad\xff\x00', b'RTK-CTEST-v1 literal\n']:
            packed = route.compact(raw)
            self.assertNotEqual(packed, raw)
            self.assertEqual(route.expand(packed), raw)


if __name__ == '__main__':
    unittest.main()
