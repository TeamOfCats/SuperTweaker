use crate::backend::Backend;
use crate::engine::CommandResult;
use crate::error::{Error, Result};
use crate::exec::{run_argv, run_shell, windows_system32};
use crate::ops::{Op, Snapshot};
use crate::paths;
use crate::{HOSTS_END, HOSTS_START};
use regex::Regex;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Duration;

const TIMEOUT: Duration = Duration::from_secs(60);

pub struct NativeBackend {
    privileged: bool,
}

impl NativeBackend {
    pub fn new(privileged: bool) -> Self {
        Self { privileged }
    }
}

impl Backend for NativeBackend {
    fn capture(&mut self, op: &Op) -> Result<Snapshot> {
        match op {
            Op::Registry { path, name, .. } | Op::RegistryDelete { path, name } => {
                capture_registry(path, name)
            }
            Op::Defaults {
                domain,
                key,
                value_type,
                ..
            } => capture_defaults(domain, key, value_type),
            Op::DefaultsDelete { domain, key, .. } => capture_defaults(domain, key, ""),
            Op::Gsettings { schema, key, .. } | Op::GsettingsReset { schema, key } => {
                capture_gsettings(schema, key)
            }
            Op::Sysctl { key, persist, .. } => capture_sysctl(key, persist.as_deref()),
            Op::FileWrite { path, .. } | Op::FileDelete { path } | Op::MarkerBlock { path, .. } => {
                capture_file(path)
            }
            Op::Service { manager, name, .. } => capture_service(manager, name),
            Op::ScheduledTask { name, .. } => capture_task(name),
            Op::Killall { name } => Ok(Snapshot {
                kind: "killall".into(),
                existed: true,
                extra: name.clone(),
                ..Snapshot::default()
            }),
            Op::Command { check, apply, .. } => {
                let result = if check.is_empty() {
                    CommandResult::ok("")
                } else {
                    run_shell(check, TIMEOUT)
                };
                Ok(Snapshot {
                    kind: "command".into(),
                    existed: result.exit_code == 0,
                    value: result.stdout,
                    extra: apply.clone(),
                    ..Snapshot::default()
                })
            }
        }
    }

    fn apply(&mut self, op: &Op) -> Result<CommandResult> {
        Ok(match op {
            Op::Registry {
                path,
                name,
                reg_type,
                value,
            } => apply_registry(path, name, reg_type, value),
            Op::RegistryDelete { path, name } => delete_registry(path, name),
            Op::Defaults {
                domain,
                key,
                value_type,
                value,
                killall,
            } => apply_defaults(domain, key, value_type, value, killall),
            Op::DefaultsDelete {
                domain,
                key,
                killall,
            } => delete_defaults(domain, key, killall),
            Op::Gsettings { schema, key, value } => {
                run_argv("gsettings", &["set", schema, key, value], TIMEOUT)
            }
            Op::GsettingsReset { schema, key } => {
                run_argv("gsettings", &["reset", schema, key], TIMEOUT)
            }
            Op::Sysctl {
                key,
                value,
                persist,
            } => apply_sysctl(key, value, persist.as_deref(), self.privileged)?,
            Op::FileWrite {
                path,
                contents,
                mode,
            } => write_file(path, contents, *mode, self.privileged)?,
            Op::FileDelete { path } => delete_file(path, self.privileged)?,
            Op::MarkerBlock {
                path,
                start,
                end,
                lines,
            } => apply_marker(path, start, end, lines, self.privileged)?,
            Op::Service {
                manager,
                name,
                action,
            } => apply_service(manager, name, action),
            Op::ScheduledTask { name, enable } => apply_task(name, *enable),
            Op::Killall { name } => {
                if cfg!(target_os = "macos") {
                    run_argv("/usr/bin/killall", &[name], TIMEOUT)
                } else {
                    CommandResult::ok("")
                }
            }
            Op::Command { apply, .. } => {
                if apply == "supertweaker-hosts-apply" {
                    apply_marker(
                        &paths::hosts_path(self.privileged).to_string_lossy(),
                        HOSTS_START,
                        HOSTS_END,
                        &[
                            "0.0.0.0 vortex.data.microsoft.com".into(),
                            "0.0.0.0 settings-win.data.microsoft.com".into(),
                        ],
                        self.privileged,
                    )?
                } else if apply.starts_with("supertweaker-") {
                    CommandResult::fail(1, "", "engine-only command cannot run as raw shell", None)
                } else {
                    run_shell(apply, TIMEOUT)
                }
            }
        })
    }

