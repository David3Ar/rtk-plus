import os, subprocess, tempfile, pathlib, json, re
BASE=pathlib.Path('/tmp/rtk-luna-languages/fixtures'); BASE.mkdir(exist_ok=True)

def write(p,s): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(s)
def run(name, cmd, wrapper=None, cwd=None):
    native=subprocess.run(cmd,cwd=cwd,text=True,capture_output=True)
    args=cmd[1:] if wrapper in ('pytest','go','cargo') else cmd
    filtered=subprocess.run((['rtk',wrapper] if wrapper else ['rtk','err'])+args,cwd=cwd,text=True,capture_output=True)
    def rec(x):
        raw=x.stdout+x.stderr
        plain=re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]','',raw)
        return {'exit':x.returncode,'stdout':x.stdout,'stderr':x.stderr,'bytes_ansi_stripped':len(plain.encode()),'markers':{m:(m in plain) for m in ['FAIL','ERROR','SKIPPED','XFAIL','XPASS','warning:','error:','assertion failed','undefined:','undefined reference','undefined function','go vet','PASS','ok\t']}}
    a,b=rec(native),rec(filtered)
    return {'name':name,'argv':cmd,'wrapper':wrapper or 'err','native':a,'rtk':b,'exit_matches':a['exit']==b['exit'],'ansi_stripped_savings':a['bytes_ansi_stripped']-b['bytes_ansi_stripped']}

cases=[]
# pytest collection outcomes with pass, skip, xfail, warning and failure
py=BASE/'pytest'; write(py/'test_mix.py', '''import pytest, warnings\ndef test_pass(): assert True\ndef test_skip(): pytest.skip("intentional skip marker")\n@pytest.mark.xfail(reason="expected marker")\ndef test_xfail(): assert False, "xfail assertion marker"\ndef test_warn(): warnings.warn("warning marker", UserWarning)\ndef test_fail(): assert 4 == 9, "assertion marker distinctive"\n''')
PY='~/.agents/harness-skills/toolbox/python/.venv/bin/pytest'
cases.append(run('pytest_mixed_statuses',[PY,'-q','-ra',str(py/'test_mix.py')],'pytest'))
write(py/'test_collection.py','''def test_good(): pass\ndef test_broken(:\n    pass\n''')
cases.append(run('pytest_collection_syntax_error',[PY,'-q',str(py/'test_collection.py')],'pytest'))
# clang warning and compile failure; shellcheck findings
cc=BASE/'c'; write(cc/'warn.c','''#include <stdio.h>\nint main(void) { int unused = 7; printf("marker\\n"); return 0; }\n''')
cases.append(run('clang_warning',['clang','-Wall','-Wextra','-c',str(cc/'warn.c'),'-o',str(cc/'warn.o')],'err'))
write(cc/'bad.c','''int main(void) { missing_symbol(); return 0; }\n''')
cases.append(run('clang_compile_error',['clang','-Wall','-c',str(cc/'bad.c'),'-o',str(cc/'bad.o')],'err'))
sh=BASE/'shell'; write(sh/'bad.sh','''#!/bin/sh\nif [ "$x" = "y" ]; then\n  echo "$missing"\nfi\n''')
cases.append(run('shellcheck_warnings',['shellcheck','-s','sh',str(sh/'bad.sh')],'err'))
# Go pass/failure and static analyzer/build diagnostics
# module cache-free tiny module
go=BASE/'go'; write(go/'go.mod','module fixture.local/audit\n\ngo 1.20\n'); write(go/'main.go','''package main\nfunc main() { missing() }\n''')
env=os.environ.copy(); env['GOTOOLCHAIN']='local'; env['GOWORK']='off'
# run helper allows env by global for cases
for item in cases: pass
# custom function environment by update run global subprocess env below is easier: current go likely no network if no deps
cases.append(run('go_build_undefined',[ 'go','build','-o',str(go/'app'),'.'],'go',cwd=go))
write(go/'main.go','''package main\nfunc main() {}\n'''); write(go/'main_test.go','''package main\nimport "testing"\nfunc TestFailure(t *testing.T) { t.Fatalf("assertion marker from go test") }\n''')
cases.append(run('go_test_assertion',['go','test','-count=1','-v','.'],'go',cwd=go))
# cargo offline simple type error, no dependencies
cargo=BASE/'cargo'; write(cargo/'Cargo.toml','''[package]\nname="rtk_audit_fixture"\nversion="0.1.0"\nedition="2021"\n'''); write(cargo/'src/main.rs','fn main() { let x: u8 = "wrong"; println!("{}", x); }\n')
cases.append(run('cargo_check_type_error',['cargo','check','--offline','--manifest-path',str(cargo/'Cargo.toml')],'cargo'))
# Rust compile success, cargo test failure distinguishes assertions
write(cargo/'src/main.rs','fn main() {}\n'); write(cargo/'src/lib.rs','#[cfg(test)] mod tests { #[test] fn distinctive_failure() { assert_eq!(2, 3, "assertion marker rust"); } }\n')
cases.append(run('cargo_test_assertion',['cargo','test','--offline','--manifest-path',str(cargo/'Cargo.toml'),'--','--nocapture'],'cargo'))
# malformed argument passthrough / help behavior
cases.append(run('pytest_bad_option',[PY,'--definitely-not-an-option'],'pytest'))
# Go vet output
write(go/'main.go','''package main\nimport "fmt"\nfunc main() { fmt.Printf("%d", "string") }\n''')
cases.append(run('go_vet_format',['go','vet','.'],'go',cwd=go))
# generic compiler success should remain silent, compare wrapper
cc2=BASE/'c'/'ok.c'; write(cc2,'int main(void) { return 0; }\n')
cases.append(run('clang_success_silent',['clang','-Wall','-c',str(cc2),'-o',str(cc2.parent/'ok.o')],'err'))
pathlib.Path('~/.codex/skills/.issues/rtk-audit-2026-10-31/languages/results.json').write_text(json.dumps(cases,indent=2)+'\n')
print(json.dumps([{'case':c['name'],'native_exit':c['native']['exit'],'rtk_exit':c['rtk']['exit'],'exit_matches':c['exit_matches'],'savings':c['ansi_stripped_savings'],'native_markers':{k:v for k,v in c['native']['markers'].items() if v},'rtk_markers':{k:v for k,v in c['rtk']['markers'].items() if v}} for c in cases],indent=2))
