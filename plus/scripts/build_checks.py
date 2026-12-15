"""Real make/Ninja GCC builds, frozen once and checked through the active adapter."""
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


def check_builds(evidence=None):
    if not shutil.which("cmake") or not shutil.which("g++-16"):
        print("SKIP: make/Ninja fixtures require CMake and g++-16")
        return
    try:
        import tiktoken
        tokenizer = tiktoken.get_encoding("o200k_base")
    except ImportError:
        tokenizer = None
    rows = []
    versions = {}
    env = {**os.environ, "RTK_DISABLED": "1", "NO_COLOR": "1"}
    with tempfile.TemporaryDirectory(prefix="rtk-build-check-") as directory:
        root = Path(directory)
        source = root / "project with spaces/long_directory/compiler_diagnostic_examples"
        source.mkdir(parents=True)
        (source / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.20)\nproject(Fixture LANGUAGES CXX)\n"
            "add_executable(app source.cpp)\ntarget_compile_options(app PRIVATE -Wall)\n")
        file = source / "source.cpp"
        cases = [
            ("success", "int main(){return 0;}\n", 0),
            ("warnings", "int main(){return 0;}\n" + "\n".join(
                f"void warning_{i}(){{int unused_{i};}}" for i in range(30)), 0),
            ("compile-error", "\n".join(f"void error_{i}(){{MISSING_{i}();}}" for i in range(20)), None),
            ("link-error", "void LINK_ERROR_MARKER();\nint main(){LINK_ERROR_MARKER();}\n", None)]
        for tool, generator in [("make", "Unix Makefiles"), ("ninja", "Ninja")]:
            if not shutil.which(tool):
                print(f"SKIP: {tool} unavailable")
                continue
            versions[tool] = subprocess.run([tool, "--version"], capture_output=True, check=True).stdout.decode().splitlines()[0]
            build = root / (tool + "-build")
            file.write_text(cases[0][1])
            subprocess.run(["cmake", "-S", str(source), "-B", str(build), "-G", generator,
                            "-DCMAKE_CXX_COMPILER=g++-16"], capture_output=True, check=True, env=env)
            for name, contents, expected in cases:
                subprocess.run([tool, "-C", str(build), "clean"], capture_output=True, check=True, env=env)
                file.write_text(contents)
                args = [tool, "-C", str(build), "-j2"]
                original = subprocess.run(args, capture_output=True, env=env, timeout=60)
                expected = expected if expected is not None else (2 if tool == "make" else 1)
                assert original.returncode == expected, (tool, name, original)
                if name == "link-error":
                    assert b"LINK_ERROR_MARKER" in original.stdout + original.stderr
                with tempfile.TemporaryDirectory(dir=root) as temporary:
                    shim = Path(temporary) / tool
                    shim.write_text(f"#!{sys.executable}\nimport os\n"
                                    f"os.write(1,{original.stdout!r});os.write(2,{original.stderr!r})\n"
                                    f"raise SystemExit({original.returncode})\n")
                    shim.chmod(0o755)
                    command = shlex.join(args)
                    updated = hook.process({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                            "permission_mode": "default", "tool_input": {"command": command}})
                    argv = shlex.split(updated["hookSpecificOutput"]["updatedInput"]["command"])
                    assert argv[2:] == args
                    argv[2] = str(shim)
                    filtered = subprocess.run(argv, capture_output=True, env=env, timeout=30)
                assert filtered.returncode == expected, (tool, name)
                for stream in ["stdout", "stderr"]:
                    assert exact_routes.expand(getattr(filtered, stream)) == getattr(original, stream), (tool, name, stream)
                tokens = None
                if tokenizer:
                    counts = [sum(len(tokenizer.encode(s.decode(), disallowed_special=()))
                                  for s in [p.stdout, p.stderr]) for p in [original, filtered]]
                    tokens = dict(native=counts[0], filtered=counts[1],
                                  percent=round(100*(1-counts[1]/counts[0]), 2) if counts[0] else 0)
                rows.append(dict(tool=tool, case=name, exit=expected, tokens=tokens,
                                 native={s: getattr(original,s).decode() for s in ["stdout","stderr"]},
                                 filtered={s: getattr(filtered,s).decode() for s in ["stdout","stderr"]}))
                print(f"PASS: {tool} {name}: exact streams, status {expected}, {tokens}", flush=True)
    if evidence:
        out = Path(evidence)
        out.mkdir(parents=True, exist_ok=True)
        result = dict(method="Real synthetic builds frozen once; exact separate stream/status verification",
                      versions=versions, encoding="o200k_base" if tokenizer else None,
                      scope="Fixture-specific output content; not billed savings", cases=rows,
                      hashes={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                              [Path(__file__).with_name(name) for name in
                               ["hook.py","exact_routes.py","cpp_routes.py","prefix_output.py","build_routes.py"]]})
        (out / "results.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    check_builds(sys.argv[1] if len(sys.argv) > 1 else None)
