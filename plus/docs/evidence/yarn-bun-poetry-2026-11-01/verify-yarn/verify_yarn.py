#!/usr/bin/env python3
"""Independent one-shot replay of frozen Yarn manager records through current RTK routes."""
import base64, hashlib, json, os, pathlib, shlex, shutil, subprocess, sys, tempfile, textwrap

ROOT = pathlib.Path('~/.codex/skills')
SCRIPTS = ROOT/'rtk/scripts'
AUDIT = pathlib.Path('/tmp/rtk-yarn-audit-20261101/audit-final.json')
SOL = pathlib.Path('/tmp/rtk-sol-managers-20261101/results.json')
OUTDIR = pathlib.Path('/tmp/rtk-yarn-verify-20261101')
RESULT = OUTDIR/'results.json'
sys.path.insert(0, str(SCRIPTS))
import package_routes, exact_routes, hook

def sha(path): return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest() if isinstance(path,(str,pathlib.Path)) else hashlib.sha256(path).hexdigest()
def b64(b): return base64.b64encode(b).decode('ascii')
def run_boundary(label, argv):
    cmd = shlex.join(argv)
    return {'label':label,'argv':argv,'hook_eligible':hook.eligible(cmd),
            'package_eligible':package_routes.eligible(argv),'exact_eligible':exact_routes.eligible(argv)}

