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
    out.push_str("set -uo pipefail\n");
    out.push_str("op=\"${1:-apply}\"\n");
    out.push_str("dry=0\n");
    out.push_str("errors=0\n");
    out.push_str(
        "if [[ \"${2:-}\" == \"--dry-run\" || \"${1:-}\" == \"--dry-run\" ]]; then dry=1; fi\n",
    );
    out.push_str("if [[ \"$op\" == \"--dry-run\" ]]; then op=apply; fi\n");
    out.push_str(
        "state_dir=\"${SUPERTWEAKER_EXPORT_STATE:-${TMPDIR:-/tmp}/supertweaker-export}\"\n",
    );
    out.push_str("if [[ \"$dry\" -eq 0 ]]; then mkdir -p \"$state_dir\"; fi\n");
    let needs_root = tweaks.iter().any(|t| t.requires_admin);
    if needs_root {
        out.push_str("if [[ \"${EUID}\" -ne 0 && \"$dry\" -eq 0 && \"$op\" != \"status\" ]]; then echo \"root required\" >&2; exit 1; fi\n");
    }
    let shell_bin = if shell == Shell::Zsh { "zsh" } else { "bash" };
    out.push_str(&format!(
        "run() {{ if [[ \"$dry\" -eq 1 ]]; then printf '%s\\n' \"$1\"; else {shell_bin} -c \"$1\" || errors=$((errors+1)); fi; }}\n"
    ));
    out.push_str("save_once() { local key=\"$1\"; shift; if [[ \"$dry\" -eq 1 ]]; then return 0; fi; if [[ ! -f \"$state_dir/$key\" ]]; then \"$@\" > \"$state_dir/$key\" 2>/dev/null || printf '%s\\n' '__MISSING__' > \"$state_dir/$key\"; fi; }\n");
    out.push_str("if [[ \"$op\" == \"apply\" ]]; then\n");
    for tweak in tweaks {
        out.push_str(&format!(
            "  echo {}\n",
            sh_quote(&format!("apply {}", tweak.id))
        ));
        for line in unix_capture_lines(tweak) {
            out.push_str(&format!("  {line}\n"));
        }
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
    out.push_str("if [[ \"$errors\" -ne 0 ]]; then exit 1; fi\n");
    out
}

fn render_ps1(tweaks: &[Tweak], os_name: &str) -> String {
    let mut out = String::new();
    if tweaks.iter().any(|t| t.requires_admin) {
        out.push_str("#Requires -RunAsAdministrator\n");
    }
    out.push_str("# SuperTweaker 4.0 export\n");
    out.push_str("param([switch]$Revert, [switch]$DryRun)\n");
    out.push_str("$ErrorActionPreference = 'Continue'\n");
    out.push_str("$script:Errors = 0\n");
    out.push_str("$StateDir = Join-Path $env:TEMP 'supertweaker-export'\n");
    out.push_str(
        "if (-not $DryRun) { New-Item -ItemType Directory -Force -Path $StateDir | Out-Null }\n",
    );
    out.push_str("function Invoke-St([string]$File, [string[]]$Args) {\n");
    out.push_str("  if ($DryRun) { Write-Output (\"$File \" + ($Args -join ' ')); return }\n");
    out.push_str("  & $File @Args\n");
    out.push_str("  if ($LASTEXITCODE -ne 0) { $script:Errors++ }\n");
    out.push_str("}\n");
    out.push_str("function Save-Once([string]$Key, [scriptblock]$Read) {\n");
    out.push_str("  if ($DryRun) { return }\n");
    out.push_str("  $path = Join-Path $StateDir $Key\n");
    out.push_str("  if (-not (Test-Path $path)) {\n");
    out.push_str("    $text = & $Read\n");
    out.push_str("    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($text)) { $text = '__MISSING__' }\n");
    out.push_str("    Set-Content -Path $path -Value $text -Encoding UTF8\n");
    out.push_str("  }\n");
    out.push_str("}\n");
    out.push_str("if (-not $Revert) {\n");
    for tweak in tweaks {
        out.push_str(&format!(
            "  Write-Output {}\n",
            ps_quote(&format!("apply {}", tweak.id))
        ));
        for line in win_capture_lines(tweak) {
            out.push_str(&format!("  {line}\n"));
        }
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
        for line in win_restore_ps(tweak, os_name) {
            out.push_str(&format!("  {line}\n"));
        }
    }
    out.push_str("}\n");
    out.push_str("if ($script:Errors -ne 0) { exit 1 }\n");
    out
}

