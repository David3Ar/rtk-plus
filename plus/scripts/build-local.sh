#!/bin/sh
# Reproduce the reviewed CLI build without replacing Homebrew's RTK.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source_dir=$(mktemp -d "${TMPDIR:-/tmp}/rtk-codex-build.XXXXXX")
revision=4ef8730cf3a0dea11c8d64a9b90bc0616fe52100
git clone --depth 1 --branch v1.0.1 https://github.com/rtk-ai/rtk.git "$source_dir"
test "$(git -C "$source_dir" rev-parse HEAD)" = "$revision"
git -C "$source_dir" apply "$script_dir/../patches/v1.0.1-information-preservation.patch"
cargo test --locked --no-default-features --manifest-path "$source_dir/Cargo.toml" --lib regression_
cargo test --locked --no-default-features --manifest-path "$source_dir/Cargo.toml" --test generic_diagnostic_preservation_test
cargo build --locked --release --no-default-features --manifest-path "$source_dir/Cargo.toml" -p rtk --bin rtk
printf 'Built patched RTK: %s/target/release/rtk\n' "$source_dir"
printf 'Run the differential checks before replacing the installed local binary.\n'