def main():
    data={'task':'Independent Yarn frozen-stream replay; no package-manager commands executed.',
          'sources':{},'versions':{},'symlink_alias_checks':[],'route_boundaries':[],
          'token_savings_from_original_audit':audit_savings_placeholder if False else [],
          'replays':[],'test_suite':None,'verdict':'PENDING'}
    for name in ['package_routes.py','package_args.py','exact_routes.py','hook.py','prefix_output.py','test_manager_routes.py','test_package_routes.py','test_exact_routes.py']:
        p=SCRIPTS/name
        data['sources'][name]=sha(p) if p.exists() else None
    audit=json.loads(AUDIT.read_text()); sol=json.loads(SOL.read_text())
    data['versions']=audit.get('versions',{})
    data['token_savings_from_original_audit']=audit.get('frozen_output_savings_candidates',{}).get('reported_unique_measurements',[])
    data['original_audit_sha256']=sha(AUDIT); data['sol_results_sha256']=sha(SOL)
    for label,alias in [('classic','/tmp/rtk-yarn-audit-20261101/yarn-classic/node_modules/.bin/yarn'),
                        ('berry','/tmp/rtk-yarn-audit-20261101/yarn-berry/node_modules/.bin/yarn')]:
        p=pathlib.Path(alias)
        row={'release':label,'path':str(p),'exists':p.exists(),'is_symlink':p.is_symlink(),
             'link_target':os.readlink(p) if p.is_symlink() else None,
             'realpath':str(p.resolve()) if p.exists() else None,
             'basename':p.name,'route_alias_basename_valid':p.name=='yarn' and p.exists(),
             'route_checks':{form:{'hook':hook.eligible(shlex.join([str(p),*tail])),
               'package':package_routes.eligible([str(p),*tail]),
               'exact':exact_routes.eligible([str(p),*tail])} for form,tail in [('run-build',['run','build']),('test-shorthand',['test'])]},
             'alias_adaptation':'The audited outer command token is yarn. For this independent replay, the executable alone is replaced after argv assertion by an absolute one-shot shim whose basename remains yarn. The installed alias is an actual symlink to yarn.js; no yarn.js basename is claimed eligible.'}
        data['symlink_alias_checks'].append(row)

    # Strict finite command eligibility and exclusions.
    vectors=[
      ('run-build', ['yarn','run','build']), ('run-test', ['yarn','run','test']),
      ('run-lint', ['yarn','run','lint']), ('run-typecheck', ['yarn','run','typecheck']),
      ('run-build-forwarded-with-separator',['yarn','run','build','--','ARG_A','ARG_B']),
      ('run-build-forwarded-without-separator',['yarn','run','build','ARG_A','ARG_B']),
      ('test-shorthand',['yarn','test']), ('install-offline',['yarn','install','--offline']),
      ('install-noninteractive',['yarn','install','--non-interactive']),
      ('install-json-native',['yarn','install','--json']),
      ('immutable-native',['yarn','install','--immutable']), ('immutable-cache-native',['yarn','install','--immutable-cache']),
      ('unknown-command-native',['yarn','add','leftpad']), ('unknown-script-native',['yarn','run','start']),
      ('script-selector-flag-native',['yarn','run','build','--watch']),
      ('script-selector-json-native',['yarn','run','test','--json']),
      ('test-shorthand-with-args-native',['yarn','test','--watch']),
      ('watch-native',['yarn','run','build','--','--watch']),
      ('explicit-version-native',['yarn','--version']),
    ]
    data['route_boundaries']=[run_boundary(*v) for v in vectors]

    shims=OUTDIR/'shim'; shims.mkdir(exist_ok=True)
    shim=shims/'yarn'
    shim.write_text(textwrap.dedent('''\
        #!/usr/bin/python3
        import base64, json, os, pathlib, sys
        cfg=json.loads(pathlib.Path(os.environ['RTK_REPLAY_CONFIG']).read_text())
        c=pathlib.Path(os.environ['RTK_REPLAY_COUNTER'])
        old=int(c.read_text()) if c.exists() else 0
        c.write_text(str(old+1))
        sys.stdout.buffer.write(base64.b64decode(cfg['stdout']))
        sys.stderr.buffer.write(base64.b64decode(cfg['stderr']))
        raise SystemExit(cfg['status'])
    '''))
    shim.chmod(0o755)
    replay_rows=[]
    for source in sol['cases']:
        case=source.get('case','')
        if not str(case).startswith('rtk-yarn-'):
            continue
        original=list(source['command'])
        route_claim=bool(source.get('hook_command'))
        if route_claim:
            hook_argv=shlex.split(source['hook_command'])
            # Validate all prefix and original outer arguments before changing executable.
            assert hook_argv[:2]==['/usr/bin/python3',str(SCRIPTS/'exact_routes.py')], (case,hook_argv[:2])
            offset=2
            assert hook_argv[offset:]==original, (case,hook_argv[offset:],original)
        else:
            # Ineligible commands are tested through the direct exact wrapper as a pass-through control.
            hook_argv=['/usr/bin/python3',str(SCRIPTS/'exact_routes.py'),*original]
            offset=2
        assert original[0]=='yarn'
        rec={'case':case,'release':'berry' if 'berry' in case.lower() else 'classic',
             'original_argv':original,'hook_command':source['hook_command'],
             'outer_argv_before_executable_adaptation':hook_argv,
             'argv_offset':offset,'hook_claimed_route':route_claim,'full_argv_original_asserted_before_adaptation':True,
             'shim_absolute_path':str(shim),'shim_basename':shim.name,
             'source_exit':source['exit'],'streams':{},'counter':None,'route_eligible_now':None}
        rawstreams={s:base64.b64decode(source['streams'][s]['native_b64']) for s in ('stdout','stderr')}
        conf=OUTDIR/(str(case)+'.json'); counter=OUTDIR/(str(case)+'.counter')
        conf.write_text(json.dumps({'stdout':b64(rawstreams['stdout']),'stderr':b64(rawstreams['stderr']),'status':source['exit']}))
        counter.unlink(missing_ok=True)
        replay_argv=list(hook_argv); replay_argv[offset]=str(shim)
        rec['outer_argv_after_absolute_shim_adaptation']=replay_argv
        rec['hook_eligible_after_shim_adaptation']=hook.eligible(shlex.join(replay_argv[offset:]))
        rec['route_eligible_now']=exact_routes.eligible(replay_argv[offset:])
        rec['package_route_eligible_now']=package_routes.eligible(replay_argv[offset:])
        rec['hook_route_eligible_now']=hook.eligible(shlex.join(replay_argv[offset:]))
        rec['route_parity']=rec['route_eligible_now'] and rec['package_route_eligible_now'] and rec['hook_route_eligible_now']
        # The shim reports stored native bytes and status; the outer wrapper is executed once.
        env={**os.environ,'RTK_REPLAY_CONFIG':str(conf),'RTK_REPLAY_COUNTER':str(counter)}
        proc=subprocess.run(replay_argv,cwd=OUTDIR,env=env,capture_output=True,timeout=15)
        count=int(counter.read_text()) if counter.exists() else 0
        rec['counter']=count; rec['filtered_exit']=proc.returncode
        rec['exact_status']=proc.returncode==source['exit']
        for name,raw in rawstreams.items():
            packed=proc.stdout if name=='stdout' else proc.stderr
            expanded_package=package_routes.expand(packed)
            expanded_exact=exact_routes.expand(packed)
            rec['streams'][name]={'raw_b64':b64(raw),'raw_sha256':sha(raw),
               'filtered_b64':b64(packed),'filtered_sha256':hashlib.sha256(packed).hexdigest(),
               'expand_package_b64':b64(expanded_package),'expand_exact_b64':b64(expanded_exact),
               'package_byte_equal':expanded_package==raw,'exact_byte_equal':expanded_exact==raw,
               'codec_candidate_byte_equal':packed==package_routes.compact(raw) if rec['route_eligible_now'] else packed==raw,
               'native_bytes':len(raw),'filtered_bytes':len(packed)}
        rec['pass']=count==1 and rec['exact_status'] and rec['route_parity']==route_claim and all(v['package_byte_equal'] and v['exact_byte_equal'] and v['codec_candidate_byte_equal'] for v in rec['streams'].values())
        replay_rows.append(rec)
        data['replays']=replay_rows
        RESULT.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
    data['replays']=replay_rows
    # Test aliases backed by actual npm symlinks and route matrix.
    tests=subprocess.run(['~/.agents/harness-skills/toolbox/python/.venv/bin/pytest','-q',str(SCRIPTS/'test_manager_routes.py'),str(SCRIPTS/'test_package_routes.py'),str(SCRIPTS/'test_exact_routes.py')],cwd=ROOT,capture_output=True,timeout=120)
    data['test_suite']={'argv':['~/.agents/harness-skills/toolbox/python/.venv/bin/pytest','-q',str(SCRIPTS/'test_manager_routes.py'),str(SCRIPTS/'test_package_routes.py'),str(SCRIPTS/'test_exact_routes.py')],
      'exit':tests.returncode,'stdout_b64':b64(tests.stdout),'stderr_b64':b64(tests.stderr),
      'stdout':tests.stdout.decode('utf-8','replace'),'stderr':tests.stderr.decode('utf-8','replace')}
    data['verdict']='PASS' if all(r['pass'] for r in replay_rows) and len(replay_rows)>0 and tests.returncode==0 and all(r['route_alias_basename_valid'] for r in data['symlink_alias_checks']) else 'FAIL'
    RESULT.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({'verdict':data['verdict'],'replays':len(replay_rows),'all_replays_pass':all(r['pass'] for r in replay_rows),'test_exit':tests.returncode,'test_tail':tests.stdout.decode('utf-8','replace')[-1200:],'boundaries':{x['label']:x['hook_eligible'] for x in data['route_boundaries']},'aliases':data['symlink_alias_checks'],'results':str(RESULT)},indent=2))
    if data['verdict']!='PASS': raise SystemExit(1)
if __name__=='__main__': main()
