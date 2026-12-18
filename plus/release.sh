#!/bin/sh
# Build rtk-plus for this machine and publish it as a GitHub release asset.
#
#   plus/release.sh TAG     e.g. plus/release.sh plus-v1.3.0.1
#
# First run for a TAG: tags HEAD, pushes branch and tag, creates the release (marked latest).
# Later runs for the same TAG (on another platform) add that platform's archive and merge
# checksums.txt. Assets: rtk-plus-<target>.tar.gz with rtk, skill/, uninstall.sh, LICENSE and
# release.json. Tags start with `plus-`, never `v`, so they don't collide with upstream's.
set -eu

tag=${1:-}
case "$tag" in plus-*) ;; *) echo "usage: plus/release.sh plus-<version>" >&2; exit 2 ;; esac

repo=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
cd "$repo"
gh_repo="${RTK_PLUS_REPO:-David3Ar/rtk-plus}"
branch=$(git rev-parse --abbrev-ref HEAD)

[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "commit or stash tracked changes first" >&2; exit 1; }
command -v gh >/dev/null || { echo "gh not found" >&2; exit 1; }

target=$(rustc -vV | sed -n 's/^host: //p')
cargo build --locked --release --no-default-features -p rtk --bin rtk

dist="$repo/target/plus-dist"
rm -rf "$dist"; mkdir -p "$dist/rtk-plus/skill"
cp target/release/rtk "$dist/rtk-plus/rtk"
cp -R plus/skill/rtk-plus "$dist/rtk-plus/skill/"
cp plus/uninstall.sh LICENSE "$dist/rtk-plus/"
cat > "$dist/rtk-plus/release.json" <<EOF
{
  "product": "rtk-plus",
  "tag": "$tag",
  "version": "$(target/release/rtk --version | awk '{print $2}')",
  "commit": "$(git rev-parse --short HEAD)",
  "target": "$target",
  "features": "no-default-features"
}
EOF
asset="rtk-plus-$target.tar.gz"
tar -czf "$dist/$asset" -C "$dist" rtk-plus
sum=$(shasum -a 256 "$dist/$asset" | awk '{print $1}')

if gh release view "$tag" --repo "$gh_repo" >/dev/null 2>&1; then
  [ "$(git rev-parse "$tag^{commit}")" = "$(git rev-parse HEAD)" ] \
    || { echo "$tag points to another commit; check out $tag first" >&2; exit 1; }
  gh release download "$tag" --repo "$gh_repo" --pattern checksums.txt --dir "$dist" --clobber
  grep -v "  $asset\$" "$dist/checksums.txt" > "$dist/checksums.new" || true
  echo "$sum  $asset" >> "$dist/checksums.new"
  mv "$dist/checksums.new" "$dist/checksums.txt"
  gh release upload "$tag" "$dist/$asset" "$dist/checksums.txt" --repo "$gh_repo" --clobber
  echo "added $asset to $tag"
else
  echo "$sum  $asset" > "$dist/checksums.txt"
  git tag -a "$tag" -m "rtk-plus $tag"
  git push origin "$branch" "$tag"
  gh release create "$tag" "$dist/$asset" "$dist/checksums.txt" --repo "$gh_repo" \
    --title "rtk-plus $tag" --latest --verify-tag \
    --notes "rtk-plus built from \`$(git rev-parse --short HEAD)\` (RTK $(target/release/rtk --version | awk '{print $2}'), \`--no-default-features\`).

Install: \`curl -fsSL https://raw.githubusercontent.com/$gh_repo/$branch/plus/install.sh | sh -s -- --agent claude\`

Prebuilt: \`$target\`. Other platforms: clone and run \`plus/install.sh --from-source\`."
  echo "released $tag with $asset"
fi
