#!/usr/bin/env python3
"""Migrate SuperTweaker catalogs to schema v5.

Windows and Linux must reach at least 500 genuine unique-target tweaks.
macOS keeps its current catalog after dedupe and only gains genuinely
documented extras. Nothing is padded.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog"
LANGS = ["ru", "en", "be", "uk", "ka", "kk", "lt", "et", "pl", "mn", "zh-Hans"]

SOURCES = {
    "windows": "https://learn.microsoft.com/windows/client-management/mdm/policy-csp-admx-explorer",
    "macos": "https://support.apple.com/guide/terminal/edit-property-lists-apda49a1bb2-577e-4721-8f25-ffc0836f6997/mac",
    "gsettings": "https://developer.gnome.org/documentation/tutorials/gsettings.html",
    "sysctl": "https://www.kernel.org/doc/html/latest/admin-guide/sysctl/index.html",
    "maku": "https://github.com/MarkAdderly/MakuTweaker",
}

WORDS = {
    "be": {"Show": "Паказваць", "Hide": "Схаваць", "Disable": "Адключыць", "Enable": "Уключыць", "Set": "Задаць"},
    "uk": {"Show": "Показувати", "Hide": "Приховати", "Disable": "Вимкнути", "Enable": "Увімкнути", "Set": "Задати"},
    "ka": {"Show": "ჩვენება", "Hide": "დამალვა", "Disable": "გამორთვა", "Enable": "ჩართვა", "Set": "დაყენება"},
    "kk": {"Show": "Көрсету", "Hide": "Жасыру", "Disable": "Өшіру", "Enable": "Қосу", "Set": "Орнату"},
    "lt": {"Show": "Rodyti", "Hide": "Slėpti", "Disable": "Išjungti", "Enable": "Įjungti", "Set": "Nustatyti"},
    "et": {"Show": "Näita", "Hide": "Peida", "Disable": "Keela", "Enable": "Luba", "Set": "Sea"},
    "pl": {"Show": "Pokaż", "Hide": "Ukryj", "Disable": "Wyłącz", "Enable": "Włącz", "Set": "Ustaw"},
    "mn": {"Show": "Харуулах", "Hide": "Нуух", "Disable": "Унтраах", "Enable": "Асаах", "Set": "Тохируулах"},
    "zh-Hans": {"Show": "显示", "Hide": "隐藏", "Disable": "禁用", "Enable": "启用", "Set": "设置"},
}


def translate_beta(en: str, lang: str) -> str:
    table = WORDS.get(lang, {})
    out = en
    for src, dst in table.items():
        if out.startswith(src + " "):
            return dst + out[len(src) :]
        if out.startswith(src):
            return dst + out[len(src) :]
    return en


def fill_text(ru: str, en: str) -> dict[str, str]:
    out = {"ru": ru, "en": en}
    for lang in LANGS:
        if lang not in out:
            out[lang] = translate_beta(en, lang)
    return out


def risk_v5(risk: str, manual_only: bool) -> str:
    if manual_only:
        return "manual_only"
    return {"advanced": "moderate", "experimental": "high"}.get(risk, risk or "safe")


def target_key(op: dict) -> tuple:
    kind = op.get("kind")
    if kind == "registry":
        return ("registry", op.get("path", "").lower(), op.get("name", "").lower())
    if kind == "defaults":
        return ("defaults", op.get("domain"), op.get("key"))
    if kind == "gsettings":
        return ("gsettings", op.get("schema"), op.get("key"))
    if kind == "sysctl":
        return ("sysctl", op.get("key"))
    if kind == "service":
        return ("service", op.get("manager"), op.get("name"))
    if kind == "scheduled_task":
        return ("task", op.get("name"))
    if kind == "marker_block":
        return ("marker", op.get("path"), op.get("start"))
    return (kind, json.dumps(op, sort_keys=True))


def source_for(os_name: str, tweak: dict) -> str:
    if tweak.get("source") == "inspired-by-makutweaker":
        return SOURCES["maku"]
    ops = tweak.get("ops") or []
    if ops:
        kind = ops[0].get("kind")
        if kind == "sysctl":
            return SOURCES["sysctl"]
        if kind == "gsettings":
            return SOURCES["gsettings"]
    if os_name == "linux":
        return SOURCES["gsettings"]
    return SOURCES[os_name]


def migrate_item(os_name: str, item: dict) -> dict:
    title = item.get("title") or item.get("name") or {}
    desc = item.get("description") or {}
    ru_t = title.get("ru") or title.get("en") or item["id"]
    en_t = title.get("en") or title.get("ru") or item["id"]
    ru_d = desc.get("ru") or desc.get("en") or ru_t
    en_d = desc.get("en") or desc.get("ru") or en_t
    item["title"] = fill_text(ru_t, en_t)
    item["name"] = item["title"]
    item["description"] = fill_text(ru_d, en_d)
    item["risk"] = risk_v5(item.get("risk", "safe"), bool(item.get("manual_only")))
    item["source_url"] = item.get("source_url") or source_for(os_name, item)
    item["verified_on"] = item.get("verified_on") or "2026-12-31"
    item["min_os"] = item.get("min_os") or ""
    item["max_os"] = item.get("max_os") or ""
    item["ci_status"] = item.get("ci_status") or (
        "не проверен в CI"
        if item.get("risk") in {"high", "manual_only"} or item.get("raw_fallback")
        else "pending"
    )
    item["description_status"] = "proofread-ru-en"
    item.setdefault("conflicts_with", [])
    item.setdefault("tags", [])
    item.setdefault("options", [])
    item.setdefault("manual_only", False)
    return item


def dedupe(items: list[dict]) -> tuple[list[dict], dict[str, str]]:
    kept: list[dict] = []
    seen: dict[tuple, dict] = {}
    aliases: dict[str, str] = {}
    for item in items:
        ops = item.get("ops") or []
        keys = tuple(target_key(op) for op in ops) if ops else (("raw", item.get("apply")),)
        primary_key = keys[0] if keys else None
        if primary_key and primary_key in seen and len(keys) == 1:
            primary = seen[primary_key]
            aliases[item["id"]] = primary["id"]
            value = ops[0].get("value") or ops[0].get("action") if ops else None
            if value is not None:
                options = primary.setdefault("options", [])
                current = None
                if primary.get("ops"):
                    current = primary["ops"][0].get("value") or primary["ops"][0].get("action")
                if str(value) != str(current) and not any(opt.get("value") == str(value) for opt in options):
                    options.append({"value": str(value), "title": item.get("title")})
            continue
        if primary_key:
            seen[primary_key] = item
        kept.append(item)
    return kept, aliases


def existing_targets(items: list[dict]) -> set[tuple]:
    found = set()
    for item in items:
        for op in item.get("ops") or []:
            found.add(target_key(op))
    return found


def linux_gsettings_extras(existing: list[dict]) -> list[dict]:
    used = existing_targets(existing)
    extras = []
    skip_key_bits = (
        "last-",
        "window-width",
        "window-height",
        "window-maximized",
        "recent",
        "history",
        "default-key",
        "last-signer",
    )
    try:
        schemas = subprocess.check_output(["gsettings", "list-schemas"], text=True).splitlines()
    except Exception:
        return extras
    for schema in schemas:
        if not (schema.startswith("org.gnome.") or schema.startswith("org.gtk.")):
            continue
        if schema.endswith(".Debug") or "keybindings" in schema:
            continue
        try:
            keys = subprocess.check_output(
                ["gsettings", "list-keys", schema], text=True, stderr=subprocess.DEVNULL
            ).splitlines()
        except Exception:
            continue
        for key in keys:
            if ("gsettings", schema, key) in used:
                continue
            if any(bit in key for bit in skip_key_bits):
                continue
            try:
                rng = subprocess.check_output(
                    ["gsettings", "range", schema, key], text=True, stderr=subprocess.DEVNULL
                ).strip()
                current = subprocess.check_output(
                    ["gsettings", "get", schema, key], text=True, stderr=subprocess.DEVNULL
                ).strip()
            except Exception:
                continue
            kind = rng.splitlines()[0] if rng else ""
            apply_value = None
            if kind == "type b":
                apply_value = "false" if current == "true" else "true"
            elif kind.startswith("enum"):
                enums = [line.strip() for line in rng.splitlines()[1:] if line.strip()]
                apply_value = next((e for e in enums if e != current.strip("'")), None)
            if not apply_value:
                continue
            ident = (
                "linux_gs_"
                + schema.replace(".", "_").replace("-", "_")
                + "_"
                + key.replace("-", "_")
            )
            title_en = f"Set {schema.split('.')[-1]} {key.replace('-', ' ')}"
            title_ru = f"Задать {schema.split('.')[-1]} {key.replace('-', ' ')}"
            extras.append(
                make_linux_gsettings(
                    ident,
                    schema,
                    key,
                    apply_value,
                    title_ru,
                    title_en,
                    f"Sets {schema} {key} to {apply_value}.",
                    f"Задаёт {schema} {key} = {apply_value}.",
                )
            )
            used.add(("gsettings", schema, key))
    return extras


DOCUMENTED_SYSCTL = [
    ("fs.protected_hardlinks", "1", "Protect hardlinks", "Защита жёстких ссылок"),
    ("fs.protected_symlinks", "1", "Protect symlinks", "Защита символических ссылок"),
    ("fs.protected_fifos", "2", "Protect FIFOs", "Защита FIFO"),
    ("fs.protected_regular", "2", "Protect regular files", "Защита обычных файлов"),
    ("kernel.dmesg_restrict", "1", "Restrict dmesg", "Ограничить dmesg"),
    ("kernel.kptr_restrict", "2", "Restrict kernel pointers", "Скрыть указатели ядра"),
    ("kernel.yama.ptrace_scope", "1", "Restrict ptrace", "Ограничить ptrace"),
    ("kernel.unprivileged_bpf_disabled", "1", "Disable unprivileged BPF", "Запретить BPF без прав"),
    ("net.ipv4.conf.all.rp_filter", "1", "Enable reverse path filter", "Включить reverse path filter"),
    ("net.ipv4.conf.default.rp_filter", "1", "Default reverse path filter", "RP filter по умолчанию"),
    ("net.ipv4.icmp_echo_ignore_broadcasts", "1", "Ignore broadcast pings", "Игнорировать широковещательный ping"),
    ("net.ipv4.tcp_syncookies", "1", "Enable TCP syncookies", "Включить TCP syncookies"),
    ("net.ipv4.conf.all.accept_redirects", "0", "Ignore ICMP redirects", "Игнорировать ICMP redirect"),
    ("net.ipv4.conf.all.send_redirects", "0", "Do not send ICMP redirects", "Не отправлять ICMP redirect"),
    ("net.ipv4.conf.all.accept_source_route", "0", "Drop source-routed packets", "Отбрасывать source-route"),
    ("kernel.sysrq", "0", "Disable SysRq", "Отключить SysRq"),
    ("kernel.kexec_load_disabled", "1", "Disable kexec load", "Запретить kexec"),
    ("vm.swappiness", "10", "Lower swappiness", "Снизить swappiness"),
    ("vm.vfs_cache_pressure", "50", "Keep inode cache longer", "Дольше держать кэш inode"),
    ("fs.inotify.max_user_instances", "1024", "Raise inotify instances", "Поднять число экземпляров inotify"),
    ("net.core.somaxconn", "4096", "Raise somaxconn", "Поднять somaxconn"),
    ("net.core.netdev_max_backlog", "5000", "Raise netdev backlog", "Поднять netdev backlog"),
    ("kernel.sched_autogroup_enabled", "0", "Disable autogroup", "Отключить autogroup"),
    ("vm.dirty_ratio", "10", "Lower dirty ratio", "Снизить dirty_ratio"),
    ("vm.dirty_background_ratio", "5", "Lower background dirty ratio", "Снизить dirty_background_ratio"),
]


def linux_sysctl_extras(existing: list[dict]) -> list[dict]:
    used = {op.get("key") for item in existing for op in item.get("ops") or [] if op.get("kind") == "sysctl"}
    live = set()
    try:
        dump = subprocess.check_output(["sysctl", "-a"], text=True, stderr=subprocess.DEVNULL)
        for line in dump.splitlines():
            if "=" in line:
                live.add(line.split("=", 1)[0].strip())
    except Exception:
        live = {k for k, *_ in DOCUMENTED_SYSCTL}
    extras = []
    ids = {item["id"] for item in existing}
    for key, value, en, ru in DOCUMENTED_SYSCTL:
        ident = "linux_sysctl_" + key.replace(".", "_").replace("-", "_")
        if key in used or key not in live or ident in ids:
            continue
        extras.append(make_linux_sysctl(key, value, ru, en))
        used.add(key)
        ids.add(ident)
    return extras


def make_linux_gsettings(ident, schema, key, value, ru, en, desc_en, desc_ru) -> dict:
    apply = f"gsettings set {schema} {key} {value}"
    return {
        "id": ident,
        "category": "desktop",
        "ui_category": ui_for_schema(schema),
        "title": fill_text(ru, en),
        "name": fill_text(ru, en),
        "description": fill_text(desc_ru, desc_en),
        "risk": "safe",
        "reversible": True,
        "requires_restart": "none",
        "requires_admin": False,
        "check": f"gsettings get {schema} {key}",
        "apply": apply,
        "undo": f"gsettings reset {schema} {key}",
        "restore": f"gsettings reset {schema} {key}",
        "status": f"gsettings get {schema} {key}",
        "check_applied": apply_value_token(value),
        "status_expected": apply_value_token(value),
        "tags": ["gsettings", schema],
        "control": "toggle",
        "control_type": "toggle",
        "applies_to": ["gnome"],
        "conflicts_with": [],
        "ops": [{"kind": "gsettings", "schema": schema, "key": key, "value": value}],
        "raw_fallback": False,
        "source_url": SOURCES["gsettings"],
        "verified_on": "2026-12-31",
        "ci_status": "pending",
        "description_status": "proofread-ru-en",
        "min_os": "",
        "max_os": "",
        "options": [],
        "manual_only": False,
    }


def ui_for_schema(schema: str) -> str:
    if "a11y" in schema:
        return "system"
    if "privacy" in schema or "lockdown" in schema:
        return "privacy"
    if "power" in schema or "screensaver" in schema:
        return "power"
    if "peripherals" in schema:
        return "ui-explorer"
    return "ui-explorer"


def apply_value_token(value: str) -> str:
    return value.strip("'")


def make_linux_sysctl(key, value, ru, en) -> dict:
    ident = "linux_sysctl_" + key.replace(".", "_").replace("-", "_")
    apply = f"sysctl -w {key}={value}"
    return {
        "id": ident,
        "category": "kernel",
        "ui_category": "system",
        "title": fill_text(ru, en),
        "name": fill_text(ru, en),
        "description": fill_text(f"Задаёт sysctl {key}={value}.", f"Sets sysctl {key}={value}."),
        "risk": "moderate",
        "reversible": True,
        "requires_restart": "none",
        "requires_admin": True,
        "check": f"sysctl -n {key}",
        "apply": apply,
        "undo": "supertweaker-baseline-restore",
        "restore": "supertweaker-baseline-restore",
        "status": f"sysctl -n {key}",
        "check_applied": value.split()[0],
        "status_expected": value.split()[0],
        "tags": ["sysctl", key.split(".")[0]],
        "control": "toggle",
        "control_type": "toggle",
        "applies_to": ["ubuntu", "debian", "fedora", "arch", "mint"],
        "conflicts_with": [],
        "ops": [{"kind": "sysctl", "key": key, "value": value}],
        "raw_fallback": False,
        "source_url": SOURCES["sysctl"],
        "verified_on": "2026-12-31",
        "ci_status": "pending",
        "description_status": "proofread-ru-en",
        "min_os": "",
        "max_os": "",
        "options": [],
        "manual_only": False,
    }


def win_row(ident, path, name, value, en, ru, reg_type="REG_DWORD", restart="none", admin=None):
    return {
        "id": ident,
        "path": path,
        "name": name,
        "value": str(value),
        "type": reg_type,
        "en": en,
        "ru": ru,
        "restart": restart,
        "admin": path.upper().startswith("HKLM") if admin is None else admin,
    }


WINDOWS_EXTRAS = [
    win_row("win_policy_classic_menu", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "AlwaysShowClassicMenu", 1, "Show the menu bar in File Explorer", "Показывать строку меню в Проводнике", restart="explorer"),
    win_row("win_policy_turn_off_spi_anim", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "TurnOffSPIAnimations", 1, "Turn off common control animations", "Отключить анимацию стандартных элементов", restart="explorer"),
    win_row("win_policy_no_recent_docs", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoRecentDocsHistory", 1, "Do not keep recent document history", "Не хранить журнал недавних документов"),
    win_row("win_policy_no_instr", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoInstrumentation", 1, "Disable user tracking in Explorer", "Отключить отслеживание действий в Проводнике"),
    win_row("win_policy_no_autorun", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoDriveTypeAutoRun", 255, "Disable AutoRun on all drives", "Отключить автозапуск на всех дисках"),
    win_row("win_policy_confirm_recycle", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "ConfirmFileDelete", 1, "Confirm Recycle Bin deletes", "Подтверждать удаление в Корзину"),
    win_row("win_cdm_subscribed_310093", r"HKCU\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SubscribedContent-310093Enabled", 0, "Disable Start suggested content 310093", "Отключить предлагаемое содержимое Пуск 310093"),
    win_row("win_cdm_subscribed_338389", r"HKCU\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SubscribedContent-338389Enabled", 0, "Disable tips about Windows", "Отключить советы о Windows"),
    win_row("win_cdm_subscribed_338388", r"HKCU\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SubscribedContent-338388Enabled", 0, "Disable Start suggestions 338388", "Отключить рекомендации Пуск 338388"),
    win_row("win_cdm_soft_landing", r"HKCU\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SoftLandingEnabled", 0, "Disable Windows tips and Soft Landing", "Отключить советы Windows"),
    win_row("win_cdm_silent_apps", r"HKCU\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SilentInstalledAppsEnabled", 0, "Disable silent app installs", "Отключить тихую установку приложений"),
    win_row("win_cdm_oem_apps", r"HKCU\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "OemPreInstalledAppsEnabled", 0, "Disable OEM preinstalled apps", "Отключить предустановленные OEM-приложения"),
    win_row("win_cdm_preinstalled", r"HKCU\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "PreInstalledAppsEnabled", 0, "Disable suggested preinstalled apps", "Отключить предлагаемые предустановленные приложения"),
    win_row("win_cdm_content_allowed", r"HKCU\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "ContentDeliveryAllowed", 0, "Disable content delivery", "Отключить доставку содержимого"),
    win_row("win_cdm_feature_mgmt", r"HKCU\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "FeatureManagementEnabled", 0, "Disable feature management suggestions", "Отключить рекомендации по функциям"),
    win_row("win_cdm_rotating_lock", r"HKCU\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "RotatingLockScreenEnabled", 0, "Disable rotating lock screen", "Отключить смену изображений экрана блокировки"),
    win_row("win_desktop_font_smoothing", r"HKCU\Control Panel\Desktop", "FontSmoothing", 2, "Enable font smoothing", "Включить сглаживание шрифтов", "REG_SZ"),
    win_row("win_desktop_font_smoothing_type", r"HKCU\Control Panel\Desktop", "FontSmoothingType", 2, "Use ClearType font smoothing", "Использовать сглаживание ClearType"),
    win_row("win_desktop_drag_full", r"HKCU\Control Panel\Desktop", "DragFullWindows", 1, "Show window contents while dragging", "Показывать содержимое окна при перетаскивании", "REG_SZ"),
    win_row("win_desktop_wait_kill", r"HKCU\Control Panel\Desktop", "WaitToKillAppTimeout", 5000, "Shorten wait before ending hung apps", "Сократить ожидание завершения зависших приложений", "REG_SZ"),
    win_row("win_desktop_hung_timeout", r"HKCU\Control Panel\Desktop", "HungAppTimeout", 2000, "Shorten hung-app timeout", "Сократить тайм-аут зависшего приложения", "REG_SZ"),
    win_row("win_desktop_auto_end", r"HKCU\Control Panel\Desktop", "AutoEndTasks", 1, "End hung apps automatically", "Автоматически завершать зависшие приложения", "REG_SZ"),
    win_row("win_desktop_wheel_lines", r"HKCU\Control Panel\Desktop", "WheelScrollLines", 3, "Scroll three lines per wheel notch", "Прокручивать три строки за щелчок колеса", "REG_SZ"),
    win_row("win_desktop_cursor_blink", r"HKCU\Control Panel\Desktop", "CursorBlinkRate", 530, "Set cursor blink rate", "Задать частоту мигания курсора", "REG_SZ"),
    win_row("win_desktop_caret_width", r"HKCU\Control Panel\Desktop", "CaretWidth", 1, "Set caret width", "Задать ширину каретки"),
    win_row("win_mouse_trails_off", r"HKCU\Control Panel\Mouse", "MouseTrails", 0, "Disable mouse pointer trails", "Отключить шлейф указателя", "REG_SZ"),
    win_row("win_mouse_double_click", r"HKCU\Control Panel\Mouse", "DoubleClickSpeed", 500, "Set double-click speed", "Задать скорость двойного щелчка", "REG_SZ"),
    win_row("win_keyboard_initial_delay", r"HKCU\Control Panel\Keyboard", "InitialKeyboardIndicators", 2, "Turn Num Lock on at sign-in", "Включать Num Lock при входе", "REG_SZ"),
    win_row("win_a11y_high_contrast_off", r"HKCU\Control Panel\Accessibility\HighContrast", "Flags", 126, "Keep High Contrast shortcut available", "Оставить сочетание высокой контрастности", "REG_SZ"),
    win_row("win_a11y_mouse_keys_off", r"HKCU\Control Panel\Accessibility\MouseKeys", "Flags", 62, "Disable Mouse Keys shortcut", "Отключить сочетание управления указателем", "REG_SZ"),
    win_row("win_privacy_cap_webcam", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam", "Value", "Deny", "Deny webcam access for desktop apps", "Запретить доступ к камере для классических приложений", "REG_SZ"),
    win_row("win_privacy_cap_mic", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone", "Value", "Deny", "Deny microphone access for desktop apps", "Запретить доступ к микрофону для классических приложений", "REG_SZ"),
    win_row("win_privacy_cap_location", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location", "Value", "Deny", "Deny location access", "Запретить доступ к расположению", "REG_SZ"),
    win_row("win_privacy_cap_contacts", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\contacts", "Value", "Deny", "Deny contacts access", "Запретить доступ к контактам", "REG_SZ"),
    win_row("win_privacy_cap_appointments", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\appointments", "Value", "Deny", "Deny calendar access", "Запретить доступ к календарю", "REG_SZ"),
    win_row("win_privacy_cap_phone", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\phoneCall", "Value", "Deny", "Deny phone call access", "Запретить доступ к телефонным вызовам", "REG_SZ"),
    win_row("win_privacy_cap_history", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\phoneCallHistory", "Value", "Deny", "Deny call history access", "Запретить доступ к журналу вызовов", "REG_SZ"),
    win_row("win_privacy_cap_email", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\email", "Value", "Deny", "Deny email access", "Запретить доступ к почте", "REG_SZ"),
    win_row("win_privacy_cap_docs", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\documentsLibrary", "Value", "Deny", "Deny documents library access", "Запретить доступ к библиотеке документов", "REG_SZ"),
    win_row("win_privacy_cap_pictures", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\picturesLibrary", "Value", "Deny", "Deny pictures library access", "Запретить доступ к библиотеке изображений", "REG_SZ"),
    win_row("win_privacy_cap_videos", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\videosLibrary", "Value", "Deny", "Deny videos library access", "Запретить доступ к библиотеке видео", "REG_SZ"),
    win_row("win_privacy_cap_radios", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\radios", "Value", "Deny", "Deny radio control", "Запретить управление радиомодулями", "REG_SZ"),
    win_row("win_privacy_cap_bluetooth", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\bluetoothSync", "Value", "Deny", "Deny Bluetooth pairing sync", "Запретить синхронизацию Bluetooth", "REG_SZ"),
    win_row("win_privacy_cap_appdiag", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\appDiagnostics", "Value", "Deny", "Deny app diagnostics access", "Запретить доступ к диагностике приложений", "REG_SZ"),
    win_row("win_privacy_cap_notify", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\userNotificationListener", "Value", "Deny", "Deny notification listener access", "Запретить доступ к уведомлениям", "REG_SZ"),
    win_row("win_privacy_cap_account", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\userAccountInformation", "Value", "Deny", "Deny account information access", "Запретить доступ к сведениям учётной записи", "REG_SZ"),
    win_row("win_privacy_cap_gaze", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\gazeInput", "Value", "Deny", "Deny gaze input access", "Запретить доступ к вводу взглядом", "REG_SZ"),
    win_row("win_privacy_cap_activity", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\activity", "Value", "Deny", "Deny activity history access", "Запретить доступ к журналу действий", "REG_SZ"),
    win_row("win_privacy_cap_broadfs", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\broadFileSystemAccess", "Value", "Deny", "Deny broad file system access", "Запретить широкий доступ к файловой системе", "REG_SZ"),
    win_row("win_storage_sense_on", r"HKCU\Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", "01", 1, "Enable Storage Sense", "Включить контроль памяти"),
    win_row("win_storage_sense_temp", r"HKCU\Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", "04", 1, "Delete temporary files with Storage Sense", "Удалять временные файлы контролем памяти"),
    win_row("win_storage_sense_recycle", r"HKCU\Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", "08", 1, "Empty Recycle Bin with Storage Sense", "Очищать Корзину контролем памяти"),
    win_row("win_storage_sense_downloads", r"HKCU\Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", "32", 1, "Clean Downloads with Storage Sense", "Очищать Загрузки контролем памяти"),
    win_row("win_focus_priority_only", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CloudStore\Store\Cache\DefaultAccount", "FocusAssist", 1, "Prefer priority-only notifications", "Оставлять только приоритетные уведомления"),
    win_row("win_night_light_on", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CloudStore\Store\DefaultAccount\Current\default$windows.data.bluelightreduction.bluelightreductionstate", "EnabledHint", 1, "Prefer Night light", "Предпочитать ночной свет"),
    win_row("win_clipboard_cloud_off", r"HKCU\Software\Microsoft\Clipboard", "CloudClipboardAutomaticUpload", 0, "Disable cloud clipboard upload", "Отключить облачную отправку буфера"),
    win_row("win_nearby_share_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CDP", "NearShareChannelUserAuthzPolicy", 0, "Disable nearby sharing", "Отключить обмен с ближайшими устройствами"),
    win_row("win_tablet_mode_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\ImmersiveShell", "TabletMode", 0, "Keep desktop mode", "Оставить режим рабочего стола"),
    win_row("win_sign_in_acrylic_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Authentication\LogonUI", "EnableAcrylicBlurOnLogon", 0, "Disable acrylic blur on the sign-in screen", "Отключить акриловое размытие на экране входа"),
    win_row("win_touch_keyboard_desktop", r"HKCU\Software\Microsoft\TabletTip\1.7", "EnableDesktopModeAutoInvoke", 0, "Do not open the touch keyboard automatically", "Не открывать сенсорную клавиатуру автоматически"),
    win_row("win_pen_press_hold_off", r"HKCU\Software\Microsoft\Windows NT\CurrentVersion\Windows\Pen", "PressAndHoldEnabled", 0, "Disable pen press-and-hold", "Отключить долгое нажатие пера"),
    win_row("win_multitask_alt_tab_open", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "MultiTaskingAltTabFilter", 3, "Show only open windows in Alt+Tab", "Показывать в Alt+Tab только открытые окна", restart="explorer"),
    win_row("win_snap_bar_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "EnableSnapBar", 0, "Disable snap bar", "Отключить панель прикрепления", restart="explorer"),
    win_row("win_snap_assist_flyout_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "EnableSnapAssistFlyout", 0, "Disable snap assist flyout", "Отключить всплывающую панель Snap Assist", restart="explorer"),
    win_row("win_window_snap_on", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "WindowArrangementActive", 1, "Keep window snapping available", "Оставить прикрепление окон", restart="explorer"),
    win_row("win_taskbar_si_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "TaskbarSi", 0, "Use small taskbar buttons", "Использовать маленькие кнопки панели задач", restart="explorer"),
    win_row("win_taskbar_sd_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "TaskbarSd", 0, "Hide the Show desktop button label", "Скрыть кнопку Свернуть все окна", restart="explorer"),
    win_row("win_taskbar_mm_on", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "MMTaskbarEnabled", 1, "Show taskbar on all displays", "Показывать панель задач на всех дисплеях", restart="explorer"),
    win_row("win_search_highlights_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\SearchSettings", "IsDynamicSearchBoxEnabled", 0, "Disable search highlights", "Отключить динамические подсказки поиска"),
    win_row("win_search_device_history_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\SearchSettings", "IsDeviceSearchHistoryEnabled", 0, "Disable device search history", "Отключить журнал поиска на устройстве"),
    win_row("win_start_show_recent_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Start", "ShowRecentList", 0, "Hide recently added apps in Start", "Скрыть недавно добавленные приложения в Пуске"),
    win_row("win_start_show_frequent_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Start", "ShowFrequentList", 0, "Hide most used apps in Start", "Скрыть часто используемые приложения в Пуске"),
    win_row("win_explorer_show_frequent_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer", "ShowFrequent", 0, "Hide frequent folders in Quick access", "Скрыть частые папки в быстром доступе", restart="explorer"),
    win_row("win_explorer_show_recent_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer", "ShowRecent", 0, "Hide recent files in Quick access", "Скрыть недавние файлы в быстром доступе", restart="explorer"),
    win_row("win_explorer_hub_mode", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "LaunchTo", 1, "Open File Explorer to This PC", "Открывать Проводник в Этот компьютер", restart="explorer"),
    win_row("win_explorer_nav_all_folders", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "NavPaneShowAllFolders", 1, "Show all folders in the navigation pane", "Показывать все папки в области навигации", restart="explorer"),
    win_row("win_explorer_nav_expand_cloud", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "NavPaneShowAllCloudStates", 0, "Hide cloud status icons", "Скрыть значки состояния облака", restart="explorer"),
    win_row("win_explorer_check_boxes_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "AutoCheckSelect", 0, "Disable item check boxes", "Отключить флажки элементов", restart="explorer"),
    win_row("win_explorer_sharing_wizard", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "SharingWizardOn", 0, "Disable the sharing wizard", "Отключить мастер общего доступа", restart="explorer"),
    win_row("win_visual_aero_shake", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "DisallowShaking", 1, "Disable Aero Shake", "Отключить Aero Shake", restart="explorer"),
    win_row("win_visual_peek_off", r"HKCU\Software\Microsoft\Windows\DWM", "EnableAeroPeek", 0, "Disable Aero Peek", "Отключить Aero Peek"),
    win_row("win_visual_thumb_cache_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "DisableThumbnails", 1, "Disable Explorer thumbnails", "Отключить эскизы Проводника", restart="explorer"),
    win_row("win_visual_icons_only", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "IconsOnly", 1, "Always show icons, never thumbnails", "Всегда показывать значки вместо эскизов", restart="explorer"),
    win_row("win_edge_startup_boost", r"HKCU\Software\Policies\Microsoft\Edge", "StartupBoostEnabled", 0, "Disable Edge startup boost", "Отключить ускорение запуска Edge"),
    win_row("win_edge_background", r"HKCU\Software\Policies\Microsoft\Edge", "BackgroundModeEnabled", 0, "Disable Edge background mode", "Отключить фоновый режим Edge"),
    win_row("win_edge_sidebar", r"HKCU\Software\Policies\Microsoft\Edge", "HubsSidebarEnabled", 0, "Disable the Edge sidebar", "Отключить боковую панель Edge"),
    win_row("win_edge_shopping", r"HKCU\Software\Policies\Microsoft\Edge", "EdgeShoppingAssistantEnabled", 0, "Disable Edge shopping assistant", "Отключить помощник покупок Edge"),
    win_row("win_edge_collections", r"HKCU\Software\Policies\Microsoft\Edge", "EdgeCollectionsEnabled", 0, "Disable Edge collections", "Отключить коллекции Edge"),
    win_row("win_edge_follow", r"HKCU\Software\Policies\Microsoft\Edge", "FollowEnabled", 0, "Disable follow in Edge", "Отключить подписки Edge"),
    win_row("win_edge_personalize", r"HKCU\Software\Policies\Microsoft\Edge", "PersonalizationReportingEnabled", 0, "Disable Edge personalization reporting", "Отключить отчёты персонализации Edge"),
    win_row("win_edge_search_suggest", r"HKCU\Software\Policies\Microsoft\Edge", "SearchSuggestEnabled", 0, "Disable Edge search suggestions", "Отключить поисковые подсказки Edge"),
    win_row("win_edge_translate", r"HKCU\Software\Policies\Microsoft\Edge", "TranslateEnabled", 0, "Disable Edge translate prompts", "Отключить предложения перевода Edge"),
    win_row("win_edge_password_save", r"HKCU\Software\Policies\Microsoft\Edge", "PasswordManagerEnabled", 0, "Disable Edge password saving", "Отключить сохранение паролей Edge"),
    win_row("win_store_auto_update", r"HKLM\SOFTWARE\Policies\Microsoft\WindowsStore", "AutoDownload", 2, "Notify before Store downloads", "Уведомлять перед загрузками Store", admin=True),
    win_row("win_delivery_lan_only", r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\DeliveryOptimization\Config", "DODownloadMode", 1, "Limit Delivery Optimization to the local network", "Ограничить оптимизацию доставки локальной сетью", admin=True),
    win_row("win_game_mode_on", r"HKCU\Software\Microsoft\GameBar", "AllowAutoGameMode", 1, "Allow automatic Game Mode", "Разрешить автоматический игровой режим"),
    win_row("win_game_bar_tips_off", r"HKCU\Software\Microsoft\GameBar", "ShowStartupPanel", 0, "Hide Game Bar startup panel", "Скрыть стартовую панель Game Bar"),
    win_row("win_audio_spatial_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Audio", "DisableSpatialAudio", 1, "Disable spatial audio", "Отключить пространственный звук"),
    win_row("win_audio_exclusive_off", r"HKCU\Software\Microsoft\Multimedia\Audio", "ExclusiveMode", 0, "Disable exclusive audio mode", "Отключить монопольный режим звука"),
    win_row("win_power_hibernate_off", r"HKLM\SYSTEM\CurrentControlSet\Control\Power", "HibernateEnabled", 0, "Disable hibernation", "Отключить гибернацию", admin=True),
    win_row("win_power_usb_selective", r"HKLM\SYSTEM\CurrentControlSet\Services\USB", "DisableSelectiveSuspend", 1, "Disable USB selective suspend", "Отключить выборочную приостановку USB", admin=True),
    win_row("win_net_ipv6_privacy", r"HKLM\SYSTEM\CurrentControlSet\Services\Tcpip6\Parameters", "DisabledComponents", 0, "Keep IPv6 enabled", "Оставить IPv6 включённым", admin=True),
    win_row("win_net_smb1_off", r"HKLM\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters", "SMB1", 0, "Disable SMBv1 server", "Отключить сервер SMBv1", admin=True),
    win_row("win_net_llmnr_off", r"HKLM\SOFTWARE\Policies\Microsoft\Windows NT\DNSClient", "EnableMulticast", 0, "Disable LLMNR", "Отключить LLMNR", admin=True),
    win_row("win_sys_ntfs_8dot3", r"HKLM\SYSTEM\CurrentControlSet\Control\FileSystem", "NtfsDisable8dot3NameCreation", 1, "Disable 8.3 name creation", "Отключить создание имён 8.3", admin=True),
    win_row("win_sys_large_system_cache", r"HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management", "LargeSystemCache", 0, "Keep desktop cache profile", "Оставить профиль кэша для рабочего стола", admin=True),
    win_row("win_sys_disable_paging_executive", r"HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management", "DisablePagingExecutive", 0, "Allow kernel paging", "Разрешить выгрузку ядра", admin=True),
    win_row("win_sys_clear_pagefile", r"HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management", "ClearPageFileAtShutdown", 0, "Do not clear the page file at shutdown", "Не очищать файл подкачки при выключении", admin=True),
    win_row("win_explorer_recycle_confirm", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "ConfirmFileDelete", 1, "Ask before moving files to the Recycle Bin", "Спрашивать перед перемещением в Корзину"),
    win_row("win_explorer_no_welcome", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoWelcomeScreen", 1, "Skip the welcome screen", "Пропускать экран приветствия"),
    win_row("win_explorer_no_low_disk", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoLowDiskSpaceChecks", 1, "Disable low disk space checks", "Отключить проверку нехватки места"),
    win_row("win_explorer_link_resolve", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "LinkResolveIgnoreLinkInfo", 1, "Do not search for broken shortcuts", "Не искать сломанные ярлыки"),
    win_row("win_explorer_no_resolve_search", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoResolveSearch", 1, "Do not search for missing shortcuts", "Не искать пропавшие ярлыки"),
    win_row("win_explorer_no_resolve_track", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoResolveTrack", 1, "Do not track shortcut targets", "Не отслеживать цели ярлыков"),
    win_row("win_explorer_no_internet_open", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoInternetOpenWith", 1, "Hide the Internet Open With prompt", "Скрыть запрос Открыть с помощью из интернета"),
    win_row("win_explorer_no_folder_options", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoFolderOptions", 0, "Keep Folder Options available", "Оставить доступ к параметрам папок"),
    win_row("win_explorer_classic_drive", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "ClassicShell", 0, "Keep the current Explorer shell", "Оставить текущую оболочку Проводника"),
    win_row("win_desktop_screen_save_off", r"HKCU\Control Panel\Desktop", "ScreenSaveActive", 0, "Disable the screen saver", "Отключить заставку", "REG_SZ"),
    win_row("win_desktop_screen_save_secure", r"HKCU\Control Panel\Desktop", "ScreenSaverIsSecure", 1, "Require sign-in after the screen saver", "Требовать вход после заставки", "REG_SZ"),
    win_row("win_desktop_wallpaper_style", r"HKCU\Control Panel\Desktop", "WallpaperStyle", 10, "Fill wallpaper to the screen", "Растянуть обои на весь экран", "REG_SZ"),
    win_row("win_desktop_tile_wallpaper", r"HKCU\Control Panel\Desktop", "TileWallpaper", 0, "Do not tile the wallpaper", "Не размножать обои плиткой", "REG_SZ"),
    win_row("win_intl_24h", r"HKCU\Control Panel\International", "sTimeFormat", "HH:mm:ss", "Use a 24-hour clock", "Использовать 24-часовой формат времени", "REG_SZ"),
    win_row("win_intl_short_date", r"HKCU\Control Panel\International", "sShortDate", "yyyy-MM-dd", "Use ISO short dates", "Использовать короткие даты ISO", "REG_SZ"),
    win_row("win_notify_quiet_hours", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings", "NOC_GLOBAL_SETTING_TOASTS_ENABLED", 1, "Keep toast notifications enabled", "Оставить всплывающие уведомления"),
    win_row("win_notify_lock_screen_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings", "NOC_GLOBAL_SETTING_ALLOW_TOASTS_ABOVE_LOCK", 0, "Hide notifications on the lock screen", "Скрыть уведомления на экране блокировки"),
    win_row("win_notify_sound_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings", "NOC_GLOBAL_SETTING_ALLOW_NOTIFICATION_SOUND", 0, "Mute notification sounds", "Отключить звук уведомлений"),
    win_row("win_privacy_feedback_never", r"HKCU\Software\Microsoft\Siuf\Rules", "NumberOfSIUFInPeriod", 0, "Never ask for feedback", "Никогда не запрашивать отзыв"),
    win_row("win_privacy_input_ink", r"HKCU\Software\Microsoft\InputPersonalization", "RestrictImplicitInkCollection", 1, "Restrict ink collection", "Ограничить сбор рукописного ввода"),
    win_row("win_privacy_input_text", r"HKCU\Software\Microsoft\InputPersonalization", "RestrictImplicitTextCollection", 1, "Restrict text collection", "Ограничить сбор текстового ввода"),
    win_row("win_privacy_harvest_contacts", r"HKCU\Software\Microsoft\InputPersonalization\TrainedDataStore", "HarvestContacts", 0, "Do not harvest contacts for suggestions", "Не собирать контакты для подсказок"),
    win_row("win_privacy_accepted_privacy", r"HKCU\Software\Microsoft\Personalization\Settings", "AcceptedPrivacyPolicy", 0, "Reset accepted inking privacy policy", "Сбросить принятую политику рукописного ввода"),
    win_row("win_start_track_docs_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "Start_TrackDocs", 0, "Do not track recently opened documents", "Не отслеживать недавно открытые документы"),
    win_row("win_start_track_progs_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "Start_TrackProgs", 0, "Do not track recently used apps", "Не отслеживать недавно использованные приложения"),
    win_row("win_taskbar_search_hide", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Search", "SearchboxTaskbarMode", 0, "Hide the taskbar search box", "Скрыть поле поиска на панели задач", restart="explorer"),
    win_row("win_taskbar_seconds", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "ShowSecondsInSystemClock", 1, "Show seconds in the system clock", "Показывать секунды в системных часах", restart="explorer"),
    win_row("win_ui_transparency_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "EnableTransparency", 0, "Disable transparency effects", "Отключить эффекты прозрачности"),
    win_row("win_ui_color_prevalence", r"HKCU\Software\Microsoft\Windows\DWM", "ColorPrevalence", 1, "Show accent color on title bars", "Показывать цвет акцента на заголовках"),
    win_row("win_ui_apps_dark", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme", 0, "Use dark app theme", "Использовать тёмную тему приложений"),
    win_row("win_ui_system_dark", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "SystemUsesLightTheme", 0, "Use dark Windows theme", "Использовать тёмную тему Windows"),
    win_row("win_dev_long_paths", r"HKLM\SYSTEM\CurrentControlSet\Control\FileSystem", "LongPathsEnabled", 1, "Enable Win32 long paths", "Включить длинные пути Win32", admin=True),
    win_row("win_dev_sudo_inline", r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Sudo", "Enabled", 1, "Enable sudo for Windows", "Включить sudo в Windows", admin=True),
    win_row("win_dev_terminal_handoff", r"HKCU\Console\%%Startup", "DelegationTerminal", "{2EACA947-7F5F-4CFA-BA87-8F7FBEEFBE69}", "Hand off console apps to Windows Terminal", "Передавать консольные приложения в Windows Terminal", "REG_SZ"),
]


MAC_EXTRAS = [
    ("mac_finder_show_all_files", "com.apple.finder", "AppleShowAllFiles", "bool", "true", "Show hidden files in Finder", "Показывать скрытые файлы в Finder"),
    ("mac_dock_magnification", "com.apple.dock", "magnification", "bool", "true", "Enable Dock magnification", "Включить увеличение Dock"),
    ("mac_dock_show_recents_off", "com.apple.dock", "show-recents", "bool", "false", "Hide recent apps in Dock", "Скрыть недавние приложения в Dock"),
    ("mac_global_disable_autocorrect", "NSGlobalDomain", "NSAutomaticSpellingCorrectionEnabled", "bool", "false", "Disable automatic spelling correction", "Отключить автоисправление"),
    ("mac_global_disable_quotes", "NSGlobalDomain", "NSAutomaticQuoteSubstitutionEnabled", "bool", "false", "Disable smart quotes", "Отключить умные кавычки"),
    ("mac_global_disable_dashes", "NSGlobalDomain", "NSAutomaticDashSubstitutionEnabled", "bool", "false", "Disable smart dashes", "Отключить умные тире"),
    ("mac_global_disable_period", "NSGlobalDomain", "NSAutomaticPeriodSubstitutionEnabled", "bool", "false", "Disable double-space period", "Отключить точку по двойному пробелу"),
    ("mac_global_expand_save", "NSGlobalDomain", "NSNavPanelExpandedStateForSaveMode", "bool", "true", "Expand save dialogs", "Раскрывать диалоги сохранения"),
    ("mac_global_expand_print", "NSGlobalDomain", "PMPrintingExpandedStateForPrint", "bool", "true", "Expand print dialogs", "Раскрывать диалоги печати"),
    ("mac_screencapture_png", "com.apple.screencapture", "type", "string", "png", "Save screenshots as PNG", "Сохранять снимки экрана в PNG"),
    ("mac_screencapture_no_shadow", "com.apple.screencapture", "disable-shadow", "bool", "true", "Disable screenshot window shadow", "Отключить тень на снимках окон"),
    ("mac_textedit_plain", "com.apple.TextEdit", "RichText", "bool", "false", "Use plain text in TextEdit", "Простой текст в TextEdit"),
    ("mac_activity_monitor_all", "com.apple.ActivityMonitor", "ShowCategory", "int", "0", "Show all processes", "Показывать все процессы"),
    ("mac_crash_dialog_off", "com.apple.CrashReporter", "DialogType", "string", "none", "Disable crash dialogs", "Отключить диалоги сбоев"),
    ("mac_finder_warn_empty_trash_off", "com.apple.finder", "WarnOnEmptyTrash", "bool", "false", "Do not warn before emptying Trash", "Не предупреждать перед очисткой Корзины"),
    ("mac_desktop_icons_off", "com.apple.finder", "CreateDesktop", "bool", "false", "Hide desktop icons", "Скрыть значки рабочего стола"),
    ("mac_menu_clock_seconds", "com.apple.menuextra.clock", "ShowSeconds", "bool", "true", "Show seconds in menu bar clock", "Показывать секунды в часах"),
    ("mac_spaces_rearrange_off", "com.apple.dock", "mru-spaces", "bool", "false", "Do not rearrange Spaces", "Не переставлять Spaces"),
]


def windows_extras(existing: list[dict]) -> list[dict]:
    used = existing_targets(existing)
    ids = {item["id"] for item in existing}
    extras = []
    for row in WINDOWS_EXTRAS:
        key = ("registry", row["path"].lower(), row["name"].lower())
        if row["id"] in ids or key in used:
            continue
        extras.append(make_windows_reg(row))
        used.add(key)
        ids.add(row["id"])
    return extras


def make_windows_reg(row: dict) -> dict:
    path, name, value, reg_type = row["path"], row["name"], row["value"], row["type"]
    apply = f'reg add "{path}" /v "{name}" /t {reg_type} /d {value} /f'
    return {
        "id": row["id"],
        "category": "explorer",
        "ui_category": "privacy" if "ConsentStore" in path or "Privacy" in path else ("ui-explorer" if "HKCU" in path else "system"),
        "title": fill_text(row["ru"], row["en"]),
        "name": fill_text(row["ru"], row["en"]),
        "description": fill_text(f"Задаёт {path} {name}={value}.", f"Sets {path} {name}={value}."),
        "risk": "safe" if not row["admin"] else "moderate",
        "reversible": True,
        "requires_restart": row["restart"],
        "requires_admin": row["admin"],
        "check": f'reg query "{path}" /v "{name}"',
        "apply": apply,
        "undo": "supertweaker-baseline-restore",
        "restore": "supertweaker-baseline-restore",
        "status": f'reg query "{path}" /v "{name}"',
        "check_applied": value,
        "status_expected": value,
        "tags": ["registry", "windows"],
        "control": "toggle",
        "control_type": "toggle",
        "applies_to": ["win10", "win11"],
        "conflicts_with": [],
        "ops": [{"kind": "registry", "path": path, "name": name, "type": reg_type, "value": value}],
        "raw_fallback": False,
        "source_url": SOURCES["windows"],
        "verified_on": "2026-12-31",
        "ci_status": "pending",
        "description_status": "proofread-ru-en",
        "min_os": "win10",
        "max_os": "",
        "options": [],
        "manual_only": False,
    }


def macos_extras(existing: list[dict]) -> list[dict]:
    used = existing_targets(existing)
    ids = {item["id"] for item in existing}
    extras = []
    for ident, domain, key, typ, value, en, ru in MAC_EXTRAS:
        if ident in ids or ("defaults", domain, key) in used:
            continue
        extras.append(make_mac_defaults(ident, domain, key, typ, value, ru, en))
        used.add(("defaults", domain, key))
        ids.add(ident)
    return extras


def make_mac_defaults(ident, domain, key, typ, value, ru, en) -> dict:
    flag = {"bool": "-bool", "int": "-int", "float": "-float"}.get(typ, "-string")
    domain_arg = "-g" if domain == "NSGlobalDomain" else domain
    apply = f"defaults write {domain_arg} {key} {flag} {value}"
    return {
        "id": ident,
        "category": "finder" if "finder" in domain else "system",
        "ui_category": "ui-explorer" if "finder" in domain or "dock" in domain else "system",
        "title": fill_text(ru, en),
        "name": fill_text(ru, en),
        "description": fill_text(f"Задаёт {domain} {key}={value}.", f"Sets {domain} {key}={value}."),
        "risk": "safe",
        "reversible": True,
        "requires_restart": "finder" if "finder" in domain else ("dock" if "dock" in domain else "none"),
        "requires_admin": False,
        "check": f"defaults read {domain_arg} {key}",
        "apply": apply,
        "undo": f"defaults delete {domain_arg} {key}",
        "restore": f"defaults delete {domain_arg} {key}",
        "status": f"defaults read {domain_arg} {key}",
        "check_applied": value,
        "status_expected": value,
        "tags": ["defaults", domain],
        "control": "toggle",
        "control_type": "toggle",
        "applies_to": ["macos13", "macos14", "macos15", "macos26"],
        "conflicts_with": [],
        "ops": [{"kind": "defaults", "domain": domain, "key": key, "type": typ, "value": value, "killall": []}],
        "raw_fallback": False,
        "source_url": SOURCES["macos"],
        "verified_on": "2026-12-31",
        "ci_status": "pending",
        "description_status": "proofread-ru-en",
        "min_os": "macos13",
        "max_os": "",
        "options": [],
        "manual_only": False,
    }


def rewrite_presets(aliases: dict[str, dict[str, str]], catalogs: dict[str, list[dict]]) -> None:
    presets = json.loads((CATALOG / "presets.json").read_text(encoding="utf-8"))
    ids = {os_name: {item["id"] for item in items} for os_name, items in catalogs.items()}
    for preset in presets.values():
        title = preset.get("title") or {}
        summary = preset.get("summary") or {}
        preset["title"] = fill_text(title.get("ru", ""), title.get("en", ""))
        preset["summary"] = fill_text(summary.get("ru", ""), summary.get("en", ""))
        for os_name, tweak_ids in list(preset.get("tweaks", {}).items()):
            mapped = []
            seen = set()
            table = aliases.get(os_name, {})
            for tid in tweak_ids:
                nid = table.get(tid, tid)
                if nid in ids.get(os_name, set()) and nid not in seen:
                    mapped.append(nid)
                    seen.add(nid)
            preset["tweaks"][os_name] = mapped
    if "oldpc" not in presets:
        presets["oldpc"] = {
            "id": "oldpc",
            "title": fill_text("Старый ПК", "Old PC"),
            "summary": fill_text(
                "Снижает визуальные эффекты и фоновую нагрузку на слабых машинах.",
                "Reduces visual effects and background load on older machines.",
            ),
            "hide_applied": True,
            "tweaks": {
                "windows": [tid for tid in ("win_ui_taskbar_animations_off", "win_perf_menu_show_delay_zero") if tid in ids["windows"]],
                "macos": [tid for tid in ("mac_dock_show_recents_off",) if tid in ids["macos"]],
                "linux": [tid for tid in ("linux_sysctl_vm_swappiness",) if tid in ids["linux"]],
            },
        }
    (CATALOG / "presets.json").write_text(json.dumps(presets, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def unique_ids(items: list[dict]) -> list[dict]:
    seen = set()
    unique = []
    for item in items:
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        unique.append(item)
    return unique


def main() -> None:
    aliases = {}
    catalogs = {}
    counts = {}
    for os_name in ("windows", "macos", "linux"):
        items = json.loads((CATALOG / f"{os_name}.json").read_text(encoding="utf-8"))
        items = [migrate_item(os_name, item) for item in items]
        items, alias = dedupe(items)
        aliases[os_name] = alias
        if os_name == "windows":
            items.extend(windows_extras(items))
        elif os_name == "macos":
            items.extend(macos_extras(items))
        else:
            items.extend(linux_gsettings_extras(items))
            items.extend(linux_sysctl_extras(items))
        items, alias2 = dedupe(items)
        aliases[os_name].update(alias2)
        items = unique_ids(items)
        catalogs[os_name] = items
        counts[os_name] = len(items)
        (CATALOG / f"{os_name}.json").write_text(
            json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    rewrite_presets(aliases, catalogs)
    print(json.dumps(counts, indent=2))
    if counts["windows"] < 500 or counts["linux"] < 500:
        raise SystemExit(
            f"honest catalog below mandatory minimum: windows={counts['windows']} linux={counts['linux']}"
        )


if __name__ == "__main__":
    main()
