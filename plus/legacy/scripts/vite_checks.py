"""Real finite Vite fixtures and frozen, exact per-stream adapter validation.

Usage: python3 vite_checks.py [EVIDENCE_DIRECTORY]
Optional tiktoken measures output tokens; all projects are synthetic.
"""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

import exact_routes
import hook


def check_vite(evidence=None):
    executable = shutil.which("vite")
    if not executable:
        print("SKIP: Vite unavailable")
        return
    try:
        import tiktoken
        tokenizer = tiktoken.get_encoding("o200k_base")
    except ImportError:
        tokenizer = None
    rows = []
    with tempfile.TemporaryDirectory(prefix="rtk-vite-check-") as directory:
        root = Path(directory)
        env = {**os.environ, "NO_COLOR": "1", "RTK_DISABLED": "1", "CI": "1"}
        env.pop("FORCE_COLOR", None)
        (root / "package.json").write_text('{"type":"module","private":true}\n')
        (root / "index.html").write_text('<script type="module" src="/main.js"></script>\n')
        main = 'document.body.textContent="VITE_SUCCESS_MARKER";\n' + "\n".join(
            f'import("./chunk_{i}.js").then(console.log);' for i in range(30))
        (root / "main.js").write_text(main)
        for index in range(30):
            (root / f"chunk_{index}.js").write_text(f'export const marker="COMPONENT_{index}";\n')
        output_path = "assets/deep_component_directory/shared_generated_chunk_outputs/[name].js"
        config = ('export default {build:{minify:false,rolldownOptions:{output:{'
                  f'entryFileNames:"{output_path}",chunkFileNames:"{output_path}"'
                  '}}},plugins:PLUGIN_LIST};\n')
        (root / "vite.config.js").write_text(config.replace("PLUGIN_LIST", "[]"))
        local_bin = root / "node_modules/.bin"
        local_bin.mkdir(parents=True)
        (local_bin / "vite").symlink_to(executable)
        env["PATH"] = str(local_bin) + os.pathsep + env["PATH"]

        def run(name, args, expected):
            original = subprocess.run(args, cwd=root, env=env, capture_output=True, timeout=60)
            assert original.returncode == expected, (name, original)
            with tempfile.TemporaryDirectory(dir=root) as temporary:
                replay = Path(temporary)
                shim = replay / args[0]
                shim.write_text(f"#!{sys.executable}\nimport os\n"
                                f"os.write(1,{original.stdout!r})\nos.write(2,{original.stderr!r})\n"
                                f"raise SystemExit({original.returncode})\n")
                shim.chmod(0o755)
                command = shlex.join(args)
                output = hook.process({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                       "permission_mode": "default", "tool_input": {"command": command}})
                rewritten = output.get("hookSpecificOutput", {}).get("updatedInput", {}).get("command", command)
                assert rewritten != command, (name, "Vite build route not integrated")
                filtered = subprocess.run(shlex.split(rewritten), cwd=root,
                                          env={**env, "PATH": str(replay) + os.pathsep + env["PATH"]},
                                          capture_output=True, timeout=30)
            assert filtered.returncode == expected, name
            streams = {}
            for stream in ["stdout", "stderr"]:
                raw, packed = getattr(original, stream), getattr(filtered, stream)
                assert exact_routes.expand(packed) == raw, (name, stream)
                streams[stream] = dict(native=raw.decode(), filtered=packed.decode())
            tokens = None
            if tokenizer:
                counts = [sum(len(tokenizer.encode(value[label], disallowed_special=()))
                              for value in streams.values()) for label in ["native", "filtered"]]
                tokens = dict(native=counts[0], filtered=counts[1],
                              percent=round(100 * (1 - counts[1] / counts[0]), 2) if counts[0] else 0)
            rows.append(dict(case=name, command=args, exit=expected, streams=streams, tokens=tokens))
            print(f"PASS: Vite {name}: full stdout/stderr reconstruction, exit {expected}; {tokens}", flush=True)
            return original, filtered

        original, filtered = run("success", ["vite", "build"], 0)
        assert b"chunk_29.js" in original.stdout and b"gzip:" in original.stdout
        assert (root / "dist/index.html").is_file()
        assert len(list((root / "dist").rglob("chunk_*.js"))) == 30
        assert filtered.stdout != original.stdout, "Repeated asset paths were not compacted"
        run("local-npx", ["npx", "--no-install", "vite", "build"], 0)
        warning = '[{name:"rtk-warning",buildStart(){this.warn("VITE_WARNING_MARKER");}}]'
        (root / "vite.config.js").write_text(config.replace("PLUGIN_LIST", warning))
        original, _ = run("warning", ["vite", "build"], 0)
        assert b"VITE_WARNING_MARKER" in original.stdout + original.stderr
        (root / "main.js").write_text('import "./MISSING_IMPORT_MARKER.js";\n')
        original, _ = run("build-error", ["vite", "build"], 1)
        assert b"MISSING_IMPORT_MARKER" in original.stdout + original.stderr
    if evidence:
        evidence = Path(evidence)
        evidence.mkdir(parents=True, exist_ok=True)
        result = dict(method="Real synthetic Vite output frozen and replayed through hook-selected adapter",
                      encoding="o200k_base" if tokenizer else None,
                      tokenizer_version=importlib.metadata.version("tiktoken") if tokenizer else None,
                      scope="Output content only; repeated asset paths favor this fixture, not billed savings",
                      version=subprocess.run([executable, "--version"], capture_output=True,
                                             check=True).stdout.decode().strip(), cases=rows,
                      adapter_sha256={name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                      for name in ["vite_routes.py", "prefix_output.py", "exact_routes.py", "hook.py"]})
        (evidence / "results.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    check_vite(sys.argv[1] if len(sys.argv) > 1 else None)
