#!/bin/sh
# Install rtk-plus (Apache-2.0 edition, no BUSL engine) and register the agent hook.
#
# Downloads the latest release binary from GitHub, verifies its checksum and installs it as
# PREFIX/bin/rtk. With --agent it also registers the hook (`rtk init -g`). Without a checkout:
#
#   curl -fsSL https://raw.githubusercontent.com/David3Ar/rtk-plus/plus/plus/install.sh | sh -s -- --agent claude
set -eu

usage() {
  cat <<'EOF'
Usage: install.sh [--agent claude|codex] [--config-dir DIR] [options]

  --agent claude|codex  Register the hook for Claude Code or Codex (rtk init -g).
                        Without it only the binary is installed.
  --config-dir DIR      The agent's config directory. Default: $CLAUDE_CONFIG_DIR or
                        ~/.claude for Claude Code, $CODEX_HOME or ~/.codex for Codex.
  --skill               Also install the optional rtk-plus skill for --agent.
  --prefix DIR          Install DIR/bin/rtk (default: ~/.local).
  --version TAG         Install this release instead of the latest one.
  --from-source         Build from this checkout instead of downloading (needs Rust).
  --uninstall           Run uninstall.sh with the same --agent/--config-dir/--prefix.

Run it once per agent. RTK_PLUS_REPO overrides the GitHub repo (default David3Ar/rtk-plus).
EOF
}

gh_repo="${RTK_PLUS_REPO:-David3Ar/rtk-plus}"
prefix="$HOME/.local"
agent=""
config_dir=""
skill=0
version=""
from_source=0
uninstall=0
while [ $# -gt 0 ]; do
  case "$1" in
    --agent) agent=${2:-}; shift 2 ;;
    --config-dir) config_dir=${2:-}; shift 2 ;;
    --skill) skill=1; shift ;;
    --prefix) prefix=${2:-}; shift 2 ;;
    --version) version=${2:-}; shift 2 ;;
    --from-source) from_source=1; shift ;;
    --uninstall) uninstall=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
  esac
done

die() { echo "error: $*" >&2; exit 1; }

case "$agent" in
  "") [ -z "$config_dir" ] || die "--config-dir needs --agent"
      [ "$skill" = 0 ] || die "--skill needs --agent" ;;
  claude) config_dir="${config_dir:-${CLAUDE_CONFIG_DIR:-$HOME/.claude}}" ;;
  codex) config_dir="${config_dir:-${CODEX_HOME:-$HOME/.codex}}" ;;
  *) die "--agent must be claude or codex" ;;
esac
case "$config_dir" in "~"/*) config_dir="$HOME/${config_dir#\~/}" ;; esac

# A checkout is only needed for --from-source and as fallback; `curl | sh` has none.
repo=""
script_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" 2>/dev/null && pwd || true)
if [ -n "$script_dir" ] && [ -f "$script_dir/../Cargo.toml" ] && [ -d "$script_dir/skill" ]; then
  repo=$(CDPATH='' cd -- "$script_dir/.." && pwd)
fi

meta_dir="$HOME/.local/share/rtk-plus"
bin="$prefix/bin/rtk"

if [ "$uninstall" = 1 ]; then
  set -- --prefix "$prefix"
  [ -z "$agent" ] || set -- "$@" --agent "$agent" --config-dir "$config_dir"
  if [ -n "$repo" ]; then exec sh "$repo/plus/uninstall.sh" "$@"; fi
  [ -f "$meta_dir/uninstall.sh" ] || die "rtk-plus is not installed ($meta_dir/uninstall.sh missing)"
  exec sh "$meta_dir/uninstall.sh" "$@"
fi

work=$(mktemp -d "${TMPDIR:-/tmp}/rtk-plus.XXXXXX")
trap 'rm -rf "$work"' EXIT INT TERM

target_triple() {
  os=$(uname -s); arch=$(uname -m)
  case "$arch" in arm64|aarch64) arch=aarch64 ;; x86_64|amd64) arch=x86_64 ;; esac
  case "$os" in
    Darwin) echo "$arch-apple-darwin" ;;
    Linux) echo "$arch-unknown-linux-gnu" ;;
    *) echo "unsupported" ;;
  esac
}

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{print $1}'
  else shasum -a 256 "$1" | awk '{print $1}'; fi
}

latest_tag() {
  # The redirect of /releases/latest names the tag (no API call, no rate limit).
  curl -fsSI "https://github.com/$gh_repo/releases/latest" 2>/dev/null \
    | tr -d '\r' | sed -n 's|^[Ll]ocation: .*/releases/tag/\(.*\)$|\1|p' | tail -1
}

