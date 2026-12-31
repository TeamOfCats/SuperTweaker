# Changelog

## 5.0.0 — 2026-12-31

### English
- Two editions: native WPF/SwiftUI/GTK4 and a Slint Rust GUI, both on `supertweaker-core` 5.0.0.
- Catalog schema v5 with 11 language names. Windows 501 / Linux 504 genuine tweaks; macOS 304 after dedupe.
- Interface choice: Simple/Expert, Native/Compact/Contrast, light/dark/system.
- Helper now requires the catalog SHA-256. Baseline schema is 5 and migrates v3/v4 files.
- Fluent `.ftl` locale files for all 11 site languages.

### Русский
- Два издания: нативные WPF/SwiftUI/GTK4 и GUI на Slint, общее ядро 5.0.0.
- Каталог схемы v5 и имена на 11 языках. Windows 501 / Linux 504 честных твика; macOS 304 после удаления дублей.
- Выбор интерфейса: Простой/Эксперт, Нативный/Компактный/Контрастный.
- Helper требует SHA-256 каталога. Baseline схемы 5 переносит файлы v3/v4.
- Файлы Fluent для всех 11 языков сайта.

## 4.0.0 — 2026-12-31

### English
- Replaced the three independent engines (C#, Swift, Python) with one shared Rust core and CLI binary `supertweaker`.
- Native GUIs stay thin: WPF on Windows, SwiftUI on macOS, GTK4/Libadwaita on Linux. They call the core as a subprocess with JSON, which keeps elevation, packaging, and debugging the same on all three platforms.
- Catalogs now carry declarative `ops` (registry, defaults, sysctl, gsettings, service, scheduled task, marker-block). Raw shell remains an explicit `raw_fallback`.
- Baseline snapshots store `existed` plus the original value/type, so restore can delete a key that was missing instead of writing a guessed default.
- `--dry-run` writes nothing. The elevated helper is `--helper apply id1,id2`, loads the catalog only from the install location, and accepts tweak ids only.
- Script export writes PowerShell UTF-8 BOM + CRLF, `.bat` CRLF, and bash/zsh LF, with quoting and `%1` escaping.
- CI builds and tests the core on Windows, macOS, and Linux.
- The packaged core is `supertweaker-core`, so it does not overwrite the `SuperTweaker` GUI on case-insensitive Windows and macOS disks.

### Русский
- Три независимых движка (C#, Swift, Python) заменены одним общим ядром на Rust и CLI `supertweaker`.
- Нативные GUI остаются тонкими: WPF, SwiftUI и GTK4/Libadwaita. Они вызывают ядро как процесс с JSON-выводом — так проще elevation, упаковка и отладка на всех ОС.
- В каталогах появились декларативные `ops`. Сырые shell-команды остаются только с флагом `raw_fallback`.
- Baseline хранит `existed` и исходное значение, поэтому откат удаляет ключ, которого не было, а не пишет выдуманный дефолт.
- `--dry-run` ничего не пишет. Elevated helper: `--helper apply id1,id2`, каталог только из места установки, на вход только id твиков.
- Экспорт скриптов: PowerShell UTF-8 BOM + CRLF, `.bat` CRLF, bash/zsh LF.
- CI собирает и тестирует ядро на трёх ОС.
- Упакованное ядро называется `supertweaker-core`, чтобы на Windows и macOS оно не затирало GUI `SuperTweaker`.

## 3.1.0 — 2026-12-31

### English
- Redesigned the Windows, macOS, and Linux apps: denser native layouts, readable category names, a detail inspector, and real applied-state toggles.
- Added a shared SuperTweaker mark used as the window, bundle, and package icon.
- Added optional Workshop, Terminal, and High contrast themes. The native OS look stays the default.
- Added a CLI on all three apps: `list`, `show`, `apply`, `revert`, `status`, `preset`, and `export`.
- Export writes a standalone PowerShell/`.bat` script on Windows and a bash/zsh script on macOS and Linux.
- Expanded the catalog, then dropped two duplicate or no-op extras (Windows 377 / Linux 359 / macOS 358), tagged by OS version where it matters.
- Fixed Gatekeeper “damaged” reports: ad-hoc `codesign`, quarantine cleanup in CI, and `README_IF_NOT_STARTED.txt` next to the macOS app.
- Fixed empty Settings/Backups pages, untranslated Windows navigation, macOS toggles that never showed applied state, and Linux status checks that ran the entire catalog at launch.
- Baseline now records every tweak that is applied later, and undo for NVMe scheduler plus USB/PCIe power settings restores the saved values.
- Review fixes: hosts permissions, privileged catalog loading, shared admin baseline, atomic writes, locale-independent powercfg restore, and real undo for tweaks whose apply command previously matched undo.
- Credits to Mark Adderly (MakuTweaker) are unchanged.

### Русский
- Переработан интерфейс Windows, macOS и Linux: плотная нативная компоновка, понятные разделы, инспектор твика и реальное состояние переключателей.
- Добавлен общий знак SuperTweaker для окна, бандла и пакета.
- Появились необязательные темы «Мастерская», «Терминал» и «Контраст». Нативный вид ОС остаётся по умолчанию.
- CLI во всех трёх приложениях: `list`, `show`, `apply`, `revert`, `status`, `preset`, `export`.
- Экспорт пишет автономный PowerShell/`.bat` для Windows и bash/zsh для macOS и Linux.
- Каталог расширен на 50 твиков (Windows 377 / Linux 359 / macOS 358) с метками версий ОС.
- Для macOS: ad-hoc подпись, снятие карантина в CI и `README_IF_NOT_STARTED.txt` рядом с приложением, если Gatekeeper пишет «повреждено».
- Исправлены пустые страницы настроек и резервных копий, сырые ключи навигации в Windows, переключатели macOS без состояния и полная проверка каталога при старте Linux.
- Baseline теперь дополняется при каждом новом твике, а откат планировщика NVMe и USB/PCIe возвращает сохранённые значения.
- Благодарность Марку Аддерли (MakuTweaker) сохранена.
