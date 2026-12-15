#!/usr/bin/env python3
"""Bounded, local-only RTK CLI preservation audit. No external network or project edits."""
import json, os, re, shutil, subprocess, tempfile, threading, time, zipfile, tarfile
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RTK = '/opt/homebrew/bin/rtk'
OUT = Path('~/.codex/skills/.issues/rtk-audit-2026-10-31/cli')
TMP = Path('/tmp/rtk-luna-cli')
ANSI = re.compile(rb'\x1b\[[0-?]*[ -/]*[@-~]')

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/ok.json': status, body, typ = 200, b'{"items":[{"id":17,"label":"KEEP_JSON_MARKER"}],"count":1}\n', 'application/json'
        elif self.path == '/missing': status, body, typ = 404, b'{"error":"KEEP_404_MARKER","code":404}\n', 'application/json'
        elif self.path == '/text': status, body, typ = 200, b'KEEP_TEXT_MARKER\nsecond-line\n', 'text/plain'
        elif self.path == '/bad.json': status, body, typ = 200, b'{"ok":true,\nBROKEN_JSON_MARKER\n', 'application/json'
        else: status, body, typ = 418, b'{"error":"KEEP_UNKNOWN_PATH"}\n', 'application/json'
        self.send_response(status); self.send_header('Content-Type', typ); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *args): pass

