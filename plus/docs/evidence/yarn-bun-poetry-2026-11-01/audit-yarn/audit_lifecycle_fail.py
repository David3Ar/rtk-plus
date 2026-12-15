import base64,hashlib,json,os,pathlib,shutil,subprocess,sys
R=pathlib.Path('/tmp/rtk-yarn-audit-20261101');S=R/'streams-lifecycle-fail';S.mkdir(exist_ok=True);node=shutil.which('node') or '/opt/homebrew/bin/node'
TOOLS={'classic-1.22.22':R/'yarn-classic/node_modules/yarn/bin/yarn.js','berry-4.18.1':R/'yarn-berry/node_modules/@yarnpkg/cli-dist/bin/yarn.js'}
data={'method':'Fresh isolated local dependency fixtures; lifecycle postinstall increments counter, writes both streams, exits 23. Each Yarn install invoked once; raw streams saved before moving on.','cases':[]}
out=R/'audit-lifecycle-fail.json'
def save():out.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
for label,yjs in TOOLS.items():
 project=R/'fixtures-lifecycle-fail'/label;dep=R/'fixtures-lifecycle-fail'/(label+'-dep');project.mkdir(parents=True,exist_ok=True);dep.mkdir(parents=True,exist_ok=True)
 home=R/'homes-lifecycle-fail'/label;home.mkdir(parents=True,exist_ok=True);cache=R/'cache-lifecycle-fail'/label;cache.mkdir(parents=True,exist_ok=True);bin_dir=R/'bin-lifecycle-fail'/label;bin_dir.mkdir(parents=True,exist_ok=True)
 launcher=bin_dir/'yarn';launcher.write_text(f'#!/bin/sh\nexec {node} {yjs} "$@"\n');launcher.chmod(0o755)
 counter=project/'COUNTER'
 (dep/'package.json').write_text(json.dumps({'name':'rtk-yarn-failing-dep','version':'1.0.0','scripts':{'postinstall':'node postinstall.cjs'}},indent=2)+'\n')
 (dep/'postinstall.cjs').write_text('const fs=require("fs");let p=process.env.RTK_YARN_COUNTER_FILE;let n=+(fs.existsSync(p)?fs.readFileSync(p,"utf8"):0);fs.writeFileSync(p,String(n+1));console.log("LIFECYCLE_CHILD_STDOUT_MARKER");console.error("LIFECYCLE_CHILD_WARNING_MARKER");process.exit(23);\n')
 (project/'package.json').write_text(json.dumps({'name':'rtk-yarn-failing-app','version':'1.0.0','private':True,'dependencies':{'rtk-yarn-failing-dep':'file:../'+dep.name},'dependenciesMeta':{'rtk-yarn-failing-dep':{'built':True}}},indent=2)+'\n')
 if label.startswith('berry'):
  (project/'.yarnrc.yml').write_text('nodeLinker: node-modules\nenableScripts: true\nenableGlobalCache: false\nenableTelemetry: false\ncacheFolder: '+json.dumps(str(cache))+'\n')
 env={**os.environ,'PATH':str(bin_dir)+os.pathsep+os.environ.get('PATH',''),'HOME':str(home),'XDG_CONFIG_HOME':str(home/'.config'),'YARN_CACHE_FOLDER':str(cache),'YARN_ENABLE_GLOBAL_CACHE':'false','YARN_ENABLE_TELEMETRY':'0','YARN_ENABLE_NETWORK':'0','YARN_ENABLE_IMMUTABLE_INSTALLS':'false','YARN_ENABLE_INLINE_BUILDS':'true','RTK_YARN_COUNTER_FILE':str(counter),'NO_COLOR':'1'}
 args=['install','--json','--offline','--non-interactive','--verbose'] if label.startswith('classic') else ['install','--json','--inline-builds']
 row={'id':label+'-lifecycle-failure','argv':['yarn',*args],'cwd':str(project),'counter':None,'status':None,'streams':{}}
 data['cases'].append(row);save()
 p=subprocess.run([str(launcher),*args],cwd=project,env=env,capture_output=True,timeout=120)
 for stream in ('stdout','stderr'):
  raw=getattr(p,stream);f=S/(label+'.'+stream);f.write_bytes(raw);row['streams'][stream]={'path':str(f),'text':raw.decode('utf8','replace'),'base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
 row['status']=p.returncode;row['counter']=counter.read_text() if counter.exists() else None
 row['markers']={m:m in row['streams']['stdout']['text']+row['streams']['stderr']['text'] for m in ['LIFECYCLE_CHILD_STDOUT_MARKER','LIFECYCLE_CHILD_WARNING_MARKER','YN0009']}
 data['cases'][-1]=row;save();print(json.dumps({'id':row['id'],'status':row['status'],'counter':row['counter'],'markers':row['markers']}),flush=True)
print('WROTE',out)
