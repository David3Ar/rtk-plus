import os, subprocess, tempfile, pathlib, json, re, shutil
RTK='/opt/homebrew/bin/rtk'
root=pathlib.Path('/tmp/rtk-luna-shell/fixture')
if root.exists(): shutil.rmtree(root)
root.mkdir(parents=True)
def run(argv,cwd=root,env=None):
 e=os.environ.copy(); e['RTK_DISABLED']='1'; e.update(env or {})
 p=subprocess.run(argv,cwd=cwd,env=e,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 def clean(b): return re.sub(rb'\x1b\[[0-?]*[ -/]*[@-~]',b'',b)
 return {'argv':argv,'exit':p.returncode,'stdout':p.stdout.decode('utf-8','replace'),'stderr':p.stderr.decode('utf-8','replace'),'stdout_bytes_ansi_stripped':len(clean(p.stdout)),'stderr_bytes_ansi_stripped':len(clean(p.stderr))}
# synthetic git repository with whitespace, newline, commits, and a deliberately changed file
subprocess.run(['git','init','-q'],cwd=root,check=True)
subprocess.run(['git','config','user.email','synthetic@example.invalid'],cwd=root,check=True)
subprocess.run(['git','config','user.name','Synthetic Fixture'],cwd=root,check=True)
(root/'normal.txt').write_text('alpha\nbeta\ngamma\n')
(root/'space name.txt').write_text('one\n')
(root/'line\nbreak.txt').write_text('newline fixture\n')
(root/'.hidden').write_text('hidden\n')
subprocess.run(['git','add','-A'],cwd=root,check=True); subprocess.run(['git','commit','-qm','initial fixture'],cwd=root,check=True)
(root/'normal.txt').write_text('alpha\nBETA changed\ngamma\ndelta\n')
(root/'untracked file.txt').write_text('todo FIXME\nsecond FIXME\n')
(root/'dir').mkdir(); (root/'dir'/'nested.txt').write_text('needle context-before\nneedle context-after\n')
(root/'dir'/'secret\nname.txt').write_text('needle newline-path\n')
(root/'dir'/'.dotfile').write_text('hidden needle\n')
(root/'space name.txt').write_text('changed in spaced path\n')
(root/'line\nbreak.txt').write_text('changed in newline path\n')
commands=[
('git_status','git',['status','--short']),('git_status_porcelain_v2','git',['status','--porcelain=v2','-z']),
('git_diff','git',['diff','--','normal.txt']),('git_diff_stat','git',['diff','--stat']),
('git_log','git',['log','--oneline','--decorate','-3']),('git_log_format','git',['log','--format=%H%x00%an%x00%s','-2']),
('rg_context','rg',['-n','-C','1','needle','dir']),('rg_context_no_match','rg',['-n','-C','1','absent','dir']),
('rg_count','rg',['--count','FIXME','untracked file.txt']),('rg_json','rg',['--json','needle','dir']),
('rg_bad_pattern','rg',['[','dir']),('find_hidden','find',['.','-type','f']),
('find_newline_name','find',['.','-type','f','-name','*name*']),('ls_all','ls',['-la']),
('wc','wc',['-l','normal.txt','untracked file.txt']),('git_diff_check','git',['diff','--check']),
('git_status_special_names','git',['status','--short']),('git_status_special_nul','git',['status','--porcelain=v1','-z']),('git_diff_special_names','git',['diff','--'])]
results=[]
for name,exe,args in commands:
 native=run([exe,*args])
 wrapped=run([RTK,exe,*args])
 results.append({'case':name,'native':native,'rtk':wrapped,'same_exit':native['exit']==wrapped['exit']})
# hook routing probe for exactly the most relevant native command forms
routes=[]
for cmd in ['git status --short','git status --porcelain=v2 -z','git diff -- normal.txt','git log --format=%H%x00%an%x00%s -2','rg -n -C 1 needle dir','rg --json needle dir','find . -type f','ls -la','wc -l normal.txt']:
 p=subprocess.run([RTK,'rewrite',cmd],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 routes.append({'command':cmd,'exit':p.returncode,'rewrite':p.stdout.strip(),'stderr':p.stderr.strip()})
path='~/.codex/skills/.issues/rtk-audit-2026-10-31/shell/results.json'
pathlib.Path(path).write_text(json.dumps({'rtk_version':'1.0.1','fixture_root':str(root),'results':results,'hook_rewrite_routes':routes},indent=2)+'\n')
print(json.dumps({'cases':len(results),'results_file':path,'routes':routes},indent=2))
