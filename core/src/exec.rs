use crate::engine::CommandResult;
use std::io::Read;
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::thread;
use std::time::{Duration, Instant};

static PRIVILEGED_EXEC: AtomicBool = AtomicBool::new(false);

pub fn set_privileged_exec(value: bool) {
    PRIVILEGED_EXEC.store(value, Ordering::SeqCst);
}

const OUTPUT_LIMIT: u64 = 4 * 1024 * 1024;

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
    if PRIVILEGED_EXEC.load(Ordering::SeqCst) {
        sanitize_privileged_env(&mut cmd);
    }
    if let Some(pairs) = extra_env {
        for (k, v) in pairs {
            cmd.env(k, v);
        }
    }
    configure_process_group(&mut cmd);
    let mut child = match cmd.spawn() {
        Ok(child) => child,
        Err(err) => {
            return CommandResult::fail(1, "", &err.to_string(), Some(err.kind().to_string()));
        }
    };
    let mut stdout = child.stdout.take();
    let mut stderr = child.stderr.take();
    let out_thread = thread::spawn(move || read_limited(&mut stdout));
    let err_thread = thread::spawn(move || read_limited(&mut stderr));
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
                    kill_tree(&mut child);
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

fn read_limited(handle: &mut Option<impl Read>) -> Vec<u8> {
    let mut buf = Vec::new();
    if let Some(reader) = handle {
        let _ = reader.take(OUTPUT_LIMIT).read_to_end(&mut buf);
    }
    buf
}

fn sanitize_privileged_env(cmd: &mut Command) {
    cmd.env_clear();
    if cfg!(windows) {
        let root = std::env::var("SystemRoot").unwrap_or_else(|_| "C:\\Windows".into());
        cmd.env("SystemRoot", &root);
        cmd.env("WINDIR", &root);
        cmd.env(
            "ProgramData",
            std::env::var("ProgramData").unwrap_or_else(|_| "C:\\ProgramData".into()),
        );
        cmd.env(
            "PATH",
            format!("{root}\\System32;{root}\\System32\\WindowsPowerShell\\v1.0;{root}"),
        );
        cmd.env(
            "PATHEXT",
            std::env::var("PATHEXT").unwrap_or_else(|_| ".COM;.EXE;.BAT;.CMD".into()),
        );
    } else {
        cmd.env("PATH", "/usr/sbin:/usr/bin:/sbin:/bin");
        cmd.env("LANG", "C");
        cmd.env("LC_ALL", "C");
        if let Ok(home) = std::env::var("HOME") {
            cmd.env("HOME", home);
        }
    }
}

fn configure_process_group(cmd: &mut Command) {
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        cmd.process_group(0);
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NEW_PROCESS_GROUP: u32 = 0x00000200;
        cmd.creation_flags(CREATE_NEW_PROCESS_GROUP);
    }
}

fn kill_tree(child: &mut std::process::Child) {
    #[cfg(unix)]
    {
        let pid = child.id() as i32;
        libc_kill(-pid, 9);
    }
    #[cfg(windows)]
    {
        let pid = child.id().to_string();
        let _ = Command::new(windows_system32("taskkill.exe"))
            .args(["/T", "/F", "/PID", &pid])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status();
    }
    let _ = child.kill();
}

#[cfg(unix)]
fn libc_kill(pid: i32, sig: i32) -> i32 {
    extern "C" {
        fn kill(pid: i32, sig: i32) -> i32;
    }
    unsafe { kill(pid, sig) }
}

#[cfg(windows)]
fn run_cmd_c(program: &str, command: &str, timeout: Duration) -> CommandResult {
    use std::os::windows::process::CommandExt;
    // cmd.exe does not understand the `\"` escaping that Command::args applies.
    // raw_arg keeps the catalog command's own quotes intact.
    let mut cmd = Command::new(program);
    cmd.raw_arg(format!("/D /S /C \"{command}\""));
    run_prepared(cmd, timeout)
}

#[cfg(not(windows))]
fn run_cmd_c(_program: &str, _command: &str, _timeout: Duration) -> CommandResult {
    CommandResult::fail(1, "", "cmd.exe is only available on Windows", None)
}

#[cfg(windows)]
fn run_prepared(mut cmd: Command, timeout: Duration) -> CommandResult {
    cmd.stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    if PRIVILEGED_EXEC.load(Ordering::SeqCst) {
        sanitize_privileged_env(&mut cmd);
    }
    configure_process_group(&mut cmd);
    let mut child = match cmd.spawn() {
        Ok(child) => child,
        Err(err) => {
            return CommandResult::fail(1, "", &err.to_string(), Some(err.kind().to_string()));
        }
    };
    let mut stdout = child.stdout.take();
    let mut stderr = child.stderr.take();
    let out_thread = thread::spawn(move || read_limited(&mut stdout));
    let err_thread = thread::spawn(move || read_limited(&mut stderr));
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
                    kill_tree(&mut child);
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
                        stderr,
                        exception_type: Some("timeout".into()),
                        dry_run: false,
                        status: None,
                    };
                }
                thread::sleep(Duration::from_millis(20));
            }
            Err(err) => {
                return CommandResult::fail(1, "", &err.to_string(), Some(err.kind().to_string()));
            }
        }
    }
}

pub fn run_shell(command: &str, timeout: Duration) -> CommandResult {
    if cfg!(windows) {
        let cmd = windows_system32("cmd.exe");
        run_cmd_c(&cmd, command, timeout)
    } else {
        run_argv("/bin/bash", &["-c", command], timeout)
    }
}

pub fn windows_system32(name: &str) -> String {
    let root = std::env::var("SystemRoot").unwrap_or_else(|_| "C:\\Windows".into());
    format!("{root}\\System32\\{name}")
}
