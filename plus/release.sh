#!/bin/sh
# Build rtk-plus and publish it as a GitHub release.
#
#   plus/release.sh TAG [--only]     e.g. plus/release.sh plus-v1.4.0.1 --only
#
# Binaries: this machine's target, built here, and Linux x86_64 and aarch64 (musl, static),
# built from the same commit by .github/workflows/plus-linux.yml. The script pushes the branch,
# dispatches that workflow and waits for it; if it fails, nothing is tagged or released.
# Assets: rtk-plus-<target>.tar.gz per target (rtk, skill/, uninstall.sh, LICENSE, release.json),
# install.sh with this release's tag and checksums built in, and checksums.txt.
# Tags HEAD, pushes the tag, creates the release (latest), then writes the install
# command of each agent (Claude Code, Codex) with the SHA-256 of install.sh into README.md
# and commits and pushes that.
# --only deletes all other plus-* releases and their tags afterwards. A tag is never reused:
# GitHub's CDN keeps serving an old asset under the same URL, which fails the checksum.
# Tags start with `plus-`, never `v`, so they don't collide with upstream's.
set -eu

tag=${1:-}
only=0; [ "${2:-}" != --only ] || only=1
case "$tag" in plus-*) ;; *) echo "usage: plus/release.sh plus-<version> [--only]" >&2; exit 2 ;; esac

repo=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
cd "$repo"
gh_repo="${RTK_PLUS_REPO:-David3Ar/rtk-plus}"
branch=$(git rev-parse --abbrev-ref HEAD)
workflow=plus-linux.yml
linux_targets="x86_64-unknown-linux-musl aarch64-unknown-linux-musl"

# readme_install CLAUDE_CMD CODEX_CMD: README.md on stdout, each agent's command between its
# install markers (<!-- install:begin AGENT … --> … <!-- install:end -->); fails unless there is
# exactly one block per agent.
readme_install() {
  CLAUDE_CMD="$1" CODEX_CMD="$2" awk '
    /^<!-- install:begin/ {
      cmd = ENVIRON[toupper($3) "_CMD"]
      if (cmd == "" || seen[$3]++) exit 1
      print; print "```sh"; print cmd; print "```"; skip = 1; next
    }
    /^<!-- install:end/ { skip = 0 }
    !skip { print }
    END { if (seen["claude"] != 1 || seen["codex"] != 1) exit 1 }' README.md
}
readme_error="README.md needs one install block for claude and one for codex"

[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "commit or stash tracked changes first" >&2; exit 1; }
readme_install claude codex >/dev/null || { echo "$readme_error" >&2; exit 1; }
command -v gh >/dev/null || { echo "gh not found" >&2; exit 1; }
if gh release view "$tag" --repo "$gh_repo" >/dev/null 2>&1 || git rev-parse -q --verify "refs/tags/$tag" >/dev/null \
  || [ -n "$(git ls-remote --tags origin "refs/tags/$tag")" ]; then
  echo "$tag already exists; use a new tag (assets under a reused tag stay cached)" >&2; exit 1
fi

# Linux binaries: the workflow builds the pushed commit while this machine builds its own.
sha=$(git rev-parse HEAD)
git push origin "$branch"
out=$(gh workflow run "$workflow" --repo "$gh_repo" --ref "$branch" 2>&1) || { echo "$out" >&2; exit 1; }
run=$(printf '%s\n' "$out" | sed -n 's|.*/actions/runs/\([0-9][0-9]*\).*|\1|p' | tail -1)
[ -n "$run" ] || { echo "gh workflow run named no run: $out" >&2; exit 1; }
run_url="https://github.com/$gh_repo/actions/runs/$run"
[ "$(gh run view "$run" --repo "$gh_repo" --json headSha --jq .headSha)" = "$sha" ] \
  || { echo "$run_url does not build $sha; nothing tagged or released" >&2; exit 1; }

target=$(rustc -vV | sed -n 's/^host: //p')
# No telemetry endpoint: the binary must never send (plus/docs/rules.md).
env -u RTK_TELEMETRY_URL -u RTK_TELEMETRY_TOKEN \
  cargo build --locked --release --no-default-features -p rtk --bin rtk
version=$(target/release/rtk --version | awk '{print $2}')
commit=$(git rev-parse --short HEAD)

dist="$repo/target/plus-dist"
rm -rf "$dist"; mkdir -p "$dist"
: > "$dist/sums"

