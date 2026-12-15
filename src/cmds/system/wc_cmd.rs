//! Compact filter for `wc` — strips redundant paths and alignment padding.
//!
//! Compression examples:
//! - `wc file.py`     → `30L 96W 978B`
//! - `wc -l file.py`  → `30`
//! - `wc -w file.py`  → `96`
//! - `wc -c file.py`  → `978`
//! - `wc -l *.py`     → table with common path prefix stripped

use crate::core::runner::{self, RunOptions};
use crate::core::shell::display_args;
use crate::core::utils::{ChildArgExt, resolved_command};
use anyhow::Result;

pub fn run(args: &[String], verbose: u8) -> Result<i32> {
    let mut cmd = resolved_command("wc");
    cmd.child_args(args);

    if verbose > 0 {
        eprintln!("Running: wc {}", args.join(" "));
    }

    let mode = detect_mode(args);

    // No file operands → wc reads from stdin. Forward rtk's stdin to the child
    // so `cat file | rtk wc` counts the piped data instead of reporting zero.
    let reads_stdin = !args.iter().any(|a| !a.starts_with('-'));
    let opts = if reads_stdin {
        RunOptions::stdout_only().inherit_stdin()
    } else {
        RunOptions::stdout_only()
    };

    runner::run_filtered(
        cmd,
        "wc",
        &display_args(args),
        |stdout| filter_wc_output(stdout, &mode),
        opts,
    )
}

/// Which columns the user requested
#[derive(Debug, PartialEq)]
enum WcMode {
    /// Default: lines, words, bytes (3 columns)
    Full,
    /// Lines only (-l)
    Lines,
    /// Words only (-w)
    Words,
    /// Bytes only (-c)
    Bytes,
    /// Chars only (-m)
    Chars,
    /// Multiple flags combined — keep compact format
    Mixed,
}

fn detect_mode(args: &[String]) -> WcMode {
    let flags: Vec<&str> = args
        .iter()
        .filter(|a| a.starts_with('-'))
        .map(|s| s.as_str())
        .collect();

    if flags.is_empty() {
        return WcMode::Full;
    }

    // Collect all single-char flags (handles combined flags like -lw)
    let mut has_l = false;
    let mut has_w = false;
    let mut has_c = false;
    let mut has_m = false;
    let mut flag_count = 0;

    for flag in &flags {
        for ch in flag.chars().skip(1) {
            match ch {
                'l' => {
                    has_l = true;
                    flag_count += 1;
                }
                'w' => {
                    has_w = true;
                    flag_count += 1;
                }
                'c' => {
                    has_c = true;
                    flag_count += 1;
                }
                'm' => {
                    has_m = true;
                    flag_count += 1;
                }
                _ => {}
            }
        }
    }

    if flag_count == 0 {
        return WcMode::Full;
    }
    if flag_count > 1 {
        return WcMode::Mixed;
    }

    if has_l {
        WcMode::Lines
    } else if has_w {
        WcMode::Words
    } else if has_c {
        WcMode::Bytes
    } else if has_m {
        WcMode::Chars
    } else {
        WcMode::Full
    }
}

fn filter_wc_output(raw: &str, mode: &WcMode) -> String {
    if *mode == WcMode::Mixed {
        return raw.to_string();
    }
    let lines: Vec<&str> = raw.lines().collect();
    // Embedded newlines in names produce lines without count columns.
    if lines.iter().any(|line| parse_wc_line(line, mode).is_none()) {
        return raw.to_string();
    }

    if lines.is_empty() {
        return String::new();
    }

    // Single file (one output line, no "total")
    if lines.len() == 1 {
        return format_single_line(lines[0], mode);
    }

    // Multiple files — compact table
    format_multi_line(&lines, mode)
}

