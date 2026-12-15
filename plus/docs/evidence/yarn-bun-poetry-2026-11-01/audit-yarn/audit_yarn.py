"""One-pass isolated Yarn Classic/Berry audit. All fixtures and caches live under /tmp."""
import base64, hashlib, json, os, pathlib, shutil, subprocess, sys

ROOT = pathlib.Path('/tmp/rtk-yarn-audit-20261101')
SCRIPTS = pathlib.Path('~/.codex/skills/rtk/scripts')
sys.path.insert(0, str(SCRIPTS))
import hook, package_routes, exact_routes

RESULT = ROOT / 'audit.json'
STREAMS = ROOT / 'streams'
STREAMS.mkdir(exist_ok=True)
RESULT_DATA = {
    'method': 'Each real Yarn command is invoked once using capture_output. stdout/stderr bytes, text, argv and exit status are persisted immediately before any next command. Local file dependency and all caches/config are under this audit directory.',
    'date': '2026-11-01', 'versions': {}, 'cases': [], 'routing_probes': [],
    'limits': ['Yarn is not currently a reviewed hook route; all Yarn calls are native. package_routes.compact is evaluated only as a reversible candidate on frozen output.', 'Token counts use o200k_base if the optional local tiktoken environment is available.']
}
def persist():
    RESULT.write_text(json.dumps(RESULT_DATA, indent=2, ensure_ascii=False) + '\n')

# Installed CLIs were placed under ROOT by npm --prefix; don't use global Yarn/Corepack.
TOOLS = {
    'classic-1.22.22': ROOT / 'yarn-classic/node_modules/yarn/bin/yarn.js',
    'berry-4.18.1': ROOT / 'yarn-berry/node_modules/@yarnpkg/cli-dist/bin/yarn.js',
}
NODE = shutil.which('node') or '/opt/homebrew/bin/node'
TS_BIN = shutil.which('tsc')
TS_BIN_DIR = str(pathlib.Path(TS_BIN).parent) if TS_BIN else ''
for label, path in TOOLS.items():
    RESULT_DATA['versions'][label] = {'path': str(path), 'exists': path.exists(), 'node': NODE}
    persist()
RESULT_DATA['host_tools'] = {n: shutil.which(n) for n in ('node','npm','pnpm','yarn','corepack','tsc')}
RESULT_DATA['toolchain_versions'] = {}
for name, argv in [('node',[NODE,'--version']),('npm',['npm','--version']),('pnpm',['pnpm','--version'])]:
    if shutil.which(argv[0]):
        p = subprocess.run(argv, capture_output=True, env={**os.environ, 'RTK_DISABLED':'1','NO_COLOR':'1'}, timeout=30)
        RESULT_DATA['toolchain_versions'][name] = {'argv':argv,'status':p.returncode,'stdout':p.stdout.decode('utf-8','replace'),'stderr':p.stderr.decode('utf-8','replace')}
        persist()

