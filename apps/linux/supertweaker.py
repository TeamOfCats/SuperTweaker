#!/usr/bin/env python3
"""SuperTweaker v3.1 native Linux GUI (GTK4 + Libadwaita). Never run as root."""
from __future__ import annotations

import json
import os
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
    from cli import main as cli_main

    cleaned = [a for a in sys.argv[1:] if a != "--cli"]
    raise SystemExit(cli_main(cleaned))

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from engine import (  # noqa: E402
    DATA_DIR,
    apply_tweak,
    capture_baseline,
    export_preset,
    import_preset,
    load_catalog,
    load_presets,
    log_event,
)
from cli import render_script  # noqa: E402

APP_ID = "io.teamofcats.SuperTweaker"
VERSION = "3.1.0"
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
        "cli_hint": "Терминал: python3 apps/linux/supertweaker.py list | apply | revert | preset | export",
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
        "cli_hint": "Terminal: python3 apps/linux/supertweaker.py list | apply | revert | preset | export",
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
    ("tools-page", "tools"),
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
        self.baseline_ready = False
        self.css_provider: Gtk.CssProvider | None = None
        self.theme_name = SETTINGS.get("theme") or "native"
        self.scheme = SETTINGS.get("scheme") or "system"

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
        if icon.exists():
            try:
                self.win.set_icon_name("supertweaker")
            except Exception:
                pass
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.title = Adw.WindowTitle(title="SuperTweaker", subtitle=t("quick"))
        header.set_title_widget(self.title)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(t("search"))
        self.search.set_hexpand(True)
        self.search.set_size_request(280, -1)
        self.search.connect("search-changed", self.on_search)
        header.pack_end(self.search)
        toolbar.add_top_bar(header)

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
        footer_keys = {"tools-page", "backups", "settings", "about"}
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
        self.footer_label = Gtk.Label(label=t("cli_hint"), xalign=0)
        self.footer_label.add_css_class("dim-label")
        self.footer_label.set_hexpand(True)
        footer.append(self.footer_label)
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
        for item in self.visible_items():
            if item.get("control_type") == "info":
                continue
            result = apply_tweak(item["id"], "status")
            expected = item.get("check_applied") or item.get("status_expected")
            stdout = result.get("stdout") or ""
            if expected and str(expected) in stdout:
                self.status[item["id"]] = "applied"
            elif result.get("exitCode") not in (0, None) and item.get("requires_admin"):
                self.status[item["id"]] = "unknown"
            else:
                self.status[item["id"]] = "idle"
        self.rebuild()
        return False

    def rebuild(self) -> None:
        child = self.stack.get_child_by_name("page")
        if child is not None:
            self.stack.remove(child)
        page = self.build_page()
        self.stack.add_named(page, "page")
        self.stack.set_visible_child_name("page")

    def build_page(self) -> Gtk.Widget:
        if self.query:
            items = [item for item in self.catalog if self.matches(item)]
            return self.tweak_list(items)
        if self.current == "quick":
            ids = set(self.presets["quick"]["tweaks"]["linux"])
            items = [item for item in self.catalog if item["id"] in ids and self.status.get(item["id"]) != "applied"]
            return self.tweak_list(items, batch=True)
        if self.current == "presets":
            return self.presets_page()
        if self.current == "about":
            return self.about_page()
        if self.current == "settings":
            return self.settings_page()
        if self.current == "backups":
            return self.backups_page()
        if self.current == "tools-page":
            return self.tools_page()
        items = [item for item in self.catalog if item.get("ui_category") == self.current]
        return self.tweak_list(items)

    def matches(self, item: dict) -> bool:
        blob = " ".join(
            [
                item["id"],
                loc(item.get("title")),
                loc(item.get("description")),
                item.get("apply", ""),
                " ".join(item.get("tags") or []),
                " ".join(item.get("applies_to") or []),
            ]
        ).lower()
        return self.query in blob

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
        bits = [loc(item.get("description"))]
        if item.get("requires_admin"):
            bits.append(t("admin"))
        if item.get("requires_restart") and item.get("requires_restart") != "none":
            bits.append(t("restart").format(v=item.get("requires_restart")))
        if item.get("applies_to"):
            bits.append(", ".join(item.get("applies_to")))
        subtitle = " · ".join(b for b in bits if b)
        control = item.get("control_type") or item.get("control") or "toggle"
        if control == "info":
            row = Adw.ActionRow(title=title, subtitle=t("info"))
        elif control == "action" or not item.get("reversible"):
            row = Adw.ActionRow(title=title, subtitle=subtitle)
            btn = Gtk.Button(label=t("run"))
            btn.connect("clicked", lambda *_: self.apply_ids([item["id"]]))
            row.add_suffix(btn)
        else:
            row = Adw.SwitchRow(title=title, subtitle=subtitle)
            row.set_active(self.status.get(item["id"]) == "applied")
            row.connect("notify::active", self.on_toggle, item)
        help_btn = Gtk.MenuButton(icon_name="help-about-symbolic")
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
        elif self.status.get(item["id"]) == "applied":
            mark = Gtk.Label(label=t("applied"))
            mark.add_css_class("dim-label")
            row.add_suffix(mark)
        return row

    def on_toggle(self, row: Adw.SwitchRow, _pspec, item: dict) -> None:
        if row.get_active():
            self.apply_ids([item["id"]])
        elif item.get("reversible"):
            self.undo_id(item["id"])

    def apply_ids(self, ids: list[str]) -> None:
        catalog = {item["id"]: item for item in self.catalog}
        selected = [catalog[i] for i in ids if i in catalog]
        admin = [item for item in selected if item.get("requires_admin")]
        user = [item for item in selected if not item.get("requires_admin")]
        if not self.baseline_ready:
            capture_baseline([item["id"] for item in selected] or [self.catalog[0]["id"]])
            self.baseline_ready = True
        if admin:
            dialog = Adw.AlertDialog(
                heading=t("need_root").format(n=len(admin), m=len(selected)),
                body="Root-операции выполняет helper через pkexec. GUI остаётся в пользовательской сессии."
                if LANG == "ru"
                else "Root operations go through pkexec. The GUI stays in the user session.",
            )
            dialog.add_response("cancel", "Cancel")
            dialog.add_response("user", "User only")
            dialog.add_response("all", t("apply"))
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
        for item in user:
            result = apply_tweak(item["id"], "apply")
            if result.get("exitCode") != 0:
                self.errors[item["id"]] = result.get("stderr") or t("error")
            else:
                self.errors.pop(item["id"], None)
                self.status[item["id"]] = "applied"
        helper = Path(__file__).resolve().parent / "helper.py"
        pkexec = shutil.which("pkexec")
        for item in admin:
            if pkexec:
                proc = subprocess.run(
                    [pkexec, sys.executable, str(helper), item["id"], "apply", "linux"],
                    text=True,
                    capture_output=True,
                )
                try:
                    result = json.loads(proc.stdout or "{}")
                except json.JSONDecodeError as exc:
                    result = {"exitCode": 1, "stderr": str(exc)}
                    log_event({"tweakId": item["id"], "op": "apply", "exitCode": 1, "stderr": str(exc), "exceptionType": "JSONDecodeError"})
            else:
                result = {"exitCode": 1, "stderr": "pkexec is not installed"}
                log_event({"tweakId": item["id"], "op": "apply", "exitCode": 1, "stderr": "pkexec missing"})
            if result.get("exitCode") != 0:
                self.errors[item["id"]] = result.get("stderr") or t("error")
            else:
                self.errors.pop(item["id"], None)
                self.status[item["id"]] = "applied"
        self.rebuild()

    def undo_id(self, tweak_id: str) -> None:
        item = next(tweak for tweak in self.catalog if tweak["id"] == tweak_id)
        if item.get("requires_admin") and shutil.which("pkexec"):
            helper = Path(__file__).resolve().parent / "helper.py"
            proc = subprocess.run(
                [shutil.which("pkexec"), sys.executable, str(helper), tweak_id, "restore", "linux"],
                text=True,
                capture_output=True,
            )
            try:
                result = json.loads(proc.stdout or "{}")
            except json.JSONDecodeError as exc:
                result = {"exitCode": 1, "stderr": str(exc)}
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
        for preset_id in ("video", "gaming", "streaming", "audio", "dev", "privacy", "battery", "clean"):
            preset = self.presets[preset_id]
            ids = preset["tweaks"]["linux"]
            row = Adw.ActionRow(title=loc(preset["title"]), subtitle=f"{loc(preset['summary'])} · {len(ids)}")
            details = Gtk.Button(label=t("details"))
            details.set_valign(Gtk.Align.CENTER)
            details.connect("clicked", lambda *_, p=preset: self.show_preset(p))
            export_btn = Gtk.Button(label=t("export_script"))
            export_btn.set_valign(Gtk.Align.CENTER)
            export_btn.connect("clicked", lambda *_, p=preset: self.export_preset_script(p))
            apply_btn = Gtk.Button(label=t("apply"))
            apply_btn.set_valign(Gtk.Align.CENTER)
            apply_btn.add_css_class("suggested-action")
            apply_btn.connect("clicked", lambda *_, p=preset: self.show_preset(p))
            row.add_suffix(details)
            row.add_suffix(export_btn)
            row.add_suffix(apply_btn)
            group.add(row)
        page.add(group)
        return page

    def export_preset_script(self, preset: dict) -> None:
        ids = preset["tweaks"]["linux"]
        dest = DATA_DIR / f"supertweaker-{preset['id']}.sh"
        dest.write_text(render_script(ids, "linux", "bash"), encoding="utf-8")
        dest.chmod(dest.stat().st_mode | 0o111)
        dialog = Adw.AlertDialog(heading=t("export_script"), body=str(dest))
        dialog.add_response("ok", "OK")
        dialog.present(self.win)

    def show_preset(self, preset: dict) -> None:
        ids = preset["tweaks"]["linux"]
        commands = []
        catalog = {item["id"]: item for item in self.catalog}
        for tweak_id in ids:
            item = catalog.get(tweak_id)
            if item:
                commands.append(f"{tweak_id}: {item['apply']}")
        dialog = Adw.AlertDialog(heading=loc(preset["title"]), body="\n".join(commands[:40]))
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("apply", t("apply"))
        dialog.connect("response", lambda _d, resp: self.apply_ids(ids) if resp == "apply" else None)
        dialog.present(self.win)

    def about_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=t("about"))
        group.add(Adw.ActionRow(title="SuperTweaker", subtitle=f"Version {VERSION}"))
        group.add(Adw.ActionRow(title=t("sysinfo"), subtitle=f"{platform.system()} {platform.release()} {platform.machine()}"))
        credits = Adw.PreferencesGroup(title="Credits")
        text = Gtk.Label(label=t("credits"), wrap=True, xalign=0)
        credits.add(text)
        link = Gtk.LinkButton(uri="https://github.com/MarkAdderly/MakuTweaker", label="MakuTweaker")
        credits.add(link)
        page.add(group)
        page.add(credits)
        return page

    def settings_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=t("settings"))
        lang = Adw.ComboRow(title=t("lang"))
        lang.set_model(Gtk.StringList.new(["ru", "en"]))
        lang.set_selected(0 if LANG == "ru" else 1)
        lang.connect("notify::selected", self.on_lang)
        theme = Adw.ComboRow(title=t("theme"))
        theme.set_model(Gtk.StringList.new([t("native"), t("workshop"), t("terminal"), t("contrast")]))
        theme.set_selected({"native": 0, "workshop": 1, "terminal": 2, "contrast": 3}.get(self.theme_name, 0))
        theme.connect("notify::selected", self.on_theme)
        scheme = Adw.ComboRow(title=t("scheme"))
        scheme.set_model(Gtk.StringList.new(["system", "light", "dark"]))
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
        LANG = "en" if row.get_selected() == 1 else "ru"
        SETTINGS["lang"] = LANG
        save_settings(SETTINGS)
        self.title.set_subtitle(self.nav_label(self.current))
        self.rebuild()

    def on_theme(self, row: Adw.ComboRow, _pspec) -> None:
        self.theme_name = ["native", "workshop", "terminal", "contrast"][row.get_selected()]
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

    def backups_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=t("backups"))
        export_btn = Gtk.Button(label="Export .stpreset")
        export_btn.connect("clicked", self.on_export)
        import_btn = Gtk.Button(label="Import .stpreset")
        import_btn.connect("clicked", self.on_import)
        log_btn = Gtk.Button(label=t("export_log"))
        log_btn.connect("clicked", self.on_export_log)
        row = Adw.ActionRow(title="baseline.json", subtitle=str(DATA_DIR))
        row.add_suffix(export_btn)
        row.add_suffix(import_btn)
        row.add_suffix(log_btn)
        group.add(row)
        page.add(group)
        return page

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
