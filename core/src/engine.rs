use crate::backend::Backend;
use crate::baseline::{self, Baseline};
use crate::catalog::{Catalog, Tweak};
use crate::error::{Error, Result};
use crate::ops::{Op, Snapshot};
use crate::osinfo::OsProfile;
use crate::paths::{self, Trust};
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CommandResult {
    #[serde(rename = "tweakId")]
    pub tweak_id: String,
    pub op: String,
    #[serde(rename = "exitCode")]
    pub exit_code: i32,
    pub stdout: String,
    pub stderr: String,
    #[serde(rename = "exceptionType", skip_serializing_if = "Option::is_none")]
    pub exception_type: Option<String>,
    #[serde(rename = "dryRun", default)]
    pub dry_run: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub status: Option<String>,
}

impl CommandResult {
    pub fn ok(stdout: impl Into<String>) -> Self {
        Self {
            tweak_id: String::new(),
            op: String::new(),
            exit_code: 0,
            stdout: stdout.into(),
            stderr: String::new(),
            exception_type: None,
            dry_run: false,
            status: None,
        }
    }

    pub fn fail(code: i32, stdout: &str, stderr: &str, exception: Option<String>) -> Self {
        Self {
            tweak_id: String::new(),
            op: String::new(),
            exit_code: code,
            stdout: stdout.into(),
            stderr: stderr.into(),
            exception_type: exception,
            dry_run: false,
            status: None,
        }
    }
}

#[derive(Debug, Clone)]
pub struct EngineOptions {
    pub catalog_dir: PathBuf,
    pub data_dir: PathBuf,
    pub os_name: String,
    pub privileged: bool,
    pub trust: Trust,
    pub dry_run_creates_nothing: bool,
}

pub struct Engine<B: Backend> {
    pub catalog: Catalog,
    pub data_dir: PathBuf,
    pub profile: OsProfile,
    pub privileged: bool,
    backend: B,
}

impl<B: Backend> Engine<B> {
    pub fn new(options: EngineOptions, backend: B, profile: OsProfile) -> Result<Self> {
        let catalog = Catalog::load(&options.catalog_dir, &options.os_name)?;
        Ok(Self {
            catalog,
            data_dir: options.data_dir,
            profile,
            privileged: options.privileged,
            backend,
        })
    }

    pub fn apply_one(&mut self, id: &str, op: &str, dry_run: bool) -> CommandResult {
        match self.apply_one_inner(id, op, dry_run) {
            Ok(result) => result,
            Err(err) => {
                let code = match err {
                    Error::UnknownId(_) => 2,
                    Error::NotReversible(_) | Error::Gated { .. } | Error::RawNotAllowed(_) => 4,
                    Error::NeedsAdmin(_) => 5,
                    _ => 1,
                };
                CommandResult {
                    tweak_id: id.to_string(),
                    op: op.to_string(),
                    exit_code: code,
                    stdout: String::new(),
                    stderr: err.to_string(),
                    exception_type: Some("EngineError".into()),
                    dry_run,
                    status: None,
                }
            }
        }
    }

    fn apply_one_inner(&mut self, id: &str, op: &str, dry_run: bool) -> Result<CommandResult> {
        let tweak = self.catalog.get(id)?.clone();
        if op == "restore" && !tweak.reversible {
            return Err(Error::NotReversible(id.to_string()));
        }
        if op == "apply" && !self.profile.matches(&tweak.applies_to) {
            return Err(Error::Gated {
                id: id.to_string(),
                profile: self.profile.tags.join(","),
            });
        }
        if tweak.requires_admin && !self.privileged && op != "status" && !dry_run {
            return Err(Error::NeedsAdmin(id.to_string()));
        }
        let ops = tweak.effective_ops()?;
        match op {
            "status" => self.status_tweak(&tweak, &ops),
            "apply" => self.apply_tweak(&tweak, &ops, dry_run),
            "restore" => self.restore_tweak(&tweak, &ops, dry_run),
            other => Err(Error::msg(format!("unknown op {other}"))),
        }
    }

