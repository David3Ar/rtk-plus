"""Outer package wrappers preserve scripts, arguments and exact diagnostic bytes."""
import unittest
from unittest.mock import patch

import package_routes as route
import prefix_output


class PackageRoutes(unittest.TestCase):
    def test_reviewed_finite_wrappers_and_installs(self):
        for args in [["npm", "install"], ["npm", "ci", "--offline", "--no-audit", "--no-fund"],
                     ["npm", "install", "--offline", "--foreground-scripts", "file:../local"],
                     ["pnpm", "install", "--offline", "--store-dir", "/tmp/store", "--reporter=append-only"],
                     ["npm", "run", "build"], ["pnpm", "run", "test"],
                     ["npm", "test"], ["pnpm", "build"], ["pnpm", "test"],
                     ["pnpm", "lint"], ["pnpm", "typecheck"],
                     ["pnpm", "exec", "tsc", "--noEmit", "--pretty", "false", "source.ts"],
                     ["npm", "run", "typecheck", "--", "WRAPPER_ARG_MARKER"],
                     ["uv", "sync", "--offline", "--no-install-project", "--no-install-workspace"],
                     ["uv", "run", "--offline", "--no-project", "--python", "/tmp/python", "pytest", "-q", "-W", "default"],
                     ["uv", "run", "ruff", "check", "--output-format", "concise", "bad.py"],
                     ["uv", "run", "pytest", "tests/test_file.py", "-q"],
                     ["pip3", "install", "--no-index", "--no-deps", "--target", "/tmp/site", "/tmp/local.whl"],
                     ["uv", "pip", "install", "--offline", "--no-deps", "--target", "/tmp/site", "/tmp/local.whl"]]:
            self.assertTrue(route.eligible(args), args)

    def test_untested_mutating_live_and_machine_forms_are_native(self):
        for args in [[], ["yarn", "add", "pkg"], ["bun", "install", "--json"], ["poetry", "run", "pytest", "--junitxml=x"],
                     ["npm", "update"], ["npm", "install", "--json"], ["npm", "ci", "--dry-run"],
                     ["npm", "build"], ["pnpm", "test", "--watch"], ["npm", "test", "--", "--reporter=json"],
                     ["npm", "run", "dev"], ["npm", "run", "build:fail"], ["npm", "run", "test:watch"], ["npm", "run", "build", "--", "--watch"],
                     ["npm", "run", "lint", "--", "--fix"], ["npm", "run", "test", "--", "--reporter=json"],
                     ["pnpm", "install", "--reporter=ndjson"], ["pnpm", "exec", "node", "-e", "code"],
                     ["pnpm", "exec", "vitest", "run"], ["uv", "run", "tsc"],
                     ["uv", "run", "--with", "ruff", "ruff", "check"], ["uv", "run", "pytest", "--junitxml=x"],
                     ["uv", "run", "ruff", "check", "--fix"], ["uv", "pip", "install", "https://example/a.whl"],
                     ["pip", "install", "--report", "out.json", "."], ["pip", "install", "requests"],
                     ["uv", "sync", "--dry-run"], ["uv", "sync", "--unknown"], ["pip", "install", "--target"]]:
            self.assertFalse(route.eligible(args), args)

    def test_one_encoding_of_original_stream_no_nested_compaction(self):
        raw = (''.join(f'long/shared/source_directory/component/diagnostics.py:{i}:3: F401 message {i}\n'
                       for i in range(40)) + 'runner preamble\n').encode()
        packed = route.compact(raw)
        self.assertLess(len(packed), len(raw))
        self.assertEqual(route.expand(packed), raw)
        self.assertEqual(packed.count(b'RTK-PREFIX-v1 '), 1)
        self.assertEqual(route.expand(route.compact(packed)), packed)

    def test_all_candidates_receive_original_bytes_and_choose_shortest(self):
        raw = b'original\n'
        calls = []
        def candidate(packed):
            def encode(value):
                calls.append(value)
                return packed
            return encode
        with patch.object(route, '_candidates', return_value=[candidate(b'long\n'), candidate(b'x\n')]):
            self.assertEqual(route.compact(raw), b'x\n')
        self.assertEqual(calls, [raw, raw])

    def test_unknown_or_unsafe_streams_remain_raw(self):
        for raw in [b'', b'unknown lifecycle warning\n', b'bad\xff\n', b'ansi\x1b[0m\n',
                    b'CR\r\n', b'\0\n', b'incomplete', b'@0:literal\n']:
            self.assertEqual(route.compact(raw), raw)
            self.assertEqual(route.expand(raw), raw)

    def test_literal_magic_and_complete_foreign_dictionaries_roundtrip(self):
        for raw in [prefix_output.header("rust").encode() + b'@0="path:"\n@0:message\n',
                    prefix_output.header("ruff").encode() + b'literal output\n',
                    b'RTK-PREFIX-v1 unknown\nbad\xff\x00', b'RTK-CTEST-v1 literal\n']:
            packed = route.compact(raw)
            self.assertNotEqual(packed, raw)
            self.assertEqual(route.expand(packed), raw)


if __name__ == '__main__':
    unittest.main()
