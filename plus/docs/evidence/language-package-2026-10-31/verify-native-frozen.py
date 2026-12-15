#!/usr/bin/env python3
"""Replay captured native streams against the current RTK codecs only; no builds/tests."""
import base64,hashlib,json,pathlib,sys,subprocess,os
ROOT=pathlib.Path('/tmp/rtk-luna-native-verify'); SCRIPTS=pathlib.Path('~/.codex/skills/rtk/scripts'); sys.path.insert(0,str(SCRIPTS))
import native_routes,cpp_routes,prefix_output,exact_routes,package_routes
base=json.loads((ROOT/'evidence.json').read_text())
checks=[]
for c in base['cases']:
 if c['name'].startswith('cargo-'): family='rust'
 elif c['name'].startswith('go-'): family='go'
 elif c['name'].startswith(('cpp-','c-')): family='cpp'
 else: continue
 for stream in ('stdout','stderr'):
  raw=base64.b64decode(c[stream+'_b64'])
  packed=cpp_routes.compact(raw) if family=='cpp' else native_routes.compact(raw,family)
  exp=exact_routes.expand(packed)
  family_exp=cpp_routes.expand(packed) if family=='cpp' else native_routes.expand(packed,family)
  checks.append({'case':c['name'],'stream':stream,'family':family,'raw_bytes':len(raw),'packed_bytes':len(packed),'raw_fallback':packed==raw,'family_expand_exact':family_exp==raw,'exact_routes_expand_exact':exp==raw,'native_sha256':hashlib.sha256(raw).hexdigest(),'packed_sha256':hashlib.sha256(packed).hexdigest(),'packed_b64':base64.b64encode(packed).decode()})
# Explicit protocol/literal headers (same-kind, cross-kind, CTest magic), unknown bytes and controls.
raws={
 'literal_cpp_header':prefix_output.header('cpp').encode()+b'plain literal diagnostics\n',
 'literal_rust_header':prefix_output.header('rust').encode()+b'plain literal diagnostics\n',
 'literal_go_header':prefix_output.header('go').encode()+b'plain literal diagnostics\n',
 'literal_other_magic':b'RTK-CTEST-v1 literal output\nPASS exact\n',
 'literal_dictionary_record':b'@0=ordinary compiler text\n@0:remaining text\n',
 'ansi':b'warning: retained \x1b[31mcolored\x1b[0m text\n',
 'cr':b'warning: first\rsecond\r',
 'nul':b'warning: before\x00after\n',
 'invalid_utf8':b'warning: before\xff\xfeafter\n',
 'no_final_newline':b'warning: no final newline',
}
raw_checks=[]
for name,raw in raws.items():
 item={'name':name,'input_b64':base64.b64encode(raw).decode(),'families':{}}
 for family in ('rust','go','cpp'):
  packed=cpp_routes.compact(raw) if family=='cpp' else native_routes.compact(raw,family)
  ex=cpp_routes.expand(packed) if family=='cpp' else native_routes.expand(packed,family)
  item['families'][family]={'raw_fallback':packed==raw,'family_roundtrip':ex==raw,'exact_routes_roundtrip':exact_routes.expand(packed)==raw,'package_decoder_roundtrip':package_routes.expand(packed)==raw,'packed_b64':base64.b64encode(packed).decode()}
 raw_checks.append(item)
