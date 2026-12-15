"""Recompute candidate codec/token comparisons from persisted Bun streams only; runs no Bun commands."""
from pathlib import Path
import base64,json,subprocess
import sys
root=Path(__file__).resolve().parent; p=root/'audit.json'; d=json.loads(p.read_text())
sys.path.insert(0,'~/.codex/skills/rtk/scripts')
import package_routes
py=Path('/tmp/rtk-token-measure-venv/bin/python')
enc=py.is_file() and subprocess.run([str(py),'-c','import tiktoken'],capture_output=True).returncode==0
rows=[]
for r in d['native_commands']:
    so=base64.b64decode(r['stdout_b64']); se=base64.b64decode(r['stderr_b64'])
    co=package_routes.compact(so); ce=package_routes.compact(se)
    item={'name':r['name'],'native_stdout_b64':r['stdout_b64'],'native_stderr_b64':r['stderr_b64'],
          'candidate_stdout_b64':base64.b64encode(co).decode(),'candidate_stderr_b64':base64.b64encode(ce).decode(),
          'stdout_roundtrip':package_routes.expand(co)==so,'stderr_roundtrip':package_routes.expand(ce)==se,
          'native_bytes':len(so)+len(se),'candidate_bytes':len(co)+len(ce)}
    if enc:
        code='import json,sys,tiktoken; e=tiktoken.get_encoding("o200k_base"); d=json.load(sys.stdin); print(json.dumps({"native_stdout":len(e.encode(d["a"])),"native_stderr":len(e.encode(d["b"])),"candidate_stdout":len(e.encode(d["c"])),"candidate_stderr":len(e.encode(d["d"]))}))'
        v=subprocess.run([str(py),'-c',code],input=json.dumps({'a':so.decode('utf8','replace'),'b':se.decode('utf8','replace'),'c':co.decode('utf8','replace'),'d':ce.decode('utf8','replace')}),capture_output=True,text=True)
        if v.returncode==0:item['o200k_base_tokens']=json.loads(v.stdout)
    rows.append(item)
d['codec_probes']=rows
d['summary']['native_command_count']=len(d['native_commands'])
d['summary']['status_expectations_met']=all(r.get('status_matches_expectation',True) for r in d['native_commands'])
d['summary']['all_candidate_codec_roundtrips']=all(r['stdout_roundtrip'] and r['stderr_roundtrip'] for r in rows)
d['summary']['o200k_base_tokenizer_available']=enc
p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'count':len(rows),'all_lossless':d['summary']['all_candidate_codec_roundtrips'],'tokenizer':enc,
                  'all_byte_equal':all(r['native_bytes']==r['candidate_bytes'] for r in rows),
                  'total_native_tokens':sum(sum(x[k] for k in ['native_stdout','native_stderr']) for r in rows for x in [r['o200k_base_tokens']]),
                  'total_candidate_tokens':sum(sum(x[k] for k in ['candidate_stdout','candidate_stderr']) for r in rows for x in [r['o200k_base_tokens']])},indent=2))
