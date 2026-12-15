"""Finite make/Ninja builds; utility/database/dry-run interfaces remain native."""
from pathlib import Path

TOOLS = {"make", "gmake", "ninja"}


def eligible(args):
    if not args or Path(args[0]).name not in TOOLS:
        return False
    ninja = Path(args[0]).name == "ninja"
    flags = {"-v", "--verbose", "--quiet"} if ninja else {
        "-s", "--silent", "--quiet", "-k", "--keep-going", "-B", "--always-make",
        "-i", "--ignore-errors", "-r", "--no-builtin-rules", "-R", "--no-builtin-variables",
        "-e", "--environment-overrides", "-w", "--print-directory", "--no-print-directory"}
    values = {"-C", "-f", "-j", "-k", "-l"} if ninja else {
        "-C", "--directory", "-f", "--file", "--makefile", "-I", "--include-dir", "-j", "--jobs", "-l", "--load-average"}
    index = 1
    while index < len(args):
        arg = args[index]
        if any(x in arg for x in ["-fdiagnostics-format", "--json", "--xml"]):
            return False
        if arg in flags:
            pass
        elif arg in values:
            if arg in {"-j", "--jobs", "-l", "--load-average"} and not ninja:
                if index + 1 < len(args) and args[index + 1].replace(".", "", 1).isdigit():
                    index += 1
            elif index + 1 < len(args):
                index += 1
            else:
                return False
        elif arg.startswith("-"):
            if not any((arg.startswith(option + "=") if option.startswith("--") else
                        arg.startswith(option) and len(arg) > len(option)) for option in values):
                return False
        index += 1
    return True
