#!/bin/sh
# Install rtk-plus: download the latest release binary and register the agent hook.
#
#   curl -fsSL https://raw.githubusercontent.com/David3Ar/rtk-plus/plus/plus/install.sh | sh
#   curl -fsSL …/install.sh | RTK_AGENT=codex RTK_CONFIG_DIR=~/.codex-work sh
#
#   RTK_AGENT       claude (default) or codex
#   RTK_CONFIG_DIR  the agent's config directory; default $CLAUDE_CONFIG_DIR or ~/.claude,
#                   $CODEX_HOME or ~/.codex
#
# Installs ~/.local/bin/rtk (an existing one is kept as rtk.previous) and runs `rtk init -g`.
# Remove with: sh ~/.local/share/rtk-plus/uninstall.sh
set -eu

die() { echo "error: $*" >&2; exit 1; }

gh_repo="${RTK_PLUS_REPO:-David3Ar/rtk-plus}"
agent="${RTK_AGENT:-claude}"
case "$agent" in
  claude) config_dir="${RTK_CONFIG_DIR:-${CLAUDE_CONFIG_DIR:-$HOME/.claude}}" ;;
  codex) config_dir="${RTK_CONFIG_DIR:-${CODEX_HOME:-$HOME/.codex}}" ;;
  *) die "RTK_AGENT must be claude or codex" ;;
esac
case "$config_dir" in "~"/*) config_dir="$HOME/${config_dir#\~/}" ;; esac

bin="$HOME/.local/bin/rtk"
meta_dir="$HOME/.local/share/rtk-plus"

case "$(uname -s)-$(uname -m)" in
  Darwin-arm64) target=aarch64-apple-darwin ;;
  *) die "no prebuilt binary for $(uname -s) $(uname -m); build from source: see README" ;;
esac

work=$(mktemp -d "${TMPDIR:-/tmp}/rtk-plus.XXXXXX")
trap 'rm -rf "$work"' EXIT INT TERM

# Latest release: the redirect of /releases/latest names the tag.
tag=$(curl -fsSI "https://github.com/$gh_repo/releases/latest" | tr -d '\r' \
  | sed -n 's|^[Ll]ocation: .*/releases/tag/\(.*\)$|\1|p' | tail -1)
[ -n "$tag" ] || die "no release found at https://github.com/$gh_repo/releases"
asset="rtk-plus-$target.tar.gz"
base="https://github.com/$gh_repo/releases/download/$tag"

echo "Downloading rtk-plus $tag"
curl -fsSL "$base/checksums.txt" -o "$work/checksums.txt"
curl -fsSL "$base/$asset" -o "$work/$asset"
expected=$(awk -v a="$asset" '$2 == a {print $1}' "$work/checksums.txt")
[ -n "$expected" ] && [ "$(shasum -a 256 "$work/$asset" | awk '{print $1}')" = "$expected" ] \
  || die "checksum mismatch for $asset; nothing installed"
if tar -tzf "$work/$asset" | grep -Eq '(^/|(^|/)\.\.(/|$))'; then die "unsafe paths in $asset"; fi
tar -xzf "$work/$asset" -C "$work"
pkg="$work/rtk-plus"

mkdir -p "$(dirname "$bin")" "$meta_dir"
if [ -f "$bin" ] && [ ! -f "$meta_dir/build.json" ]; then
  mv "$bin" "$bin.previous"; echo "kept existing $bin as $bin.previous"
fi
cp "$pkg/rtk" "$bin.tmp.$$" && chmod 755 "$bin.tmp.$$" && mv "$bin.tmp.$$" "$bin"
cp "$pkg/uninstall.sh" "$meta_dir/uninstall.sh"
cat > "$meta_dir/build.json" <<EOF
{
  "product": "rtk-plus",
  "tag": "$tag",
  "version": "$("$bin" --version | awk '{print $2}')",
  "commit": "$(sed -n 's/^ *"commit": "\(.*\)",*$/\1/p' "$pkg/release.json")",
  "binary": "$bin",
  "binary_sha256": "$(shasum -a 256 "$bin" | awk '{print $1}')",
  "installed_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}
EOF

mkdir -p "$config_dir"
if [ "$agent" = claude ]; then
  CLAUDE_CONFIG_DIR="$config_dir" "$bin" init -g --auto-patch </dev/null >/dev/null
else
  CODEX_HOME="$config_dir" "$bin" init -g --codex </dev/null >/dev/null
fi
touch "$meta_dir/agents"
grep -vxF "$agent $config_dir" "$meta_dir/agents" > "$work/agents" || true
echo "$agent $config_dir" >> "$work/agents"
cp "$work/agents" "$meta_dir/agents"

echo "rtk-plus $tag installed: $bin, hook for $agent in $config_dir. Restart $agent."
resolved=$(command -v rtk 2>/dev/null || true)
[ "$resolved" = "$bin" ] || echo "WARNING: 'rtk' on PATH is '${resolved:-missing}'; put ~/.local/bin first." >&2
