use crate::catalog::Tweak;
use crate::error::{Error, Result};
use crate::ops::Op;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Shell {
    Bash,
    Zsh,
    Ps1,
    Bat,
}

impl Shell {
    pub fn parse(name: &str) -> Result<Self> {
        match name {
            "bash" | "sh" => Ok(Self::Bash),
            "zsh" => Ok(Self::Zsh),
            "ps1" | "powershell" => Ok(Self::Ps1),
            "bat" | "cmd" => Ok(Self::Bat),
            other => Err(Error::msg(format!("unknown shell {other}"))),
        }
    }

    pub fn extension(self) -> &'static str {
        match self {
            Self::Bash | Self::Zsh => "sh",
            Self::Ps1 => "ps1",
            Self::Bat => "bat",
        }
    }
}

pub fn render(tweaks: &[Tweak], os_name: &str, shell: Shell) -> Result<String> {
    match shell {
        Shell::Bash | Shell::Zsh => Ok(render_unix(tweaks, os_name, shell)),
        Shell::Ps1 => Ok(render_ps1(tweaks, os_name)),
        Shell::Bat => Ok(render_bat(tweaks, os_name)),
    }
}

pub fn encode_script(text: &str, shell: Shell) -> Vec<u8> {
    match shell {
        Shell::Ps1 => {
            let mut out = vec![0xEF, 0xBB, 0xBF];
            out.extend(crlf(text).into_bytes());
            out
        }
        Shell::Bat => crlf(text).into_bytes(),
        Shell::Bash | Shell::Zsh => lf(text).into_bytes(),
    }
}

fn lf(text: &str) -> String {
    let mut body = text.replace("\r\n", "\n");
    if !body.ends_with('\n') {
        body.push('\n');
    }
    body
}

fn crlf(text: &str) -> String {
    let mut body = lf(text).replace('\n', "\r\n");
    if !body.ends_with("\r\n") {
        body.push_str("\r\n");
    }
    body
}

fn render_unix(tweaks: &[Tweak], os_name: &str, shell: Shell) -> String {
    let shebang = if shell == Shell::Zsh {
        "#!/usr/bin/env zsh"
    } else {
        "#!/usr/bin/env bash"
    };
    let mut out = String::new();
    out.push_str(shebang);
    out.push('\n');
    out.push_str("# SuperTweaker 4.0 export. Generated from declarative ops where possible.\n");
    out.push_str("# Usage: ./supertweaker-export.sh apply|revert [--dry-run]\n");
    out.push_str("set -euo pipefail\n");
    out.push_str("op=\"${1:-apply}\"\n");
    out.push_str("dry=0\n");
    out.push_str(
        "if [[ \"${2:-}\" == \"--dry-run\" || \"${1:-}\" == \"--dry-run\" ]]; then dry=1; fi\n",
    );
    out.push_str("if [[ \"$op\" == \"--dry-run\" ]]; then op=apply; fi\n");
    let needs_root = tweaks.iter().any(|t| t.requires_admin);
    if needs_root {
        out.push_str("if [[ \"${EUID}\" -ne 0 && \"$dry\" -eq 0 && \"$op\" != \"status\" ]]; then echo \"root required\" >&2; exit 1; fi\n");
    }
    out.push_str(
        "run() { if [[ \"$dry\" -eq 1 ]]; then printf '%s\\n' \"$*\"; else eval \"$*\"; fi; }\n",
    );
    out.push_str("if [[ \"$op\" == \"apply\" ]]; then\n");
    for tweak in tweaks {
        out.push_str(&format!(
            "  echo {}\n",
            sh_quote(&format!("apply {}", tweak.id))
        ));
        for line in unix_apply_lines(tweak, os_name) {
            out.push_str(&format!("  run {}\n", sh_quote(&line)));
        }
    }
    out.push_str("elif [[ \"$op\" == \"revert\" || \"$op\" == \"restore\" ]]; then\n");
    for tweak in tweaks.iter().rev() {
        if !tweak.reversible {
            out.push_str(&format!(
                "  echo {}\n",
                sh_quote(&format!("skip irreversible {}", tweak.id))
            ));
            continue;
        }
        out.push_str(&format!(
            "  echo {}\n",
            sh_quote(&format!("revert {}", tweak.id))
        ));
        for line in unix_restore_lines(tweak, os_name) {
            out.push_str(&format!("  run {}\n", sh_quote(&line)));
        }
    }
    out.push_str("else\n  echo \"usage: apply|revert [--dry-run]\" >&2\n  exit 2\nfi\n");
    out
}