    fn restore(&mut self, op: &Op, snapshot: &Snapshot) -> Result<CommandResult> {
        Ok(match op {
            Op::Registry { path, name, .. } | Op::RegistryDelete { path, name } => {
                if snapshot.existed {
                    apply_registry(path, name, &snapshot.value_type, &snapshot.value)
                } else {
                    delete_registry(path, name)
                }
            }
            Op::Defaults {
                domain,
                key,
                killall,
                ..
            }
            | Op::DefaultsDelete {
                domain,
                key,
                killall,
            } => {
                if snapshot.existed {
                    apply_defaults(domain, key, &snapshot.value_type, &snapshot.value, killall)
                } else {
                    delete_defaults(domain, key, killall)
                }
            }
            Op::Gsettings { schema, key, .. } | Op::GsettingsReset { schema, key } => {
                if snapshot.existed {
                    run_argv("gsettings", &["set", schema, key, &snapshot.value], TIMEOUT)
                } else {
                    run_argv("gsettings", &["reset", schema, key], TIMEOUT)
                }
            }
            Op::Sysctl { key, persist, .. } => {
                restore_sysctl(key, persist.as_deref(), snapshot, self.privileged)?
            }
            Op::FileWrite { path, .. } | Op::FileDelete { path } | Op::MarkerBlock { path, .. } => {
                restore_file(path, snapshot, self.privileged)?
            }
            Op::Service { manager, name, .. } => restore_service(manager, name, snapshot),
            Op::ScheduledTask { name, .. } => apply_task(
                name,
                snapshot.value == "enabled" || snapshot.value.contains("Ready"),
            ),
            Op::Killall { .. } => CommandResult::ok(""),
            Op::Command { undo, apply, .. } => {
                if apply == "supertweaker-hosts-apply" || undo == "supertweaker-hosts-undo" {
                    restore_file(
                        &paths::hosts_path(self.privileged).to_string_lossy(),
                        snapshot,
                        self.privileged,
                    )?
                } else if undo.is_empty() || undo == "supertweaker-baseline-restore" {
                    CommandResult::fail(1, "", "raw undo missing and no generic restore", None)
                } else if undo.starts_with("supertweaker-") {
                    CommandResult::fail(1, "", "engine-only undo cannot run as raw shell", None)
                } else {
                    run_shell(undo, TIMEOUT)
                }
            }
        })
    }

    fn status(&mut self, op: &Op) -> Result<CommandResult> {
        let snap = self.capture(op)?;
        let mut result = CommandResult::ok(if snap.value.is_empty() {
            snap.extra.clone()
        } else {
            snap.value.clone()
        });
        result.stdout = match op {
            Op::Registry { path, name, .. } => {
                let q = query_registry(path, name);
                q.stdout
            }
            Op::Command { check, .. } if !check.is_empty() => run_shell(check, TIMEOUT).stdout,
            Op::MarkerBlock { path, .. } => fs::read_to_string(path).unwrap_or_default(),
            _ => result.stdout,
        };
        Ok(result)
    }

    fn preview_apply(&self, op: &Op) -> String {
        op.summary()
    }

    fn preview_restore(&self, op: &Op, snapshot: Option<&Snapshot>) -> String {
        match snapshot {
            Some(snap) if !snap.existed => format!("restore by removing {}", op.summary()),
            Some(snap) => format!("restore {} to {}", op.summary(), snap.value),
            None => format!("restore fallback {}", op.summary()),
        }
    }
}

