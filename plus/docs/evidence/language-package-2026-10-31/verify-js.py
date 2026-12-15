#!/usr/bin/env python3
"""Independent bounded JS/TS/Deno RTK verification; all generated files stay in this directory."""
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import sys
import time

SKILL = Path('~/.codex/skills')
SCRIPT_DIR = SKILL / 'rtk/scripts'
ADAPTER = SCRIPT_DIR / 'exact_routes.py'
OUT = Path(__file__).with_name('results.json')
ROOT = Path(__file__).with_name('fixture')
NODE_BIN = Path('~/.agents/harness-skills/toolbox/node/node_modules/.bin')
BASE_ENV = os.environ.copy()
BASE_ENV.update({'PATH': str(NODE_BIN) + os.pathsep + BASE_ENV.get('PATH',''),
                 'NO_COLOR':'1','CI':'1','DENO_NO_UPDATE_CHECK':'1','VITEST_MAX_THREADS':'2'})
BASE_ENV.pop('FORCE_COLOR',None)

def call(name, argv, cwd=None, env=None, timeout=45, role='raw'):
    t=time.monotonic()
    p=subprocess.run([str(a) for a in argv],cwd=cwd,env=env,text=False,capture_output=True,timeout=timeout)
    return {'name':name,'role':role,'argv':[str(a) for a in argv],'cwd':str(cwd) if cwd else None,
            'status':p.returncode,'stdout':p.stdout,'stderr':p.stderr,'duration_seconds':round(time.monotonic()-t,3)}

def write(p,s):
    p.parent.mkdir(parents=True,exist_ok=True); p.write_text(s)

def setup():
    if ROOT.exists(): shutil.rmtree(ROOT)
    ROOT.mkdir(parents=True)
    for tool in ['tsc','vitest']:
        src=NODE_BIN/tool
        if src.exists(): (ROOT/'node_modules/.bin').mkdir(parents=True,exist_ok=True); (ROOT/'node_modules/.bin'/tool).symlink_to(src)
    (ROOT/'node_modules/vitest').symlink_to(NODE_BIN.parent/'vitest')
    write(ROOT/'package.json',json.dumps({'name':'rtk-luna-independent','private':True,'scripts':{}},indent=2)+'\n')
    write(ROOT/'tsconfig.json',json.dumps({'compilerOptions':{'strict':True,'noEmit':True,'target':'ES2022','module':'ESNext','skipLibCheck':True},'include':['src/**/*.ts']},indent=2)+'\n')
    long=ROOT/'src/long_repeated_type_diagnostic_directory_name_for_roundtrip/repeated_diagnostics.ts'
    lines=['export {};']
    for i in range(36): lines += [f'const value_{i}: string = {i};']
    write(long,'\n'.join(lines)+'\n')
    write(ROOT/'src/clean.ts','export const valid: string = "ok";\n')
    write(ROOT/'vitest.config.mjs',"export default {test:{reporters:['verbose'],include:['test/**/*.test.js'],testTimeout:3000}};\n")
    write(ROOT/'test/deep/long_nested_vitest_results_directory/independent.test.js', '''import { test, expect } from 'vitest';
const pathMarker = '/private/tmp/rtk-luna-js-verify/fixture/test/deep/long_nested_vitest_results_directory/independent.test.js';
for (let i=0; i<18; i++) test(`independent_identity_${String(i).padStart(2,'0')}`, () => { if (i===0) { console.log(`VITEST_CUSTOM_STDOUT_MARKER ${pathMarker}`); console.error(`VITEST_CUSTOM_STDERR_MARKER ${pathMarker}`); } expect(i).toBe(i); });
test.skip('independent_skip_identity with reason in title', () => {});
test('independent_failure_identity', () => { if (process.env.RTK_INDEPENDENT_FAIL==='1') expect('actual').toBe('EXPECTED_FAILURE_MARKER'); else expect(true).toBe(true); });
''')
    write(ROOT/'deno_clean.ts','export const valid: string = "ok";\n')
    write(ROOT/'deno_bad.ts','\n'.join(['const number_'+str(i)+': string = '+str(i)+';' for i in range(30)])+'\n')
    write(ROOT/'deno_tests.ts', '''Deno.test('deno_independent_pass_identity', () => { console.log('DENO_CUSTOM_STDOUT_MARKER /private/tmp/rtk-luna-js-verify/fixture/deno_tests.ts'); console.error('DENO_CUSTOM_STDERR_MARKER /private/tmp/rtk-luna-js-verify/fixture/deno_tests.ts'); });
Deno.test({name:'deno_independent_ignored_identity', ignore:true, fn:()=>{throw new Error('must not execute ignored case')}});
Deno.test('deno_independent_failure_identity', () => { if (Deno.env.get('RTK_INDEPENDENT_FAIL')==='1') throw new Error('DENO_ASSERT_FAILURE_MARKER'); });
''')

