use crate::backend::Backend;
use crate::engine::CommandResult;
use crate::error::{Error, Result};
use crate::exec::{run_argv, run_shell, windows_system32};
use crate::ops::{Op, Snapshot};
use crate::paths;
use crate::{HOSTS_END, HOSTS_START};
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

    pub fn capture_for_test(&mut self, op: &Op) -> crate::error::Result<crate::ops::Snapshot> {
        crate::backend::Backend::capture(self, op)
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
                    run_windows_command(apply)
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
            Op::FileWrite { path, .. } | Op::FileDelete { path } => {
                restore_file(path, snapshot, self.privileged)?
            }
            Op::MarkerBlock {
                path, start, end, ..
            } => restore_marker(path, start, end, self.privileged)?,
            Op::Service { manager, name, .. } => restore_service(manager, name, snapshot),
            Op::ScheduledTask { name, .. } => apply_task(name, snapshot.value == "enabled"),
            Op::Killall { .. } => CommandResult::ok(""),
            Op::Command { undo, apply, .. } => {
                if apply == "supertweaker-hosts-apply" || undo == "supertweaker-hosts-undo" {
                    restore_marker(
                        &paths::hosts_path(self.privileged).to_string_lossy(),
                        HOSTS_START,
                        HOSTS_END,
                        self.privileged,
                    )?
                } else if undo.is_empty() || undo == "supertweaker-baseline-restore" {
                    let check = match op {
                        Op::Command { check, .. } => check.as_str(),
                        _ => "",
                    };
                    crate::raw_restore::restore_raw(check, apply, snapshot)
                } else if undo.starts_with("supertweaker-") {
                    CommandResult::fail(1, "", "engine-only undo cannot run as raw shell", None)
                } else {
                    run_windows_command(undo)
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
            Op::Registry { .. } if snap.existed && snap.value.is_empty() => {
                format!("{} present", snap.value_type)
            }
            Op::Registry { .. } => snap.value.clone(),
            Op::Command { check, .. } if !check.is_empty() => run_windows_command(check).stdout,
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
        if registry_missing(&result) {
            return Ok(Snapshot {
                kind: "registry".into(),
                existed: false,
                extra: format!("{path}|{name}"),
                ..Snapshot::default()
            });
        }
        return Err(Error::msg(format!(
            "registry query failed for {path} {name}: {}",
            result.stderr
        )));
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

pub fn parse_reg_query(stdout: &str, name: &str) -> Option<(String, String)> {
    for line in stdout.lines() {
        let Some(idx) = line.find("REG_") else {
            continue;
        };
        let label = line[..idx].trim();
        if !name.is_empty() && !label.eq_ignore_ascii_case(name) {
            continue;
        }
        // Default values are labeled "(Default)" or a localized equivalent.
        // /ve queries only the default value, so the first REG_ line is enough.
        let rest = line[idx..].trim();
        let mut parts = rest.splitn(2, char::is_whitespace);
        let ty = parts.next()?.to_string();
        let raw = parts.next().unwrap_or("").trim();
        let value = if ty == "REG_DWORD" || ty == "REG_QWORD" {
            parse_hex_int(raw).unwrap_or_else(|| raw.to_string())
        } else {
            raw.to_string()
        };
        return Some((ty, value));
    }
    None
}

pub fn registry_missing(result: &CommandResult) -> bool {
    let blob = format!("{} {}", result.stdout, result.stderr).to_lowercase();
    if result.exit_code != 1 || blob.trim().is_empty() {
        return false;
    }
    const MISSING: &[&str] = &[
        "unable to find",
        "cannot find",
        "can't find",
        "не удается найти",
        "не удаётся найти",
        "nicht gefunden",
        "wurde nicht gefunden",
        "introuvable",
        "impossible de trouver",
        "nie można odnaleźć",
        "nie mozna odnalezc",
        "не вдалося знайти",
        "неможливо знайти",
    ];
    MISSING.iter().any(|token| blob.contains(token))
}

pub fn defaults_type_token(stdout: &str) -> String {
    stdout
        .split_whitespace()
        .last()
        .unwrap_or("")
        .trim()
        .to_string()
}

fn parse_hex_int(value: &str) -> Option<String> {
    let trimmed = value.trim();
    if let Some(hex) = trimmed
        .strip_prefix("0x")
        .or_else(|| trimmed.strip_prefix("0X"))
    {
        u64::from_str_radix(hex, 16).ok().map(|n| n.to_string())
    } else {
        trimmed.parse::<u64>().ok().map(|n| n.to_string())
    }
}

fn apply_registry(path: &str, name: &str, reg_type: &str, value: &str) -> CommandResult {
    if !cfg!(windows) {
        return CommandResult::fail(1, "", "registry ops require Windows", None);
    }
    let reg = windows_system32("reg.exe");
    // `reg add /d` rejects an empty payload. An empty REG_SZ is created by omitting /d.
    if value.is_empty() && reg_type.eq_ignore_ascii_case("REG_SZ") {
        return if name.is_empty() {
            run_argv(&reg, &["add", path, "/ve", "/t", reg_type, "/f"], TIMEOUT)
        } else {
            run_argv(
                &reg,
                &["add", path, "/v", name, "/t", reg_type, "/f"],
                TIMEOUT,
            )
        };
    }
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
    let query = query_registry(path, name);
    if query.exit_code != 0 && registry_missing(&query) {
        return CommandResult::ok("registry value already absent");
    }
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
    let domain_owned = expand_defaults_domain(domain);
    let domain = domain_owned.as_str();
    let result = if domain == "-g" || domain == "NSGlobalDomain" {
        run_argv("/usr/bin/defaults", &["read", "-g", key], TIMEOUT)
    } else {
        run_argv("/usr/bin/defaults", &["read", domain, key], TIMEOUT)
    };
    if result.exit_code != 0 {
        let blob = format!("{} {}", result.stdout, result.stderr).to_lowercase();
        let missing = blob.contains("does not exist")
            || blob.contains("could not find")
            || blob.contains("not exist");
        if missing {
            return Ok(Snapshot {
                kind: "defaults".into(),
                existed: false,
                extra: format!("{domain}|{key}"),
                value_type: value_type.to_string(),
                ..Snapshot::default()
            });
        }
        return Err(Error::msg(format!(
            "defaults read failed for {domain} {key}: {}",
            result.stderr
        )));
    }
    let typed = if domain == "-g" || domain == "NSGlobalDomain" {
        run_argv("/usr/bin/defaults", &["read-type", "-g", key], TIMEOUT)
    } else {
        run_argv("/usr/bin/defaults", &["read-type", domain, key], TIMEOUT)
    };
    if typed.exit_code != 0 {
        return Err(Error::msg(format!(
            "defaults read-type failed for {domain} {key}: {}",
            typed.stderr
        )));
    }
    let actual_type = {
        let token = defaults_type_token(&typed.stdout);
        if token.is_empty() {
            value_type.to_string()
        } else {
            token
        }
    };
    let stored_value = if matches!(actual_type.as_str(), "array" | "dictionary" | "dict") {
        export_defaults_plist(domain, key).unwrap_or_else(|_| result.stdout.trim().to_string())
    } else {
        result.stdout.trim().to_string()
    };
    Ok(Snapshot {
        kind: "defaults".into(),
        existed: true,
        value: stored_value,
        value_type: actual_type,
        extra: format!("{domain}|{key}"),
    })
}

fn export_defaults_plist(domain: &str, key: &str) -> Result<String> {
    let tmp = std::env::temp_dir().join(format!(
        "supertweaker-defaults-{}-{}.plist",
        std::process::id(),
        key.replace('/', "_")
    ));
    let exported = if domain == "-g" || domain == "NSGlobalDomain" {
        run_argv(
            "/usr/bin/defaults",
            &["export", "-g", tmp.to_str().unwrap_or("/tmp/st.plist")],
            TIMEOUT,
        )
    } else {
        run_argv(
            "/usr/bin/defaults",
            &["export", domain, tmp.to_str().unwrap_or("/tmp/st.plist")],
            TIMEOUT,
        )
    };
    if exported.exit_code != 0 {
        return Err(Error::msg(exported.stderr));
    }
    let extracted = run_argv(
        "/usr/libexec/PlistBuddy",
        &[
            "-c",
            &format!("Print :{key}"),
            tmp.to_str().unwrap_or("/tmp/st.plist"),
        ],
        TIMEOUT,
    );
    let _ = fs::remove_file(&tmp);
    if extracted.exit_code != 0 {
        return Err(Error::msg(extracted.stderr));
    }
    Ok(extracted.stdout)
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
        "array" => "-array",
        "dictionary" | "dict" => "-dict",
        _ => "-string",
    };
    let normalized = normalize_defaults_value(value_type, value);
    let domain = expand_defaults_domain(domain);
    let result = if domain == "-g" || domain == "NSGlobalDomain" {
        run_argv(
            "/usr/bin/defaults",
            &["write", "-g", key, flag, &normalized],
            TIMEOUT,
        )
    } else {
        run_argv(
            "/usr/bin/defaults",
            &["write", &domain, key, flag, &normalized],
            TIMEOUT,
        )
    };
    for name in killall {
        let _ = run_argv("/usr/bin/killall", &[name], TIMEOUT);
    }
    result
}

fn expand_defaults_domain(domain: &str) -> String {
    let home = std::env::var("HOME").unwrap_or_default();
    domain
        .replace("$HOME", &home)
        .replace("~/", &format!("{home}/"))
        .trim_matches('"')
        .to_string()
}

fn normalize_defaults_value(value_type: &str, value: &str) -> String {
    if matches!(value_type, "bool" | "boolean") {
        match value.trim().to_ascii_lowercase().as_str() {
            "1" | "true" | "yes" => "true".into(),
            "0" | "false" | "no" => "false".into(),
            other => other.to_string(),
        }
    } else {
        value.to_string()
    }
}

fn delete_defaults(domain: &str, key: &str, killall: &[String]) -> CommandResult {
    if !cfg!(target_os = "macos") {
        return CommandResult::ok("skipped");
    }
    let domain = expand_defaults_domain(domain);
    let result = if domain == "-g" || domain == "NSGlobalDomain" {
        run_argv("/usr/bin/defaults", &["delete", "-g", key], TIMEOUT)
    } else {
        run_argv("/usr/bin/defaults", &["delete", &domain, key], TIMEOUT)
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
    if result.exit_code != 0 {
        let blob = format!("{} {}", result.stdout, result.stderr).to_lowercase();
        if blob.contains("no such schema") || blob.contains("no such key") {
            return Ok(Snapshot {
                kind: "gsettings".into(),
                existed: false,
                extra: format!("{schema}|{key}"),
                ..Snapshot::default()
            });
        }
        return Err(Error::msg(format!(
            "gsettings get failed for {schema} {key}: {}",
            result.stderr
        )));
    }
    Ok(Snapshot {
        kind: "gsettings".into(),
        existed: true,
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
    if result.exit_code != 0 {
        return Err(Error::msg(format!(
            "sysctl read failed for {key}: {}",
            result.stderr
        )));
    }
    let file_contents = persist
        .and_then(|p| fs::read_to_string(p).ok())
        .unwrap_or_default();
    Ok(Snapshot {
        kind: "sysctl".into(),
        existed: persist.map(|p| Path::new(p).exists()).unwrap_or(true),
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
    let target = Path::new(path);
    match fs::symlink_metadata(target) {
        Err(err) if err.kind() == std::io::ErrorKind::NotFound => Ok(Snapshot {
            kind: "file".into(),
            existed: false,
            extra: path.to_string(),
            ..Snapshot::default()
        }),
        Err(err) => Err(err.into()),
        Ok(meta) if meta.file_type().is_symlink() => {
            let link = fs::read_link(target)?;
            Ok(Snapshot {
                kind: "symlink".into(),
                existed: true,
                value: link.to_string_lossy().into_owned(),
                extra: path.to_string(),
                ..Snapshot::default()
            })
        }
        Ok(meta) => {
            let bytes = fs::read(target)?;
            let mode = file_mode(&meta);
            match String::from_utf8(bytes) {
                Ok(contents) => Ok(Snapshot {
                    kind: "file".into(),
                    existed: true,
                    value: contents,
                    value_type: mode.to_string(),
                    extra: path.to_string(),
                }),
                Err(err) => Ok(Snapshot {
                    kind: "file-bytes".into(),
                    existed: true,
                    value: hex_encode(err.as_bytes()),
                    value_type: mode.to_string(),
                    extra: path.to_string(),
                }),
            }
        }
    }
}

fn file_mode(meta: &fs::Metadata) -> u32 {
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        meta.permissions().mode() & 0o777
    }
    #[cfg(not(unix))]
    {
        let _ = meta;
        0o644
    }
}

fn hex_encode(bytes: &[u8]) -> String {
    let mut out = String::with_capacity(bytes.len() * 2);
    for byte in bytes {
        out.push_str(&format!("{byte:02x}"));
    }
    out
}

fn hex_decode(text: &str) -> Result<Vec<u8>> {
    if text.len() % 2 != 0 {
        return Err(Error::msg("invalid hex snapshot"));
    }
    (0..text.len())
        .step_by(2)
        .map(|i| u8::from_str_radix(&text[i..i + 2], 16).map_err(|e| Error::msg(e.to_string())))
        .collect()
}

fn write_file(path: &str, contents: &str, mode: u32, privileged: bool) -> Result<CommandResult> {
    write_bytes(path, contents.as_bytes(), mode, privileged)
}

fn write_bytes(path: &str, contents: &[u8], mode: u32, privileged: bool) -> Result<CommandResult> {
    let requested = PathBuf::from(path);
    let target = if requested
        .symlink_metadata()
        .map(|m| m.file_type().is_symlink())
        .unwrap_or(false)
    {
        fs::canonicalize(&requested).unwrap_or(requested.clone())
    } else {
        requested
    };
    if let Some(parent) = target.parent() {
        fs::create_dir_all(parent)?;
    }
    let tmp = target.with_file_name(format!(
        ".{}.supertweaker-{}-{}",
        target
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("file"),
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0)
    ));
    {
        use std::io::Write;
        let mut file = fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&tmp)?;
        file.write_all(contents)?;
        file.sync_all()?;
    }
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
    let _ = privileged;
    #[cfg(not(unix))]
    let _ = mode;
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
    if !snapshot.existed {
        return delete_file(path, privileged);
    }
    if snapshot.kind == "symlink" {
        let _ = fs::remove_file(path);
        #[cfg(unix)]
        {
            std::os::unix::fs::symlink(&snapshot.value, path)?;
            return Ok(CommandResult::ok("symlink restored"));
        }
        #[cfg(not(unix))]
        {
            return write_file(path, &snapshot.value, 0o644, privileged);
        }
    }
    let mode = snapshot.value_type.parse::<u32>().unwrap_or(0o644);
    if snapshot.kind == "file-bytes" {
        let bytes = hex_decode(&snapshot.value)?;
        write_bytes(path, &bytes, mode, privileged)
    } else {
        write_file(path, &snapshot.value, mode, privileged)
    }
}

fn restore_marker(path: &str, start: &str, end: &str, privileged: bool) -> Result<CommandResult> {
    let current = match fs::read_to_string(path) {
        Ok(text) => text,
        Err(err) if err.kind() == std::io::ErrorKind::NotFound => {
            return Ok(CommandResult::ok("hosts file absent"));
        }
        Err(err) => return Err(err.into()),
    };
    let stripped = strip_block(&current, start, end)?;
    write_file(path, &stripped, 0o644, privileged)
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
        let config = run_argv(&sc, &["qc", name], TIMEOUT);
        let query = run_argv(&sc, &["query", name], TIMEOUT);
        let state = if query.stdout.to_ascii_uppercase().contains("RUNNING") {
            "running"
        } else {
            "stopped"
        };
        return Ok(Snapshot {
            kind: "service".into(),
            existed: config.exit_code == 0,
            value: format!("{}\nSTATE {state}", config.stdout),
            extra: manager.to_string(),
            ..Snapshot::default()
        });
    }
    let shown = run_argv(
        "systemctl",
        &[
            "show",
            "-p",
            "UnitFileState",
            "-p",
            "ActiveState",
            "--value",
            name,
        ],
        TIMEOUT,
    );
    let mut lines = shown.stdout.lines();
    let unit = lines.next().unwrap_or("").trim();
    let active = lines.next().unwrap_or("").trim();
    Ok(Snapshot {
        kind: "service".into(),
        existed: shown.exit_code == 0,
        value: format!("{unit}|{active}"),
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
                let cfg = configure_windows_service(name, 4, false);
                let _ = run_argv(&sc, &["stop", name], TIMEOUT);
                cfg
            }
            "enable" | "auto" => configure_windows_service(name, 2, false),
            "demand" => configure_windows_service(name, 3, false),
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
        let start = windows_start_type(&snapshot.value);
        let delayed = snapshot.value.to_ascii_uppercase().contains("DELAYED");
        let configured = if cfg!(windows) {
            match start {
                4 => configure_windows_service(name, 4, false),
                3 => configure_windows_service(name, 3, false),
                2 if delayed => configure_windows_service(name, 2, true),
                _ => configure_windows_service(name, 2, false),
            }
        } else {
            CommandResult::fail(1, "", "windows service ops require Windows", None)
        };
        if configured.exit_code != 0 {
            return configured;
        }
        if cfg!(windows) {
            let upper = snapshot.value.to_ascii_uppercase();
            if upper.contains("STATE RUNNING") {
                let started = run_argv(&windows_system32("sc.exe"), &["start", name], TIMEOUT);
                if started.exit_code != 0
                    && !started.stdout.to_ascii_uppercase().contains("RUNNING")
                {
                    let query = run_argv(&windows_system32("sc.exe"), &["query", name], TIMEOUT);
                    if !query.stdout.to_ascii_uppercase().contains("RUNNING") {
                        return started;
                    }
                }
            }
            if upper.contains("STATE STOPPED") {
                let stopped = run_argv(&windows_system32("sc.exe"), &["stop", name], TIMEOUT);
                if stopped.exit_code != 0 {
                    let query = run_argv(&windows_system32("sc.exe"), &["query", name], TIMEOUT);
                    let text = query.stdout.to_ascii_uppercase();
                    if text.contains("RUNNING") || text.contains("START_PENDING") {
                        return stopped;
                    }
                }
            }
        }
        return configured;
    }
    let mut parts = snapshot.value.split('|');
    let unit = parts.next().unwrap_or("");
    let active = parts.next().unwrap_or("");
    let result = match unit {
        "enabled" | "enabled-runtime" => apply_service(manager, name, "enable"),
        "disabled" => apply_service(manager, name, "disable"),
        "masked" => run_argv("systemctl", &["mask", name], TIMEOUT),
        // static, indirect, generated: do not rewrite the unit file state.
        _ => CommandResult::ok(format!("left unit state {unit}")),
    };
    if result.exit_code != 0 {
        return result;
    }
    if active == "active" {
        run_argv("systemctl", &["start", name], TIMEOUT)
    } else if active == "inactive" || active == "failed" {
        run_argv("systemctl", &["stop", name], TIMEOUT)
    } else {
        result
    }
}

fn run_windows_command(command: &str) -> CommandResult {
    let timeout = if command.to_ascii_lowercase().contains("dism") {
        Duration::from_secs(300)
    } else {
        TIMEOUT
    };
    let mut result = run_shell(command, timeout);
    if command.to_ascii_lowercase().contains("dism") && matches!(result.exit_code, 3010 | 1641) {
        result.exit_code = 0;
    }
    result
}

fn configure_windows_service(name: &str, start: u32, delayed: bool) -> CommandResult {
    let sc = windows_system32("sc.exe");
    let configured = match (start, delayed) {
        (4, _) => run_argv(&sc, &["config", name, "start=", "disabled"], TIMEOUT),
        (3, _) => run_argv(&sc, &["config", name, "start=", "demand"], TIMEOUT),
        (2, true) => run_argv(&sc, &["config", name, "start=", "delayed-auto"], TIMEOUT),
        _ => run_argv(&sc, &["config", name, "start=", "auto"], TIMEOUT),
    };
    if configured.exit_code == 0 || !cfg!(windows) {
        return configured;
    }
    let blob = format!("{} {}", configured.stdout, configured.stderr).to_ascii_lowercase();
    if !blob.contains("access is denied") && !blob.contains("failed 5") {
        return configured;
    }
    let reg = windows_system32("reg.exe");
    let path = format!(r"HKLM\SYSTEM\CurrentControlSet\Services\{name}");
    let start_text = start.to_string();
    let written = run_argv(
        &reg,
        &[
            "add",
            &path,
            "/v",
            "Start",
            "/t",
            "REG_DWORD",
            "/d",
            &start_text,
            "/f",
        ],
        TIMEOUT,
    );
    if written.exit_code != 0 {
        return written;
    }
    if delayed {
        let _ = run_argv(
            &reg,
            &[
                "add",
                &path,
                "/v",
                "DelayedAutostart",
                "/t",
                "REG_DWORD",
                "/d",
                "1",
                "/f",
            ],
            TIMEOUT,
        );
    }
    written
}

fn windows_start_type(text: &str) -> u32 {
    for line in text.lines() {
        let upper = line.to_ascii_uppercase();
        if upper.contains("START_TYPE") {
            for token in line.split_whitespace() {
                if let Ok(n) = token.parse::<u32>() {
                    return n;
                }
            }
        }
    }
    2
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
    let result = run_argv(&sch, &["/Query", "/TN", name, "/XML"], TIMEOUT);
    let enabled = result.stdout.contains("<Enabled>true</Enabled>")
        || result.stdout.contains("<Enabled>True</Enabled>");
    Ok(Snapshot {
        kind: "scheduled_task".into(),
        existed: result.exit_code == 0,
        value: if enabled {
            "enabled".into()
        } else {
            "disabled".into()
        },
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