fn capture_registry(path: &str, name: &str) -> Result<Snapshot> {
    if !cfg!(windows) {
        return Ok(Snapshot {
            kind: "registry".into(),
            existed: false,
            extra: format!("{path}|{name}"),
            ..Snapshot::default()
        });
    }
    let result = query_registry(path, name);
    if result.exit_code != 0 {
        return Ok(Snapshot {
            kind: "registry".into(),
            existed: false,
            extra: format!("{path}|{name}"),
            ..Snapshot::default()
        });
    }
    let (ty, value) =
        parse_reg_query(&result.stdout, name).unwrap_or(("REG_SZ".into(), String::new()));
    Ok(Snapshot {
        kind: "registry".into(),
        existed: true,
        value,
        value_type: ty,
        extra: format!("{path}|{name}"),
    })
}

fn query_registry(path: &str, name: &str) -> CommandResult {
    let reg = windows_system32("reg.exe");
    if name.is_empty() {
        run_argv(&reg, &["query", path, "/ve"], TIMEOUT)
    } else {
        run_argv(&reg, &["query", path, "/v", name], TIMEOUT)
    }
}

fn parse_reg_query(stdout: &str, name: &str) -> Option<(String, String)> {
    let needle = if name.is_empty() { "(Default)" } else { name };
    for line in stdout.lines() {
        let trimmed = line.trim();
        if !trimmed.to_lowercase().starts_with(&needle.to_lowercase()) {
            continue;
        }
        let parts: Vec<&str> = trimmed.split_whitespace().collect();
        if let Some(idx) = parts.iter().position(|p| p.starts_with("REG_")) {
            let ty = parts[idx].to_string();
            let value = parts.get(idx + 1..).unwrap_or(&[]).join(" ");
            let value = if ty == "REG_DWORD" {
                parse_dword(&value).unwrap_or(value)
            } else {
                value
            };
            return Some((ty, value));
        }
    }
    None
}

fn parse_dword(value: &str) -> Option<String> {
    let trimmed = value.trim();
    if let Some(hex) = trimmed
        .strip_prefix("0x")
        .or_else(|| trimmed.strip_prefix("0X"))
    {
        u32::from_str_radix(hex, 16).ok().map(|n| n.to_string())
    } else {
        trimmed.parse::<u32>().ok().map(|n| n.to_string())
    }
}

fn apply_registry(path: &str, name: &str, reg_type: &str, value: &str) -> CommandResult {
    if !cfg!(windows) {
        return CommandResult::fail(1, "", "registry ops require Windows", None);
    }
    let reg = windows_system32("reg.exe");
    if name.is_empty() {
        run_argv(
            &reg,
            &["add", path, "/ve", "/t", reg_type, "/d", value, "/f"],
            TIMEOUT,
        )
    } else {
        run_argv(
            &reg,
            &["add", path, "/v", name, "/t", reg_type, "/d", value, "/f"],
            TIMEOUT,
        )
    }
}

fn delete_registry(path: &str, name: &str) -> CommandResult {
    if !cfg!(windows) {
        return CommandResult::ok("skipped");
    }
    let reg = windows_system32("reg.exe");
    if name.is_empty() {
        run_argv(&reg, &["delete", path, "/ve", "/f"], TIMEOUT)
    } else {
        run_argv(&reg, &["delete", path, "/v", name, "/f"], TIMEOUT)
    }
}

fn capture_defaults(domain: &str, key: &str, value_type: &str) -> Result<Snapshot> {
    if !cfg!(target_os = "macos") {
        return Ok(Snapshot {
            kind: "defaults".into(),
            existed: false,
            extra: format!("{domain}|{key}"),
            value_type: value_type.to_string(),
            ..Snapshot::default()
        });
    }
    let result = if domain == "-g" || domain == "NSGlobalDomain" {
        run_argv("/usr/bin/defaults", &["read", "-g", key], TIMEOUT)
    } else {
        run_argv("/usr/bin/defaults", &["read", domain, key], TIMEOUT)
    };
    Ok(Snapshot {
        kind: "defaults".into(),
        existed: result.exit_code == 0,
        value: result.stdout.trim().to_string(),
        value_type: value_type.to_string(),
        extra: format!("{domain}|{key}"),
    })
}