fn render_ps1(tweaks: &[Tweak], os_name: &str) -> String {
    let mut out = String::new();
    if tweaks.iter().any(|t| t.requires_admin) {
        out.push_str("#Requires -RunAsAdministrator\n");
    }
    out.push_str("# SuperTweaker 4.0 export\n");
    out.push_str("param([switch]$Revert, [switch]$DryRun)\n");
    out.push_str("$ErrorActionPreference = 'Stop'\n");
    out.push_str("function Invoke-St([string]$File, [string[]]$Args) {\n");
    out.push_str("  if ($DryRun) { Write-Output (\"$File \" + ($Args -join ' ')); return }\n");
    out.push_str("  & $File @Args\n");
    out.push_str("  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\n");
    out.push_str("}\n");
    out.push_str("if (-not $Revert) {\n");
    for tweak in tweaks {
        out.push_str(&format!(
            "  Write-Output {}\n",
            ps_quote(&format!("apply {}", tweak.id))
        ));
        for (file, args) in win_apply_calls(tweak, os_name) {
            out.push_str(&format!(
                "  Invoke-St {} @({})\n",
                ps_quote(&file),
                args.iter()
                    .map(|a| ps_quote(a))
                    .collect::<Vec<_>>()
                    .join(", ")
            ));
        }
    }
    out.push_str("} else {\n");
    for tweak in tweaks.iter().rev() {
        if !tweak.reversible {
            out.push_str(&format!(
                "  Write-Output {}\n",
                ps_quote(&format!("skip irreversible {}", tweak.id))
            ));
            continue;
        }
        out.push_str(&format!(
            "  Write-Output {}\n",
            ps_quote(&format!("revert {}", tweak.id))
        ));
        for (file, args) in win_restore_calls(tweak, os_name) {
            out.push_str(&format!(
                "  Invoke-St {} @({})\n",
                ps_quote(&file),
                args.iter()
                    .map(|a| ps_quote(a))
                    .collect::<Vec<_>>()
                    .join(", ")
            ));
        }
    }
    out.push_str("}\n");
    out
}

fn render_bat(tweaks: &[Tweak], os_name: &str) -> String {
    let mut out = String::new();
    out.push_str("@echo off\r\n");
    out.push_str("setlocal EnableExtensions\r\n");
    out.push_str("rem SuperTweaker 4.0 export\r\n");
    out.push_str("if /I \"%~1\"==\"revert\" goto revert\r\n");
    if tweaks.iter().any(|t| t.requires_admin) {
        out.push_str("net session >nul 2>&1 || (echo administrator required & exit /b 1)\r\n");
    }
    for tweak in tweaks {
        out.push_str(&format!("echo apply {}\r\n", tweak.id));
        for line in bat_apply_lines(tweak, os_name) {
            out.push_str(&line);
            out.push_str("\r\nif errorlevel 1 exit /b %errorlevel%\r\n");
        }
    }
    out.push_str("exit /b 0\r\n:revert\r\n");
    for tweak in tweaks.iter().rev() {
        if !tweak.reversible {
            out.push_str(&format!("echo skip irreversible {}\r\n", tweak.id));
            continue;
        }
        out.push_str(&format!("echo revert {}\r\n", tweak.id));
        for line in bat_restore_lines(tweak, os_name) {
            out.push_str(&line);
            out.push_str("\r\nif errorlevel 1 exit /b %errorlevel%\r\n");
        }
    }
    out.push_str("exit /b 0\r\n");
    out.replace('\n', "\r\n").replace("\r\r\n", "\r\n")
}

fn unix_apply_lines(tweak: &Tweak, os_name: &str) -> Vec<String> {
    match tweak.effective_ops() {
        Ok(ops) => ops
            .iter()
            .flat_map(|op| op_to_unix(op, os_name, false))
            .collect(),
        Err(_) => vec![tweak.apply.clone()],
    }
}

fn unix_restore_lines(tweak: &Tweak, os_name: &str) -> Vec<String> {
    match tweak.effective_ops() {
        Ok(ops) => ops
            .iter()
            .rev()
            .flat_map(|op| op_to_unix(op, os_name, true))
            .collect(),
        Err(_) => vec![fallback_undo(tweak)],
    }
}

