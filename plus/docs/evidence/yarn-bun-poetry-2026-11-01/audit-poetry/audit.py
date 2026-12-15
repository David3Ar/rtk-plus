#!/usr/bin/env python3
"""Finalize the frozen native Poetry baseline without rerunning applications."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
rows = [json.loads(line) for line in (ROOT / "audit.jsonl").read_text().splitlines() if line]
summary = {
    "phase": "Luna native baseline, before Sol implementation",
    "project": "~/.codex/skills",
    "poetry": "2.5.1",
    "fixture": str(ROOT / "project"),
    "isolation": {
        "superseded_prior_claim": {
            "statement": "No global config/install touched.",
            "valid": False,
            "correction": "The isolated uv install created a global CLI symlink because UV_TOOL_BIN_DIR was unset; root removed that exact link.",
        },
        "poetry_binary": str(ROOT / "uv-tools/poetry/bin/poetry"),
        "poetry_config_cache_venvs": "under /tmp/rtk-poetry-audit-20261101",
        "global_user_configuration_written": False,
        "global_executable_symlink_incident": {
            "path": "~/.local/bin/poetry",
            "observed_target": str(ROOT / "uv-tools/poetry/bin/poetry"),
            "cause": "UV_TOOL_DIR was isolated but UV_TOOL_BIN_DIR was omitted, so uv used its default CLI link directory.",
            "created_by_isolated_install": True,
            "removed_by_root_with_guarded_escalation": True,
            "current_state": "removed",
        },
        "tracked_files_changed_by_auditor": False,
    },
    "native_invocations": rows,
    "baseline_hook_decisions": json.loads((ROOT / "hook-baseline.json").read_text()),
    "frozen_codec_roundtrips": json.loads((ROOT / "frozen-codec-roundtrips.json").read_text()),
    "notes": [
        "Every real Poetry invocation was run once with subprocess capture_output; full stdout/stderr are included as text and base64 along with argv, cwd, status, and recorded environment overrides.",
        "Initial uv Poetry installation failed due sandbox DNS and was captured; escalation permitted the retry. Poetry 2.5.1 files are under this evidence directory. Correction: uv also created a global CLI symlink because UV_TOOL_BIN_DIR was omitted. The earlier no-global claim is superseded; root removed that exact owned link with guarded escalation. Set both UV_TOOL_DIR and UV_TOOL_BIN_DIR on future isolated installs.",
        "Poetry install, Poetry sync, pytest success/error/warning/skip/selector/environment/JUnit/unknown-option, and Ruff success/human error/JSON cases are captured.",
        "Pre-Sol package/Ruff/pytest exact codec trials reconstructed each frozen stream byte-for-byte and showed no byte reduction. Recheck against the Sol candidate before accepting a route.",
        "No post-Sol verification was performed in this handoff."
    ],
}
(ROOT / "audit.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
print(f"Wrote {ROOT / 'audit.json'} ({len(rows)} captured invocations)")