fn apply_defaults(
    domain: &str,
    key: &str,
    value_type: &str,
    value: &str,
    killall: &[String],
) -> CommandResult {
    if !cfg!(target_os = "macos") {
        return CommandResult::fail(1, "", "defaults ops require macOS", None);
    }
    let flag = match value_type {
        "bool" | "boolean" => "-bool",
        "int" | "integer" => "-int",
        "float" => "-float",
        _ => "-string",
    };
    let result = if domain == "-g" || domain == "NSGlobalDomain" {
        run_argv(
            "/usr/bin/defaults",
            &["write", "-g", key, flag, value],
            TIMEOUT,
        )
    } else {
        run_argv(
            "/usr/bin/defaults",
            &["write", domain, key, flag, value],
            TIMEOUT,
        )
    };
    for name in killall {
        let _ = run_argv("/usr/bin/killall", &[name], TIMEOUT);
    }
    result
}

fn delete_defaults(domain: &str, key: &str, killall: &[String]) -> CommandResult {
    if !cfg!(target_os = "macos") {
        return CommandResult::ok("skipped");
    }
    let result = if domain == "-g" || domain == "NSGlobalDomain" {
        run_argv("/usr/bin/defaults", &["delete", "-g", key], TIMEOUT)
    } else {
        run_argv("/usr/bin/defaults", &["delete", domain, key], TIMEOUT)
    };
    for name in killall {
        let _ = run_argv("/usr/bin/killall", &[name], TIMEOUT);
    }
    // deleting a missing key is fine for restore
    if result.exit_code != 0 {
        CommandResult::ok("defaults delete ignored missing key")
    } else {
        result
    }
}

fn capture_gsettings(schema: &str, key: &str) -> Result<Snapshot> {
    let result = run_argv("gsettings", &["get", schema, key], TIMEOUT);
    Ok(Snapshot {
        kind: "gsettings".into(),
        existed: result.exit_code == 0,
        value: result.stdout.trim().to_string(),
        extra: format!("{schema}|{key}"),
        ..Snapshot::default()
    })
}

fn capture_sysctl(key: &str, persist: Option<&str>) -> Result<Snapshot> {
    let bin = if cfg!(target_os = "macos") {
        "/usr/sbin/sysctl"
    } else {
        "sysctl"
    };
    let result = run_argv(bin, &["-n", key], TIMEOUT);
    let file_contents = persist
        .and_then(|p| fs::read_to_string(p).ok())
        .unwrap_or_default();
    Ok(Snapshot {
        kind: "sysctl".into(),
        existed: persist
            .map(|p| Path::new(p).exists())
            .unwrap_or(result.exit_code == 0),
        value: result.stdout.trim().to_string(),
        extra: file_contents,
        value_type: persist.unwrap_or("").to_string(),
    })
}

fn apply_sysctl(
    key: &str,
    value: &str,
    persist: Option<&str>,
    privileged: bool,
) -> Result<CommandResult> {
    if let Some(path) = persist {
        write_file(path, &format!("{key} = {value}\n"), 0o644, privileged)?;
    }
    let bin = if cfg!(target_os = "macos") {
        "/usr/sbin/sysctl"
    } else {
        "sysctl"
    };
    let arg = format!("{key}={value}");
    Ok(run_argv(bin, &["-w", &arg], TIMEOUT))
}

