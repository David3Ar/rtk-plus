#!/bin/sh
# Remove rtk-plus: agent hooks, skills, binary and install metadata.
#
#   uninstall.sh [--prefix DIR] [--keep-hooks]
#   uninstall.sh --agent claude|codex [--config-dir DIR]
#
# Without --agent, removes the hooks and skills of every agent install.sh registered
# (~/.local/share/rtk-plus/agents), then the binary; a binary kept as rtk.previous at install
# time is restored. With --agent, removes only that agent's hook and skill and keeps the binary.
# install.sh keeps a copy of this script at ~/.local/share/rtk-plus/uninstall.sh.
set -eu

meta_dir="$HOME/.local/share/rtk-plus"
prefix=""
keep_hooks=0
agent=""
config_dir=""
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) prefix=${2:-}; shift 2 ;;
    --keep-hooks) keep_hooks=1; shift ;;
    --agent) agent=${2:-}; shift 2 ;;
    --config-dir) config_dir=${2:-}; shift 2 ;;
    -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
case "$agent" in
  "") [ -z "$config_dir" ] || { echo "--config-dir needs --agent" >&2; exit 2; } ;;
  claude) config_dir="${config_dir:-${CLAUDE_CONFIG_DIR:-$HOME/.claude}}" ;;
  codex) config_dir="${config_dir:-${CODEX_HOME:-$HOME/.codex}}" ;;
  *) echo "--agent must be claude or codex" >&2; exit 2 ;;
esac
case "$config_dir" in "~"/*) config_dir="$HOME/${config_dir#\~/}" ;; esac

if [ ! -f "$meta_dir/build.json" ]; then
  echo "rtk-plus is not installed ($meta_dir/build.json missing); nothing changed"
  exit 0
fi
if [ -n "$prefix" ]; then
  bin="$prefix/bin/rtk"
else
  bin=$(sed -n 's/^ *"binary": "\(.*\)",*$/\1/p' "$meta_dir/build.json")
fi

# Agents to clean up: the one given, else every recorded one. Installs from before the
# agents file existed fall back to the default directories.
agents=$(mktemp "${TMPDIR:-/tmp}/rtk-plus-agents.XXXXXX")
trap 'rm -f "$agents"' EXIT INT TERM
if [ -n "$agent" ]; then
  echo "$agent $config_dir" > "$agents"
elif [ -f "$meta_dir/agents" ]; then
  cp "$meta_dir/agents" "$agents"
else
  echo "claude ${CLAUDE_CONFIG_DIR:-$HOME/.claude}" > "$agents"
  echo "codex ${CODEX_HOME:-$HOME/.codex}" >> "$agents"
fi

# 1. Hooks (while the binary still exists) and skills.
while read -r a dir; do
  [ -n "$a" ] && [ -d "$dir" ] || continue
  if [ "$keep_hooks" = 0 ]; then
    if [ ! -x "$bin" ]; then
      echo "WARNING: $bin not found; $a hook in $dir left alone (rtk init -g --uninstall)" >&2
    elif [ "$a" = claude ]; then
      CLAUDE_CONFIG_DIR="$dir" "$bin" init -g --uninstall </dev/null \
        || echo "WARNING: Claude Code hook removal in $dir failed" >&2
    else
      CODEX_HOME="$dir" "$bin" init -g --codex --uninstall </dev/null \
        || echo "WARNING: Codex hook removal in $dir failed" >&2
    fi
  fi
  if [ -d "$dir/skills/rtk-plus" ]; then rm -rf "$dir/skills/rtk-plus"; echo "removed $dir/skills/rtk-plus"; fi
done < "$agents"

if [ -n "$agent" ]; then
  if [ -f "$meta_dir/agents" ]; then
    grep -vxF "$agent $config_dir" "$meta_dir/agents" > "$agents" || true
    cp "$agents" "$meta_dir/agents"
  fi
  echo "rtk-plus hook for $agent ($config_dir) removed; binary kept."
  exit 0
fi

# 2. Binary and metadata.
if [ -f "$bin" ]; then
  rm -f "$bin"; echo "removed $bin"
  if [ -f "$bin.previous" ]; then mv "$bin.previous" "$bin"; echo "restored previous $bin"; fi
fi
rm -rf "$meta_dir"
echo "rtk-plus uninstalled. Kept: rtk's data and filters (~/Library/Application Support/rtk or"
echo "~/.local/share/rtk, shared with upstream rtk) and the *.bak backups written by rtk init."