def main():
    setup()
    tools={}
    for tool in ['tsc','vitest','deno','node']:
        tools[tool]=shutil.which(tool) if tool not in ['tsc','vitest'] else str(NODE_BIN/tool)
    versions=[]
    for tool, flag in [('tsc','--version'),('vitest','--version'),('deno','--version')]:
        versions.append(call('version:'+tool,[tools[tool],flag],ROOT,BASE_ENV,role='version'))
    # sys.path module imports exercise candidate matcher and codec directly, independent from authors' runner.
    sys.path.insert(0,str(SCRIPT_DIR))
    import js_routes, prefix_output, exact_routes, hook
    cases=[]
    commands=[
      ('tsc-success',[tools['tsc'],'--ignoreConfig','--noEmit','--pretty','false',str(ROOT/'src/clean.ts')],None),
      ('tsc-many-type-errors',[tools['tsc'],'--ignoreConfig','--noEmit','--pretty','false',str(ROOT/'src/long_repeated_type_diagnostic_directory_name_for_roundtrip/repeated_diagnostics.ts')],None),
      ('vitest-pass-skip-custom-console',[tools['vitest'],'run','--config',str(ROOT/'vitest.config.mjs')],None),
      ('vitest-fail-custom-console',[tools['vitest'],'run','--config',str(ROOT/'vitest.config.mjs')],{**BASE_ENV,'RTK_INDEPENDENT_FAIL':'1'}),
      ('deno-check-success',[tools['deno'],'check',str(ROOT/'deno_clean.ts')],None),
      ('deno-check-many-errors',[tools['deno'],'check',str(ROOT/'deno_bad.ts')],None),
      ('deno-test-pass-ignore-custom-console',[tools['deno'],'test','--allow-env=RTK_INDEPENDENT_FAIL',str(ROOT/'deno_tests.ts')],None),
      ('deno-test-fail-ignore-custom-console',[tools['deno'],'test','--allow-env=RTK_INDEPENDENT_FAIL',str(ROOT/'deno_tests.ts')],{**BASE_ENV,'RTK_INDEPENDENT_FAIL':'1'}),
    ]
    for name,cmd,env in commands:
        env=env or BASE_ENV
        native=call(name,cmd,ROOT,env,role='native')
        route_args=cmd
        eligible=js_routes.eligible(route_args)
        # Replay the one captured native invocation through exact_routes. The shim emits frozen
        # stdout/stderr/status so timings/randomized reporter values cannot invalidate equality.
        frozen=Path(__file__).with_name('frozen'); frozen.mkdir(exist_ok=True)
        out_file=frozen/(name+'.stdout'); err_file=frozen/(name+'.stderr')
        out_file.write_bytes(native['stdout']); err_file.write_bytes(native['stderr'])
        replay_bin=Path(__file__).with_name('replay-bin'); replay_bin.mkdir(exist_ok=True)
        shim=replay_bin/Path(cmd[0]).name
        shim.write_text('#!/usr/bin/python3\nimport os,sys\nsys.stdout.buffer.write(open(os.environ["RTK_REPLAY_OUT"],"rb").read())\nsys.stderr.buffer.write(open(os.environ["RTK_REPLAY_ERR"],"rb").read())\nsys.exit(int(os.environ["RTK_REPLAY_STATUS"]))\n')
        shim.chmod(0o755)
        replay_env={**env,'PATH':str(replay_bin)+os.pathsep+env['PATH'],'RTK_REPLAY_OUT':str(out_file),'RTK_REPLAY_ERR':str(err_file),'RTK_REPLAY_STATUS':str(native['status'])}
        replay_cmd=[Path(cmd[0]).name,*cmd[1:]]
        transformed=subprocess.run([sys.executable,str(ADAPTER),*replay_cmd],cwd=ROOT,env=replay_env,capture_output=True,timeout=60)
        filtered={'name':name,'role':'filtered-adapter-frozen-replay','argv':list(map(str,replay_cmd)),'cwd':str(ROOT),'status':transformed.returncode,'stdout':transformed.stdout,'stderr':transformed.stderr}
        expanded_stdout=exact_routes.expand(filtered['stdout'])
        expanded_stderr=exact_routes.expand(filtered['stderr'])
        cases.append({'name':name,'eligible':eligible,'native':native,'filtered':filtered,
                      'roundtrip':{'stdout_equal':expanded_stdout==native['stdout'],'stderr_equal':expanded_stderr==native['stderr'],
                                   'status_equal':filtered['status']==native['status'],
                                   'expanded_stdout':expanded_stdout,'expanded_stderr':expanded_stderr}})
    # Scope boundaries: these are routing checks only; don't launch watch/server commands.
    boundaries={}
    boundary_args={
      'vitest_explicit_json':[tools['vitest'],'run','--reporter=json',str(ROOT/'test')],
      'vitest_explicit_verbose_reporter':[tools['vitest'],'run','--reporter=verbose',str(ROOT/'test')],
      'vitest_watch':[tools['vitest'],'--watch'],
      'deno_test_watch':[tools['deno'],'test','--watch'],
      'deno_run_watch':[tools['deno'],'run','--watch',str(ROOT/'deno_tests.ts')],
      'tsc_watch':[tools['tsc'],'--watch',str(ROOT/'src/clean.ts')],
      'deno_task_dev':[tools['deno'],'task','dev'],
    }
    for k,args in boundary_args.items(): boundaries[k]={'js_route_eligible':js_routes.eligible(args),'hook_eligible':hook.eligible(' '.join(map(str,args)))}
    # Codec fuzz corpus: arbitrary bytes; this-kind/other-kind valid dictionary; malformed dictionaries; nested protected envelope.
    pattern=js_routes.PATTERNS['typescript']; kind='typescript'
    native_forms={
      'unknown_binary':b'\xff\x00 arbitrary native data\n',
      'literal_same_kind_header':b'RTK-PREFIX-v1 typescript (expand @N: at line start; other lines unchanged)\n@0="literal path"\n@0:literal diagnostic text\n',
      'literal_other_kind_header':b'RTK-PREFIX-v1 deno (expand @N: at line start; other lines unchanged)\n@0="literal path"\n@0:literal diagnostic text\n',
      'malformed_dictionary_looking':b'RTK-PREFIX-v1 typescript (expand @N: at line start; other lines unchanged)\n@3="broken\n@5:bad\n',
      'unknown_magic_kind':b'RTK-PREFIX-v1 unknownkind\n@0=literal\n@0:value\n',
      'ctest_magic':b'RTK-CTEST-v1\nStart 1: literal\n',
    }
    codec={}
    for name,raw in native_forms.items():
        packed=prefix_output.compact(raw,kind,pattern)
        expanded=prefix_output.expand(packed,kind)
        one_layer=(packed.startswith(prefix_output.header(kind).encode()+prefix_output.LITERAL) and expanded==raw)
        codec[name]={'raw':raw,'packed':packed,'expanded':expanded,'roundtrip':expanded==raw,'literal_visible_one_layer':one_layer}
    encoded=prefix_output.compact(b'RTK-PREFIX-v1 typescript (expand @N: at line start; other lines unchanged)\n@0="native"\n@0:payload\n','deno',js_routes.PATTERNS['deno'])
    nested=prefix_output.compact(encoded,'vitest',js_routes.PATTERNS['vitest'])
    codec['nested_literal_envelope']={'inner':encoded,'outer':nested,'expand_once':prefix_output.expand(nested,'vitest'),'roundtrip_once':prefix_output.expand(nested,'vitest')==encoded,'literal_layer_visible':nested.startswith(prefix_output.header('vitest').encode()+prefix_output.LITERAL),'expand_twice':prefix_output.expand(prefix_output.expand(nested,'vitest'),'deno')}
    adapter_expand={}; protected_roundtrips={}
    for name,raw in native_forms.items():
        try:
            value=exact_routes.expand(raw)
            adapter_expand[name]={'returned_same_bytes':value==raw,'returned':value}
        except Exception as exc:
            adapter_expand[name]={'raised':type(exc).__name__,'message':str(exc)}
        packed=prefix_output.compact(raw,kind,pattern)
        try:
            restored=exact_routes.expand(packed)
            protected_roundtrips[name]={'roundtrip':restored==raw,'packed':packed,'restored':restored,'literal_visible':packed.startswith(prefix_output.header(kind).encode()+prefix_output.LITERAL)}
        except Exception as exc:
            protected_roundtrips[name]={'raised':type(exc).__name__,'message':str(exc),'packed':packed}
    codec['exact_routes_expand_raw_inputs']=adapter_expand
    codec['exact_routes_protected_roundtrips']=protected_roundtrips
    data={'tool_versions':versions,'tool_paths':tools,'cases':cases,'boundary_checks':boundaries,'codec':codec,
          'all_native_roundtrips_pass':all(c['roundtrip']['stdout_equal'] and c['roundtrip']['stderr_equal'] and c['roundtrip']['status_equal'] for c in cases),
          'all_codec_roundtrips_pass':all(v['roundtrip'] for v in codec.values() if isinstance(v,dict) and 'roundtrip' in v)}
    # Save byte streams as base64 in JSON (JSON output remains complete and portable).
    import base64
    def b64(obj):
        if isinstance(obj,bytes): return {'base64':base64.b64encode(obj).decode(),'length':len(obj)}
        if isinstance(obj,dict): return {k:b64(v) for k,v in obj.items()}
        if isinstance(obj,list): return [b64(v) for v in obj]
        return obj
    OUT.write_text(json.dumps(b64(data),indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({'output':str(OUT),'cases':len(cases),'all_roundtrips':data['all_native_roundtrips_pass'],'all_codec':data['all_codec_roundtrips_pass'],'boundaries':boundaries},indent=2))

if __name__=='__main__': main()
