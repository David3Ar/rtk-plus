#!/usr/bin/env python3
"""Paired, bounded Java/C/C++/make RTK output audit using synthetic fixtures."""
import json, os, re, shlex, shutil, subprocess, time
from pathlib import Path

ROOT = Path('/tmp/rtk-luna-native')
FIX = ROOT / 'fixtures'
OUT = Path('~/.codex/skills/.issues/rtk-audit-2026-10-31/native')
ANSI = re.compile(rb'\x1b\[[0-?]*[ -/]*[@-~]')
CAP = 12000
TIMEOUT = 15

def put(name, src):
    p = FIX / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(src)
    return str(p)

def run(argv, cwd):
    start = time.time()
    try:
        p = subprocess.run(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=TIMEOUT, env={**os.environ, 'NO_COLOR':'1', 'TERM':'dumb'})
        raw, code, timed = p.stdout, p.returncode, False
        # Shell commands conventionally expose a signal as 128 + signal. Normalize
        # Python's negative subprocess representation to that portable shell code.
        if code < 0:
            code = 128 + (-code)
    except subprocess.TimeoutExpired as e:
        raw = (e.stdout or b'') + b'\n[TIMEOUT]\n'
        code, timed = 124, True
    clean = ANSI.sub(b'', raw)
    return {'argv': argv, 'exit_code': code, 'timed_out': timed,
            'output_truncated': len(clean) > CAP,
            'output': clean[:CAP].decode('utf-8', 'replace'),
            'ansi_stripped_bytes': len(clean), 'elapsed_ms': round((time.time()-start)*1000)}

def both(name, cwd, native, wrapper, markers):
    n, w = run(native, cwd), run(wrapper, cwd)
    return {'name':name, 'cwd':str(cwd), 'native':n, 'wrapper':w,
            'wrapper_name': ' '.join(wrapper[:2]) if wrapper[0] == 'rtk' else 'native',
            'exit_codes_match':n['exit_code']==w['exit_code'],
            'native_markers':{m:m in n['output'] for m in markers},
            'wrapper_markers':{m:m in w['output'] for m in markers}}

