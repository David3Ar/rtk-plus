//! rtk-plus: lossless `git status --short`, `rg -n` and `git grep -n` output.
//!
//! These commands print one record per path, and the paths repeat. The records
//! keep their order, status columns and content; only the directory (git) or
//! file name (rg, git grep) moves into a dictionary printed once at the top:
//!
//! ```text
//! RTK-PREFIX-v1 git (expand @N after Git status columns; before rg line)
//! @0="src/very/long/dir/"
//!  M @0:file.rs
//! ```
//!
//! Anything that does not fit the contract is returned byte for byte, and
//! failed runs are never encoded.

use anyhow::Result;
use regex::Regex;
use std::path::Path;
use std::sync::LazyLock;

use crate::core::arg_tokenizer::{
    Dialect, Flag, Grammar, TokenKind as ArgKind, ValueSpec, before_dashdash, tokenize_grammar,
};
use crate::core::prefix_codec::{self, run::run_encoded};
use crate::core::utils::resolved_command;

const HEADER_SUFFIX: &str = " (expand @N after Git status columns; before rg line)\n";

static RG_RECORD: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^([^:]+):(\d+):(.*)$").expect("invalid rg record regex"));

/// `git status --short` and `git status -sb`; `args` follow `status`. Global
/// git options are the caller's to rule out.
pub fn status_eligible(args: &[String]) -> bool {
    matches!(
        args.iter().map(String::as_str).collect::<Vec<_>>()[..],
        ["--short"] | ["-sb"]
    )
}

/// `rg` with explicit plain line records. Machine, context, heading and custom
/// formats stay native. `args` are the arguments after `rg`.
pub fn rg_eligible(args: &[String]) -> bool {
    if !args.iter().any(|arg| arg == "-n" || arg == "--line-number") {
        return false;
    }
    const OPTIONS: [&str; 6] = [
        "-n",
        "--line-number",
        "-F",
        "--fixed-strings",
        "-i",
        "--ignore-case",
    ];
    let mut before_separator = true;
    for arg in args {
        if arg == "--" {
            before_separator = false;
        } else if before_separator && arg.starts_with('-') && !OPTIONS.contains(&arg.as_str()) {
            return false;
        }
    }
    true
}

const GREP_LINE_NUMBER: Flag = Flag::pair("n", "line-number");
/// `git grep` options that change neither the record format nor what a
/// record is. `-e` takes the pattern as its value.
const GIT_GREP_FLAGS: &[Flag] = &[
    GREP_LINE_NUMBER,
    Flag::pair("i", "ignore-case"),
    Flag::pair("F", "fixed-strings"),
    Flag::pair("E", "extended-regexp"),
    Flag::short("I"),
    Flag::pair("w", "word-regexp"),
    Flag::short("e").takes(ValueSpec::value()),
];
const GIT_GREP_GRAMMAR: Grammar = Grammar::new(Dialect::Posix, &[GIT_GREP_FLAGS]);

/// `git grep` (arguments after `grep`) with line numbers and only the options
/// above, so each line is rg's `path:line:text` record. Any other option
/// (`-l`, `-c`, context, `--heading`, `-z`) stays native. A revision prints
/// `rev:path:line:` records, which the encoder returns byte for byte.
pub fn git_grep_eligible(args: &[String]) -> bool {
    let tokens = tokenize_grammar(args, &GIT_GREP_GRAMMAR);
    let options = before_dashdash(&tokens);
    options.iter().any(|token| token.is(&GREP_LINE_NUMBER))
        && options.iter().all(|token| match token.kind {
            ArgKind::Short | ArgKind::Long => token.flag().is_some(),
            ArgKind::Positional | ArgKind::DashDash => true,
        })
}

/// The arguments after `grep` when `git <args>` is an eligible `git grep`.
pub fn git_grep_args(args: &[std::ffi::OsString]) -> Option<Vec<String>> {
    let (sub, rest) = args.split_first()?;
    let rest: Vec<String> = rest
        .iter()
        .map(|arg| arg.to_str().map(str::to_string))
        .collect::<Option<_>>()?;
    (sub == "grep" && git_grep_eligible(&rest)).then_some(rest)
}

/// Kind of record an encoder works on.
#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Git,
    Rg,
}

impl Kind {
    fn name(self) -> &'static str {
        match self {
            Kind::Git => "git",
            Kind::Rg => "rg",
        }
    }
}

