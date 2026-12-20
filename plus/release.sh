#!/bin/sh
# Build rtk-plus for this machine and publish it as a GitHub release.
#
#   plus/release.sh TAG [--only]     e.g. plus/release.sh plus-v1.3.0.2 --only
#
# Assets: rtk-plus-<target>.tar.gz (rtk, skill/, uninstall.sh, LICENSE, release.json),
# install.sh with this release's tag and checksums built in, and checksums.txt.
# Tags HEAD, pushes branch and tag, creates the release (latest), then writes the install
# command with the SHA-256 of install.sh into README.md and commits and pushes that.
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

[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "commit or stash tracked changes first" >&2; exit 1; }
command -v gh >/dev/null || { echo "gh not found" >&2; exit 1; }
if gh release view "$tag" --repo "$gh_repo" >/dev/null 2>&1 || git rev-parse -q --verify "refs/tags/$tag" >/dev/null \
  || [ -n "$(git ls-remote --tags origin "refs/tags/$tag")" ]; then
  echo "$tag already exists; use a new tag (assets under a reused tag stay cached)" >&2; exit 1
fi

target=$(rustc -vV | sed -n 's/^host: //p')
# No telemetry endpoint: the binary must never send (plus/docs/rules.md).
env -u RTK_TELEMETRY_URL -u RTK_TELEMETRY_TOKEN \
  cargo build --locked --release --no-default-features -p rtk --bin rtk
version=$(target/release/rtk --version | awk '{print $2}')
commit=$(git rev-parse --short HEAD)

dist="$repo/target/plus-dist"
rm -rf "$dist"; mkdir -p "$dist/rtk-plus/skill"
cp target/release/rtk "$dist/rtk-plus/rtk"
cp -R plus/skill/rtk-plus "$dist/rtk-plus/skill/"
cp plus/uninstall.sh LICENSE "$dist/rtk-plus/"
cat > "$dist/rtk-plus/release.json" <<EOF
{
  "product": "rtk-plus",
  "tag": "$tag",
  "version": "$version",
  "commit": "$commit",
  "target": "$target",
  "features": "no-default-features"
}
EOF
asset="rtk-plus-$target.tar.gz"
tar -czf "$dist/$asset" -C "$dist" rtk-plus
echo "$(shasum -a 256 "$dist/$asset" | awk '{print $1}')  $asset" > "$dist/sums"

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
git push origin "$branch" "$tag"

url="https://github.com/$gh_repo/releases/download/$tag/install.sh"
cmd="curl -fsSLo /tmp/rtk-plus-install.sh $url
echo \"$install_sum  /tmp/rtk-plus-install.sh\" | shasum -a 256 -c - && sh /tmp/rtk-plus-install.sh"

gh release create "$tag" "$dist/$asset" "$dist/install.sh" "$dist/checksums.txt" --repo "$gh_repo" \
  --title "rtk-plus $tag" --latest --verify-tag \
  --notes "rtk-plus built from \`$commit\` (RTK $version, \`--no-default-features\`). Prebuilt: \`$target\`.

\`\`\`sh
$cmd
\`\`\`

\`RTK_AGENT=codex\` and \`RTK_CONFIG_DIR=DIR\` are optional, set before \`sh\`."

# README: replace the command between the install markers.
CMD="$cmd" awk '
  /^<!-- install:begin/ { print; print "```sh"; print ENVIRON["CMD"]; print "```"; skip = 1; n++; next }
  /^<!-- install:end/ { skip = 0 }
  !skip { print }
  END { if (n != 1) exit 1 }' README.md > "$dist/README.md" \
  || { echo "README.md lacks the install markers" >&2; exit 1; }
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
echo "released $tag: $asset, install.sh ($install_sum)"