def main():
    shutil.rmtree(FIX, ignore_errors=True); FIX.mkdir(parents=True)
    OUT.mkdir(parents=True, exist_ok=True)
    cases=[]
    java = shutil.which('java'); javac=shutil.which('javac')
    if java and javac:
        j=FIX/'java'; j.mkdir()
        put('java/CompilePass.java','public class CompilePass { public static void main(String[] a) { System.out.println("JAVA_PASS_MARKER"); } }\n')
        put('java/TypeError.java','public class TypeError { static int value = "JAVA_TYPE_MARKER"; }\n')
        put('java/SyntaxError.java','public class SyntaxError { public static void main(String[] a) { System.out.println("JAVA_SYNTAX_MARKER") } }\n')
        put('java/RunPass.java','public class RunPass { public static void main(String[] a) { System.out.println("JAVA_RUN_MARKER"); } }\n')
        put('java/RunException.java','public class RunException { public static void main(String[] a) { throw new IllegalStateException("JAVA_EXCEPTION_MARKER"); } }\n')
        prep = subprocess.run([javac,'RunPass.java','RunException.java'],cwd=j,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=TIMEOUT)
        if prep.returncode:
            raise RuntimeError('Java fixture preparation failed: '+prep.stdout.decode('utf-8','replace'))
        for name, file, marks in [
            ('javac_compile_pass','CompilePass.java',['JAVA_PASS_MARKER']),
            ('javac_type_error','TypeError.java',['JAVA_TYPE_MARKER','incompatible types']),
            ('javac_syntax_error','SyntaxError.java',['JAVA_SYNTAX_MARKER','; expected']),
        ]:
            cases.append(both(name,j,[javac,file],['rtk','err',javac,file],marks))
        cases.append(both('java_main_pass',j,[java,'-cp','.', 'RunPass'],['rtk','test',java,'-cp','.', 'RunPass'],['JAVA_RUN_MARKER']))
        cases.append(both('java_runtime_exception',j,[java,'-cp','.', 'RunException'],['rtk','err',java,'-cp','.', 'RunException'],['JAVA_EXCEPTION_MARKER','IllegalStateException']))
    else:
        cases.append({'name':'java_toolchain','skipped':True,'reason':'java/javac not found on PATH; narrowly checked asdf shims only'})

    gcc=shutil.which('gcc')
    if gcc:
        c=FIX/'c'; c.mkdir()
        put('c/warning.c','int main(void) { int C_WARNING_MARKER = 7; return 0; }\n')
        put('c/error.c','int main(void) { return C_ERROR_MARKER; }\n')
        put('c/pass.c','#include <stdio.h>\nint main(void) { puts("C_PASS_MARKER"); return 0; }\n')
        cases.append(both('gcc_warning',c,[gcc,'-Wall','-Wextra','-Wunused-variable','-fsyntax-only','warning.c'],['rtk','err',gcc,'-Wall','-Wextra','-Wunused-variable','-fsyntax-only','warning.c'],['C_WARNING_MARKER','warning:']))
        cases.append(both('gcc_compile_error',c,[gcc,'-fsyntax-only','error.c'],['rtk','err',gcc,'-fsyntax-only','error.c'],['C_ERROR_MARKER','error:']))
        cases.append(both('gcc_success',c,[gcc,'-o','pass','pass.c'],['rtk','err',gcc,'-o','pass','pass.c'],['C_PASS_MARKER']))

    cpp=shutil.which('clang++') or shutil.which('g++')
    if cpp:
        cc=FIX/'cpp'; cc.mkdir()
        put('cpp/template.cpp','#include <iostream>\ntemplate<class T> T CPP_TEMPLATE_MARKER(T x) { return x; }\nint main(){ std::cout << CPP_TEMPLATE_MARKER(13) << "\\n"; }\n')
        put('cpp/type.cpp','int main(){ int CPP_TYPE_MARKER = "wrong"; return CPP_TYPE_MARKER; }\n')
        put('cpp/link.cpp','extern int CPP_LINK_MARKER(); int main(){ return CPP_LINK_MARKER(); }\n')
        put('cpp/assert.cpp','#include <cassert>\nint main(){ assert(false && "CPP_ASSERT_MARKER"); }\n')
        cases.append(both('cpp_template_success',cc,[cpp,'-std=c++17','-o','template','template.cpp'],['rtk','err',cpp,'-std=c++17','-o','template','template.cpp'],['CPP_TEMPLATE_MARKER']))
        cases.append(both('cpp_type_error',cc,[cpp,'-std=c++17','-fsyntax-only','type.cpp'],['rtk','err',cpp,'-std=c++17','-fsyntax-only','type.cpp'],['CPP_TYPE_MARKER','error:']))
        cases.append(both('cpp_linker_error',cc,[cpp,'-std=c++17','-o','link','link.cpp'],['rtk','err',cpp,'-std=c++17','-o','link','link.cpp'],['CPP_LINK_MARKER','undefined']))
        cases.append(both('cpp_assert_compile_success',cc,[cpp,'-std=c++17','-o','assert','assert.cpp'],['rtk','err',cpp,'-std=c++17','-o','assert','assert.cpp'],['CPP_ASSERT_MARKER']))
        if (cc/'assert').exists():
            cases.append(both('cpp_assert_execution',cc,['./assert'],['rtk','test','./assert'],['CPP_ASSERT_MARKER']))

    make=shutil.which('make')
    if make:
        mk=FIX/'make'; mk.mkdir()
        put('make/Makefile','all:\n\t@printf "MAKE_PASS_MARKER\\n"\nbad:\n\t@printf "MAKE_FAIL_MARKER\\n" >&2; false\n')
        cases.append(both('make_success',mk,[make,'all'],['rtk','err',make,'all'],['MAKE_PASS_MARKER']))
        cases.append(both('make_failure',mk,[make,'bad'],['rtk','err',make,'bad'],['MAKE_FAIL_MARKER']))

    # Availability and resolved hook decision are evidence about coverage, not output-filter tests.
    availability={x:shutil.which(x) for x in ['java','javac','mvn','gradle','gcc','clang','clang++','cmake','make','ctest']}
    hook_probes=[]
    for command in ['javac Example.java','java Example','gcc -Wall x.c','clang++ x.cpp','cmake --build .','make','ctest --output-on-failure']:
        p=run(['rtk','pipeline','explain','--agent','codex','--tool','Bash','--command',command],ROOT)
        hook_probes.append({'command':command,'exit_code':p['exit_code'],'output':p['output']})
    result={'suite':'java-c-cpp-bounded-output-audit','rtk_version':run(['rtk','--version'],ROOT)['output'].strip(),
            'availability':availability,'hook_route_probes':hook_probes,'cases':cases}
    (OUT/'results.json').write_text(json.dumps(result,indent=2)+'\n')

if __name__ == '__main__': main()
