import base64,json,os,pathlib,shlex,subprocess,sys,hashlib
ROOT=pathlib.Path('/tmp/rtk-luna-packages-verify'); SRC=pathlib.Path('~/.codex/skills/rtk/scripts')
sys.path.insert(0,str(SRC)); import hook,exact_routes
source=pathlib.Path('/tmp/rtk-sol-packages-next/results.json'); sol=json.loads(source.read_text())
out={'method':'Replayed Sol frozen synthetic streams (no package command re-executed) through current hook rewrite and exact adapter; absolute executable replaced with a counting shim after asserting rewritten argv. Native and filtered streams/statuses independently checked.','source':str(source),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'cases':[]}
for i,c in enumerate(sol['cases']):
 original=list(c['command']); textstreams=c.get('streams',{}); native={s:textstreams[s].get('native','').encode() for s in ('stdout','stderr')}; frozen_filtered={s:textstreams[s].get('filtered','').encode() for s in ('stdout','stderr')}; status=int(c['exit'])
 name='case_'+str(i)+'_'+pathlib.Path(original[0]).name
 inv=ROOT/(name+'.argv.json'); payload_path=ROOT/(name+'.json')
 payload_path.write_text(json.dumps({'stdout':base64.b64encode(native['stdout']).decode(),'stderr':base64.b64encode(native['stderr']).decode(),'status':status}))
 executable_name=pathlib.Path(original[0]).name; shim=ROOT/'shim-sol'/executable_name; shim.parent.mkdir(exist_ok=True)
 shim.write_text('#!/usr/bin/python3\nimport json,os,sys,pathlib\n'
  f'pathlib.Path({str(inv)!r}).write_text(json.dumps(sys.argv[1:]))\n'
  f'p=json.loads(pathlib.Path({str(payload_path)!r}).read_text())\n'
  'import base64\n'
  'os.write(1,base64.b64decode(p["stdout"]))\n'
  'os.write(2,base64.b64decode(p["stderr"]))\n'
  'sys.exit(p["status"])\n')
 shim.chmod(0o755)
 command=shlex.join(original)
 hp={'hook_event_name':'PreToolUse','tool_name':'Bash','permission_mode':'default','tool_input':{'command':command}}
 transformed=hook.process(hp)
 should_route=bool(transformed)
 if should_route:
  rewritten=shlex.split(transformed['hookSpecificOutput']['updatedInput']['command'])
  assert rewritten[2:]==original, (i,rewritten[2:],original)
  rewritten[2]=str(shim)
  # Replacing only executable preserves every command argument and targets the controlled frozen-output stub.
  runargv=rewritten
 else:
  runargv=[str(shim),*original[1:]]
 cwd=pathlib.Path(c.get('cwd','/tmp'))
 if not cwd.is_dir(): cwd=ROOT
 result=subprocess.run(runargv,cwd=cwd,capture_output=True,env={**os.environ,'RTK_DISABLED':'1','NO_COLOR':'1'},timeout=60)
 argv_logged=json.loads(inv.read_text()) if inv.exists() else None
 filtered={'stdout':result.stdout,'stderr':result.stderr}
 reconstructed={s:exact_routes.expand(filtered[s]) for s in ('stdout','stderr')}
 row={'index':i,'command':original,'route_rewritten':should_route,'recorded_native_route':bool(c.get('native_route')),'status':status,'replay_status':result.returncode,'outer_args_exact':argv_logged==original[1:],'stub_count':1 if inv.exists() else 0,'exact_stdout':reconstructed['stdout']==native['stdout'],'exact_stderr':reconstructed['stderr']==native['stderr'],'filtered_equals_sol_stdout':filtered['stdout']==frozen_filtered['stdout'],'filtered_equals_sol_stderr':filtered['stderr']==frozen_filtered['stderr'],'native_sha256':{s:hashlib.sha256(native[s]).hexdigest() for s in ('stdout','stderr')},'frozen_filtered_sha256':{s:hashlib.sha256(frozen_filtered[s]).hexdigest() for s in ('stdout','stderr')},'replayed_sha256':{s:hashlib.sha256(filtered[s]).hexdigest() for s in ('stdout','stderr')}}
 out['cases'].append(row)
 print(json.dumps({'case':i,'route':should_route,'status':status,'exact':row['exact_stdout'] and row['exact_stderr'],'argv':row['outer_args_exact'],'filtered_same':row['filtered_equals_sol_stdout'] and row['filtered_equals_sol_stderr']}),flush=True)
out['failures']=[c for c in out['cases'] if not all(c[k] for k in ['exact_stdout','exact_stderr','outer_args_exact']) or c['status']!=c['replay_status'] or c['stub_count']!=1]
(ROOT/'sol-replay.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
print('WROTE',ROOT/'sol-replay.json','FAILURES',len(out['failures']))
