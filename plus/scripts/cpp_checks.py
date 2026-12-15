"""Real C++ compiler fixtures; compare frozen output through the routed adapter.

Usage: python3 cpp_checks.py [EVIDENCE_DIRECTORY]
Optional token counts require tiktoken; no application commands are replayed.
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
import cpp_routes


def check_cpp(evidence=None, compilers=None):
    if evidence:
        evidence = Path(evidence)
        evidence.mkdir(parents=True, exist_ok=True)
    try:
        import tiktoken
        tokenizer = tiktoken.get_encoding("o200k_base")
    except ImportError:
        tokenizer = None
    rows = []
    with tempfile.TemporaryDirectory(prefix="rtk-cpp-check-") as directory:
        root = Path(directory)
        source = root / "project with spaces/long_directory/compiler_diagnostics.cpp"
        source.parent.mkdir(parents=True)
        env = {**os.environ, "NO_COLOR": "1", "RTK_DISABLED": "1"}
        fixtures = [
            ("success", "int main(){return 0;}\n", [], 0),
            ("warnings", "\n".join(f"void warning_{i}() {{ int unused_{i}; }}"
                                   for i in range(30)), ["-Wall", "-fsyntax-only"], 0),
            ("errors", "\n".join(f"void error_{i}() {{ MISSING_{i}(); }}"
                                 for i in range(8)), ["-fsyntax-only"], 1),
            ("linker", "void CPP_LINK_MARKER();\nint main(){CPP_LINK_MARKER();}\n", [], 1),
        ]
        versioned = {p.name for directory in os.get_exec_path() if directory
                     for p in Path(directory).glob("g++-[0-9]*")
                     if cpp_routes.is_compiler(p.name)}
        for compiler in compilers if compilers is not None else ["c++", "g++", "clang++", *sorted(versioned)]:
            if not shutil.which(compiler):
                print(f"SKIP: C++ {compiler}: unavailable")
                continue
            version = subprocess.run([compiler, "--version"], capture_output=True,
                                     check=True).stdout.decode().splitlines()[0]
            cases = fixtures
            if "clang" not in version.lower():
                probe = subprocess.run([compiler, "-fsyntax-only", "-x", "c++", "-",
                                        "-fdiagnostics-format=sarif-stderr"], input=b"",
                                       capture_output=True, timeout=30)
                machine = "sarif-stderr" if probe.returncode == 0 else "json"
                cases = [*fixtures,
                         ("template", "template<class T> void call(T t){t.missing();}\n"
                          "int main(){call(1);}\n", ["-fsyntax-only"], 1),
                         ("structured", "void broken(){MISSING();}\n",
                          ["-fsyntax-only", f"-fdiagnostics-format={machine}"], 1)]
            for name, contents, flags, expected in cases:
                source.write_text(contents)
                args = [compiler, *flags, str(source), "-o", str(root / "fixture")]
                original = subprocess.run(args, cwd=root, env=env, capture_output=True, timeout=30)
                assert original.returncode == expected, (compiler, name, original)
                # Freeze one execution, including its stderr and exact status.
                replay = root / "replay"
                replay.mkdir(exist_ok=True)
                shim = replay / compiler
                shim.write_text(f"#!{sys.executable}\nimport os\n"
                                f"os.write(1, {original.stdout!r})\n"
                                f"os.write(2, {original.stderr!r})\n"
                                f"raise SystemExit({original.returncode})\n")
                shim.chmod(0o755)
                command = shlex.join(args)
                output = hook.process({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                       "permission_mode": "default",
                                       "tool_input": {"command": command}})
                rewritten = output.get("hookSpecificOutput", {}).get("updatedInput", {}).get("command", command)
                filtered = subprocess.run(shlex.split(rewritten), cwd=root,
                                          env={**env, "PATH": str(replay) + os.pathsep + env["PATH"]},
                                          capture_output=True, timeout=30)
                assert filtered.returncode == original.returncode, (compiler, name)
                for stream in ["stdout", "stderr"]:
                    assert exact_routes.expand(getattr(filtered, stream)) == getattr(original, stream), (
                        compiler, name, stream)
                    if rewritten == command:
                        assert getattr(filtered, stream) == getattr(original, stream)
                    if evidence:
                        for label, result in [("native", original), ("filtered", filtered)]:
                            (evidence / f"{compiler}-{name}.{label}.{stream}").write_bytes(
                                getattr(result, stream))
                if name == "structured":
                    report = json.loads(original.stderr)
                    assert report["version"] == "2.1.0" if machine == "sarif-stderr" else any(
                        item["kind"] == "error" for item in report)
                tokens = None
                if tokenizer:
                    counts = [sum(len(tokenizer.encode(s.decode(), disallowed_special=()))
                                  for s in [p.stdout, p.stderr]) for p in [original, filtered]]
                    tokens = dict(native=counts[0], filtered=counts[1],
                                  percent=round(100 * (1 - counts[1] / counts[0]), 2)
                                  if counts[0] else 0)
                rows.append(dict(compiler=compiler, version=version, case=name,
                                 exit=original.returncode, tokens=tokens))
                print(f"PASS: {compiler} {name}: full stdout/stderr roundtrip, exit {expected}"
                      + (f", tokens {tokens}" if tokens else ""))
    if not rows:
        print("SKIP: C++ integration: no compiler available")
    if evidence:
        result = dict(method="Frozen real compiler output via hook-selected adapter; exact per-stream roundtrip",
                      encoding="o200k_base" if tokenizer else None,
                      scope="Synthetic fixtures; output content only, not billed savings",
                      adapter_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                      for p in [Path(exact_routes.__file__),
                                                Path(__file__).with_name("cpp_routes.py"),
                                                Path(__file__).with_name("cmake_routes.py"), Path(hook.__file__)]},
                      cases=rows)
        (evidence / "results.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    check_cpp(sys.argv[1] if len(sys.argv) > 1 else None)
