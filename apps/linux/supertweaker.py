#!/usr/bin/env python3
"""SuperTweaker v4.0 native Linux GUI (GTK4 + Libadwaita). Never run as root."""
from __future__ import annotations

import json
import os
import threading
import platform
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

CLI_COMMANDS = {"list", "show", "apply", "revert", "status", "preset", "export", "version", "--cli", "--lang"}


def _wants_cli(argv: list[str]) -> bool:
    args = [a for a in argv[1:] if a != "--cli"]
    if not args:
        return "--cli" in argv[1:]
    return args[0] in CLI_COMMANDS or args[0] in {"-h", "--help"}


if _wants_cli(sys.argv):
    from core_client import find_binary

    cleaned = [a for a in sys.argv[1:] if a != "--cli"]
    os.execv(str(find_binary()), [str(find_binary()), "--os", "linux", *cleaned])

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from engine import (  # noqa: E402
    DATA_DIR,
    export_preset,
    import_preset,
    load_catalog,
    load_presets,
    log_event,
)
from core_client import apply_tweak, elevate, export_script, status_many  # noqa: E402

APP_ID = "io.teamofcats.SuperTweaker"
VERSION = "5.0.0"
LANGS = [
    ("ru", "Русский"),
    ("en", "English"),
    ("be", "Беларуская"),
    ("uk", "Українська"),
    ("ka", "ქართული"),
    ("kk", "Қазақша"),
    ("lt", "Lietuvių"),
    ("et", "Eesti"),
    ("pl", "Polski"),
    ("mn", "Монгол"),
    ("zh-Hans", "简体中文"),
]
SETTINGS_PATH = DATA_DIR / "settings.json"

STRINGS = {
    "ru": {
        "app": "SuperTweaker",
        "quick": "Быстрая настройка",
        "presets": "Подборки",
        "backups": "Резервные копии и откат",
        "settings": "Настройки",
        "about": "О программе",
        "tools": "Инструменты",
        "search": "Поиск по каталогу",
        "apply": "Применить",
        "undo": "Откатить",
        "run": "Выполнить",
        "details": "Состав",
        "dry": "Показать команды",
        "export_script": "Экспорт скрипта",
        "root_refuse": "SuperTweaker нельзя запускать от root. Запустите приложение из обычной пользовательской сессии.",
        "need_root": "Нужны права root для {n} из {m} выбранных твиков",
        "credits": "Спасибо Марку Аддерли (Mark Adderly), автору MakuTweaker. SuperTweaker вдохновлён MakuTweaker: идея «Быстрой настройки», плотная нативная компоновка и поиск. Марк лично разрешил использовать идеи и наработки MakuTweaker.",
        "retry": "Повторить",
        "export_log": "Экспорт диагностического лога",
        "lang": "Язык",
        "theme": "Оформление",
        "scheme": "Светлая / тёмная",
        "sysinfo": "Сведения о системе",
        "procs": "Процессы",
        "services": "Службы",
        "applied": "Применён",
        "error": "Ошибка",
        "info": "Справка",
        "cli_hint": "Терминал: supertweaker list | apply | revert | preset | export",
        "cancel": "Отмена",
        "user_only": "Применить только без прав root ({k})",
        "request_root": "Запросить права root и применить все",
        "show_applied": "Показать уже применённые ({n})",
        "apply_selected": "Применить выбранные ({k})",
        "snapshot": "Создать снимок перед применением",
        "nothing": "Ничего не найдено по запросу «{q}»",
        "reset_search": "Сбросить поиск",
        "all": "Все",
        "safe": "Безопасные",
        "needs_restart": "Требуют перезагрузки",
        "not_applied": "Только не применённые",
        "already": "Все базовые твики уже применены.",
        "show_applied_btn": "Показать применённые",
        "go_categories": "Перейти к категориям",
        "manual": "Только вручную",
        "retry_rights": "Запрос прав отменён. Применено {k} твиков без прав root, {n} пропущено.",
        "version": "Версия {v}",
        "copy_sys": "Копировать сведения о системе",
        "copied": "Сведения о системе скопированы",
        "project": "Проект",
        "libraries": "Используемые библиотеки",
        "mit": "Текст лицензии MIT",
        "lang_ru": "Русский",
        "lang_en": "English",
        "scheme_system": "Системная",
        "scheme_light": "Светлая",
        "scheme_dark": "Тёмная",
        "restore": "Восстановить",
        "delete": "Удалить",
        "protected": "Защищённый снимок нельзя удалить",
        "native": "Как в системе",
        "workshop": "Мастерская",
        "terminal": "Терминал",
        "contrast": "Контраст",
        "count": "{n} твиков",
        "admin": "нужен root",
        "restart": "перезапуск: {v}",
    },
    "en": {
        "app": "SuperTweaker",
        "quick": "Quick Setup",
        "presets": "Collections",
        "backups": "Backups & Restore",
        "settings": "Settings",
        "about": "About",
        "tools": "Tools",
        "search": "Search the catalog",
        "apply": "Apply",
        "undo": "Undo",
        "run": "Run",
        "details": "Details",
        "dry": "Show commands",
        "export_script": "Export script",
        "root_refuse": "SuperTweaker must not run as root. Start it from a normal user session.",
        "need_root": "Root privileges are needed for {n} of {m} selected tweaks",
        "credits": "Thanks to Mark Adderly, the author of MakuTweaker. SuperTweaker is inspired by MakuTweaker: Quick Setup, the dense native layout, and catalog search. Mark personally gave permission to use MakuTweaker's ideas and work.",
        "retry": "Retry",
        "export_log": "Export diagnostic log",
        "lang": "Language",
        "theme": "Appearance",
        "scheme": "Light / dark",
        "sysinfo": "System info",
        "procs": "Processes",
        "services": "Services",
        "applied": "Applied",
        "error": "Error",
        "info": "Info",
        "cli_hint": "Terminal: supertweaker list | apply | revert | preset | export",
        "cancel": "Cancel",
        "user_only": "Apply only tweaks without root rights ({k})",
        "request_root": "Request root rights and apply all",
        "show_applied": "Show already applied ({n})",
        "apply_selected": "Apply selected ({k})",
        "snapshot": "Create a snapshot before applying",
        "nothing": "Nothing found for “{q}”",
        "reset_search": "Reset search",
        "all": "All",
        "safe": "Safe",
        "needs_restart": "Needs restart",
        "not_applied": "Not applied only",
        "already": "All basic tweaks are already applied.",
        "show_applied_btn": "Show applied",
        "go_categories": "Go to categories",
        "manual": "Manual only",
        "retry_rights": "Rights request cancelled. Applied {k} tweaks without root rights, skipped {n}.",
        "version": "Version {v}",
        "copy_sys": "Copy system info",
        "copied": "System info copied",
        "project": "Project",
        "libraries": "Libraries",
        "mit": "MIT license text",
        "lang_ru": "Russian",
        "lang_en": "English",
        "scheme_system": "System",
        "scheme_light": "Light",
        "scheme_dark": "Dark",
        "restore": "Restore",
        "delete": "Delete",
        "protected": "The protected snapshot cannot be deleted",
        "native": "Match the system",
        "workshop": "Workshop",
        "terminal": "Terminal",
        "contrast": "High contrast",
        "count": "{n} tweaks",
        "admin": "needs root",
        "restart": "restart: {v}",
    },
}

