#![cfg(unix)]

use std::process::Output;
use tempfile::TempDir;

mod common;

fn run(mode: &str, script: &str) -> Output {
    let temp = TempDir::new().unwrap();
    // Deliberately includes a formerly detected ecosystem in the display.
    let path = temp.path().join("cargo test fixture.sh");
    std::fs::write(&path, script).unwrap();
    common::rtk_command()
        .args([mode, "/bin/sh", path.to_str().unwrap()])
        .output()
        .unwrap()
}

#[test]
fn err_preserves_complete_multiline_and_unknown_diagnostics() {
    let raw = concat!(
        "Undefined symbols for architecture arm64:\n",
        "  \"CPP_LINK_MARKER()\", referenced from:\n",
        "      _main in main.o\n",
        "ld: symbol(s) not found for architecture arm64\n",
        "clang++: error: linker command failed with exit code 1\n",
        "MAKE_FAIL_MARKER\n",
        "make: *** [bad] Error 7\n",
        "Broken.java:3: error: incompatible types\n",
        "  int x = \"wrong\";\n",
        "          ^\n",
        "1 error\n",
    );
    let out = run(
        "err",
        &format!("cat >&2 <<'DIAGNOSTIC'\n{raw}DIAGNOSTIC\nexit 7\n"),
    );
    assert_eq!(out.status.code(), Some(7));
    assert_eq!(String::from_utf8(out.stderr).unwrap(), raw);
}

#[test]
fn err_preserves_success_payload_without_inventing_a_summary() {
    let out = run(
        "err",
        "printf 'MAKE_PASS_MARKER\\n'\nprintf 'warning without keyword\\n' >&2\n",
    );
    assert!(out.status.success());
    assert_eq!(out.stdout, b"MAKE_PASS_MARKER\n");
    assert_eq!(out.stderr, b"warning without keyword\n");
    let silent = run("err", "exit 0\n");
    assert!(silent.stdout.is_empty());
    assert!(silent.stderr.is_empty());
}

#[test]
fn unknown_test_report_keeps_the_head_middle_and_tail() {
    let raw = (0..100)
        .map(|i| format!("arbitrary evidence {i}\n"))
        .collect::<String>();
    let out = run("test", &format!("cat <<'REPORT'\n{raw}REPORT\nexit 3\n"));
    assert_eq!(out.status.code(), Some(3));
    assert!(String::from_utf8(out.stdout).unwrap().starts_with(&raw));
}

#[test]
fn generic_tests_preserve_separate_streams_on_success_and_failure() {
    for code in [0, 7] {
        let out = run(
            "test",
            &format!(
                "printf 'UNKNOWN_STDOUT_MARKER\\n'\nprintf 'UNKNOWN_STDERR_MARKER\\n' >&2\nexit {code}\n"
            ),
        );
        assert_eq!(out.status.code(), Some(code));
        assert_eq!(out.stdout, b"UNKNOWN_STDOUT_MARKER\n");
        assert_eq!(out.stderr, b"UNKNOWN_STDERR_MARKER\n");
    }
    let stderr_only = run("test", "printf 'only stderr\\n' >&2\nexit 7\n");
    assert_eq!(stderr_only.stdout, b"");
    assert_eq!(stderr_only.stderr, b"only stderr\n");
}

#[test]
fn tap_keeps_failure_records_counts_and_pass_names_while_compressing() {
    let mut raw = String::from("TAP version 13\n");
    let mut expected = raw.clone();
    for i in 1..=80 {
        raw.push_str(&format!(
            "# Subtest: preserves important case {i}\nok {i} - preserves important case {i}\n"
        ));
        expected.push_str(&format!("ok {i} - preserves important case {i}\n"));
    }
    let failure = concat!(
        "# Subtest: FAIL_NAME\nnot ok 81 - FAIL_NAME\n",
        "  ---\n  error: 'ASSERTION_MARKER'\n  expected: 2\n  actual: 1\n",
        "  stack: |-\n    TestContext.<anonymous> (fixture.js:9:3)\n  ...\n",
        "# unexpected diagnostic remains\n1..81\n# tests 81\n# pass 80\n# fail 1\n# skipped 0\n",
    );
    raw.push_str(failure);
    expected.push_str(failure);
    let out = run("test", &format!("cat <<'REPORT'\n{raw}REPORT\nexit 1\n"));
    assert_eq!(out.status.code(), Some(1));
    let shown = String::from_utf8(out.stdout).unwrap();
    assert!(shown.starts_with(&expected), "{shown}");
    // Includes any recovery hint that the real emission path adds.
    assert!(
        shown.len() < raw.len() * 3 / 4,
        "{} / {} bytes",
        shown.len(),
        raw.len()
    );
}
