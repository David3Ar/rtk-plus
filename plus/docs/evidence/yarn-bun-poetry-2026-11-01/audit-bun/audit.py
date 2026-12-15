#!/usr/bin/env python3
"""One-pass, offline Bun RTK audit. Native stdout/stderr/status are persisted after each command."""
from pathlib import Path
import base64
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import time

AUDIT=Path(__file__).resolve().parent
ROOT=AUDIT/'fixture'
BUN=AUDIT/'bin/bun'
SCRIPTS=Path('~/.codex/skills/rtk/scripts')
JSON= AUDIT/'audit.json'
NODE_BIN=Path('~/.agents/harness-skills/toolbox/node/node_modules/.bin')
ENV={**os.environ,'PATH':str(AUDIT/'bin')+os.pathsep+str(NODE_BIN)+os.pathsep+os.environ.get('PATH',''),
     'BUN_INSTALL':str(AUDIT/'bun-home'),'BUN_CONFIG_NO_CLEAR_TERMINAL':'1','DO_NOT_TRACK':'1',
     'NO_COLOR':'1','CI':'1','BUN_AUDIT_ENV':'BUN_ENV_MARKER_20261101'}
ENV.pop('FORCE_COLOR',None)
DATA={'audit':'RTK Bun first audit','date':'2026-11-01','binary':str(BUN),
      'binary_sha256':hashlib.sha256(BUN.read_bytes()).hexdigest(),
      'scope':'Only synthetic local projects under this directory. Install commands are offline and use local paths. Each native command is executed once; streams/status are flushed to audit.json immediately.',
      'native_commands':[],'replays':[],'route_probes':[],'codec_probes':[],
      'tool_versions':{},'notes':[]}

def enc(value): return base64.b64encode(value).decode('ascii')
def persist(): JSON.write_text(json.dumps(DATA,indent=2,ensure_ascii=False)+'\n')
def run_native(name,argv,cwd,env=None,expected=None,artifact_paths=()):
    started=time.monotonic()
    try:
        p=subprocess.run([str(x) for x in argv],cwd=cwd,env=env or ENV,capture_output=True,timeout=90)
        status=p.returncode; stdout=p.stdout; stderr=p.stderr; timed_out=False
    except subprocess.TimeoutExpired as e:
        status=None; timed_out=True
        stdout=e.stdout or b''; stderr=e.stderr or b''
    record={'name':name,'argv':list(map(str,argv)),'cwd':str(cwd),'status':status,
            'expected_status':expected,'status_matches_expectation':expected is None or status==expected,
            'timed_out':timed_out,'duration_seconds':round(time.monotonic()-started,3),
            'stdout_b64':enc(stdout),'stdout_bytes':len(stdout),'stderr_b64':enc(stderr),'stderr_bytes':len(stderr)}
    if artifact_paths:
        record['artifacts']={}
        for path in artifact_paths:
            path=Path(path)
            record['artifacts'][str(path)]={'exists':path.exists(),'bytes_b64':enc(path.read_bytes()) if path.is_file() else None,
                                            'length':path.stat().st_size if path.is_file() else None}
    DATA['native_commands'].append(record)
    persist()  # Persist immediately before any next command.
    return record

def write(path, text):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(text)

def pkg(name,version='1.0.0',**kwargs):
    return json.dumps({'name':name,'version':version,'private':True,**kwargs},indent=2)+'\n'

def make_script(name, label):
    return f'''import fs from "node:fs";
const counter=process.env.BUN_AUDIT_COUNTER;
if (counter) fs.appendFileSync(counter, "{label}\\n");
const count=counter && fs.existsSync(counter) ? fs.readFileSync(counter,"utf8").trim().split("\\n").length : 0;
console.log("{label}_SUCCESS_MARKER", JSON.stringify({{cwd:process.cwd(),args:process.argv.slice(2),env:process.env.BUN_AUDIT_ENV,counter:count}}));
console.error("{label}_WARNING_MARKER preserve this stderr diagnostic");
if (process.env.BUN_AUDIT_FAIL === "1") {{ console.log("{label}_CHILD_FAILURE_STDOUT"); console.error("{label}_CHILD_FAILURE_STDERR"); process.exit(23); }}
'''

