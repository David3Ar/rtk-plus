"""Differential checks of the locally repaired binary against synthetic audit fixtures."""
import json,os,re,subprocess,sys,tempfile
from pathlib import Path
binary=sys.argv[1]
base=Path('/tmp/rtk-dev-experiments')
env={**os.environ,'PATH':'~/.agents/harness-skills/toolbox/python/.venv/bin:'+os.environ['PATH'],'NO_COLOR':'1','PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1','CARGO_TERM_COLOR':'never','RTK_DISABLED':'1'}
env.pop('FORCE_COLOR',None)
rows=[]
def case(name,cwd,cmd,wrapped,markers=(),exact=False):
 runs=[subprocess.run(argv,cwd=cwd,env=env,capture_output=True,timeout=60) for argv in (cmd,[binary,*wrapped])]
 for r in runs:
  for marker in markers: assert marker.encode() in r.stdout+r.stderr,(name,marker,r)
 assert runs[0].returncode==runs[1].returncode,(name,runs)
 if exact:assert (runs[0].stdout,runs[0].stderr)==(runs[1].stdout,runs[1].stderr),(name,runs)
 sizes=[len(re.sub(rb'\x1b\[[0-?]*[ -/]*[@-~]',b'',r.stdout+r.stderr)) for r in runs]
 rows.append(dict(name=name,native=cmd,patched=wrapped,exit=runs[0].returncode,raw_bytes=sizes[0],patched_bytes=sizes[1],saved_pct=round(100*(1-sizes[1]/sizes[0]),1) if sizes[0] else None,markers=list(markers),exact=exact))
 print(name,'PASS',sizes,flush=True)
case('pytest-verbose-all-names',base/'python',['pytest','-v','test_pass.py'],['pytest','-v','test_pass.py'],['test_double[0]','test_double[29]','30 passed'])
p=Path('/tmp/rtk-luna-languages/fixtures')
case('pytest-warning-skip',p/'pytest',['pytest','-q','-ra','test_mix.py'],['pytest','-q','-ra','test_mix.py'],['warning marker','intentional skip marker','assertion marker distinctive'])
case('cargo-nocapture',p/'cargo',['cargo','test','--offline','--','--nocapture'],['cargo','test','--offline','--','--nocapture'],['distinctive_failure','assertion marker rust'])
case('cargo-pass-all-names',base/'rust-pass',['cargo','test','--offline'],['cargo','test','--offline'],['addition_0','addition_29','30 passed'])
case('node-tap',base/'node',['node','--test','--test-reporter=tap','pass.test.mjs','fail.test.mjs'],['test','node','--test','--test-reporter=tap','pass.test.mjs','fail.test.mjs'],['addition 0','addition 29','INVOICE_TOTAL_MISMATCH','expected: 42','actual: 41','# tests 31'])
case('eslint-structured',base/'node',['eslint','bad.js','--format','json'],['lint','bad.js','--format','json'],['filePath','ruleId','missingAmount'],True)
case('eslint-readable',base/'node',['eslint','bad.js'],['lint','bad.js'],['missingAmount','no-undef','no-unused-vars','2:13'])
case('wc-filenames',Path('/tmp/rtk-luna-shell/fixture'),['wc','-l','normal.txt','untracked file.txt'],['wc','-l','normal.txt','untracked file.txt'],['untracked file.txt'])
with tempfile.TemporaryDirectory(prefix='rtk-final-regression-') as d:
 d=Path(d)
 (d/'link.cpp').write_text('void CPP_LINK_MARKER();\nint main(){CPP_LINK_MARKER();}\n')
 subprocess.run(['clang++','-c','link.cpp','-o','link.o'],cwd=d,env=env,check=True,capture_output=True)
 case('cpp-linker',d,['clang++','link.o','-o','x'],['err','clang++','link.o','-o','x'],['CPP_LINK_MARKER'],True)
 (d/'Makefile').write_text("bad:\n\t@printf 'MAKE_FAIL_MARKER\\n' >&2; exit 7\n")
 case('make-error',d,['make','bad'],['err','make','bad'],['MAKE_FAIL_MARKER'],True)
 (d/'diagnostic.sh').write_text("printf 'UNKNOWN_STDOUT_MARKER\\n'; printf 'UNKNOWN_STDERR_MARKER\\n' >&2; exit 7\n")
 case('unknown-test-reporter',d,['sh','diagnostic.sh'],['test','sh','diagnostic.sh'],['UNKNOWN_STDOUT_MARKER','UNKNOWN_STDERR_MARKER'],True)
Path(__file__).with_name('verification.json').write_text(json.dumps(rows,indent=2)+'\n')
