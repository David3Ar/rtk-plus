#!/usr/bin/env python3
import base64, hashlib, importlib, json, os, shlex, subprocess, sys
from pathlib import Path

ROOT = Path('~/.codex/skills/rtk/scripts')
SRC = Path('/tmp/rtk-sol-managers-20261101/continued/results.json')
ORIGINAL = Path('/tmp/rtk-poetry-audit-20261101/audit.json')
OUT = Path('/tmp/rtk-poetry-verify-20261101')
sys.path.insert(0, str(ROOT))
import hook, package_routes, exact_routes, prefix_output

def sha(b): return hashlib.sha256(b).hexdigest()
def dec_stream(stream):
    native = base64.b64decode(stream['native_b64'])
    packed = base64.b64decode(stream['filtered_b64'])
    assert sha(native) == stream['native_sha256']
    assert sha(packed) == stream['filtered_sha256']
    assert native.decode('utf-8','replace') == stream['native']
    assert packed.decode('utf-8','replace') == stream['filtered']
    return native, packed

def main():
    sol = json.loads(SRC.read_text())
    results = {'source_files': {}, 'adapter_sha256_claimed': sol.get('adapter_sha256'), 'cases': [], 'routing_probes': [], 'boundary_probes': []}
    for p in [SRC, ORIGINAL, ROOT/'package_routes.py',ROOT/'package_args.py',ROOT/'manager_evidence.py',ROOT/'hook.py',ROOT/'exact_routes.py',ROOT/'prefix_output.py']:
        results['source_files'][str(p)] = sha(p.read_bytes())
    # Recreate only the author's frozen stream emission. No package manager or inner tool runs.
    for orig in sol['cases']:
        if not str(orig.get('case','')).startswith('poetry-'):
            continue
        args = orig['command']
        cmd = shlex.join(args)
        rewritten = hook.process({'hook_event_name':'PreToolUse','tool_name':'Bash','permission_mode':'default','tool_input':{'command':cmd}})
        updated = rewritten.get('hookSpecificOutput',{}).get('updatedInput',{}).get('command')
        native_route = bool(orig['native_route'])
        assert bool(updated) != native_route, (orig['case'],updated,native_route)
        if updated:
            argv = shlex.split(updated)
            assert argv[2:] == args, (orig['case'],'hook argv changed',argv,args)
            offset = 2
        else:
            argv = list(args); offset = 0
        streams = {}
        expected_packed_streams = {}
        for name in ('stdout','stderr'):
            native, expected_packed = dec_stream(orig['streams'][name])
            streams[name] = native
            expected_packed_streams[name] = expected_packed
            # For filtered routes, both decoders independently must reproduce native bytes.
            if not native_route:
                assert package_routes.compact(native) == expected_packed, (orig['case'],name,'stored filter differs from package_routes.compact')
                assert package_routes.expand(expected_packed) == native, (orig['case'],name,'package decode source mismatch')
                assert exact_routes.expand(expected_packed) == native, (orig['case'],name,'exact decode source mismatch')
            else:
                assert package_routes.compact(native) == native, (orig['case'],name,'native stream would compact')
                assert expected_packed == native, (orig['case'],name,'native expected bytes differ')
        case_dir = OUT/'replay'/orig['case']
        case_dir.mkdir(parents=True,exist_ok=True)
        counter=case_dir/'counter'; counter.write_bytes(b'')
        shim=case_dir/'poetry'
        shim.write_text('#!'+sys.executable+'\nimport os,sys\nfrom pathlib import Path\nassert sys.argv[1:]=='+repr(args[1:])+'\np=Path('+repr(str(counter))+')\np.write_bytes(p.read_bytes()+b"x")\nos.write(1,'+repr(streams['stdout'])+')\nos.write(2,'+repr(streams['stderr'])+')\nraise SystemExit('+str(orig['exit'])+')\n')
        shim.chmod(0o755)
        argv[offset] = str(shim.resolve())
        assert Path(argv[offset]).name == 'poetry'
        assert package_routes.eligible(argv[offset:]) == package_routes.eligible(args), (orig['case'],'shim eligibility changed')
        # Persist intended argv, source streams, and replacement before execution.
        rec={'case':orig['case'],'original_argv':args,'rewritten_hook_command':updated,'native_route':native_route,'replay_argv':argv,'expected_exit':orig['exit'],'counter_before':0,'shim':str(shim.resolve()),'expected_streams':{n:{'native_sha256':sha(streams[n]),'native_base64':base64.b64encode(streams[n]).decode(),'filtered_sha256':sha(expected_packed_streams[n]),'filtered_base64':base64.b64encode(expected_packed_streams[n]).decode()} for n in ('stdout','stderr')}}
        (case_dir/'started.json').write_text(json.dumps(rec,indent=2)+'\n')
        proc=subprocess.run(argv,cwd=str(case_dir),capture_output=True,timeout=30)
        count=counter.read_bytes().count(b'x')
        case={'case':orig['case'],'routed':bool(updated),'native_route':native_route,'full_outer_argv_preserved':True,'shim_absolute':Path(argv[offset]).is_absolute(),'shim_basename_poetry':Path(argv[offset]).name=='poetry','original_package_eligible':package_routes.eligible(args),'replay_package_eligible':package_routes.eligible(argv[offset:]),'counter':count,'status_expected':orig['exit'],'status_actual':proc.returncode,'streams':{}}
        assert count == 1, (orig['case'],'shim invocation count',count)
        assert proc.returncode == orig['exit'], (orig['case'],'status',proc.returncode,orig['exit'])
        for name in ('stdout','stderr'):
            actual=getattr(proc,name); expected=streams[name]
            package_decoded=actual if native_route else package_routes.expand(actual)
            exact_decoded=actual if native_route else exact_routes.expand(actual)
            packed_expected=expected_packed_streams[name]
            package_compacted=package_routes.compact(expected)
            case['streams'][name]={'expected_native_sha256':sha(expected),'expected_filtered_sha256':sha(packed_expected),'package_compact_sha256':sha(package_compacted),'replay_sha256':sha(actual),'native_bytes':len(expected),'actual_bytes':len(actual),'expected_filtered_bytes':len(packed_expected),'equal_frozen_filtered':actual==packed_expected,'equal_package_compact':actual==package_compacted,'package_expand_equal':package_decoded==expected,'exact_expand_equal':exact_decoded==expected,'actual_base64':base64.b64encode(actual).decode()}
            assert actual == packed_expected, (orig['case'],name,'replay stream differs from independently stored filtered stream')
            assert actual == package_compacted,(orig['case'],name,'replay stream differs from package_routes.compact(native)')
            assert package_decoded == expected and exact_decoded == expected,(orig['case'],name,'independent expansion mismatch')
        case['verified']=True
        results['cases'].append(case)
    # Read-only boundary classification on representative command shapes.
    P='/tmp/rtk-poetry-audit-20261101/uv-tools/poetry/bin/poetry'; R='~/.agents/harness-skills/toolbox/python/.venv/bin/ruff'; T='~/.agents/harness-skills/toolbox/python/.venv/bin/pytest'
    probes={
      'poetry install':[P,'install'], 'poetry sync':[P,'sync'],
      'poetry run pytest verbose warnings selectors':[P,'run',T,'-v','-ra','-W','default','tests/test_demo.py'],
      'poetry run pytest unknown option':[P,'run',T,'--future-unknown-option'],
      'poetry run pytest machine junit':[P,'run',T,'--junitxml','report.xml'],
      'poetry run ruff concise':[P,'run',R,'check','--output-format','concise','src'],
      'poetry run ruff json':[P,'run',R,'check','--output-format','json','src'],
      'poetry run ruff fix':[P,'run',R,'check','--fix','src'],
      'poetry run ruff format':[P,'run',R,'format','src'],
      'poetry add':[P,'add','requests'], 'poetry publish':[P,'publish'],
      'poetry run arbitrary python':[P,'run','python','script.py']}
    for label,args in probes.items():
        command=shlex.join(args)
        result=hook.process({'hook_event_name':'PreToolUse','tool_name':'Bash','permission_mode':'default','tool_input':{'command':command}})
        updated=result.get('hookSpecificOutput',{}).get('updatedInput',{}).get('command')
        eligible=bool(updated)
        expected = label in {'poetry install','poetry sync','poetry run pytest verbose warnings selectors','poetry run ruff concise'}
        # Assert exact intended classification (conservative list).
        assert eligible == expected,(label,eligible,updated)
        if updated:
            rewritten=shlex.split(updated); assert rewritten[2:]==args,(label,rewritten,args)
        results['routing_probes'].append({'label':label,'argv':args,'eligible':eligible,'expected':expected,'hook_command':updated})
    # Exact codec safety probes; no external commands.
    raw_cases={
       'short':b'warning: short\n',
       'ansi':b'\x1b[31mRTK-PREFIX-v1 packages\x1b[0m\n',
       'binary':b'warning: first\n\xff\x00last',
       'no_final_newline':b'warning: incomplete',
       'literal_rtk_packages':b'RTK-PREFIX-v1 packages (expand @N: at line start; other lines unchanged)\n@raw: literal bytes follow\nRTK-PREFIX-v1 rust (expand @N: at line start; other lines unchanged)\n@0="literal"\n@0:it must survive\n',
       'literal_foreign_ctest':b'RTK-CTEST-v1\n@next literal\n',
       'nested_literal':b'RTK-PREFIX-v1 packages (expand @N: at line start; other lines unchanged)\n@raw: literal bytes follow\nRTK-PREFIX-v1 packages (expand @N: at line start; other lines unchanged)\n@raw: literal bytes follow\nRTK-PREFIX-v1 rust\nraw payload\n',
       'malformed_header':b'RTK-PREFIX-v1 packages\n@0="bad"\n@9:unknown\n',
       'repeated human':('error: same repeated diagnostic at /long/path/src/module.py:%02d\n'%i for i in range(1,24)),
    }
    for label,raw in raw_cases.items():
        if not isinstance(raw,bytes): raw=''.join(raw).encode()
        packed=package_routes.compact(raw)
        expanded_pkg=package_routes.expand(packed)
        expanded_exact=exact_routes.expand(packed)
        assert expanded_pkg==raw,(label,'package roundtrip')
        assert expanded_exact==raw,(label,'exact roundtrip')
        results['boundary_probes'].append({'label':label,'raw_bytes':len(raw),'packed_bytes':len(packed),'changed':packed!=raw,'raw_sha256':sha(raw),'packed_sha256':sha(packed),'package_expand_equal':expanded_pkg==raw,'exact_expand_equal':expanded_exact==raw,'raw_base64':base64.b64encode(raw).decode(),'packed_base64':base64.b64encode(packed).decode()})
    # Frozen actual Ruff JSON must remain byte-identical through compact and both expanders.
    orig=json.loads(ORIGINAL.read_text())
    original_cases={x['name']:x for x in orig['native_invocations']}
    jsonrow=original_cases.get('ruff-json')
    if jsonrow:
        raw=base64.b64decode(jsonrow['stdout']['base64']) if 'stdout' in jsonrow and isinstance(jsonrow['stdout'],dict) else None
        # schema check deferred to reporting if legacy field is different
        if raw is not None:
            packed=package_routes.compact(raw)
            assert packed==raw and package_routes.expand(packed)==raw and exact_routes.expand(packed)==raw
            results['boundary_probes'].append({'label':'original-ruff-json-machine-output','raw_bytes':len(raw),'packed_bytes':len(packed),'changed':packed!=raw,'raw_sha256':sha(raw),'package_expand_equal':True,'exact_expand_equal':True,'raw_base64':base64.b64encode(raw).decode(),'packed_base64':base64.b64encode(packed).decode()})
    out=OUT/'sol-replay-and-boundaries-corrected.json'; out.write_text(json.dumps(results,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({'replayed_cases':len(results['cases']),'all_verified':all(c.get('verified') for c in results['cases']),'routing_probes':len(results['routing_probes']),'boundary_probes':len(results['boundary_probes']),'evidence':str(out),'sha256':sha(out.read_bytes())},indent=2))
if __name__=='__main__': main()