def setup():
    if ROOT.exists(): shutil.rmtree(ROOT)
    for owned in ['local-lifecycle-package','install-untrusted','install-trusted','install-missing','install-untrusted-counter-fixed']:
        candidate=ROOT.parent/owned
        if candidate.exists(): shutil.rmtree(candidate)
    for owned in ['oneshot-shims','frozen','bun-cache','frozen-replay']:
        candidate=AUDIT/owned
        if candidate.exists(): shutil.rmtree(candidate)
    for candidate in AUDIT.glob('counter-*.txt'):
        candidate.unlink()
    for candidate in [AUDIT/'trusted-postinstall.count', AUDIT/'untrusted-postinstall.count']:
        if candidate.exists(): candidate.unlink()
    ROOT.mkdir(parents=True)
    write(ROOT/'package.json',pkg('rtk-bun-audit',scripts={
        'build':'bun scripts/build.js','test':'bun scripts/test.js','lint':'bun scripts/lint.js','typecheck':'bun scripts/typecheck.js'}))
    for name in ['build','test','lint','typecheck']:
        write(ROOT/f'scripts/{name}.js',make_script(name.upper(),'BUN_'+name.upper()))
    write(ROOT/'test/bun.test.ts', '''import { test, expect } from "bun:test";
import fs from "node:fs";
const counter=process.env.BUN_AUDIT_COUNTER;
if (counter) fs.appendFileSync(counter,"bun-test-file-loaded\\n");
test("bun_pass_identity_001",()=>{console.log("BUN_TEST_CUSTOM_STDOUT_MARKER /tmp/rtk-bun-audit-20261101/fixture/test/bun.test.ts"); console.error("BUN_TEST_CUSTOM_STDERR_MARKER /tmp/rtk-bun-audit-20261101/fixture/test/bun.test.ts"); expect(1+1).toBe(2);});
test.skip("bun_skip_identity_reason_fixture",()=>{throw new Error("skipped test must not run");});
test("bun_failure_identity_002",()=>{if(process.env.BUN_AUDIT_FAIL==="1") expect("actual").toBe("BUN_EXPECTED_FAILURE_MARKER"); else expect(true).toBe(true);});
''')
    write(ROOT/'src/clean.ts','export const bunTyped: string = "ok";\n')
    write(ROOT/'src/type_error.ts','export const bunTyped: string = 42;\n')
    dep=ROOT.parent/'local-lifecycle-package'
    if dep.exists(): shutil.rmtree(dep)
    dep.mkdir()
    write(dep/'package.json',pkg('rtk-bun-local-lifecycle',scripts={'postinstall':'bun postinstall.js'}))
    write(dep/'postinstall.js', '''import fs from "node:fs";
const p=process.env.BUN_AUDIT_COUNTER;
if(p) fs.appendFileSync(p,"postinstall\\n");
console.log("BUN_DEP_POSTINSTALL_STDOUT_MARKER");
console.error("BUN_DEP_POSTINSTALL_WARNING_MARKER preserve lifecycle diagnostic");
''')
    for flavor,trusted in [('untrusted',False),('trusted',True)]:
        d=ROOT.parent/('install-'+flavor); d.mkdir()
        config={'dependencies':{'rtk-bun-local-lifecycle':'file:../local-lifecycle-package'}}
        if trusted: config['trustedDependencies']=['rtk-bun-local-lifecycle']
        write(d/'package.json',pkg('rtk-bun-install-'+flavor,**config))
    d=ROOT.parent/'install-untrusted-counter-fixed'; d.mkdir()
    write(d/'package.json',pkg('rtk-bun-untrusted-counter',
          dependencies={'rtk-bun-local-lifecycle':'file:../local-lifecycle-package'}))
    bad=ROOT.parent/'install-missing'; bad.mkdir()
    write(bad/'package.json',pkg('rtk-bun-install-missing',dependencies={'rtk-bun-missing':'file:../missing-local-package'}))

