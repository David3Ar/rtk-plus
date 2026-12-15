"""Finite local Vite builds; share only repeated asset-directory prefixes."""
from pathlib import Path
import re

import prefix_output

KIND = "vite"
ASSET = re.compile(r"((?:[^\s/]+/)+)([^\n]*\s+\d+(?:\.\d+)?\s+kB.*)")


def eligible(args):
    if not args:
        return False
    tool = Path(args[0]).name
    if tool == "vite":
        rest = args[1:]
    elif tool == "npx" and args[1:3] == ["--no-install", "vite"]:
        rest = args[3:]
    else:
        return False
    if not rest or rest[0] != "build":
        return False
    values = {"--target", "--outDir", "--assetsDir", "--assetsInlineLimit", "-c", "--config",
              "--base", "-l", "--logLevel", "--configLoader", "-m", "--mode"}
    boolean = {"--emptyOutDir", "--clearScreen"}
    optional = {"--sourcemap": {"inline", "hidden", "true", "false"},
                "--minify": {"oxc", "terser", "esbuild", "true", "false"}}
    positional = 0
    index = 1
    while index < len(rest):
        arg = rest[index]
        key, separator, value = arg.partition("=")
        if key in values:
            if not separator:
                index += 1
                if index >= len(rest) or rest[index].startswith("-"):
                    return False
            elif not value:
                return False
        elif key in boolean:
            if separator and value not in {"true", "false"}:
                return False
        elif key in optional:
            if separator and value not in optional[key]:
                return False
            if not separator and index + 1 < len(rest) and rest[index + 1] in optional[key]:
                index += 1
        elif arg.startswith("-"):
            return False
        else:
            positional += 1
            if positional > 1:
                return False
        index += 1
    return True


def compact(raw):
    return prefix_output.compact(raw, KIND, ASSET)


def expand(raw):
    return prefix_output.expand(raw, KIND)
