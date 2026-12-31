use crate::engine::CommandResult;
use std::io::Read;
use std::process::{Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

pub fn run_argv(program: &str, args: &[&str], timeout: Duration) -> CommandResult {
    run_argv_env(program, args, timeout, None)
}

pub fn run_argv_env(
    program: &str,
    args: &[&str],
    timeout: Duration,
    extra_env: Option<&[(&str, &str)]>,
) -> CommandResult {
    let mut cmd = Command::new(program);
    cmd.args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    if let Some(pairs) = extra_env {
        for (k, v) in pairs {
            cmd.env(k, v);
        }
    }
    let mut child = match cmd.spawn() {
        Ok(child) => child,
        Err(err) => {
            return CommandResult::fail(1, "", &err.to_string(), Some(err.kind().to_string()));
        }
    };
    let mut stdout = child.stdout.take();
    let mut stderr = child.stderr.take();
    let out_thread = thread::spawn(move || {
        let mut buf = Vec::new();
        if let Some(ref mut handle) = stdout {
            let _ = handle.read_to_end(&mut buf);
        }
        buf
    });
    let err_thread = thread::spawn(move || {
        let mut buf = Vec::new();
        if let Some(ref mut handle) = stderr {
            let _ = handle.read_to_end(&mut buf);
        }
        buf
    });
    let start = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(status)) => {
                let stdout =
                    String::from_utf8_lossy(&out_thread.join().unwrap_or_default()).into_owned();
                let stderr =
                    String::from_utf8_lossy(&err_thread.join().unwrap_or_default()).into_owned();
                return CommandResult {
                    tweak_id: String::new(),
                    op: String::new(),
                    exit_code: status.code().unwrap_or(1),
                    stdout,
                    stderr,
                    exception_type: None,
                    dry_run: false,
                    status: None,
                };
            }
            Ok(None) => {
                if start.elapsed() >= timeout {
                    let _ = child.kill();
                    let _ = child.wait();
                    let stdout = String::from_utf8_lossy(&out_thread.join().unwrap_or_default())
                        .into_owned();
                    let stderr = String::from_utf8_lossy(&err_thread.join().unwrap_or_default())
                        .into_owned();
                    return CommandResult {
                        tweak_id: String::new(),
                        op: String::new(),
                        exit_code: 124,
                        stdout,
                        stderr: if stderr.is_empty() {
                            format!("timeout after {}s", timeout.as_secs())
                        } else {
                            stderr
                        },
                        exception_type: Some("Timeout".into()),
                        dry_run: false,
                        status: None,
                    };
                }
                thread::sleep(Duration::from_millis(20));
            }
            Err(err) => {
                return CommandResult::fail(1, "", &err.to_string(), Some("WaitError".into()));
            }
        }
    }
}

pub fn run_shell(command: &str, timeout: Duration) -> CommandResult {
    if cfg!(windows) {
        let cmd = windows_system32("cmd.exe");
        run_argv(&cmd, &["/C", command], timeout)
    } else {
        run_argv("/bin/bash", &["-c", command], timeout)
    }
}

pub fn windows_system32(name: &str) -> String {
    let root = std::env::var("SystemRoot").unwrap_or_else(|_| "C:\\Windows".into());
    format!("{root}\\System32\\{name}")
}
