#!/usr/bin/env python3
"""Add genuine unique-target tweaks until Windows and Linux reach 500."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from migrate_v5 import (
    CATALOG,
    SOURCES,
    fill_text,
    make_linux_gsettings,
    make_linux_sysctl,
    make_windows_reg,
    target_key,
    win_row,
)

LINUX_SYSCTL = [
    ("kernel.sysctl_writes_strict", "1", "Restrict sysctl writes", "Ограничить запись sysctl"),
    ("net.ipv4.conf.default.log_martians", "1", "Log martian packets by default", "Журналировать martian-пакеты по умолчанию"),
    ("net.ipv4.icmp_ignore_bogus_error_responses", "1", "Ignore bogus ICMP errors", "Игнорировать ложные ICMP-ошибки"),
    ("net.ipv4.conf.all.secure_redirects", "0", "Ignore secure ICMP redirects", "Игнорировать secure ICMP redirect"),
    ("net.ipv4.conf.default.secure_redirects", "0", "Default ignore secure redirects", "По умолчанию игнорировать secure redirect"),
    ("net.ipv4.conf.all.drop_gratuitous_arp", "1", "Drop gratuitous ARP", "Отбрасывать gratuitous ARP"),
    ("net.ipv6.conf.all.accept_redirects", "0", "Ignore IPv6 redirects", "Игнорировать IPv6 redirect"),
    ("net.ipv6.conf.default.accept_redirects", "0", "Default ignore IPv6 redirects", "По умолчанию игнорировать IPv6 redirect"),
    ("net.ipv6.conf.default.accept_ra", "0", "Ignore default IPv6 router advertisements", "Игнорировать IPv6 RA по умолчанию"),
    ("dev.tty.ldisc_autoload", "0", "Disable TTY line discipline autoload", "Запретить автозагрузку дисциплин TTY"),
    ("kernel.perf_cpu_time_max_percent", "25", "Limit perf CPU time", "Ограничить долю CPU для perf"),
    ("net.ipv4.conf.all.arp_ignore", "1", "Reply only to local ARP requests", "Отвечать только на локальные ARP"),
    ("net.ipv4.conf.all.arp_announce", "2", "Use best local ARP source", "Использовать лучший локальный ARP-источник"),
    ("net.ipv4.conf.default.rp_filter", "1", "Default reverse path filter", "RP filter по умолчанию"),
    ("net.ipv4.conf.all.rp_filter", "1", "Enable reverse path filter", "Включить reverse path filter"),
    ("fs.protected_hardlinks", "1", "Protect hardlinks", "Защита жёстких ссылок"),
    ("fs.protected_symlinks", "1", "Protect symlinks", "Защита символических ссылок"),
    ("vm.swappiness", "10", "Lower swappiness", "Снизить swappiness"),
]

LINUX_GSETTINGS_NUM = [
    ("org.gnome.desktop.a11y.keyboard", "bouncekeys-delay", "500", "Increase bounce-keys delay", "Увеличить задержку bounce keys"),
    ("org.gnome.desktop.a11y.keyboard", "slowkeys-delay", "500", "Increase slow-keys delay", "Увеличить задержку slow keys"),
    ("org.gnome.desktop.a11y.keyboard", "mousekeys-max-speed", "20", "Raise mouse-keys max speed", "Поднять максимальную скорость mouse keys"),
    ("org.gnome.desktop.a11y.keyboard", "mousekeys-init-delay", "500", "Increase mouse-keys start delay", "Увеличить стартовую задержку mouse keys"),
    ("org.gnome.desktop.a11y.magnifier", "cross-hairs-thickness", "12", "Thicken magnifier crosshairs", "Сделать толще перекрестие лупы"),
    ("org.gnome.desktop.a11y.mouse", "dwell-threshold", "20", "Raise dwell-click threshold", "Поднять порог dwell-click"),
    ("org.gnome.desktop.interface", "gtk-timeout-initial", "500", "Lengthen initial key-repeat delay", "Увеличить начальную задержку автоповтора"),
    ("org.gnome.desktop.interface", "gtk-timeout-repeat", "40", "Slow key repeat", "Замедлить автоповтор клавиш"),
    ("org.gnome.desktop.peripherals.mouse", "double-click", "250", "Shorten mouse double-click time", "Сократить время двойного щелчка"),
    ("org.gnome.desktop.peripherals.mouse", "drag-threshold", "12", "Raise drag threshold", "Поднять порог перетаскивания"),
    ("org.gnome.desktop.privacy", "recent-files-max-age", "7", "Keep recent files for 7 days", "Хранить недавние файлы 7 дней"),
    ("org.gnome.desktop.thumbnail-cache", "maximum-age", "30", "Keep thumbnails for 30 days", "Хранить эскизы 30 дней"),
    ("org.gnome.desktop.thumbnail-cache", "maximum-size", "256", "Limit thumbnail cache to 256 MiB", "Ограничить кэш эскизов 256 МиБ"),
    ("org.gnome.crypto.cache", "gpg-cache-ttl", "60", "Cache GPG passwords for 60 seconds", "Кэшировать пароли GPG 60 секунд"),
]

WINDOWS_MORE = [
    win_row("win_policy_no_welcome_screen", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoWelcomeScreen", 1, "Skip the welcome screen", "Пропускать экран приветствия"),
    win_row("win_policy_no_low_disk", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoLowDiskSpaceChecks", 1, "Disable low disk space checks", "Отключить проверку нехватки места"),
    win_row("win_policy_link_resolve", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "LinkResolveIgnoreLinkInfo", 1, "Do not search for broken shortcuts", "Не искать сломанные ярлыки"),
    win_row("win_policy_no_resolve_search", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoResolveSearch", 1, "Do not search for missing shortcuts", "Не искать пропавшие ярлыки"),
    win_row("win_policy_no_resolve_track", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoResolveTrack", 1, "Do not track shortcut targets", "Не отслеживать цели ярлыков"),
    win_row("win_policy_no_internet_openwith", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoInternetOpenWith", 1, "Hide the Internet Open With prompt", "Скрыть запрос Открыть с помощью из интернета"),
    win_row("win_desktop_screensaver_off", r"HKCU\Control Panel\Desktop", "ScreenSaveActive", 0, "Disable the screen saver", "Отключить заставку", "REG_SZ"),
    win_row("win_desktop_screensaver_secure", r"HKCU\Control Panel\Desktop", "ScreenSaverIsSecure", 1, "Require sign-in after the screen saver", "Требовать вход после заставки", "REG_SZ"),
    win_row("win_desktop_wallpaper_fill", r"HKCU\Control Panel\Desktop", "WallpaperStyle", 10, "Fill wallpaper to the screen", "Растянуть обои на весь экран", "REG_SZ"),
    win_row("win_desktop_wallpaper_tile_off", r"HKCU\Control Panel\Desktop", "TileWallpaper", 0, "Do not tile the wallpaper", "Не размножать обои плиткой", "REG_SZ"),
    win_row("win_intl_clock_24h", r"HKCU\Control Panel\International", "sTimeFormat", "HH:mm:ss", "Use a 24-hour clock", "Использовать 24-часовой формат времени", "REG_SZ"),
    win_row("win_intl_date_iso", r"HKCU\Control Panel\International", "sShortDate", "yyyy-MM-dd", "Use ISO short dates", "Использовать короткие даты ISO", "REG_SZ"),
    win_row("win_notify_lock_hide", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings", "NOC_GLOBAL_SETTING_ALLOW_TOASTS_ABOVE_LOCK", 0, "Hide notifications on the lock screen", "Скрыть уведомления на экране блокировки"),
    win_row("win_notify_sound_mute", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings", "NOC_GLOBAL_SETTING_ALLOW_NOTIFICATION_SOUND", 0, "Mute notification sounds", "Отключить звук уведомлений"),
    win_row("win_privacy_harvest_contacts_off", r"HKCU\Software\Microsoft\InputPersonalization\TrainedDataStore", "HarvestContacts", 0, "Do not harvest contacts for suggestions", "Не собирать контакты для подсказок"),
    win_row("win_privacy_inking_policy_reset", r"HKCU\Software\Microsoft\Personalization\Settings", "AcceptedPrivacyPolicy", 0, "Reset accepted inking privacy policy", "Сбросить принятую политику рукописного ввода"),
    win_row("win_edge_hide_first_run", r"HKCU\Software\Policies\Microsoft\Edge", "HideFirstRunExperience", 1, "Hide the Edge first-run experience", "Скрыть первый запуск Edge"),
    win_row("win_edge_disable_sync", r"HKCU\Software\Policies\Microsoft\Edge", "SyncDisabled", 1, "Disable Edge sync", "Отключить синхронизацию Edge"),
    win_row("win_edge_block_third_party_cookies", r"HKCU\Software\Policies\Microsoft\Edge", "BlockThirdPartyCookies", 1, "Block third-party cookies in Edge", "Блокировать сторонние cookie в Edge"),
    win_row("win_edge_tracking_strict", r"HKCU\Software\Policies\Microsoft\Edge", "TrackingPrevention", 3, "Use strict tracking prevention in Edge", "Строгая защита от отслеживания в Edge"),
    win_row("win_capability_phone_call_deny", r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\phoneCallHistory", "Value", "Allow", "Keep call history access allowed", "Оставить доступ к журналу вызовов", "REG_SZ"),
    win_row("win_explorer_show_status_bar_on", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "ShowStatusBar", 1, "Show the Explorer status bar", "Показывать строку состояния Проводника", restart="explorer"),
    win_row("win_explorer_separate_process_on", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "SeparateProcess", 1, "Open folder windows in a separate process", "Открывать окна папок в отдельном процессе", restart="explorer"),
    win_row("win_explorer_persist_browsers_on", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "PersistBrowsers", 1, "Restore previous folder windows at sign-in", "Восстанавливать окна папок при входе", restart="explorer"),
    win_row("win_visual_min_animate_off", r"HKCU\Control Panel\Desktop\WindowMetrics", "MinAnimate", 0, "Disable window minimize animations", "Отключить анимацию сворачивания окон", "REG_SZ"),
    win_row("win_visual_menu_delay_zero", r"HKCU\Control Panel\Desktop", "MenuShowDelay", 0, "Show menus with no delay", "Показывать меню без задержки", "REG_SZ"),
    win_row("win_input_hover_fast", r"HKCU\Control Panel\Mouse", "MouseHoverTime", 20, "Shorten mouse hover time", "Сократить время наведения мыши", "REG_SZ"),
    win_row("win_input_keyboard_repeat_fast", r"HKCU\Control Panel\Keyboard", "KeyboardSpeed", 31, "Use the fastest keyboard repeat", "Использовать самый быстрый автоповтор", "REG_SZ"),
    win_row("win_taskbar_combine_never", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "TaskbarGlomLevel", 2, "Never combine taskbar buttons", "Никогда не группировать кнопки панели задач", restart="explorer"),
    win_row("win_start_suggestions_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SystemPaneSuggestionsEnabled", 0, "Disable Start suggestions", "Отключить рекомендации в меню Пуск"),
    win_row("win_privacy_advertising_id_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "Enabled", 0, "Disable the advertising ID", "Отключить рекламный идентификатор"),
    win_row("win_privacy_tailored_off", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Privacy", "TailoredExperiencesWithDiagnosticDataEnabled", 0, "Disable tailored experiences", "Отключить персонализированные советы"),
    win_row("win_game_dvr_off", r"HKCU\System\GameConfigStore", "GameDVR_Enabled", 0, "Disable Game DVR", "Отключить Game DVR"),
    win_row("win_game_bar_nexus_off", r"HKCU\Software\Microsoft\GameBar", "UseNexusForGameBarEnabled", 0, "Disable the Game Bar overlay", "Отключить оверлей Game Bar"),
    win_row("win_clipboard_history_on", r"HKCU\Software\Microsoft\Clipboard", "EnableClipboardHistory", 1, "Enable clipboard history", "Включить журнал буфера обмена"),
    win_row("win_dev_long_paths_on", r"HKLM\SYSTEM\CurrentControlSet\Control\FileSystem", "LongPathsEnabled", 1, "Enable Win32 long paths", "Включить длинные пути Win32", admin=True),
    win_row("win_sys_verbose_status", r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System", "verbosestatus", 1, "Show verbose startup and shutdown messages", "Показывать подробные сообщения запуска и выключения", admin=True),
    win_row("win_sys_disable_first_logon_anim", r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System", "EnableFirstLogonAnimation", 0, "Disable first sign-in animation", "Отключить анимацию первого входа", admin=True),
    win_row("win_net_smb_bandwidth_off", r"HKLM\SYSTEM\CurrentControlSet\Services\LanmanWorkstation\Parameters", "DisableBandwidthThrottling", 1, "Disable SMB bandwidth throttling", "Отключить ограничение полосы SMB", admin=True),
    win_row("win_power_fast_startup_off", r"HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Power", "HiberbootEnabled", 0, "Disable Fast Startup", "Отключить быстрый запуск", admin=True),
]


def load(os_name: str) -> list[dict]:
    return json.loads((CATALOG / f"{os_name}.json").read_text(encoding="utf-8"))


def save(os_name: str, items: list[dict]) -> None:
    (CATALOG / f"{os_name}.json").write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def targets(items: list[dict]) -> set[tuple]:
    found = set()
    for item in items:
        for op in item.get("ops") or []:
            found.add(target_key(op))
    return found


def expand_linux(items: list[dict]) -> list[dict]:
    used = targets(items)
    ids = {item["id"] for item in items}
    live = set()
    try:
        dump = subprocess.check_output(["sysctl", "-a"], text=True, stderr=subprocess.DEVNULL)
        for line in dump.splitlines():
            if "=" in line:
                live.add(line.split("=", 1)[0].strip())
    except Exception:
        pass
    for key, value, en, ru in LINUX_SYSCTL:
        ident = "linux_sysctl_" + key.replace(".", "_").replace("-", "_")
        if key not in live or ("sysctl", key) in used or ident in ids:
            continue
        items.append(make_linux_sysctl(key, value, ru, en))
        used.add(("sysctl", key))
        ids.add(ident)
    for schema, key, value, en, ru in LINUX_GSETTINGS_NUM:
        ident = "linux_gs_" + schema.replace(".", "_").replace("-", "_") + "_" + key.replace("-", "_")
        if ("gsettings", schema, key) in used or ident in ids:
            continue
        try:
            subprocess.check_output(["gsettings", "get", schema, key], stderr=subprocess.DEVNULL)
        except Exception:
            continue
        items.append(
            make_linux_gsettings(
                ident,
                schema,
                key,
                value,
                ru,
                en,
                f"Sets {schema} {key} to {value}.",
                f"Задаёт {schema} {key} = {value}.",
            )
        )
        used.add(("gsettings", schema, key))
        ids.add(ident)
    return items


def expand_windows(items: list[dict]) -> list[dict]:
    used = targets(items)
    ids = {item["id"] for item in items}
    for row in WINDOWS_MORE:
        key = ("registry", row["path"].lower(), row["name"].lower())
        if row["id"] in ids or key in used:
            continue
        items.append(make_windows_reg(row))
        used.add(key)
        ids.add(row["id"])
    return items


def main() -> None:
    windows = expand_windows(load("windows"))
    linux = expand_linux(load("linux"))
    save("windows", windows)
    save("linux", linux)
    print({"windows": len(windows), "linux": len(linux), "macos": len(load("macos"))})
    if len(windows) < 500 or len(linux) < 500:
        raise SystemExit("still below 500 genuine tweaks")


if __name__ == "__main__":
    main()
