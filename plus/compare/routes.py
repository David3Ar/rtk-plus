"""Part-B route comparison: native vs legacy Python route vs upstream vs rtk-plus.

Usage: python3 -I routes.py UPSTREAM_BIN PLUS_BIN [--only FAMILY,..] [--json OUT] [--dump DIR]

Every case is rebuilt from scratch in a fixed directory before each live run, so
build tools never answer from a warm cache. The legacy route is computed offline
from the captured native bytes with plus/legacy/scripts. Upstream and rtk-plus
run the way the hook runs them: `BIN rewrite -- CMD`, then the rewritten
command. Without a rewrite the agent sees native output. A pipe case
(`sh -c PIPELINE`) has the whole pipeline rewritten and runs it in sh, with
`rtk` on PATH resolving to BIN.

Per variant:
  exact  expand(stdout), expand(stderr) equal native after timing normalisation;
         for a layout case, after also removing whitespace, box drawing and
         terminal escapes
  kept   not exact, but every case marker is present
  LOST   a marker is missing or the exit code differs
decision:  "upstream" when upstream keeps every marker and the exit code and is
           no larger than the lossless route (an exact upstream gets the
           byte budget below), otherwise "port". Lossless alone is no reason
           to replace an upstream filter.
plus PASS: at least as good as the decided reference (exact > kept > LOST) and
           bytes <= reference * 1.03 + 32. Test-run cases (`summary=True`) need
           only "kept": a summary with every marker is what the test-run rule asks.
"""
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "legacy/scripts"))
sys.path.insert(0, str(HERE))
import exact_routes as X  # noqa: E402  legacy dispatcher and codecs
import route_cases  # noqa: E402

ROOT = Path("/tmp/rtk-plus-routes")
CACHE = Path("/tmp/rtk-plus-routes-cache")
ANSI = re.compile(rb"\x1b\[[0-?]*[ -/]*[@-~]")
TIMING = [
    (re.compile(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)?"), b"<DATE>"),
    (re.compile(rb"\b\d\d:\d\d:\d\d\b"), b"<CLOCK>"),
    (re.compile(rb"/(?:private/)?var/folders/[^\s'\"]+"), b"<TMPFILE>"),
    (re.compile(rb"\b(\w+)-[0-9a-f]{6}\.o\b"), rb"\1-<HASH>.o"),
    (re.compile(r"\b\d+(?:\.\d+)?\s?(?:ms|µs|us|ns|s|sec|secs|seconds|m)\b".encode()), b"<T>"),
    (re.compile(rb"\b\d+%"), b"<PCT>"),
    # vitest lists only the phases it measured, in order of their share.
    (re.compile(rb"(Duration\s+<T>) \([^)\n]*\)"), rb"\1 (<BREAKDOWN>)"),
]
# What a layout case may change: whitespace, box drawing (U+2500-U+257F),
# terminal escapes (OSC 8 links, CSI).
LAYOUT = re.compile(rb"\x1b\]8;[^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~]|\s+|\xe2[\x94\x95][\x80-\xbf]")
RANK = {"exact": 2, "kept": 1, "LOST": 0}


def run(argv, cwd, env):
    try:
        p = subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=600)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, b"", str(e).encode()


def fresh(case, env):
    shutil.rmtree(ROOT / case.name, ignore_errors=True)
    (ROOT / case.name).mkdir(parents=True)
    case.setup(ROOT / case.name, env)
    return ROOT / case.name / case.cwd


def rewritten(binary, argv, cwd, env):
    code, out, _ = run([binary, "rewrite", "--", shlex.join(argv)], cwd, env)
    command = out.decode(errors="replace").strip()
    if code is None or not command.startswith("rtk "):
        return None
    return [binary, *shlex.split(command)[1:]]


