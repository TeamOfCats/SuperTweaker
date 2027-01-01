//! Restore helpers for raw tweaks whose catalog undo is `supertweaker-baseline-restore`.
//! The snapshot stores the `check` stdout captured before apply.

use crate::engine::CommandResult;
use crate::exec::run_shell;
use crate::ops::Snapshot;
use std::time::Duration;

const TIMEOUT: Duration = Duration::from_secs(60);

pub fn restore_commands(check: &str, apply: &str, snapshot: &Snapshot) -> Vec<String> {
    let saved = snapshot.value.trim();
    if check.contains("disablelastaccess") {
        if let Some(n) = first_int(saved) {
            return vec![format!("fsutil behavior set disablelastaccess {n}")];
        }
    }
    if check.contains("disable8dot3") {
        if let Some(n) = first_int(saved) {
            return vec![format!("fsutil behavior set disable8dot3 {n}")];
        }
    }
    if apply.contains("powercfg") && check.contains("powercfg") {
        return restore_powercfg(check, saved);
    }
    if check.contains("DirectXUserGlobalSettings") || apply.contains("DirectXUserGlobalSettings") {
        return restore_directx(saved, snapshot.existed);
    }
    if check.contains("SvcHostSplitThresholdInKB") || apply.contains("SvcHostSplitThresholdInKB") {
        if let Some(n) = first_hex_or_int(saved) {
            return vec![format!(
                "reg add \"HKLM\\SYSTEM\\CurrentControlSet\\Control\" /v SvcHostSplitThresholdInKB /t REG_DWORD /d {n} /f"
            )];
        }
        if !snapshot.existed {
            return vec![
                "reg delete \"HKLM\\SYSTEM\\CurrentControlSet\\Control\" /v SvcHostSplitThresholdInKB /f"
                    .into(),
            ];
        }
    }
    if check.contains("queue/scheduler") || apply.contains("queue/scheduler") {
        return restore_nvme(saved);
    }
    if check.contains("shmem_enabled") || apply.contains("shmem_enabled") {
        if let Some(mode) = bracket_token(saved) {
            return vec![
                format!("echo {mode} > /sys/kernel/mm/transparent_hugepage/shmem_enabled"),
                "rm -f /etc/tmpfiles.d/99-supertweaker-thp-shmem.conf".into(),
            ];
        }
    }
    if check.contains("StringEncodings") || apply.contains("StringEncodings") {
        if snapshot.existed && !saved.is_empty() {
            return vec![format!(
                "defaults write com.apple.Terminal StringEncodings -array {}",
                saved.replace(['(', ')', ','], " ")
            )];
        }
        return vec!["defaults delete com.apple.Terminal StringEncodings".into()];
    }
    if check.contains("menuextra.volume") || apply.contains("menuextra.volume") {
        let flag = if saved.contains('1') || saved.eq_ignore_ascii_case("true") {
            "true"
        } else {
            "false"
        };
        return vec![format!(
            "defaults write com.apple.systemuiserver 'NSStatusItem Visible com.apple.menuextra.volume' -bool {flag}"
        )];
    }
    if apply.contains("ScrollbackLines") || check.contains("ScrollbackLines") {
        let plist = "~/Library/Preferences/com.apple.Terminal.plist";
        if let Some(n) = first_int(saved) {
            return vec![format!(
                "/usr/libexec/PlistBuddy -c \"Set :'Window Settings':Basic:ScrollbackLines {n}\" {plist}"
            )];
        }
        return vec![
            format!(
                "/usr/libexec/PlistBuddy -c \"Delete :'Window Settings':Basic:ScrollbackLines\" {plist} || true"
            ),
            format!(
                "/usr/libexec/PlistBuddy -c \"Delete :'Window Settings':Basic:LimitScrollback\" {plist} || true"
            ),
        ];
    }
    if check.contains("Get-FeatureInfo")
        || apply.contains("Get-FeatureInfo")
        || apply.contains("/FeatureName:")
    {
        if let Some(feature) = feature_name(check).or_else(|| feature_name(apply)) {
            let state = saved.to_ascii_lowercase();
            if state.contains("state : enabled") || state.contains("state: enabled") {
                return vec![format!(
                    "dism /online /Enable-Feature /FeatureName:{feature} /All /NoRestart"
                )];
            }
            if state.contains("state : disabled") || state.contains("state: disabled") {
                return vec![format!(
                    "dism /online /Disable-Feature /FeatureName:{feature} /NoRestart"
                )];
            }
        }
    }
    if check.contains("EnableSMB1Protocol") || apply.contains("EnableSMB1Protocol") {
        let flag = if saved.to_ascii_lowercase().contains("true") {
            "$true"
        } else {
            "$false"
        };
        return vec![format!(
            "powershell -NoProfile -Command \"Set-SmbServerConfiguration -EnableSMB1Protocol {flag} -Force\""
        )];
    }
    if check.contains("HibernateEnabled") || apply.contains("/hibernate") {
        let enabled = saved.contains("0x1") || saved.to_ascii_lowercase().contains("0x00000001");
        return vec![if enabled {
            "powercfg /hibernate on".into()
        } else {
            "powercfg /hibernate off".into()
        }];
    }
    if check.contains("kern.ipc.maxsockbuf") || apply.contains("maxsockbuf") {
        if let Some(n) = first_int(saved) {
            return vec![
                format!("sysctl -w kern.ipc.maxsockbuf={n}"),
                "launchctl bootout system /Library/LaunchDaemons/io.teamofcats.supertweaker.maxsockbuf.plist || true".into(),
                "rm -f /Library/LaunchDaemons/io.teamofcats.supertweaker.maxsockbuf.plist".into(),
            ];
        }
    }
    if !saved.is_empty() && !check.is_empty() {
        // Last resort: the captured check output is not itself a restore command.
        // Leave a comment command that fails closed rather than re-applying the tweak.
        return vec![format!(
            "echo 'saved baseline for restore:' && printf '%s\\n' {}",
            crate::export::sh_quote(saved)
        )];
    }
    Vec::new()
}

