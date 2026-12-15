"""Synthetic GCC/CMake/CTest integration with frozen, exact per-stream checks.

Usage: python3 cmake_checks.py [EVIDENCE_DIRECTORY]
Requires CMake/CTest and an actual GNU C++ compiler; optional tiktoken counts.
"""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

import exact_routes
import hook


def check_cmake(evidence=None):
    if not all(shutil.which(tool) for tool in ["cmake", "ctest"]):
        print("SKIP: CMake/CTest unavailable")
        return
    candidates = ["g++", *sorted({p.name for directory in os.get_exec_path() if directory
                                 for p in Path(directory).glob("g++-[0-9]*")})]
    compiler = next((name for name in candidates if shutil.which(name) and b"clang" not in
                     subprocess.run([name, "--version"], capture_output=True).stdout.lower()), None)
    if not compiler:
        print("SKIP: real GNU C++ compiler unavailable")
        return
    if evidence:
        evidence = Path(evidence)
        evidence.mkdir(parents=True, exist_ok=True)
    try:
        import tiktoken
        tokenizer = tiktoken.get_encoding("o200k_base")
    except ImportError:
        tokenizer = None
    rows = []
    with tempfile.TemporaryDirectory(prefix="rtk-cmake-check-") as directory:
        root = Path(directory)
        source = root / "project with spaces/long_directory/compiler_diagnostic_examples"
        source.mkdir(parents=True)
        build = root / "build"
        env = {**os.environ, "NO_COLOR": "1", "RTK_DISABLED": "1", "CLICOLOR": "0"}

        def run(name, args, expected):
            original = subprocess.run(args, cwd=root, env=env, capture_output=True, timeout=60)
            assert original.returncode == expected, (name, original)
            # Replay only this synthetic execution's frozen streams, never a user build/test.
            with tempfile.TemporaryDirectory(dir=root) as temporary:
                replay = Path(temporary)
                shim = replay / args[0]
                shim.write_text(f"#!{sys.executable}\nimport os\n"
                                f"os.write(1,{original.stdout!r})\nos.write(2,{original.stderr!r})\n"
                                f"raise SystemExit({original.returncode})\n")
                shim.chmod(0o755)
                command = shlex.join(args)
                output = hook.process({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                       "permission_mode": "default", "tool_input": {"command": command}})
                rewritten = output.get("hookSpecificOutput", {}).get("updatedInput", {}).get("command", command)
                filtered = subprocess.run(shlex.split(rewritten), cwd=root,
                                          env={**env, "PATH": str(replay) + os.pathsep + env["PATH"]},
                                          capture_output=True, timeout=30)
            assert filtered.returncode == original.returncode, name
            for stream in ["stdout", "stderr"]:
                raw, packed = getattr(original, stream), getattr(filtered, stream)
                assert exact_routes.expand(packed) == raw, (name, stream)
                if rewritten == command:
                    assert packed == raw, (name, "native interface")
                if evidence:
                    for label, result in [("native", original), ("filtered", filtered)]:
                        (evidence / f"{name}.{label}.{stream}").write_bytes(getattr(result, stream))
            tokens = None
            if tokenizer:
                counts = [sum(len(tokenizer.encode(s.decode(), disallowed_special=()))
                              for s in [p.stdout, p.stderr]) for p in [original, filtered]]
                tokens = dict(native=counts[0], filtered=counts[1],
                              percent=round(100 * (1 - counts[1] / counts[0]), 2) if counts[0] else 0)
            rows.append(dict(case=name, command=args, exit=expected, routed=rewritten != command, tokens=tokens))
            print(f"PASS: {name}: exact stdout/stderr roundtrip, exit {expected}; {tokens}", flush=True)
            return original

        (source / "main.cpp").write_text(
            '#include <cstdio>\nint main(int argc,char** argv){\n'
            'if(argc>1 && argv[1][0]==\'f\'){std::fprintf(stderr,"ASSERT_FAILURE_MARKER\\n");return 1;}\n'
            'if(argc>1 && argv[1][0]==\'s\'){std::puts("SKIP_REASON_MARKER");return 77;}\nreturn 0;}\n'
            + "\n".join(f"void warning_{i}() {{ int unused_{i}; }}" for i in range(30)))
        (source / "CMakeLists.txt").write_text(
            'cmake_minimum_required(VERSION 3.20)\nproject(RtkFixture LANGUAGES CXX)\n'
            'message(WARNING "CONFIG_WARNING_MARKER")\n'
            'add_executable(fixture main.cpp)\ntarget_compile_options(fixture PRIVATE -Wall)\nenable_testing()\n'
            + "\n".join(f"add_test(NAME descriptive_successful_test_identity_number_{i:02d} COMMAND fixture pass)"
                        for i in range(30))
            + '\nadd_test(NAME failure_identity COMMAND fixture fail)\n'
            'add_test(NAME skipped_identity COMMAND fixture skip)\n'
            'set_tests_properties(skipped_identity PROPERTIES SKIP_RETURN_CODE 77)\n'
            'add_test(NAME disabled_identity COMMAND fixture pass)\n'
            'set_tests_properties(disabled_identity PROPERTIES DISABLED TRUE)\n')
        run("configure", ["cmake", "-S", str(source), "-B", str(build),
                          f"-DCMAKE_CXX_COMPILER={compiler}"], 0)
        run("build-warnings", ["cmake", "--build", str(build)], 0)
        run("ctest-pass", ["ctest", "--test-dir", str(build), "-R", "descriptive"], 0)
        mixed = run("ctest-mixed", ["ctest", "--test-dir", str(build), "--output-on-failure"], 8)
        assert all(marker in mixed.stdout for marker in [b"ASSERT_FAILURE_MARKER", b"Skipped", b"Disabled"])
        verbose = run("ctest-verbose", ["ctest", "--test-dir", str(build), "-V", "-R", "skipped"], 0)
        assert b"SKIP_REASON_MARKER" in verbose.stdout
        structured = run("ctest-json", ["ctest", "--test-dir", str(build), "--show-only=json-v1"], 0)
        assert len(json.loads(structured.stdout)["tests"]) == 33
        (source / "main.cpp").write_text("\n".join(f"void error_{i}(){{MISSING_{i}();}}" for i in range(20)))
        run("build-errors", ["cmake", "--build", str(build)], 2)
        (source / "main.cpp").write_text("void CPP_LINK_MARKER();\nint main(){CPP_LINK_MARKER();}\n")
        link = run("build-linker", ["cmake", "--build", str(build)], 2)
        assert b"CPP_LINK_MARKER" in link.stderr
        (source / "CMakeLists.txt").write_text('cmake_minimum_required(VERSION 3.20)\n'
                                             'message(FATAL_ERROR "CONFIG_ERROR_MARKER")\n')
        failure = run("configure-error", ["cmake", "-S", str(source), "-B", str(root / "bad-build")], 1)
        assert b"CONFIG_ERROR_MARKER" in failure.stderr
    if evidence:
        versions = {tool: subprocess.run([tool, "--version"], capture_output=True,
                                         check=True).stdout.decode().splitlines()[0]
                    for tool in ["cmake", "ctest", compiler]}
        result = dict(method="Real synthetic GCC/CMake/CTest runs frozen and replayed via selected hook; exact streams",
                      encoding="o200k_base" if tokenizer else None, versions=versions,
                      scope="Output content only; fixture-dependent, not billed savings", cases=rows,
                      adapter_sha256={name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                      for name in ["cpp_routes.py", "cmake_routes.py", "exact_routes.py", "hook.py"]})
        (evidence / "results.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    check_cmake(sys.argv[1] if len(sys.argv) > 1 else None)
