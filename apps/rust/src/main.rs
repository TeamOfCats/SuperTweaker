slint::include_modules!();

use slint::{ModelRc, SharedString, VecModel};
use supertweaker_core::catalog::Catalog;
use supertweaker_core::paths::{self, Trust};
use std::rc::Rc;

fn main() -> Result<(), slint::PlatformError> {
    let ui = AppWindow::new()?;
    let os_name = supertweaker_core::osinfo::current_os_name();
    let rows = match paths::find_catalog_dir(os_name, Trust::User).and_then(|dir| Catalog::load(&dir, os_name)) {
        Ok(catalog) => catalog
            .tweaks
            .values()
            .take(80)
            .map(|tweak| SharedString::from(format!("{}  {}", tweak.id, tweak.title.text("ru"))))
            .collect::<Vec<_>>(),
        Err(err) => vec![SharedString::from(err.to_string())],
    };
    ui.set_rows(ModelRc::from(Rc::new(VecModel::from(rows))));
    ui.on_refresh({
        let ui = ui.as_weak();
        move || {
            if let Some(ui) = ui.upgrade() {
                ui.set_status_text("Каталог загружен из общего ядра".into());
            }
        }
    });
    ui.run()
}
