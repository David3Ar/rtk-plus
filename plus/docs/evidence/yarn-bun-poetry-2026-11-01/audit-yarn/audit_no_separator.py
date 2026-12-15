import base64,json,os,pathlib,subprocess,hashlib,shutil
R=pathlib.Path('/tmp/rtk-yarn-audit-20261101'); out=R/'audit-no-separator.json'; data={'method':'Distinct no-separator script invocations; each command executed once in the already installed isolated project. Streams persisted immediately.','cases':[]}
node=shutil.which('node') or '/opt/homebrew/bin/node'
projects={
 'classic-1.22.22':(R/'fixtures-fixed/classic-fixed',R/'bin-fixed/classic-fixed/yarn',R/'yarn-classic/node_modules/yarn/bin/yarn.js'),
 'berry-4.18.1':(R/'fixtures-final/berry-4.18.1',R/'bin-final/berry/yarn',R/'yarn-berry/node_modules/@yarnpkg/cli-dist/bin/yarn.js')}
streams=R/'streams-no-separator';streams.mkdir(exist_ok=True)
for label,(project,launcher,yjs) in projects.items():
 argv=['yarn','run','build','YARN_ARG_ALPHA','YARN_ARG_BETA']; row={'id':label+'-no-separator','argv':argv,'cwd':str(project),'hook_eligible':False,'status':None,'streams':{}}
 data['cases'].append(row);out.write_text(json.dumps(data,indent=2)+'\n')
 env={**os.environ,'PATH':str(launcher.parent)+os.pathsep+os.environ.get('PATH',''),'HOME':str(R/'homes-final'/('berry' if label.startswith('berry') else 'classic-fixed')),'YARN_ENABLE_NETWORK':'0','RTK_YARN_ENV':'YARN_ENV_NOSEP_MARKER','RTK_YARN_COUNTER_FILE':str(project/'LIFECYCLE_COUNTER'),'NO_COLOR':'1'}
 p=subprocess.run(argv,cwd=project,env=env,capture_output=True,timeout=90)
 for s in ('stdout','stderr'):
  raw=getattr(p,s);f=streams/(row['id']+'.'+s);f.write_bytes(raw);row['streams'][s]={'path':str(f),'text':raw.decode('utf8','replace'),'base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
 row['status']=p.returncode;row['build_counter_after']=((project/'BUILD_COUNTER').read_text() if (project/'BUILD_COUNTER').exists() else None)
 row['argv_marker_found']='YARN_ARGV=["YARN_ARG_ALPHA","YARN_ARG_BETA"]' in row['streams']['stdout']['text'];row['env_marker_found']='YARN_ENV=YARN_ENV_NOSEP_MARKER' in row['streams']['stdout']['text']
 out.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
 print(json.dumps({'yarn':label,'status':row['status'],'counter':row['build_counter_after'],'argv':row['argv_marker_found'],'env':row['env_marker_found']}),flush=True)
