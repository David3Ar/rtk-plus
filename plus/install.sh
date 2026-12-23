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
# If another rtk comes first on PATH, it prints the command that fixes the shell profile.
# Remove with: sh ~/.local/share/rtk-plus/uninstall.sh
set -eu

die() { echo "error: $*" >&2; exit 1; }
# SHA-256 of a file. Linux has sha256sum (coreutils); shasum comes with Perl, which minimal
# systems lack. macOS always has shasum.
sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi \
    | awk '{print $1}'
}

gh_repo="${RTK_PLUS_REPO:-David3Ar/rtk-plus}"
# Set by plus/release.sh in the copy attached to a release: that release's tag and checksums,
# so the script installs exactly the binary it was released with.
pinned_tag=""
pinned_sums=""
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
  Linux-x86_64) target=x86_64-unknown-linux-musl ;;
  Linux-aarch64 | Linux-arm64) target=aarch64-unknown-linux-musl ;;
  *) die "no prebuilt binary for $(uname -s) $(uname -m); build from source: see README" ;;
esac

work=$(mktemp -d "${TMPDIR:-/tmp}/rtk-plus.XXXXXX")
trap 'rm -rf "$work"' EXIT INT TERM

# Latest release (the redirect of /releases/latest names the tag), unless pinned.
tag=$pinned_tag
[ -n "$tag" ] || tag=$(curl -fsSI "https://github.com/$gh_repo/releases/latest" | tr -d '\r' \
  | sed -n 's|^[Ll]ocation: .*/releases/tag/\(.*\)$|\1|p' | tail -1)
[ -n "$tag" ] || die "no release found at https://github.com/$gh_repo/releases"
asset="rtk-plus-$target.tar.gz"
base="https://github.com/$gh_repo/releases/download/$tag"

echo "Downloading rtk-plus $tag"
if [ -n "$pinned_sums" ]; then
  printf '%s\n' "$pinned_sums" > "$work/checksums.txt"
else
  curl -fsSL "$base/checksums.txt" -o "$work/checksums.txt"
fi
curl -fsSL "$base/$asset" -o "$work/$asset"
expected=$(awk -v a="$asset" '$2 == a {print $1}' "$work/checksums.txt")
[ -n "$expected" ] && [ "$(sha256 "$work/$asset")" = "$expected" ] \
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
  "binary_sha256": "$(sha256 "$bin")",
  "installed_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}
EOF

mkdir -p "$config_dir"
if [ "$agent" = claude ]; then
  CLAUDE_CONFIG_DIR="$config_dir" "$bin" init -g --agent claude --auto-patch </dev/null >/dev/null
else
  CODEX_HOME="$config_dir" "$bin" init -g --codex </dev/null >/dev/null
fi
touch "$meta_dir/agents"
grep -vxF "$agent $config_dir" "$meta_dir/agents" > "$work/agents" || true
echo "$agent $config_dir" >> "$work/agents"
cp "$work/agents" "$meta_dir/agents"

# PATH: the hook calls `rtk` from PATH, so ~/.local/bin must come before any other rtk.
# The installer doesn't edit shell profiles; it shows the command instead.
# The command adds the line only if the profile lacks it, so running it twice changes nothing.
path_fix=""
resolved=$(command -v rtk 2>/dev/null || true)
if [ "$resolved" != "$bin" ]; then
  line="export PATH=\"\$HOME/.local/bin:\$PATH\""
  # shellcheck disable=SC2088 # ~ is printed; it expands in the user's shell
  case "$(basename "${SHELL:-sh}")" in
    fish) path_fix="fish_add_path --prepend \$HOME/.local/bin" ;;
    zsh) profile="~/.zshrc" ;;
    bash) profile="~/.bashrc" ;;
    *) profile="~/.profile" ;;
  esac
  [ -n "$path_fix" ] || path_fix="grep -qxF '$line' $profile 2>/dev/null || echo '$line' >> $profile"
fi

# Summary. Colors only on a terminal.
if [ -t 1 ]; then
  b=$(printf '\033[1m'); g=$(printf '\033[32m'); y=$(printf '\033[33m'); r=$(printf '\033[31m'); n=$(printf '\033[0m')
else
  b=""; g=""; y=""; r=""; n=""
fi
if [ "$agent" = claude ]; then hook_file=settings.json; import_file=CLAUDE.md
else hook_file=hooks.json; import_file=AGENTS.md; fi

echo
echo "${g}${b}✔ rtk-plus $tag installed${n}"
echo "  binary   $bin"
echo "  hook     $config_dir/$hook_file  (rtk hook $agent)"
echo "  RTK.md   $config_dir/RTK.md  (imported from $import_file)"

if [ -n "$path_fix" ]; then
  {
    echo
    echo "${r}${b}⚠ PATH: the hook would run '${resolved:-nothing}', not rtk-plus${n}"
    echo "  Put ~/.local/bin first on PATH:"
    echo
    echo "    ${b}$path_fix${n}"
  } >&2
fi

i=0
step() { i=$((i + 1)); echo "  $i. $*"; }

echo
echo "${y}${b}▶ Next${n}"
if [ -n "$path_fix" ]; then
  step "Run the PATH command above, then open a new terminal."
  step "Restart $agent from that terminal."
else
  step "Restart $agent."
fi
# Codex skips a new or changed hook until the user trusts its exact definition.
if [ "$agent" = codex ]; then
  step "Accept the hook: in Codex, run /hooks and trust 'rtk hook codex'."
  echo "     Until then Codex skips it and runs commands without rtk."
fi
echo
echo "To uninstall rtk-plus: sh $meta_dir/uninstall.sh"