/// Parse the requested numeric columns and retain the entire filename suffix.
/// Mixed flags do not identify their column count here, so retain their raw
/// output rather than guess where a numeric-looking filename starts.
fn parse_wc_line<'a>(line: &'a str, mode: &WcMode) -> Option<(Vec<&'a str>, &'a str)> {
    let columns = match mode {
        WcMode::Full => 3,
        WcMode::Mixed => return None,
        _ => 1,
    };
    let mut rest = line;
    let mut numbers = Vec::new();
    for _ in 0..columns {
        rest = rest.trim_start_matches([' ', '\t']);
        let end = rest.find([' ', '\t']).unwrap_or(rest.len());
        let number = &rest[..end];
        number.parse::<u64>().ok()?;
        numbers.push(number);
        rest = &rest[end..];
    }
    // wc separates its final count and name by exactly one space. Further
    // spaces belong to the filename and must not be trimmed.
    let name = rest.strip_prefix(' ').unwrap_or(rest);
    Some((numbers, name))
}

fn format_counts(numbers: &[&str], mode: &WcMode) -> String {
    if *mode == WcMode::Full {
        format!("{}L {}W {}B", numbers[0], numbers[1], numbers[2])
    } else {
        numbers.join(" ")
    }
}

/// Format a single wc output line (one file or stdin)
fn format_single_line(line: &str, mode: &WcMode) -> String {
    match parse_wc_line(line, mode) {
        Some((numbers, _)) => format_counts(&numbers, mode),
        None => line.to_string(),
    }
}

/// Format multiple files as a compact table.
fn format_multi_line(lines: &[&str], mode: &WcMode) -> String {
    let Some(records): Option<Vec<_>> =
        lines.iter().map(|line| parse_wc_line(line, mode)).collect()
    else {
        return lines.join("\n");
    };
    let paths: Vec<_> = records
        .iter()
        .map(|(_, name)| *name)
        .filter(|name| *name != "total")
        .collect();
    let common_prefix = find_common_prefix(&paths);
    records
        .iter()
        .map(|(numbers, name)| {
            let counts = format_counts(numbers, mode);
            if *name == "total" {
                format!("Σ {counts}")
            } else {
                format!("{} {}", counts, strip_prefix(name, &common_prefix))
            }
        })
        .collect::<Vec<_>>()
        .join("\n")
}

/// Find common directory prefix among paths
fn find_common_prefix(paths: &[&str]) -> String {
    if paths.len() <= 1 {
        return String::new();
    }

    let first = paths[0];
    let prefix = if let Some(pos) = first.rfind('/') {
        &first[..=pos]
    } else {
        return String::new();
    };

    if paths.iter().all(|p| p.starts_with(prefix)) {
        return prefix.to_string();
    }

    // Try shorter prefixes by removing right-most segments
    let mut candidate = prefix.to_string();
    while !candidate.is_empty() {
        if paths.iter().all(|p| p.starts_with(&candidate)) {
            return candidate;
        }
        if let Some(pos) = candidate[..candidate.len() - 1].rfind('/') {
            candidate.truncate(pos + 1);
        } else {
            return String::new();
        }
    }
    String::new()
}