fn restore_sysctl(
    key: &str,
    persist: Option<&str>,
    snapshot: &Snapshot,
    privileged: bool,
) -> Result<CommandResult> {
    if let Some(path) = persist {
        if snapshot.extra.is_empty() {
            let _ = delete_file(path, privileged);
        } else {
            write_file(path, &snapshot.extra, 0o644, privileged)?;
        }
    }
    if snapshot.value.is_empty() {
        return Ok(CommandResult::ok("sysctl runtime left unchanged"));
    }
    let bin = if cfg!(target_os = "macos") {
        "/usr/sbin/sysctl"
    } else {
        "sysctl"
    };
    let arg = format!("{key}={}", snapshot.value);
    Ok(run_argv(bin, &["-w", &arg], TIMEOUT))
}

fn capture_file(path: &str) -> Result<Snapshot> {
    match fs::read_to_string(path) {
        Ok(contents) => Ok(Snapshot {
            kind: "file".into(),
            existed: true,
            value: contents,
            extra: path.to_string(),
            ..Snapshot::default()
        }),
        Err(_) => Ok(Snapshot {
            kind: "file".into(),
            existed: false,
            extra: path.to_string(),
            ..Snapshot::default()
        }),
    }
}

fn write_file(path: &str, contents: &str, mode: u32, privileged: bool) -> Result<CommandResult> {
    let target = PathBuf::from(path);
    if let Some(parent) = target.parent() {
        fs::create_dir_all(parent)?;
    }
    let tmp = target.with_extension("supertweaker-tmp");
    fs::write(&tmp, contents)?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&tmp, fs::Permissions::from_mode(mode))?;
        if privileged {
            if let Ok(meta) = fs::metadata(&target) {
                use std::os::unix::fs::MetadataExt;
                let _ = std::os::unix::fs::chown(&tmp, Some(meta.uid()), Some(meta.gid()));
            }
        }
    }
    let _ = mode;
    let _ = privileged;
    fs::rename(&tmp, &target)?;
    Ok(CommandResult::ok(path.to_string()))
}

fn delete_file(path: &str, _privileged: bool) -> Result<CommandResult> {
    if Path::new(path).exists() {
        fs::remove_file(path)?;
    }
    Ok(CommandResult::ok("deleted"))
}

fn restore_file(path: &str, snapshot: &Snapshot, privileged: bool) -> Result<CommandResult> {
    if snapshot.existed {
        write_file(path, &snapshot.value, 0o644, privileged)
    } else {
        delete_file(path, privileged)
    }
}

fn apply_marker(
    path: &str,
    start: &str,
    end: &str,
    lines: &[String],
    privileged: bool,
) -> Result<CommandResult> {
    let current = fs::read_to_string(path).unwrap_or_default();
    let stripped = strip_block(&current, start, end)?;
    let mut next = stripped;
    if !next.is_empty() && !next.ends_with('\n') {
        next.push('\n');
    }
    next.push_str(start);
    next.push('\n');
    for line in lines {
        next.push_str(line);
        next.push('\n');
    }
    next.push_str(end);
    next.push('\n');
    // Preserve hosts mode 0644.
    write_file(path, &next, 0o644, privileged)
}

fn strip_block(text: &str, start: &str, end: &str) -> Result<String> {
    let lines: Vec<&str> = text.lines().collect();
    let starts: Vec<usize> = lines
        .iter()
        .enumerate()
        .filter(|(_, l)| l.trim() == start)
        .map(|(i, _)| i)
        .collect();
    let ends: Vec<usize> = lines
        .iter()
        .enumerate()
        .filter(|(_, l)| l.trim() == end)
        .map(|(i, _)| i)
        .collect();
    if starts.is_empty() && ends.is_empty() {
        return Ok(text.to_string());
    }
    if starts.len() != 1 || ends.len() != 1 || starts[0] >= ends[0] {
        return Err(Error::msg("marker block is damaged or duplicated"));
    }
    let mut out = Vec::new();
    out.extend_from_slice(&lines[..starts[0]]);
    out.extend_from_slice(&lines[ends[0] + 1..]);
    let mut joined = out.join("\n");
    if !joined.is_empty() {
        joined.push('\n');
    }
    Ok(joined)
}

