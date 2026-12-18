# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## rtk-plus

This repo is a staging fork of [rtk-ai/rtk](https://github.com/rtk-ai/rtk): upstream's tree plus
the commits on branch `plus`. Everything of our own lives in `plus/`. Rules, filters and the
development workflow: [rules](plus/docs/rules.md), [filters](plus/docs/filters.md),
[development](plus/docs/development.md). They take precedence over upstream docs.

## Project Overview

**rtk (Rust Token Killer)** is a high-performance CLI proxy that minimizes LLM token consumption by filtering and compressing command outputs. It reduces bash output on common development operations (each filter must cut at least 20%; most cut far more) through smart filtering, grouping, truncation, and deduplication. All percentages in this repo measure bash output, not your bill. RTK ships no tokenizer (`src/core/tracking.rs` estimates tokens as `bytes / 4`), so the ratios are reliable but the absolute token counts are approximate.

## Development Commands

rtk-plus builds with `--no-default-features` (Apache-2.0 core only, without the BUSL-1.1 engine).

```bash
cargo build --release --no-default-features
cargo test --no-default-features -p rtk --no-fail-fast    # always --no-fail-fast
cargo test --no-default-features -p rtk <test_name>
cargo clippy --no-default-features --all-targets
cargo fmt
python3 -I plus/compare/compare.py UPSTREAM_BIN "$PWD/target/release/rtk"
python3 -I plus/compare/routes.py  UPSTREAM_BIN "$PWD/target/release/rtk"
```

`UPSTREAM_BIN` is an upstream binary built with `--no-default-features`; give both paths as
absolute paths. Do not run tests in parallel with a build. Details: [development](plus/docs/development.md).

## Architecture

rtk uses a **command proxy architecture**: `main.rs` routes CLI commands via a Clap `Commands` enum to specialized filter modules in `src/cmds/*/`, each of which executes the underlying command and compresses its output. Token savings are tracked in SQLite via `src/core/tracking.rs`.

For the full architecture, component details, and module development patterns, see:
- [ARCHITECTURE.md](docs/contributing/ARCHITECTURE.md) — System design, module organization, filtering strategies, error handling
- [docs/contributing/TECHNICAL.md](docs/contributing/TECHNICAL.md) — End-to-end flow, folder map, hook system, filter pipeline

Module responsibilities are documented in each folder's `README.md` and each file's `//!` doc header. Browse `src/cmds/*/` to discover available filters.

`rtk bypass <cmd>` runs a command unfiltered (`rtk proxy` is a deprecated alias). `engine/` and
`proxy/` (BUSL-1.1) come from upstream and are not part of the rtk-plus binary; leave them alone.

## Coding Rules

Rust patterns, error handling, and anti-patterns are defined in `.claude/rules/rust-patterns.md` (auto-loaded into context). Key points:

- **anyhow::Result** everywhere, always `.context("description")?`
- **No unwrap()** in production code
- **`LazyLock` statics** for all regex (never compile on every function call)
- **Fallback pattern**: if filter fails, execute raw command unchanged
- **No async**: single-threaded by design (startup <10ms)
- **Exit code propagation**: `std::process::exit(code)` on child failure
- **No dead code**: upstream treats it as an error. When replacing a filter, delete orphaned variants and helpers.

Testing strategy and performance targets are defined in `.claude/rules/cli-testing.md` (auto-loaded). Key targets: <10ms on the hook path, ≥20% reduction in bash output bytes per filter (the CONTRIBUTING.md floor).

For the step-by-step filter implementation checklist, see [src/cmds/README.md](src/cmds/README.md#adding-a-new-command-filter).

## Build Verification

After Rust edits, before committing: `cargo fmt`, `cargo clippy --no-default-features --all-targets`
(zero warnings) and `cargo test --no-default-features -p rtk --no-fail-fast` must pass.

For filter changes, check the hook path stays under 10ms:

```bash
cargo build --release --no-default-features
hyperfine 'target/release/rtk git log -10' --warmup 3
```
