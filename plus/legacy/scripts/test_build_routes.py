"""Opt in builds while keeping exact make/Ninja interfaces native."""
import unittest
import build_routes
import hook


class BuildRouting(unittest.TestCase):
    def test_human_builds_and_preserved_input(self):
        for command in ["make", "make -C 'build dir' -j2 all", "make -f Makefile CXX=g++-16",
                        "/usr/bin/make -k all", "gmake --jobs=2 --no-print-directory",
                        "ninja -C build -j2 -v", "/opt/homebrew/bin/ninja -k 0 app"]:
            self.assertTrue(hook.eligible(command), command)
            payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                       "permission_mode": "default", "tool_input": {"command": command, "timeout": 123}}
            updated = hook.process(payload)["hookSpecificOutput"]["updatedInput"]
            self.assertTrue(updated["command"].endswith("exact_routes.py " + command))
            self.assertEqual(updated["timeout"], 123)

    def test_unreviewed_modes_and_machine_flags(self):
        for args in [["make", "-p"], ["make", "--print-data-base"], ["make", "-n"],
                     ["make", "-qp"], ["make", "--help"], ["make", "-f"],
                     ["make", "CXXFLAGS=-fdiagnostics-format=sarif-stderr"],
                     ["ninja", "-t", "compdb"], ["ninja", "-tgraph"], ["ninja", "-n"],
                     ["ninja", "-d", "explain"], ["ninja", "--version"]]:
            self.assertFalse(build_routes.eligible(args), args)
            self.assertFalse(hook.eligible(" ".join(args)), args)


if __name__ == "__main__":
    unittest.main()
