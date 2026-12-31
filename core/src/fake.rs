use crate::backend::Backend;
use crate::engine::CommandResult;
use crate::error::Result;
use crate::ops::{Op, Snapshot};
use std::collections::HashMap;

#[derive(Default)]
pub struct FakeBackend {
    pub registry: HashMap<String, (String, String)>,
    pub defaults: HashMap<String, (String, String)>,
    pub gsettings: HashMap<String, String>,
    pub sysctl: HashMap<String, String>,
    pub files: HashMap<String, String>,
    pub services: HashMap<String, String>,
    pub tasks: HashMap<String, bool>,
}

impl FakeBackend {
    fn reg_key(path: &str, name: &str) -> String {
        format!("{path}::{name}")
    }
    fn def_key(domain: &str, key: &str) -> String {
        format!("{domain}::{key}")
    }
    fn gs_key(schema: &str, key: &str) -> String {
        format!("{schema}::{key}")
    }
}

impl Backend for FakeBackend {
    fn capture(&mut self, op: &Op) -> Result<Snapshot> {
        Ok(match op {
            Op::Registry { path, name, .. } | Op::RegistryDelete { path, name } => {
                match self.registry.get(&Self::reg_key(path, name)) {
                    Some((ty, value)) => Snapshot {
                        kind: "registry".into(),
                        existed: true,
                        value: value.clone(),
                        value_type: ty.clone(),
                        extra: format!("{path}|{name}"),
                    },
                    None => Snapshot {
                        kind: "registry".into(),
                        existed: false,
                        extra: format!("{path}|{name}"),
                        ..Snapshot::default()
                    },
                }
            }
            Op::Defaults { domain, key, .. } | Op::DefaultsDelete { domain, key, .. } => {
                match self.defaults.get(&Self::def_key(domain, key)) {
                    Some((ty, value)) => Snapshot {
                        kind: "defaults".into(),
                        existed: true,
                        value: value.clone(),
                        value_type: ty.clone(),
                        extra: format!("{domain}|{key}"),
                    },
                    None => Snapshot {
                        kind: "defaults".into(),
                        existed: false,
                        extra: format!("{domain}|{key}"),
                        ..Snapshot::default()
                    },
                }
            }
            Op::Gsettings { schema, key, .. } | Op::GsettingsReset { schema, key } => {
                match self.gsettings.get(&Self::gs_key(schema, key)) {
                    Some(value) => Snapshot {
                        kind: "gsettings".into(),
                        existed: true,
                        value: value.clone(),
                        extra: format!("{schema}|{key}"),
                        ..Snapshot::default()
                    },
                    None => Snapshot {
                        kind: "gsettings".into(),
                        existed: false,
                        extra: format!("{schema}|{key}"),
                        ..Snapshot::default()
                    },
                }
            }
            Op::Sysctl { key, persist, .. } => {
                let runtime = self.sysctl.get(key).cloned().unwrap_or_default();
                let file_existed = persist
                    .as_ref()
                    .map(|p| self.files.contains_key(p))
                    .unwrap_or(false);
                let file_contents = persist
                    .as_ref()
                    .and_then(|p| self.files.get(p).cloned())
                    .unwrap_or_default();
                Snapshot {
                    kind: "sysctl".into(),
                    existed: !runtime.is_empty() || file_existed,
                    value: runtime,
                    extra: file_contents,
                    value_type: persist.clone().unwrap_or_default(),
                }
            }
            Op::FileWrite { path, .. } | Op::FileDelete { path } | Op::MarkerBlock { path, .. } => {
                match self.files.get(path) {
                    Some(contents) => Snapshot {
                        kind: "file".into(),
                        existed: true,
                        value: contents.clone(),
                        extra: path.clone(),
                        ..Snapshot::default()
                    },
                    None => Snapshot {
                        kind: "file".into(),
                        existed: false,
                        extra: path.clone(),
                        ..Snapshot::default()
                    },
                }
            }
            Op::Service { name, manager, .. } => Snapshot {
                kind: "service".into(),
                existed: self.services.contains_key(name),
                value: self.services.get(name).cloned().unwrap_or_default(),
                extra: manager.clone(),
                ..Snapshot::default()
            },
            Op::ScheduledTask { name, .. } => Snapshot {
                kind: "scheduled_task".into(),
                existed: self.tasks.contains_key(name),
                value: self
                    .tasks
                    .get(name)
                    .map(|en| if *en { "enabled" } else { "disabled" }.to_string())
                    .unwrap_or_default(),
                extra: name.clone(),
                ..Snapshot::default()
            },
            Op::Killall { name } => Snapshot {
                kind: "killall".into(),
                existed: true,
                extra: name.clone(),
                ..Snapshot::default()
            },
            Op::Command { check, apply, .. } => Snapshot {
                kind: "command".into(),
                existed: true,
                value: check.clone(),
                extra: apply.clone(),
                ..Snapshot::default()
            },
        })
    }