    fn apply_tweak(&mut self, tweak: &Tweak, ops: &[Op], dry_run: bool) -> Result<CommandResult> {
        if dry_run {
            let preview = ops
                .iter()
                .map(|op| self.backend.preview_apply(op))
                .collect::<Vec<_>>()
                .join("\n");
            return Ok(CommandResult {
                tweak_id: tweak.id.clone(),
                op: "apply".into(),
                exit_code: 0,
                stdout: preview,
                stderr: String::new(),
                exception_type: None,
                dry_run: true,
                status: None,
            });
        }
        self.capture_baseline(tweak, ops)?;
        let mut stdout = String::new();
        for op in ops {
            let result = self.backend.apply(op)?;
            if result.exit_code != 0 {
                return Ok(CommandResult {
                    tweak_id: tweak.id.clone(),
                    op: "apply".into(),
                    exit_code: result.exit_code,
                    stdout: result.stdout,
                    stderr: result.stderr,
                    exception_type: result.exception_type,
                    dry_run: false,
                    status: None,
                });
            }
            stdout.push_str(&result.stdout);
        }
        if let Some(expected) = tweak.check_applied.as_deref() {
            if !expected.is_empty() {
                let status = self.status_tweak(tweak, ops)?;
                if status.status.as_deref() != Some("applied")
                    && !status
                        .stdout
                        .to_lowercase()
                        .contains(&expected.to_lowercase())
                {
                    return Ok(CommandResult {
                        tweak_id: tweak.id.clone(),
                        op: "apply".into(),
                        exit_code: 3,
                        stdout,
                        stderr: "state did not match expected value".into(),
                        exception_type: None,
                        dry_run: false,
                        status: Some("idle".into()),
                    });
                }
            }
        }
        self.log(tweak.id.as_str(), "apply", 0, &stdout, "")?;
        Ok(CommandResult {
            tweak_id: tweak.id.clone(),
            op: "apply".into(),
            exit_code: 0,
            stdout,
            stderr: String::new(),
            exception_type: None,
            dry_run: false,
            status: Some("applied".into()),
        })
    }

    fn restore_tweak(&mut self, tweak: &Tweak, ops: &[Op], dry_run: bool) -> Result<CommandResult> {
        let baseline = if dry_run {
            baseline::load_if_present(&self.data_dir)?
        } else {
            baseline::load_if_present(&self.data_dir)?
        };
        let saved = baseline
            .as_ref()
            .and_then(|b| b.tweaks.get(&tweak.id))
            .cloned();
        if dry_run {
            let preview = ops
                .iter()
                .rev()
                .enumerate()
                .map(|(idx, op)| {
                    let snap = saved.as_ref().and_then(|s| s.ops.get(ops.len() - 1 - idx));
                    self.backend.preview_restore(op, snap)
                })
                .collect::<Vec<_>>()
                .join("\n");
            return Ok(CommandResult {
                tweak_id: tweak.id.clone(),
                op: "restore".into(),
                exit_code: 0,
                stdout: preview,
                stderr: String::new(),
                exception_type: None,
                dry_run: true,
                status: None,
            });
        }
        let mut stdout = String::new();
        for (idx, op) in ops.iter().enumerate().rev() {
            let snap = saved.as_ref().and_then(|s| s.ops.get(idx));
            let result = if let Some(snapshot) = snap {
                self.backend.restore(op, snapshot)?
            } else if let Op::Command { undo, .. } = op {
                if undo.is_empty() || undo == "supertweaker-baseline-restore" {
                    return Err(Error::msg(format!(
                        "baseline missing for restore of {}",
                        tweak.id
                    )));
                }
                self.backend.apply(&Op::Command {
                    apply: undo.clone(),
                    undo: String::new(),
                    check: tweak.check.clone(),
                    raw: true,
                })?
            } else {
                return Err(Error::msg(format!(
                    "baseline missing for restore of {}",
                    tweak.id
                )));
            };
            if result.exit_code != 0 {
                return Ok(CommandResult {
                    tweak_id: tweak.id.clone(),
                    op: "restore".into(),
                    exit_code: result.exit_code,
                    stdout: result.stdout,
                    stderr: result.stderr,
                    exception_type: result.exception_type,
                    dry_run: false,
                    status: None,
                });
            }
            stdout.push_str(&result.stdout);
        }
        self.log(&tweak.id, "restore", 0, &stdout, "")?;
        Ok(CommandResult {
            tweak_id: tweak.id.clone(),
            op: "restore".into(),
            exit_code: 0,
            stdout,
            stderr: String::new(),
            exception_type: None,
            dry_run: false,
            status: Some("idle".into()),
        })
    }

    fn status_tweak(&mut self, tweak: &Tweak, ops: &[Op]) -> Result<CommandResult> {
        let mut stdout = String::new();
        let mut applied = true;
        for op in ops {
            let result = self.backend.status(op)?;
            stdout.push_str(&result.stdout);
            if !stdout_matches(tweak, op, &result) {
                applied = false;
            }
        }
        Ok(CommandResult {
            tweak_id: tweak.id.clone(),
            op: "status".into(),
            exit_code: 0,
            stdout,
            stderr: String::new(),
            exception_type: None,
            dry_run: false,
            status: Some(if applied { "applied" } else { "idle" }.into()),
        })
    }

    fn capture_baseline(&mut self, tweak: &Tweak, ops: &[Op]) -> Result<()> {
        paths::ensure_dir(&self.data_dir)?;
        let mut baseline = baseline::load_or_new(&self.data_dir, &self.catalog.os_name)?;
        if baseline.tweaks.contains_key(&tweak.id) {
            return Ok(());
        }
        let mut snaps = Vec::new();
        for op in ops {
            snaps.push(self.backend.capture(op)?);
        }
        baseline.tweaks.insert(
            tweak.id.clone(),
            baseline::TweakBaseline {
                check: tweak.check.clone(),
                ops: snaps,
            },
        );
        baseline::save(&self.data_dir, &baseline)?;
        Ok(())
    }