def piped(binary, argv, cwd, env):
    """A pipe case (`sh -c PIPELINE`): the hook's rewrite of PIPELINE, run by sh
    with `rtk` on PATH resolving to BINARY."""
    code, out, _ = run([binary, "rewrite", "--", argv[2]], cwd, env)
    command = out.decode(errors="replace").strip()
    if code is None or not command or command == argv[2]:
        return None, env
    shim = CACHE / "shim" / hashlib.sha256(binary.encode()).hexdigest()[:12]
    shim.mkdir(parents=True, exist_ok=True)
    if not (shim / "rtk").exists():
        (shim / "rtk").symlink_to(binary)
    return [argv[0], "-c", command], {**env, "PATH": f"{shim}:{env['PATH']}"}


def live(binary, case, env):
    env = {**env, **case.env}
    cwd = fresh(case, env)
    if not binary:
        argv = case.argv
    elif case.pipe:
        argv, env = piped(binary, case.argv, cwd, env)
    else:
        argv = rewritten(binary, case.argv, cwd, env)
    result = run(argv or case.argv, cwd, env)
    return result, argv is not None


def legacy_kind(args):
    """Mirror of exact_routes.main dispatch: which codec sees stdout / stderr."""
    build = X.cmake_routes.eligible(args)
    ctest = build and Path(args[0]).name == "ctest"
    cpp = X.cpp_routes.eligible(args) or (build and not ctest) or X.build_routes.eligible(args)
    for test, codec in ((X.package_routes.eligible(args), X.package_routes.compact),
                        (X.python_routes.eligible(args), X.python_routes.compact)):
        if test:
            return codec, codec
    for module in (X.js_routes, X.native_routes, X.java_routes):
        if module.eligible(args):
            family = module.kind(args)
            return (lambda raw: module.compact(raw, family)), (lambda raw: module.compact(raw, family))
    if X.vite_routes.eligible(args):
        return X.vite_routes.compact, X.vite_routes.compact
    err = (lambda raw: X.compact(raw, "cpp")) if cpp else None
    kind = "ctest" if ctest else "cpp" if cpp else args[0]
    return (lambda raw: X.compact(raw, kind)), err


def legacy(args, native, cwd):
    if not X.eligible(args):
        return None
    code, out, err = native
    previous = os.getcwd()
    os.chdir(cwd)  # rg route checks that matched paths exist
    try:
        out_codec, err_codec = legacy_kind(args)
        # git/rg records are only compacted on success; every other route always.
        failed_plain = args[0] in {"git", "rg"} and code != 0
        stdout = out if failed_plain else out_codec(out)
        return code, stdout, err_codec(err) if err_codec else err
    finally:
        os.chdir(previous)


def norm(raw, unordered):
    raw = ANSI.sub(b"", raw)
    for pattern, repl in TIMING:
        raw = pattern.sub(repl, raw)
    return b"\n".join(sorted(raw.split(b"\n"))) if unordered else raw


def judge(native, result, case):
    code, out, err = result
    full = X.expand(out), X.expand(err)
    exact = all(norm(a, case.unordered) == norm(b, case.unordered)
                for a, b in zip(full, native[1:]))
    if case.layout and not exact:
        exact = all(LAYOUT.sub(b"", norm(a, False)) == LAYOUT.sub(b"", norm(b, False))
                    for a, b in zip(full, native[1:]))
    visible = ANSI.sub(b"", full[0] + full[1])
    missing = [m for m in case.markers if m.encode() not in visible]
    status = "LOST" if missing or code != native[0] else "exact" if exact else "kept"
    return {"status": status, "missing": missing, "exit": code,
            "bytes": len(ANSI.sub(b"", out + err))}


def within(row, budget):
    return row["bytes"] <= budget * 1.03 + 32