/// Strip common prefix from a path
fn strip_prefix<'a>(path: &'a str, prefix: &str) -> &'a str {
    if prefix.is_empty() {
        return path;
    }
    path.strip_prefix(prefix).unwrap_or(path)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_numeric_and_leading_space_names() {
        assert_eq!(
            filter_wc_output(
                "  2  123 name.txt\n  3 normal.txt\n  5 total\n",
                &WcMode::Lines
            ),
            "2  123 name.txt\n3 normal.txt\nΣ 5"
        );
    }

    #[test]
    fn test_unparseable_name_continuation_keeps_raw() {
        let raw = " 2 line\nbreak.txt\n 3 normal.txt\n 5 total\n";
        assert_eq!(filter_wc_output(raw, &WcMode::Lines), raw);
    }

    #[test]
    fn test_spaced_names_preserved() {
        assert_eq!(
            filter_wc_output(
                "  2 src/untracked file.txt\n  3 src/another name.txt\n  5 total\n",
                &WcMode::Lines
            ),
            "2 untracked file.txt\n3 another name.txt\nΣ 5"
        );
        assert_eq!(
            filter_wc_output(
                " 2 3 4 src/a file.txt\n 5 6 7 src/b file.txt\n 7 9 11 total\n",
                &WcMode::Full
            ),
            "2L 3W 4B a file.txt\n5L 6W 7B b file.txt\nΣ 7L 9W 11B"
        );
    }

    #[test]
    fn test_single_file_full() {
        let raw = "      30      96     978 scripts/find_duplicate_attrs.py\n";
        let result = filter_wc_output(raw, &WcMode::Full);
        assert_eq!(result, "30L 96W 978B");
    }

    #[test]
    fn test_single_file_lines_only() {
        let raw = "      30 scripts/find_duplicate_attrs.py\n";
        let result = filter_wc_output(raw, &WcMode::Lines);
        assert_eq!(result, "30");
    }

    #[test]
    fn test_single_file_words_only() {
        let raw = "      96 scripts/find_duplicate_attrs.py\n";
        let result = filter_wc_output(raw, &WcMode::Words);
        assert_eq!(result, "96");
    }

    #[test]
    fn test_stdin_full() {
        let raw = "      30      96     978\n";
        let result = filter_wc_output(raw, &WcMode::Full);
        assert_eq!(result, "30L 96W 978B");
    }

    #[test]
    fn test_stdin_lines() {
        let raw = "      30\n";
        let result = filter_wc_output(raw, &WcMode::Lines);
        assert_eq!(result, "30");
    }

    #[test]
    fn test_multi_file_lines() {
        let raw = "      30 src/main.rs\n      50 src/lib.rs\n      80 total\n";
        let result = filter_wc_output(raw, &WcMode::Lines);
        assert_eq!(result, "30 main.rs\n50 lib.rs\nΣ 80");
    }

    #[test]
    fn test_multi_file_full() {
        let raw = "      30      96     978 src/main.rs\n      50     120    1500 src/lib.rs\n      80     216    2478 total\n";
        let result = filter_wc_output(raw, &WcMode::Full);
        assert_eq!(
            result,
            "30L 96W 978B main.rs\n50L 120W 1500B lib.rs\nΣ 80L 216W 2478B"
        );
    }

    #[test]
    fn test_detect_mode_full() {
        let args: Vec<String> = vec!["file.py".into()];
        assert_eq!(detect_mode(&args), WcMode::Full);
    }

    #[test]
    fn test_detect_mode_lines() {
        let args: Vec<String> = vec!["-l".into(), "file.py".into()];
        assert_eq!(detect_mode(&args), WcMode::Lines);
    }

    #[test]
    fn test_detect_mode_mixed() {
        let args: Vec<String> = vec!["-lw".into(), "file.py".into()];
        assert_eq!(detect_mode(&args), WcMode::Mixed);
    }

    #[test]
    fn test_detect_mode_separate_flags() {
        let args: Vec<String> = vec!["-l".into(), "-w".into(), "file.py".into()];
        assert_eq!(detect_mode(&args), WcMode::Mixed);
    }

    #[test]
    fn test_common_prefix() {
        let paths = vec!["src/main.rs", "src/lib.rs", "src/utils.rs"];
        assert_eq!(find_common_prefix(&paths), "src/");
    }

    #[test]
    fn test_no_common_prefix() {
        let paths = vec!["main.rs", "lib.rs"];
        assert_eq!(find_common_prefix(&paths), "");
    }

    #[test]
    fn test_deep_common_prefix() {
        let paths = vec!["src/cmd/wc.rs", "src/cmd/ls.rs"];
        assert_eq!(find_common_prefix(&paths), "src/cmd/");
    }

    #[test]
    fn test_empty() {
        let raw = "";
        let result = filter_wc_output(raw, &WcMode::Full);
        assert_eq!(result, "");
    }
}
