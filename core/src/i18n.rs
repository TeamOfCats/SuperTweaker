use crate::catalog::LANGS;
use fluent_bundle::{FluentBundle, FluentResource};
use std::fs;
use std::path::{Path, PathBuf};
use unic_langid::LanguageIdentifier;

pub struct Bundle {
    pub lang: String,
    bundle: FluentBundle<FluentResource>,
    fallback: FluentBundle<FluentResource>,
}

impl Bundle {
    pub fn load(dir: &Path, lang: &str) -> Self {
        let lang = if LANGS.contains(&lang) { lang } else { "en" };
        Self {
            lang: lang.to_string(),
            bundle: load_bundle(dir, lang),
            fallback: load_bundle(dir, "en"),
        }
    }

    pub fn t(&self, key: &str) -> String {
        format_message(&self.bundle, key)
            .or_else(|| format_message(&self.fallback, key))
            .unwrap_or_else(|| key.to_string())
    }

    pub fn plural(&self, key: &str, n: i64) -> String {
        let category = plural_category(&self.lang, n);
        let specific = format!("{key}-{category}");
        let mut text = self.t(&specific);
        if text == specific {
            text = self.t(key);
        }
        text.replace("{ $n }", &n.to_string())
            .replace("{$n}", &n.to_string())
    }
}

fn load_bundle(dir: &Path, lang: &str) -> FluentBundle<FluentResource> {
    let langid: LanguageIdentifier = lang
        .parse()
        .unwrap_or_else(|_| "en".parse().expect("en langid"));
    let mut bundle = FluentBundle::new(vec![langid]);
    let path = dir.join(format!("{lang}.ftl"));
    if let Ok(text) = fs::read_to_string(path) {
        if let Ok(resource) = FluentResource::try_new(text) {
            let _ = bundle.add_resource(resource);
        }
    }
    bundle
}

fn format_message(bundle: &FluentBundle<FluentResource>, key: &str) -> Option<String> {
    let message = bundle.get_message(key)?;
    let pattern = message.value()?;
    let mut errors = Vec::new();
    Some(
        bundle
            .format_pattern(pattern, None, &mut errors)
            .into_owned(),
    )
}

pub fn locale_dir() -> PathBuf {
    let exe = crate::paths::current_exe_dir();
    for candidate in [
        exe.join("locales"),
        exe.join("../locales"),
        exe.join("../../locales"),
        PathBuf::from("locales"),
    ] {
        if candidate.is_dir() {
            return candidate;
        }
    }
    PathBuf::from("locales")
}

pub fn plural_category(lang: &str, n: i64) -> &'static str {
    let n = n.abs();
    match lang {
        "ru" | "uk" | "be" => {
            let mod10 = n % 10;
            let mod100 = n % 100;
            if mod10 == 1 && mod100 != 11 {
                "one"
            } else if (2..=4).contains(&mod10) && !(12..=14).contains(&mod100) {
                "few"
            } else {
                "many"
            }
        }
        "pl" => {
            let mod10 = n % 10;
            let mod100 = n % 100;
            if n == 1 {
                "one"
            } else if (2..=4).contains(&mod10) && !(12..=14).contains(&mod100) {
                "few"
            } else {
                "many"
            }
        }
        "lt" => {
            let mod10 = n % 10;
            let mod100 = n % 100;
            if mod10 == 1 && mod100 != 11 {
                "one"
            } else if (2..=9).contains(&mod10) && !(11..=19).contains(&mod100) {
                "few"
            } else {
                "other"
            }
        }
        _ => {
            if n == 1 {
                "one"
            } else {
                "other"
            }
        }
    }
}

pub fn language_native_name(lang: &str) -> &'static str {
    match lang {
        "ru" => "Русский",
        "en" => "English",
        "be" => "Беларуская",
        "uk" => "Українська",
        "ka" => "ქართული",
        "kk" => "Қазақша",
        "lt" => "Lietuvių",
        "et" => "Eesti",
        "pl" => "Polski",
        "mn" => "Монгол",
        "zh-Hans" => "简体中文",
        _ => "English",
    }
}
