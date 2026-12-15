//! rtk-plus: exact, reversible prefix dictionaries for plain-text tool output.
//!
//! Repeated line prefixes (file paths, test-suite paths) are replaced by a short
//! reference to a dictionary printed once at the top. Nothing is elided: every
//! record keeps its order and full suffix, and [`expand`] restores the original
//! bytes exactly. Output that does not fit the contract (binary, CR, NUL, ANSI,
//! no trailing newline, literal `@N:` lines) or would not shrink enough is
//! returned unchanged.
//!
//! Format (`kind` names the tool family):
//!
//! ```text
//! RTK-PREFIX-v1 <kind> (expand @N: at line start; other lines unchanged)
//! @0="src/very/long/path/"
//! @0:file.rs:12:5: error: ...
//! unrelated line kept verbatim
//! ```

use std::collections::HashMap;

pub mod run;

/// Marks native output that itself starts like a dictionary; one layer is quoted.
pub const LITERAL: &[u8] = b"@raw: literal bytes follow\n";
/// Leading bytes of every encoding produced by rtk-plus.
pub const MAGIC: [&[u8]; 2] = [b"RTK-PREFIX-v1 ", b"RTK-CTEST-v1"];

/// Encode only when it saves at least this share of the bytes …
const MAX_RATIO: f64 = 0.8;
/// … and at least this many bytes, so tiny outputs never carry a dictionary.
const MIN_SAVING: usize = 40;

pub fn header(kind: &str) -> String {
    format!("RTK-PREFIX-v1 {kind} (expand @N: at line start; other lines unchanged)\n")
}

pub fn starts_with_magic(raw: &[u8]) -> bool {
    MAGIC.iter().any(|magic| raw.starts_with(magic))
}

/// Native output that already looks like an encoding is quoted, so a decoder
/// never mistakes it for one. Returns `None` when no quoting is needed.
pub fn protect(raw: &[u8], kind: &str) -> Option<Vec<u8>> {
    if !starts_with_magic(raw) {
        return None;
    }
    let mut out = header(kind).into_bytes();
    out.extend_from_slice(LITERAL);
    out.extend_from_slice(raw);
    Some(out)
}

/// The lines of `raw` when it fits the text contract: UTF-8, newline-terminated,
/// and free of CR, NUL and ESC.
pub fn text_lines(raw: &[u8]) -> Option<Vec<&str>> {
    let text = std::str::from_utf8(raw).ok()?;
    if !text.ends_with('\n') || text.contains(['\r', '\0', '\x1b']) {
        return None;
    }
    let mut lines: Vec<&str> = text.split('\n').collect();
    lines.pop();
    Some(lines)
}

/// Whether an encoding of `packed` bytes is worth replacing `raw_len` bytes.
pub fn worth_it(packed: usize, raw_len: usize) -> bool {
    (packed as f64) < (raw_len as f64) * MAX_RATIO && raw_len - packed >= MIN_SAVING
}

fn is_reference_line(line: &str) -> bool {
    // `^@\d+[:=]`
    let Some(rest) = line.strip_prefix('@') else {
        return false;
    };
    let digits = rest.bytes().take_while(u8::is_ascii_digit).count();
    digits > 0 && matches!(rest.as_bytes().get(digits), Some(b':' | b'='))
}

/// Split a reference record `@N:suffix` into (`@N`, suffix).
fn reference(line: &str) -> Option<(&str, &str)> {
    let rest = line.strip_prefix('@')?;
    let digits = rest.bytes().take_while(u8::is_ascii_digit).count();
    if digits == 0 || rest.as_bytes().get(digits) != Some(&b':') {
        return None;
    }
    Some((&line[..digits + 1], &rest[digits + 1..]))
}

