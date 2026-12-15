"""Routing contract: opt in repaired families, preserve all other command paths."""
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

import hook


class RoutingTests(unittest.TestCase):
    def test_reviewed_routes(self):
        for command in ["pytest -v tests", "cargo test --offline -- --nocapture",
                        "eslint src", "wc -l 'space name.txt'", "node --test test.mjs",
                        "git status --short", "rg -n needle src", "cargo build", "npm test"]:
            self.assertTrue(hook.eligible(command), command)

    def test_native_routes(self):
        for command in ["git diff", "node script.js", "npm run dev", "cargo fmt --check",
                        "eslint -f json src", "eslint --format=json src",
                        "eslint --fix src", "pytest --junitxml=x.xml",
                        "cargo test --message-format=json", "cat AGENTS.md",
                        "pytest | tail", "pytest; echo done", "pytest > log",
                        "pytest $(echo tests)", "RTK_DISABLED=1 pytest", "'bad"]:
            self.assertFalse(hook.eligible(command), command)

    @patch.object(Path, "is_file", return_value=True)
    @patch.object(hook.subprocess, "run")
    def test_rewrite_targets_only_patched_binary(self, run, _):
        run.return_value = SimpleNamespace(returncode=0, stdout='{"hookSpecificOutput":'
            '{"permissionDecision":"allow","updatedInput":{"command":"rtk pytest -v",'
            '"timeout":123}}}')
        result = hook.process({"tool_input": {"command": "pytest -v"}}, Path("/tmp/patched rtk"))
        updated = result["hookSpecificOutput"]["updatedInput"]
        self.assertEqual(updated["command"], "'/tmp/patched rtk' pytest -v")
        self.assertEqual(updated["timeout"], 123)

    @patch.object(Path, "is_file", return_value=False)
    def test_missing_binary_preserves_command(self, _):
        self.assertEqual(hook.process({"tool_input": {"command": "pytest"}}), {})

    @patch.object(Path, "is_file", return_value=True)
    def test_git_rg_route_preserves_metadata(self, _):
        for command in ["git status --short", "rg -n marker ."]:
            payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                       "permission_mode": "default", "tool_input": {
                           "command": command, "timeout": 123}}
            updated = hook.process(payload)["hookSpecificOutput"]["updatedInput"]
            self.assertTrue(updated["command"].endswith("exact_routes.py " + command))
            self.assertEqual(updated["timeout"], 123)
            payload["tool_name"] = "unknown"
            self.assertEqual(hook.process(payload), {})

    @patch.object(Path, "is_file", return_value=True)
    def test_node_route_keeps_input_and_requires_supported_host_event(self, _):
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                   "permission_mode": "default", "tool_input": {
                       "command": "node --test --test-reporter=tap test.mjs", "timeout": 123}}
        output = hook.process(payload, Path("/tmp/patched"))
        self.assertEqual(output["hookSpecificOutput"]["updatedInput"], {
            "command": "/tmp/patched test node --test --test-reporter=tap test.mjs", "timeout": 123})
        payload["permission_mode"] = "unknown"
        self.assertEqual(hook.process(payload, Path("/tmp/patched")), {})


if __name__ == "__main__":
    unittest.main()