    fn apply(&mut self, op: &Op) -> Result<CommandResult> {
        match op {
            Op::Registry {
                path,
                name,
                reg_type,
                value,
            } => {
                self.registry
                    .insert(Self::reg_key(path, name), (reg_type.clone(), value.clone()));
                Ok(CommandResult::ok(format!("{name} {reg_type} {value}")))
            }
            Op::RegistryDelete { path, name } => {
                self.registry.remove(&Self::reg_key(path, name));
                Ok(CommandResult::ok("deleted"))
            }
            Op::Defaults {
                domain,
                key,
                value_type,
                value,
                ..
            } => {
                self.defaults.insert(
                    Self::def_key(domain, key),
                    (value_type.clone(), value.clone()),
                );
                Ok(CommandResult::ok(value.clone()))
            }
            Op::DefaultsDelete { domain, key, .. } => {
                self.defaults.remove(&Self::def_key(domain, key));
                Ok(CommandResult::ok("deleted"))
            }
            Op::Gsettings { schema, key, value } => {
                self.gsettings
                    .insert(Self::gs_key(schema, key), value.clone());
                Ok(CommandResult::ok(value.clone()))
            }
            Op::GsettingsReset { schema, key } => {
                self.gsettings.remove(&Self::gs_key(schema, key));
                Ok(CommandResult::ok("reset"))
            }
            Op::Sysctl {
                key,
                value,
                persist,
            } => {
                self.sysctl.insert(key.clone(), value.clone());
                if let Some(path) = persist {
                    self.files
                        .insert(path.clone(), format!("{key} = {value}\n"));
                }
                Ok(CommandResult::ok(value.clone()))
            }
            Op::FileWrite { path, contents, .. } => {
                self.files.insert(path.clone(), contents.clone());
                Ok(CommandResult::ok(path.clone()))
            }
            Op::FileDelete { path } => {
                self.files.remove(path);
                Ok(CommandResult::ok("deleted"))
            }
            Op::MarkerBlock {
                path,
                start,
                end,
                lines,
            } => {
                let current = self.files.get(path).cloned().unwrap_or_default();
                let stripped = strip_block(&current, start, end);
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
                self.files.insert(path.clone(), next);
                Ok(CommandResult::ok("marker applied"))
            }
            Op::Service { name, action, .. } => {
                self.services.insert(name.clone(), action.clone());
                Ok(CommandResult::ok(action.clone()))
            }
            Op::ScheduledTask { name, enable } => {
                self.tasks.insert(name.clone(), *enable);
                Ok(CommandResult::ok(if *enable {
                    "enabled"
                } else {
                    "disabled"
                }))
            }
            Op::Killall { name } => Ok(CommandResult::ok(format!("killall {name}"))),
            Op::Command { apply, .. } => {
                if apply == "false" || apply.starts_with("fail:") {
                    Ok(CommandResult::fail(1, "", "forced fake failure", None))
                } else {
                    Ok(CommandResult::ok(apply.clone()))
                }
            }
        }
    }

