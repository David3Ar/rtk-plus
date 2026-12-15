#!/usr/bin/env python3
"""Independently replay frozen Bun streams through the current exact RTK route.

Never launches Bun. The only executable substituted into the hook argv is the
absolute one-shot shim, which emits a previously captured stream and exit code.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
PROJECT = Path('~/.codex/skills')
SCRIPTS = PROJECT / 'rtk' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import exact_routes
import hook
import package_routes

ORIGINAL = Path('/tmp/rtk-bun-audit-20261101/audit.json')
SOL = Path('/tmp/rtk-sol-managers-20261101/continued/results.json')
OUT = ROOT / 'results.json'


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def dump(data):
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')


def source_rows():
    original = json.loads(ORIGINAL.read_text())
    sol = json.loads(SOL.read_text())
    rows = []
    for row in sol['cases']:
        command = row.get('command') or []
        if command and Path(command[0]).name == 'bun':
            streams = {s: base64.b64decode(row['streams'][s]['native_b64']) for s in ('stdout', 'stderr')}
            rows.append({
                'source': 'sol-manager-capture', 'name': row['case'], 'argv': command,
                'cwd': row['cwd'], 'status': row['exit'], 'streams': streams,
                'expected_filtered': not row['native_route'],
                'sol_filtered_sha256': {s: row['streams'][s]['filtered_sha256'] for s in ('stdout','stderr')},
                'sol_tokens': row.get('tokens'),
            })
    for row in original['native_commands']:
        command = row.get('argv') or []
        if command and Path(command[0]).name == 'bun':
            streams = {s: base64.b64decode(row[s + '_b64']) for s in ('stdout', 'stderr')}
            rows.append({
                'source': 'original-luna-native-capture', 'name': row['name'], 'argv': command,
                'cwd': row['cwd'], 'status': row['status'], 'streams': streams,
                'expected_filtered': None,
            })
    return rows, original


def make_shim(folder, original_argv, streams, status):
    folder.mkdir(parents=True, exist_ok=True)
    shim = (folder / Path(original_argv[0]).name).resolve()
    counter = folder / 'runs'
    counter.write_text('')
    shim.write_text(
        f'#!{sys.executable}\n'
        'import os, pathlib, sys\n'
        f'sys.path.insert(0, {str(SCRIPTS)!r})\n'
        'import package_routes\n'
        f'assert pathlib.Path(sys.argv[0]).name == {Path(original_argv[0]).name!r}, sys.argv[0]\n'
        f'assert sys.argv[1:] == {original_argv[1:]!r}, (sys.argv[1:], {original_argv[1:]!r})\n'
        f'assert package_routes.eligible([sys.argv[0], *sys.argv[1:]]) == {bool(package_routes.eligible(original_argv))!r}\n'
        f'p=pathlib.Path({str(counter)!r}); p.write_text(p.read_text()+"x")\n'
        f'os.write(1, {streams["stdout"]!r})\n'
        f'os.write(2, {streams["stderr"]!r})\n'
        f'raise SystemExit({status})\n'
    )
    shim.chmod(0o755)
    return shim, counter


def persist_case(data, item):
    data['cases'].append(item)
    dump(data)


def replay_one(data, item, index):
    original_argv = item['argv']
    command = shlex.join(original_argv)
    payload = {
        'hook_event_name': 'PreToolUse', 'tool_name': 'Bash',
        'permission_mode': 'default', 'tool_input': {'command': command},
    }
    decision = hook.process(payload)
    updated = decision.get('hookSpecificOutput', {}).get('updatedInput', {}).get('command')
    hook_argv = shlex.split(updated) if updated else list(original_argv)
    offset = len(hook_argv) - len(original_argv)
    outer_argv_exact = offset >= 0 and hook_argv[offset:] == original_argv
    eligible = package_routes.eligible(original_argv)
    expected_filtered = item['expected_filtered']
    if expected_filtered is None:
        expected_filtered = eligible
    cwd = Path(item['cwd'])
    cwd_substituted = not cwd.is_dir()
    if cwd_substituted:
        cwd = ROOT / 'replay-cwd'
        cwd.mkdir(exist_ok=True)
    streams = item['streams']
    folder = ROOT / 'replay' / f'{index:03d}-{item["source"]}-{item["name"]}'
    shim, counter = make_shim(folder, original_argv, streams, item['status'])
    replay_argv = list(hook_argv)
    shim_was_absolute = shim.is_absolute()
    if outer_argv_exact and offset < len(replay_argv):
        replay_argv[offset] = str(shim)
    else:
        # Record the failure before stopping; never attempt a command with a bad splice.
        record = {
            'source': item['source'], 'case': item['name'], 'argv': original_argv,
            'native_cwd_recorded': item['cwd'], 'replay_cwd': str(cwd), 'cwd_substituted': cwd_substituted, 'status_expected': item['status'],
            'hook_command': updated, 'hook_argv': hook_argv, 'native_offset': offset,
            'outer_argv_exact': outer_argv_exact, 'package_route_eligible': eligible,
            'expected_filtered': expected_filtered, 'shim_absolute': shim_was_absolute,
            'error': 'full hook argv does not end with the complete original argv',
        }
        persist_case(data, record)
        raise AssertionError(record['error'])
    # The hook command must differ from the original only in the executable slot.
    expected_replay = list(hook_argv)
    expected_replay[offset] = str(shim)
    env = os.environ.copy()
    try:
        proc = subprocess.run(replay_argv, cwd=cwd, env=env, capture_output=True, timeout=60)
        got = {'returncode': proc.returncode, 'stdout': proc.stdout, 'stderr': proc.stderr}
        run_error = None
    except Exception as error:
        got = {'returncode': None, 'stdout': b'', 'stderr': b''}
        run_error = repr(error)
    count = counter.read_text() if counter.exists() else ''
    raw = streams
    packed = {'stdout': got['stdout'], 'stderr': got['stderr']}
    expanded_package = {s: package_routes.expand(packed[s]) for s in ('stdout', 'stderr')}
    expanded_exact = {s: exact_routes.expand(packed[s]) for s in ('stdout', 'stderr')}
    record = {
        'source': item['source'], 'case': item['name'], 'argv': original_argv,
        'native_cwd_recorded': item['cwd'], 'replay_cwd': str(cwd), 'cwd_substituted': cwd_substituted, 'status_expected': item['status'],
        'hook_command': updated, 'hook_argv': hook_argv, 'native_offset': offset,
        'replay_argv': replay_argv, 'replay_argv_is_exact_hook_argv_with_only_exec_replaced': replay_argv == expected_replay,
        'outer_argv_exact': outer_argv_exact, 'package_route_eligible': eligible,
        'expected_filtered': expected_filtered, 'filtered': bool(updated),
        'shim_path': str(shim), 'shim_absolute': shim_was_absolute,
        'counter_contents': count, 'counter_once': count == 'x',
        'filtered_status': got['returncode'], 'status_exact': got['returncode'] == item['status'],
        'run_error': run_error,
        'streams': {},
        'sol_tokens': item.get('sol_tokens'),
    }
    for s in ('stdout', 'stderr'):
        expected_packed = package_routes.compact(raw[s]) if expected_filtered else raw[s]
        record['streams'][s] = {
            'native_sha256': digest(raw[s]), 'filtered_sha256': digest(packed[s]),
            'package_compact_sha256': digest(expected_packed),
            'native_bytes': len(raw[s]), 'filtered_bytes': len(packed[s]),
            'package_compact_bytes': len(expected_packed),
            'filtered_matches_package_compact': packed[s] == expected_packed,
            'native_b64': base64.b64encode(raw[s]).decode(),
            'filtered_b64': base64.b64encode(packed[s]).decode(),
            'package_routes_expand_exact': expanded_package[s] == raw[s],
            'exact_routes_expand_exact': expanded_exact[s] == raw[s],
            'sol_filtered_sha256_recorded': (item.get('sol_filtered_sha256') or {}).get(s),
            'sol_filtered_sha256_matches_independent_replay': (digest(packed[s]) == (item.get('sol_filtered_sha256') or {}).get(s)) if item.get('sol_filtered_sha256') else None,
            'expanded_package_sha256': digest(expanded_package[s]),
            'expanded_exact_sha256': digest(expanded_exact[s]),
        }
    # Persist the complete evidence before assertions so failures do not lose the run.
    persist_case(data, record)
    assert record['outer_argv_exact'], (item['name'], hook_argv, original_argv)
    assert record['replay_argv_is_exact_hook_argv_with_only_exec_replaced']
    assert shim_was_absolute
    assert count == 'x', (item['name'], count)
    assert run_error is None, (item['name'], run_error)
    assert got['returncode'] == item['status'], (item['name'], got['returncode'], item['status'])
    assert bool(updated) == expected_filtered, (item['name'], updated, expected_filtered)
    for s in ('stdout', 'stderr'):
        assert expanded_package[s] == raw[s], (item['name'], s, 'package_routes')
        assert expanded_exact[s] == raw[s], (item['name'], s, 'exact_routes')
        expected_packed = package_routes.compact(raw[s]) if expected_filtered else raw[s]
        assert packed[s] == expected_packed, (item['name'], s, 'filtered bytes differ from package_routes.compact')


def boundary_probes(original):
    out = []
    probes = []
    for old in original['route_probes']:
        probes.append((old['name'], old['argv'], old.get('package_routes_eligible')))
    bun = original['binary']
    for name, tail, expected in [
        ('install-reviewed', ['install'], True),
        ('install-reviewed-options', ['install','--offline','--no-progress','--cache-dir','/tmp/bun-cache'], True),
        ('run-build-reviewed', ['run','build','ARG_ONE','ARG_TWO'], True),
        ('run-test-reviewed', ['run','test','ARG_ONE'], True),
        ('run-lint-reviewed', ['run','lint'], True),
        ('run-typecheck-reviewed', ['run','typecheck','--','ARG'], True),
        ('direct-test-native', ['test'], False),
        ('direct-test-junit-native', ['test','--reporter=junit'], False),
        ('direct-test-json-native', ['test','--reporter=json'], False),
        ('direct-test-dots-native', ['test','--reporter=dots'], False),
        ('direct-test-watch-native', ['test','--watch'], False),
        ('direct-test-unknown-native', ['test','--future-flag'], False),
        ('direct-test-incomplete-option-native', ['test','--timeout'], False),
        ('direct-check-native', ['--check','src.ts'], False),
        ('direct-build-native', ['build','entry.ts'], False),
        ('run-watch-native', ['run','build','--watch'], False),
        ('run-reporter-native', ['run','test','--','--reporter=json'], False),
        ('unknown-script-native', ['run','dev'], False),
        ('install-dry-run-native', ['install','--dry-run'], False),
        ('registry-add-native', ['add','pkg'], False),
        ('publish-native', ['publish'], False),
    ]:
        probes.append((name, [bun, *tail], expected))
    for name, argv, prior in probes:
        command = shlex.join(argv)
        decision = hook.process({'hook_event_name':'PreToolUse','tool_name':'Bash',
                                 'permission_mode':'default','tool_input':{'command':command}})
        updated = decision.get('hookSpecificOutput', {}).get('updatedInput', {}).get('command')
        now = bool(updated)
        eligible = package_routes.eligible(argv)
        item = {'name':name,'argv':argv,'previous_audit_route_eligible':prior,
                'current_package_route_eligible':eligible,'current_hook_filtered':now,
                'hook_command':updated,'native_exact':not now}
        out.append(item)
        assert now == eligible, (name, updated, eligible)
        if prior is not None and name in {x[0] for x in probes[:len(original['route_probes'])]}:
            # Prior audit was pre-feature evidence; report the delta without treating it as current truth.
            item['prior_route_value_is_historical'] = True
        if name in {x[0] for x in probes[len(original['route_probes']):]}:
            expected = prior
            assert eligible == expected, (name, eligible, expected)
    return out


def codec_edges():
    literals = {
        'short': b'All checks passed!\n',
        'ansi': b'\x1b[31mfile.py:1:1: F401 marker\x1b[0m\n',
        'invalid_utf8': b'file.py:\xff\xfe diagnostic\n',
        'incomplete_final_line': b'long_shared.py:1:1: F401 repeated diagnostic without final newline',
        'cr_nul': b'file.py:1:1: F401\r\x00diagnostic\n',
        'literal_prefix_magic': b'RTK-PREFIX-v1 ruff\n@0="literal.py:"\n@0:1:1: F401 literal\n',
        'literal_ctest_magic': b"RTK-CTEST-v1 (Start @next = literal data)\n      Start 1: @next\n",
        'unknown_magic': b'RTK-PREFIX-v1 unknown\nraw marker\n',
    }
    rows = []
    for name, raw in literals.items():
        packed = package_routes.compact(raw)
        expanded_package = package_routes.expand(packed)
        expanded_exact = exact_routes.expand(packed)
        rows.append({'case':name,'native_sha256':digest(raw),'packed_sha256':digest(packed),
                     'native_b64':base64.b64encode(raw).decode(),'packed_b64':base64.b64encode(packed).decode(),
                     'native_bytes':len(raw),'packed_bytes':len(packed),
                     'package_routes_expand_exact':expanded_package==raw,
                     'exact_routes_expand_exact':expanded_exact==raw,
                     'raw_fallback':packed==raw})
        assert expanded_package == raw, name
        assert expanded_exact == raw, name
    return rows


def main():
    prior_incident = {
        'superseded_verdict': None,
        'valid': False,
        'cause': 'The first replay used a shim named bun-once-shim. exact_routes.main reclassified that basename as an unsupported tool and passed raw output through, so byte-perfect expansion checks were vacuous.',
        'fix': 'The corrected replay names the absolute shim exactly bun, asserts the shim command remains route-eligible, and compares each filtered stream byte-for-byte with package_routes.compact(raw).',
    }
    if OUT.exists():
        try:
            previous = json.loads(OUT.read_text())
            prior_incident = previous.get('superseded_replay_incident', prior_incident)
            if prior_incident.get('superseded_verdict') is None:
                prior_incident['superseded_verdict'] = {
                    'summary': previous.get('summary'),
                    'results_file': str(OUT),
                }
        except (OSError, ValueError):
            pass
    rows, original = source_rows()
    data = {
        'audit': 'Independent Luna cross-domain verification of Bun routes',
        'date': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'project': str(PROJECT),
        'sources': {'original_luna':str(ORIGINAL),'sol_capture':str(SOL)},
        'source_tool_versions': json.loads(SOL.read_text()).get('versions', {}),
        'original_bun_version': json.loads(ORIGINAL.read_text()).get('tool_versions', {}),
        'method': 'Frozen raw streams only. Every replay uses exact hook argv with its executable slot replaced by an absolute one-shot shim named exactly bun; Bun itself is never invoked.',
        'superseded_replay_incident': prior_incident,
        'cases': [], 'route_boundary_probes': [], 'codec_edge_probes': [],
        'summary': {'source_case_count':len(rows)},
    }
    dump(data)
    for i,item in enumerate(rows):
        replay_one(data,item,i)
        print(f"PASS {i+1}/{len(rows)} {item['source']} {item['name']}",flush=True)
    data['route_boundary_probes'] = boundary_probes(original)
    data['codec_edge_probes'] = codec_edges()
    data['summary'].update({
        'replayed_cases':len(data['cases']),
        'all_hook_argv_exact':all(x.get('outer_argv_exact') for x in data['cases']),
        'all_one_shot_counters_once':all(x.get('counter_once') for x in data['cases']),
        'all_statuses_exact':all(x.get('status_exact') for x in data['cases']),
        'all_streams_expand_exact_via_package_routes':all(x['streams'][s]['package_routes_expand_exact'] for x in data['cases'] for s in ('stdout','stderr')),
        'all_streams_expand_exact_via_exact_routes':all(x['streams'][s]['exact_routes_expand_exact'] for x in data['cases'] for s in ('stdout','stderr')),
        'filtered_case_count':sum(x['filtered'] for x in data['cases']),
        'native_case_count':sum(not x['filtered'] for x in data['cases']),
        'native_offset_counts':{str(offset):sum(x['native_offset']==offset for x in data['cases']) for offset in sorted({x['native_offset'] for x in data['cases']})},
        'native_bytes_total':sum(x['streams'][s]['native_bytes'] for x in data['cases'] for s in ('stdout','stderr')),
        'filtered_bytes_total':sum(x['streams'][s]['filtered_bytes'] for x in data['cases'] for s in ('stdout','stderr')),
        'byte_savings_total':sum(x['streams'][s]['native_bytes']-x['streams'][s]['filtered_bytes'] for x in data['cases'] for s in ('stdout','stderr')),
        'all_filtered_streams_match_package_compact':all(x['streams'][s]['filtered_matches_package_compact'] for x in data['cases'] for s in ('stdout','stderr')),
        'sol_filtered_hash_match_count':sum(x['streams'][s]['sol_filtered_sha256_matches_independent_replay'] is True for x in data['cases'] for s in ('stdout','stderr')),
        'sol_filtered_hash_match_all_recorded':all(x['streams'][s]['sol_filtered_sha256_matches_independent_replay'] is True for x in data['cases'] if x['source']=='sol-manager-capture' for s in ('stdout','stderr')),
        'bun_typecheck_token_measurement_from_sol':next((x.get('sol_tokens') for x in data['cases'] if x['case']=='bun-typecheck-25-errors' and x['source']=='sol-manager-capture'), None),
        'positive_savings_cases':[{'source':x['source'],'case':x['case'],'stdout_saved':x['streams']['stdout']['native_bytes']-x['streams']['stdout']['filtered_bytes'],'stderr_saved':x['streams']['stderr']['native_bytes']-x['streams']['stderr']['filtered_bytes']} for x in data['cases'] if any(x['streams'][s]['native_bytes']>x['streams'][s]['filtered_bytes'] for s in ('stdout','stderr'))],
        'all_route_probes_match_current_package_eligibility':all(x['current_hook_filtered']==x['current_package_route_eligible'] for x in data['route_boundary_probes']),
        'all_codec_edges_exact':all(x['package_routes_expand_exact'] and x['exact_routes_expand_exact'] for x in data['codec_edge_probes']),
    })
    source_files = [
        'rtk/scripts/hook.py', 'rtk/scripts/exact_routes.py', 'rtk/scripts/package_routes.py',
        'rtk/scripts/package_args.py', 'rtk/scripts/manager_evidence.py', 'rtk/scripts/test_manager_routes.py',
    ]
    data['source_sha256'] = {path: digest((PROJECT / path).read_bytes()) for path in source_files}
    data['input_sha256'] = {str(p): digest(p.read_bytes()) for p in (ORIGINAL, SOL)}
    data['verifier_sha256'] = digest(Path(__file__).read_bytes())
    dump(data)
    assert all(data['summary'][key] for key in (
        'all_hook_argv_exact','all_one_shot_counters_once','all_statuses_exact',
        'all_streams_expand_exact_via_package_routes','all_streams_expand_exact_via_exact_routes',
        'all_route_probes_match_current_package_eligibility','all_codec_edges_exact',
        'all_filtered_streams_match_package_compact','sol_filtered_hash_match_all_recorded'))
    print(json.dumps(data['summary'],indent=2))

if __name__ == '__main__':
    main()
