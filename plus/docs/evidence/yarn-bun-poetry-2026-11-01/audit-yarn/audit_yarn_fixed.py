"""Corrected one-shot Yarn jobs; alternate isolated fixture, separate from initial audit runs."""
import base64,hashlib,json,os,pathlib,shutil,subprocess,sys
ROOT=pathlib.Path('/tmp/rtk-yarn-audit-20261101'); STREAMS=ROOT/'streams-fixed'; STREAMS.mkdir(exist_ok=True)
SCRIPTS=pathlib.Path('~/.codex/skills/rtk/scripts');sys.path.insert(0,str(SCRIPTS))
import hook,package_routes,exact_routes
NODE=shutil.which('node') or '/opt/homebrew/bin/node'; TSC=shutil.which('tsc'); PATH=pathlib.Path(TSC).parent.as_posix()+os.pathsep+os.environ.get('PATH','') if TSC else os.environ.get('PATH','')
TOOLS={'classic-fixed':ROOT/'yarn-classic/node_modules/yarn/bin/yarn.js','berry-fixed':ROOT/'yarn-berry/node_modules/@yarnpkg/cli-dist/bin/yarn.js'}
OUT=ROOT/'audit-fixed.json'; data={'method':'Each corrected fixture command invoked once with capture_output; streams saved immediately as text/base64/files before next command. Different fixture labels from the first invalid setup.','versions':{},'cases':[],'limits':['Yarn remains ineligible for current RTK hook; route checks are probes only.']}
def save(): OUT.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
for label,yjs in TOOLS.items():
 if not yjs.exists(): continue
 project=ROOT/'fixtures-fixed'/label; dep=ROOT/'fixtures-fixed'/(label+'-dep'); project.mkdir(parents=True,exist_ok=True); dep.mkdir(parents=True,exist_ok=True)
 home=ROOT/'homes-fixed'/label; home.mkdir(parents=True,exist_ok=True)
 cache=ROOT/'cache-fixed'/label; cache.mkdir(parents=True,exist_ok=True)
 bin_dir=ROOT/'bin-fixed'/label; bin_dir.mkdir(parents=True,exist_ok=True)
 launcher=bin_dir/'yarn'; launcher.write_text(f'#!/bin/sh\nexec {NODE} {yjs} "$@"\n'); launcher.chmod(0o755)
 counter=project/'LIFECYCLE_COUNTER'
 (dep/'package.json').write_text(json.dumps({'name':'rtk-yarn-audit-dep','version':'1.0.0','scripts':{'postinstall':f'{NODE} postinstall.cjs'}},indent=2)+'\n')
 (dep/'postinstall.cjs').write_text('const fs=require("fs");let p=process.env.RTK_YARN_COUNTER_FILE;let n=+(fs.existsSync(p)?fs.readFileSync(p,"utf8"):0);fs.writeFileSync(p,String(n+1));console.log("YARN_LIFECYCLE_STDOUT_MARKER");console.error("YARN_LIFECYCLE_WARNING_MARKER");\n')
 (project/'package.json').write_text(json.dumps({'name':'rtk-yarn-audit-app','version':'1.0.0','private':True,'type':'module','dependencies':{'rtk-yarn-audit-dep':'file:../'+dep.name},'dependenciesMeta':{'rtk-yarn-audit-dep':{'built':True}},'scripts':{'build':f'{NODE} scripts/build.mjs','test':f'{NODE} --test test/*.test.js','lint':f'{NODE} scripts/lint.mjs','typecheck':'tsc --noEmit --pretty false --skipLibCheck very_long_shared_source_directory/diagnostics.ts'}},indent=2)+'\n')
 if label.startswith('berry'):
  (project/'.yarnrc.yml').write_text('nodeLinker: node-modules\nenableScripts: true\nenableGlobalCache: false\nenableTelemetry: false\ncacheFolder: '+json.dumps(str(cache))+'\n')
 (project/'scripts').mkdir(exist_ok=True)
 (project/'scripts/build.mjs').write_text('import fs from "node:fs";let n=+(fs.existsSync("BUILD_COUNTER")?fs.readFileSync("BUILD_COUNTER","utf8"):0);fs.writeFileSync("BUILD_COUNTER",String(n+1));console.log("YARN_BUILD_CHILD_MARKER");console.log("YARN_ARGV="+JSON.stringify(process.argv.slice(2)));console.log("YARN_ENV="+process.env.RTK_YARN_ENV);console.error("YARN_BUILD_WARNING_MARKER");for(let i=0;i<25;i++)console.log("very_long_shared_asset_directory/chunk-"+i+".js emitted ("+(1200+i)+" bytes)");\n')
 (project/'scripts/lint.mjs').write_text('console.log("YARN_LINT_SUCCESS_MARKER");console.error("YARN_LINT_WARNING_MARKER");\n')
 (project/'test').mkdir(exist_ok=True)
 (project/'test/fixture.test.js').write_text('import test from "node:test";import assert from "node:assert/strict";\ntest("pass marker",()=>{console.log("YARN_TEST_PASS_MARKER");assert.equal(1,1)});\ntest("skip marker",{skip:"YARN_SKIP_REASON_MARKER"},()=>{});\ntest("failure marker",()=>{assert.fail("YARN_TEST_FAILURE_MARKER")});\n')
 src=project/'very_long_shared_source_directory';src.mkdir(exist_ok=True);(src/'diagnostics.ts').write_text('\n'.join(f'unknown_symbol_{i}()' for i in range(25))+'\n')
 env={**os.environ,'PATH':str(bin_dir)+os.pathsep+(str(pathlib.Path(TSC).parent)+os.pathsep if TSC else '')+os.environ.get('PATH',''),'HOME':str(home),'XDG_CONFIG_HOME':str(home/'.config'),'YARN_CACHE_FOLDER':str(cache),'YARN_ENABLE_GLOBAL_CACHE':'false','YARN_ENABLE_TELEMETRY':'0','YARN_ENABLE_NETWORK':'0','RTK_YARN_ENV':'YARN_ENV_FORWARD_MARKER','RTK_YARN_COUNTER_FILE':str(counter),'NO_COLOR':'1','CI':'1'}
 if label.startswith('classic'):
  install=['install','--json','--offline','--non-interactive']
 else:
  install=['install','--json']
 def run(name,args):
  argv=['yarn',*args]; command=__import__('shlex').join(argv); route=hook.eligible(command)
  row={'id':label+'-'+name,'yarn':label,'argv':argv,'cwd':str(project),'hook_eligible':route,'status':None,'streams':{}}
  data['cases'].append(row);save()
  p=subprocess.run([str(launcher),*args],cwd=project,env=env,capture_output=True,timeout=120)
  for stream in ('stdout','stderr'):
   raw=getattr(p,stream);path=STREAMS/(row['id']+'.'+stream);path.write_bytes(raw)
   row['streams'][stream]={'path':str(path),'text':raw.decode('utf8','replace'),'base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
  row['status']=p.returncode;row['lifecycle_counter']=(counter.read_text() if counter.exists() else None);row['build_counter']=(project/'BUILD_COUNTER').read_text() if (project/'BUILD_COUNTER').exists() else None
  row['codec_candidate']={}
  for stream in ('stdout','stderr'):
   raw=getattr(p,stream);packed=package_routes.compact(raw);assert exact_routes.expand(packed)==raw
   row['codec_candidate'][stream]={'text':packed.decode('utf8','replace'),'base64':base64.b64encode(packed).decode(),'bytes':len(packed),'exact_expand':True}
  if '--json' in args:
   parsed={}
   for stream in ('stdout','stderr'):
    valid=[];bad=[]
    for no,line in enumerate(getattr(p,stream).splitlines(),1):
     if not line: continue
     try: valid.append(json.loads(line))
     except Exception: bad.append(no)
    parsed[stream]={'valid_json_line_count':len(valid),'invalid_line_numbers':bad,'parsed_records':valid}
   row['json_records']=parsed
  row['argv_forwarding']={'expected': ['YARN_ARG_ALPHA','YARN_ARG_BETA'],'found': 'YARN_ARGV=["YARN_ARG_ALPHA","YARN_ARG_BETA"]' in row['streams']['stdout']['text']}
  row['env_forwarding']='YARN_ENV=YARN_ENV_FORWARD_MARKER' in row['streams']['stdout']['text']
  save();return row
 install_row=run('install-json',install)
 rows=[run('build-forwarded',['run','build','--','YARN_ARG_ALPHA','YARN_ARG_BETA']),run('test-failure-skip',['test']),run('lint-warning',['run','lint']),run('typecheck-errors',['run','typecheck']),run('unknown-script',['run','rtk-audit-unknown-script'])]
 data['versions'][label]={'yarn_version':label.replace('classic-fixed-','').replace('berry-fixed-',''),'install_status':install_row['status'],'lifecycle_counter':install_row['lifecycle_counter'],'statuses':{r['id'].split('-',2)[-1]:r['status'] for r in rows},'build_counter':rows[0]['build_counter'],'build_arg_forwarding':rows[0]['argv_forwarding'],'build_env_forwarding':rows[0]['env_forwarding']}
 save()
save();print('WROTE',OUT)
