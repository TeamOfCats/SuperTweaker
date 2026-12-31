# Changelog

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