def main():
    setup()
    persist()
    # Capture versions/help as bounded, read-only native commands. Each command only once.
    for key,args in [('version',[BUN,'--version']),('revision',[BUN,'--revision'])]:
        rec=run_native('bun_'+key,args,AUDIT,expected=0)
        DATA['tool_versions'][key]={'status':rec['status'],'stdout_b64':rec['stdout_b64'],'stderr_b64':rec['stderr_b64']}
        persist()
    # Probe all manager operations once. Every install is offline and resolves only local files.
    commands=[]
    commands.append(('install_untrusted_lifecycle',[BUN,'install','--offline','--no-progress','--cache-dir',AUDIT/'bun-cache'],ROOT.parent/'install-untrusted',{**ENV,'BUN_AUDIT_COUNTER':str(AUDIT/'untrusted-postinstall.count')},0,()))
    trusted_env={**ENV,'BUN_AUDIT_COUNTER':str(AUDIT/'trusted-postinstall.count')}
    commands.append(('install_trusted_lifecycle',[BUN,'install','--offline','--no-progress','--cache-dir',AUDIT/'bun-cache'],ROOT.parent/'install-trusted',trusted_env,0,()))
    untrusted_counter_env={**ENV,'BUN_AUDIT_COUNTER':str(AUDIT/'untrusted-postinstall.count')}
    commands.append(('install_untrusted_lifecycle_with_counter_fixed_path',[BUN,'install','--offline','--no-progress','--cache-dir',AUDIT/'bun-cache'],ROOT.parent/'install-untrusted-counter-fixed',untrusted_counter_env,0,()))
    commands.append(('install_missing_local_package',[BUN,'install','--offline','--no-progress','--cache-dir',AUDIT/'bun-cache'],ROOT.parent/'install-missing',ENV,1,()))
    for script in ['build','test','lint','typecheck']:
        counter=AUDIT/f'counter-{script}.txt'
        env={**ENV,'BUN_AUDIT_COUNTER':str(counter)}
        commands.append((f'run_{script}_success',[BUN,'run',script,'OUTER_ARG_ONE','OUTER_ARG_TWO'],ROOT,env,0,()))
    fail_counter=AUDIT/'counter-build-fail.txt'
    commands.append(('run_build_child_failure',[BUN,'run','build','OUTER_ARG_FAIL'],ROOT,
                     {**ENV,'BUN_AUDIT_COUNTER':str(fail_counter),'BUN_AUDIT_FAIL':'1'},23,()))
    for name,args,cwd,env,expected,artifacts in commands:
        rec=run_native(name,args,cwd,env,expected,artifacts)
        counter=env.get('BUN_AUDIT_COUNTER')
        if counter:
            path=Path(counter)
            DATA['native_commands'][-1]['counter']={'path':str(path),'exists':path.exists(),'contents':path.read_text() if path.exists() else None}
            persist()
    # Bun test pass/failure/structured reporter. Frozen stdout/stderr/status after every one-shot run.
    test_counter=AUDIT/'counter-bun-test-pass.txt'
    run_native('bun_test_pass_skip_custom_io',[BUN,'test','--timeout=5000','./test/bun.test.ts'],ROOT,
               {**ENV,'BUN_AUDIT_COUNTER':str(test_counter)},0)
    if test_counter.exists():
        DATA['native_commands'][-1]['counter']={'path':str(test_counter),'contents':test_counter.read_text()}; persist()
    fail_test_counter=AUDIT/'counter-bun-test-fail.txt'
    run_native('bun_test_child_failure',[BUN,'test','--timeout=5000','./test/bun.test.ts'],ROOT,
               {**ENV,'BUN_AUDIT_COUNTER':str(fail_test_counter),'BUN_AUDIT_FAIL':'1'},1)
    if fail_test_counter.exists():
        DATA['native_commands'][-1]['counter']={'path':str(fail_test_counter),'contents':fail_test_counter.read_text()}; persist()
    junit=ROOT/'bun-report.xml'
    run_native('bun_test_junit_structured',[BUN,'test','--reporter=junit',f'--reporter-outfile={junit}','./test/bun.test.ts'],ROOT,
               {**ENV,'BUN_AUDIT_COUNTER':str(AUDIT/'counter-bun-test-junit.txt')},0,[junit])
    dots_counter=AUDIT/'counter-bun-test-dots.txt'
    run_native('bun_test_dots_reporter',[BUN,'test','--reporter=dots','./test/bun.test.ts'],ROOT,
               {**ENV,'BUN_AUDIT_COUNTER':str(dots_counter)},0)
    run_native('bun_test_json_reporter_probe',[BUN,'test','--reporter=json','./test/bun.test.ts'],ROOT,
               {**ENV,'BUN_AUDIT_COUNTER':str(AUDIT/'counter-bun-test-json.txt')},1)
    # Real Bun typecheck success/failure, outside package script wrapper.
    run_native('bun_check_success',[BUN,'--check','src/clean.ts'],ROOT,ENV,0)
    run_native('bun_check_type_error',[BUN,'--check','src/type_error.ts'],ROOT,ENV,1)
    # Route boundary probes: do not launch watch or server commands.
    sys.path.insert(0,str(SCRIPTS))
    import hook,package_routes
    probes={
      'bun install':[str(BUN),'install'],
      'bun run build':[str(BUN),'run','build'],
      'bun run test':[str(BUN),'run','test'],
      'bun run lint':[str(BUN),'run','lint'],
      'bun run typecheck':[str(BUN),'run','typecheck'],
      'bun test':[str(BUN),'test'],
      'bun test junit':[str(BUN),'test','--reporter=junit','--reporter-outfile=out.xml'],
      'bun test dots':[str(BUN),'test','--reporter=dots'],
      'bun test json':[str(BUN),'test','--reporter=json'],
      'bun test watch':[str(BUN),'test','--watch'],
      'bun run watch':[str(BUN),'--watch','run','build'],
      'bun run watch suffix':[str(BUN),'run','build','--watch'],
      'bun serve':[str(BUN),'run','server.ts'],
    }
    for name,args in probes.items():
        command=shlex.join(args)
        DATA['route_probes'].append({'name':name,'argv':args,'package_routes_eligible':package_routes.eligible(args),
                                     'hook_eligible':hook.eligible(command),'hook_command':command})
    # Frozen-stream codec opportunity: apply the current package candidate compressor only to captured bytes.
    import package_routes, prefix_output, js_routes
    token_python=Path('/tmp/rtk-token-measure-venv/bin/python')
    tokenizer_available=False
    if token_python.is_file():
        test=subprocess.run([str(token_python),'-c','import tiktoken; print(tiktoken.get_encoding("o200k_base").name)'],capture_output=True,text=True,timeout=20)
        tokenizer_available=test.returncode==0
    for rec in DATA['native_commands']:
        rawout=base64.b64decode(rec['stdout_b64']); rawerr=base64.b64decode(rec['stderr_b64'])
        candidate_out=package_routes.compact(rawout); candidate_err=package_routes.compact(rawerr)
        item={'name':rec['name'],'raw_stdout_b64':rec['stdout_b64'],'raw_stderr_b64':rec['stderr_b64'],
              'candidate_stdout_b64':enc(candidate_out),'candidate_stderr_b64':enc(candidate_err),
              'stdout_lossless':package_routes.expand(candidate_out)==rawout,
              'stderr_lossless':package_routes.expand(candidate_err)==rawerr,
              'raw_bytes':len(rawout)+len(rawerr),'candidate_bytes':len(candidate_out)+len(candidate_err)}
        if tokenizer_available:
            code='import json,sys,tiktoken; e=tiktoken.get_encoding("o200k_base"); d=json.load(sys.stdin); print(json.dumps({"raw_stdout":len(e.encode(d["a"])),"raw_stderr":len(e.encode(d["b"])),"candidate_stdout":len(e.encode(d["c"])),"candidate_stderr":len(e.encode(d["d"]))}))'
            tokens=subprocess.run([str(token_python),'-c',code],input=json.dumps({'a':rawout.decode('utf-8','replace'),'b':rawerr.decode('utf-8','replace'),'c':candidate_out.decode('utf-8','replace'),'d':candidate_err.decode('utf-8','replace')}),capture_output=True,text=True,timeout=30)
            if tokens.returncode==0: item['o200k_base_tokens']=json.loads(tokens.stdout)
        DATA['codec_probes'].append(item)
    # Full hook-command argv replay: simulate only the future route, substituting the absolute Bun path
    # with a one-shot absolute shim. The shim writes frozen streams and increments one explicit counter.
    adapter=SCRIPTS/'exact_routes.py'
    selected=['run_build_success','run_test_success','run_build_child_failure','bun_test_pass_skip_custom_io',
              'bun_test_child_failure','bun_test_junit_structured','bun_test_json_reporter_probe',
              'bun_check_type_error','install_missing_local_package']
    for name in selected:
        rec=next(r for r in DATA['native_commands'] if r['name']==name)
        frozen_dir=AUDIT/'frozen'; frozen_dir.mkdir(exist_ok=True)
        out_path=frozen_dir/(name+'.stdout'); err_path=frozen_dir/(name+'.stderr')
        out_path.write_bytes(base64.b64decode(rec['stdout_b64'])); err_path.write_bytes(base64.b64decode(rec['stderr_b64']))
        shim=AUDIT/'oneshot-shims'/name/'bun'; shim.parent.mkdir(parents=True,exist_ok=True)
        count_path=shim.parent/'count.txt'
        shim.write_text("\n".join([
            f"#!{sys.executable}", "from pathlib import Path", "import os,sys",
            'p=Path(os.environ["RTK_BUN_SHIM_COUNTER"]); p.write_text((p.read_text() if p.exists() else "")+"x")',
            'sys.stdout.buffer.write(Path(os.environ["RTK_BUN_SHIM_OUT"]).read_bytes())',
            'sys.stderr.buffer.write(Path(os.environ["RTK_BUN_SHIM_ERR"]).read_bytes())',
            'sys.exit(int(os.environ["RTK_BUN_SHIM_STATUS"]))', ""
        ]))
        shim.chmod(0o755)
        original_argv=rec['argv']
        # Full candidate hook argv with exact absolute adapter and Bun executable.
        hook_argv=[sys.executable,str(adapter),*original_argv]
        replay_argv=hook_argv.copy(); replay_argv[2]=str(shim.resolve())
        replay_env={**ENV,'RTK_BUN_SHIM_COUNTER':str(count_path),'RTK_BUN_SHIM_OUT':str(out_path),
                    'RTK_BUN_SHIM_ERR':str(err_path),'RTK_BUN_SHIM_STATUS':str(rec['status'])}
        p=subprocess.run(replay_argv,cwd=rec['cwd'],env=replay_env,capture_output=True,timeout=60)
        replay={'name':name,'original_full_hook_argv':hook_argv,'replay_full_argv':replay_argv,
                'absolute_executable_replaced':Path(replay_argv[2]).is_absolute() and replay_argv[2]==str(shim.resolve()),
                'status':p.returncode,'native_status':rec['status'],'stdout_b64':enc(p.stdout),'stderr_b64':enc(p.stderr),
                'stdout_equal':p.stdout==base64.b64decode(rec['stdout_b64']),
                'stderr_equal':p.stderr==base64.b64decode(rec['stderr_b64']),
                'counter_contents':count_path.read_text() if count_path.exists() else None,
                'exactly_one_shim_execution':count_path.exists() and count_path.read_text()=='x'}
        DATA['replays'].append(replay); persist()
    DATA['notes'].append('No Bun filter was evaluated as active: current package_routes/hook rejects Bun commands. codec_probes are frozen-output comparisons against existing codecs only.')
    DATA['summary']={'native_command_count':len(DATA['native_commands']),
                     'status_expectations_met':all(r['status_matches_expectation'] for r in DATA['native_commands']),
                     'replay_count':len(DATA['replays']),
                     'all_replays_exact':all(r['stdout_equal'] and r['stderr_equal'] and r['status']==r['native_status'] and r['exactly_one_shim_execution'] and r['absolute_executable_replaced'] for r in DATA['replays']),
                     'all_candidate_codec_roundtrips':all(r['stdout_lossless'] and r['stderr_lossless'] for r in DATA['codec_probes']),
                     'o200k_base_tokenizer_available':tokenizer_available}
    persist()
    print(json.dumps(DATA['summary'],indent=2))

if __name__=='__main__': main()
