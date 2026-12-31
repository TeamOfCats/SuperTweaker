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
        let build = windows_build();
        if build >= 22000 {
            tags.push("win11".into());
        } else {
            tags.push("win10".into());
        }
        if build >= 26100 {
            tags.push("win11-24h2".into());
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
fn windows_build() -> u32 {
    let output = Command::new(windows_cmd("cmd.exe"))
        .args(["/C", "echo %CURRENT_BUILD%"])
        .output();
    if let Ok(out) = output {
        let text = String::from_utf8_lossy(&out.stdout);
        if let Ok(n) = text.trim().parse::<u32>() {
            if n > 0 {
                return n;
            }
        }
    }
    22000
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