pub fn restore_raw(check: &str, apply: &str, snapshot: &Snapshot) -> CommandResult {
    let commands = restore_commands(check, apply, snapshot);
    if commands.is_empty() {
        return CommandResult::fail(
            1,
            &snapshot.value,
            "no baseline restore is defined for this raw tweak",
            None,
        );
    }
    let mut stdout = String::new();
    for command in commands {
        if command.starts_with("echo 'saved baseline") {
            return CommandResult::fail(
                1,
                &snapshot.value,
                "raw baseline restore could not interpret the saved check output",
                None,
            );
        }
        let timeout = if command.to_ascii_lowercase().contains("dism") {
            Duration::from_secs(300)
        } else {
            TIMEOUT
        };
        let mut result = run_shell(&command, timeout);
        if command.to_ascii_lowercase().contains("dism") && matches!(result.exit_code, 3010 | 1641)
        {
            result.exit_code = 0;
        }
        stdout.push_str(&result.stdout);
        if result.exit_code != 0 {
            return result;
        }
    }
    CommandResult::ok(stdout)
}

fn restore_powercfg(check: &str, saved: &str) -> Vec<String> {
    let indexes = powercfg_indexes(saved);
    if indexes.is_empty() {
        return Vec::new();
    }
    let subgroup_setting = powercfg_ids(check);
    let Some((sub, setting)) = subgroup_setting else {
        return Vec::new();
    };
    let mut cmds = Vec::new();
    if let Some(ac) = indexes.first() {
        cmds.push(format!(
            "powercfg /setacvalueindex SCHEME_CURRENT {sub} {setting} {ac}"
        ));
    }
    if let Some(dc) = indexes.get(1).or(indexes.first()) {
        cmds.push(format!(
            "powercfg /setdcvalueindex SCHEME_CURRENT {sub} {setting} {dc}"
        ));
    }
    cmds.push("powercfg /setactive SCHEME_CURRENT".into());
    cmds
}