def evaluate(case, env, upstream, plus):
    native, _ = live(None, case, env)
    old = legacy(case.argv, native, ROOT / case.name / case.cwd)
    row = {"case": case.name, "family": case.family, "native_exit": native[0],
           "native_bytes": len(ANSI.sub(b"", native[1] + native[2])),
           "legacy": judge(native, old or native, case), "legacy_routed": old is not None}
    for label, binary in (("upstream", upstream), ("plus", plus)):
        result, routed = live(binary, case, env)
        row[label] = {**judge(native, result, case), "routed": routed}
    up, budget = row["upstream"], row["legacy"]["bytes"]
    take = (up["status"] == "exact" and within(up, budget)) or (
        up["status"] == "kept" and up["bytes"] <= budget)
    row["decision"] = "upstream" if take else "port"
    ref = up if take else row["legacy"]
    need = min(RANK[ref["status"]], RANK["kept"]) if case.summary else RANK[ref["status"]]
    row["plus_pass"] = (RANK[row["plus"]["status"]] >= need
                        and within(row["plus"], ref["bytes"]))
    return row, native, old


def dump(directory, case, native, old):
    target = Path(directory) / case.name
    target.mkdir(parents=True, exist_ok=True)
    meta = {"argv": case.argv, "cwd": str(ROOT / case.name / case.cwd), "exit": native[0],
            "legacy_routed": old is not None}
    (target / "case.json").write_text(json.dumps(meta, indent=2) + "\n")
    for label, result in (("native", native), ("legacy", old or native)):
        (target / f"{label}.stdout").write_bytes(result[1])
        (target / f"{label}.stderr").write_bytes(result[2])


def show(row):
    cell = lambda v: f"{v['status']:5} {v['bytes']:7}{'' if v.get('routed', True) else '*'}"
    print(f"{row['case']:28} native {row['native_bytes']:7} | legacy {cell(row['legacy'])}"
          f" | upstream {cell(row['upstream'])} | plus {cell(row['plus'])}"
          f" | {'PASS' if row['plus_pass'] else 'FAIL'} {row['decision']}", flush=True)
    for label in ("legacy", "upstream", "plus"):
        if row[label]["missing"]:
            print(f"    {label} missing: {row[label]['missing']}")


def environment():
    toolbox = Path.home() / ".agents/harness-skills/toolbox"
    env = {**os.environ, "NO_COLOR": "1", "CARGO_TERM_COLOR": "never", "TERM": "dumb",
           "RTK_TELEMETRY_DISABLED": "1", "RTK_DB_PATH": str(CACHE / f"rtk-{os.getpid()}/history.db"),
           "RTK_TEE_DIR": str(CACHE / f"rtk-{os.getpid()}/tee"), "GOCACHE": str(CACHE / "go-build"),
           "GOFLAGS": "-mod=mod", "DENO_DIR": str(CACHE / "deno"),
           "UV_CACHE_DIR": str(CACHE / "uv"), "GRADLE_USER_HOME": str(CACHE / "gradle"),
           "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "TOOLBOX": str(toolbox),
           "PATH": os.pathsep.join([str(toolbox / "python/.venv/bin"),
                                    str(toolbox / "node/node_modules/.bin"), os.environ["PATH"]])}
    for key in ("FORCE_COLOR", "CLICOLOR_FORCE", "RTK_DISABLED"):
        env.pop(key, None)
    (CACHE / f"rtk-{os.getpid()}/tee").mkdir(parents=True, exist_ok=True)
    return env


def option(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else None


def main():
    upstream, plus = (os.path.abspath(p) for p in sys.argv[1:3])  # cases run in fixture dirs
    only = set(option("--only").split(",")) if option("--only") else None
    env, rows = environment(), []
    for case in route_cases.CASES:
        if only and case.family not in only:
            continue
        if not all(shutil.which(tool, path=env["PATH"]) for tool in case.tools):
            print(f"{case.name:28} SKIP (missing {', '.join(case.tools)})")
            continue
        row, native, old = evaluate(case, env, upstream, plus)
        rows.append(row)
        show(row)
        if option("--dump"):
            dump(option("--dump"), case, native, old)
    passed = sum(row["plus_pass"] for row in rows)
    print(f"\nplus PASS {passed}/{len(rows)}   (* = not rewritten, agent sees native output)")
    if option("--json"):
        Path(option("--json")).write_text(json.dumps(rows, indent=2) + "\n")
    raise SystemExit(0 if passed == len(rows) else 1)


if __name__ == "__main__":
    main()
