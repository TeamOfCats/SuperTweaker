use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum Op {
    Registry {
        path: String,
        name: String,
        #[serde(rename = "type")]
        reg_type: String,
        value: String,
    },
    RegistryDelete {
        path: String,
        #[serde(default)]
        name: String,
    },
    Defaults {
        domain: String,
        key: String,
        #[serde(rename = "type")]
        value_type: String,
        value: String,
        #[serde(default)]
        killall: Vec<String>,
    },
    DefaultsDelete {
        domain: String,
        key: String,
        #[serde(default)]
        killall: Vec<String>,
    },
    Sysctl {
        key: String,
        value: String,
        #[serde(default)]
        persist: Option<String>,
    },
    Gsettings {
        schema: String,
        key: String,
        value: String,
    },
    GsettingsReset {
        schema: String,
        key: String,
    },
    FileWrite {
        path: String,
        contents: String,
        #[serde(default = "default_mode")]
        mode: u32,
    },
    FileDelete {
        path: String,
    },
    MarkerBlock {
        path: String,
        start: String,
        end: String,
        lines: Vec<String>,
    },
    Service {
        manager: String,
        name: String,
        action: String,
    },
    ScheduledTask {
        name: String,
        enable: bool,
    },
    Killall {
        name: String,
    },
    Command {
        apply: String,
        #[serde(default)]
        undo: String,
        #[serde(default)]
        check: String,
        #[serde(default)]
        raw: bool,
    },
}

fn default_mode() -> u32 {
    0o644
}

impl Op {
    pub fn is_raw(&self) -> bool {
        matches!(self, Op::Command { raw: true, .. } | Op::Command { .. })
    }

    pub fn summary(&self) -> String {
        match self {
            Op::Registry {
                path,
                name,
                reg_type,
                value,
            } => format!("registry {path} {name} {reg_type}={value}"),
            Op::RegistryDelete { path, name } => format!("registry-delete {path} {name}"),
            Op::Defaults {
                domain,
                key,
                value_type,
                value,
                ..
            } => format!("defaults {domain} {key} {value_type}={value}"),
            Op::DefaultsDelete { domain, key, .. } => format!("defaults-delete {domain} {key}"),
            Op::Sysctl {
                key,
                value,
                persist,
            } => match persist {
                Some(file) => format!("sysctl {key}={value} persist {file}"),
                None => format!("sysctl {key}={value}"),
            },
            Op::Gsettings { schema, key, value } => format!("gsettings {schema} {key}={value}"),
            Op::GsettingsReset { schema, key } => format!("gsettings-reset {schema} {key}"),
            Op::FileWrite { path, .. } => format!("file-write {path}"),
            Op::FileDelete { path } => format!("file-delete {path}"),
            Op::MarkerBlock { path, start, .. } => format!("marker-block {path} {start}"),
            Op::Service {
                manager,
                name,
                action,
            } => format!("service {manager} {name} {action}"),
            Op::ScheduledTask { name, enable } => {
                format!("scheduled-task {name} enable={enable}")
            }
            Op::Killall { name } => format!("killall {name}"),
            Op::Command { apply, .. } => format!("command {apply}"),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, Default)]
pub struct Snapshot {
    pub kind: String,
    pub existed: bool,
    #[serde(default)]
    pub value: String,
    #[serde(default)]
    pub value_type: String,
    #[serde(default)]
    pub extra: String,
}