# Fetches the release archive into $work/pkg; returns 3 when there is no asset for this platform.
download() {
  target=$(target_triple)
  [ "$target" != unsupported ] || return 3
  tag=${version:-$(latest_tag)}
  [ -n "$tag" ] || die "no release found at https://github.com/$gh_repo/releases"
  asset="rtk-plus-$target.tar.gz"
  base="https://github.com/$gh_repo/releases/download/$tag"
  echo "Downloading rtk-plus $tag ($target)"
  curl -fsSL "$base/checksums.txt" -o "$work/checksums.txt" \
    || die "could not download checksums.txt for $tag"
  expected=$(awk -v a="$asset" '$2 == a {print $1}' "$work/checksums.txt")
  [ -n "$expected" ] || return 3
  curl -fsSL "$base/$asset" -o "$work/$asset" || die "could not download $asset"
  [ "$(sha256 "$work/$asset")" = "$expected" ] || die "checksum mismatch for $asset; nothing installed"
  if tar -tzf "$work/$asset" | grep -Eq '(^/|(^|/)\.\.(/|$))'; then
    die "$asset contains unsafe paths; nothing installed"
  fi
  mkdir -p "$work/pkg"
  tar -xzf "$work/$asset" -C "$work/pkg"
  [ -x "$work/pkg/rtk-plus/rtk" ] || die "$asset has no rtk-plus/rtk"
  pkg="$work/pkg/rtk-plus"
  built="$pkg/rtk"
  skill_src="$pkg/skill/rtk-plus"
  uninstall_src="$pkg/uninstall.sh"
  source_desc="release $tag ($base/$asset)"
  commit=$(sed -n 's/^ *"commit": "\(.*\)",*$/\1/p' "$pkg/release.json" 2>/dev/null || true)
  dirty=false
}

build_from_source() {
  [ -n "$repo" ] || die "--from-source needs a checkout: git clone https://github.com/$gh_repo.git"
  command -v cargo >/dev/null || die "cargo not found: install Rust from https://rustup.rs"
  echo "Building rtk-plus from $repo"
  cargo build --locked --release --no-default-features -p rtk --bin rtk --manifest-path "$repo/Cargo.toml"
  built="$repo/target/release/rtk"
  skill_src="$repo/plus/skill/rtk-plus"
  uninstall_src="$repo/plus/uninstall.sh"
  commit=$(git -C "$repo" rev-parse --short HEAD 2>/dev/null || echo unknown)
  dirty=false
  [ -z "$(git -C "$repo" status --porcelain --untracked-files=no 2>/dev/null)" ] || dirty=true
  source_desc="checkout $repo"
}

if [ "$from_source" = 1 ]; then
  build_from_source
else
  command -v curl >/dev/null || die "curl not found"
  status=0; download || status=$?
  if [ "$status" = 3 ]; then
    echo "No prebuilt binary for $(uname -s) $(uname -m) in this release." >&2
    [ -n "$repo" ] || die "clone the repo and run plus/install.sh --from-source"
    build_from_source
  elif [ "$status" != 0 ]; then
    exit "$status"
  fi
fi

# Binary. An rtk that is not ours is kept as rtk.previous and restored by uninstall.sh.
mkdir -p "$prefix/bin" "$meta_dir"
if [ -f "$bin" ] && [ ! -f "$meta_dir/build.json" ]; then
  mv "$bin" "$bin.previous"; echo "kept existing $bin as $bin.previous"
fi
tmp="$bin.tmp.$$"
cp "$built" "$tmp" && chmod 755 "$tmp" && mv "$tmp" "$bin"
cp "$uninstall_src" "$meta_dir/uninstall.sh"

cat > "$meta_dir/build.json" <<EOF
{
  "product": "rtk-plus",
  "version": "$("$bin" --version | awk '{print $2}')",
  "commit": "${commit:-unknown}",
  "dirty": $dirty,
  "features": "no-default-features",
  "binary": "$bin",
  "binary_sha256": "$(sha256 "$bin")",
  "installed_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "source": "$source_desc"
}
EOF
echo "installed $bin ($("$bin" --version)) from $source_desc"

# Hook and skill. $meta_dir/agents records them for uninstall.sh.
if [ -n "$agent" ]; then
  mkdir -p "$config_dir"
  if [ "$agent" = claude ]; then
    CLAUDE_CONFIG_DIR="$config_dir" "$bin" init -g --auto-patch </dev/null
  else
    CODEX_HOME="$config_dir" "$bin" init -g --codex </dev/null
  fi
  if [ "$skill" = 1 ]; then
    rm -rf "$config_dir/skills/rtk-plus"; mkdir -p "$config_dir/skills/rtk-plus"
    cp -R "$skill_src/." "$config_dir/skills/rtk-plus/"
    echo "installed skill $config_dir/skills/rtk-plus"
  fi
  touch "$meta_dir/agents"
  grep -vxF "$agent $config_dir" "$meta_dir/agents" > "$work/agents" || true
  echo "$agent $config_dir" >> "$work/agents"
  cp "$work/agents" "$meta_dir/agents"
fi

resolved=$(command -v rtk 2>/dev/null || true)
if [ "$resolved" != "$bin" ]; then
  echo "WARNING: 'rtk' on PATH resolves to '${resolved:-nothing}', not $bin." >&2
  echo "         The hook calls 'rtk' from PATH: put $prefix/bin first." >&2
fi

if [ -n "$agent" ]; then
  env_var=CLAUDE_CONFIG_DIR; [ "$agent" = claude ] || env_var=CODEX_HOME
  show="rtk init --show"; [ "$agent" = claude ] || show="rtk init --show --codex"
  cat <<EOF

Done. Restart $agent so it loads the hook.
Check: $env_var=$config_dir $show
Remove: sh $meta_dir/uninstall.sh [--agent $agent --config-dir $config_dir]
EOF
else
  cat <<EOF

Binary installed. Register a hook with: install.sh --agent claude|codex [--config-dir DIR]
EOF
fi