fn op_to_unix(op: &Op, os_name: &str, restore: bool) -> Vec<String> {
    match op {
        Op::Defaults {
            domain,
            key,
            value_type,
            value,
            killall,
        } => {
            if restore {
                let mut lines = vec![format!(
                    "defaults delete {} {} || true",
                    sh_quote(domain),
                    sh_quote(key)
                )];
                for name in killall {
                    lines.push(format!("killall {} || true", sh_quote(name)));
                }
                lines
            } else {
                let flag = defaults_flag(value_type);
                let mut lines = vec![format!(
                    "defaults write {} {} {} {}",
                    sh_quote(domain),
                    sh_quote(key),
                    flag,
                    sh_quote(value)
                )];
                for name in killall {
                    lines.push(format!("killall {} || true", sh_quote(name)));
                }
                lines
            }
        }
        Op::DefaultsDelete {
            domain,
            key,
            killall,
        } => {
            let mut lines = vec![format!(
                "defaults delete {} {} || true",
                sh_quote(domain),
                sh_quote(key)
            )];
            for name in killall {
                lines.push(format!("killall {} || true", sh_quote(name)));
            }
            lines
        }
        Op::Gsettings { schema, key, value } => {
            if restore {
                vec![format!(
                    "gsettings reset {} {}",
                    sh_quote(schema),
                    sh_quote(key)
                )]
            } else {
                vec![format!(
                    "gsettings set {} {} {}",
                    sh_quote(schema),
                    sh_quote(key),
                    sh_quote(value)
                )]
            }
        }
        Op::GsettingsReset { schema, key } => vec![format!(
            "gsettings reset {} {}",
            sh_quote(schema),
            sh_quote(key)
        )],
        Op::Sysctl {
            key,
            value,
            persist,
        } => {
            if restore {
                let mut lines = Vec::new();
                if let Some(path) = persist {
                    lines.push(format!("rm -f {}", sh_quote(path)));
                }
                lines.push(format!(
                    "sysctl -w {} || true",
                    sh_quote(&format!("{key}={value}"))
                ));
                lines
            } else {
                let mut lines = Vec::new();
                if let Some(path) = persist {
                    lines.push(format!(
                        "printf '%s\\n' {} > {}",
                        sh_quote(&format!("{key} = {value}")),
                        sh_quote(path)
                    ));
                }
                lines.push(format!("sysctl -w {}", sh_quote(&format!("{key}={value}"))));
                lines
            }
        }
        Op::FileWrite { path, contents, .. } => {
            if restore {
                vec![format!("rm -f {}", sh_quote(path))]
            } else {
                vec![format!(
                    "printf '%s' {} > {}",
                    sh_quote(contents),
                    sh_quote(path)
                )]
            }
        }
        Op::FileDelete { path } => vec![format!("rm -f {}", sh_quote(path))],
        Op::MarkerBlock {
            path,
            start,
            end,
            lines,
        } => {
            if restore {
                vec![format!(
                    "awk -v s={} -v e={} 'BEGIN{{skip=0}} $0==s{{skip=1; next}} $0==e{{skip=0; next}} skip==0{{print}}' {} > {}.sttmp && cat {}.sttmp > {} && rm -f {}.sttmp",
                    sh_quote(start),
                    sh_quote(end),
                    sh_quote(path),
                    sh_quote(path),
                    sh_quote(path),
                    sh_quote(path),
                    sh_quote(path)
                )]
            } else {
                let mut body = format!("{start}\\n");
                for line in lines {
                    body.push_str(line);
                    body.push_str("\\n");
                }
                body.push_str(end);
                vec![format!(
                    "printf '%s\\n' {} >> {}",
                    sh_quote(&body.replace("\\n", "\n")),
                    sh_quote(path)
                )]
            }
        }
        Op::Service { name, action, .. } => {
            if os_name == "linux" {
                if restore {
                    vec![format!(
                        "systemctl disable --now {} || true",
                        sh_quote(name)
                    )]
                } else if action.contains("disable") {
                    vec![format!("systemctl disable --now {}", sh_quote(name))]
                } else {
                    vec![format!("systemctl enable --now {}", sh_quote(name))]
                }
            } else {
                vec![format!("# service {name} {action}")]
            }
        }
        Op::Killall { name } => vec![format!("killall {} || true", sh_quote(name))],
        Op::Command { apply, undo, .. } => {
            let cmd = if restore {
                undo.as_str()
            } else {
                apply.as_str()
            };
            if cmd.is_empty()
                || cmd.starts_with("supertweaker-")
                || cmd == "supertweaker-baseline-restore"
            {
                vec![format!(
                    "echo {}",
                    sh_quote(&format!("skip engine-only {}", cmd))
                )]
            } else {
                vec![cmd.to_string()]
            }
        }
        other => vec![format!("# unsupported export op {}", other.summary())],
    }
}

fn win_apply_calls(tweak: &Tweak, os_name: &str) -> Vec<(String, Vec<String>)> {
    match tweak.effective_ops() {
        Ok(ops) => ops
            .iter()
            .flat_map(|op| op_to_win(op, os_name, false))
            .collect(),
        Err(_) => vec![("cmd.exe".into(), vec!["/C".into(), tweak.apply.clone()])],
    }
}

fn win_restore_calls(tweak: &Tweak, os_name: &str) -> Vec<(String, Vec<String>)> {
    match tweak.effective_ops() {
        Ok(ops) => ops
            .iter()
            .rev()
            .flat_map(|op| op_to_win(op, os_name, true))
            .collect(),
        Err(_) => vec![("cmd.exe".into(), vec!["/C".into(), fallback_undo(tweak)])],
    }
}

