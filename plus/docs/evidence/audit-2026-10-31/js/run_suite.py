import hashlib, json, os, re, subprocess
from pathlib import Path

ROOT=Path("/tmp/rtk-luna-js")
OUT=Path("~/.codex/skills/.issues/rtk-audit-2026-10-31/js")
ROOT.mkdir(parents=True, exist_ok=True)
(ROOT/"src").mkdir(exist_ok=True)
def put(name, content): (ROOT/name).write_text(content)
put("package.json", json.dumps({"name":"rtk-fixture","version":"1.0.0","private":True,"scripts":{"build":"node build.js","fail":"node fail.js"}}))
put("build.js", 'for(let i=1;i<=9;i++) console.log(`asset module-${i}.js emitted successfully (${i*137} bytes)`); console.log("Build completed with 9 assets and 0 warnings.");\n')
put("fail.js", 'console.error("Build failed: fixture module cannot resolve ./missing-dependency"); console.error("  at compile (/synthetic/project/src/index.js:17:9)"); process.exit(7);\n')
put("tsconfig.json", json.dumps({"compilerOptions":{"strict":True,"target":"ES2020","module":"commonjs","skipLibCheck":True},"include":["src/bad.ts"]}))
put("src/bad.ts", 'export const count: number = "not a number";\nexport function greet(name: string): string { return name + missingName; }\n')
put("src/clean.ts", "export const count: number = 3;\n")
put("eslint.config.mjs", 'export default [{files:["**/*.js"],languageOptions:{ecmaVersion:2022,globals:{console:"readonly"}},rules:{"no-unused-vars":"warn","no-undef":"error","semi":["error","always"]}}];\n')
put("src/lint-warning.js", 'const unused = 1;\nconsole.log("warning fixture");\n')
put("src/lint-error.js", 'console.log(unknownGlobal)\n')
put("src/lint-clean.js", 'console.log("clean");\n')
put("src/unformatted.js", 'const total=1; console.log(total);\n')

cases=[
 ("npm-build", ["npm","run","build"], ["rtk","npm","run","build"], ["asset module-1.js emitted","Build completed"], 0),
 ("npm-script-failure", ["npm","run","fail"], ["rtk","npm","run","fail"], ["Build failed:","/synthetic/project/src/index.js:17:9"], 7),
 ("tsc-multiple-diagnostics", ["tsc","--noEmit","--pretty","false","-p","tsconfig.json"], ["rtk","tsc","--noEmit","--pretty","false","-p","tsconfig.json"], ["TS2322","TS2304","missingName"], 1),
 ("tsc-clean", ["tsc","--ignoreConfig","--noEmit","--strict","--pretty","false","src/clean.ts"], ["rtk","tsc","--ignoreConfig","--noEmit","--strict","--pretty","false","src/clean.ts"], [], 0),
 ("eslint-mixed", ["eslint","src/lint-warning.js","src/lint-error.js","--format","stylish"], ["rtk","lint","src/lint-warning.js","src/lint-error.js"], ["no-undef","no-unused-vars","Missing semicolon"], 1),
 ("eslint-warning-only", ["eslint","src/lint-warning.js","--format","stylish"], ["rtk","lint","src/lint-warning.js"], ["no-unused-vars","1 warning"], 0),
 ("eslint-json-machine-output", ["eslint","src/lint-error.js","--format","json"], ["rtk","lint","src/lint-error.js","--format","json"], ["filePath","ruleId","errorCount"], 1),
 ("prettier-pass", ["prettier","--check","src/lint-clean.js"], ["rtk","prettier","--check","src/lint-clean.js"], ["All matched files use Prettier code style"], 0),
 ("prettier-failure", ["prettier","--check","src/unformatted.js"], ["rtk","prettier","--check","src/unformatted.js"], ["Code style issues found","src/unformatted.js"], 1),
 ("shell-pipeline-status", ["sh","-c","printf 'one\\ntwo\\n' | wc -l; printf 'pipeline-exit=%s\\n' \"$?\"; exit 7"], ["rtk","run","sh","-c","printf 'one\\ntwo\\n' | wc -l; printf 'pipeline-exit=%s\\n' \"$?\"; exit 7"], ["pipeline-exit=0"], 7),
 ("shell-pipefail", ["bash","-o","pipefail","-c","false | cat"], ["rtk","run","bash","-o","pipefail","-c","false | cat"], [], 1),
]
ansi=re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
def run(argv, markers):
 p=subprocess.run(argv,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env={**os.environ,"npm_config_offline":"true","NO_COLOR":"1"})
 norm=ansi.sub("",p.stdout+p.stderr).replace("\r\n","\n")
 return {"exit":p.returncode,"bytes":len(norm.encode()),"sha256":hashlib.sha256(norm.encode()).hexdigest(),"first_line":norm.splitlines()[0] if norm.splitlines() else "","markers":{m:(m in norm) for m in markers}}
results=[]
for name,native,wrapped,markers,expected in cases:
 row={"case":name,"expected_exit":expected}
 for mode,argv in (("direct",native),("rtk",wrapped)): row[mode]=run(argv,markers)
 results.append(row)
OUT.mkdir(parents=True,exist_ok=True)
(OUT/"results.json").write_text(json.dumps({"rtk_version":subprocess.run(["rtk","--version"],text=True,capture_output=True).stdout.strip(),"case_count":len(results),"fixture_root":str(ROOT),"cases":results},indent=2)+"\n")
print(json.dumps({"cases":len(results),"results":str(OUT/"results.json"),"exits_ok":all(r[m]["exit"]==r["expected_exit"] for r in results for m in ("direct","rtk")),"cases_summary":[{"case":r["case"],"direct_exit":r["direct"]["exit"],"rtk_exit":r["rtk"]["exit"],"direct_bytes":r["direct"]["bytes"],"rtk_bytes":r["rtk"]["bytes"]} for r in results]},indent=2))