/// Encode `raw` for `kind`. `split` returns the byte length of the shareable
/// prefix of a record line, or `None` for lines that are copied verbatim.
pub fn compact<F>(raw: &[u8], kind: &str, split: F) -> Vec<u8>
where
    F: Fn(&str) -> Option<usize>,
{
    if let Some(protected) = protect(raw, kind) {
        return protected;
    }
    let Some(lines) = text_lines(raw) else {
        return raw.to_vec();
    };
    if lines.iter().any(|line| is_reference_line(line)) {
        return raw.to_vec();
    }
    let records: Vec<Option<usize>> = lines
        .iter()
        .map(|line| split(line).filter(|&at| at <= line.len() && line.is_char_boundary(at)))
        .collect();

    // Prefixes seen more than once, numbered in order of first appearance.
    let mut counts: HashMap<&str, usize> = HashMap::new();
    let mut order: Vec<&str> = Vec::new();
    for (line, record) in lines.iter().zip(&records) {
        if let Some(at) = record {
            let prefix = &line[..*at];
            let count = counts.entry(prefix).or_insert(0);
            if *count == 0 {
                order.push(prefix);
            }
            *count += 1;
        }
    }
    let shared: Vec<&str> = order.into_iter().filter(|p| counts[p] > 1).collect();
    if shared.is_empty() {
        return raw.to_vec();
    }
    let ids: HashMap<&str, usize> = shared.iter().enumerate().map(|(i, p)| (*p, i)).collect();

    let mut out = header(kind);
    for (i, prefix) in shared.iter().enumerate() {
        out.push_str(&format!("@{i}={}\n", json_string(prefix)));
    }
    for (line, record) in lines.iter().zip(&records) {
        match record.and_then(|at| ids.get(&line[..at]).map(|id| (at, id))) {
            Some((at, id)) => out.push_str(&format!("@{id}:{}\n", &line[at..])),
            None => {
                out.push_str(line);
                out.push('\n');
            }
        }
    }
    let packed = out.into_bytes();
    if !worth_it(packed.len(), raw.len()) || expand(&packed, kind) != raw {
        return raw.to_vec();
    }
    packed
}

/// Restore the bytes an encoding of `kind` stands for. Anything that is not a
/// well-formed encoding of that kind is returned unchanged.
pub fn expand(raw: &[u8], kind: &str) -> Vec<u8> {
    let head = header(kind);
    let Some(body) = raw.strip_prefix(head.as_bytes()) else {
        return raw.to_vec();
    };
    if let Some(literal) = body.strip_prefix(LITERAL) {
        return if starts_with_magic(literal) {
            literal.to_vec()
        } else {
            raw.to_vec()
        };
    }
    expand_body(body).unwrap_or_else(|| raw.to_vec())
}

fn expand_body(body: &[u8]) -> Option<Vec<u8>> {
    let lines = text_lines(body)?;
    let mut prefixes: Vec<String> = Vec::new();
    let mut index = 0;
    while index < lines.len() {
        let line = lines[index];
        let Some(rest) = line.strip_prefix('@') else {
            break;
        };
        let digits = rest.bytes().take_while(u8::is_ascii_digit).count();
        if digits == 0 || rest.as_bytes().get(digits) != Some(&b'=') {
            break;
        }
        if rest[..digits] != prefixes.len().to_string() {
            return None;
        }
        let value: String = serde_json::from_str(&rest[digits + 1..]).ok()?;
        prefixes.push(value);
        index += 1;
    }
    if prefixes.is_empty() || index == lines.len() {
        return None;
    }
    let mut referenced = vec![false; prefixes.len()];
    let mut out = String::new();
    for line in &lines[index..] {
        if let Some((key, suffix)) = reference(line) {
            let id: usize = key[1..].parse().ok()?;
            out.push_str(prefixes.get(id)?);
            out.push_str(suffix);
            referenced[id] = true;
        } else if is_reference_line(line) || line.starts_with("@raw=") {
            return None;
        } else {
            out.push_str(line);
        }
        out.push('\n');
    }
    referenced.iter().all(|&r| r).then(|| out.into_bytes())
}

