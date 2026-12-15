"""Selective CMake/CTest routes and reversible sharing of duplicate test names."""
from pathlib import Path
import re
import prefix_output

TOOLS = {"cmake", "ctest"}
HEADER = "RTK-CTEST-v1 (Start @next = the following result's complete test name)\n"
START = re.compile(r"( *Start +(\d+): )(.+)")
RESULT = re.compile(r" *\d+/\d+ Test +# *(\d+): (.+?) \.{2,}.*")


def eligible(args):
    if not args or Path(args[0]).name not in TOOLS:
        return False
    tool = Path(args[0]).name
    if tool == "cmake":
        native = ("--help", "--version", "--trace", "--debug", "--graphviz",
                  "--install", "--open", "--find-package", "--workflow", "--list-presets", "-L", "-P", "-E", "-N")
        return len(args) > 1 and not any(
            arg in {"-E", "-P", "-N", "--"} or arg.startswith(native) for arg in args[1:])
    native = ("--help", "--version", "--show-only", "--output-junit", "--dashboard",
              "--script", "--build-and-test", "--test-action", "--list-presets")
    return not any(arg in {"-N", "-T", "-S", "-SP", "-D"} or arg.startswith(native)
                   or re.match(r"^-(?:T|S|D).+", arg) for arg in args[1:])


def compact(raw):
    protected = prefix_output.protect(raw, "ctest")
    if protected != raw:
        return protected
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw
    if not text.endswith("\n") or any(c in text for c in "\r\x00\x1b"):
        return raw
    lines = text.split("\n")[:-1]
    # Literal references must not be confused with references introduced below.
    if any((match := START.fullmatch(line)) and match[3] == "@next" for line in lines):
        return raw
    output = lines.copy()
    for index in range(len(lines) - 1):
        start = START.fullmatch(lines[index])
        result = RESULT.fullmatch(lines[index + 1])
        if start and result and start[2] == result[1] and start[3] == result[2]:
            output[index] = start[1] + "@next"
    packed = (HEADER + "\n".join(output) + "\n").encode("utf-8")
    if len(packed) >= len(raw) * .8 or len(raw) - len(packed) < 40:
        return raw
    assert expand(packed) == raw
    return packed


def expand(raw):
    if raw.startswith(prefix_output.header("ctest").encode()):
        return prefix_output.expand(raw, "ctest")
    if not raw.startswith(HEADER.encode()):
        return raw
    try:
        text = raw[len(HEADER.encode()):].decode("utf-8")
    except UnicodeDecodeError:
        return raw
    if not text.endswith("\n") or any(c in text for c in "\r\x00\x1b"):
        return raw
    lines = text.split("\n")[:-1]
    references = 0
    for index in range(len(lines) - 1):
        start = START.fullmatch(lines[index])
        if start and start[3] == "@next":
            result = RESULT.fullmatch(lines[index + 1])
            if not result or start[2] != result[1]:
                return raw
            lines[index] = start[1] + result[2]
            references += 1
    if not references or (lines and (last := START.fullmatch(lines[-1])) and last[3] == "@next"):
        return raw
    return ("\n".join(lines) + "\n").encode("utf-8")
