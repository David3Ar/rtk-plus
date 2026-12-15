"""Measure synthetic output with real tokenizers; save streams and check contracts.

Requires tiktoken, pytest, cargo, node and eslint. No application project is run.
Usage: python measure_tokens.py OUTPUT_DIRECTORY
"""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import tiktoken


def prepare(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "src").mkdir(exist_ok=True)
    names = [f"identity_{i:02d}" for i in range(30)]
    (root / "test_pass.py").write_text("\n".join(
        f"def test_{n}(): assert 2 + 2 == 4" for n in names) + "\n")
    (root / "test_diagnostic.py").write_text(
        'import pytest, warnings\ndef test_warn(): warnings.warn("WARNING_PRESERVE")\n'
        'def test_skip(): pytest.skip("SKIP_PRESERVE")\n'
        'def test_fail(): assert 4 == 9, "ASSERT_PRESERVE"\n')
    (root / "Cargo.toml").write_text(
        '[package]\nname="rtk_token_fixture"\nversion="0.0.0"\nedition="2021"\n')
    (root / "src/lib.rs").write_text("\n".join(
        f"#[test] fn {n}() {{ assert_eq!(2 + 2, 4); }}" for n in names)
        + '\n#[test] fn failing_identity() { println!("STDOUT_PRESERVE"); '
        + 'assert_eq!(4, 9, "ASSERT_PRESERVE"); }\n')
    (root / "fixture.test.mjs").write_text(
        "import test from 'node:test'; import assert from 'node:assert/strict';\n"
        + "\n".join(f"test('{n}', () => assert.equal(4, 4));" for n in names)
        + "\ntest('failing_identity', () => assert.equal(4,9,'ASSERT_PRESERVE'));\n")
    (root / "eslint.config.mjs").write_text(
        "export default [{rules:{'no-unused-vars':'error','no-undef':'error'}}];\n")
    (root / "bad.js").write_text("const unused = 1;\nmissingAmount();\n")
    (root / "repeated.js").write_text("missingAmount();\n" * 40)
    (root / "normal.txt").write_text("a\nb\nc\nd\n")
    (root / "untracked file.txt").write_text("a\nb\n")
    return names


