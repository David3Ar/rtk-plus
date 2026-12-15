"""Execute finite outer wrappers intact; use one exact codec on each raw stream."""
from functools import partial
import importlib
from pathlib import Path

import cpp_routes
import java_routes
import native_routes
import package_args
import prefix_output
import python_routes
import vite_routes

SCRIPTS = {"build", "test", "lint", "typecheck"}
KIND = "packages"
KINDS = {KIND, "cpp", "maven", "gradle", "vite", "rust", "go", "typescript", "vitest", "deno", "ruff"}


def _pytest(args):
    return (args and Path(args[0]).name == "pytest" and
            package_args.options(args[1:], {"-q", "-v", "-vv", "-s", "-rs", "-ra"},
                                 {"-W", "-k", "-m"}, selectors=True) is True)


def _inner(args, tools):
    if not args or Path(args[0]).name not in tools:
        return False
    if python_routes.eligible(args) or _pytest(args):
        return True
    try:
        return importlib.import_module("js_routes").eligible(args)
    except ModuleNotFoundError:
        return False


def eligible(args):
    if len(args) < 2:
        return False
    name = Path(args[0]).name
    command = args[1]
    if name in {"yarn", "bun"}:
        if command == "install":
            return package_args.install([name, *args[1:]])
        if command == "run" and len(args) >= 3 and args[2] in SCRIPTS:
            return package_args.script_selectors(args[3:])
        if name == "yarn":
            return command == "test" and len(args) == 2
        return False  # Direct Bun test/check have no demonstrated useful codec yet.
    if name == "poetry":
        if command in {"install", "sync"}:
            return len(args) == 2
        return command == "run" and _inner(args[2:], {"pytest", "ruff"})
    if name in {"npm", "pnpm"}:
        if command in ({"install", "ci"} if name == "npm" else {"install"}):
            return package_args.install([name, *args[1:]])
        if command == "run" and len(args) >= 3 and args[2] in SCRIPTS:
            # Literal selectors are safe; new script flags/reporters require review.
            return len(args) == 3 or (args[3] == "--" and all(
                arg and not arg.startswith(("-", "@")) and "=" not in arg for arg in args[4:]))
        if command in (SCRIPTS if name == "pnpm" else {"test"}):
            return len(args) == 2
        return name == "pnpm" and command == "exec" and _inner(args[2:], {"tsc"})
    if name in {"pip", "pip3"}:
        return command == "install" and package_args.install(["pip", *args[1:]])
    if name != "uv":
        return False
    if command == "pip":
        return len(args) >= 3 and args[2] == "install" and package_args.install(["uv", *args[2:]])
    if command == "sync":
        return package_args.options(args[2:], {"--offline", "--no-install-project", "--no-install-workspace"})
    if command == "run":
        index = 2
        while index < len(args) and args[index].startswith("-"):
            if args[index] in {"--offline", "--no-project"}:
                index += 1
            elif args[index] == "--python" and index + 1 < len(args) and not args[index + 1].startswith("-"):
                index += 2
            else:
                return False
        return _inner(args[index:], {"pytest", "ruff"})
    return False


def _candidates():
    candidates = [cpp_routes.compact, vite_routes.compact, python_routes.compact]
    candidates += [partial(java_routes.compact, family=kind) for kind in ("maven", "gradle")]
    candidates += [partial(native_routes.compact, family=kind) for kind in ("rust", "go")]
    try:
        module = importlib.import_module("js_routes")
        candidates += [partial(module.compact, family=kind) for kind in ("typescript", "vitest", "deno")]
    except ModuleNotFoundError:
        pass
    return candidates


def compact(raw):
    protected = prefix_output.protect(raw, KIND)
    if protected != raw:
        return protected
    # Each candidate sees original bytes; never stack dictionaries or rerun a tool.
    return min([raw, *(candidate(raw) for candidate in _candidates())], key=len)


def expand(raw):
    try:
        kind = raw.split(b"\n", 1)[0].decode("utf-8").split()[1]
        return prefix_output.expand(raw, kind) if kind in KINDS else raw
    except (ValueError, KeyError, IndexError, UnicodeError):
        return raw