fn op_to_win(op: &Op, _os_name: &str, restore: bool) -> Vec<(String, Vec<String>)> {
    match op {
        Op::Registry {
            path,
            name,
            reg_type,
            value,
        } => {
            if restore {
                vec![(
                    "reg.exe".into(),
                    vec![
                        "delete".into(),
                        path.clone(),
                        "/v".into(),
                        name.clone(),
                        "/f".into(),
                    ],
                )]
            } else if name.is_empty() {
                vec![(
                    "reg.exe".into(),
                    vec![
                        "add".into(),
                        path.clone(),
                        "/ve".into(),
                        "/t".into(),
                        reg_type.clone(),
                        "/d".into(),
                        value.clone(),
                        "/f".into(),
                    ],
                )]
            } else {
                vec![(
                    "reg.exe".into(),
                    vec![
                        "add".into(),
                        path.clone(),
                        "/v".into(),
                        name.clone(),
                        "/t".into(),
                        reg_type.clone(),
                        "/d".into(),
                        value.clone(),
                        "/f".into(),
                    ],
                )]
            }
        }
        Op::RegistryDelete { path, name } => vec![(
            "reg.exe".into(),
            vec![
                "delete".into(),
                path.clone(),
                "/v".into(),
                name.clone(),
                "/f".into(),
            ],
        )],
        Op::Service { name, action, .. } => {
            if restore {
                vec![(
                    "sc.exe".into(),
                    vec![
                        "config".into(),
                        name.clone(),
                        "start=".into(),
                        "demand".into(),
                    ],
                )]
            } else if action.contains("disable") {
                vec![
                    (
                        "sc.exe".into(),
                        vec![
                            "config".into(),
                            name.clone(),
                            "start=".into(),
                            "disabled".into(),
                        ],
                    ),
                    ("sc.exe".into(), vec!["stop".into(), name.clone()]),
                ]
            } else {
                vec![(
                    "sc.exe".into(),
                    vec![
                        "config".into(),
                        name.clone(),
                        "start=".into(),
                        "auto".into(),
                    ],
                )]
            }
        }
        Op::ScheduledTask { name, enable } => {
            let chosen = if restore {
                "/Enable"
            } else if *enable {
                "/Enable"
            } else {
                "/Disable"
            };
            vec![(
                "schtasks.exe".into(),
                vec!["/Change".into(), "/TN".into(), name.clone(), chosen.into()],
            )]
        }
        Op::Command { apply, undo, .. } => {
            let cmd = if restore { undo } else { apply };
            if cmd.is_empty() || cmd.starts_with("supertweaker-") {
                vec![]
            } else {
                vec![("cmd.exe".into(), vec!["/C".into(), cmd.clone()])]
            }
        }
        other => vec![(
            "cmd.exe".into(),
            vec!["/C".into(), format!("echo unsupported {}", other.summary())],
        )],
    }
}

fn bat_apply_lines(tweak: &Tweak, os_name: &str) -> Vec<String> {
    win_apply_calls(tweak, os_name)
        .into_iter()
        .map(|(file, args)| bat_call(&file, &args))
        .collect()
}

fn bat_restore_lines(tweak: &Tweak, os_name: &str) -> Vec<String> {
    win_restore_calls(tweak, os_name)
        .into_iter()
        .map(|(file, args)| bat_call(&file, &args))
        .collect()
}

fn bat_call(file: &str, args: &[String]) -> String {
    let mut parts = vec![file.to_string()];
    parts.extend(args.iter().cloned());
    escape_bat(&parts.join(" "))
}

fn fallback_undo(tweak: &Tweak) -> String {
    if tweak.undo.is_empty() || tweak.undo.starts_with("supertweaker-") {
        format!("echo skip restore {}", tweak.id)
    } else {
        tweak.undo.clone()
    }
}

fn defaults_flag(value_type: &str) -> &'static str {
    match value_type {
        "bool" | "boolean" => "-bool",
        "int" | "integer" => "-int",
        "float" => "-float",
        _ => "-string",
    }
}

pub fn sh_quote(value: &str) -> String {
    format!("'{}'", value.replace('\'', "'\\''"))
}

pub fn ps_quote(value: &str) -> String {
    format!("'{}'", value.replace('\'', "''"))
}

pub fn escape_bat(value: &str) -> String {
    let mut out = String::new();
    let chars: Vec<char> = value.chars().collect();
    let mut i = 0;
    while i < chars.len() {
        if chars[i] == '%' {
            if i + 1 < chars.len() && chars[i + 1] == '%' {
                out.push_str("%%");
                i += 2;
                continue;
            }
            if i + 1 < chars.len() && chars[i + 1].is_ascii_digit() {
                out.push_str("%%");
                out.push(chars[i + 1]);
                i += 2;
                continue;
            }
        }
        out.push(chars[i]);
        i += 1;
    }
    out
}
