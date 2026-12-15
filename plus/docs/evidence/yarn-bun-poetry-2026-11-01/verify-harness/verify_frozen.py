#!/usr/bin/env python3
"""Run the focused harness regression and replay one frozen Bun tsc record.
No Bun executable/job is launched; maintained Evidence.replay receives frozen streams.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
PROJECT = Path('~/.codex/skills')
SOL = Path('/tmp/rtk-sol-managers-20261101/continued/results.json')
OUT = ROOT / 'results.json'
TEST_RESULT = ROOT / 'focused-test.json'
EVIDENCE_DIR = ROOT / 'maintained-evidence'
MARKER = ROOT / 'cwd-substitute.md'
SCRIPTS = PROJECT / 'rtk/scripts'
sys.path.insert(0, str(SCRIPTS))
from manager_evidence import Evidence


def sha(b):
    return hashlib.sha256(b).hexdigest()


def save(data):
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')


def main():
    data = {
        'audit': 'Maintained harness hardening miniverification',
        'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'project': str(PROJECT),
        'source_input': str(SOL),
        'native_bun_jobs_run': False,
        'focused_test': None,
        'frozen_replay': None,
        'source_sha256': {},
    }
    save(data)

    test_argv = [sys.executable, '-m', 'unittest', 'discover', '-s', str(SCRIPTS), '-p', 'test_manager_routes.py']
    test = subprocess.run(test_argv, cwd=PROJECT, env=os.environ.copy(), capture_output=True)
    test_row = {
        'argv': test_argv, 'cwd': str(PROJECT), 'returncode': test.returncode,
        'stdout_b64': base64.b64encode(test.stdout).decode(),
        'stderr_b64': base64.b64encode(test.stderr).decode(),
        'stdout_sha256': sha(test.stdout), 'stderr_sha256': sha(test.stderr),
        'stdout': test.stdout.decode('utf-8', 'backslashreplace'),
        'stderr': test.stderr.decode('utf-8', 'backslashreplace'),
    }
    TEST_RESULT.write_text(json.dumps(test_row, indent=2, ensure_ascii=False) + '\n')
    data['focused_test'] = test_row
    save(data)
    assert test.returncode == 0, ('focused test_manager_routes failed', test_row)

    source_data = json.loads(SOL.read_text())
    native_row = next(row for row in source_data['cases'] if row['case'] == 'bun-typecheck-25-errors')
    native_cwd = Path(native_row['cwd'])
    fresh_cwd = ROOT / 'fresh-replay-cwd'
    fresh_cwd.mkdir(exist_ok=True)
    MARKER.write_text(
        '# Replay CWD substitution\n\n'
        f'- Frozen native record CWD: `{native_row["cwd"]}`\n'
        f'- Frozen native CWD existed at verification start: `{native_cwd.is_dir()}`\n'
        f'- Actual replay CWD: `{fresh_cwd}`\n'
        '- The replay uses the fresh empty directory above because the original fixture CWD is unavailable or intentionally not reused.\n'
        '- No Bun process, build, or typecheck was run; `Evidence.replay` substitutes an absolute one-shot shim named `bun` that emits the frozen stdout/stderr/status.\n'
    )
    frozen = {
        'case': native_row['case'], 'command': native_row['command'],
        'cwd': str(fresh_cwd), 'native_cwd_recorded': native_row['cwd'],
        'exit': native_row['exit'], 'native_route': native_row['native_route'],
        'streams': {
            stream: {'native_b64': native_row['streams'][stream]['native_b64'],
                     'native_sha256': native_row['streams'][stream]['native_sha256']}
            for stream in ('stdout', 'stderr')
        },
        'sol_filtered_sha256_expected': {stream: native_row['streams'][stream]['filtered_sha256'] for stream in ('stdout','stderr')},
        'sol_token_measurement_expected': native_row.get('tokens'),
    }
    data['frozen_replay'] = {
        'case': frozen['case'], 'command': frozen['command'], 'native_cwd_recorded': frozen['native_cwd_recorded'],
        'replay_cwd': frozen['cwd'], 'cwd_substituted': str(fresh_cwd) != native_row['cwd'],
        'native_status': frozen['exit'], 'native_route': frozen['native_route'],
        'native_sha256': {s:frozen['streams'][s]['native_sha256'] for s in ('stdout','stderr')},
        'sol_filtered_sha256_expected': frozen['sol_filtered_sha256_expected'],
        'sol_token_measurement_expected': frozen['sol_token_measurement_expected'],
    }
    save(data)

    evidence = Evidence(EVIDENCE_DIR)
    evidence.data['cases'].append(frozen)
    evidence.save()
    evidence.replay(frozen, os.environ.copy())
    counter_path = EVIDENCE_DIR / 'replay' / '1' / 'runs'
    counter = counter_path.read_text() if counter_path.exists() else None
    checks = {
        'full_hook_outer_argv_exact': frozen.get('outer_argv_exact') is True,
        'absolute_shim_used': Path(frozen['hook_command'].split()[2]).is_absolute() if frozen.get('hook_command') else False,
        'shim_basename_matches_bun': Path(frozen['hook_command'].split()[2]).name == Path(frozen['command'][0]).name if frozen.get('hook_command') else False,
        'counter_contents': counter,
        'counter_once': counter == 'x',
        'status_exact': frozen.get('filtered_exit') == frozen['exit'],
        'stdout_expected_compact_sha256': frozen['streams']['stdout'].get('filtered_sha256') == frozen['sol_filtered_sha256_expected']['stdout'],
        'stderr_expected_compact_sha256': frozen['streams']['stderr'].get('filtered_sha256') == frozen['sol_filtered_sha256_expected']['stderr'],
        'stdout_filtered_bytes': len(base64.b64decode(frozen['streams']['stdout']['filtered_b64'])),
        'stderr_filtered_bytes': len(base64.b64decode(frozen['streams']['stderr']['filtered_b64'])),
        'stdout_native_bytes': len(base64.b64decode(frozen['streams']['stdout']['native_b64'])),
        'stderr_native_bytes': len(base64.b64decode(frozen['streams']['stderr']['native_b64'])),
    }
    data['frozen_replay'].update({
        'hook_command': frozen.get('hook_command'),
        'replay_count': frozen.get('replay_count'),
        'filtered_status': frozen.get('filtered_exit'),
        'filtered_sha256': {s:frozen['streams'][s].get('filtered_sha256') for s in ('stdout','stderr')},
        'filtered_b64': {s:frozen['streams'][s].get('filtered_b64') for s in ('stdout','stderr')},
        'expected_package_compact_sha256': frozen['sol_filtered_sha256_expected'],
        'tokens_measured_by_maintained_helper': frozen.get('tokens'),
        'checks': checks,
    })
    data['source_sha256'] = {
        rel: sha((PROJECT / rel).read_bytes()) for rel in [
            'rtk/scripts/manager_evidence.py', 'rtk/scripts/test_manager_routes.py',
            'rtk/scripts/package_routes.py', 'rtk/scripts/package_args.py',
            'rtk/scripts/exact_routes.py', 'rtk/scripts/hook.py',
        ]
    }
    data['input_sha256'] = {str(SOL): sha(SOL.read_bytes())}
    data['maintained_evidence_sha256'] = sha((EVIDENCE_DIR / 'results.json').read_bytes())
    data['verifier_sha256'] = sha(Path(__file__).read_bytes())
    save(data)
    assert all(checks[key] for key in (
        'full_hook_outer_argv_exact','absolute_shim_used','shim_basename_matches_bun',
        'counter_once','status_exact','stdout_expected_compact_sha256','stderr_expected_compact_sha256'))
    print(json.dumps({'focused_test_status':test.returncode,'frozen_replay_checks':checks,
                      'token_measurement':frozen.get('tokens')},indent=2))

if __name__ == '__main__':
    main()