/// `(shared prefix, record)` of one output line, or `None` when the line is
/// not a plain record: quoted names, rename arrows, branch metadata and
/// unknown status columns stay raw.
fn split_record<'a>(
    kind: Kind,
    line: &'a str,
    is_file: &dyn Fn(&str) -> bool,
) -> Option<(String, String)> {
    match kind {
        Kind::Git => {
            let bytes = line.as_bytes();
            let status = |b: u8| b" MADRCU?!".contains(&b);
            if bytes.len() < 3
                || !status(bytes[0])
                || !status(bytes[1])
                || bytes[2] != b' '
                || line.contains('"')
                || line.contains(" -> ")
            {
                return None;
            }
            let (prefix, leaf) = line[3..].rsplit_once('/')?;
            if leaf.is_empty() {
                return None;
            }
            Some((format!("{prefix}/"), format!("{}{leaf}", &line[..3])))
        }
        Kind::Rg => {
            let caps = RG_RECORD.captures(line)?;
            if !is_file(&caps[1]) {
                return None;
            }
            Some((
                format!("{}:", &caps[1]),
                format!("{}:{}", &caps[2], &caps[3]),
            ))
        }
    }
}

fn compact(raw: &[u8], kind: Kind, is_file: &dyn Fn(&str) -> bool) -> Vec<u8> {
    if let Some(protected) = prefix_codec::protect(raw, kind.name()) {
        return protected;
    }
    let Some(lines) = prefix_codec::text_lines(raw) else {
        return raw.to_vec();
    };
    let mut records = Vec::with_capacity(lines.len());
    for line in &lines {
        match split_record(kind, line, is_file) {
            Some(record) => records.push(record),
            None => return raw.to_vec(),
        }
    }
    if records.is_empty() {
        return raw.to_vec();
    }
    let mut prefixes: Vec<&str> = Vec::new();
    for (prefix, _) in &records {
        if !prefixes.contains(&prefix.as_str()) {
            prefixes.push(prefix);
        }
    }
    let mut out = format!("RTK-PREFIX-v1 {}{HEADER_SUFFIX}", kind.name());
    for (id, prefix) in prefixes.iter().enumerate() {
        out.push_str(&format!("@{id}={}\n", prefix_codec::json_string(prefix)));
    }
    for (prefix, record) in &records {
        let id = prefixes.iter().position(|p| *p == prefix).unwrap_or(0);
        match kind {
            Kind::Git => out.push_str(&format!("{}@{id}:{}\n", &record[..3], &record[3..])),
            Kind::Rg => out.push_str(&format!("@{id}:{record}\n")),
        }
    }
    let packed = out.into_bytes();
    if prefix_codec::worth_it(packed.len(), raw.len()) {
        packed
    } else {
        raw.to_vec()
    }
}

/// Encoded `git status --short` output.
pub fn compact_git(raw: &[u8]) -> Vec<u8> {
    compact(raw, Kind::Git, &|_| true)
}

/// Encoded `rg -n` output; a record is only shared when `is_file(path)` holds.
pub fn compact_rg(raw: &[u8], is_file: &dyn Fn(&str) -> bool) -> Vec<u8> {
    compact(raw, Kind::Rg, is_file)
}

/// Raw bytes of a failed run, the codec's output otherwise.
fn on_success(raw: &[u8], code: i32, encode: impl FnOnce(&[u8]) -> Vec<u8>) -> Vec<u8> {
    if code == 0 { encode(raw) } else { raw.to_vec() }
}

/// Run `git status <args>` once.
pub fn run_status(args: &[String]) -> Result<i32> {
    let mut cmd = resolved_command("git");
    cmd.arg("status").args(args);
    let label = crate::core::shell::display_command(
        &[&["git".to_string(), "status".to_string()][..], args].concat(),
    );
    run_encoded(
        cmd,
        &label,
        |raw, code| on_success(raw, code, compact_git),
        |raw, _| raw.to_vec(),
    )
}

/// Run `rg` (arguments after `rg`) once.
pub fn run_rg(args: &[String]) -> Result<i32> {
    let mut cmd = resolved_command("rg");
    cmd.args(args);
    let label = crate::core::shell::display_command(&[&["rg".to_string()][..], args].concat());
    run_records(cmd, &label)
}

/// Run `git grep` (arguments after `grep`) once; its records are rg's.
pub fn run_git_grep(args: &[String]) -> Result<i32> {
    let mut cmd = resolved_command("git");
    cmd.arg("grep").args(args);
    let label = crate::core::shell::display_command(
        &[&["git".to_string(), "grep".to_string()][..], args].concat(),
    );
    run_records(cmd, &label)
}

