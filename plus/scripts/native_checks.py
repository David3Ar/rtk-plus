"""Real isolated Rust/Go/C fixtures; frozen replay preserves streams and status.

Usage: python3 native_checks.py [EVIDENCE_DIRECTORY]
No dependencies or user projects are needed. Optional tiktoken counts both streams.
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

import cpp_routes
import hook
import native_routes


def check_native(evidence=None):
    try:
        import tiktoken
        tokenizer = tiktoken.get_encoding("o200k_base")
    except ImportError:
        tokenizer = None
    rows = []
    versions = {}
    with tempfile.TemporaryDirectory(prefix="rtk-native-check-") as directory:
        root = Path(directory)
        env = {**os.environ, "RTK_DISABLED": "1", "NO_COLOR": "1", "TERM": "dumb",
               "CARGO_TERM_COLOR": "never", "CARGO_TARGET_DIR": str(root / "target"),
               "GOCACHE": str(root / "go-cache"), "GOMODCACHE": str(root / "go-mod-cache"),
               "GOPROXY": "off", "GOTOOLCHAIN": "local"}

        def run(name, cwd, args, expected, markers=(), native=False):
            original = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=180)
            assert original.returncode == expected, (name, original)
            for marker in markers:
                assert marker.encode() in original.stdout + original.stderr, (name, marker, original)
            command = shlex.join(args)
            rewritten = hook.process({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                      "permission_mode": "default", "tool_input": {"command": command}})
            updated = rewritten.get("hookSpecificOutput", {}).get("updatedInput", {}).get("command")
            assert bool(updated) != native, (name, "unexpected hook routing", updated)
            replay = root / "replay"
            replay.mkdir(exist_ok=True)
            shim = replay / Path(args[0]).name
            runs = replay / "runs"
            runs.write_text("")
            shim.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nimport os\n"
                            f"p=Path({str(runs)!r}); p.write_text(p.read_text()+'x')\n"
                            f"os.write(1,{original.stdout!r}); os.write(2,{original.stderr!r})\n"
                            f"raise SystemExit({original.returncode})\n")
            shim.chmod(0o755)
            argv = shlex.split(updated) if updated else args.copy()
            offset = 2 if updated else 0
            assert argv[offset:] == args, (name, argv)
            argv[offset] = str(shim)
            filtered = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, timeout=30)
            assert runs.read_text() == "x", name
            assert filtered.returncode == original.returncode, (name, filtered)
            streams = {}
            family = native_routes.kind(args)
            for stream in ["stdout", "stderr"]:
                raw, packed = getattr(original, stream), getattr(filtered, stream)
                restored = (packed if native else native_routes.expand(packed, family) if family
                            else cpp_routes.expand(packed))
                assert restored == raw, (name, stream)
                streams[stream] = dict(native=raw.decode(), filtered=packed.decode(),
                                       native_sha256=hashlib.sha256(raw).hexdigest(),
                                       filtered_sha256=hashlib.sha256(packed).hexdigest())
            counts = [sum(len(tokenizer.encode(s.decode(), disallowed_special=()))
                          for s in [p.stdout, p.stderr]) for p in [original, filtered]] if tokenizer else None
            tokens = dict(native=counts[0], filtered=counts[1],
                          percent=round(100*(1-counts[1]/counts[0]), 2) if counts[0] else 0) if counts else None
            rows.append(dict(case=name, command=args, exit=expected, native_route=native,
                             exact_stdout=True, exact_stderr=True, replay_count=1,
                             tokens=tokens, streams=streams))
            print(f"PASS: {name}: exact streams, exit {expected}; {tokens}", flush=True)

        for tool in ["cargo", "rustc", "go", "cc", "gcc-16", "clang"]:
            if shutil.which(tool):
                version = subprocess.run([tool, "version" if tool == "go" else "--version"],
                                         capture_output=True, env=env, timeout=15)
                versions[tool] = (version.stdout + version.stderr).decode()
        if shutil.which("cargo"):
            rust = root / "rust"
            (rust / "src").mkdir(parents=True)
            (rust / "Cargo.toml").write_text('[package]\nname="rtk_native_fixture"\nversion="0.0.0"\nedition="2021"\n')
            filename = "long_diagnostic_fixture_directory/long_repeated_source_filename_for_warning_evidence.rs"
            source = rust / "src" / filename
            source.parent.mkdir()
            (rust / "src/lib.rs").write_text(f'#[path="{filename}"]\nmod fixture;\n')
            warning_source = "\n".join(f"pub fn warning_{i}() {{ let unused_{i} = {i}; }}" for i in range(30)) + "\n"
            source.write_text(warning_source)
            base = ["--offline", "--color", "never"]
            run("cargo-check-warnings", rust, ["cargo", "check", *base], 0, ["unused_29"])
            run("cargo-build-warnings", rust, ["cargo", "build", *base], 0, ["unused_29"])
            if shutil.which("cargo-clippy"):
                run("cargo-clippy-warnings", rust, ["cargo", "clippy", *base], 0, ["unused_29"])
            source.write_text("\n".join(f"pub fn error_{i}() {{ MISSING_RUST_{i}(); }}" for i in range(20)) + "\n")
            run("cargo-check-errors", rust, ["cargo", "check", *base], 101, ["MISSING_RUST_19"])
            run("cargo-json-native", rust, ["cargo", "check", "--offline", "--message-format=json"], 101,
                ['"reason":"compiler-message"'], native=True)
            source.write_text("pub fn formatting(){let x=1;}\n")
            run("cargo-fmt-patch-native", rust, ["cargo", "fmt", "--", "--check"], 1, ["Diff in"], native=True)
        if shutil.which("go"):
            go = root / "go"
            go.mkdir()
            (go / "go.mod").write_text("module example.test/rtk_native_fixture\n\ngo 1.20\n")
            filename = "long_repeated_source_filename_for_diagnostic_prefix_sharing_evidence.go"
            source = go / filename
            source.write_text("package fixture\nfunc Good() int {return 4}\n")
            run("go-build-success", go, ["go", "build", "./..."], 0)
            source.write_text("package fixture\n" + "\n".join(
                f"func Bad{i}() {{ MISSING_GO_{i}() }}" for i in range(30)) + "\n")
            run("go-build-errors", go, ["go", "build", "./..."], 1, ["MISSING_GO_9"])
            source.write_text('package fixture\nimport "fmt"\n' + "\n".join(
                f'func Bad{i}() {{ fmt.Printf("%d", "VET_MARKER_{i}") }}' for i in range(30)) + "\n")
            run("go-vet-errors", go, ["go", "vet", "./..."], 1, ["VET_MARKER_29"])
            source.write_text("package fixture\nfunc Good() int {return 4}\n")
            test = go / "fixture_test.go"
            test.write_text('package fixture\nimport "testing"\n'
                            'func TestPass(t *testing.T){if Good()!=4 {t.Fatal("unexpected")}}\n'
                            'func TestSkip(t *testing.T){t.Skip("GO_SKIP_MARKER")}\n'
                            'func TestRepeatedLongParentSuiteNameForExactPrefixSharingEvidence(t *testing.T){\n'
                            + "\n".join(f't.Run("case_{i}",func(t *testing.T){{}})' for i in range(30)) + '\n}\n')
            run("go-test-pass-skip", go, ["go", "test", "-v", "./..."], 0, ["GO_SKIP_MARKER", "TestPass"])
            test.write_text(test.read_text() + 'func TestFail(t *testing.T){t.Error("GO_FAIL_MARKER")}\n')
            run("go-test-fail-skip", go, ["go", "test", "-v", "./..."], 1, ["GO_FAIL_MARKER", "GO_SKIP_MARKER"])
            run("go-test-json-native", go, ["go", "test", "-json", "./..."], 1, ['"Action"'], native=True)
        for compiler in ["cc", "gcc-16", "clang"]:
            if not shutil.which(compiler):
                continue
            source = root / "long_repeated_c_source_filename_for_diagnostic_prefix_sharing_evidence.c"
            source.write_text("\n".join(f"void warning_{i}(void) {{ int unused_{i}; }}" for i in range(30)) + "\n")
            args = [compiler, "-Wall", "-Wextra", "-c", str(source), "-o", str(root / "fixture.o")]
            run(compiler + "-warnings", root, args, 0, ["unused_29"])
            source.write_text("int valid(void) { return 0; }\n")
            run(compiler + "-success", root, args, 0)
            source.write_text("int broken(void) { return MISSING_C_MARKER; }\n")
            run(compiler + "-errors", root, args, 1, ["MISSING_C_MARKER"])
    if evidence:
        destination = Path(evidence)
        destination.mkdir(parents=True, exist_ok=True)
        result = dict(method="Single native synthetic invocation; frozen streams replayed once through hook-selected adapter",
                      versions=versions, encoding="o200k_base" if tokenizer else None, cases=rows,
                      scope="Repeated long filename fixtures; not universal or billed savings",
                      adapter_sha256={name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                      for name in ["native_routes.py", "cpp_routes.py", "prefix_output.py", "exact_routes.py", "hook.py"]})
        (destination / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    return rows


if __name__ == "__main__":
    check_native(sys.argv[1] if len(sys.argv) > 1 else None)
