//! rtk-plus: run a command once and re-emit both streams through an exact codec.
//!
//! The command runs with stdin inherited; stdout and stderr are captured as raw
//! bytes, handed to the caller's encoders and written back to the stream they
//! came from (stdout first). The exit code is the command's own: a program that
//! cannot be started reports 127/126 like a POSIX shell, a child killed by a
//! signal `128 + signal`. SIGINT/SIGTERM are relayed to the child, and when one
//! arrived rtk dies by it after the output is flushed.

use anyhow::{Context, Result};
use std::io::Write;
use std::process::{Command, Stdio};

use super::compact;
use crate::core::stream::{die_by_relayed_signal, exec_capture_bytes_with_relay};
use crate::core::tracking::TimedExecution;

/// Run `cmd` once. Each encoder receives its stream and the exit code, so a
/// family can leave failed runs untouched. `label` names the call in tracking.
pub fn run_encoded<O, E>(
    cmd: Command,
    label: &str,
    encode_stdout: O,
    encode_stderr: E,
) -> Result<i32>
where
    O: FnOnce(&[u8], i32) -> Vec<u8>,
    E: FnOnce(&[u8], i32) -> Vec<u8>,
{
    run_captured(cmd, label, |stdout, stderr, code| {
        (encode_stdout(stdout, code), encode_stderr(stderr, code))
    })
}

/// Run `cmd` once and hand both captured streams with the exit code to
/// `encode`, which returns what is written to stdout and stderr. For callers
/// that decide on the route only after the run.
pub fn run_captured<F>(mut cmd: Command, label: &str, encode: F) -> Result<i32>
where
    F: FnOnce(&[u8], &[u8], i32) -> (Vec<u8>, Vec<u8>),
{
    let timer = TimedExecution::start();
    let program = cmd.get_program().to_string_lossy().into_owned();
    cmd.stdin(Stdio::inherit());
    let captured = match exec_capture_bytes_with_relay(&mut cmd) {
        Ok(captured) => captured,
        Err(error) => {
            let Some(io) = error.downcast_ref::<std::io::Error>() else {
                return Err(error);
            };
            eprintln!("{program}: {io}");
            return Ok(match io.kind() {
                std::io::ErrorKind::NotFound => 127,
                _ => 126,
            });
        }
    };
    let code = captured.exit_code;
    let (stdout, stderr) = encode(&captured.stdout, &captured.stderr, code);

    let mut out = std::io::stdout().lock();
    out.write_all(&stdout)
        .and_then(|()| out.flush())
        .context("Failed to write stdout")?;
    let mut err = std::io::stderr().lock();
    err.write_all(&stderr)
        .and_then(|()| err.flush())
        .context("Failed to write stderr")?;

    let shown = [stdout.as_slice(), stderr.as_slice()].concat();
    timer.track_bytes(
        label,
        &format!("rtk {label}"),
        captured.stdout.len() + captured.stderr.len(),
        &String::from_utf8_lossy(&shown),
    );
    die_by_relayed_signal();
    Ok(code)
}

/// Run `cmd` once and encode both streams with [`compact`] for `kind`.
pub fn run_exact<F>(cmd: Command, label: &str, kind: &str, split: F) -> Result<i32>
where
    F: Fn(&str) -> Option<usize>,
{
    run_encoded(
        cmd,
        label,
        |raw, _| compact(raw, kind, &split),
        |raw, _| compact(raw, kind, &split),
    )
}

#[cfg(all(test, unix))]
mod tests {
    use super::*;

    #[test]
    fn missing_program_reports_127() {
        let cmd = Command::new("rtk-plus-no-such-program-xyz");
        let code = run_encoded(cmd, "x", |o, _| o.to_vec(), |e, _| e.to_vec()).unwrap();
        assert_eq!(code, 127);
    }

    #[test]
    fn exit_code_and_streams_reach_encoders() {
        let mut cmd = Command::new("sh");
        cmd.args(["-c", "printf out; printf err >&2; exit 7"]);
        let seen = std::cell::RefCell::new(Vec::new());
        let code = run_encoded(
            cmd,
            "sh",
            |o, c| {
                seen.borrow_mut().push((o.to_vec(), c));
                Vec::new()
            },
            |e, c| {
                seen.borrow_mut().push((e.to_vec(), c));
                Vec::new()
            },
        )
        .unwrap();
        assert_eq!(code, 7);
        assert_eq!(
            seen.into_inner(),
            vec![(b"out".to_vec(), 7), (b"err".to_vec(), 7)]
        );
    }
}