fn powercfg_ids(check: &str) -> Option<(String, String)> {
    let parts: Vec<&str> = check.split_whitespace().collect();
    let guid = |s: &str| s.len() == 36 && s.chars().filter(|c| *c == '-').count() == 4;
    let found: Vec<String> = parts
        .iter()
        .filter(|p| guid(p))
        .map(|s| (*s).to_string())
        .collect();
    if found.len() >= 2 {
        Some((found[0].clone(), found[1].clone()))
    } else {
        None
    }
}

fn powercfg_indexes(saved: &str) -> Vec<String> {
    let mut out = Vec::new();
    for line in saved.lines() {
        let lower = line.to_lowercase();
        if lower.contains("current ac") || lower.contains("current dc") || lower.contains("индекс")
        {
            if let Some(hex) = line
                .split_whitespace()
                .rev()
                .find(|tok| tok.starts_with("0x"))
            {
                if let Ok(n) = u64::from_str_radix(hex.trim_start_matches("0x"), 16) {
                    out.push(n.to_string());
                }
            } else if let Some(n) = first_int(line) {
                out.push(n.to_string());
            }
        }
    }
    if out.is_empty() {
        // Fallback: last two integers in the query output.
        let nums: Vec<String> = saved
            .split_whitespace()
            .filter_map(|tok| {
                if let Some(hex) = tok.strip_prefix("0x") {
                    u64::from_str_radix(hex, 16).ok().map(|n| n.to_string())
                } else {
                    tok.parse::<u64>().ok().map(|n| n.to_string())
                }
            })
            .collect();
        if nums.len() >= 2 {
            return nums[nums.len() - 2..].to_vec();
        }
    }
    out
}

fn restore_directx(saved: &str, existed: bool) -> Vec<String> {
    if !existed || saved.trim().is_empty() {
        return vec![
            "reg delete \"HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences\" /v DirectXUserGlobalSettings /f".into(),
        ];
    }
    let value = saved
        .lines()
        .find(|line| line.contains("DirectXUserGlobalSettings"))
        .and_then(|line| line.split("REG_SZ").nth(1))
        .map(str::trim)
        .unwrap_or(saved.trim());
    vec![format!(
        "reg add \"HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences\" /v DirectXUserGlobalSettings /t REG_SZ /d \"{value}\" /f"
    )]
}

fn restore_nvme(saved: &str) -> Vec<String> {
    let Some(mode) = bracket_token(saved) else {
        return Vec::new();
    };
    vec![
        format!(
            "for d in /sys/block/nvme*n*/queue/scheduler; do if [ -e \"$d\" ]; then echo {mode} > \"$d\"; fi; done"
        ),
        "rm -f /etc/udev/rules.d/99-supertweaker-nvme-scheduler.rules".into(),
    ]
}

fn bracket_token(text: &str) -> Option<String> {
    let start = text.find('[')?;
    let end = text[start + 1..].find(']')?;
    let token = text[start + 1..start + 1 + end].trim();
    if token.is_empty() {
        None
    } else {
        Some(token.to_string())
    }
}

fn feature_name(text: &str) -> Option<String> {
    let marker = "/FeatureName:";
    let start = text.find(marker)? + marker.len();
    let name: String = text[start..]
        .chars()
        .take_while(|ch| ch.is_ascii_alphanumeric() || *ch == '-' || *ch == '_')
        .collect();
    if name.is_empty() {
        None
    } else {
        Some(name)
    }
}

fn first_int(text: &str) -> Option<u64> {
    text.split(|c: char| !c.is_ascii_digit())
        .find(|part| !part.is_empty())
        .and_then(|part| part.parse().ok())
}

fn first_hex_or_int(text: &str) -> Option<u64> {
    for tok in text.split_whitespace() {
        if let Some(hex) = tok.strip_prefix("0x") {
            if let Ok(n) = u64::from_str_radix(hex, 16) {
                return Some(n);
            }
        }
    }
    first_int(text)
}