def main():
    out = Path(sys.argv[1]).resolve()
    names = prepare(out / "fixture")
    (out / "tokens.json").unlink(missing_ok=True)
    cwd = out / "fixture"
    binary = Path(os.environ.get("RTK_MEASURE_BINARY", str(Path.home() / ".local/share/rtk-codex/rtk")))
    env = {**os.environ, "NO_COLOR": "1", "CARGO_TERM_COLOR": "never",
           "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "RTK_DISABLED": "1"}
    env.pop("FORCE_COLOR", None)
    encodings = {name: tiktoken.get_encoding(name)
                 for name in ["o200k_base", "cl100k_base"]}
    cases = [
        ("pytest-pass", ["pytest", "-v", "test_pass.py"], ["pytest", "-v", "test_pass.py"],
         [f"test_{n}" for n in names] + ["30 passed"], 0),
        ("pytest-diagnostics", ["pytest", "-q", "-ra", "test_diagnostic.py"],
         ["pytest", "-q", "-ra", "test_diagnostic.py"],
         ["WARNING_PRESERVE", "SKIP_PRESERVE", "ASSERT_PRESERVE", "test_fail"], 1),
        ("cargo-pass", ["cargo", "test", "--offline", "identity_"],
         ["cargo", "test", "--offline", "identity_"], names + ["30 passed"], 0),
        ("cargo-diagnostics", ["cargo", "test", "--offline", "failing_identity", "--", "--nocapture"],
         ["cargo", "test", "--offline", "failing_identity", "--", "--nocapture"],
         ["STDOUT_PRESERVE", "ASSERT_PRESERVE", "failing_identity", "left: 4", "right: 9"], 101),
        ("node-tap", ["node", "--test", "--test-reporter=tap", "fixture.test.mjs"],
         ["test", "node", "--test", "--test-reporter=tap", "fixture.test.mjs"],
         names + ["ASSERT_PRESERVE", "expected: 9", "actual: 4", "# tests 31", "# fail 1"], 1),
        ("eslint", ["eslint", "bad.js"], ["lint", "bad.js"],
         ["no-undef", "no-unused-vars", "missingAmount", "2:1", "1:7"], 1),
        ("eslint-repeated", ["eslint", "repeated.js"], ["lint", "repeated.js"],
         ["no-undef", "missingAmount", "1:1", "40:1"], 1),
        ("eslint-json", ["eslint", "bad.js", "--format=json"],
         ["lint", "bad.js", "--format=json"], ["filePath", "ruleId"], 1),
        ("wc", ["wc", "-l", "normal.txt", "untracked file.txt"],
         ["wc", "-l", "normal.txt", "untracked file.txt"],
         ["normal.txt", "untracked file.txt"], 0),
    ]
    # Compile only this synthetic fixture before measuring; avoid a cold/warm bias.
    subprocess.run(["cargo", "test", "--offline", "--no-run"], cwd=cwd,
                   env=env, check=True, capture_output=True)
    rows = []
    for name, native, filtered, markers, expected in cases:
        original = subprocess.run(native, cwd=cwd, env=env, capture_output=True, timeout=60)
        # Replay a single real execution into RTK: identical timings, IDs and streams.
        # Normal lint requests JSON internally; freeze that formatter's full report too.
        with tempfile.TemporaryDirectory(prefix="rtk-replay-") as temporary:
            replay = Path(temporary)
            for stream in ["stdout", "stderr"]:
                (replay / stream).write_bytes(getattr(original, stream))
            if name in {"eslint", "eslint-repeated"}:
                structured = subprocess.run(["eslint", native[1], "--format=json"],
                                            cwd=cwd, env=env, capture_output=True, timeout=60)
                (replay / "stdout").write_bytes(structured.stdout)
                (replay / "stderr").write_bytes(structured.stderr)
            shim = replay / native[0]
            shim.write_text(f"#!{sys.executable}\nimport os\nfrom pathlib import Path\n"
                            f"p=Path({str(replay)!r})\n"
                            "os.write(1,(p/'stdout').read_bytes())\n"
                            "os.write(2,(p/'stderr').read_bytes())\n"
                            f"raise SystemExit({original.returncode})\n")
            shim.chmod(0o755)
            compact = subprocess.run([str(binary), *filtered], cwd=cwd,
                                     env={**env, "PATH": str(replay)+os.pathsep+env["PATH"]},
                                     capture_output=True, timeout=60)
        pair = [original, compact]
        assert all(p.returncode == expected for p in pair), name
        texts = [(p.stdout + p.stderr).decode("utf-8") for p in pair]
        for marker in markers:
            assert all(marker in text for text in texts), (name, marker)
        if name == "node-tap":
            # Whitelist only the intended duplicate-header removal and runtime jitter.
            def normalize_tap(text):
                lines = text.splitlines()
                retained = []
                for index, line in enumerate(lines):
                    if line.startswith("# Subtest: ") and index + 1 < len(lines):
                        match = re.fullmatch(r"ok \d+ - (.*)", lines[index + 1])
                        if match and match[1] == line[len("# Subtest: "):]:
                            continue
                    retained.append(re.sub(r"(duration_ms: |# duration_ms )\d+(?:\.\d+)?",
                                           r"\1<TIME>", line))
                return retained
            assert normalize_tap(texts[0]) == normalize_tap(texts[1]), name
            assert pair[0].stderr == pair[1].stderr, name
        if name.startswith("cargo"):
            def normalize(text):
                text = re.sub(r"\d+\.\d+s", "<TIME>", text)
                return re.sub(r"(thread '[^']+' \()\d+(\) panicked)", r"\1<PID>\2", text)
            assert normalize(pair[0].stderr.decode()) == normalize(pair[1].stderr.decode()), name
        if name == "pytest-diagnostics":
            normalize = lambda text: re.sub(r"\d+\.\d+s", "<TIME>", text)
            assert normalize(texts[0]) == normalize(texts[1]), name
        if name == "eslint-json":
            assert (pair[0].stdout, pair[0].stderr) == (pair[1].stdout, pair[1].stderr)
        if name in {"eslint", "eslint-repeated"}:
            structured = subprocess.run(["eslint", native[1], "--format=json"],
                                        cwd=cwd, env=env, capture_output=True)
            for file in json.loads(structured.stdout):
                for diagnostic in file["messages"]:
                    for detail in [file["filePath"], diagnostic["message"], "error",
                                   diagnostic["ruleId"],
                                   f'{diagnostic["line"]}:{diagnostic["column"]}']:
                        assert detail in texts[1], (name, detail)
        if name == "wc":
            assert re.findall(r"\d+", texts[0]) == re.findall(r"\d+", texts[1])
        tokens = {}
        for encoding, tokenizer in encodings.items():
            # Count both streams separately; no invented concatenation boundary.
            counts = [sum(len(tokenizer.encode(stream.decode("utf-8"), disallowed_special=()))
                          for stream in (p.stdout, p.stderr)) for p in pair]
            tokens[encoding] = dict(native=counts[0], filtered=counts[1],
                                    saved=counts[0]-counts[1],
                                    percent=round(100*(1-counts[1]/counts[0]), 2))
        for label, result in zip(["native", "filtered"], pair):
            for stream in ["stdout", "stderr"]:
                (out / f"{name}.{label}.{stream}").write_bytes(getattr(result, stream))
        rows.append(dict(case=name, native=native, filtered=filtered, exit=expected,
                         markers=markers, tokens=tokens))
        print(name, tokens["o200k_base"], flush=True)
    result = dict(tokenizer_version=importlib.metadata.version("tiktoken"),
                  method="Real native output frozen and replayed through repaired filters; lint JSON also frozen",
                  binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  scope="output content only; not billing or exact current-model encoding", cases=rows)
    (out / "tokens.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