# Yarn command names are supplied by isolated launchers. HOME and all cache/config dirs are private to ROOT.
for label, yarn_js in TOOLS.items():
    if not yarn_js.exists():
        continue
    project = ROOT / 'fixtures' / label
    dep = ROOT / 'fixtures' / (label + '-dep')
    project.mkdir(parents=True, exist_ok=True); dep.mkdir(parents=True, exist_ok=True)
    home = ROOT / 'homes' / label
    (home / '.config').mkdir(parents=True, exist_ok=True)
    bin_dir = ROOT / 'bin' / label
    bin_dir.mkdir(parents=True, exist_ok=True)
    launcher = bin_dir / 'yarn'
    launcher.write_text(f'#!/bin/sh\nexec {NODE} {yarn_js} "$@"\n')
    launcher.chmod(0o755)
    counter_file = project / 'LIFECYCLE_COUNTER'
    # Dependency script emits both streams and increments exactly once if Yarn runs it.
    (dep / 'package.json').write_text(json.dumps({
        'name':'rtk-yarn-audit-dep','version':'1.0.0','main':'index.js',
        'scripts':{'postinstall':f'{NODE} postinstall.js'}
    }, indent=2)+'\n')
    (dep / 'index.js').write_text('module.exports = { marker: "LOCAL_DEP_MARKER" };\n')
    (dep / 'postinstall.js').write_text(
        'const fs=require("fs"); const p=process.env.RTK_YARN_COUNTER_FILE; let n=+(fs.existsSync(p)?fs.readFileSync(p,"utf8"):0); fs.writeFileSync(p,String(n+1)); console.log("YARN_LIFECYCLE_STDOUT_MARKER"); console.error("YARN_LIFECYCLE_WARNING_MARKER");\n')
    (project / 'package.json').write_text(json.dumps({
        'name':'rtk-yarn-audit-app','version':'1.0.0','private':True,'type':'module',
        'dependencies':{'rtk-yarn-audit-dep':'file:../'+dep.name},
        'dependenciesMeta':{'rtk-yarn-audit-dep':{'built':True}},
        'scripts':{
            'build':f'{NODE} scripts/build.js',
            'test':f'{NODE} --test test/*.test.js',
            'lint':f'{NODE} scripts/lint.js',
            'typecheck':f'tsc --noEmit --pretty false --skipLibCheck very_long_shared_source_directory/diagnostics.ts'
        }
    }, indent=2)+'\n')
    if label.startswith('berry'):
        (project / '.yarnrc.yml').write_text(
            'nodeLinker: node-modules\nenableScripts: true\nenableGlobalCache: false\nenableTelemetry: false\ncacheFolder: '+json.dumps(str(ROOT/'cache'/label))+'\n')
    (project / 'scripts').mkdir(exist_ok=True)
    (project / 'scripts/build.js').write_text(
        'const fs=require("fs"); let n=+(fs.existsSync("BUILD_COUNTER")?fs.readFileSync("BUILD_COUNTER","utf8"):0); fs.writeFileSync("BUILD_COUNTER",String(n+1)); console.log("YARN_BUILD_CHILD_MARKER"); console.log("YARN_ARGV="+JSON.stringify(process.argv.slice(2))); console.log("YARN_ENV="+process.env.RTK_YARN_ENV); console.error("YARN_BUILD_WARNING_MARKER"); for(let i=0;i<25;i++) console.log("very_long_shared_asset_directory/chunk-"+i+".js emitted ("+(1200+i)+" bytes)");\n')
    (project / 'scripts/lint.js').write_text('console.log("YARN_LINT_SUCCESS_MARKER"); console.error("YARN_LINT_WARNING_MARKER");\n')
    (project / 'test').mkdir(exist_ok=True)
    (project / 'test/fixture.test.js').write_text(
        'import test from "node:test"; import assert from "node:assert/strict";\n'
        'test("pass marker", () => { console.log("YARN_TEST_PASS_MARKER"); assert.equal(1,1); });\n'
        'test("skip marker", {skip:"YARN_SKIP_REASON_MARKER"}, () => {});\n'
        'test("failure marker", () => { assert.fail("YARN_TEST_FAILURE_MARKER"); });\n')
    source_dir = project / 'very_long_shared_source_directory'
    source_dir.mkdir(exist_ok=True)
    (source_dir/'diagnostics.ts').write_text('\n'.join(f'unknown_symbol_{i}()' for i in range(25))+'\n')
    # Avoid accidental reliance on existing user configuration/cache.
    env = {**os.environ, 'PATH':str(bin_dir)+os.pathsep+(TS_BIN_DIR+os.pathsep if TS_BIN_DIR else '')+os.environ.get('PATH',''),
           'HOME':str(home), 'XDG_CONFIG_HOME':str(home/'.config'), 'YARN_CACHE_FOLDER':str(ROOT/'classic-cache'/label),
           'YARN_ENABLE_GLOBAL_CACHE':'false','YARN_ENABLE_TELEMETRY':'0','YARN_ENABLE_NETWORK':'0',
           'RTK_YARN_ENV':'YARN_ENV_FORWARD_MARKER','RTK_YARN_COUNTER_FILE':str(counter_file),
           'NO_COLOR':'1','CI':'1'}
    if label.startswith('berry'):
        env['YARN_CACHE_FOLDER'] = str(ROOT/'berry-cache'/label)
    def run(case, args, env_extra=None):
        user_argv=['yarn',*args]
        hook_ok=hook.eligible(__import__('shlex').join(user_argv))
        actual=[str(launcher),*args]
        # Persist a started record before invoking the real package manager.
        case_id=f'{label}-{len(RESULT_DATA["cases"]):02d}-{case}'
        row={'id':case_id,'yarn':label,'command':user_argv,'actual_argv':actual,'cwd':str(project),
             'hook_eligible':hook_ok,'captured':False,'streams':{},'status':None,
             'environment':{'RTK_YARN_ENV':env['RTK_YARN_ENV'],'HOME':env['HOME'],'YARN_ENABLE_NETWORK':env['YARN_ENABLE_NETWORK']}}
        RESULT_DATA['cases'].append(row); persist()
        proc=subprocess.run(actual,cwd=project,env={**env,**(env_extra or {})},capture_output=True,timeout=120)
        for stream in ('stdout','stderr'):
            raw=getattr(proc,stream)
            sp=STREAMS/(case_id+'.'+stream)
            sp.write_bytes(raw)
            row['streams'][stream]={'path':str(sp),'text':raw.decode('utf-8','replace'),
                'base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
        row['status']=proc.returncode; row['captured']=True
        row['counter_after']=(counter_file.read_text() if counter_file.exists() else None)
        row['build_counter_after']=((project/'BUILD_COUNTER').read_text() if (project/'BUILD_COUNTER').exists() else None)
        # Candidate compaction is pure over captured bytes; no Yarn/tool rerun.
        candidate={}
        for stream in ('stdout','stderr'):
            raw=getattr(proc,stream); packed=package_routes.compact(raw)
            assert exact_routes.expand(packed)==raw, (case_id,stream)
            candidate[stream]={'text':packed.decode('utf-8','replace'),'base64':base64.b64encode(packed).decode(),
                'bytes':len(packed),'sha256':hashlib.sha256(packed).hexdigest(),'exact_expand':True}
        row['package_codec_candidate']=candidate
        if '--json' in args:
            line_results=[]
            for stream in ('stdout','stderr'):
                data=getattr(proc,stream)
                valid=0; invalid=[]
                for line_no,line in enumerate(data.splitlines(),1):
                    if not line: continue
                    try: json.loads(line); valid+=1
                    except (ValueError,UnicodeDecodeError): invalid.append(line_no)
                line_results.append({'stream':stream,'json_lines':valid,'non_json_lines':invalid})
            row['structured_output_parse']=line_results
        RESULT_DATA['routing_probes'].append({'command':user_argv,'hook_eligible':hook_ok})
        persist()
        return row
    # Version command as distinct one-shot evidence.
    ver=run('version',['--version'])
    RESULT_DATA['versions'][label].update({'version_status':ver['status'],'version_stdout':ver['streams']['stdout']['text'],'version_stderr':ver['streams']['stderr']['text']}); persist()
    # Local, offline install with machine-readable output; real lifecycle counter reveals script policy.
    install_args=['install','--json']
    if label.startswith('classic'):
        install_args += ['--offline','--non-interactive']
    else:
        install_args += ['--immutable-cache']
    install=run('install-json',install_args)
    RESULT_DATA['versions'][label]['install_status']=install['status']
    RESULT_DATA['versions'][label]['install_lifecycle_counter']=install['counter_after']
    persist()
    # Finite project scripts; no run is repeated.
    build=run('run-build-forwarded',['run','build','--','YARN_ARG_ALPHA','YARN_ARG_BETA'])
    test=run('test-pass-skip-failure',['test'])
    lint=run('lint-warning',['run','lint'])
    typecheck=run('typecheck-diagnostics',['run','typecheck'])
    unknown=run('unknown-script-failure',['run','rtk-audit-unknown-script'])
    RESULT_DATA['versions'][label]['script_statuses']={k:r['status'] for k,r in [('build',build),('test',test),('lint',lint),('typecheck',typecheck),('unknown',unknown)]}
    RESULT_DATA['versions'][label]['build_counter']=build['build_counter_after']
    RESULT_DATA['versions'][label]['build_forwarding']={
      'argv_marker': 'YARN_ARGV=["YARN_ARG_ALPHA","YARN_ARG_BETA"]' in build['streams']['stdout']['text'],
      'env_marker':'YARN_ENV=YARN_ENV_FORWARD_MARKER' in build['streams']['stdout']['text']}
    RESULT_DATA['versions'][label]['test_markers']={
      marker:marker in test['streams']['stdout']['text']+test['streams']['stderr']['text']
      for marker in ('YARN_TEST_PASS_MARKER','YARN_SKIP_REASON_MARKER','YARN_TEST_FAILURE_MARKER')}
    RESULT_DATA['versions'][label]['typecheck_diagnostic_count']=sum(
      line.count('error TS') for s in ('stdout','stderr') for line in typecheck['streams'][s]['text'].splitlines())
    persist()
# Record unreviewed forms; Yarn is intentionally absent from current routing.
for command in ['yarn install --json --offline','yarn install --immutable','yarn run build --watch','yarn test --json','yarn run dev','yarn workspaces foreach -A run test','yarn plugin import interactive-tools']:
    RESULT_DATA['routing_probes'].append({'command':command.split(),'hook_eligible':hook.eligible(command),'exact_eligible':exact_routes.eligible(command.split())})
persist()
print(f'WROTE {RESULT}')