fn capture_service(manager: &str, name: &str) -> Result<Snapshot> {
    if manager == "windows" && cfg!(windows) {
        let sc = windows_system32("sc.exe");
        let result = run_argv(&sc, &["qc", name], TIMEOUT);
        return Ok(Snapshot {
            kind: "service".into(),
            existed: result.exit_code == 0,
            value: result.stdout,
            extra: manager.to_string(),
            ..Snapshot::default()
        });
    }
    let enabled = run_argv("systemctl", &["is-enabled", name], TIMEOUT);
    let active = run_argv("systemctl", &["is-active", name], TIMEOUT);
    Ok(Snapshot {
        kind: "service".into(),
        existed: true,
        value: format!("{}|{}", enabled.stdout.trim(), active.stdout.trim()),
        extra: manager.to_string(),
        ..Snapshot::default()
    })
}

fn apply_service(manager: &str, name: &str, action: &str) -> CommandResult {
    if manager == "windows" {
        if !cfg!(windows) {
            return CommandResult::fail(1, "", "windows service ops require Windows", None);
        }
        let sc = windows_system32("sc.exe");
        return match action {
            "disable" => {
                let cfg = run_argv(&sc, &["config", name, "start=", "disabled"], TIMEOUT);
                let _ = run_argv(&sc, &["stop", name], TIMEOUT);
                cfg
            }
            "enable" | "auto" => run_argv(&sc, &["config", name, "start=", "auto"], TIMEOUT),
            "demand" => run_argv(&sc, &["config", name, "start=", "demand"], TIMEOUT),
            other => CommandResult::fail(1, "", &format!("unknown service action {other}"), None),
        };
    }
    match action {
        "enable-now" => run_argv("systemctl", &["enable", "--now", name], TIMEOUT),
        "disable-now" => run_argv("systemctl", &["disable", "--now", name], TIMEOUT),
        "enable" => run_argv("systemctl", &["enable", name], TIMEOUT),
        "disable" => run_argv("systemctl", &["disable", name], TIMEOUT),
        other => CommandResult::fail(1, "", &format!("unknown service action {other}"), None),
    }
}

fn restore_service(manager: &str, name: &str, snapshot: &Snapshot) -> CommandResult {
    if manager == "windows" {
        let start = if snapshot.value.to_lowercase().contains("disabled") {
            "disabled"
        } else if snapshot.value.to_lowercase().contains("demand") {
            "demand"
        } else {
            "auto"
        };
        return apply_service(
            manager,
            name,
            if start == "auto" { "enable" } else { start },
        );
    }
    let enabled = snapshot.value.split('|').next().unwrap_or("");
    if enabled.contains("enabled") {
        apply_service(manager, name, "enable-now")
    } else {
        apply_service(manager, name, "disable-now")
    }
}

fn capture_task(name: &str) -> Result<Snapshot> {
    if !cfg!(windows) {
        return Ok(Snapshot {
            kind: "scheduled_task".into(),
            existed: false,
            extra: name.to_string(),
            ..Snapshot::default()
        });
    }
    let sch = windows_system32("schtasks.exe");
    let result = run_argv(&sch, &["/Query", "/TN", name, "/FO", "LIST"], TIMEOUT);
    Ok(Snapshot {
        kind: "scheduled_task".into(),
        existed: result.exit_code == 0,
        value: result.stdout,
        extra: name.to_string(),
        ..Snapshot::default()
    })
}

fn apply_task(name: &str, enable: bool) -> CommandResult {
    if !cfg!(windows) {
        return CommandResult::fail(1, "", "scheduled tasks require Windows", None);
    }
    let sch = windows_system32("schtasks.exe");
    run_argv(
        &sch,
        &[
            "/Change",
            "/TN",
            name,
            if enable { "/Enable" } else { "/Disable" },
        ],
        TIMEOUT,
    )
}

#[allow(dead_code)]
fn dword_re() -> Regex {
    Regex::new(r"0x[0-9a-fA-F]+").unwrap()
}
