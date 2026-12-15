#!/usr/bin/env python3
"""Independent bounded Rust/Go/C++ native route and frozen replay audit."""
import base64, hashlib, json, os, pathlib, re, shutil, subprocess, sys, time
ROOT=pathlib.Path('/tmp/rtk-luna-native-verify'); FIX=ROOT/'fixture'; SCRIPTS=pathlib.Path('~/.codex/skills/rtk/scripts')
if FIX.exists(): shutil.rmtree(FIX)
FIX.mkdir(parents=True); (ROOT/'frozen').mkdir(exist_ok=True); (ROOT/'fakebin').mkdir(exist_ok=True)

def put(rel, text):
 p=FIX/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text);return p
# Rust fixtures, dependency-free and offline.
rsok=FIX/'rust_ok'; rsbad=FIX/'rust_bad'; rstest=FIX/'rust_test'
for p in (rsok,rsbad,rstest): (p/'src').mkdir(parents=True)
put('rust_ok/Cargo.toml','[package]\nname="audit_rust_ok"\nversion="0.1.0"\nedition="2021"\n[lib]\npath="deeply/nested/repeated_long_rust_diagnostic_source_filename.rs"\n')
put('rust_ok/deeply/nested/repeated_long_rust_diagnostic_source_filename.rs','pub fn repeated_warnings() {\n'+''.join(f'    let rust_unused_{i} = {i};\n' for i in range(24))+'}\n')
put('rust_bad/Cargo.toml','[package]\nname="audit_rust_bad"\nversion="0.1.0"\nedition="2021"\n[lib]\npath="deeply/nested/repeated_long_rust_error_source_filename.rs"\n')
put('rust_bad/deeply/nested/repeated_long_rust_error_source_filename.rs','pub fn repeated_errors() {\n'+''.join(f'    let value_{i}: i32 = unresolved_symbol_{i};\n' for i in range(10))+'}\n')
put('rust_test/Cargo.toml','[package]\nname="audit_rust_test"\nversion="0.1.0"\nedition="2021"\n')
put('rust_test/src/lib.rs','#[cfg(test)] mod tests {\n use std::io::Write;\n #[test] fn pass_identity_marker() { println!("CARGO_TEST_STDOUT_MARKER"); let _=std::io::stderr().write_all(b"CARGO_TEST_STDERR_MARKER\\n"); assert_eq!(2+2,4); }\n #[test] #[ignore="ignore reason marker"] fn ignored_identity_marker() { panic!("ignored"); }\n #[test] fn failure_identity_marker() { eprintln!("CARGO_FAILURE_STDERR_MARKER"); assert_eq!(1,2,"CARGO_ASSERTION_MARKER"); }\n}\n')
# Go module with deterministic local-only package, vet error, comprehensive test reporter output.
put('go/go.mod','module example.invalid/rtk-native-audit\n\ngo 1.23\n')
put('go_bad/go.mod','module example.invalid/rtk-native-audit-bad\n\ngo 1.23\n')
put('go_bad/bad.go','package bad\nvar _ = undefinedGoSymbol0\nvar _ = undefinedGoSymbol1\n')
put('go_vet/go.mod','module example.invalid/rtk-native-audit-vet\n\ngo 1.23\n')
put('go_vet/deeply/nested/repeated_long_vet_source_filename.go','package vet_bad\nimport \"fmt\"\nfunc vetBad(){ fmt.Printf(\"%d\", \"GO_VET_TYPE_MARKER\") }\n')
put('go/main.go','package main\nimport "fmt"\nfunc main(){ fmt.Println("GO_BUILD_SUCCESS_MARKER") }\n')
put('go/audit_test.go','''package main
import ("fmt"; "os"; "testing")
func TestPassIdentity(t *testing.T) { fmt.Println("GO_TEST_STDOUT_MARKER"); fmt.Fprintln(os.Stderr,"GO_TEST_STDERR_MARKER") }
func TestSkipIdentity(t *testing.T) { t.Skip("GO_SKIP_REASON_MARKER") }
func TestFailIdentity(t *testing.T) { t.Log("GO_TEST_LOG_MARKER"); t.Errorf("GO_ASSERTION_MARKER") }
func TestNestedCases(t *testing.T) { for i:=0;i<12;i++ { t.Run(fmt.Sprintf("case_%02d",i),func(t *testing.T){ if i==11 { t.Log("GO_NESTED_UNKNOWN_MARKER") } }) } }
''')
# C++ source paths intentionally long to exercise repeated filename prefix sharing.
cppdir=FIX/'cpp'/'deeply_nested_diagnostics_root'/'long_repeated_filename_directory'; cppdir.mkdir(parents=True)
warnings=cppdir/'repeated_long_source_filename_for_prefix_dictionary_verification.cpp'
errors=cppdir/'repeated_long_error_source_filename_for_prefix_dictionary_verification.cpp'
put(str(warnings.relative_to(FIX)), '#warning "CPP_UNKNOWN_WARNING_MARKER"\nint warning_function(){\n'+''.join(f' int cpp_unused_{i} = {i};\n' for i in range(22))+' return 0;\n}\n')
put(str(errors.relative_to(FIX)), 'int error_function(){\n'+''.join(f' int value_{i} = missing_cpp_symbol_{i};\n' for i in range(12))+' return 0;\n}')
put('cpp/success.cpp','int main(){return 0;}\n')
put('cpp/repeated_long_C_source_filename_for_prefix_dictionary_verification.c', '#warning \"C_UNKNOWN_WARNING_MARKER\"\nint c_warning_function(void){\n'+''.join(f' int c_unused_{i} = {i};\n' for i in range(22))+' return 0;\n}\n')
put('cpp/reserved.cpp','#warning "@0=CPP_RESERVED_DICTIONARY_MARKER"\n#warning "RTK-PREFIX-v1 cpp (expand @N: at line start; other lines unchanged)"\nint main(){return 0;}\n')
# Build exact native invocation matrix once; filter comparison will replay frozen streams via fake frontends.
cargo='/opt/homebrew/bin/cargo'; go='/opt/homebrew/bin/go'; cc='/usr/bin/clang++'; gcc16='/opt/homebrew/bin/g++-16'
env={**os.environ,'CARGO_NET_OFFLINE':'true','GOTOOLCHAIN':'local','GOPROXY':'off','GOCACHE':str(ROOT/'go-cache'),'NO_COLOR':'1','TERM':'dumb'}
cases=[]
def run_native(name, argv, cwd=FIX, extra_env=None, expected=None):
 e=env.copy();e.update(extra_env or {});start=time.time();p=subprocess.run(argv,cwd=cwd,env=e,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90);elapsed=time.time()-start
 row={'name':name,'argv':argv,'cwd':str(cwd),'status':p.returncode,'elapsed_seconds':round(elapsed,3),'expected_status':expected,'stdout_b64':base64.b64encode(p.stdout).decode(),'stderr_b64':base64.b64encode(p.stderr).decode(),'stdout_sha256':hashlib.sha256(p.stdout).hexdigest(),'stderr_sha256':hashlib.sha256(p.stderr).hexdigest(),'stdout_bytes':len(p.stdout),'stderr_bytes':len(p.stderr)}
 for stream,data in [('stdout',p.stdout),('stderr',p.stderr)]:
  f=ROOT/'frozen'/f'{name}_{stream}.bin';f.write_bytes(data);row[stream+'_file']=str(f)
 cases.append(row);return row
