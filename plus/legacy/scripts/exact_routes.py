"""Conservative, reversible presentation of Git/rg/C++ output; no elision."""
import errno
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import cpp_routes
import cmake_routes
import build_routes
import java_routes
import vite_routes
import prefix_output
import native_routes
import js_routes
import package_routes
import python_routes


def eligible(args):
    if not args:
        return False
    if cpp_routes.is_compiler(args[0]):
        return cpp_routes.eligible(args)
    if Path(args[0]).name in cmake_routes.TOOLS:
        return cmake_routes.eligible(args)
    if Path(args[0]).name in build_routes.TOOLS:
        return build_routes.eligible(args)
    if (java_routes.eligible(args) or vite_routes.eligible(args)
            or native_routes.eligible(args) or js_routes.eligible(args)
            or package_routes.eligible(args) or python_routes.eligible(args)):
        return True
    if args[0] == "git":
        return args[1:] in (["status", "--short"], ["status", "-sb"])
    if args[0] != "rg" or not any(x in args[1:] for x in ["-n", "--line-number"]):
        return False
    # Only explicit plain line records; machine/context/heading/custom formats stay native.
    options = {"-n", "--line-number", "-F", "--fixed-strings", "-i", "--ignore-case"}
    before_separator = True
    for arg in args[1:]:
        if arg == "--":
            before_separator = False
        elif before_separator and arg.startswith("-") and arg not in options:
            return False
    return True


def compact(raw, kind):
    if kind == "ctest":
        return cmake_routes.compact(raw)
    if kind == "cpp":
        return cpp_routes.compact(raw)
    protected = prefix_output.protect(raw, kind) if kind in {"git", "rg"} else raw
    if protected != raw:
        return protected
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw
    if not text.endswith("\n") or any(c in text for c in "\r\x00\x1b"):
        return raw
    lines = text.split("\n")[:-1]
    records = []
    for line in lines:
        if kind == "git":
            # Quoted names, rename arrows, branch metadata and unknown status stay raw.
            if not re.match(r"^[ MADRCU?!]{2} ", line) or '"' in line or " -> " in line:
                return raw
            path = line[3:]
            prefix, separator, leaf = path.rpartition("/")
            if not separator or not leaf:
                return raw
            records.append((prefix + "/", line[:3] + leaf))
        elif kind == "rg":
            match = re.fullmatch(r"([^:]+):(\d+):(.*)", line)
            if not match or not Path(match[1]).is_file():
                return raw
            records.append((match[1] + ":", match[2] + ":" + match[3]))
        else:
            return raw
    if not records:
        return raw
    prefixes = list(dict.fromkeys(prefix for prefix, _ in records))
    ids = {prefix: index for index, prefix in enumerate(prefixes)}
    # One dictionary and readable records; order, status columns and content unchanged.
    output = f"RTK-PREFIX-v1 {kind} (expand @N after Git status columns; before rg line)\n"
    output += "\n".join(f"@{i}={json.dumps(prefix, ensure_ascii=False)}"
                        for i, prefix in enumerate(prefixes)) + "\n"
    output += "\n".join((record[:3] + f"@{ids[prefix]}:" + record[3:])
                        if kind == "git" else f"@{ids[prefix]}:" + record
                        for prefix, record in records) + "\n"
    encoded = output.encode()
    # Avoid dictionary overhead on short output. Unknown/nonprofitable output stays raw.
    if len(encoded) >= len(raw) * .8 or len(raw) - len(encoded) < 40:
        return raw
    assert expand(encoded) == raw
    return encoded