fn render_bat(tweaks: &[Tweak], os_name: &str) -> String {
    let mut out = String::new();
    out.push_str("@echo off\r\n");
    out.push_str("setlocal EnableExtensions\r\n");
    out.push_str("rem SuperTweaker 4.0 export\r\n");
    out.push_str("set \"STATE=%TEMP%\\supertweaker-export\"\r\n");
    out.push_str("if not exist \"%STATE%\" mkdir \"%STATE%\"\r\n");
    if tweaks.iter().any(|t| t.requires_admin) {
        out.push_str("net session >nul 2>&1 || (echo administrator required & exit /b 1)\r\n");
    }
    out.push_str("if /I \"%~1\"==\"revert\" goto revert\r\n");
    for tweak in tweaks {
        out.push_str(&format!("echo apply {}\r\n", tweak.id));
        for line in bat_apply_lines(tweak, os_name) {
            out.push_str(&line);
            out.push_str("\r\n");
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
            out.push_str("\r\n");
        }
    }
    out.push_str("exit /b 0\r\n");
    out.replace('\n', "\r\n").replace("\r\r\n", "\r\n")
}

fn unix_capture_lines(tweak: &Tweak) -> Vec<String> {
    let Ok(ops) = tweak.effective_ops() else {
        return Vec::new();
    };
    let mut lines = Vec::new();
    for (idx, op) in ops.iter().enumerate() {
        let key = format!("{}_{idx}", tweak.id);
        match op {
            Op::Defaults {
                domain, key: dkey, ..
            }
            | Op::DefaultsDelete {
                domain, key: dkey, ..
            } => {
                lines.push(format!(
                    "save_once {} defaults read {} {}",
                    sh_quote(&key),
                    sh_quote(domain),
                    sh_quote(dkey)
                ));
            }
            Op::Gsettings {
                schema, key: gkey, ..
            }
            | Op::GsettingsReset { schema, key: gkey } => {
                lines.push(format!(
                    "save_once {} gsettings get {} {}",
                    sh_quote(&key),
                    sh_quote(schema),
                    sh_quote(gkey)
                ));
            }
            Op::Sysctl { key: skey, .. } => {
                lines.push(format!(
                    "save_once {} sysctl -n {}",
                    sh_quote(&key),
                    sh_quote(skey)
                ));
            }
            Op::Command { check, .. } if !check.is_empty() => {
                lines.push(format!(
                    "save_once {} bash -c {}",
                    sh_quote(&key),
                    sh_quote(check)
                ));
            }
            _ => {}
        }
    }
    lines
}

fn win_capture_lines(tweak: &Tweak) -> Vec<String> {
    let Ok(ops) = tweak.effective_ops() else {
        return Vec::new();
    };
    let mut lines = Vec::new();
    for (idx, op) in ops.iter().enumerate() {
        if let Op::Registry { path, name, .. } = op {
            let key = format!("{}_{idx}.txt", tweak.id);
            let query = if name.is_empty() {
                format!("reg.exe query {} /ve", ps_quote(path))
            } else {
                format!("reg.exe query {} /v {}", ps_quote(path), ps_quote(name))
            };
            lines.push(format!("Save-Once {} {{ {} }}", ps_quote(&key), query));
        }
    }
    lines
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
            .enumerate()
            .rev()
            .flat_map(|(idx, op)| unix_restore_op(tweak, op, idx, os_name))
            .collect(),
        Err(_) => vec![fallback_undo(tweak)],
    }
}

