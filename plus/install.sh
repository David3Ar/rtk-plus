#!/bin/sh
# Build and install rtk-plus (Apache-2.0 edition, no BUSL engine).
#
#   plus/install.sh [--prefix DIR] [--skill claude|codex|all] [--uninstall]
#
# Installs DIR/bin/rtk (default DIR: ~/.local) and writes
# ~/.local/share/rtk-plus/build.json. An existing DIR/bin/rtk is kept as
# DIR/bin/rtk.previous. Agent hooks are not touched; run `rtk init` afterwards.
set -eu

repo=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
prefix="$HOME/.local"
skill=""
uninstall=0
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) prefix=$2; shift 2 ;;
    --skill) skill=$2; shift 2 ;;
    --uninstall) uninstall=1; shift ;;
    -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
case "$skill" in ""|claude|codex|all) ;; *) echo "--skill must be claude, codex or all" >&2; exit 2 ;; esac

bin="$prefix/bin/rtk"
meta_dir="$HOME/.local/share/rtk-plus"
claude_skill="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/rtk-plus"
codex_skill="${CODEX_HOME:-$HOME/.codex}/skills/rtk-plus"

skill_targets() {
  case "$skill" in
    claude) echo "$claude_skill" ;;
    codex) echo "$codex_skill" ;;
    all) echo "$claude_skill"; echo "$codex_skill" ;;
  esac
}

if [ "$uninstall" = 1 ]; then
  if [ -f "$meta_dir/build.json" ] && [ -f "$bin" ]; then
    rm -f "$bin"; echo "removed $bin"
    if [ -f "$bin.previous" ]; then mv "$bin.previous" "$bin"; echo "restored previous $bin"; fi
  else
    echo "no rtk-plus install found at $bin; binary left alone"
  fi
  rm -rf "$meta_dir"
  for target in $(skill_targets); do rm -rf "$target" && echo "removed $target"; done
  echo "Agent hooks are unchanged; remove them with: rtk init -g --uninstall [--codex]"
  exit 0
fi

command -v cargo >/dev/null || { echo "cargo not found: install Rust from https://rustup.rs" >&2; exit 1; }

echo "Building rtk-plus from $repo"
cargo build --locked --release --no-default-features -p rtk --bin rtk --manifest-path "$repo/Cargo.toml"
built="$repo/target/release/rtk"

mkdir -p "$prefix/bin" "$meta_dir"
if [ -f "$bin" ] && [ ! -f "$meta_dir/build.json" ]; then
  mv "$bin" "$bin.previous"; echo "kept existing $bin as $bin.previous"
fi
tmp="$bin.tmp.$$"
cp "$built" "$tmp" && chmod 755 "$tmp" && mv "$tmp" "$bin"

commit=$(git -C "$repo" rev-parse --short HEAD 2>/dev/null || echo unknown)
dirty=false
[ -z "$(git -C "$repo" status --porcelain --untracked-files=no 2>/dev/null)" ] || dirty=true
upstream=$(git -C "$repo" describe --tags --abbrev=0 --match 'v[0-9]*' 2>/dev/null || echo unknown)
cat > "$meta_dir/build.json" <<EOF
{
  "product": "rtk-plus",
  "version": "$("$bin" --version | awk '{print $2}')",
  "upstream_tag": "$upstream",
  "commit": "$commit",
  "dirty": $dirty,
  "features": "no-default-features",
  "binary": "$bin",
  "binary_sha256": "$(shasum -a 256 "$bin" | awk '{print $1}')",
  "installed_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "source": "$repo"
}
EOF
echo "installed $bin ($("$bin" --version)), commit $commit"

for target in $(skill_targets); do
  rm -rf "$target"; mkdir -p "$target"
  cp "$repo/plus/skill/rtk-plus/SKILL.md" "$target/SKILL.md"
  echo "installed skill $target"
done

resolved=$(command -v rtk 2>/dev/null || true)
if [ "$resolved" != "$bin" ]; then
  echo "WARNING: 'rtk' on PATH resolves to '${resolved:-nothing}', not $bin." >&2
  echo "         Put $prefix/bin before other directories on PATH." >&2
fi

cat <<EOF

Next: enable the agent hook (rewrites commands to rtk):
  Claude Code:  rtk init -g --auto-patch
  Codex:        rtk init -g --codex
Then check with: rtk init --show
EOF
