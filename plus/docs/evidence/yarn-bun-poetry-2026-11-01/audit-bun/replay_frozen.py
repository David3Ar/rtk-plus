#!/usr/bin/env python3
"""Frozen Bun hook-argv replay; does not re-run Bun or any installation/test command."""
from pathlib import Path
import base64
import json
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
AUDIT_JSON=ROOT/'audit.json'
SCRIPTS=Path('~/.codex/skills/rtk/scripts')
adapter=SCRIPTS/'exact_routes.py'
data=json.loads(AUDIT_JSON.read_text())
selected=['run_build_success','run_test_success','run_build_child_failure','bun_test_pass_skip_custom_io',
          'bun_test_child_failure','bun_test_junit_structured','bun_test_json_reporter_probe',
          'bun_check_type_error','install_missing_local_package']
replays=[]
for name in selected:
    rec=next(x for x in data['native_commands'] if x['name']==name)
    frozen=ROOT/'frozen-replay'/name
    frozen.mkdir(parents=True,exist_ok=True)
    out_path=frozen/'stdout.bin'; err_path=frozen/'stderr.bin'
    out_path.write_bytes(base64.b64decode(rec['stdout_b64']))
    err_path.write_bytes(base64.b64decode(rec['stderr_b64']))
    shim=frozen/'bun-once'
    counter=frozen/'invocations.txt'
    source='\n'.join([
        f'#!{sys.executable}',
        'from pathlib import Path',
        'import os, sys',
        'counter=Path(os.environ["RTK_BUN_SHIM_COUNTER"])',
        'counter.write_text((counter.read_text() if counter.exists() else "")+"x")',
        'sys.stdout.buffer.write(Path(os.environ["RTK_BUN_SHIM_OUT"]).read_bytes())',
        'sys.stderr.buffer.write(Path(os.environ["RTK_BUN_SHIM_ERR"]).read_bytes())',
        'sys.exit(int(os.environ["RTK_BUN_SHIM_STATUS"]))',
        ''
    ])
    shim.write_text(source); shim.chmod(0o755)
    original_argv=rec['argv']
    # Full hook shape: Python exact adapter plus the user's original absolute Bun argv.
    hook_argv=[sys.executable,str(adapter),*original_argv]
    replay_argv=hook_argv.copy()
    replay_argv[2]=str(shim.resolve())  # replace executable explicitly; PATH is irrelevant
    env={**os.environ,'RTK_BUN_SHIM_COUNTER':str(counter),'RTK_BUN_SHIM_OUT':str(out_path),
         'RTK_BUN_SHIM_ERR':str(err_path),'RTK_BUN_SHIM_STATUS':str(rec['status'])}
    p=subprocess.run(replay_argv,cwd=rec['cwd'],env=env,capture_output=True,timeout=60)
    result={'name':name,'original_full_hook_argv':hook_argv,'replay_full_hook_argv':replay_argv,
            'hook_command_before_shim':__import__('shlex').join(hook_argv),
            'absolute_executable_replaced':replay_argv[2]==str(shim.resolve()) and Path(replay_argv[2]).is_absolute(),
            'status':p.returncode,'native_status':rec['status'],
            'stdout_b64':base64.b64encode(p.stdout).decode(),'stderr_b64':base64.b64encode(p.stderr).decode(),
            'stdout_equal':p.stdout==base64.b64decode(rec['stdout_b64']),
            'stderr_equal':p.stderr==base64.b64decode(rec['stderr_b64']),
            'shim_count':counter.read_text() if counter.exists() else None,
            'exactly_one_shim_execution':counter.exists() and counter.read_text()=='x'}
    replays.append(result)
    data['replays']=replays
    data.setdefault('summary',{})['replay_count']=len(replays)
    data['summary']['all_replays_exact']=all(x['stdout_equal'] and x['stderr_equal'] and x['status']==x['native_status'] and x['exactly_one_shim_execution'] and x['absolute_executable_replaced'] for x in replays) if len(replays)==len(selected) else False
    AUDIT_JSON.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'replay_count':len(replays),'all_exact':data['summary']['all_replays_exact'],'statuses':[r['status'] for r in replays],'counts':[r['shim_count'] for r in replays]},indent=2))
