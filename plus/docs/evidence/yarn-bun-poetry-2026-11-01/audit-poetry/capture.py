#!/usr/bin/env python3
import base64, json, os, pathlib, subprocess, sys, time
root=pathlib.Path(__file__).resolve().parent
name=sys.argv[1]
cwd=sys.argv[2]
argv=sys.argv[3:]
env=os.environ.copy()
try:
 p=subprocess.run(argv,cwd=cwd,env=env,capture_output=True,timeout=600)
 row={"name":name,"argv":argv,"cwd":cwd,"env_overrides":{k:v for k,v in os.environ.items() if k in {"UV_TOOL_DIR","UV_CACHE_DIR","UV_NO_CONFIG","POETRY_CONFIG_DIR","POETRY_CACHE_DIR","VIRTUAL_ENV","PYTHONNOUSERSITE","PYTEST_DISABLE_PLUGIN_AUTOLOAD","PYTEST_ADDOPTS","RUFF_CACHE_DIR","RTK_POETRY_AUDIT_VALUE"}},"returncode":p.returncode,"stdout_base64":base64.b64encode(p.stdout).decode(),"stderr_base64":base64.b64encode(p.stderr).decode(),"stdout_text":p.stdout.decode("utf-8","backslashreplace"),"stderr_text":p.stderr.decode("utf-8","backslashreplace"),"captured_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())}
 print(p.stdout.decode("utf-8","backslashreplace"),end="")
 print(p.stderr.decode("utf-8","backslashreplace"),end="",file=sys.stderr)
except Exception as e:
 row={"name":name,"argv":argv,"cwd":cwd,"returncode":None,"exception":repr(e),"stdout_base64":"","stderr_base64":"","stdout_text":"","stderr_text":repr(e),"captured_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())}
with (root/"audit.jsonl").open("a") as f: f.write(json.dumps(row,ensure_ascii=False)+"\n")
(root/(name+".stdout")).write_bytes(base64.b64decode(row["stdout_base64"]))
(root/(name+".stderr")).write_bytes(base64.b64decode(row["stderr_base64"]))
(root/(name+".argv.json")).write_text(json.dumps({"argv":argv,"cwd":cwd,"returncode":row["returncode"]},indent=2))
if row["returncode"] is None: sys.exit(127)
sys.exit(row["returncode"])
