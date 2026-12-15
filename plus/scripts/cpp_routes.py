"""Reversible filename sharing for plain Clang/GCC C and C++ diagnostics."""
from pathlib import Path
import re
import prefix_output

HEADER = "RTK-PREFIX-v1 cpp (expand @N: at line start; other lines unchanged)\n"


def is_compiler(command):
    return re.fullmatch(r"(?:cc|gcc|clang|c\+\+|g\+\+|clang\+\+)(?:-\d+(?:\.\d+)*)?",
                        Path(command).name) is not None


def eligible(args):
    if not args or not is_compiler(args[0]):
        return False
    # Exact interfaces and hidden response-file arguments stay native.
    exact = ("-M", "-fdiagnostics-format", "-serialize-diagnostics",
             "--serialize-diagnostics", "-Xclang", "-dump", "-print", "@",
             "--help", "--version", "-cc1", "--preprocess", "--output",
             "-fdiagnostics-parseable-fixits", "-fdiagnostics-print-source-range-info")
    return not any(arg in {"-E", "-o-"} or arg.startswith(exact)
                   or (arg == "-o" and args[index + 1:index + 2] == ["-"])
                   for index, arg in enumerate(args) if index > 0)


def compact(raw):
    return prefix_output.compact(raw, "cpp",
        r"(.+?:)(\d+(?::\d+)?: (?:fatal error|error|warning|note|remark): .*)")


def expand(raw):
    return prefix_output.expand(raw, "cpp")
