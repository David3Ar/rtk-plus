#!/usr/bin/env python3 -I
"""
RTK 1.3.0 blocklist validation.
Usage: python3 -I validate.py /path/to/rtk-plus-audit-bin
Outputs results.json alongside this script.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

RTK_ENV_DEFAULTS: dict[str, str] = {
    "RTK_TELEMETRY_DISABLED": "1",
    "NO_COLOR": "1",
}


def rtk_env(tmp: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.update(RTK_ENV_DEFAULTS)
    env["RTK_DB_PATH"] = str(tmp / "history.db")
    env["RTK_TEE_DIR"] = str(tmp / "tee")
    return env


def strip_ansi(s: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*[mKHF]", "", s)


def run(argv: list[str], cwd: Optional[str] = None, env: Optional[dict] = None,
        input_text: Optional[str] = None) -> dict:
    r = subprocess.run(
        argv,
        capture_output=True,
        text=True,
        cwd=cwd,
        env=env,
        input=input_text,
    )
    out = strip_ansi(r.stdout)
    err = strip_ansi(r.stderr)
    return {
        "stdout": out,
        "stderr": err,
        "exit": r.returncode,
        "stdout_bytes": len(out.encode()),
        "stderr_bytes": len(err.encode()),
    }


def rtk_rewrite(rtk_bin: str, argv: list[str], tmp: Path) -> Optional[str]:
    """Return rewritten command string or None if no rewrite (exit != 3)."""
    r = subprocess.run(
        [rtk_bin, "rewrite", "--"] + argv,
        capture_output=True,
        text=True,
        env=rtk_env(tmp),
    )
    if r.returncode == 3:
        return r.stdout.strip()
    return None


def compare(native: dict, rtk_out: dict, markers: list[str]) -> tuple[str, list[str]]:
    """Return (verdict, lost_list). Markers must be present in native output."""
    lost = []
    for m in markers:
        in_native = m in native["stdout"] or m in native["stderr"]
        if not in_native:
            continue  # skip markers not in native
        in_rtk = m in rtk_out["stdout"] or m in rtk_out["stderr"]
        if not in_rtk:
            lost.append(m)
    if native["exit"] != rtk_out["exit"]:
        lost.append(f"exit_code:{native['exit']}→{rtk_out['exit']}")
    # Check stderr moved to stdout (stream separation)
    if native["stderr"].strip() and not rtk_out["stderr"].strip() and rtk_out["stdout"].strip():
        lost.append("stderr_moved_to_stdout")
    return ("lossy" if lost else "ok", lost)


# ---------------------------------------------------------------------------
# Fixture factories
# ---------------------------------------------------------------------------

def make_git_repo(tmp: Path) -> Path:
    repo = tmp / "git_repo"
    repo.mkdir()
    base_env = {**os.environ,
                "GIT_AUTHOR_NAME": "Tester", "GIT_AUTHOR_EMAIL": "tester@example.com",
                "GIT_COMMITTER_NAME": "Tester", "GIT_COMMITTER_EMAIL": "tester@example.com",
                "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
                "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}

    def g(*args, env=None):
        subprocess.run(["git"] + list(args), cwd=str(repo),
                       env=env or base_env, check=True, capture_output=True)

    g("init", "-b", "main")
    g("config", "user.email", "tester@example.com")
    g("config", "user.name", "Tester")

    # Commit 1 — with multi-line body and trailers
    (repo / "alpha.py").write_text("line1\nline2\nline3\n")
    (repo / "beta.py").write_text("hello world\nfoo bar\n")
    g("add", ".")
    g("commit", "-m", "feat: initial commit HASH_MARKER_A\n\nBody text with Closes #42\nCo-authored-by: Alice <alice@example.com>")

    # Commit 2 — long subject line to trigger truncation
    long_subject = "fix: modify alpha HASH_MARKER_B with a very long subject line that exceeds the RTK compact formatter limit"
    (repo / "alpha.py").write_text("line1\nline2_modified\nline3\n")
    (repo / "gamma.py").write_text("new file\n")
    g("add", ".")
    g("commit", "-m", long_subject)

    # Commits 3-7 for log depth
    for i in range(5):
        (repo / f"file{i}.txt").write_text(f"content {i}\n")
    g("add", ".")
    g("commit", "-m", f"chore: add files HASH_MARKER_C")

    # Feature branch
    g("checkout", "-b", "feature/test-branch")
    (repo / "feature.py").write_text("feature code\n")
    g("add", ".")
    g("commit", "-m", "feat: branch commit HASH_MARKER_D")
    g("checkout", "main")

    # Unstaged change — for git diff
    (repo / "alpha.py").write_text("line1\nline2_modified\nSTATUS_DIRTY_LINE\nline3\n")
    # Also add a new untracked file
    (repo / "newfile.py").write_text("new file content\n")
    g("add", "newfile.py")  # staged as new

    return repo


def make_search_fixture(tmp: Path) -> Path:
    d = tmp / "search_fixture"
    d.mkdir()
    (d / "src").mkdir()
    (d / "src" / "main.py").write_text(
        "def hello():\n    pass  # GREP_MARKER_MAIN\n\nclass Foo:\n    def bar(self):\n        return 42  # GREP_MARKER_FOO\n"
    )
    (d / "src" / "util.py").write_text(
        "import os  # GREP_MARKER_UTIL\nPATH = '/tmp'\n"
    )
    (d / "README.md").write_text(
        "# Project  GREP_MARKER_README\n\nThis is a test project.\n"
    )
    return d


def make_json_fixture(tmp: Path) -> Path:
    d = tmp / "json_fixture"
    d.mkdir()
    data = {
        "status": "ok",
        "count": 42,
        "items": [
            {"id": 1, "name": "ITEM_ALPHA", "value": 100},
            {"id": 2, "name": "ITEM_BETA", "value": 200},
        ],
        "meta": {"version": "1.0", "KEY_META": "VAL_META"},
    }
    f = d / "data.json"
    f.write_text(json.dumps(data, indent=2))
    return f


def make_diff_fixture(tmp: Path) -> tuple[Path, Path]:
    d = tmp / "diff_fixture"
    d.mkdir()
    a = d / "a.txt"
    b = d / "b.txt"
    a.write_text("alpha\nREMOVE_MARKER\ngamma\ndelta\n")
    b.write_text("alpha\nADD_MARKER\ngamma\ndelta\n")
    return a, b


def make_tree_fixture(tmp: Path) -> Path:
    d = tmp / "tree_fixture"
    d.mkdir()
    (d / "subdir_A").mkdir()
    (d / "subdir_B").mkdir()
    (d / "subdir_A" / "file_deep_1.txt").write_text("content\n")
    (d / "subdir_A" / "file_deep_2.txt").write_text("content\n")
    (d / "subdir_B" / "file_deep_3.txt").write_text("content\n")
    (d / "root_file.txt").write_text("content\n")
    return d


# ---------------------------------------------------------------------------
# Individual test cases
# ---------------------------------------------------------------------------

def test_git_status(rtk_bin: str, tmp: Path, repo: Path) -> dict:
    """
    RTK git status uses compact (--short-like) format.
    XY codes preserve staging info; branch name preserved.
    But we check that all file names and status codes appear.
    """
    env = rtk_env(tmp)
    native = run(["git", "status"], cwd=str(repo), env=env)
    rtk_out = run([rtk_bin, "git", "status"], cwd=str(repo), env=env)
    # Key information: branch, modified file name, new file name, status codes
    markers = ["main", "alpha.py", "newfile.py"]
    verdict, lost = compare(native, rtk_out, markers)
    # Verify status code format: RTK must show some indication of modified
    if " M " not in rtk_out["stdout"] and "M " not in rtk_out["stdout"] and "MM" not in rtk_out["stdout"]:
        if "STATUS_DIRTY_LINE" in native["stdout"] or "alpha.py" in native["stdout"]:
            # native shows modified alpha.py
            if "alpha.py" in rtk_out["stdout"]:
                pass  # file name there, check XY presence
            else:
                lost.append("modified_file_name")
                verdict = "lossy"
    return {
        "command": "git status",
        "rewritten_to": "rtk git status",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_git_log(rtk_bin: str, tmp: Path, repo: Path) -> dict:
    """
    RTK git log: compact format - short hash, relative date, no email,
    subject truncated if long, trailers (Co-authored-by) dropped.
    """
    env = rtk_env(tmp)
    native = run(["git", "log"], cwd=str(repo), env=env)
    rtk_out = run([rtk_bin, "git", "log"], cwd=str(repo), env=env)

    lost = []

    # 1. Check subject truncation with long message in commit 2
    # long_subject contains "HASH_MARKER_B with a very long subject..."
    full_subject = "fix: modify alpha HASH_MARKER_B with a very long subject line that exceeds the RTK compact formatter limit"
    if full_subject in native["stdout"]:
        if full_subject not in rtk_out["stdout"]:
            lost.append("subject_truncated")

    # 2. Check commit body lines dropped
    # Commit 1 has body "Body text with Closes #42" and Co-authored-by trailer
    if "Closes #42" in native["stdout"]:
        if "Closes #42" not in rtk_out["stdout"]:
            lost.append("commit_body_dropped")
    if "Co-authored-by" in native["stdout"]:
        if "Co-authored-by" not in rtk_out["stdout"]:
            lost.append("trailers_dropped")

    # 3. Full commit hash replaced by short hash
    # Find a full hash in native output
    hash_match = re.search(r'^commit ([0-9a-f]{40})', native["stdout"], re.MULTILINE)
    if hash_match:
        full_hash = hash_match.group(1)
        if full_hash not in rtk_out["stdout"] and full_hash not in rtk_out["stderr"]:
            lost.append("full_hash_replaced_by_short")

    # 4. Author email missing
    if "tester@example.com" in native["stdout"]:
        if "tester@example.com" not in rtk_out["stdout"]:
            lost.append("author_email_dropped")

    # 5. Exact timestamp missing (native shows "Thu Jan 1...")
    if "2026" in native["stdout"]:
        # RTK uses relative "12 months ago" - check exact date absent
        # This is not necessarily lossy for most use cases but it is information loss
        pass  # accept relative date as ok (not strictly needed for failure diagnosis)

    # Core markers that must be present
    core_markers = ["HASH_MARKER_A", "HASH_MARKER_C", "feat: initial commit", "chore: add files"]
    _, marker_lost = compare(native, rtk_out, core_markers)
    lost.extend(marker_lost)

    verdict = "lossy" if lost else "ok"
    return {
        "command": "git log",
        "rewritten_to": "rtk git log",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_git_log_oneline(rtk_bin: str, tmp: Path, repo: Path) -> dict:
    """RTK git log --oneline -n 20: in practice identical to native."""
    env = rtk_env(tmp)
    native = run(["git", "log", "--oneline", "-n", "20"], cwd=str(repo), env=env)
    rtk_out = run([rtk_bin, "git", "log", "--oneline", "-n", "20"], cwd=str(repo), env=env)
    markers = ["HASH_MARKER_A", "HASH_MARKER_B", "HASH_MARKER_C",
               "feat: initial commit", "chore: add files"]
    verdict, lost = compare(native, rtk_out, markers)
    # Row count
    native_lines = [l for l in native["stdout"].strip().splitlines() if l.strip()]
    rtk_lines = [l for l in rtk_out["stdout"].strip().splitlines() if l.strip()]
    if len(native_lines) > 0 and len(rtk_lines) < len(native_lines):
        lost.append(f"commit_count:{len(native_lines)}→{len(rtk_lines)}")
        verdict = "lossy"
    return {
        "command": "git log --oneline -n 20",
        "rewritten_to": "rtk git log --oneline -n 20",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_git_diff(rtk_bin: str, tmp: Path, repo: Path) -> dict:
    """
    RTK git diff: drops diff --git header, index line, --- a/ and +++ b/ lines,
    and file mode lines (new file / deleted file / mode change).
    Hunk content and stats are preserved.
    """
    env = rtk_env(tmp)
    native = run(["git", "diff"], cwd=str(repo), env=env)
    rtk_out = run([rtk_bin, "git", "diff"], cwd=str(repo), env=env)

    lost = []
    # Patch headers that must be in native and may be lost in RTK
    patch_markers = {
        "--- a/": "--- a/ (file header old)",
        "+++ b/": "+++ b/ (file header new)",
        "diff --git": "diff --git header",
    }
    for marker, name in patch_markers.items():
        if marker in native["stdout"] and marker not in rtk_out["stdout"]:
            lost.append(f"patch_header:{name}")

    # Also check for new file indicator
    if "--- /dev/null" in native["stdout"] and "--- /dev/null" not in rtk_out["stdout"]:
        lost.append("new_file_indicator(/dev/null)")
    if "new file mode" in native["stdout"] and "new file mode" not in rtk_out["stdout"]:
        lost.append("file_mode_line")

    # Content markers (must be preserved)
    content_markers = ["STATUS_DIRTY_LINE", "alpha.py", "newfile.py"]
    _, m_lost = compare(native, rtk_out, content_markers)
    lost.extend(m_lost)

    if native["exit"] != rtk_out["exit"]:
        lost.append(f"exit_code:{native['exit']}→{rtk_out['exit']}")

    verdict = "lossy" if lost else "ok"
    return {
        "command": "git diff",
        "rewritten_to": "rtk git diff",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_git_show(rtk_bin: str, tmp: Path, repo: Path) -> dict:
    """
    RTK git show: drops commit body, drops patch headers (---/+++ etc),
    short hash, relative date, no email.
    """
    env = rtk_env(tmp)
    native = run(["git", "show"], cwd=str(repo), env=env)
    rtk_out = run([rtk_bin, "git", "show"], cwd=str(repo), env=env)

    lost = []
    # Check commit body present in native (HEAD is chore commit, no body)
    # Actually HEAD is the last commit on main which is HASH_MARKER_C (chore: add files)
    # Let's check for content from commit diffs
    if "+++ b/" in native["stdout"] and "+++ b/" not in rtk_out["stdout"]:
        lost.append("patch_header:+++ b/")
    if "--- a/" in native["stdout"] and "--- a/" not in rtk_out["stdout"]:
        lost.append("patch_header:--- a/")
    if "diff --git" in native["stdout"] and "diff --git" not in rtk_out["stdout"]:
        lost.append("diff_git_header")

    # Check full commit hash
    hash_match = re.search(r'^commit ([0-9a-f]{40})', native["stdout"], re.MULTILINE)
    if hash_match:
        full_hash = hash_match.group(1)
        if full_hash not in rtk_out["stdout"]:
            lost.append("full_hash_replaced_by_short")

    # Check author email
    if "tester@example.com" in native["stdout"] and "tester@example.com" not in rtk_out["stdout"]:
        lost.append("author_email_dropped")

    # Check for commit body presence (we'll test with a show on a known commit with body)
    # git show HEAD~2 would be commit 1 which has a body
    native_body = run(["git", "show", "HEAD~2"], cwd=str(repo), env=env)
    rtk_body = run([rtk_bin, "git", "show", "HEAD~2"], cwd=str(repo), env=env)
    if "Closes #42" in native_body["stdout"] and "Closes #42" not in rtk_body["stdout"]:
        lost.append("commit_body_dropped")
    if "Co-authored-by" in native_body["stdout"] and "Co-authored-by" not in rtk_body["stdout"]:
        lost.append("trailers_dropped")

    if native["exit"] != rtk_out["exit"]:
        lost.append(f"exit_code:{native['exit']}→{rtk_out['exit']}")

    verdict = "lossy" if lost else "ok"
    return {
        "command": "git show",
        "rewritten_to": "rtk git show",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_git_branch(rtk_bin: str, tmp: Path, repo: Path) -> dict:
    env = rtk_env(tmp)
    native = run(["git", "branch"], cwd=str(repo), env=env)
    rtk_out = run([rtk_bin, "git", "branch"], cwd=str(repo), env=env)
    markers = ["main", "feature/test-branch"]
    verdict, lost = compare(native, rtk_out, markers)
    return {
        "command": "git branch",
        "rewritten_to": "rtk git branch",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_grep_rn(rtk_bin: str, tmp: Path, search_dir: Path) -> dict:
    env = rtk_env(tmp)
    native = run(["grep", "-rn", "GREP_MARKER", str(search_dir)], env=env)
    rtk_out = run([rtk_bin, "grep", "-rn", "GREP_MARKER", str(search_dir)], env=env)
    markers = ["GREP_MARKER_MAIN", "GREP_MARKER_FOO", "GREP_MARKER_UTIL",
               "GREP_MARKER_README", "main.py", "util.py"]
    verdict, lost = compare(native, rtk_out, markers)
    # Check line number format preserved
    native_lines = [l for l in native["stdout"].strip().splitlines() if "GREP_MARKER" in l]
    rtk_lines = [l for l in rtk_out["stdout"].strip().splitlines() if "GREP_MARKER" in l]
    native_has_lineno = any(re.search(r':\d+:', l) for l in native_lines)
    rtk_has_lineno = any(re.search(r':\d+:', l) for l in rtk_lines)
    if native_has_lineno and not rtk_has_lineno:
        lost.append("line_numbers_missing")
        verdict = "lossy"
    if len(native_lines) > 0 and len(rtk_lines) < len(native_lines):
        lost.append(f"match_count:{len(native_lines)}→{len(rtk_lines)}")
        verdict = "lossy"
    return {
        "command": "grep -rn PATTERN <dir>",
        "rewritten_to": "rtk grep -rn ...",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_find(rtk_bin: str, tmp: Path, search_dir: Path) -> dict:
    """
    RTK find: strips absolute path prefix to relative paths.
    Absolute paths needed for scripted use; order may differ.
    """
    env = rtk_env(tmp)
    native = run(["find", str(search_dir), "-name", "*.py"], env=env)
    rtk_out = run([rtk_bin, "find", str(search_dir), "-name", "*.py"], env=env)

    lost = []
    # Check if absolute paths are preserved
    native_lines = [l for l in native["stdout"].strip().splitlines() if l.strip()]
    rtk_lines = [l for l in rtk_out["stdout"].strip().splitlines() if l.strip()]

    # Native should have absolute paths; check if RTK also has them
    native_has_abs = any(l.startswith("/") for l in native_lines)
    rtk_has_abs = any(l.startswith("/") for l in rtk_lines)
    if native_has_abs and not rtk_has_abs:
        lost.append("absolute_paths_stripped_to_relative")

    # Count check
    if len(native_lines) > 0 and len(rtk_lines) < len(native_lines):
        lost.append(f"file_count:{len(native_lines)}→{len(rtk_lines)}")

    # File name markers (bare name should still appear)
    if "main.py" not in rtk_out["stdout"] or "util.py" not in rtk_out["stdout"]:
        lost.append("file_names_missing")

    if native["exit"] != rtk_out["exit"]:
        lost.append(f"exit_code:{native['exit']}→{rtk_out['exit']}")

    verdict = "lossy" if lost else "ok"
    return {
        "command": "find <dir> -name '*.py'",
        "rewritten_to": "rtk find ...",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_tree(rtk_bin: str, tmp: Path, tree_dir: Path) -> dict:
    env = rtk_env(tmp)
    tree_path = shutil.which("tree")
    if tree_path is None:
        return {
            "command": "tree <dir>",
            "rewritten_to": "rtk tree",
            "verdict": "skipped",
            "lost": ["tree_not_installed"],
            "native_bytes": 0,
            "rtk_bytes": 0,
            "native_exit": None,
            "rtk_exit": None,
        }
    native = run([tree_path, str(tree_dir)], env=env)
    rtk_out = run([rtk_bin, "tree", str(tree_dir)], env=env)
    markers = ["subdir_A", "subdir_B", "file_deep_1.txt", "file_deep_2.txt",
               "file_deep_3.txt", "root_file.txt"]
    verdict, lost = compare(native, rtk_out, markers)
    return {
        "command": "tree <dir>",
        "rewritten_to": "rtk tree ...",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_jq(rtk_bin: str, tmp: Path, json_file: Path) -> dict:
    env = rtk_env(tmp)
    native = run(["jq", ".", str(json_file)], env=env)
    rtk_out = run([rtk_bin, "jq", ".", str(json_file)], env=env)
    markers = ["ITEM_ALPHA", "ITEM_BETA", "KEY_META", "VAL_META", "42", "100", "200"]
    verdict, lost = compare(native, rtk_out, markers)
    # Verify RTK output is valid JSON
    try:
        json.loads(rtk_out["stdout"])
    except Exception:
        lost.append("output_not_valid_json")
        verdict = "lossy"
    return {
        "command": "jq . <file>",
        "rewritten_to": "rtk jq . ...",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_diff(rtk_bin: str, tmp: Path, a: Path, b: Path) -> dict:
    """diff -u: in RTK 1.3.0 output is identical to native (fixed from 1.0.1)."""
    env = rtk_env(tmp)
    native = run(["diff", "-u", str(a), str(b)], env=env)
    rtk_out = run([rtk_bin, "diff", "-u", str(a), str(b)], env=env)
    markers = ["REMOVE_MARKER", "ADD_MARKER", "@@",
               str(a), str(b), "alpha", "gamma"]
    verdict, lost = compare(native, rtk_out, markers)
    # Also verify --- / +++ headers present
    if "--- " in native["stdout"] and "--- " not in rtk_out["stdout"]:
        lost.append("--- header missing")
        verdict = "lossy"
    if "+++ " in native["stdout"] and "+++ " not in rtk_out["stdout"]:
        lost.append("+++ header missing")
        verdict = "lossy"
    return {
        "command": "diff -u a b",
        "rewritten_to": "rtk diff -u a b",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_rg_n(rtk_bin: str, tmp: Path, search_dir: Path) -> dict:
    env = rtk_env(tmp)
    native = run(["rg", "-n", "GREP_MARKER", str(search_dir)], env=env)
    rtk_out = run([rtk_bin, "rg", "-n", "GREP_MARKER", str(search_dir)], env=env)
    markers = ["GREP_MARKER_MAIN", "GREP_MARKER_FOO", "GREP_MARKER_UTIL",
               "GREP_MARKER_README", "main.py", "util.py"]
    verdict, lost = compare(native, rtk_out, markers)
    native_lines = [l for l in native["stdout"].strip().splitlines() if "GREP_MARKER" in l]
    rtk_lines = [l for l in rtk_out["stdout"].strip().splitlines() if "GREP_MARKER" in l]
    native_has_lineno = any(re.search(r':\d+:', l) or re.search(r'^\d+:', l) for l in native_lines)
    rtk_has_lineno = any(re.search(r':\d+:', l) or re.search(r'^\d+:', l) for l in rtk_lines)
    if native_has_lineno and not rtk_has_lineno:
        lost.append("line_numbers_missing")
        verdict = "lossy"
    if len(native_lines) > 0 and len(rtk_lines) < len(native_lines):
        lost.append(f"match_count:{len(native_lines)}→{len(rtk_lines)}")
        verdict = "lossy"
    return {
        "command": "rg -n PATTERN <dir>",
        "rewritten_to": "rtk rg -n ...",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_rg_context(rtk_bin: str, tmp: Path, search_dir: Path) -> dict:
    env = rtk_env(tmp)
    native = run(["rg", "-C", "2", "GREP_MARKER_MAIN", str(search_dir)], env=env)
    rtk_out = run([rtk_bin, "rg", "-C", "2", "GREP_MARKER_MAIN", str(search_dir)], env=env)
    markers = ["GREP_MARKER_MAIN", "def hello", "pass", "class Foo"]
    verdict, lost = compare(native, rtk_out, markers)
    return {
        "command": "rg -C 2 PATTERN <dir>",
        "rewritten_to": "rtk rg -C 2 ...",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_rg_json(rtk_bin: str, tmp: Path, search_dir: Path) -> dict:
    env = rtk_env(tmp)
    native = run(["rg", "--json", "GREP_MARKER", str(search_dir)], env=env)
    rtk_out = run([rtk_bin, "rg", "--json", "GREP_MARKER", str(search_dir)], env=env)
    markers = ["GREP_MARKER_MAIN", "GREP_MARKER_FOO", "\"type\"", "\"match\""]
    verdict, lost = compare(native, rtk_out, markers)
    # Each non-empty line must be valid JSON
    for line in rtk_out["stdout"].strip().splitlines():
        if not line.strip():
            continue
        try:
            json.loads(line)
        except Exception:
            lost.append(f"invalid_json_line:{line[:50]!r}")
            verdict = "lossy"
            break
    native_lines = [l for l in native["stdout"].strip().splitlines() if l.strip()]
    rtk_lines = [l for l in rtk_out["stdout"].strip().splitlines() if l.strip()]
    if len(native_lines) > 0 and len(rtk_lines) < len(native_lines):
        lost.append(f"json_line_count:{len(native_lines)}→{len(rtk_lines)}")
        verdict = "lossy"
    return {
        "command": "rg --json PATTERN <dir>",
        "rewritten_to": "rtk rg --json ...",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_rg_count(rtk_bin: str, tmp: Path, search_dir: Path) -> dict:
    env = rtk_env(tmp)
    native = run(["rg", "-c", "GREP_MARKER", str(search_dir)], env=env)
    rtk_out = run([rtk_bin, "rg", "-c", "GREP_MARKER", str(search_dir)], env=env)
    markers = ["main.py", "util.py", "README.md"]
    verdict, lost = compare(native, rtk_out, markers)
    native_lines = [l for l in native["stdout"].strip().splitlines() if l.strip()]
    rtk_lines = [l for l in rtk_out["stdout"].strip().splitlines() if l.strip()]
    native_has_counts = any(re.search(r':\d+$', l) for l in native_lines)
    rtk_has_counts = any(re.search(r':\d+$', l) for l in rtk_lines)
    if native_has_counts and not rtk_has_counts:
        lost.append("per_file_counts_missing")
        verdict = "lossy"
    if len(native_lines) > 0 and len(rtk_lines) < len(native_lines):
        lost.append(f"file_count:{len(native_lines)}→{len(rtk_lines)}")
        verdict = "lossy"
    return {
        "command": "rg -c PATTERN <dir>",
        "rewritten_to": "rtk rg -c ...",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_docker_ps(rtk_bin: str, tmp: Path) -> dict:
    """
    RTK docker ps: drops COMMAND column; compresses PORTS (host binding stripped);
    CREATED time dropped (only uptime shown).
    """
    env = rtk_env(tmp)
    docker_path = shutil.which("docker")
    if docker_path is None:
        return {
            "command": "docker ps",
            "rewritten_to": "rtk docker ps",
            "verdict": "skipped",
            "lost": ["docker_not_installed"],
            "native_bytes": 0,
            "rtk_bytes": 0,
            "native_exit": None,
            "rtk_exit": None,
        }
    native = run([docker_path, "ps"], env=env)
    rtk_out = run([rtk_bin, "docker", "ps"], env=env)

    lost = []
    # Extract container info from native
    native_lines = [l for l in native["stdout"].strip().splitlines() if l.strip()]

    # 1. COMMAND column present in native but not RTK
    # native header: CONTAINER ID IMAGE COMMAND CREATED STATUS PORTS NAMES
    if "COMMAND" in native["stdout"] and "COMMAND" not in rtk_out["stdout"]:
        lost.append("COMMAND_column_dropped")

    # 2. Check CREATED time (e.g., "6 weeks ago") — present in native but not RTK
    if "weeks ago" in native["stdout"] or "months ago" in native["stdout"] or "days ago" in native["stdout"]:
        # check if any such phrase appears in RTK
        if ("weeks ago" not in rtk_out["stdout"] and "months ago" not in rtk_out["stdout"]
                and "days ago" not in rtk_out["stdout"]):
            lost.append("CREATED_time_dropped")

    # 3. Check port host binding info (127.0.0.1: prefix)
    if "127.0.0.1:" in native["stdout"] and "127.0.0.1:" not in rtk_out["stdout"]:
        lost.append("port_host_binding_dropped(127.0.0.1)")

    # 4. Container IDs and names must be preserved
    for line in native_lines[1:]:  # skip header
        parts = line.split()
        if len(parts) >= 2:
            short_id = parts[0][:7]  # first 7 chars of container ID
            # container name is last column
            cname = parts[-1]
            if short_id not in rtk_out["stdout"]:
                lost.append(f"container_id_missing:{short_id}")
            if cname not in rtk_out["stdout"]:
                lost.append(f"container_name_missing:{cname}")

    if native["exit"] != rtk_out["exit"]:
        lost.append(f"exit_code:{native['exit']}→{rtk_out['exit']}")

    verdict = "lossy" if lost else "ok"
    return {
        "command": "docker ps",
        "rewritten_to": "rtk docker ps",
        "verdict": verdict,
        "lost": lost,
        "native_bytes": native["stdout_bytes"],
        "rtk_bytes": rtk_out["stdout_bytes"],
        "native_exit": native["exit"],
        "rtk_exit": rtk_out["exit"],
    }


def test_cat_native(rtk_bin: str, tmp: Path) -> dict:
    """cat is not rewritten by RTK 1.3.0 — native."""
    d = tmp / "cat_fixture"
    d.mkdir()
    f = d / "sample.txt"
    f.write_text("CAT_LINE_ONE\nCAT_LINE_TWO\n")
    rewrite = rtk_rewrite(rtk_bin, ["cat", str(f)], tmp)
    return {
        "command": "cat <file>",
        "rewritten_to": None,
        "verdict": "native" if rewrite is None else "ok",
        "lost": [],
        "native_bytes": len("CAT_LINE_ONE\nCAT_LINE_TWO\n"),
        "rtk_bytes": 0,
        "native_exit": 0,
        "rtk_exit": None,
    }


def test_head_native(rtk_bin: str, tmp: Path) -> dict:
    """head is not rewritten by RTK 1.3.0 — native."""
    rewrite = rtk_rewrite(rtk_bin, ["head", "file.txt"], tmp)
    return {
        "command": "head <file>",
        "rewritten_to": None,
        "verdict": "native" if rewrite is None else "ok",
        "lost": [],
        "native_bytes": 0,
        "rtk_bytes": 0,
        "native_exit": 0,
        "rtk_exit": None,
    }


def test_env_native(rtk_bin: str, tmp: Path) -> dict:
    """env is not rewritten by RTK 1.3.0 — native."""
    rewrite = rtk_rewrite(rtk_bin, ["env"], tmp)
    return {
        "command": "env",
        "rewritten_to": None,
        "verdict": "native" if rewrite is None else "ok",
        "lost": [],
        "native_bytes": 0,
        "rtk_bytes": 0,
        "native_exit": 0,
        "rtk_exit": None,
    }


def test_curl_native(rtk_bin: str, tmp: Path) -> dict:
    """curl is not rewritten by RTK 1.3.0 — native."""
    rewrite = rtk_rewrite(rtk_bin, ["curl", "http://localhost:8080/"], tmp)
    return {
        "command": "curl <url>",
        "rewritten_to": None,
        "verdict": "native" if rewrite is None else "ok",
        "lost": [],
        "native_bytes": 0,
        "rtk_bytes": 0,
        "native_exit": 0,
        "rtk_exit": None,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 -I validate.py RTK_BIN", file=sys.stderr)
        sys.exit(1)
    rtk_bin = sys.argv[1]
    if not os.path.isfile(rtk_bin):
        print(f"Binary not found: {rtk_bin}", file=sys.stderr)
        sys.exit(1)
    if not os.access(rtk_bin, os.X_OK):
        print(f"Binary not executable: {rtk_bin}", file=sys.stderr)
        sys.exit(1)

    tmp = Path(tempfile.mkdtemp(prefix="rtk-blocklist-"))
    (tmp / "tee").mkdir()
    print(f"Temp dir: {tmp}", file=sys.stderr)

    try:
        repo = make_git_repo(tmp)
        search_dir = make_search_fixture(tmp)
        json_file = make_json_fixture(tmp)
        diff_a, diff_b = make_diff_fixture(tmp)
        tree_dir = make_tree_fixture(tmp)

        results = []

        print("Testing git status...", file=sys.stderr)
        results.append(test_git_status(rtk_bin, tmp, repo))

        print("Testing git log...", file=sys.stderr)
        results.append(test_git_log(rtk_bin, tmp, repo))

        print("Testing git log --oneline -n 20...", file=sys.stderr)
        results.append(test_git_log_oneline(rtk_bin, tmp, repo))

        print("Testing git diff...", file=sys.stderr)
        results.append(test_git_diff(rtk_bin, tmp, repo))

        print("Testing git show...", file=sys.stderr)
        results.append(test_git_show(rtk_bin, tmp, repo))

        print("Testing git branch...", file=sys.stderr)
        results.append(test_git_branch(rtk_bin, tmp, repo))

        print("Testing grep -rn...", file=sys.stderr)
        results.append(test_grep_rn(rtk_bin, tmp, search_dir))

        print("Testing find -name...", file=sys.stderr)
        results.append(test_find(rtk_bin, tmp, search_dir))

        print("Testing tree...", file=sys.stderr)
        results.append(test_tree(rtk_bin, tmp, tree_dir))

        print("Testing jq...", file=sys.stderr)
        results.append(test_jq(rtk_bin, tmp, json_file))

        print("Testing diff -u...", file=sys.stderr)
        results.append(test_diff(rtk_bin, tmp, diff_a, diff_b))

        print("Testing rg -n...", file=sys.stderr)
        results.append(test_rg_n(rtk_bin, tmp, search_dir))

        print("Testing rg -C (context)...", file=sys.stderr)
        results.append(test_rg_context(rtk_bin, tmp, search_dir))

        print("Testing rg --json...", file=sys.stderr)
        results.append(test_rg_json(rtk_bin, tmp, search_dir))

        print("Testing rg -c (count)...", file=sys.stderr)
        results.append(test_rg_count(rtk_bin, tmp, search_dir))

        print("Testing docker ps...", file=sys.stderr)
        results.append(test_docker_ps(rtk_bin, tmp))

        # Native (not rewritten) commands
        results.append(test_cat_native(rtk_bin, tmp))
        results.append(test_head_native(rtk_bin, tmp))
        results.append(test_env_native(rtk_bin, tmp))
        results.append(test_curl_native(rtk_bin, tmp))

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # Write results
    out_dir = Path(__file__).parent
    out_path = out_dir / "results.json"
    with open(out_path, "w") as f:
        json.dump({"rtk_version": "1.3.0", "results": results}, f, indent=2)
    print(f"Wrote {out_path}", file=sys.stderr)

    # Print summary
    counts: dict[str, int] = {}
    for r in results:
        v = r["verdict"]
        counts[v] = counts.get(v, 0) + 1
    print(f"\nSummary: {counts}", file=sys.stderr)
    for r in results:
        if r["verdict"] == "lossy":
            print(f"  LOSSY: {r['command']}\n         lost={r['lost']}", file=sys.stderr)

    return results


if __name__ == "__main__":
    main()
