"""Check selective repaired routing and information-preserving boundaries."""
import json
import subprocess
import tempfile
from pathlib import Path

from diagnostic_checks import check_diagnostics
from cpp_checks import check_cpp
from cmake_checks import check_cmake
from build_checks import check_builds
from java_checks import check_java
from vite_checks import check_vite
from native_checks import check_native
from js_checks import check_js
from package_checks import check_packages
from manager_checks import check_managers
import hook

RTK = str(hook.BINARY)


def check_configured_hook():
    path = Path.home() / ".codex" / "hooks.json"
    configuration = json.loads(path.read_text())
    command = "/usr/bin/python3 " + str(Path(__file__).with_name("hook.py").resolve())
    handlers = [h for g in configuration["hooks"].get("PreToolUse", [])
                for h in g.get("hooks", [])]
    assert sum(h.get("command") == command for h in handlers) == 1
    assert not any(h.get("command") == "/opt/homebrew/bin/rtk hook codex" for h in handlers)


def rewrite(command):
    payload = {
        "hook_event_name": "PreToolUse", "permission_mode": "default",
        "session_id": "rtk-integration-check", "turn_id": "check",
        "tool_name": "Bash", "tool_use_id": "check",
        "cwd": str(Path.cwd()), "tool_input": {"command": command},
    }
    output = hook.process(payload)
    specific = output.get("hookSpecificOutput", {})
    updated = specific.get("updatedInput", {}).get("command", command)
    if updated != command:
        assert specific.get("permissionDecision") == "allow", output
    return updated


def main():
    check_configured_hook()
    assert rewrite("pytest -v") == RTK + " pytest -v"
    assert rewrite("wc -l sample.txt") == RTK + " wc -l sample.txt"
    assert rewrite("clang++ -Wall -c sample.cpp").endswith(
        "exact_routes.py clang++ -Wall -c sample.cpp")
    for command in ["cmake -S . -B build", "cmake --build build", "ctest --output-on-failure"]:
        assert rewrite(command).endswith("exact_routes.py " + command)
    for command in ["make -j2", "ninja -C build", "mvn -B test", "./gradlew --no-daemon test", "vite build"]:
        assert rewrite(command).endswith("exact_routes.py " + command)
    for command in ["cargo check --offline", "go test -v ./...", "cc -c fixture.c",
                    "tsc --noEmit", "vitest run", "deno check fixture.ts",
                    "npm test", "pnpm build", "uv run pytest test_fixture.py", "ruff check ."]:
        assert rewrite(command).endswith("exact_routes.py " + command)
    for command in ["cat AGENTS.md", "head -n 8 sample.txt", "tail -n 8 sample.txt",
                    "git status --porcelain", "node script.js", "eslint --format=json src",
                    "curl https://example.com", "rtk bypass git diff --binary",
                    "rtk bypass sh -c 'git status --porcelain=v1 -z | cat'",
                    "RTK_DISABLED=1 git status --short", "clang++ -E sample.cpp",
                    "g++ -fdiagnostics-format=json sample.cpp"]:
        assert rewrite(command) == command, command
    # Real binary stdout/stderr and nonzero exit must survive the bypass boundary.
    with tempfile.TemporaryDirectory(prefix="rtk-check-") as directory:
        source = Path(directory) / "raw.bin"
        source.write_bytes(b"first\x00second\n\xff\n")
        result = subprocess.run([RTK, "bypass", "sh", "-c",
                                 'cat "$1"; printf failure >&2; exit 7',
                                 "check", str(source)], capture_output=True)
        assert result.stdout == source.read_bytes(), result.stdout
        assert result.stderr == b"failure", result.stderr
        assert result.returncode == 7, result.returncode
        # Bypass avoids RTK 1.0.1's truncated spaced filenames.
        # Compare native and bypass bytes; whitespace in wc output is platform-specific.
        normal = Path(directory) / "normal.txt"
        spaced = Path(directory) / "untracked file.txt"
        normal.write_bytes(b"one\ntwo\nthree\nfour\n")
        spaced.write_bytes(b"one\ntwo\n")
        command = ["wc", "-l", normal.name, spaced.name]
        native = subprocess.run(command, cwd=directory, capture_output=True,
                                check=True)
        bypass = subprocess.run([RTK, "bypass", *command], cwd=directory,
                                capture_output=True, check=True)
        assert bypass.stdout == native.stdout, (bypass.stdout, native.stdout)
        assert bypass.stderr == native.stderr == b"", bypass.stderr
        rows = [line.split(maxsplit=1) for line in bypass.stdout.splitlines()]
        assert rows == [[b"4", b"normal.txt"], [b"2", b"untracked file.txt"],
                        [b"6", b"total"]], rows
    check_diagnostics(RTK)
    check_cpp()
    check_cmake()
    check_builds()
    check_java()
    check_vite()
    check_native()
    check_js()
    check_packages()
    check_managers()
    print("PASS: selective repaired hook configured; eligible and native routes checked.")
    print("PASS: binary/wc bypass and available synthetic diagnostic fixtures.")
    print("Reload/review Codex hooks separately; file checks cannot prove live state.")


if __name__ == "__main__":
    main()