CATEGORIES = [
    ("quick", "quick"),
    ("presets", "presets"),
    ("system", "system"),
    ("privacy", "privacy"),
    ("ui-explorer", "ui-explorer"),
    ("network", "network"),
    ("gaming", "gaming"),
    ("services", "services"),
    ("power", "power"),
    ("cleanup", "cleanup"),
    ("security-update", "security-update"),
    ("tools", "tools"),
    ("backups", "backups"),
    ("settings", "settings"),
    ("about", "about"),
]


def load_settings() -> dict:
    if SETTINGS_PATH.exists():
        try:
            return json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def save_settings(data: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


SETTINGS = load_settings()
LANG = os.environ.get("SUPERTWEAKER_LANG") or SETTINGS.get("lang") or "ru"


def t(key: str) -> str:
    return STRINGS.get(LANG, STRINGS["ru"]).get(key, key)


def loc(value) -> str:
    if isinstance(value, dict):
        return value.get(LANG) or value.get("en") or value.get("ru") or ""
    return str(value or "")


class SuperTweakerApp(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.catalog = load_catalog("linux")
        self.presets = load_presets()
        self.status: dict[str, str] = {}
        self.errors: dict[str, str] = {}
        self.start_page = os.environ.get("SUPERTWEAKER_PAGE", "quick")
        self.current = self.start_page
        self.nav_ready = False
        self.query = ""
        self.search_filter = "all"
        self.show_applied = False
        self.quick_selected: set[str] = set()
        self.quick_apply_btn: Gtk.Button | None = None
        self.make_snapshot = True
        self.rights_banner = ""
        self.core_banner = ""
        self.busy = False
        self.skipped_admin: list[str] = []
        self.baseline_ready = False
        self.css_provider: Gtk.CssProvider | None = None
        self.theme_name = SETTINGS.get("theme") or "native"
        self.scheme = os.environ.get("SUPERTWEAKER_SCHEME") or SETTINGS.get("scheme") or "system"
        if os.environ.get("SUPERTWEAKER_MODE"):
            SETTINGS["mode"] = os.environ["SUPERTWEAKER_MODE"]

    def do_activate(self) -> None:  # noqa: N802
        if os.geteuid() == 0:
            dialog = Gtk.AlertDialog(message=t("root_refuse"))
            dialog.show()
            log_event({"op": "startup", "exitCode": 1, "stderr": "refused root GUI"})
            self.quit()
            return
        self.win = Adw.ApplicationWindow(application=self, title="SuperTweaker")
        self.win.set_default_size(1180, 760)
        self.win.set_size_request(920, 620)
        icon = HERE / "supertweaker.png"
        display = Gdk.Display.get_default()
        if display is not None and icon.exists():
            theme = Gtk.IconTheme.get_for_display(display)
            theme.add_search_path(str(HERE))
            try:
                self.win.set_icon_name("supertweaker")
            except Exception:
                pass
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.title = Adw.WindowTitle(title="SuperTweaker", subtitle=t("quick"))
        header.set_title_widget(self.title)
        toolbar.add_top_bar(header)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.on_key)
        self.win.add_controller(keys)

        split = Adw.NavigationSplitView()
        sidebar_page = Adw.NavigationPage(title="SuperTweaker")
        sidebar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        brand = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        brand.set_margin_start(14)
        brand.set_margin_end(14)
        brand.set_margin_top(12)
        brand.set_margin_bottom(8)
        if icon.exists():
            picture = Gtk.Image.new_from_file(str(icon))
            picture.set_pixel_size(28)
            brand.append(picture)
        brand_label = Gtk.Label(label="SuperTweaker", xalign=0)
        brand_label.add_css_class("heading")
        brand.append(brand_label)
        sidebar_box.append(brand)
        self.nav = Gtk.ListBox()
        self.nav.add_css_class("navigation-sidebar")
        self.nav.connect("row-selected", self.on_nav)
        footer_keys = {"backups", "settings", "about"}
        self.nav_footer = Gtk.ListBox()
        self.nav_footer.add_css_class("navigation-sidebar")
        self.nav_footer.connect("row-selected", self.on_nav)
        for key, _label_key in CATEGORIES:
            if key in {"system", "privacy", "ui-explorer", "network", "gaming", "services", "power", "cleanup", "security-update", "tools"}:
                if not any(item.get("ui_category") == key for item in self.catalog):
                    continue
            row = Gtk.ListBoxRow()
            label = Gtk.Label(label=self.nav_label(key), xalign=0)
            label.set_margin_start(12)
            label.set_margin_end(12)
            label.set_margin_top(6)
            label.set_margin_bottom(6)
            row.set_child(label)
            row.nav_key = key
            if key in footer_keys:
                self.nav_footer.append(row)
            else:
                self.nav.append(row)
        scroller = Gtk.ScrolledWindow()
        scroller.set_child(self.nav)
        scroller.set_vexpand(True)
        sidebar_box.append(scroller)
        sidebar_box.append(self.nav_footer)
        sidebar_page.set_child(sidebar_box)
        split.set_sidebar(sidebar_page)

        content_page = Adw.NavigationPage(title="SuperTweaker")
        content_toolbar = Adw.ToolbarView()
        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)
        content_toolbar.set_content(self.stack)
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        footer.set_margin_start(12)
        footer.set_margin_end(12)
        footer.set_margin_top(6)
        footer.set_margin_bottom(6)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(t("search"))
        self.search.set_hexpand(True)
        self.search.connect("search-changed", self.on_search)
        footer.append(self.search)
        content_toolbar.add_bottom_bar(footer)
        content_page.set_child(content_toolbar)
        split.set_content(content_page)
        toolbar.set_content(split)
        self.win.set_content(toolbar)
        self.apply_theme()
        self.rebuild()
        self.win.present()
        # Gtk.ListBox selects the first sidebar row when the window maps, so restore
        # the requested page after that happens.
        GLib.idle_add(self.restore_start_page)

    def nav_label(self, key: str) -> str:
        labels = {
            "quick": t("quick"),
            "presets": t("presets"),
            "system": "Система и производительность" if LANG == "ru" else "System & Performance",
            "privacy": "Конфиденциальность" if LANG == "ru" else "Privacy",
            "ui-explorer": "Интерфейс" if LANG == "ru" else "UI & File Manager",
            "network": "Сеть" if LANG == "ru" else "Network",
            "gaming": "Игры, звук и GPU" if LANG == "ru" else "Gaming, Audio & GPU",
            "services": "Службы" if LANG == "ru" else "Services",
            "power": "Питание" if LANG == "ru" else "Power",
            "cleanup": "Очистка" if LANG == "ru" else "Cleanup",
            "security-update": "Безопасность" if LANG == "ru" else "Security",
            "tools": "Каталог инструментов" if LANG == "ru" else "Tools catalog",
            "tools-page": t("tools"),
            "backups": t("backups"),
            "settings": t("settings"),
            "about": t("about"),
        }
        return labels.get(key, key)

    def restore_start_page(self) -> bool:
        self.nav_ready = True
        self.current = self.start_page
        self.select_nav(self.current)
        self.title.set_subtitle(self.nav_label(self.current))
        self.rebuild()
        self.refresh_visible_status()
        return False

    def select_nav(self, key: str) -> None:
        for box in (self.nav, getattr(self, "nav_footer", None)):
            if box is None:
                continue
            row = box.get_first_child()
            while row is not None:
                if getattr(row, "nav_key", None) == key:
                    if box is self.nav:
                        self.nav_footer.unselect_all()
                    else:
                        self.nav.unselect_all()
                    box.select_row(row)
                    return
                row = row.get_next_sibling()

    def on_nav(self, box, row) -> None:
        if row is None or not self.nav_ready:
            return
        other = self.nav_footer if box is self.nav else self.nav
        other.unselect_all()
        self.current = row.nav_key
        self.title.set_subtitle(self.nav_label(self.current))
        self.rebuild()
        GLib.idle_add(self.refresh_visible_status)

    def on_search(self, entry: Gtk.SearchEntry) -> None:
        self.query = entry.get_text().strip().lower()
        self.rebuild()

    def visible_items(self) -> list[dict]:
        if self.query:
            return [item for item in self.catalog if self.matches(item)]
        if self.current == "quick":
            ids = set(self.presets["quick"]["tweaks"]["linux"])
            return [item for item in self.catalog if item["id"] in ids]
        if self.current in {"presets", "about", "settings", "backups", "tools-page"}:
            return []
        return [item for item in self.catalog if item.get("ui_category") == self.current]

    def refresh_visible_status(self) -> bool:
        visible = [item["id"] for item in self.visible_items() if item.get("control_type") != "info"]

        def work() -> None:
            try:
                found = status_many(visible)
                error = ""
            except Exception as exc:  # noqa: BLE001
                found, error = {}, str(exc)

            def done() -> bool:
                if error:
                    self.core_banner = "Ядро не найдено / неверный ответ"
                else:
                    self.core_banner = ""
                    self.status.update(found)
                self.rebuild()
                return False

            GLib.idle_add(done)

        threading.Thread(target=work, daemon=True).start()
        return False

    def rebuild(self) -> None:
        child = self.stack.get_child_by_name("page")
        if child is not None:
            self.stack.remove(child)
        page = self.build_page()
        self.stack.add_named(page, "page")
        self.stack.set_visible_child_name("page")

    def build_page(self) -> Gtk.Widget:
        if self.core_banner:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            banner.set_margin_start(12)
            banner.set_margin_end(12)
            banner.set_margin_top(8)
            label = Gtk.Label(label=self.core_banner, wrap=True, xalign=0)
            label.set_hexpand(True)
            retry = Gtk.Button(label=t("retry"))
            retry.connect("clicked", lambda *_: self.refresh_visible_status())
            banner.append(label)
            banner.append(retry)
            box.append(banner)
            box.append(self.page_body())
            return box
        if self.rights_banner:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            banner.set_margin_start(12)
            banner.set_margin_end(12)
            banner.set_margin_top(8)
            label = Gtk.Label(label=self.rights_banner, wrap=True, xalign=0)
            label.set_hexpand(True)
            retry = Gtk.Button(label=t("retry"))
            retry.connect("clicked", lambda *_: self.retry_rights())
            banner.append(label)
            banner.append(retry)
            box.append(banner)
            box.append(self.page_body())
            return box
        return self.page_body()

    def page_body(self) -> Gtk.Widget:
        if self.query:
            items = [item for item in self.catalog if self.matches(item) and self.passes_filter(item)]
            return self.search_page(items)
        if self.current == "quick":
            return self.quick_page()
        if self.current == "presets":
            return self.presets_page()
        if self.current == "about":
            return self.about_page()
        if self.current == "settings":
            return self.settings_page()
        if self.current == "backups":
            return self.backups_page()
        items = [item for item in self.catalog if item.get("ui_category") == self.current]
        return self.tweak_list(items)

    def matches(self, item: dict) -> bool:
        title = item.get("title") or {}
        desc = item.get("description") or {}
        blob = " ".join(
            [
                item["id"],
                title.get("ru", "") if isinstance(title, dict) else str(title),
                title.get("en", "") if isinstance(title, dict) else "",
                desc.get("ru", "") if isinstance(desc, dict) else str(desc),
                desc.get("en", "") if isinstance(desc, dict) else "",
                item.get("apply", ""),
                " ".join(item.get("tags") or []),
            ]
        ).lower()
        return self.query in blob

    def passes_filter(self, item: dict) -> bool:
        if self.search_filter == "safe":
            return item.get("risk") == "safe"
        if self.search_filter == "restart":
            return (item.get("requires_restart") or "none") != "none"
        if self.search_filter == "idle":
            return self.status.get(item["id"]) != "applied"
        return True

    def search_page(self, items: list[dict]) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        filters = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        filters.add_css_class("linked")
        for key, label in (("all", "all"), ("safe", "safe"), ("restart", "needs_restart"), ("idle", "not_applied")):
            btn = Gtk.ToggleButton(label=t(label))
            btn.set_active(self.search_filter == key)
            btn.connect("toggled", self.on_filter, key)
            filters.append(btn)
        box.append(filters)
        if not items:
            empty = Gtk.Label(label=t("nothing").format(q=self.query))
            reset = Gtk.Button(label=t("reset_search"))
            reset.connect("clicked", lambda *_: self.reset_search())
            box.append(empty)
            box.append(reset)
            return box
        box.append(self.tweak_list(items))
        return box

    def on_filter(self, button: Gtk.ToggleButton, key: str) -> None:
        if button.get_active() and self.search_filter != key:
            self.search_filter = key
            self.rebuild()

    def reset_search(self) -> None:
        self.query = ""
        self.search.set_text("")
        self.rebuild()

    def on_key(self, _controller, keyval, _keycode, state) -> bool:
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        if ctrl and keyval in (Gdk.KEY_f, Gdk.KEY_k, Gdk.KEY_F, Gdk.KEY_K):
            self.search.grab_focus()
            return True
        if keyval == Gdk.KEY_Escape:
            if self.search.get_text():
                self.reset_search()
                return True
            self.win.grab_focus()
        return False

    def quick_page(self) -> Gtk.Widget:
        ids = list(self.presets["quick"]["tweaks"]["linux"])
        catalog = {item["id"]: item for item in self.catalog}
        items = [catalog[i] for i in ids if i in catalog]
        applied = [item for item in items if self.status.get(item["id"]) == "applied"]
        visible = items if self.show_applied else [item for item in items if self.status.get(item["id"]) != "applied"]
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=t("quick"), description="Безопасные настройки для первого запуска после установки системы." if LANG == "ru" else "Safe settings for a fresh system setup.")
        show = Gtk.CheckButton(label=t("show_applied").format(n=len(applied)))
        show.set_active(self.show_applied)
        show.connect("toggled", self.on_show_applied)
        group.set_header_suffix(show)
        if not visible:
            empty = Adw.ActionRow(title=t("already"))
            show_btn = Gtk.Button(label=t("show_applied_btn"))
            show_btn.connect("clicked", lambda *_: self.force_show_applied())
            go = Gtk.Button(label=t("go_categories"))
            go.connect("clicked", lambda *_: self.goto_categories())
            empty.add_suffix(show_btn)
            empty.add_suffix(go)
            group.add(empty)
        for item in visible:
            row = Adw.ActionRow(title=loc(item.get("title")))
            check = Gtk.CheckButton()
            applied_now = self.status.get(item["id"]) == "applied"
            check.set_sensitive(not applied_now)
            check.set_active(item["id"] in self.quick_selected and not applied_now)
            check.connect("toggled", self.on_quick_check, item["id"])
            row.add_prefix(check)
            if applied_now:
                mark = Gtk.Label(label=t("applied"))
                mark.add_css_class("dim-label")
                row.add_suffix(mark)
            group.add(row)
        snap = Gtk.CheckButton(label=t("snapshot"))
        snap.set_active(self.make_snapshot)
        snap.connect("toggled", lambda btn: setattr(self, "make_snapshot", btn.get_active()))
        apply_btn = Gtk.Button(label=t("apply_selected").format(k=len(self.quick_selected)))
        apply_btn.add_css_class("suggested-action")
        apply_btn.set_sensitive(bool(self.quick_selected))
        apply_btn.connect("clicked", lambda *_: self.apply_ids(sorted(self.quick_selected)))
        self.quick_apply_btn = apply_btn
        actions = Adw.ActionRow(title="")
        actions.add_prefix(snap)
        actions.add_suffix(apply_btn)
        group.add(actions)
        page.add(group)
        return page

    def on_show_applied(self, button: Gtk.CheckButton) -> None:
        self.show_applied = button.get_active()
        self.rebuild()

    def force_show_applied(self) -> None:
        self.show_applied = True
        self.rebuild()

    def goto_categories(self) -> None:
        self.current = "system"
        self.select_nav("system")
        self.rebuild()

    def on_quick_check(self, button: Gtk.CheckButton, tweak_id: str) -> None:
        if button.get_active():
            self.quick_selected.add(tweak_id)
        else:
            self.quick_selected.discard(tweak_id)
        if self.quick_apply_btn is not None:
            self.quick_apply_btn.set_label(t("apply_selected").format(k=len(self.quick_selected)))
            self.quick_apply_btn.set_sensitive(bool(self.quick_selected))

    def tweak_list(self, items: list[dict], batch: bool = False) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=self.nav_label(self.current) if not self.query else t("search"))
        group.set_description(t("count").format(n=len(items)))
        if batch:
            apply_btn = Gtk.Button(label=t("apply"))
            apply_btn.set_valign(Gtk.Align.CENTER)
            apply_btn.add_css_class("suggested-action")
            apply_btn.connect("clicked", lambda *_: self.apply_ids([i["id"] for i in items]))
            group.set_header_suffix(apply_btn)
        for item in items:
            group.add(self.tweak_row(item))
        page.add(group)
        return page

    def tweak_row(self, item: dict) -> Gtk.Widget:
        title = loc(item.get("title"))
        control = item.get("control_type") or item.get("control") or "toggle"
        if item.get("manual_only"):
            row = Adw.ActionRow(title=title, subtitle=t("manual"))
            btn = Gtk.Button(label=t("manual"))
            btn.connect("clicked", lambda *_: self.confirm_manual(item))
            row.add_suffix(btn)
        elif control == "info":
            row = Adw.ActionRow(title=title)
        elif control == "action" or not item.get("reversible"):
            row = Adw.ActionRow(title=title)
            btn = Gtk.Button(label=t("run"))
            btn.connect("clicked", lambda *_: self.apply_ids([item["id"]]))
            row.add_suffix(btn)
        else:
            row = Adw.SwitchRow(title=title)
            row.set_active(self.status.get(item["id"]) == "applied")
            row.connect("notify::active", self.on_toggle, item)
        help_btn = Gtk.MenuButton(icon_name="dialog-question-symbolic")
        help_btn.set_tooltip_text(loc(item.get("description")))
        help_btn.set_has_frame(False)
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_top(8)
        box.set_margin_bottom(8)
        box.set_margin_start(8)
        box.set_margin_end(8)
        desc = Gtk.Label(label=loc(item.get("description")), wrap=True, xalign=0)
        cmd = Gtk.Label(label=item.get("apply", ""), wrap=True, xalign=0)
        cmd.add_css_class("monospace")
        risk = Gtk.Label(label=f"{item.get('risk')} · {item.get('id')}", xalign=0)
        box.append(desc)
        box.append(cmd)
        box.append(risk)
        if item.get("reversible"):
            undo = Gtk.Button(label=t("undo"))
            undo.connect("clicked", lambda *_: self.undo_id(item["id"]))
            box.append(undo)
        pop.set_child(box)
        help_btn.set_popover(pop)
        row.add_suffix(help_btn)
        if item["id"] in self.errors:
            err = Gtk.Label(label=self.errors[item["id"]])
            err.add_css_class("error")
            row.add_suffix(err)
            retry = Gtk.Button(label=t("retry"))
            retry.connect("clicked", lambda *_: self.apply_ids([item["id"]]))
            row.add_suffix(retry)
        return row

    def confirm_manual(self, item: dict) -> None:
        dialog = Adw.AlertDialog(heading=loc(item.get("title")), body=loc(item.get("description")) + "\n\n" + item.get("apply", ""))
        dialog.add_response("cancel", t("cancel"))
        dialog.add_response("apply", t("apply"))
        dialog.connect("response", lambda _d, resp: self.apply_ids([item["id"]]) if resp == "apply" else None)
        dialog.present(self.win)

    def on_toggle(self, row: Adw.SwitchRow, _pspec, item: dict) -> None:
        if row.get_active():
            self.apply_ids([item["id"]])
        elif item.get("reversible"):
            self.undo_id(item["id"])

    def change_preview(self, items: list[dict]) -> str:
        lines = ["Что изменится" if LANG == "ru" else "What will change", "Было → Станет" if LANG == "ru" else "Was → Will become"]
        for item in items:
            risk = item.get("risk", "")
            restart = item.get("requires_restart", "none")
            irreversible = "" if item.get("reversible") else (" · необратимо" if LANG == "ru" else " · irreversible")
            lines.append(f"{loc(item.get('title'))}: {self.status.get(item['id'], 'idle')} → applied · {risk} · {restart}{irreversible}")
            lines.append(item.get("apply", ""))
        return "\n".join(lines)

    def apply_ids(self, ids: list[str]) -> None:
        catalog = {item["id"]: item for item in self.catalog}
        selected = [catalog[i] for i in ids if i in catalog]
        if selected and os.environ.get("SUPERTWEAKER_SCREENSHOT") != "1":
            dialog = Adw.AlertDialog(
                heading="Что изменится" if LANG == "ru" else "What will change",
                body=self.change_preview(selected),
            )
            dialog.add_response("cancel", t("cancel"))
            dialog.add_response("apply", t("apply"))
            dialog.connect("response", lambda _d, resp, chosen=ids: self.apply_ids_confirmed(chosen) if resp == "apply" else None)
            dialog.present(self.win)
            return
        self.apply_ids_confirmed(ids)

    def apply_ids_confirmed(self, ids: list[str]) -> None:
        catalog = {item["id"]: item for item in self.catalog}
        selected = [catalog[i] for i in ids if i in catalog]
        admin = [item for item in selected if item.get("requires_admin")]
        user = [item for item in selected if not item.get("requires_admin")]
        if admin:
            dialog = Adw.AlertDialog(
                heading=t("need_root").format(n=len(admin), m=len(selected)),
                body="Root-операции выполняет helper через pkexec. GUI остаётся в пользовательской сессии."
                if LANG == "ru"
                else "Root operations go through pkexec. The GUI stays in the user session.",
            )
            names = "\n".join(loc(item.get("title")) for item in admin)
            commands = "\n".join(item.get("apply", "") for item in admin)
            dialog.set_body(
                (("Эти твики записывают системные файлы или управляют службами.\n" if LANG == "ru" else "These tweaks change system-wide settings that require root.\n")
                 + names
                 + ("\n\nЕщё {k} твиков будут применены без запроса прав.".format(k=len(user)) if user and LANG == "ru" else ("\n\n{k} more tweaks will apply without a rights prompt.".format(k=len(user)) if user else ""))
                 + "\n\n" + (("Показать точные команды:\n" if LANG == "ru" else "Exact commands:\n") + commands))
            )
            dialog.add_response("cancel", t("cancel"))
            if user:
                dialog.add_response("user", t("user_only").format(k=len(user)))
            dialog.add_response("all", t("request_root"))
            dialog.set_response_appearance("all", Adw.ResponseAppearance.SUGGESTED)
            dialog.connect("response", self.on_admin_response, user, admin)
            dialog.present(self.win)
            return
        self.run_batch(user, admin=[])

    def on_admin_response(self, _dialog, response: str, user: list[dict], admin: list[dict]) -> None:
        if response == "cancel":
            return
        if response == "user":
            self.run_batch(user, admin=[])
            return
        self.run_batch(user, admin=admin)

    def run_batch(self, user: list[dict], admin: list[dict]) -> None:
        if self.busy:
            return
        self.busy = True
        total = len(user) + len(admin)
        self.core_banner = f"0 / {total}"

        def work() -> None:
            self._run_batch_sync(user, admin)

        threading.Thread(target=work, daemon=True).start()

    def _run_batch_sync(self, user: list[dict], admin: list[dict]) -> None:
        for item in user:
            result = apply_tweak(item["id"], "apply")
            if result.get("exitCode") != 0:
                self.errors[item["id"]] = result.get("stderr") or t("error")
            else:
                self.errors.pop(item["id"], None)
                self.status[item["id"]] = "applied"
        if admin:
            ids = [item["id"] for item in admin]
            payload = elevate(ids, "apply")
            if payload.get("exitCode") not in (0, None) and not payload.get("results"):
                self.rights_banner = t("retry_rights").format(k=len(user), n=len(admin))
                self.skipped_admin = ids
            else:
                by_result = {row.get("tweakId"): row for row in payload.get("results") or []}
                for tweak_id in ids:
                    result = by_result.get(tweak_id) or {"exitCode": 1, "stderr": payload.get("stderr") or t("error")}
                    if result.get("exitCode") != 0:
                        self.errors[tweak_id] = result.get("stderr") or t("error")
                    else:
                        self.errors.pop(tweak_id, None)
                        self.status[tweak_id] = "applied"
        self.busy = False
        if self.core_banner.endswith(str(len(user) + len(admin))) or " / " in self.core_banner:
            self.core_banner = ""
        GLib.idle_add(self.rebuild)

    def retry_rights(self) -> None:
        ids = list(self.skipped_admin)
        self.rights_banner = ""
        self.skipped_admin = []
        if ids:
            self.apply_ids(ids)
        else:
            self.rebuild()

    def undo_id(self, tweak_id: str) -> None:
        item = next(tweak for tweak in self.catalog if tweak["id"] == tweak_id)
        if item.get("requires_admin"):
            payload = elevate([tweak_id], "restore")
            rows = payload.get("results") or []
            result = rows[0] if rows else {"exitCode": payload.get("exitCode") or 1, "stderr": payload.get("stderr") or t("error")}
        else:
            result = apply_tweak(tweak_id, "restore")
        if result.get("exitCode") != 0:
            self.errors[tweak_id] = result.get("stderr") or t("error")
        else:
            self.status[tweak_id] = "idle"
            self.errors.pop(tweak_id, None)
        self.rebuild()

    def presets_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=t("presets"))
        for preset_id in ("video", "gaming", "streaming", "dev", "privacy", "battery", "audio"):
            preset = self.presets[preset_id]
            ids = preset["tweaks"]["linux"]
            applied_n = sum(1 for tid in ids if self.status.get(tid) == "applied")
            row = Adw.ActionRow(
                title=loc(preset["title"]),
                subtitle=f"{loc(preset['summary'])} · {len(ids)} · {applied_n} " + ("уже применено" if LANG == "ru" else "already applied"),
            )
            details = Gtk.Button(label=t("details"))
            details.set_valign(Gtk.Align.CENTER)
            details.connect("clicked", lambda *_, p=preset: self.show_preset(p))
            apply_btn = Gtk.Button(label=t("apply"))
            apply_btn.set_valign(Gtk.Align.CENTER)
            apply_btn.add_css_class("suggested-action")
            apply_btn.connect("clicked", lambda *_, p=preset: self.show_preset(p))
            export_btn = Gtk.Button(label=t("export_script"))
            export_btn.set_valign(Gtk.Align.CENTER)
            export_btn.connect("clicked", lambda *_, p=preset: self.export_preset_script(p))
            row.add_suffix(details)
            row.add_suffix(export_btn)
            row.add_suffix(apply_btn)
            group.add(row)
        page.add(group)
        return page

    def export_preset_script(self, preset: dict) -> None:
        ids = preset["tweaks"]["linux"]
        dest = DATA_DIR / f"supertweaker-{preset['id']}.sh"
        export_script(ids, dest, "bash")
        dialog = Adw.AlertDialog(heading=t("export_script"), body=str(dest))
        dialog.add_response("ok", "OK")
        dialog.present(self.win)

    def show_preset(self, preset: dict) -> None:
        ids = preset["tweaks"]["linux"]
        catalog = {item["id"]: item for item in self.catalog}
        chosen: set[str] = set()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for tweak_id in ids:
            item = catalog.get(tweak_id)
            if not item:
                continue
            applied_now = self.status.get(tweak_id) == "applied"
            experimental = item.get("risk") == "experimental" or item.get("manual_only")
            conflict = next((other for other in item.get("conflicts_with") or [] if self.status.get(other) == "applied" or other in ids), None)
            label = loc(item.get("title"))
            if applied_now:
                label += " · " + t("applied")
            elif conflict:
                label += " · " + ("Конфликт: " if LANG == "ru" else "Conflict: ") + conflict
            elif experimental:
                label += " · " + item.get("risk", "")
            check = Gtk.CheckButton(label=label)
            default_on = not applied_now and not experimental and not conflict
            check.set_active(default_on)
            check.set_sensitive(not applied_now)
            if default_on:
                chosen.add(tweak_id)
            check.connect("toggled", lambda btn, i=tweak_id: chosen.add(i) if btn.get_active() else chosen.discard(i))
            box.append(check)
        commands = Gtk.Expander(label=t("dry"))
        commands.set_child(Gtk.Label(label="\n".join(catalog[i]["apply"] for i in ids if i in catalog), wrap=True, xalign=0))
        box.append(commands)
        dialog = Adw.AlertDialog(heading=f"{loc(preset['title'])} · {len(ids)}", body="")
        dialog.set_extra_child(box)
        dialog.add_response("cancel", t("cancel"))
        dialog.add_response("apply", t("apply"))
        dialog.connect("response", lambda _d, resp: self.apply_ids(sorted(chosen)) if resp == "apply" else None)
        dialog.present(self.win)

    def about_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=t("about"))
        group.add(Adw.ActionRow(title="SuperTweaker", subtitle=t("version").format(v=VERSION)))
        group.add(Adw.ActionRow(title=t("sysinfo"), subtitle=f"{platform.system()} {platform.release()} {platform.machine()}"))
        copy = Gtk.Button(label=t("copy_sys"))
        copy.connect("clicked", self.copy_sysinfo)
        group.add(copy)
        credits = Adw.PreferencesGroup(title="Благодарности" if LANG == "ru" else "Credits & Inspiration")
        text = Gtk.Label(label=t("credits"), wrap=True, xalign=0)
        credits.add(text)
        link = Gtk.LinkButton(uri="https://github.com/MarkAdderly/MakuTweaker", label="MakuTweaker на GitHub" if LANG == "ru" else "MakuTweaker on GitHub")
        credits.add(link)
        mit = Gtk.Button(label=t("mit"))
        mit.connect("clicked", self.show_mit)
        credits.add(mit)
        project = Adw.PreferencesGroup(title=t("project"))
        project.add(Adw.ActionRow(title="github.com/TeamOfCats/SuperTweaker", subtitle="MIT"))
        project.add(Gtk.LinkButton(uri="https://github.com/TeamOfCats/SuperTweaker/issues", label="Сообщить о проблеме" if LANG == "ru" else "Report an issue"))
        libs = Adw.PreferencesGroup(title=t("libraries"))
        libs.add(Adw.ActionRow(title="GTK4", subtitle="LGPL-2.1+"))
        libs.add(Adw.ActionRow(title="Libadwaita", subtitle="LGPL-2.1+"))
        page.add(group)
        page.add(credits)
        page.add(project)
        page.add(libs)
        return page

    def copy_sysinfo(self, *_args) -> None:
        text = f"SuperTweaker {VERSION}\n{platform.platform()}\n{platform.machine()}\nlang={LANG}\npkexec={'yes' if shutil.which('pkexec') else 'no'}"
        display = Gdk.Display.get_default()
        if display is not None:
            display.get_clipboard().set(text)
        dialog = Adw.AlertDialog(heading=t("copied"), body=text)
        dialog.add_response("ok", "OK")
        dialog.present(self.win)

    def show_mit(self, *_args) -> None:
        license_path = Path(__file__).resolve().parents[2] / "LICENSE"
        body = license_path.read_text(encoding="utf-8") if license_path.exists() else "MIT License"
        dialog = Adw.AlertDialog(heading=t("mit"), body=body)
        dialog.add_response("ok", "OK")
        dialog.present(self.win)

    def settings_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=t("settings"))
        lang = Adw.ComboRow(title=t("lang"))
        lang.set_model(Gtk.StringList.new([name for _code, name in LANGS]))
        lang.set_selected(next((i for i, (code, _name) in enumerate(LANGS) if code == LANG), 0))
        lang.connect("notify::selected", self.on_lang)
        mode = Adw.ComboRow(title="Режим" if LANG == "ru" else "Mode")
        mode.set_model(Gtk.StringList.new(["Простой" if LANG == "ru" else "Simple", "Эксперт" if LANG == "ru" else "Expert"]))
        mode.set_selected(0 if SETTINGS.get("mode", "simple") == "simple" else 1)
        mode.connect("notify::selected", self.on_mode)
        theme = Adw.ComboRow(title=t("theme"))
        theme.set_model(Gtk.StringList.new(["Нативный" if LANG == "ru" else "Native", "Компактный" if LANG == "ru" else "Compact", "Контрастный" if LANG == "ru" else "High contrast"]))
        theme.set_selected({"native": 0, "compact": 1, "contrast": 2}.get(self.theme_name, 0))
        theme.connect("notify::selected", self.on_theme)
        edition = Adw.ActionRow(title="Издание" if LANG == "ru" else "Edition", subtitle="Native GTK4 · SuperTweaker 5.0.0")
        group.add(mode)
        group.add(edition)
        scheme = Adw.ComboRow(title=t("scheme"))
        scheme.set_model(Gtk.StringList.new([t("scheme_system"), t("scheme_light"), t("scheme_dark")]))
        scheme.set_selected({"system": 0, "light": 1, "dark": 2}.get(self.scheme, 0))
        scheme.connect("notify::selected", self.on_scheme)
        group.add(lang)
        group.add(theme)
        group.add(scheme)
        hint = Adw.ActionRow(title="CLI", subtitle=t("cli_hint"))
        group.add(hint)
        page.add(group)
        return page

    def on_lang(self, row: Adw.ComboRow, _pspec) -> None:
        global LANG
        LANG = LANGS[row.get_selected()][0] if 0 <= row.get_selected() < len(LANGS) else "ru"
        SETTINGS["lang"] = LANG
        save_settings(SETTINGS)
        self.title.set_subtitle(self.nav_label(self.current))
        self.refresh_nav_labels()
        self.search.set_placeholder_text(t("search"))
        self.rebuild()

    def on_mode(self, row: Adw.ComboRow, _pspec) -> None:
        SETTINGS["mode"] = "simple" if row.get_selected() == 0 else "expert"
        save_settings(SETTINGS)
        self.rebuild()

    def on_theme(self, row: Adw.ComboRow, _pspec) -> None:
        self.theme_name = ["native", "compact", "contrast"][row.get_selected()]
        SETTINGS["theme"] = self.theme_name
        save_settings(SETTINGS)
        self.apply_theme()

    def on_scheme(self, row: Adw.ComboRow, _pspec) -> None:
        self.scheme = ["system", "light", "dark"][row.get_selected()]
        SETTINGS["scheme"] = self.scheme
        save_settings(SETTINGS)
        self.apply_theme()

    def apply_theme(self) -> None:
        manager = Adw.StyleManager.get_default()
        if self.scheme == "light":
            manager.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
        elif self.scheme == "dark":
            manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        else:
            manager.set_color_scheme(Adw.ColorScheme.DEFAULT)
        display = Gdk.Display.get_default()
        if display is None:
            return
        if self.css_provider is not None:
            Gtk.StyleContext.remove_provider_for_display(display, self.css_provider)
            self.css_provider = None
        if self.theme_name == "native":
            return
        css_path = HERE / "themes" / f"{self.theme_name}.css"
        if not css_path.exists():
            return
        provider = Gtk.CssProvider()
        provider.load_from_path(str(css_path))
        Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.css_provider = provider

    def refresh_nav_labels(self) -> None:
        for box in (self.nav, self.nav_footer):
            row = box.get_first_child()
            while row is not None:
                child = row.get_child()
                if isinstance(child, Gtk.Label) and getattr(row, "nav_key", None):
                    child.set_text(self.nav_label(row.nav_key))
                row = row.get_next_sibling()

    def backups_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=t("backups"))
        baseline = DATA_DIR / "baseline.json"
        created = ""
        contents: list[str] = []
        protected = True
        if baseline.exists():
            try:
                payload = json.loads(baseline.read_text(encoding="utf-8"))
                created = str(payload.get("created") or "")
                contents = list((payload.get("tweaks") or {}).keys())
                protected = bool(payload.get("protected", True))
            except json.JSONDecodeError:
                contents = []
        row = Adw.ActionRow(
            title="baseline.json",
            subtitle=(("дата " if LANG == "ru" else "date ") + created + " · " + str(len(contents)) + (" записей" if LANG == "ru" else " entries"))
            if baseline.exists()
            else str(DATA_DIR),
        )
        restore = Gtk.Button(label=t("restore"))
        restore.connect("clicked", self.restore_baseline)
        delete = Gtk.Button(label=t("delete"))
        delete.connect("clicked", self.delete_baseline)
        row.add_suffix(restore)
        row.add_suffix(delete)
        group.add(row)
        for tweak_id in contents:
            group.add(Adw.ActionRow(title=tweak_id, subtitle=("защищён" if protected else "snapshot") if LANG == "ru" else ("protected" if protected else "snapshot")))
        export_btn = Gtk.Button(label="Export .stpreset")
        export_btn.connect("clicked", self.on_export)
        import_btn = Gtk.Button(label="Import .stpreset")
        import_btn.connect("clicked", self.on_import)
        tools = Adw.ActionRow(title="stpreset")
        tools.add_suffix(export_btn)
        tools.add_suffix(import_btn)
        group.add(tools)
        page.add(group)
        return page

    def restore_baseline(self, *_args) -> None:
        ids = []
        path = DATA_DIR / "baseline.json"
        if path.exists():
            try:
                ids = list((json.loads(path.read_text(encoding="utf-8")).get("tweaks") or {}).keys())
            except json.JSONDecodeError:
                ids = []
        if not ids:
            ids = [tid for tid, state in self.status.items() if state == "applied"]
        admin = [tid for tid in ids if next(t for t in self.catalog if t["id"] == tid).get("requires_admin")]
        user = [tid for tid in ids if tid not in admin]
        for tweak_id in user:
            self.undo_id(tweak_id)
        if not admin:
            return
        payload = elevate(admin, "restore")
        by_result = {row.get("tweakId"): row for row in payload.get("results") or []}
        for tweak_id in admin:
            result = by_result.get(tweak_id) or {"exitCode": 1, "stderr": payload.get("stderr") or t("error")}
            if result.get("exitCode") != 0:
                self.errors[tweak_id] = result.get("stderr") or t("error")
            else:
                self.status[tweak_id] = "idle"

    def delete_baseline(self, *_args) -> None:
        path = DATA_DIR / "baseline.json"
        protected = True
        if path.exists():
            try:
                protected = bool(json.loads(path.read_text(encoding="utf-8")).get("protected", True))
            except json.JSONDecodeError:
                protected = True
        if protected:
            dialog = Adw.AlertDialog(heading=t("protected"), body=str(path))
            dialog.add_response("ok", "OK")
            dialog.present(self.win)
            return
        path.unlink(missing_ok=True)

    def on_export(self, *_args) -> None:
        path = DATA_DIR / "export.stpreset"
        selected = [tid for tid, state in self.status.items() if state == "applied"]
        export_preset(path, selected)
        log_event({"op": "export", "exitCode": 0, "stdout": str(path)})

    def on_import(self, *_args) -> None:
        path = DATA_DIR / "export.stpreset"
        if path.exists():
            ids = import_preset(path)
            self.apply_ids(ids)

    def on_export_log(self, *_args) -> None:
        src = DATA_DIR / "logs" / "execution.jsonl"
        dest = DATA_DIR / "diagnostic-log.jsonl"
        if src.exists():
            dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

    def tools_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        info = Adw.PreferencesGroup(title=t("sysinfo"))
        info.add(Adw.ActionRow(title=platform.platform(), subtitle=platform.machine()))
        procs = Adw.PreferencesGroup(title=t("procs"))
        try:
            output = subprocess.check_output(["ps", "-eo", "pid,comm", "--sort=-pid"], text=True, timeout=5)
        except (subprocess.SubprocessError, OSError) as exc:
            output = str(exc)
            log_event({"op": "ps", "exitCode": 1, "stderr": str(exc), "exceptionType": type(exc).__name__})
        for line in output.splitlines()[1:16]:
            procs.add(Adw.ActionRow(title=line.strip()))
        services = Adw.PreferencesGroup(title=t("services"))
        try:
            output = subprocess.check_output(
                ["systemctl", "list-units", "--type=service", "--no-pager", "--no-legend"],
                text=True,
                timeout=8,
            )
        except (subprocess.SubprocessError, OSError) as exc:
            output = str(exc)
            log_event({"op": "systemctl", "exitCode": 1, "stderr": str(exc), "exceptionType": type(exc).__name__})
        for line in output.splitlines()[:16]:
            services.add(Adw.ActionRow(title=line.strip()[:80]))
        page.add(info)
        page.add(procs)
        page.add(services)
        return page


def main() -> int:
    if os.geteuid() == 0:
        sys.stderr.write(t("root_refuse") + "\n")
        return 1
    Adw.init()
    app = SuperTweakerApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