# Nested valid Rust dictionary, wrapped in Go then C++; each decoder must reveal one layer only.
long='deep/nested/repeated_long_filename.rs'
rust_raw=(''.join(f' --> {long}:{i}:2\n' for i in range(1,24))).encode()
rust_dict=native_routes.compact(rust_raw,'rust')
go_outer=native_routes.compact(rust_dict,'go')
cpp_outer=cpp_routes.compact(go_outer)
nested={'rust_raw_bytes':len(rust_raw),'rust_dict_bytes':len(rust_dict),'go_outer_bytes':len(go_outer),'cpp_outer_bytes':len(cpp_outer),'rust_dictionary_created':rust_dict!=rust_raw,'go_wrap_is_literal':go_outer!=rust_dict,'cpp_wrap_is_literal':cpp_outer!=go_outer,'cpp_first_layer':cpp_routes.expand(cpp_outer)==go_outer,'exact_first_layer':exact_routes.expand(cpp_outer)==go_outer,'go_second_layer':native_routes.expand(cpp_outer,'go')==cpp_outer,'exact_go_layer':exact_routes.expand(go_outer)==rust_dict,'package_go_layer':package_routes.expand(go_outer)==rust_dict,'exact_rust_layer':exact_routes.expand(rust_dict)==rust_raw,'package_rust_layer':package_routes.expand(rust_dict)==rust_raw,'wrong_kind_is_raw':native_routes.expand(rust_dict,'go')==rust_dict}
# Re-run adapter using fake tools against frozen files only: no compiler/test command repeats.
replays=[]
for c in base['cases']:
 if c['name'].startswith('cargo-') and c['name'] not in ('cargo-json','cargo-fmt-patch-native'):
  tool='cargo';args=['check','--offline'] if c['name'].startswith('cargo-check') else (['build','--offline'] if c['name'].startswith('cargo-build') else (['clippy','--offline'] if c['name'].startswith('cargo-clippy') else ['test','--offline','--','--nocapture']))
 elif c['name'].startswith('go-') and c['name']!='go-test-json': tool='go';args=['build','./...'] if 'build' in c['name'] else (['vet','./...'] if 'vet' in c['name'] else ['test','-v','-count=1','./...'])
 elif c['name'].startswith('cpp-') or c['name'].startswith('c-'):
  if c['name'] in ('cpp-preprocess-native','cpp-dependency-native','cpp-stdout-artifact-native'): continue
  tool='g++-16' if c['name']=='cpp-gcc16-warnings' else ('gcc-16' if c['name']=='c-gcc16-warnings' else ('cc' if c['name']=='c-cc-warnings' else 'clang++'))
  args=['-Wall','-Wextra','-c','fixture.cpp','-o','fixture.o']
 else: continue
 fake=ROOT/'fakebin'/tool
 fake.write_text('#!/usr/bin/python3\nimport os,pathlib,sys\nsys.stdout.buffer.write(pathlib.Path(os.environ["RTK_REPLAY_STDOUT"]).read_bytes())\nsys.stderr.buffer.write(pathlib.Path(os.environ["RTK_REPLAY_STDERR"]).read_bytes())\nsys.exit(int(os.environ["RTK_REPLAY_STATUS"]))\n');fake.chmod(0o755)
 env=os.environ.copy();env.update({'PATH':str(ROOT/'fakebin')+':/usr/bin:/bin','RTK_REPLAY_STDOUT':c['stdout_file'],'RTK_REPLAY_STDERR':c['stderr_file'],'RTK_REPLAY_STATUS':str(c['status'])})
 p=subprocess.run(['/usr/bin/python3',str(SCRIPTS/'exact_routes.py'),tool,*args],cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10)
 out_file=ROOT/'frozen_replay'/f'{c["name"]}_stdout.bin';err_file=ROOT/'frozen_replay'/f'{c["name"]}_stderr.bin';out_file.parent.mkdir(parents=True,exist_ok=True);out_file.write_bytes(p.stdout);err_file.write_bytes(p.stderr)
 replays.append({'case':c['name'],'status':p.returncode,'status_matches':p.returncode==c['status'],'stdout_exact':exact_routes.expand(p.stdout)==base64.b64decode(c['stdout_b64']),'stderr_exact':exact_routes.expand(p.stderr)==base64.b64decode(c['stderr_b64']),'stdout_bytes':len(p.stdout),'stderr_bytes':len(p.stderr),'stdout_file':str(out_file),'stderr_file':str(err_file),'stdout_sha256':hashlib.sha256(p.stdout).hexdigest(),'stderr_sha256':hashlib.sha256(p.stderr).hexdigest(),'stdout_b64':base64.b64encode(p.stdout).decode(),'stderr_b64':base64.b64encode(p.stderr).decode()})
# Current source digests pin which implementation this run inspected.
import hashlib as hl
hashes={name:hl.sha256((SCRIPTS/name).read_bytes()).hexdigest() for name in ['prefix_output.py','native_routes.py','cpp_routes.py','exact_routes.py','package_routes.py','hook.py']}
result={'method':'No native commands executed; frozen outputs from run_verify.py replayed through current codec/adapter. Additional literal and nested payload checks are in-memory byte tests.','source_sha256':hashes,'stream_checks':checks,'raw_literal_control_checks':raw_checks,'nested_cross_kind':nested,'adapter_replays':replays}
(ROOT/'verification.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'verification':str(ROOT/'verification.json'),'stream_failures':[x for x in checks if not(x['family_expand_exact'] and x['exact_routes_expand_exact'])],'raw_failures':[x['name'] for x in raw_checks if not all(y['family_roundtrip'] and y['exact_routes_roundtrip'] and y['package_decoder_roundtrip'] for y in x['families'].values())],'nested':nested,'replay_failures':[x['case'] for x in replays if not(x['status_matches'] and x['stdout_exact'] and x['stderr_exact'])]},indent=2))