/// Run a search that prints `path:line:text` records, encoded when it succeeds.
fn run_records(cmd: std::process::Command, label: &str) -> Result<i32> {
    run_encoded(
        cmd,
        label,
        |raw, code| {
            on_success(raw, code, |raw| {
                compact_rg(raw, &|path| Path::new(path).is_file())
            })
        },
        |raw, _| raw.to_vec(),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn args(words: &[&str]) -> Vec<String> {
        words.iter().map(|w| w.to_string()).collect()
    }

    /// Inverse of the encoders, for round-trip checks.
    fn expand(raw: &[u8], kind: Kind) -> Vec<u8> {
        let header = format!("RTK-PREFIX-v1 {}{HEADER_SUFFIX}", kind.name());
        let Some(body) = raw.strip_prefix(header.as_bytes()) else {
            return raw.to_vec();
        };
        let lines = prefix_codec::text_lines(body).expect("text");
        let mut prefixes: Vec<String> = Vec::new();
        let mut index = 0;
        while let Some(rest) = lines
            .get(index)
            .and_then(|l| l.strip_prefix('@'))
            .and_then(|l| l.split_once('='))
        {
            assert_eq!(rest.0, prefixes.len().to_string());
            prefixes.push(serde_json::from_str(rest.1).expect("json"));
            index += 1;
        }
        let mut out = String::new();
        for line in &lines[index..] {
            let start = if kind == Kind::Git { 3 } else { 0 };
            let (key, tail) = line[start..].split_once(':').expect("reference");
            out.push_str(&line[..start]);
            out.push_str(&prefixes[key[1..].parse::<usize>().expect("id")]);
            out.push_str(tail);
            out.push('\n');
        }
        out.into_bytes()
    }

    #[test]
    fn eligible_forms() {
        assert!(status_eligible(&args(&["--short"])));
        assert!(status_eligible(&args(&["-sb"])));
        assert!(!status_eligible(&args(&[])));
        assert!(!status_eligible(&args(&["--porcelain"])));
        assert!(!status_eligible(&args(&["--short", "-z"])));
        assert!(rg_eligible(&args(&["-n", "pattern", "."])));
        assert!(rg_eligible(&args(&["-n", "-F", "--", "-flag", "."])));
        assert!(!rg_eligible(&args(&["-n", "--json", "x"])));
        assert!(!rg_eligible(&args(&["-n", "-C", "2", "x"])));
        assert!(!rg_eligible(&args(&["--heading", "-n", "x"])));
        assert!(!rg_eligible(&args(&["pattern", "."])));
        assert!(git_grep_eligible(&args(&["-n", "pattern"])));
        assert!(git_grep_eligible(&args(&["-nEI", "a|b", "--", "src"])));
        assert!(git_grep_eligible(&args(&[
            "--line-number",
            "-e",
            "-x",
            "src"
        ])));
        assert!(git_grep_eligible(&args(&["-in", "x", "--", "-n"])));
        assert!(!git_grep_eligible(&args(&["pattern"])));
        assert!(!git_grep_eligible(&args(&["-e", "-n"])));
        assert!(!git_grep_eligible(&args(&["-n", "-l", "x"])));
        assert!(!git_grep_eligible(&args(&["-n", "-C", "2", "x"])));
        assert!(!git_grep_eligible(&args(&["-n", "--heading", "x"])));
        assert!(!git_grep_eligible(&args(&["x", "--", "-n"])));
    }

    #[test]
    fn git_grep_grammar_matches_its_table() {
        use crate::core::arg_tokenizer::assert_takes_value_table;
        assert_takes_value_table(
            &GIT_GREP_GRAMMAR,
            &[
                (ArgKind::Short, &["n", "i", "F", "E", "I", "w"], None),
                (
                    ArgKind::Long,
                    &[
                        "line-number",
                        "ignore-case",
                        "fixed-strings",
                        "extended-regexp",
                        "word-regexp",
                    ],
                    None,
                ),
                (ArgKind::Short, &["e"], Some(ValueSpec::value())),
            ],
        );
    }

    #[test]
    fn legacy_dictionary_bytes_remain_identical() {
        for kind in [Kind::Git, Kind::Rg] {
            let mut prefix = "directory/with/a/very/long/repeated/prefix/".to_string();
            if kind == Kind::Rg {
                prefix.push_str("file.py:");
            }
            let line = match kind {
                Kind::Git => format!(" M {prefix}file.py\n"),
                Kind::Rg => format!("{prefix}1:content\n"),
            };
            let raw = line.repeat(40);
            let record = match kind {
                Kind::Git => " M @0:file.py\n",
                Kind::Rg => "@0:1:content\n",
            };
            let expected = format!(
                "RTK-PREFIX-v1 {}{HEADER_SUFFIX}@0=\"{prefix}\"\n{}",
                kind.name(),
                record.repeat(40)
            );
            assert_eq!(
                compact(raw.as_bytes(), kind, &|_| true),
                expected.as_bytes()
            );
            assert_eq!(expand(expected.as_bytes(), kind), raw.as_bytes());
        }
    }

    #[test]
    fn reserved_native_output_is_protected() {
        let payloads: [&[u8]; 3] = [
            b"RTK-PREFIX-v1 go (expand @N: at line start; other lines unchanged)\n@0=\"p\"\n@0:x\n",
            b"RTK-CTEST-v1 native lookalike\xff\x00",
            b"RTK-PREFIX-v1 git (expand @N: at line start; other lines unchanged)\nno newline",
        ];
        for kind in [Kind::Git, Kind::Rg] {
            for raw in payloads {
                let packed = compact(raw, kind, &|_| true);
                assert_ne!(packed, raw);
                assert!(packed.ends_with(raw));
                let nested = compact(&packed, kind, &|_| true);
                assert!(nested.ends_with(&packed));
            }
        }
    }

    #[test]
    fn git_roundtrip_all_names_status_and_order() {
        let raw: String = [" M", "M ", "??", "A "]
            .iter()
            .cycle()
            .take(48)
            .enumerate()
            .map(|(i, s)| format!("{s} directory/with/a/very/long/repeated/prefix/file {i}.txt\n"))
            .collect();
        let packed = compact_git(raw.as_bytes());
        assert!(packed.len() < raw.len());
        assert_eq!(expand(&packed, Kind::Git), raw.as_bytes());
    }

    #[test]
    fn git_weird_names_and_metadata_stay_raw() {
        let cases: [&[u8]; 6] = [
            b" M \"new\\nline\"\n",
            b"R  before -> after\n",
            b"## main...origin/main\n",
            b" M file\n",
            b" M bad\xff\n",
            b" M one\ntwo\n",
        ];
        for raw in cases {
            assert_eq!(compact_git(raw), raw);
        }
    }

    #[test]
    fn rg_roundtrip_every_line_and_content() {
        let raw: String = (0..50)
            .map(|i| format!("directory/with/a/long/prefix/file name.py:{i}:@3:content:{i}\n"))
            .collect();
        let packed = compact_rg(raw.as_bytes(), &|_| true);
        assert!(packed.len() < raw.len());
        assert_eq!(expand(&packed, Kind::Rg), raw.as_bytes());
        assert_eq!(compact_rg(raw.as_bytes(), &|_| false), raw.as_bytes());
    }

    #[test]
    fn rg_unknown_binary_context_and_newline_stay_raw() {
        let cases: [&[u8]; 6] = [
            b"file:1:content\n--\nfile:5:content\n",
            b"binary file matches\n",
            b"a\nb:1:c\n",
            b"file:1:c\r\n",
            b"a:2:tail",
            b"a:\xff\n",
        ];
        for raw in cases {
            assert_eq!(compact_rg(raw, &|_| true), raw);
        }
    }

    #[test]
    fn unicode_separators_are_content_not_record_boundaries() {
        let raw: String = (0..40)
            .map(|i| format!("very/long/directory/name/file.py:{i}:one\u{85}two\u{2028}three\n"))
            .collect();
        let packed = compact_rg(raw.as_bytes(), &|_| true);
        assert_ne!(packed, raw.as_bytes());
        assert_eq!(expand(&packed, Kind::Rg), raw.as_bytes());
    }

    fn golden(case: &str, file: &str) -> Vec<u8> {
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("src/cmds/git/testdata")
            .join(case)
            .join(file);
        std::fs::read(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()))
    }

    #[test]
    fn git_status_matches_legacy_bytes() {
        let native = golden("git-status-short", "native.stdout");
        let packed = compact_git(&native);
        assert_eq!(packed, golden("git-status-short", "legacy.stdout"));
        assert_eq!(expand(&packed, Kind::Git), native);
    }

    #[test]
    fn rg_matches_legacy_bytes() {
        let native = golden("rg-n", "native.stdout");
        let packed = compact_rg(&native, &|_| true);
        assert_eq!(packed, golden("rg-n", "legacy.stdout"));
        assert_eq!(expand(&packed, Kind::Rg), native);
    }
}