# Give each Cargo command an isolated target directory to force a real finite build.
for name,sub in [('cargo-check-warnings','check'),('cargo-build-warnings','build'),('cargo-clippy-warnings','clippy')]:
 run_native(name,[cargo,sub,'--offline','--color','never','--manifest-path',str(rsok/'Cargo.toml'),'--target-dir',str(FIX/'target'/name)],expected=0)
run_native('cargo-check-errors',[cargo,'check','--offline','--color','never','--manifest-path',str(rsbad/'Cargo.toml'),'--target-dir',str(FIX/'target/cargo-errors')],expected=101)
run_native('cargo-json',[cargo,'check','--offline','--message-format=json','--manifest-path',str(rsok/'Cargo.toml'),'--target-dir',str(FIX/'target/cargo-json')],expected=0)
run_native('cargo-test-mixed',[cargo,'test','--offline','--color','never','--manifest-path',str(rstest/'Cargo.toml'),'--target-dir',str(FIX/'target/cargo-test'),'--','--nocapture'],expected=101)
run_native('cargo-fmt-patch-native',[cargo,'fmt','--','--check'],cwd=rstest,expected=1)
# Go build/test/vet. No external dependencies and no test cache reuse.
run_native('go-build-success',[go,'build','./...'],cwd=FIX/'go',expected=0)
run_native('go-build-errors',[go,'build','./...'],cwd=FIX/'go_bad',expected=1)
run_native('go-vet-errors',[go,'vet','./...'],cwd=FIX/'go_vet',expected=1)
run_native('go-test-mixed',[go,'test','-v','-count=1','./...'],cwd=FIX/'go',expected=1)
run_native('go-test-json',[go,'test','-json','-count=1','./...'],cwd=FIX/'go',expected=1)
# Actual direct compiler calls; use cc and real GNU g++-16 across tool families.
run_native('cpp-clang-warnings',[cc,'-Wall','-Wextra','-c',str(warnings),'-o',str(FIX/'cpp/warn.o')],expected=0)
run_native('cpp-clang-errors',[cc,'-Wall','-Wextra','-fmax-errors=20','-c',str(errors),'-o',str(FIX/'cpp/error.o')],expected=1)
run_native('cpp-gcc16-warnings',[gcc16,'-Wall','-Wextra','-c',str(warnings),'-o',str(FIX/'cpp/warn-gcc.o')],expected=0)
run_native('c-cc-warnings',['/usr/bin/cc','-Wall','-Wextra','-c',str(FIX/'cpp/repeated_long_C_source_filename_for_prefix_dictionary_verification.c'),'-o',str(FIX/'cpp/warn-c.o')],expected=0)
run_native('c-gcc16-warnings',['/opt/homebrew/bin/gcc-16','-Wall','-Wextra','-c',str(FIX/'cpp/repeated_long_C_source_filename_for_prefix_dictionary_verification.c'),'-o',str(FIX/'cpp/warn-c-gcc.o')],expected=0)
run_native('cpp-success',[cc,'-Wall','-Wextra','-c',str(FIX/'cpp/success.cpp'),'-o',str(FIX/'cpp/success.o')],expected=0)
run_native('cpp-preprocess-native',[cc,'-E','-P',str(FIX/'cpp/success.cpp')],expected=0)
run_native('cpp-dependency-native',[cc,'-M',str(FIX/'cpp/success.cpp')],expected=0)
run_native('cpp-stdout-artifact-native',[cc,'-S','-o-',str(FIX/'cpp/success.cpp')],expected=0)
run_native('cpp-reserved-literal',[cc,'-c',str(FIX/'cpp/reserved.cpp'),'-o',str(FIX/'cpp/reserved.o')],expected=0)
# Frozen stream replay via a fake frontend named to exercise real route detection; no build/test is rerun.
FAKE=ROOT/'fakebin'
replay_py='''#!/usr/bin/python3\nimport os,pathlib,sys\nsys.stdout.buffer.write(pathlib.Path(os.environ["RTK_REPLAY_STDOUT"]).read_bytes())\nsys.stderr.buffer.write(pathlib.Path(os.environ["RTK_REPLAY_STDERR"]).read_bytes())\nsys.exit(int(os.environ["RTK_REPLAY_STATUS"]))\n'''
route_replays=[]
def replay(row, toolname, route_args):
 tool=FAKE/toolname;tool.write_text(replay_py);tool.chmod(0o755)
 e=env.copy();e.update({'PATH':str(FAKE)+os.pathsep+os.environ['PATH'],'RTK_REPLAY_STDOUT':row['stdout_file'],'RTK_REPLAY_STDERR':row['stderr_file'],'RTK_REPLAY_STATUS':str(row['status'])})
 # The exact_routes process is the adapter selected by hook.process for these forms.
 proc=subprocess.run(['/usr/bin/python3',str(SCRIPTS/'exact_routes.py'),toolname,*route_args],cwd=FIX,env=e,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
 family='rust' if toolname=='cargo' else ('go' if toolname=='go' else 'cpp')
 sys.path.insert(0,str(SCRIPTS));import native_routes,cpp_routes,exact_routes
 expout=exact_routes.expand(proc.stdout)
 experr=exact_routes.expand(proc.stderr)
 item={'case':row['name'],'tool_name':toolname,'route_args':route_args,'adapter_status':proc.returncode,'original_status':row['status'],'status_equal':proc.returncode==row['status'],'stdout_roundtrip':expout==base64.b64decode(row['stdout_b64']),'stderr_roundtrip':experr==base64.b64decode(row['stderr_b64']),'stdout_raw_equal':proc.stdout==base64.b64decode(row['stdout_b64']),'stderr_raw_equal':proc.stderr==base64.b64decode(row['stderr_b64']),'stdout_bytes_native':len(base64.b64decode(row['stdout_b64'])),'stdout_bytes_adapter':len(proc.stdout),'stderr_bytes_native':len(base64.b64decode(row['stderr_b64'])),'stderr_bytes_adapter':len(proc.stderr),'stdout_sha256_adapter':hashlib.sha256(proc.stdout).hexdigest(),'stderr_sha256_adapter':hashlib.sha256(proc.stderr).hexdigest(),'stdout_b64_adapter':base64.b64encode(proc.stdout).decode(),'stderr_b64_adapter':base64.b64encode(proc.stderr).decode()}
 route_replays.append(item);return item
by_name={row['name']:row for row in cases}
for name,tool,args in [
 ('cargo-check-warnings','cargo',['check','--offline','--color','never']),
 ('cargo-build-warnings','cargo',['build','--offline','--color','never']),
 ('cargo-clippy-warnings','cargo',['clippy','--offline','--color','never']),
 ('cargo-check-errors','cargo',['check','--offline','--color','never']),
 ('cargo-test-mixed','cargo',['test','--offline','--color','never','--','--nocapture']),
 ('go-build-success','go',['build','./...']), ('go-build-errors','go',['build','./...']),
 ('go-vet-errors','go',['vet','./...']), ('go-test-mixed','go',['test','-v','-count=1','./...']),
 ('cpp-clang-warnings','clang++',['-Wall','-Wextra','-c','repeated.cpp','-o','x.o']),
 ('cpp-clang-errors','clang++',['-Wall','-Wextra','-fmax-errors=20','-c','repeated.cpp','-o','x.o']),
 ('cpp-gcc16-warnings','g++-16',['-Wall','-Wextra','-c','repeated.cpp','-o','x.o']),
 ('c-cc-warnings','cc',['-Wall','-Wextra','-c','repeated.c','-o','x.o']),
 ('c-gcc16-warnings','gcc-16',['-Wall','-Wextra','-c','repeated.c','-o','x.o']),
 ('cpp-success','clang++',['-Wall','-Wextra','-c','success.cpp','-o','x.o']),
 ('cpp-reserved-literal','clang++',['-c','reserved.cpp','-o','x.o']),
]: replay(by_name[name],tool,args)
# Probe actual hook routing and strict native boundaries without running those commands.
sys.path.insert(0,str(SCRIPTS));import hook,native_routes,cpp_routes,exact_routes
probes={}
for command in [
 'cargo check --offline --color never','cargo build --offline','cargo clippy --offline',
 'cargo check --message-format=json','cargo fmt -- --check','cargo test --json',
 'go build ./...','go test -v ./...','go test -json ./...','go vet ./...',
 'c++ -Wall -c a.cpp','g++ -Wall -c a.cpp','clang++ -Wall -c a.cpp','/usr/bin/clang++ -Wall -c a.cpp','g++-16 -Wall -c a.cpp','clang++-21 -Wall -c a.cpp',
 'cc -Wall -c a.c','gcc -Wall -c a.c','clang -Wall -c a.c','gcc-16 -Wall -c a.c','c++ -Wall -c a.cpp','clang++ -E a.cpp','clang++ -M a.cpp','clang++ -S -o- a.cpp','clang++ -o- a.cpp','clang++ @response.rsp','clang++ -fdiagnostics-format=json a.cpp',
]:
 payload={'hook_event_name':'PreToolUse','tool_name':'Bash','permission_mode':'default','tool_input':{'command':command}}
 result=hook.process(payload)
 probes[command]={'native_routes_eligible':native_routes.eligible(__import__('shlex').split(command)),'cpp_routes_eligible':cpp_routes.eligible(__import__('shlex').split(command)),'exact_routes_eligible':exact_routes.eligible(__import__('shlex').split(command)),'hook_rewrite':result.get('hookSpecificOutput',{}).get('updatedInput',{}).get('command')}
# Exact codec unknown-byte and reserved-protocol checks. Raw transport must never alter these streams.
reserved_cases={
 'literal_cpp_protocol_header':b'RTK-PREFIX-v1 cpp (expand @N: at line start; other lines unchanged)\nplain diagnostic\n',
 'literal_rust_protocol_header':b'RTK-PREFIX-v1 rust (expand @N: at line start; other lines unchanged)\nplain diagnostic\n',
 'literal_go_protocol_header':b'RTK-PREFIX-v1 go (expand @N: at line start; other lines unchanged)\nplain diagnostic\n',
 'reserved_dictionary_record':b'@0=literal prefix\n@0:tail\n',
 'ansi':b'warning: code\x1b[31mRED\x1b[0m\n',
 'carriage_return':b'file.rs:1: warning\rprogress\r',
 'nul':b'unknown\x00binary\n',
 'invalid_utf8':b'file.rs:1: warning: \xff\xfe\n',
 'no_final_newline':b'file.rs:1: warning',
}
codec_checks=[]
for name,raw in reserved_cases.items():
 outcomes={}
 for family,compact,expand in [('rust',native_routes.compact,native_routes.expand),('go',native_routes.compact,native_routes.expand),('cpp',None,None)]:
  if family=='cpp':
   packed=cpp_routes.compact(raw); expanded=cpp_routes.expand(packed)
  else:
   packed=compact(raw,family);expanded=expand(packed,family)
  outcomes[family]={'raw_fallback':packed==raw,'roundtrip':expanded==raw,'packed_b64':base64.b64encode(packed).decode(),'expanded_b64':base64.b64encode(expanded).decode()}
 exact=exact_routes.expand(raw)
 outcomes['exact_routes_expand_raw']={'roundtrip':exact==raw,'result_b64':base64.b64encode(exact).decode()}
 codec_checks.append({'name':name,'input_b64':base64.b64encode(raw).decode(),'outcomes':outcomes})
# Hook-selected command strings using a real no-op fake frontend's frozen stream; included in route_probes.
versions={}
for name,argv in {'cargo':['cargo','--version'],'rustc':['rustc','--version'],'go':['go','version'],'clang':['clang','--version'],'g++-16':['g++-16','--version'],'rtk':['~/.local/share/rtk-codex/rtk','--version']}.items():
 p=subprocess.run(argv,cwd=FIX,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15);versions[name]={'argv':argv,'status':p.returncode,'stdout':p.stdout.decode('utf-8','replace'),'stderr':p.stderr.decode('utf-8','replace')}
# Count and semantic markers for independently observed native outputs.
marker_names=['RUST_UNUSED','unresolved_symbol_','CARGO_TEST_STDOUT_MARKER','CARGO_TEST_STDERR_MARKER','CARGO_ASSERTION_MARKER','GO_BUILD_SUCCESS_MARKER','undefinedGoSymbol','GO_VET_TYPE_MARKER','GO_TEST_STDOUT_MARKER','GO_TEST_STDERR_MARKER','GO_SKIP_REASON_MARKER','GO_ASSERTION_MARKER','GO_NESTED_UNKNOWN_MARKER','CPP_UNKNOWN_WARNING_MARKER','cpp_unused_','missing_cpp_symbol_','CPP_RESERVED_DICTIONARY_MARKER']
for row in cases:
 raw=base64.b64decode(row['stdout_b64'])+base64.b64decode(row['stderr_b64']);text=raw.decode('utf-8','replace')
 row['marker_counts']={m:len(re.findall(r'(?<![A-Z0-9_])'+re.escape(m)+r'(?![A-Z0-9_])',text)) for m in marker_names if re.search(r'(?<![A-Z0-9_])'+re.escape(m)+r'(?![A-Z0-9_])',text)}
 row['diagnostic_line_count']=sum(1 for line in text.splitlines() if re.search(r'warning:|error:|TS\d{4}',line))
 row['report_line_count']=sum(1 for line in text.splitlines() if any(tag in line for tag in ['PASS','FAIL','SKIP','test result:','running ']))
# Save evidence with full outputs and versions.
evidence={'scope':'Independent temporary fixtures only; each native build/test/vet command invoked once; frozen outputs replayed through exact_routes.py fake frontends; no network installs','root':str(ROOT),'fixture':str(FIX),'versions':versions,'cases':cases,'route_replays':route_replays,'route_probes':probes,'codec_checks':codec_checks}
(ROOT/'evidence.json').write_text(json.dumps(evidence,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'evidence':str(ROOT/'evidence.json'),'case_count':len(cases),'replay_count':len(route_replays),'replay_failures':[x for x in route_replays if not (x['status_equal'] and x['stdout_roundtrip'] and x['stderr_roundtrip'])],'codec_failures':[{x['name']:x['outcomes']} for x in codec_checks if not all(v['roundtrip'] for v in x['outcomes'].values() if isinstance(v,dict))]},indent=2))