    fn log(&self, id: &str, op: &str, code: i32, stdout: &str, stderr: &str) -> Result<()> {
        paths::ensure_dir(&self.data_dir.join("logs"))?;
        let line = serde_json::json!({
            "tweakId": id,
            "op": op,
            "exitCode": code,
            "stdout": stdout,
            "stderr": stderr,
        });
        use std::io::Write;
        let mut file = fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(self.data_dir.join("logs/execution.jsonl"))?;
        writeln!(file, "{line}")?;
        Ok(())
    }

    pub fn backend_mut(&mut self) -> &mut B {
        &mut self.backend
    }
}

fn stdout_matches(tweak: &Tweak, op: &Op, result: &CommandResult) -> bool {
    if let Some(expected) = tweak.check_applied.as_deref() {
        if !expected.is_empty() && values_match(&result.stdout, expected) {
            return true;
        }
        if !expected.is_empty() {
            // Fall through to typed comparisons; catalog expected strings are often hex.
        }
    }
    match op {
        Op::Registry { value, .. } => values_match(&result.stdout, value),
        Op::Defaults { value, .. } => values_match(&result.stdout, value),
        Op::Gsettings { value, .. } => values_match(&result.stdout, value),
        Op::Sysctl { value, .. } => values_match(&result.stdout, value),
        Op::MarkerBlock { start, .. } => result.stdout.contains(start),
        _ => result.exit_code == 0,
    }
}

fn values_match(stdout: &str, expected: &str) -> bool {
    let left = stdout
        .trim()
        .trim_matches('\'')
        .trim_matches('"')
        .to_lowercase();
    let right = expected
        .trim()
        .trim_matches('\'')
        .trim_matches('"')
        .to_lowercase();
    if left.contains(&right) || right.contains(&left) && !left.is_empty() {
        return true;
    }
    if let (Some(a), Some(b)) = (parse_num(&left), parse_num(&right)) {
        return a == b;
    }
    if left == "1" && (right == "true" || right == "yes") {
        return true;
    }
    if left == "0" && (right == "false" || right == "no") {
        return true;
    }
    if right == "1" && (left == "true" || left == "yes") {
        return true;
    }
    if right == "0" && (left == "false" || left == "no") {
        return true;
    }
    false
}

fn parse_num(value: &str) -> Option<u64> {
    let token = value
        .split_whitespace()
        .find(|part| part.starts_with("0x") || part.chars().all(|c| c.is_ascii_digit()))
        .unwrap_or(value);
    if let Some(hex) = token.strip_prefix("0x") {
        u64::from_str_radix(hex, 16).ok()
    } else {
        token.parse().ok()
    }
}

pub fn open_native(privileged: bool) -> Result<Engine<crate::native::NativeBackend>> {
    let os_name = crate::osinfo::current_os_name().to_string();
    let trust = if privileged {
        Trust::Privileged
    } else {
        Trust::User
    };
    let catalog_dir = paths::find_catalog_dir(&os_name, trust)?;
    let data_dir = paths::data_dir(privileged);
    let profile = OsProfile::detect();
    Engine::new(
        EngineOptions {
            catalog_dir,
            data_dir,
            os_name,
            privileged,
            trust,
            dry_run_creates_nothing: true,
        },
        crate::native::NativeBackend::new(privileged),
        profile,
    )
}

pub fn open_fake(
    catalog_dir: PathBuf,
    data_dir: PathBuf,
    os_name: &str,
    privileged: bool,
) -> Result<Engine<crate::fake::FakeBackend>> {
    let mut profile = OsProfile {
        os_name: os_name.to_string(),
        tags: vec![os_name.to_string()],
        label: os_name.to_string(),
    };
    match os_name {
        "windows" => {
            profile.tags.extend(["win10".into(), "win11".into()]);
        }
        "macos" => {
            profile.tags.extend([
                "macos13".into(),
                "macos14".into(),
                "macos15".into(),
                "macos16".into(),
            ]);
        }
        _ => {
            profile.tags.extend([
                "ubuntu".into(),
                "debian".into(),
                "fedora".into(),
                "arch".into(),
                "mint".into(),
                "gnome".into(),
                "kde".into(),
            ]);
        }
    }
    Engine::new(
        EngineOptions {
            catalog_dir,
            data_dir,
            os_name: os_name.to_string(),
            privileged,
            trust: Trust::User,
            dry_run_creates_nothing: true,
        },
        crate::fake::FakeBackend::default(),
        profile,
    )
}

// silence unused import if Baseline is only used via module
#[allow(dead_code)]
fn _keep_baseline_ty(_: Baseline, _: Snapshot) {}