    fn restore(&mut self, op: &Op, snapshot: &Snapshot) -> Result<CommandResult> {
        match op {
            Op::Registry { path, name, .. } | Op::RegistryDelete { path, name } => {
                if snapshot.existed {
                    self.registry.insert(
                        Self::reg_key(path, name),
                        (snapshot.value_type.clone(), snapshot.value.clone()),
                    );
                    Ok(CommandResult::ok(snapshot.value.clone()))
                } else {
                    self.registry.remove(&Self::reg_key(path, name));
                    Ok(CommandResult::ok("deleted missing key"))
                }
            }
            Op::Defaults { domain, key, .. } | Op::DefaultsDelete { domain, key, .. } => {
                if snapshot.existed {
                    self.defaults.insert(
                        Self::def_key(domain, key),
                        (snapshot.value_type.clone(), snapshot.value.clone()),
                    );
                    Ok(CommandResult::ok(snapshot.value.clone()))
                } else {
                    self.defaults.remove(&Self::def_key(domain, key));
                    Ok(CommandResult::ok("defaults delete"))
                }
            }
            Op::Gsettings { schema, key, .. } | Op::GsettingsReset { schema, key } => {
                if snapshot.existed {
                    self.gsettings
                        .insert(Self::gs_key(schema, key), snapshot.value.clone());
                    Ok(CommandResult::ok(snapshot.value.clone()))
                } else {
                    self.gsettings.remove(&Self::gs_key(schema, key));
                    Ok(CommandResult::ok("gsettings reset"))
                }
            }
            Op::Sysctl { key, persist, .. } => {
                if !snapshot.value.is_empty() {
                    self.sysctl.insert(key.clone(), snapshot.value.clone());
                }
                if let Some(path) = persist {
                    if snapshot.extra.is_empty() {
                        self.files.remove(path);
                    } else {
                        self.files.insert(path.clone(), snapshot.extra.clone());
                    }
                }
                Ok(CommandResult::ok(snapshot.value.clone()))
            }
            Op::FileWrite { path, .. } | Op::FileDelete { path } | Op::MarkerBlock { path, .. } => {
                if snapshot.existed {
                    self.files.insert(path.clone(), snapshot.value.clone());
                } else {
                    self.files.remove(path);
                }
                Ok(CommandResult::ok("file restored"))
            }
            Op::Service { name, .. } => {
                if snapshot.existed {
                    self.services.insert(name.clone(), snapshot.value.clone());
                } else {
                    self.services.remove(name);
                }
                Ok(CommandResult::ok("service restored"))
            }
            Op::ScheduledTask { name, .. } => {
                if snapshot.value == "enabled" {
                    self.tasks.insert(name.clone(), true);
                } else if snapshot.existed {
                    self.tasks.insert(name.clone(), false);
                }
                Ok(CommandResult::ok("task restored"))
            }
            Op::Killall { .. } => Ok(CommandResult::ok("noop")),
            Op::Command { undo, .. } => Ok(CommandResult::ok(undo.clone())),
        }
    }

    fn status(&mut self, op: &Op) -> Result<CommandResult> {
        self.capture(op).map(|snap| {
            let mut result = CommandResult::ok(if snap.value.is_empty() {
                snap.extra.clone()
            } else {
                snap.value.clone()
            });
            if let Op::MarkerBlock { path, start, .. } = op {
                result.stdout = self.files.get(path).cloned().unwrap_or_default();
                if result.stdout.contains(start) {
                    result.status = Some("applied".into());
                }
            }
            result
        })
    }

    fn preview_apply(&self, op: &Op) -> String {
        op.summary()
    }

    fn preview_restore(&self, op: &Op, snapshot: Option<&Snapshot>) -> String {
        match snapshot {
            Some(snap) if !snap.existed => format!("restore-missing {}", op.summary()),
            Some(snap) => format!("restore {} -> {}", op.summary(), snap.value),
            None => format!("restore-fallback {}", op.summary()),
        }
    }
}

fn strip_block(text: &str, start: &str, end: &str) -> String {
    let mut out = Vec::new();
    let mut skip = false;
    for line in text.lines() {
        if line.trim() == start {
            skip = true;
            continue;
        }
        if line.trim() == end {
            skip = false;
            continue;
        }
        if !skip {
            out.push(line);
        }
    }
    let mut joined = out.join("\n");
    if !joined.is_empty() {
        joined.push('\n');
    }
    joined
}
