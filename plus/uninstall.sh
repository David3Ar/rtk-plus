#!/bin/sh
# Remove rtk-plus completely: agent hooks, skills, binary and build metadata.
#
#   plus/uninstall.sh [--prefix DIR] [--keep-hooks]
#
# Hooks are removed with `rtk init -g --uninstall` for Claude Code and Codex,
# in CLAUDE_CONFIG_DIR / CODEX_HOME when set (default ~/.claude, ~/.codex).
# A binary kept as DIR/bin/rtk.previous at install time is restored.
set -eu

meta_dir="$HOME/.local/share/rtk-plus"
prefix=""
keep_hooks=0
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) prefix=$2; shift 2 ;;
    --keep-hooks) keep_hooks=1; shift ;;
    -h|--help) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

if [ ! -f "$meta_dir/build.json" ]; then
  echo "rtk-plus is not installed ($meta_dir/build.json missing); nothing changed"
  exit 0
fi
if [ -n "$prefix" ]; then
  bin="$prefix/bin/rtk"
else
  bin=$(sed -n 's/^ *"binary": "\(.*\)",*$/\1/p' "$meta_dir/build.json")
fi
claude_dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
codex_dir="${CODEX_HOME:-$HOME/.codex}"

# 1. Hooks, while the binary still exists.
if [ "$keep_hooks" = 0 ]; then
  if [ -x "$bin" ]; then
    [ -d "$claude_dir" ] && { "$bin" init -g --uninstall || echo "WARNING: Claude Code hook removal failed" >&2; }
    [ -d "$codex_dir" ] && { "$bin" init -g --codex --uninstall || echo "WARNING: Codex hook removal failed" >&2; }
  else
    echo "WARNING: $bin not found; hooks left alone (remove them with any rtk: rtk init -g --uninstall [--codex])" >&2
  fi
fi

# 2. Skills.
for target in "$claude_dir/skills/rtk-plus" "$codex_dir/skills/rtk-plus"; do
  [ -d "$target" ] && rm -rf "$target" && echo "removed $target"
done

# 3. Binary (only if it is the rtk-plus install) and metadata.
if [ -f "$bin" ]; then
  rm -f "$bin"; echo "removed $bin"
  if [ -f "$bin.previous" ]; then mv "$bin.previous" "$bin"; echo "restored previous $bin"; fi
fi
rm -rf "$meta_dir"
echo "rtk-plus uninstalled. Kept: rtk's data and filters (~/Library/Application Support/rtk or"
echo "~/.local/share/rtk, shared with upstream rtk) and the *.bak backups written by rtk init."
