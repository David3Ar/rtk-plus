#!/bin/sh
set -eu
cd ~/.codex/skills/rtk/scripts
python3 -m unittest -v test_package_routes test_python_routes test_prefix_output test_hook test_exact_routes
python3 /tmp/rtk-luna-packages-verify/replay_sol.py
python3 /tmp/rtk-luna-packages-verify/supplemental.py
