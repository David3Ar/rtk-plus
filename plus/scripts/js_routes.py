"""Finite TS/Vitest/Deno calls with exact sharing of repeated plain paths."""
from pathlib import Path
import re

import prefix_output

TOOLS = {'tsc': 'typescript', 'vitest': 'vitest', 'deno': 'deno'}
PATTERNS = {
    'typescript': re.compile(r'(.+?\.[cm]?[jt]sx?)(\(\d+,\d+\): (?:error|warning) TS\d+:.*)'),
    'vitest': re.compile(r'((?: [✓×↓] | (?:FAIL|PASS)  |(?:stdout|stderr) \| )(?:[^\n]+/)+)([^/\n]+)'),
    'deno': re.compile(r'(    at (?:[^\n]+ \()?file://[^\n]+?)(:\d+:\d+\)?.*)'),
}


def kind(args):
    return TOOLS.get(Path(args[0]).name) if args else None


def _options(rest, flags, values, booleans=(), positional=None):
    index = 0
    while index < len(rest):
        arg = rest[index]
        key, separator, value = arg.partition('=')
        if key in booleans:
            if separator and value not in {'true', 'false'}:
                return False
            if not separator and index + 1 < len(rest) and rest[index + 1] in {'true', 'false'}:
                index += 1
        elif arg in flags:
            pass
        elif key in values:
            if not separator:
                index += 1
                if index >= len(rest) or rest[index].startswith(('-', '@')):
                    return False
            elif not value or value.startswith('@'):
                return False
        elif arg.startswith(('-', '@')) or not arg or (positional and not positional(arg)):
            return False
        index += 1
    return True


def eligible(args):
    family = kind(args)
    if not family:
        return False
    rest = args[1:]
    if family == 'typescript':
        build = bool(rest and rest[0] in {'--build', '-b'})
        if build:
            rest = rest[1:]
        booleans = {'--pretty', '--noEmit', '--strict', '--skipLibCheck', '--incremental',
                    '--composite', '--declaration', '--declarationMap', '--sourceMap', '--allowJs',
                    '--checkJs', '--esModuleInterop', '--noEmitOnError', '--ignoreConfig'}
        values = {'-p', '--project', '-t', '--target', '-m', '--module', '--moduleResolution',
                  '--lib', '--types', '--outDir', '--rootDir', '--tsBuildInfoFile', '--jsx'}
        flags = {'--force', '-f', '--verbose', '-v'} if build else set()
        return _options(rest, flags, values, booleans,
                        None if build else lambda item: bool(re.search(r'\.[cm]?[jt]sx?$', item)))
    if not rest or rest[0] not in ({'run'} if family == 'vitest' else {'check', 'test'}):
        return False
    if family == 'vitest':
        return _options(rest[1:], {'--passWithNoTests', '--no-file-parallelism', '--no-color'},
                        {'-c', '--config', '--root', '--dir', '--project', '-t', '--testNamePattern'},
                        {'--color'})
    # Only finite check/test modes. Explicit reporters and all unknown options stay native.
    flags = {'--cached-only', '--no-remote', '--no-npm', '--no-config', '--no-lock', '--quiet', '-q'}
    if rest[0] == 'test':
        flags |= {'--no-check', '--fail-fast', '--allow-read', '--allow-write', '--allow-env',
                  '--allow-net', '--allow-run', '--allow-sys', '--allow-ffi', '--allow-all', '-A'}
    values = {'-c', '--config', '--import-map', '--lock'}
    if rest[0] == 'test':
        values |= {'--filter', '--jobs', '--allow-read', '--allow-write', '--allow-env',
                   '--allow-net', '--allow-run', '--allow-sys', '--allow-ffi'}
    return _options(rest[1:], flags, values)


def compact(raw, family):
    return prefix_output.compact(raw, family, PATTERNS[family])


def expand(raw, family):
    return prefix_output.expand(raw, family)