/// JSON string literal, escaped like Python's `json.dumps(..., ensure_ascii=False)`.
pub fn json_string(value: &str) -> String {
    serde_json::to_string(value).unwrap_or_else(|_| format!("{value:?}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn path_split(line: &str) -> Option<usize> {
        line.find(".rs:").map(|at| at + 4)
    }

    fn sample(n: usize) -> Vec<u8> {
        let mut raw = String::from("   Compiling fixture v0.1.0\n");
        for i in 0..n {
            raw.push_str(&format!(
                "src/a/very/long/module/path/file.rs:{i}: warning: unused variable `x{i}`\n"
            ));
        }
        raw.into_bytes()
    }

    #[test]
    fn roundtrip_is_exact_and_smaller() {
        let raw = sample(30);
        let packed = compact(&raw, "rust", path_split);
        assert!(packed.starts_with(header("rust").as_bytes()));
        assert!(packed.len() < raw.len());
        assert_eq!(expand(&packed, "rust"), raw);
    }

    #[test]
    fn small_or_unprofitable_output_stays_raw() {
        let raw = sample(1);
        assert_eq!(compact(&raw, "rust", path_split), raw);
    }

    #[test]
    fn contract_violations_stay_raw() {
        let mut no_newline = sample(30);
        no_newline.pop();
        assert_eq!(compact(&no_newline, "rust", path_split), no_newline);
        let mut ansi = sample(30);
        ansi.extend_from_slice(b"\x1b[31mred\x1b[0m\n");
        assert_eq!(compact(&ansi, "rust", path_split), ansi);
        let mut literal = sample(30);
        literal.extend_from_slice(b"@0:looks like a reference\n");
        assert_eq!(compact(&literal, "rust", path_split), literal);
    }

    #[test]
    fn native_output_that_looks_encoded_is_quoted_once() {
        let raw = compact(&sample(30), "rust", path_split);
        let quoted = compact(&raw, "rust", path_split);
        assert!(quoted.starts_with(header("rust").as_bytes()));
        assert_eq!(expand(&quoted, "rust"), raw);
    }

    #[test]
    fn foreign_or_malformed_encodings_are_left_alone() {
        let packed = compact(&sample(30), "rust", path_split);
        assert_eq!(expand(&packed, "go"), packed);
        let tampered = String::from_utf8(packed.clone())
            .unwrap()
            .replace("@0:", "@7:")
            .into_bytes();
        assert_eq!(expand(&tampered, "rust"), tampered);
    }

    #[test]
    fn json_matches_python_escaping() {
        assert_eq!(json_string("a\"b\\c\td"), r#""a\"b\\c\td""#);
        assert_eq!(json_string("ä/ü"), "\"ä/ü\"");
        assert_eq!(json_string("\u{1}"), r#""\u0001""#);
    }
}

/// Python parity tests: `compact(raw, kind, split)` must equal `python compact(raw, kind, pattern)`
/// byte-for-byte.  Golden outputs were generated with `python3 -I gen_golden.py` using
/// `prefix_output.py` from `plus/legacy/scripts/`.  The two split rules ported here are:
///
///   - `first_colon_split` ↔ Python `r"(.+?:)(.*)"` (generic path prefix)
///   - `rust_compiler_split` ↔ Python `re.compile(r"((?:\s*(?:-->|:::) )?[^\n]+?\.rs:)(\d+(?::\d+)?(?:[: ].*|))")`
///
/// The Go pattern uses a lookahead that the `regex` crate cannot express, so it is not
/// tested here; it will appear when the go-filter lands.
#[cfg(test)]
mod parity_tests {
    use super::*;

    // ── split functions ──────────────────────────────────────────────────────

    /// Splits on the first `:` that follows at least one character.
    /// Equivalent to Python `re.fullmatch(r"(.+?:)(.*)", line)`:
    /// group 1 is `line[..pos+1]`, group 2 is `line[pos+1..]`.
    fn first_colon_split(line: &str) -> Option<usize> {
        let pos = line.find(':')?;
        (pos > 0).then_some(pos + 1)
    }

    /// Splits Rust compiler output lines that contain a `.rs:` position marker,
    /// optionally preceded by `  --> ` or `   ::: ` (the arrows rustc prints for
    /// multi-span diagnostics).
    ///
    /// Equivalent to Python `re.fullmatch(
    ///   r"((?:\s*(?:-->|:::) )?[^\n]+?\.rs:)(\d+(?::\d+)?(?:[: ].*|))", line)`.
    fn rust_compiler_split(line: &str) -> Option<usize> {
        // Determine where the file path starts (past any optional arrow prefix).
        let start = {
            let trimmed = line.trim_start();
            let ws = line.len() - trimmed.len();
            if let Some(after_marker) = trimmed
                .strip_prefix("-->")
                .or_else(|| trimmed.strip_prefix(":::"))
            {
                after_marker
                    .strip_prefix(' ')
                    .map(|r| line.len() - r.len())
                    .unwrap_or(0)
            } else {
                let _ = ws; // unused when there is no marker
                0
            }
        };
        // Find the first ".rs:" from `start`.
        let pos = line[start..].find(".rs:")?;
        let after_colon = start + pos + 4; // byte position just past ".rs:"
        // Verify suffix matches: \d+(?::\d+)?(?:[: ].*|)
        let suffix = &line[after_colon..];
        let dig = suffix.bytes().take_while(|b| b.is_ascii_digit()).count();
        if dig == 0 {
            return None;
        }
        let rest = &suffix[dig..];
        // Consume optional :col digits.
        let rest = match rest.strip_prefix(':') {
            Some(after_c) => {
                let dig2 = after_c.bytes().take_while(|b| b.is_ascii_digit()).count();
                if dig2 == 0 {
                    rest // bare ':' is not a column; leave rest as-is
                } else {
                    &after_c[dig2..]
                }
            }
            None => rest,
        };
        // Remaining must be empty or begin with ':' or ' '.
        (rest.is_empty() || rest.starts_with(':') || rest.starts_with(' ')).then_some(after_colon)
    }

    // ── helpers ──────────────────────────────────────────────────────────────

    fn assert_parity<F>(name: &str, raw: &[u8], kind: &str, split: F, want: &[u8])
    where
        F: Fn(&str) -> Option<usize>,
    {
        let got = compact(raw, kind, &split);
        assert_eq!(
            got, want,
            "parity/{name}: Rust output does not match Python golden"
        );
        // The golden itself must round-trip back to raw.
        assert_eq!(
            expand(want, kind),
            raw,
            "parity/{name}: Python golden does not round-trip"
        );
        // And so must Rust's output.
        assert_eq!(
            expand(&got, kind),
            raw,
            "parity/{name}: Rust output does not round-trip"
        );
    }

    fn assert_stays_raw<F>(name: &str, raw: &[u8], kind: &str, split: F)
    where
        F: Fn(&str) -> Option<usize>,
    {
        let got = compact(raw, kind, &split);
        assert_eq!(got, raw, "parity/{name}: expected raw pass-through");
    }

    // ── fixtures ─────────────────────────────────────────────────────────────

    /// gcc/clang diagnostics with a long shared path: should compress.
    #[test]
    fn parity_gcc_many() {
        assert_parity(
            "gcc_many",
            include_bytes!("testdata/gcc_many_raw.bin"),
            "cpp",
            first_colon_split,
            include_bytes!("testdata/gcc_many_packed.bin"),
        );
    }

    /// Only two lines sharing the same prefix: too small to be worth encoding.
    #[test]
    fn parity_too_small() {
        assert_stays_raw(
            "too_small",
            include_bytes!("testdata/too_small_raw.bin"),
            "cpp",
            first_colon_split,
        );
    }

    /// Input already starts with the RTK-PREFIX-v1 magic: must be protected with @raw.
    #[test]
    fn parity_magic_protect() {
        assert_parity(
            "magic_protect",
            include_bytes!("testdata/magic_protect_raw.bin"),
            "cpp",
            first_colon_split,
            include_bytes!("testdata/magic_protect_packed.bin"),
        );
    }

    /// Input starts with the RTK-CTEST-v1 magic: also protected.
    #[test]
    fn parity_ctest_magic() {
        assert_parity(
            "ctest_magic",
            include_bytes!("testdata/ctest_magic_raw.bin"),
            "cpp",
            first_colon_split,
            include_bytes!("testdata/ctest_magic_packed.bin"),
        );
    }

    /// Non-UTF-8 bytes: must pass through unchanged.
    #[test]
    fn parity_non_utf8() {
        assert_stays_raw(
            "non_utf8",
            include_bytes!("testdata/non_utf8_raw.bin"),
            "cpp",
            first_colon_split,
        );
    }

    /// Input already contains `@N:` reference lines: must pass through unchanged.
    #[test]
    fn parity_ref_lines() {
        assert_stays_raw(
            "ref_lines",
            include_bytes!("testdata/ref_lines_raw.bin"),
            "cpp",
            first_colon_split,
        );
    }

    /// Non-ASCII (Japanese) characters in a path: JSON must escape like Python.
    #[test]
    fn parity_unicode_path() {
        assert_parity(
            "unicode_path",
            include_bytes!("testdata/unicode_path_raw.bin"),
            "cpp",
            first_colon_split,
            include_bytes!("testdata/unicode_path_packed.bin"),
        );
    }

    /// Double-quotes and backslashes in a path: JSON escaping must match Python exactly.
    #[test]
    fn parity_quotes_backslash() {
        assert_parity(
            "quotes_backslash",
            include_bytes!("testdata/quotes_backslash_raw.bin"),
            "cpp",
            first_colon_split,
            include_bytes!("testdata/quotes_backslash_packed.bin"),
        );
    }

    /// No trailing newline: contract violation, must pass through unchanged.
    #[test]
    fn parity_no_trailing_nl() {
        assert_stays_raw(
            "no_trailing_nl",
            include_bytes!("testdata/no_trailing_nl_raw.bin"),
            "cpp",
            first_colon_split,
        );
    }

    /// All lines have unique prefixes: no sharing possible, must pass through unchanged.
    #[test]
    fn parity_all_unique() {
        assert_stays_raw(
            "all_unique",
            include_bytes!("testdata/all_unique_raw.bin"),
            "cpp",
            first_colon_split,
        );
    }

    /// Mixed lines (some compressible, some verbatim): only shared prefixes go in the dict.
    #[test]
    fn parity_mixed_lines() {
        assert_parity(
            "mixed_lines",
            include_bytes!("testdata/mixed_lines_raw.bin"),
            "cpp",
            first_colon_split,
            include_bytes!("testdata/mixed_lines_packed.bin"),
        );
    }

    /// Rust compiler output with `  --> file.rs:line:col` arrows and `   | ` fence lines.
    /// Uses the more specific `rust_compiler_split`.
    #[test]
    fn parity_rust_arrows() {
        assert_parity(
            "rust_arrows",
            include_bytes!("testdata/rust_arrows_raw.bin"),
            "rust",
            rust_compiler_split,
            include_bytes!("testdata/rust_arrows_packed.bin"),
        );
    }

    /// Empty input: must pass through unchanged.
    #[test]
    fn parity_empty() {
        assert_stays_raw("empty", b"", "cpp", first_colon_split);
    }

    /// Tab characters in line body: not a contract violation, should compress.
    #[test]
    fn parity_tab_in_line() {
        assert_parity(
            "tab_in_line",
            include_bytes!("testdata/tab_in_line_raw.bin"),
            "cpp",
            first_colon_split,
            include_bytes!("testdata/tab_in_line_packed.bin"),
        );
    }
}