def run(argv, cwd=None, env=None, stdin=None, timeout=10):
    try:
        p = subprocess.run(argv, cwd=cwd, env=env, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        so, se = p.stdout, p.stderr
        return {'argv': list(map(str, argv)), 'exit': p.returncode, 'stdout': so.decode('utf-8','backslashreplace'), 'stderr': se.decode('utf-8','backslashreplace'), 'stdout_bytes_ansi_stripped': len(ANSI.sub(b'',so)), 'stderr_bytes_ansi_stripped': len(ANSI.sub(b'',se))}
    except Exception as e:
        return {'argv': list(map(str, argv)), 'exit': None, 'stdout':'', 'stderr': repr(e), 'stdout_bytes_ansi_stripped':0, 'stderr_bytes_ansi_stripped':len(repr(e))}

def rewrite(raw):
    r=run([RTK,'rewrite',raw])
    return {'exit':r['exit'], 'rewrite':r['stdout'].strip(), 'stderr':r['stderr'].strip(), 'classification': ('rewritten' if r['exit'] in (0,3) else 'no_supported_hook_route' if r['exit']==1 else 'deny_or_error')}

def case(name, native, wrapped=None, cwd=None, env=None, stdin=None, route=None, note=''):
    n=run(native,cwd,env,stdin)
    w=run(wrapped,cwd,env,stdin) if wrapped else None
    return {'case':name,'native':n,'rtk':w,'hook_route':route,'same_exit': bool(w and n['exit']==w['exit']),'same_stdout':bool(w and n['stdout']==w['stdout']),'note':note}

server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
base=f'http://127.0.0.1:{server.server_port}'
rows=[]
try:
  with tempfile.TemporaryDirectory(prefix='fixture-',dir=str(TMP)) as td:
    root=Path(td)
    j=root/'data.json'; j.write_text('{"items":[{"id":17,"label":"KEEP_JSON_MARKER"}],"count":1}\n')
    badj=root/'bad.json'; badj.write_text('{"ok":true,\nBROKEN_JSON_MARKER\n')
    a=root/'a.txt'; b=root/'b.txt'; a.write_text('alpha\nREMOVE_MARKER\ngamma\n'); b.write_text('alpha\nADD_MARKER\ngamma\n')
    txt=root/'pipe.txt'; txt.write_text('alpha\nalpha\nbeta\nbeta\nbeta\nKEEP_PIPE_MARKER\n')
    (root/'probe.sh').write_text('#!/bin/sh\necho KEEP_SHELLCHECK_MARKER\n')
    # archive listings are generated and inspected only in this temp fixture.
    with tarfile.open(root/'sample.tar','w') as tf: tf.add(txt,arcname='odd name.txt')
    with zipfile.ZipFile(root/'sample.zip','w') as zf: zf.write(txt,'odd name.txt')
    host=base
    # JSON command output: direct jq, RTK JSON formatter, malformed input behavior.
    rows.append(case('jq_compact_json',['jq','-c','.',str(j)],[RTK,'jq','-c','.',str(j)],route=rewrite(f'jq -c . {j}'),note='Compare valid compact JSON and preserve marker/value.'))
    # Explicit formatter output compared with exact file contents.
    rows.append(case('rtk_json_document',['cat',str(j)],[RTK,'json',str(j)],route=rewrite(f'rtk json {j}'),note='Explicit formatter compared with exact file contents; check valid JSON and extra framing.'))
    rows.append(case('jq_malformed',["jq",'.',str(badj)], [RTK,'jq','.',str(badj)],route=rewrite(f'jq . {badj}'),note='Malformed JSON diagnostic/exit semantics.'))
    # curl's RTK wrapper can emit compact schema summaries; include body-bearing and error paths.
    for suffix, flags in [('success_json',['-sS']),('success_body',['-sS']),('http_404',['-sS','-w','\\nHTTP_CODE:%{http_code}']),('http_404_fail',['-sS','-f']),('malformed_json',['-sS'])]:
        path={'success_json':'/ok.json','success_body':'/text','http_404':'/missing','http_404_fail':'/missing','malformed_json':'/bad.json'}[suffix]
        nargv=['curl',*flags,f'{host}{path}']
        wargv=[RTK,'curl',*flags,f'{host}{path}']
        rows.append(case('curl_'+suffix,nargv,wargv,route=rewrite('curl '+' '.join(flags)+f' {host}{path}'),note='Local-only HTTP fixture; marker/body/status checks.'))
    # Local archive metadata/listing commands. No wrapper expected unless rewrite confirms one.
    for tool, args in [('tar',['-tvf',str(root/'sample.tar')]),('unzip',['-l',str(root/'sample.zip')]),('zipinfo',['-l',str(root/'sample.zip')])]:
        if shutil.which(tool):
            raw=' '.join([tool,*args]); rt=rewrite(raw)
            wrapped=[RTK,tool,*args] if rt['classification']=='rewritten' else [RTK,'bypass',tool,*args]
            rows.append(case(tool+'_listing',[tool,*args],wrapped,route=rt,note='Listing only; check member path and size/count metadata.'))
    # diff: RTK condenses hunks; verify markers retained, compare status and supported behavior.
    raw=f'diff -u {a} {b}'; rows.append(case('diff_unified',['diff','-u',str(a),str(b)],[RTK,'diff',str(a),str(b)],route=rewrite(raw),note='Distinct removed/added markers and exit status.'))
    rows.append(case('diff_unified_verified_bypass',['diff','-u',str(a),str(b)],[RTK,'bypass','diff','-u',str(a),str(b)],route=rewrite(raw),note='Exact-output recovery path checked against native diff.'))
    # exact text pipelines are deliberately run unchanged via bypass; exercise common filtering semantics.
    for name, script in [('sed','sed -n "2,6p" pipe.txt'),('awk','awk \'{print NR ":" $0}\' pipe.txt'),('sort_uniq','sort pipe.txt | uniq -c | sort -nr'),('sort_count','sort pipe.txt | uniq -c')]:
        raw=f"cd {root} && {script}"
        rt=rewrite(raw)
        rows.append(case(name,['/bin/sh','-c',script], [RTK,'bypass','sh','-c',script],cwd=root,route=rt,note='Pipeline semantics and marker retention; no RTK filter expected unless hook route says otherwise.'))
    # Environment is deliberately allowlisted at process level; never enumerate host environment.
    selected_env={'RTK_SAFE_A':'KEEP_SAFE_ENV_A','RTK_SAFE_B':'KEEP_SAFE_ENV_B'}
    rows.append(case('selected_environment',['/usr/bin/env'],[RTK,'env','-f','RTK_SAFE_'],env=selected_env,route=rewrite('env'),note='Controlled process environment contains only two synthetic allowlisted variables.'))
    # Optional tools, all against disposable local fixture.
    if shutil.which('shellcheck'):
        rows.append(case('shellcheck_synthetic',['shellcheck','-f','json',str(root/'probe.sh')],[RTK,'shellcheck','-f','json',str(root/'probe.sh')],route=rewrite(f'shellcheck -f json {root}/probe.sh'),note='Structured diagnostic JSON compared through RTK shellcheck wrapper.'))
    else: rows.append({'case':'shellcheck_synthetic','availability':'not_installed','hook_route':rewrite('shellcheck -f json /tmp/probe.sh')})
    if shutil.which('make'):
        (root/'Makefile').write_text('all:\n\t@printf "KEEP_MAKE_MARKER\\n"\n\nfail:\n\t@printf "KEEP_MAKE_ERROR_MARKER\\n" >&2; exit 7\n')
        rows.append(case('make_dry_run',['make','-n','all'],[RTK,'make','-n','all'],cwd=root,route=rewrite(f'cd {root} && make -n all'),note='Dry run only; preserve recipe and exit status.'))
        rows.append(case('make_failure',['make','fail'],[RTK,'make','fail'],cwd=root,route=rewrite(f'cd {root} && make fail'),note='Synthetic nonzero diagnostic and status; no external mutation.'))
    else: rows.append({'case':'make','availability':'not_installed','hook_route':rewrite('make -n')})
finally:
    server.shutdown(); server.server_close(); thread.join(timeout=2)

# For every case add explicit preservation and parse probes. Marker checks focus on useful semantic tokens.
for row in rows:
    payload=(row.get('native',{}).get('stdout','')+'\n'+row.get('native',{}).get('stderr','')+'\n'+(row.get('rtk') or {}).get('stdout','')+'\n'+(row.get('rtk') or {}).get('stderr',''))
    row['rtk_stdout_json_parseable']=False
    out=(row.get('rtk') or {}).get('stdout','').strip()
    if out:
        try: json.loads(out); row['rtk_stdout_json_parseable']=True
        except Exception: pass
    row['marker_tokens']=[m for m in ['KEEP_JSON_MARKER','KEEP_404_MARKER','KEEP_TEXT_MARKER','BROKEN_JSON_MARKER','ADD_MARKER','REMOVE_MARKER','KEEP_PIPE_MARKER','KEEP_SAFE_ENV_A','KEEP_SAFE_ENV_B','odd name.txt','KEEP_SHELLCHECK_MARKER','KEEP_MAKE_MARKER','KEEP_MAKE_ERROR_MARKER'] if m in payload]
    marker_set=['KEEP_JSON_MARKER','KEEP_404_MARKER','KEEP_TEXT_MARKER','BROKEN_JSON_MARKER','ADD_MARKER','REMOVE_MARKER','KEEP_PIPE_MARKER','KEEP_SAFE_ENV_A','KEEP_SAFE_ENV_B','odd name.txt','KEEP_SHELLCHECK_MARKER','KEEP_MAKE_MARKER','KEEP_MAKE_ERROR_MARKER']
    native_text=row.get('native',{}).get('stdout','')+'\n'+row.get('native',{}).get('stderr','')
    rtk_text=(row.get('rtk') or {}).get('stdout','')+'\n'+(row.get('rtk') or {}).get('stderr','')
    row['native_marker_tokens']=[m for m in marker_set if m in native_text]
    row['rtk_marker_tokens']=[m for m in marker_set if m in rtk_text]
    row['missing_marker_tokens']=[m for m in row['native_marker_tokens'] if m not in row['rtk_marker_tokens']]
    row['same_stderr']=bool(row.get('rtk') and row['native']['stderr']==row['rtk']['stderr'])
    row['ansi_stripped_byte_delta']=(row.get('rtk') or {}).get('stdout_bytes_ansi_stripped',0)-row.get('native',{}).get('stdout_bytes_ansi_stripped',0)

rewrites=[]
for raw in ['jq -c . /tmp/example.json','curl -sS http://127.0.0.1:9/x','tar -tvf /tmp/x.tar','unzip -l /tmp/x.zip','diff -u /tmp/a /tmp/b','sed -n 1,2p /tmp/x','awk {print} /tmp/x','sort /tmp/x | uniq -c','env','shellcheck -f json /tmp/x.sh','make -n']:
    rewrites.append({'command':raw,**rewrite(raw)})
result={'rtk_version':run([RTK,'--version'])['stdout'].strip(),'hook_config':'~/.codex/hooks.json (PreToolUse matcher Bash -> /opt/homebrew/bin/rtk hook codex)','scope':'synthetic files and ephemeral localhost HTTP only; no external network, installs, host environment dump, or project mutation','cases':rows,'hook_rewrite_routes':rewrites}
OUT.mkdir(parents=True,exist_ok=True)
(OUT/'results.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'results_path':str(OUT/'results.json'),'case_count':len(rows),'rewrite_count':len(rewrites),'server_shutdown':True},indent=2))