fn unix_restore_op(tweak: &Tweak, op: &Op, idx: usize, os_name: &str) -> Vec<String> {
    let key = format!("{}_{idx}", tweak.id);
    match op {
        Op::Defaults {
            domain,
            key: dkey,
            killall,
            ..
        }
        | Op::DefaultsDelete {
            domain,
            key: dkey,
            killall,
        } => {
            let flag = match op {
                Op::Defaults { value_type, .. } => defaults_flag(value_type),
                _ => "-string",
            };
            let mut lines = vec![format!(
                "if [[ -f \"$state_dir/{key}\" ]] && ! grep -qx __MISSING__ \"$state_dir/{key}\"; then defaults write {} {} {flag} \"$(cat \"$state_dir/{key}\")\"; else defaults delete {} {} || true; fi",
                sh_quote(domain),
                sh_quote(dkey),
                sh_quote(domain),
                sh_quote(dkey)
            )];
            for name in killall {
                lines.push(format!("killall {} || true", sh_quote(name)));
            }
            lines
        }
        Op::Gsettings {
            schema, key: gkey, ..
        }
        | Op::GsettingsReset { schema, key: gkey } => {
            vec![format!(
                "if [[ -f \"$state_dir/{key}\" ]] && ! grep -qx __MISSING__ \"$state_dir/{key}\"; then gsettings set {} {} \"$(cat \"$state_dir/{key}\")\"; else gsettings reset {} {} || true; fi",
                sh_quote(schema),
                sh_quote(gkey),
                sh_quote(schema),
                sh_quote(gkey)
            )]
        }
        Op::Sysctl {
            key: skey, persist, ..
        } => {
            let mut lines = Vec::new();
            if let Some(path) = persist {
                lines.push(format!("rm -f {}", sh_quote(path)));
            }
            lines.push(format!(
                "if [[ -f \"$state_dir/{key}\" ]] && ! grep -qx __MISSING__ \"$state_dir/{key}\"; then sysctl -w {}=\"$(tr -d '\\n' < \"$state_dir/{key}\")\"; fi",
                skey
            ));
            lines
        }
        Op::Service { name, .. } if os_name == "linux" => {
            vec![format!(
                "echo restore service {} from baseline captured at apply || true",
                sh_quote(name)
            )]
        }
        _ => op_to_unix(op, os_name, true),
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
                let mut body = format!("{start}\n");
                for line in lines {
                    body.push_str(line);
                    body.push('\n');
                }
                body.push_str(end);
                let strip = format!(
                    "awk -v s={} -v e={} 'BEGIN{{skip=0; sc=0; ec=0}} $0==s{{sc++; skip=1; next}} $0==e{{ec++; skip=0; next}} skip==0{{print}} END{{if ((sc==0 && ec==0) || (sc==1 && ec==1)) exit 0; exit 2}}' {} > {}.sttmp && cat {}.sttmp > {} && rm -f {}.sttmp",
                    sh_quote(start),
                    sh_quote(end),
                    sh_quote(path),
                    sh_quote(path),
                    sh_quote(path),
                    sh_quote(path),
                    sh_quote(path)
                );
                vec![
                    strip,
                    format!("printf '%s\\n' {} >> {}", sh_quote(&body), sh_quote(path)),
                ]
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

fn win_restore_ps(tweak: &Tweak, os_name: &str) -> Vec<String> {
    let Ok(ops) = tweak.effective_ops() else {
        return vec![format!(
            "Invoke-St 'cmd.exe' @('/C', {})",
            ps_quote(&fallback_undo(tweak))
        )];
    };
    let mut lines = Vec::new();
    for (idx, op) in ops.iter().enumerate().rev() {
        if let Op::Registry { path, name, .. } = op {
            let key = format!("{}_{idx}.txt", tweak.id);
            let flag = if name.is_empty() { "/ve" } else { "/v" };
            lines.push(format!(
                "$saved = Join-Path $StateDir {}; if ((Test-Path $saved) -and ((Get-Content -Raw $saved) -notmatch '__MISSING__')) {{ $raw = Get-Content -Raw $saved; if ($raw -match 'REG_\\w+\\s+(.*)$') {{ $val = $Matches[1].Trim(); $type = if ($raw -match '(REG_\\w+)') {{ $Matches[1] }} else {{ 'REG_SZ' }}; Invoke-St 'reg.exe' @('add', {}, {}, {}, '/t', $type, '/d', $val, '/f') }} }} else {{ Invoke-St 'reg.exe' @('delete', {}, {}, {}, '/f') }}",
                ps_quote(&key),
                ps_quote(path),
                ps_quote(flag),
                ps_quote(name),
                ps_quote(path),
                ps_quote(flag),
                ps_quote(name)
            ));
            continue;
        }
        for (file, args) in op_to_win(op, os_name, true) {
            lines.push(format!(
                "Invoke-St {} @({})",
                ps_quote(&file),
                args.iter()
                    .map(|a| ps_quote(a))
                    .collect::<Vec<_>>()
                    .join(", ")
            ));
        }
    }
    lines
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
                // Restored by the generated script from the value saved at apply.
                // The delete below is the fallback when the saved file says the value was absent.
                vec![(
                    "reg.exe".into(),
                    vec![
                        "delete".into(),
                        path.clone(),
                        if name.is_empty() {
                            "/ve".into()
                        } else {
                            "/v".into()
                        },
                        name.clone(),
                        "/f".into(),
                    ]
                    .into_iter()
                    .filter(|part| !(name.is_empty() && part.is_empty()))
                    .collect(),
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
            let chosen = if restore || *enable {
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
        Op::MarkerBlock {
            path,
            start,
            end,
            lines,
        } => {
            if restore {
                vec![(
                    "powershell.exe".into(),
                    vec![
                        "-NoProfile".into(),
                        "-Command".into(),
                        marker_ps(path, start, end, &[], true),
                    ],
                )]
            } else {
                vec![(
                    "powershell.exe".into(),
                    vec![
                        "-NoProfile".into(),
                        "-Command".into(),
                        marker_ps(path, start, end, lines, false),
                    ],
                )]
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
    let mut parts = vec![bat_quote(file)];
    for arg in args {
        parts.push(bat_quote(arg));
    }
    escape_bat(&parts.join(" "))
}

fn bat_quote(value: &str) -> String {
    if value.starts_with('/') && !value.contains(' ') {
        return value.to_string();
    }
    if value.contains([' ', '&', '|', '<', '>', '^', '"']) {
        format!("\"{}\"", value.replace('"', "\"\""))
    } else {
        value.to_string()
    }
}

fn marker_ps(path: &str, start: &str, end: &str, lines: &[String], restore: bool) -> String {
    let mut block = String::new();
    if !restore {
        block.push_str(start);
        block.push('\n');
        for line in lines {
            block.push_str(line);
            block.push('\n');
        }
        block.push_str(end);
        block.push('\n');
    }
    format!(
        "$p={}; $s={}; $e={}; $t= if (Test-Path $p) {{ Get-Content -Raw $p }} else {{ '' }}; $lines=$t -split \"`n\"; $si=@(); $ei=@(); for ($i=0; $i -lt $lines.Count; $i++) {{ if ($lines[$i].Trim() -eq $s) {{ $si += $i }}; if ($lines[$i].Trim() -eq $e) {{ $ei += $i }} }}; if ($si.Count -gt 1 -or $ei.Count -gt 1 -or ($si.Count -eq 1 -and $ei.Count -eq 1 -and $si[0] -ge $ei[0])) {{ throw 'marker block is damaged or duplicated' }}; if ($si.Count -eq 1 -and $ei.Count -eq 1) {{ $lines = @($lines[0..($si[0]-1)] + $lines[($ei[0]+1)..($lines.Count-1)]) }}; $next=($lines -join \"`n\").TrimEnd(); if (-not {}) {{ if ($next) {{ $next += \"`n\" }}; $next += {} }}; Set-Content -Path $p -Value $next -NoNewline",
        ps_quote(path),
        ps_quote(start),
        ps_quote(end),
        if restore { "$true" } else { "$false" },
        ps_quote(&block)
    )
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
