#!/usr/bin/env python3
"""Real finite JS fixtures, followed by exact replay through the installed hook adapter."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

import exact_routes
import hook
import js_routes


def check_js(evidence=None, luna=None):
    evidence = Path(evidence) if evidence else None
    if evidence:
        evidence.mkdir(parents=True, exist_ok=True)
    try:
        import tiktoken
        tokenizer = tiktoken.get_encoding('o200k_base')
    except ImportError:
        tokenizer = None
    toolbox = Path.home() / '.agents/harness-skills/toolbox/node/node_modules/.bin'
    env = {**os.environ, 'PATH': str(toolbox) + os.pathsep + os.environ['PATH'],
           'NO_COLOR': '1', 'CI': '1', 'RTK_DISABLED': '1'}
    # FORCE_COLOR=0 still causes Deno 2.9.5 ANSI; removing it is a distinct real fixture.
    env.pop('FORCE_COLOR', None)
    versions, rows = {}, []
    for name in ['tsc', 'vitest', 'deno']:
        if shutil.which(name, path=env['PATH']):
            result = subprocess.run([name, '--version'], env=env, capture_output=True, timeout=30)
            versions[name] = dict(status=result.returncode, stdout=result.stdout.decode(), stderr=result.stderr.decode())

    with tempfile.TemporaryDirectory(prefix='rtk-js-check-') as directory:
        root = Path(directory)
        long = Path('project with spaces/long_component_directory/shared_suite_directory')
        (root / long).mkdir(parents=True)
        (root / 'package.json').write_text('{"private":true,"type":"module"}\n')
        if toolbox.parent.is_dir():
            modules = root / 'node_modules'
            modules.mkdir()
            (modules / 'vitest').symlink_to(toolbox.parent / 'vitest')

        def replay(name, args, original, origin):
            family = js_routes.kind(args)
            command = shlex.join(args)
            # Eligibility is checked with no disable override; only frozen synthetic bytes execute.
            output = hook.process({'hook_event_name': 'PreToolUse', 'tool_name': 'Bash',
                                   'permission_mode': 'default', 'tool_input': {'command': command}})
            rewritten = output.get('hookSpecificOutput', {}).get('updatedInput', {}).get('command', command)
            expected_route = js_routes.eligible(args)
            assert (rewritten != command) == expected_route, (name, 'routing', rewritten)
            with tempfile.TemporaryDirectory(dir=root) as temporary:
                shim = Path(temporary) / args[0]
                shim.write_text(f'#!{sys.executable}\nimport os\n'
                                f'os.write(1,{original.stdout!r})\nos.write(2,{original.stderr!r})\n'
                                f'raise SystemExit({original.returncode})\n')
                shim.chmod(0o755)
                filtered = subprocess.run(shlex.split(rewritten), cwd=root,
                                          env={**env, 'PATH': temporary + os.pathsep + env['PATH']},
                                          capture_output=True, timeout=30)
            assert filtered.returncode == original.returncode, (name, 'status')
            streams = {}
            for stream in ['stdout', 'stderr']:
                raw, packed = getattr(original, stream), getattr(filtered, stream)
                assert exact_routes.expand(packed) == raw, (name, stream, 'roundtrip')
                if not expected_route:
                    assert packed == raw, (name, stream, 'native format')
                streams[stream] = dict(native_b64=base64.b64encode(raw).decode(),
                                       filtered_b64=base64.b64encode(packed).decode(),
                                       native_sha256=hashlib.sha256(raw).hexdigest(),
                                       filtered_sha256=hashlib.sha256(packed).hexdigest(),
                                       native_bytes=len(raw), filtered_bytes=len(packed), roundtrip=True)
                if evidence:
                    for label, value in [('native', raw), ('filtered', packed)]:
                        (evidence / f'{name}.{label}.{stream}.bin').write_bytes(value)
            tokens = None
            if tokenizer:
                counts = [sum(len(tokenizer.encode(getattr(item, stream).decode('utf-8', 'replace'),
                                                  disallowed_special=())) for stream in ['stdout', 'stderr'])
                          for item in [original, filtered]]
                tokens = dict(native=counts[0], filtered=counts[1], saved=counts[0]-counts[1],
                              percent=round(100*(1-counts[1]/counts[0]), 2) if counts[0] else 0)
            rows.append(dict(case=name, origin=origin, argv=args, family=family, routed=expected_route,
                             native_status=original.returncode, filtered_status=filtered.returncode,
                             streams=streams, tokens=tokens))

        def run(name, args, expected):
            native = subprocess.run(args, cwd=root, env=env, capture_output=True, timeout=60)
            assert native.returncode == expected, (name, native)
            if args[0] == 'vitest':
                assert b'Startup Error' not in native.stderr, (name, 'fixture failed to start')
            replay(name, args, native, 'new real finite synthetic fixture')
            return native

        if 'tsc' in versions:
            source = long / 'diagnostics.ts'
            (root / source).write_text('export {};\n' + ''.join(
                f'const number_{i}: number = "TYPE_MARKER_{i}";\n' for i in range(40)))
            args = ['tsc', '--noEmit', '--ignoreConfig', '--strict', '--skipLibCheck', '--pretty', 'false', str(source)]
            run('tsc-long-path-errors', args, 1)
            clean = long / 'clean.ts'
            (root / clean).write_text('export const answer: number = 42;\n')
            run('tsc-success', [*args[:-1], str(clean)], 0)
            (root / 'tsconfig.json').write_text(json.dumps({'compilerOptions': {'composite': True,
                'skipLibCheck': True, 'pretty': False}, 'files': [str(clean)]}))
            run('tsc-build', ['tsc', '--build', 'tsconfig.json'], 0)

        if 'vitest' in versions:
            for i in range(24):
                (root / long / f'case_{i}.test.js').write_text(
                    'import {test,expect} from "vitest";\n'
                    f'test("PASS_{i}",()=>expect({i}).toBe({i}));\n')
            run('vitest-many-default-file-results', ['vitest', 'run'], 0)
            # A configured verbose reporter also reaches the same route without injected flags.
            (root / 'vitest.config.js').write_text('export default {test:{reporters:["verbose"]}};\n')
            (root / long / 'mixed.test.js').write_text('import {test,expect} from "vitest";\n'
                'test("PASS_MARKER",()=>{console.log("UNKNOWN_STDOUT");console.error("UNKNOWN_STDERR")});\n'
                'test.skip("SKIP_REASON_MARKER",()=>{});\n'
                'test("FAIL_MARKER",()=>expect({value:1}).toEqual({value:2}));\n' + ''.join(
                    f'test("PASS_CASE_{i}",()=>expect({i}).toBe({i}));\n' for i in range(40)))
            verbose = run('vitest-configured-verbose-failure', ['vitest', 'run', str(long / 'mixed.test.js')], 1)
            for marker in ['PASS_MARKER', 'SKIP_REASON_MARKER', 'FAIL_MARKER', 'UNKNOWN_STDOUT', 'UNKNOWN_STDERR']:
                assert marker.encode() in verbose.stdout + verbose.stderr, marker
            run('vitest-explicit-json', ['vitest', 'run', '--reporter=json', '--outputFile=machine.json',
                                         str(long / 'mixed.test.js')], 1)
            machine_report = (root / 'machine.json').read_bytes()
            assert json.loads(machine_report)['numFailedTests'] == 1
            if evidence:
                (evidence / 'vitest-machine-report.json').write_bytes(machine_report)

        if 'deno' in versions:
            bad = long / 'deno_bad.ts'
            (root / bad).write_text(''.join(f'const number_{i}: number = "TYPE_MARKER_{i}";\n' for i in range(40)))
            run('deno-long-path-check-errors', ['deno', 'check', str(bad)], 1)
            test = long / 'deno_test.ts'
            (root / test).write_text('Deno.test("PASS_MARKER",()=>{console.log("UNKNOWN_STDOUT")});\n'
                'Deno.test({name:"SKIP_REASON_MARKER",ignore:true,fn(){}});\n' + ''.join(
                f'Deno.test("FAIL_MARKER_{i}",()=>{{console.error("UNKNOWN_STDERR_{i}");throw new Error("STACK_MARKER_{i}")}});\n'
                for i in range(24)))
            run('deno-long-path-test-failures', ['deno', 'test', '--no-check', str(test)], 1)

        if luna and Path(luna).is_file():
            frozen = json.loads(Path(luna).read_text())
            for case in frozen['cases']:
                args = case['native_argv']
                args = [Path(args[0]).name, *args[1:]]
                if not js_routes.kind(args):
                    continue
                record = case['runs']['native']
                native = subprocess.CompletedProcess(args, record['status'],
                    base64.b64decode(record['stdout_b64']), base64.b64decode(record['stderr_b64']))
                replay('luna-' + case['case'], args, native, 'frozen Luna native output; not rerun')
    scripts = Path(__file__).parent
    hashes = {name: hashlib.sha256((scripts / name).read_bytes()).hexdigest()
              for name in ['js_routes.py', 'prefix_output.py', 'exact_routes.py', 'hook.py', 'js_checks.py']}
    result = dict(versions=versions, script_sha256=hashes, frozen_luna_source=str(luna) if luna else None, tokenizer='tiktoken o200k_base' if tokenizer else None,
                  scope='Temporary synthetic fixtures and frozen Luna replay; original commands execute once.',
                  environment={key: env[key] for key in ['CI', 'NO_COLOR', 'RTK_DISABLED']},
                  cases=rows)
    if evidence:
        (evidence / 'results.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'versions': versions, 'cases': [dict(case=r['case'], routed=r['routed'],
                      status=r['native_status'], tokens=r['tokens']) for r in rows]}, indent=2))
    return result


if __name__ == '__main__':
    check_js(sys.argv[1] if len(sys.argv) > 1 else None,
             sys.argv[2] if len(sys.argv) > 2 else None)
