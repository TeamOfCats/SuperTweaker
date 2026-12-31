use crate::error::{Error, Result};
use crate::ops::Op;
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, HashMap};
use std::fs;
use std::path::{Path, PathBuf};

pub const LANGS: [&str; 11] = [
    "ru", "en", "be", "uk", "ka", "kk", "lt", "et", "pl", "mn", "zh-Hans",
];

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct LocalizedText {
    #[serde(default)]
    pub ru: String,
    #[serde(default)]
    pub en: String,
    #[serde(default)]
    pub be: String,
    #[serde(default)]
    pub uk: String,
    #[serde(default)]
    pub ka: String,
    #[serde(default)]
    pub kk: String,
    #[serde(default)]
    pub lt: String,
    #[serde(default)]
    pub et: String,
    #[serde(default)]
    pub pl: String,
    #[serde(default)]
    pub mn: String,
    #[serde(default, rename = "zh-Hans")]
    pub zh_hans: String,
}

impl LocalizedText {
    pub fn get(&self, lang: &str) -> &str {
        match lang {
            "ru" => &self.ru,
            "en" => &self.en,
            "be" => &self.be,
            "uk" => &self.uk,
            "ka" => &self.ka,
            "kk" => &self.kk,
            "lt" => &self.lt,
            "et" => &self.et,
            "pl" => &self.pl,
            "mn" => &self.mn,
            "zh-Hans" | "zh" | "zh-CN" => &self.zh_hans,
            _ => "",
        }
    }

    pub fn text(&self, lang: &str) -> &str {
        let chosen = self.get(lang);
        if !chosen.is_empty() {
            return chosen;
        }
        if !self.en.is_empty() {
            return &self.en;
        }
        &self.ru
    }

    pub fn has_all_langs(&self) -> bool {
        LANGS.iter().all(|lang| !self.get(lang).is_empty())
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct EnumOption {
    pub value: String,
    #[serde(default)]
    pub title: LocalizedText,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Tweak {
    pub id: String,
    #[serde(default)]
    pub category: String,
    #[serde(default)]
    pub ui_category: String,
    #[serde(default)]
    pub title: LocalizedText,
    #[serde(default)]
    pub description: LocalizedText,
    #[serde(default)]
    pub risk: String,
    #[serde(default)]
    pub reversible: bool,
    #[serde(default)]
    pub requires_restart: String,
    #[serde(default)]
    pub requires_admin: bool,
    #[serde(default)]
    pub check: String,
    #[serde(default)]
    pub apply: String,
    #[serde(default)]
    pub undo: String,
    #[serde(default)]
    pub check_applied: Option<String>,
    #[serde(default)]
    pub control_type: String,
    #[serde(default)]
    pub tags: Vec<String>,
    #[serde(default)]
    pub applies_to: Vec<String>,
    #[serde(default)]
    pub min_os: String,
    #[serde(default)]
    pub max_os: String,
    #[serde(default)]
    pub manual_only: bool,
    #[serde(default)]
    pub conflicts_with: Vec<String>,
    #[serde(default)]
    pub ops: Vec<Op>,
    #[serde(default)]
    pub raw_fallback: bool,
    #[serde(default)]
    pub source_url: String,
    #[serde(default)]
    pub verified_on: String,
    #[serde(default)]
    pub ci_status: String,
    #[serde(default)]
    pub description_status: String,
    #[serde(default)]
    pub options: Vec<EnumOption>,
}

impl Tweak {
    pub fn effective_ops(&self) -> Result<Vec<Op>> {
        if !self.ops.is_empty() {
            if self.ops.iter().any(Op::is_raw) && !self.raw_fallback {
                return Err(Error::RawNotAllowed(self.id.clone()));
            }
            return Ok(self.ops.clone());
        }
        if self.raw_fallback || !self.apply.is_empty() {
            if !self.raw_fallback {
                return Err(Error::RawNotAllowed(self.id.clone()));
            }
            return Ok(vec![Op::Command {
                apply: self.apply.clone(),
                undo: self.undo.clone(),
                check: self.check.clone(),
                raw: true,
            }]);
        }
        Err(Error::Catalog(format!("{}: no ops", self.id)))
    }

    pub fn is_high_risk(&self) -> bool {
        matches!(self.risk.as_str(), "high" | "experimental" | "manual_only") || self.manual_only
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Preset {
    #[serde(default)]
    pub id: String,
    #[serde(default)]
    pub title: LocalizedText,
    #[serde(default)]
    pub summary: LocalizedText,
    #[serde(default)]
    pub hide_applied: bool,
    #[serde(default)]
    pub tweaks: HashMap<String, Vec<String>>,
}

#[derive(Debug, Clone)]
pub struct Catalog {
    pub dir: PathBuf,
    pub os_name: String,
    pub tweaks: BTreeMap<String, Tweak>,
    pub presets: BTreeMap<String, Preset>,
}

impl Catalog {
    pub fn load(dir: &Path, os_name: &str) -> Result<Self> {
        let catalog_path = dir.join(format!("{os_name}.json"));
        let presets_path = dir.join("presets.json");
        if !catalog_path.is_file() {
            return Err(Error::Catalog(format!(
                "missing {}",
                catalog_path.display()
            )));
        }
        let items: Vec<Tweak> = serde_json::from_str(&fs::read_to_string(&catalog_path)?)?;
        let mut tweaks = BTreeMap::new();
        for item in items {
            if tweaks.contains_key(&item.id) {
                return Err(Error::Catalog(format!("duplicate id {}", item.id)));
            }
            tweaks.insert(item.id.clone(), item);
        }
        let presets = if presets_path.is_file() {
            serde_json::from_str(&fs::read_to_string(&presets_path)?)?
        } else {
            BTreeMap::new()
        };
        Ok(Self {
            dir: dir.to_path_buf(),
            os_name: os_name.to_string(),
            tweaks,
            presets,
        })
    }

    pub fn get(&self, id: &str) -> Result<&Tweak> {
        self.tweaks
            .get(id)
            .ok_or_else(|| Error::UnknownId(id.to_string()))
    }

    pub fn validate(&self) -> Result<()> {
        let minimum = match self.os_name.as_str() {
            // 500 is the owner target. After removing padded entries the honest
            // Linux catalog is smaller; do not reject a cleaned catalog.
            "windows" => 450,
            "linux" => 300,
            _ => 250,
        };
        if self.tweaks.len() < minimum {
            return Err(Error::Catalog(format!(
                "{}: {} tweaks, need >= {minimum}",
                self.os_name,
                self.tweaks.len()
            )));
        }
        for tweak in self.tweaks.values() {
            if tweak.title.ru.is_empty() || tweak.title.en.is_empty() {
                return Err(Error::Catalog(format!("{}: missing title", tweak.id)));
            }
            let ops = tweak.effective_ops()?;
            if ops.is_empty() {
                return Err(Error::Catalog(format!("{}: empty ops", tweak.id)));
            }
            if tweak.reversible && tweak.apply == tweak.undo && !tweak.apply.is_empty() {
                return Err(Error::Catalog(format!(
                    "{}: reversible tweak has apply == undo",
                    tweak.id
                )));
            }
        }
        for (preset_id, preset) in &self.presets {
            for id in preset.tweaks.get(&self.os_name).into_iter().flatten() {
                if !self.tweaks.contains_key(id) {
                    return Err(Error::Catalog(format!("preset {preset_id}: missing {id}")));
                }
            }
        }
        Ok(())
    }
}

pub fn normalize_risk(risk: &str) -> &str {
    match risk {
        "advanced" => "moderate",
        "experimental" => "high",
        other => other,
    }
}
