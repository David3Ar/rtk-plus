"""Finite JS/TS routes must retain every diagnostic and reporter byte."""
import unittest

import js_routes as route


class JsRoutes(unittest.TestCase):
    def test_finite_direct_forms(self):
        cases = {
            'typescript': [['tsc'], ['tsc', '--noEmit', '-p', 'tsconfig.json'],
                           ['/local/.bin/tsc', '--build', 'packages/a', '--verbose'],
                           ['tsc', '--pretty', 'false', '--strict', 'src/space name.ts']],
            'vitest': [['vitest', 'run'], ['/local/.bin/vitest', 'run', '--config=vitest.config.js', 'src/a.test.ts']],
            'deno': [['deno', 'check', 'src/a.ts'], ['deno', 'test', '--no-check', 'src/a_test.ts'],
                     ['/opt/bin/deno', 'test', '--allow-read=/tmp', '--filter', 'chosen test']],
        }
        for family, commands in cases.items():
            for args in commands:
                self.assertEqual(route.kind(args), family, args)
                self.assertTrue(route.eligible(args), args)

    def test_unknown_live_and_exact_interfaces_stay_native(self):
        for args in [[], ['jest'], ['npx', 'tsc'], ['npm', 'test'],
                     ['tsc', '--watch'], ['tsc', '--watch=false'], ['tsc', '--listFiles'],
                     ['tsc', '--listEmittedFiles'], ['tsc', '--generateTrace', 'trace'],
                     ['tsc', '--showConfig'], ['tsc', '--build', '--clean'], ['tsc', '@args.txt'],
                     ['tsc', '-p'], ['tsc', '--pretty=maybe'], ['tsc', '--unknown'],
                     ['vitest'], ['vitest', 'dev'], ['vitest', 'run', '--watch'],
                     ['vitest', 'run', '--reporter=verbose'], ['vitest', 'run', '--reporter', 'json'],
                     ['vitest', 'run', '--outputFile=results.json'], ['vitest', 'run', '--config'],
                     ['deno', 'run', 'a.ts'], ['deno', 'test', '--watch'],
                     ['deno', 'test', '--reporter=dot'], ['deno', 'test', '--junit-path=out.xml'],
                     ['deno', 'check', '--json'], ['deno', 'test', '--', '--watch']]:
            self.assertFalse(route.eligible(args), args)

    def test_repeated_typescript_locations_keep_all_codes_and_unknown_lines(self):
        raw = (''.join(f'project with spaces/long_component_directory/shared_diagnostics/module.ts({i},7): error TS2322: distinct message {i}\n'
                       for i in range(40)) + 'UNKNOWN line\nFound 40 errors.\n').encode()
        packed = route.compact(raw, 'typescript')
        self.assertLess(len(packed), len(raw))
        self.assertEqual(route.expand(packed, 'typescript'), raw)
        self.assertIn(b'UNKNOWN line\nFound 40 errors.', packed)
        for i in range(40):
            self.assertIn(f'({i},7): error TS2322: distinct message {i}'.encode(), packed)

    def test_vitest_every_file_record_and_deno_every_stack_roundtrip(self):
        fixtures = {
            'vitest': ''.join(f' ✓ tests/long_component_directory/shared_suite_directory/case{i}.test.js (1 test) {i}ms\n'
                              for i in range(40)) + 'UNKNOWN console and skipped reason\nTests 40 passed\n',
            'deno': ''.join(f'    at file:///long_component_directory/shared_suite_directory/source.ts:{i}:7\n'
                            for i in range(40)) + 'pass identity ... ok\nskip reason ... ignored\nUNKNOWN\n',
        }
        for family, source in fixtures.items():
            raw = source.encode()
            packed = route.compact(raw, family)
            self.assertLess(len(packed), len(raw), family)
            self.assertEqual(route.expand(packed, family), raw)
            self.assertIn(b'UNKNOWN', packed)

    def test_unrecognized_unsafe_and_literal_dictionary_streams_are_raw(self):
        for family in ['typescript', 'vitest', 'deno']:
            for raw in [b'', b'plain result\n', b'bad\xff\n', b'ansi\x1b[0m\n', b'CR\r\n',
                        b'binary\0\n', b'incomplete', b'@0:literal\n', b'@0="literal"\n']:
                self.assertEqual(route.compact(raw, family), raw)
                self.assertEqual(route.expand(raw, family), raw)


if __name__ == '__main__':
    unittest.main()
