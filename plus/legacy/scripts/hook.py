"""Enable repaired RTK routes; leave unreviewed commands and shell syntax native."""
import json
from pathlib import Path
import shlex
import subprocess
import sys
import exact_routes
import cpp_routes
import cmake_routes
import build_routes
import java_routes
import vite_routes
import native_routes
import js_routes
import package_routes
import python_routes

BINARY = Path.home() / ".local/share/rtk-codex/rtk"


def eligible(command):
    # Do not reinterpret shell expansions, compound commands, pipelines or redirections.
    if any(character in command for character in ";&|<>\n\r`$"):
        return False
    try:
        args = shlex.split(command)
    except ValueError:
        return False
    if not args:
        return False
    if (args[0] in {"git", "rg"} or cpp_routes.is_compiler(args[0])
            or Path(args[0]).name in cmake_routes.TOOLS | build_routes.TOOLS
            or java_routes.eligible(args) or vite_routes.eligible(args)
            or native_routes.eligible(args) or js_routes.eligible(args)
            or package_routes.eligible(args) or python_routes.eligible(args)):
        return exact_routes.eligible(args)
    if args[0] not in {"pytest", "cargo", "eslint", "wc", "node"}:
        return False
    if args[0] == "node" and (len(args) < 2 or args[1] != "--test"):
        return False
    if args[0] == "cargo" and (len(args) < 2 or args[1] != "test"):
        return False
    # Machine-readable modes must not pass through presentation filtering.
    machine = ("--json", "--porcelain", "--xml", "--message-format", "--junitxml")
    if any(arg.startswith(machine) for arg in args):
        return False
    if args[0] == "eslint" and any(
        arg in {"-f", "--format", "--fix", "--fix-dry-run"}
        or arg.startswith(("--format=", "-f=")) for arg in args
    ):
        return False
    return True


def process(payload, binary=BINARY):
    command = payload.get("tool_input", {}).get("command", "")
    if not isinstance(command, str) or not eligible(command) or not binary.is_file():
        return {}
    args = shlex.split(command)
    kind = args[0]
    if (kind in {"node", "git", "rg"} or cpp_routes.is_compiler(kind)
            or Path(kind).name in cmake_routes.TOOLS | build_routes.TOOLS
            or java_routes.eligible(args) or vite_routes.eligible(args)
            or native_routes.eligible(args) or js_routes.eligible(args)
            or package_routes.eligible(args) or python_routes.eligible(args)):
        if payload.get("hook_event_name") != "PreToolUse" or payload.get("tool_name") != "Bash":
            return {}
        if payload.get("permission_mode") not in {"default", "acceptEdits", "plan", "dontAsk", "bypassPermissions"}:
            return {}
        prefix = (shlex.quote(str(binary)) + " test " if kind == "node" else
                  "/usr/bin/python3 " + shlex.quote(str(Path(__file__).with_name("exact_routes.py"))) + " ")
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "allow",
            "updatedInput": {**payload["tool_input"],
                             "command": prefix + command},
        }}
    result = subprocess.run([str(binary), "hook", "codex"],
                            input=json.dumps(payload), text=True, capture_output=True,
                            timeout=3)
    if result.returncode:
        return {}
    output = json.loads(result.stdout) if result.stdout.strip() else {}
    specific = output.get("hookSpecificOutput", {})
    updated = specific.get("updatedInput", {})
    rewritten = updated.get("command", "")
    if not rewritten.startswith("rtk ") or specific.get("permissionDecision") != "allow":
        return {}
    # Never accidentally call the unpatched Homebrew binary through PATH.
    updated["command"] = shlex.quote(str(binary)) + rewritten[3:]
    return output


def main():
    try:
        raw = sys.stdin.read(1_048_577)
        if len(raw) > 1_048_576:
            return
        output = process(json.loads(raw))
        if output:
            print(json.dumps(output))
    except (ValueError, TypeError, AttributeError, OSError, subprocess.TimeoutExpired):
        # Hook failure must leave the original command intact.
        return


if __name__ == "__main__":
    main()
