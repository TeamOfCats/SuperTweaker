use serde::{Deserialize, Serialize};
use std::fs;
use std::process::Command;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct OsProfile {
    pub os_name: String,
    pub tags: Vec<String>,
    pub label: String,
}

impl OsProfile {
    pub fn detect() -> Self {
        if cfg!(target_os = "windows") {
            detect_windows()
        } else if cfg!(target_os = "macos") {
            detect_macos()
        } else {
            detect_linux()
        }
    }

    pub fn matches(&self, applies_to: &[String]) -> bool {
        if applies_to.is_empty() {
            return true;
        }
        if self.os_name == "macos" && applies_to.iter().any(|tag| tag.starts_with("macos")) {
            return macos_range_matches(self, applies_to);
        }
        if applies_to
            .iter()
            .any(|tag| self.tags.iter().any(|have| have == tag))
        {
            return true;
        }
        // Headless sessions often have no XDG_CURRENT_DESKTOP. Do not hide
        // GNOME/KDE tweaks just because the desktop tag is unknown.
        let desktop_only = applies_to.iter().all(|tag| tag == "gnome" || tag == "kde");
        let desktop_known = self.tags.iter().any(|tag| tag == "gnome" || tag == "kde");
        desktop_only && !desktop_known
    }
}

fn detect_windows() -> OsProfile {
    let mut tags = vec!["windows".into()];
    #[allow(unused_mut)]
    let mut label = "windows".to_string();
    #[cfg(windows)]
    {
        if let Ok(output) = Command::new(windows_cmd("cmd.exe"))
            .args(["/C", "ver"])
            .output()
        {
            label = String::from_utf8_lossy(&output.stdout).trim().to_string();
        }
        match windows_build() {
            Some(build) if build >= 22000 => {
                tags.push("win11".into());
                if build >= 26100 {
                    tags.push("win11-24h2".into());
                }
            }
            Some(_) => tags.push("win10".into()),
            None => {
                // Unknown build: do not guess win10 or win11.
            }
        }
    }
    #[cfg(not(windows))]
    {
        tags.push("win11".into());
        let _ = label;
    }
    OsProfile {
        os_name: "windows".into(),
        tags,
        label,
    }
}

#[cfg(windows)]
fn windows_build() -> Option<u32> {
    let output = Command::new(windows_cmd("reg.exe"))
        .args([
            "query",
            r"HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion",
            "/v",
            "CurrentBuildNumber",
        ])
        .output()
        .ok()?;
    let text = String::from_utf8_lossy(&output.stdout);
    for line in text.lines() {
        if !line.to_ascii_lowercase().contains("currentbuildnumber") {
            continue;
        }
        if let Some(token) = line.split_whitespace().last() {
            if let Ok(n) = token.parse::<u32>() {
                if n > 0 {
                    return Some(n);
                }
            }
        }
    }
    None
}

fn macos_range_matches(profile: &OsProfile, applies_to: &[String]) -> bool {
    let listed: Vec<u32> = applies_to
        .iter()
        .filter_map(|tag| tag.strip_prefix("macos")?.parse().ok())
        .collect();
    if listed.is_empty() {
        return applies_to.iter().any(|tag| tag == "macos");
    }
    let Some(current) = profile
        .tags
        .iter()
        .find_map(|tag| tag.strip_prefix("macos")?.parse::<u32>().ok())
    else {
        return false;
    };
    let min = *listed.iter().min().unwrap();
    let max = *listed.iter().max().unwrap();
    if current < min {
        return false;
    }
    // Catalog tags macos13–15 / macos16 were written before Apple's jump to
    // macOS 26. A listed maximum of 15 or 16 means "supported from min onward",
    // not "must not run on a newer release".
    if max >= 15 {
        return true;
    }
    current <= max
}

#[cfg(windows)]
fn windows_cmd(name: &str) -> String {
    let root = std::env::var("SystemRoot").unwrap_or_else(|_| "C:\\Windows".into());
    format!("{root}\\System32\\{name}")
}

fn detect_macos() -> OsProfile {
    let mut tags = vec!["macos".into()];
    let mut label = "macos".to_string();
    if let Ok(output) = Command::new("/usr/bin/sw_vers")
        .arg("-productVersion")
        .output()
    {
        let version = String::from_utf8_lossy(&output.stdout).trim().to_string();
        label = format!("macos {version}");
        if let Some(major) = version
            .split('.')
            .next()
            .and_then(|s| s.parse::<u32>().ok())
        {
            tags.push(format!("macos{major}"));
        }
    }
    OsProfile {
        os_name: "macos".into(),
        tags,
        label,
    }
}

fn detect_linux() -> OsProfile {
    let mut tags = vec!["linux".into()];
    let mut label = "linux".to_string();
    if let Ok(text) = fs::read_to_string("/etc/os-release") {
        let mut id = String::new();
        let mut like = String::new();
        for line in text.lines() {
            if let Some(value) = line.strip_prefix("ID=") {
                id = value.trim_matches('"').to_string();
            }
            if let Some(value) = line.strip_prefix("ID_LIKE=") {
                like = value.trim_matches('"').to_string();
            }
            if let Some(value) = line.strip_prefix("PRETTY_NAME=") {
                label = value.trim_matches('"').to_string();
            }
        }
        if !id.is_empty() {
            tags.push(id.clone());
        }
        for part in like.split_whitespace() {
            tags.push(part.to_string());
        }
        if id == "linuxmint" || like.contains("ubuntu") {
            tags.push("mint".into());
            tags.push("ubuntu".into());
        }
    }
    if let Ok(desktop) = std::env::var("XDG_CURRENT_DESKTOP") {
        let lower = desktop.to_lowercase();
        if lower.contains("gnome") {
            tags.push("gnome".into());
        }
        if lower.contains("kde") || lower.contains("plasma") {
            tags.push("kde".into());
        }
    }
    tags.sort();
    tags.dedup();
    OsProfile {
        os_name: "linux".into(),
        tags,
        label,
    }
}

pub fn current_os_name() -> &'static str {
    if cfg!(target_os = "windows") {
        "windows"
    } else if cfg!(target_os = "macos") {
        "macos"
    } else {
        "linux"
    }
}