# package TARGET BINARY: writes rtk-plus-TARGET.tar.gz and adds its line to sums.
package() {
  pkg="$dist/$1/rtk-plus"
  mkdir -p "$pkg/skill"
  cp "$2" "$pkg/rtk"; chmod 755 "$pkg/rtk"
  cp -R plus/skill/rtk-plus "$pkg/skill/"
  cp plus/uninstall.sh LICENSE "$pkg/"
  cat > "$pkg/release.json" <<EOF
{
  "product": "rtk-plus",
  "tag": "$tag",
  "version": "$version",
  "commit": "$commit",
  "target": "$1",
  "features": "no-default-features"
}
EOF
  # Without extended attributes and ._ files, which GNU tar warns about on Linux.
  COPYFILE_DISABLE=1 tar --no-xattrs -czf "$dist/rtk-plus-$1.tar.gz" -C "$dist/$1" rtk-plus
  echo "$(shasum -a 256 "$dist/rtk-plus-$1.tar.gz" | awk '{print $1}')  rtk-plus-$1.tar.gz" >> "$dist/sums"
}
package "$target" target/release/rtk

echo "Waiting for the Linux binaries: $run_url"
gh run watch "$run" --repo "$gh_repo" --exit-status --compact --interval 15 \
  || { echo "Linux build failed: $run_url; nothing tagged or released" >&2; exit 1; }
gh run download "$run" --repo "$gh_repo" --dir "$dist/linux"
for t in $linux_targets; do package "$t" "$dist/linux/rtk-$t/rtk"; done

# install.sh for this release: tag and checksums built in.
PIN_TAG="$tag" PIN_SUMS="$(cat "$dist/sums")" awk '
  $0 == "pinned_tag=\"\"" { print "pinned_tag=\"" ENVIRON["PIN_TAG"] "\""; n++; next }
  $0 == "pinned_sums=\"\"" { print "pinned_sums=\"" ENVIRON["PIN_SUMS"] "\""; n++; next }
  { print }
  END { if (n != 2) exit 1 }' plus/install.sh > "$dist/install.sh" \
  || { echo "plus/install.sh lacks the pinned_tag/pinned_sums lines" >&2; exit 1; }
install_sum=$(shasum -a 256 "$dist/install.sh" | awk '{print $1}')
{ cat "$dist/sums"; echo "$install_sum  install.sh"; } > "$dist/checksums.txt"

git tag -a "$tag" -m "rtk-plus $tag"
git push origin "$tag"

url="https://github.com/$gh_repo/releases/download/$tag/install.sh"
# install_cmd AGENT: the two-line install command for AGENT.
install_cmd() {
  printf 'curl -fsSLo /tmp/rtk-plus-install.sh %s\necho "%s  /tmp/rtk-plus-install.sh" | shasum -a 256 -c - && RTK_AGENT=%s sh /tmp/rtk-plus-install.sh' \
    "$url" "$install_sum" "$1"
}
claude_cmd=$(install_cmd claude)
codex_cmd=$(install_cmd codex)
prebuilt=""
for t in "$target" $linux_targets; do prebuilt="$prebuilt${prebuilt:+, }\`$t\`"; done

gh release create "$tag" "$dist"/rtk-plus-*.tar.gz "$dist/install.sh" "$dist/checksums.txt" --repo "$gh_repo" \
  --title "rtk-plus $tag" --latest --verify-tag \
  --notes "rtk-plus built from \`$commit\` (RTK $version, \`--no-default-features\`). Prebuilt: $prebuilt. On Linux without \`shasum\` (it comes with Perl), check with \`sha256sum -c -\` instead.

Claude Code:

\`\`\`sh
$claude_cmd
\`\`\`

Codex:

\`\`\`sh
$codex_cmd
\`\`\`

For another config directory, either agent: add \`RTK_CONFIG_DIR=DIR\` before \`sh\`."

# README: the new install commands (checked before the build).
readme_install "$claude_cmd" "$codex_cmd" > "$dist/README.md" || { echo "$readme_error" >&2; exit 1; }
cp "$dist/README.md" README.md
if ! git diff --quiet README.md; then
  git commit -q -m "plus(release): install command for $tag" README.md
  git push origin "$branch"
fi
if [ "$only" = 1 ]; then
  for old in $(gh release list --repo "$gh_repo" --limit 100 --json tagName --jq '.[].tagName'); do
    case "$old" in plus-*) [ "$old" = "$tag" ] || {
      gh release delete "$old" --repo "$gh_repo" --cleanup-tag --yes; git tag -d "$old" 2>/dev/null || true
      echo "deleted release $old"; } ;; esac
  done
fi
echo "released $tag for $target $linux_targets, install.sh ($install_sum)"
