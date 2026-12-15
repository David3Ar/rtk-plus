import base64,json,os,pathlib,shutil,subprocess,sys,hashlib
ROOT=pathlib.Path('/tmp/rtk-luna-packages-verify');sys.path.insert(0,'~/.codex/skills/rtk/scripts')
import hook,exact_routes,package_routes
# Machine/watch/autofix/live and review-specific selector boundaries.
commands={
'positive':[
'npm install --offline --no-audit --no-fund --foreground-scripts','npm ci --offline --no-audit --no-fund --foreground-scripts','npm test','npm run build -- file.ts',
'pnpm install --offline --store-dir /tmp/rtk-luna-packages-verify/store --reporter=append-only','pnpm test','pnpm build','pnpm exec tsc --noEmit',
'uv sync --offline --no-install-project --no-install-workspace','uv run --offline --no-project --python python3 pytest test_a.py -q -rs -W default',
'uv run --offline --no-project ruff check --no-fix --output-format concise a.py','ruff check --no-fix --output-format concise a.py',
'pip install --no-index --no-deps --target /tmp/rtk-luna-packages-verify/target ./local.whl','uv pip install --offline --no-deps --target /tmp/rtk-luna-packages-verify/target ./local.whl'],
'native':[
'npm test -- --reporter=json','npm run build -- --watch','npm run dev','pnpm run test -- --watch','pnpm run dev','pnpm test -- --reporter=json',
'uv run --watch pytest test_a.py','uv run ruff check --output-format json a.py','uv run ruff check --fix a.py','ruff check --output-format=json a.py','ruff check --fix a.py',
'ruff format a.py','ruff format --diff a.py','uv run pytest test_a.py --junitxml=report.xml','pip install package-name','uv pip install package-name','yarn test','bun test','poetry run pytest']}
routes=[]
for group,cs in commands.items():
 for c in cs:
  routes.append({'group':group,'command':c,'hook_eligible':hook.eligible(c),'exact_eligible':exact_routes.eligible(__import__('shlex').split(c))})
# Prefix literal and malformed byte checks through package compact and exact root decoder.
streams=[
('foreign-ruff',b'RTK-PREFIX-v1 ruff (expand @N: at line start; other lines unchanged)\n@0="x.py:"\n@0:1:1: E501 message\n'),
('foreign-vite',b'RTK-PREFIX-v1 vite (expand @N: at line start; other lines unchanged)\n@0="asset/"\n@0:a.js\n'),
('malformed-json-dict',b'RTK-PREFIX-v1 rust\n@0={not-json}\n@0:x\n'),
('complete-ctest-literal',b'RTK-CTEST-v1 (expand @next after Start; result unchanged)\nStart 1: @next\n1/1 Test #1: literal Passed 0.01 sec\n'),
('nested-dictionary-literal',b'RTK-PREFIX-v1 go\n@raw: literal bytes follow\nRTK-PREFIX-v1 rust\n@0="src/"\n@0:main.rs\n'),
('invalid-utf8',b'\xff\xfeRTK-PREFIX-v1 packages\x00\n'),
('marker-not-at-start',b'output\nRTK-PREFIX-v1 ruff\n'),
('unknown-kind',b'RTK-PREFIX-v1 unknown\n@0=x\n@0:y\n'),
('malformed-count-reference',b'RTK-PREFIX-v1 packages (expand @N: at line start; other lines unchanged)\n@0="p:"\n@1:x\n')]
prefix=[]
for label,raw in streams:
 packed=package_routes.compact(raw); expanded=exact_routes.expand(packed)
 prefix.append({'label':label,'native_b64':base64.b64encode(raw).decode(),'packed_b64':base64.b64encode(packed).decode(),'expanded_b64':base64.b64encode(expanded).decode(),'exact_one_layer':expanded==raw,'protected':packed!=raw})
# Availability/version capture (read-only).
versions={}
for name,argv in [('npm',['npm','--version']),('pnpm',['pnpm','--version']),('uv',['uv','--version']),('pip',['pip','--version']),('ruff',['ruff','--version']),('pytest',['pytest','--version']),('yarn',['yarn','--version']),('bun',['bun','--version']),('poetry',['poetry','--version'])]:
 path=shutil.which(argv[0]); row={'available':bool(path),'path':path}
 if path:
  p=subprocess.run(argv,capture_output=True,timeout=20,env={**os.environ,'RTK_DISABLED':'1','NO_COLOR':'1'})
  row.update(status=p.returncode,stdout=p.stdout.decode('utf8','replace'),stderr=p.stderr.decode('utf8','replace'))
 versions[name]=row
out={'routes':routes,'prefix_probes':prefix,'versions':versions,'prefix_all_exact':all(x['exact_one_layer'] for x in prefix)}
(ROOT/'supplemental.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'positive_not_eligible':[x['command'] for x in routes if x['group']=='positive' and not x['hook_eligible']],'native_ineligible':[x['command'] for x in routes if x['group']=='native' and x['hook_eligible']],'prefix_all_exact':out['prefix_all_exact'],'tool_availability':{k:v['available'] for k,v in versions.items()}},indent=2))