def expand(raw):
    """Exact roundtrip contract, also usable to recover original output bytes."""
    for kind in ["maven", "gradle", "vite", "rust", "go", "typescript", "vitest", "deno", "ruff", "packages", "git", "rg", "ctest"]:
        if raw.startswith(prefix_output.header(kind).encode()):
            return prefix_output.expand(raw, kind)
    if raw.startswith(cmake_routes.HEADER.encode()):
        return cmake_routes.expand(raw)
    if not raw.startswith(b"RTK-PREFIX-v1 "):
        return raw
    if raw.startswith(cpp_routes.HEADER.encode()):
        return cpp_routes.expand(raw)
    for kind in ["git", "rg"]:
        legacy = f"RTK-PREFIX-v1 {kind} (expand @N after Git status columns; before rg line)\n".encode()
        if raw.startswith(legacy):
            break
    else:
        return raw  # Unknown dictionary kinds and headers are native text.
    try:
        text = raw[len(legacy):].decode("utf-8")
        if not text.endswith("\n") or any(c in text for c in "\r\x00\x1b"):
            return raw
        lines = text.split("\n")[:-1]
        prefixes = {}
        index = 0
        while index < len(lines) and re.match(r"^@\d+=", lines[index]):
            key, value = lines[index].split("=", 1)
            value = json.loads(value)
            if key != f"@{len(prefixes)}" or not isinstance(value, str):
                return raw
            if not value.endswith("/" if kind == "git" else ":") or any(c in value for c in "\n\r\x00\x1b"):
                return raw
            prefixes[key] = value
            index += 1
        if not prefixes or index == len(lines):
            return raw
        restored = []
        referenced = set()
        for line in lines[index:]:
            start = 3 if kind == "git" else 0
            if kind == "git" and not re.match(r"^[ MADRCU?!]{2} ", line):
                return raw
            key, tail = line[start:].split(":", 1)
            if (kind == "git" and not tail) or (kind == "rg" and not re.match(r"^\d+:", tail)):
                return raw
            restored.append(line[:start] + prefixes[key] + tail)
            referenced.add(key)
        if referenced != prefixes.keys():
            return raw
        return ("\n".join(restored) + "\n").encode()
    except (UnicodeDecodeError, ValueError, KeyError):
        return raw


def main():
    args = sys.argv[1:]
    if not args:
        raise SystemExit(2)
    # Execute exactly once and retain original exit/status streams, including failures.
    try:
        result = subprocess.run(args, capture_output=True)
    except OSError as error:
        print(f"{args[0]}: {error.strerror}", file=sys.stderr)
        raise SystemExit(127 if error.errno == errno.ENOENT else 126)
    build = cmake_routes.eligible(args)
    ctest = build and Path(args[0]).name == "ctest"
    cpp = cpp_routes.eligible(args) or (build and not ctest) or build_routes.eligible(args)
    java = java_routes.kind(args) if java_routes.eligible(args) else None
    vite = vite_routes.eligible(args)
    native = native_routes.kind(args) if native_routes.eligible(args) else None
    js = js_routes.kind(args) if js_routes.eligible(args) else None
    package = package_routes.eligible(args)
    python = python_routes.eligible(args)
    output = (package_routes.compact(result.stdout) if package else
              python_routes.compact(result.stdout) if python else
              js_routes.compact(result.stdout, js) if js else
              native_routes.compact(result.stdout, native) if native else
              java_routes.compact(result.stdout, java) if java else
              vite_routes.compact(result.stdout) if vite else
              compact(result.stdout, "ctest") if ctest else
              compact(result.stdout, "cpp") if cpp else
              compact(result.stdout, args[0]) if eligible(args) and result.returncode == 0
              else result.stdout)
    sys.stdout.buffer.write(output)
    sys.stderr.buffer.write(package_routes.compact(result.stderr) if package else
                            python_routes.compact(result.stderr) if python else
                            js_routes.compact(result.stderr, js) if js else
                            native_routes.compact(result.stderr, native) if native else
                            java_routes.compact(result.stderr, java) if java else
                            vite_routes.compact(result.stderr) if vite else
                            compact(result.stderr, "cpp") if cpp else result.stderr)
    if result.returncode < 0:
        sys.stdout.buffer.flush()
        sys.stderr.buffer.flush()
        signal.signal(-result.returncode, signal.SIG_DFL)
        os.kill(os.getpid(), -result.returncode)
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
