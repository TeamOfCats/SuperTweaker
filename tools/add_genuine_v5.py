#!/usr/bin/env python3
"""Add documented replacements after the PR #6 catalog cleanup. Never pads."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from migrate_v5 import CATALOG, fill_text, make_linux_gsettings, make_linux_sysctl, make_windows_reg, win_row

TASKBAR = "https://learn.microsoft.com/windows/client-management/mdm/policy-csp-admx-taskbar"
START = "https://learn.microsoft.com/windows/client-management/mdm/policy-csp-admx-startmenu"
KERNEL = "https://www.kernel.org/doc/html/latest/admin-guide/sysctl/kernel.html"
VM = "https://www.kernel.org/doc/html/latest/admin-guide/sysctl/vm.html"
FS = "https://www.kernel.org/doc/html/latest/admin-guide/sysctl/fs.html"
ARCH = "https://wiki.archlinux.org/title/Sysctl"
GSETTINGS = "https://docs.gtk.org/gio/class.Settings.html"

WINDOWS = [
    (TASKBAR, win_row("win_taskbar_disable_notification_center", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "DisableNotificationCenter", 1, "Remove Notifications and Action Center", "Убрать уведомления и центр уведомлений")),
    (TASKBAR, win_row("win_taskbar_hide_sca_health", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "HideSCAHealth", 1, "Hide the Security and Maintenance icon", "Скрыть значок безопасности и обслуживания")),
    (TASKBAR, win_row("win_taskbar_hide_sca_network", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "HideSCANetwork", 1, "Hide the network icon", "Скрыть значок сети")),
    (TASKBAR, win_row("win_taskbar_hide_sca_power", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "HideSCAPower", 1, "Hide the battery icon", "Скрыть значок батареи")),
    (TASKBAR, win_row("win_taskbar_hide_sca_volume", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "HideSCAVolume", 1, "Hide the volume icon", "Скрыть значок громкости")),
    (TASKBAR, win_row("win_taskbar_no_balloon_ads", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "NoBalloonFeatureAdvertisements", 1, "Disable taskbar feature advertisements", "Отключить рекламу функций на панели задач")),
    (TASKBAR, win_row("win_taskbar_no_pin_store", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "NoPinningStoreToTaskbar", 1, "Do not pin Microsoft Store to the taskbar", "Не закреплять Microsoft Store на панели задач")),
    (TASKBAR, win_row("win_taskbar_no_pin_destinations", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "NoPinningToDestinations", 1, "Do not allow pinning items in Jump Lists", "Запретить закрепление элементов в списках переходов")),
    (TASKBAR, win_row("win_taskbar_no_pinning", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "NoPinningToTaskbar", 1, "Do not allow pinning programs to the taskbar", "Запретить закрепление программ на панели задач")),
    (TASKBAR, win_row("win_taskbar_no_notification", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "TaskbarNoNotification", 1, "Turn off all balloon notifications", "Отключить все всплывающие уведомления")),
    (TASKBAR, win_row("win_taskbar_no_pinned_list", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "TaskbarNoPinnedList", 1, "Remove the pinned programs list from the taskbar", "Убрать список закреплённых программ с панели задач")),
    (START, win_row("win_start_desktop_on_signin", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "GoToDesktopOnSignIn", 1, "Go to the desktop instead of Start at sign-in", "Открывать рабочий стол вместо меню Пуск при входе")),
    (START, win_row("win_start_no_pinned_list", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "NoStartMenuPinnedList", 1, "Remove the pinned programs list from Start", "Убрать список закреплённых программ из меню Пуск")),
    (START, win_row("win_start_apps_first", r"HKCU\Software\Policies\Microsoft\Windows\Explorer", "DesktopAppsFirstInAppsView", 1, "List desktop apps first in Start", "Показывать классические приложения первыми в меню Пуск")),
    (START, win_row("win_explorer_clear_recent_on_exit", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "ClearRecentDocsOnExit", 1, "Clear recent documents on exit", "Очищать недавние документы при выходе")),
    (START, win_row("win_start_lock_taskbar", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "LockTaskbar", 1, "Lock the taskbar", "Закрепить панель задач")),
    (START, win_row("win_start_hide_power", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "HidePowerOptions", 1, "Hide power options in Start", "Скрыть параметры питания в меню Пуск")),
    (START, win_row("win_start_no_close", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoClose", 1, "Remove Shut Down from Start", "Убрать команду Завершение работы из меню Пуск")),
    (START, win_row("win_start_force_logoff", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "ForceStartMenuLogOff", 1, "Force Log Off on the Start menu", "Показывать Выход в меню Пуск")),
    (START, win_row("win_start_no_recent_docs", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoRecentDocsMenu", 1, "Remove Recent Items from Start", "Убрать Недавние документы из меню Пуск")),
]

LINUX_SYSCTL = [
    (KERNEL, "kernel.dmesg_restrict", "1", "Restrict dmesg to privileged users", "Ограничить dmesg привилегированными пользователями"),
    (KERNEL, "kernel.kptr_restrict", "2", "Hide kernel pointers from unprivileged users", "Скрыть указатели ядра от обычных пользователей"),
    (KERNEL, "kernel.yama.ptrace_scope", "1", "Restrict ptrace to descendant processes", "Ограничить ptrace дочерними процессами"),
    (KERNEL, "kernel.unprivileged_bpf_disabled", "1", "Disable unprivileged BPF", "Запретить непривилегированный BPF"),
    (KERNEL, "kernel.kexec_load_disabled", "1", "Disable kexec loading", "Запретить загрузку через kexec"),
    (KERNEL, "kernel.perf_event_paranoid", "3", "Restrict perf events to privileged users", "Ограничить события perf привилегированными пользователями"),
    (KERNEL, "kernel.sysrq", "0", "Disable the magic SysRq key", "Отключить клавишу SysRq"),
    (KERNEL, "kernel.panic_on_oops", "1", "Panic on kernel oops", "Вызывать panic при oops ядра"),
    (KERNEL, "kernel.hung_task_timeout_secs", "120", "Report hung tasks after 120 seconds", "Сообщать о зависших задачах через 120 секунд"),
    (KERNEL, "kernel.nmi_watchdog", "1", "Enable the NMI watchdog", "Включить сторожевой таймер NMI"),
    (KERNEL, "kernel.printk_ratelimit", "5", "Rate-limit kernel printk messages", "Ограничить частоту сообщений printk"),
    (KERNEL, "kernel.core_uses_pid", "1", "Append PID to core dump names", "Добавлять PID к имени core dump"),
    (VM, "vm.dirty_background_ratio", "5", "Start background writeback at 5 percent dirty memory", "Начинать фоновую запись при 5 процентах грязной памяти"),
    (VM, "vm.dirty_ratio", "10", "Force writeback at 10 percent dirty memory", "Принудительно сбрасывать запись при 10 процентах грязной памяти"),
    (VM, "vm.vfs_cache_pressure", "50", "Keep inode and dentry cache longer", "Дольше хранить кэш inode и dentry"),
    (VM, "vm.swappiness", "10", "Prefer RAM over swap", "Предпочитать ОЗУ подкачке"),
    (VM, "vm.dirty_expire_centisecs", "1500", "Expire dirty pages after 15 seconds", "Сбрасывать грязные страницы через 15 секунд"),
    (VM, "vm.dirty_writeback_centisecs", "500", "Wake the writeback thread every 5 seconds", "Будить поток записи каждые 5 секунд"),
    (VM, "vm.min_free_kbytes", "65536", "Keep 64 MiB free for atomic allocations", "Держать 64 МиБ свободными для атомарных выделений"),
    (VM, "vm.mmap_min_addr", "65536", "Keep the low 64 KiB unmapped", "Не отображать нижние 64 КиБ"),
    (VM, "vm.overcommit_memory", "0", "Use heuristic memory overcommit", "Использовать эвристический overcommit памяти"),
    (VM, "vm.panic_on_oom", "0", "Do not panic on out-of-memory", "Не вызывать panic при нехватке памяти"),
    (FS, "fs.protected_fifos", "1", "Protect FIFOs in sticky directories", "Защитить FIFO в sticky-каталогах"),
    (FS, "fs.protected_regular", "2", "Protect regular files in sticky directories", "Защитить обычные файлы в sticky-каталогах"),
    (FS, "fs.protected_hardlinks", "1", "Protect hardlinks", "Защитить жёсткие ссылки"),
    (FS, "fs.protected_symlinks", "1", "Protect symlinks", "Защитить символические ссылки"),
    (FS, "fs.suid_dumpable", "0", "Disable core dumps of setuid programs", "Запретить core dump setuid-программ"),
    (FS, "fs.aio-max-nr", "1048576", "Raise the asynchronous I/O limit", "Поднять лимит асинхронного ввода-вывода"),
    (ARCH, "net.ipv4.tcp_fastopen", "3", "Enable TCP Fast Open for clients and servers", "Включить TCP Fast Open для клиентов и серверов"),
    (ARCH, "net.ipv4.tcp_slow_start_after_idle", "0", "Keep the TCP window after idle", "Сохранять окно TCP после простоя"),
    (ARCH, "net.ipv4.tcp_mtu_probing", "1", "Enable TCP MTU probing", "Включить определение MTU для TCP"),
    (ARCH, "net.ipv4.tcp_rfc1337", "1", "Drop RST packets in TIME-WAIT", "Отбрасывать RST в состоянии TIME-WAIT"),
    (ARCH, "net.ipv4.tcp_syncookies", "1", "Enable TCP SYN cookies", "Включить TCP SYN cookies"),
    (ARCH, "net.ipv4.icmp_echo_ignore_broadcasts", "1", "Ignore broadcast ICMP echo requests", "Игнорировать широковещательные ICMP echo"),
    (ARCH, "net.ipv4.conf.all.accept_redirects", "0", "Ignore ICMP redirects", "Игнорировать ICMP redirect"),
    (ARCH, "net.ipv4.conf.all.send_redirects", "0", "Do not send ICMP redirects", "Не отправлять ICMP redirect"),
    (ARCH, "net.ipv4.conf.all.accept_source_route", "0", "Ignore source-routed IPv4 packets", "Игнорировать IPv4-пакеты с маршрутом источника"),
    (ARCH, "net.ipv6.conf.all.accept_source_route", "0", "Ignore source-routed IPv6 packets", "Игнорировать IPv6-пакеты с маршрутом источника"),
    (ARCH, "net.core.somaxconn", "4096", "Raise the listen backlog", "Поднять очередь входящих соединений"),
    (ARCH, "net.ipv4.tcp_fin_timeout", "15", "Shorten TCP FIN timeout", "Сократить тайм-аут TCP FIN"),
]

LINUX_GSETTINGS = [
    ("org.gnome.desktop.interface", "cursor-blink", "false", "Stop the text cursor blinking", "Остановить мигание текстового курсора"),
    ("org.gnome.desktop.interface", "enable-animations", "false", "Disable GNOME animations", "Отключить анимации GNOME"),
    ("org.gnome.desktop.interface", "clock-show-seconds", "true", "Show seconds in the clock", "Показывать секунды в часах"),
    ("org.gnome.desktop.interface", "clock-show-weekday", "true", "Show the weekday in the clock", "Показывать день недели в часах"),
    ("org.gnome.desktop.interface", "clock-format", "24h", "Use a 24-hour clock", "Использовать 24-часовой формат"),
    ("org.gnome.desktop.interface", "gtk-enable-primary-paste", "false", "Disable middle-click paste", "Отключить вставку средней кнопкой"),
    ("org.gnome.desktop.interface", "show-battery-percentage", "true", "Show battery percentage", "Показывать процент заряда"),
    ("org.gnome.desktop.interface", "enable-hot-corners", "false", "Disable the hot corner", "Отключить горячий угол"),
    ("org.gnome.desktop.interface", "text-scaling-factor", "1.25", "Increase text size", "Увеличить размер текста"),
    ("org.gnome.desktop.interface", "cursor-size", "32", "Use a larger mouse cursor", "Использовать более крупный курсор"),
    ("org.gnome.desktop.privacy", "remember-recent-files", "false", "Do not remember recent files", "Не запоминать недавние файлы"),
    ("org.gnome.desktop.privacy", "remember-app-usage", "false", "Do not remember application usage", "Не запоминать использование приложений"),
    ("org.gnome.desktop.privacy", "remove-old-trash-files", "true", "Automatically empty old trash", "Автоматически очищать старую корзину"),
    ("org.gnome.desktop.privacy", "remove-old-temp-files", "true", "Automatically remove old temporary files", "Автоматически удалять старые временные файлы"),
    ("org.gnome.desktop.privacy", "send-software-usage-stats", "false", "Do not send software usage statistics", "Не отправлять статистику использования"),
    ("org.gnome.desktop.privacy", "report-technical-problems", "false", "Do not report technical problems", "Не сообщать о технических проблемах"),
    ("org.gnome.desktop.notifications", "show-banners", "false", "Hide notification banners", "Скрыть баннеры уведомлений"),
    ("org.gnome.desktop.notifications", "show-in-lock-screen", "false", "Hide notifications on the lock screen", "Скрыть уведомления на экране блокировки"),
    ("org.gnome.desktop.screensaver", "lock-enabled", "true", "Lock the screen after blanking", "Блокировать экран после гашения"),
    ("org.gnome.desktop.screensaver", "ubuntu-lock-on-suspend", "true", "Lock the screen on suspend", "Блокировать экран при ждущем режиме"),
    ("org.gnome.desktop.peripherals.touchpad", "tap-to-click", "true", "Enable tap to click", "Включить касание для щелчка"),
    ("org.gnome.desktop.peripherals.touchpad", "natural-scroll", "true", "Use natural touchpad scrolling", "Использовать естественную прокрутку тачпада"),
    ("org.gnome.desktop.peripherals.touchpad", "disable-while-typing", "true", "Disable the touchpad while typing", "Отключать тачпад при наборе"),
    ("org.gnome.desktop.peripherals.mouse", "natural-scroll", "false", "Use traditional mouse scrolling", "Использовать обычную прокрутку мыши"),
    ("org.gnome.desktop.wm.preferences", "button-layout", "appmenu:minimize,maximize,close", "Show minimize and maximize buttons", "Показывать кнопки свернуть и развернуть"),
    ("org.gnome.desktop.wm.preferences", "focus-mode", "click", "Focus windows on click", "Передавать фокус окну по щелчку"),
    ("org.gnome.desktop.wm.preferences", "audible-bell", "false", "Disable the audible bell", "Отключить звуковой сигнал"),
    ("org.gnome.desktop.background", "picture-options", "zoom", "Zoom the wallpaper", "Масштабировать обои"),
    ("org.gnome.desktop.datetime", "automatic-timezone", "true", "Set the time zone automatically", "Определять часовой пояс автоматически"),
    ("org.gnome.desktop.input-sources", "per-window", "true", "Remember the input source per window", "Запоминать раскладку для каждого окна"),
    ("org.gnome.desktop.session", "idle-delay", "300", "Blank the screen after 5 minutes", "Гасить экран через 5 минут"),
    ("org.gnome.desktop.sound", "event-sounds", "false", "Disable event sounds", "Отключить звуки событий"),
]


def load(name: str):
    return json.loads((CATALOG / f"{name}.json").read_text(encoding="utf-8"))


def save(name: str, items) -> None:
    (CATALOG / f"{name}.json").write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def used_registry(items):
    found = set()
    for item in items:
        for op in item.get("ops") or []:
            if op.get("kind") == "registry":
                found.add((op.get("path", "").lower(), op.get("name", "").lower()))
    return found


def used_sysctl(items):
    found = set()
    for item in items:
        for op in item.get("ops") or []:
            if op.get("kind") == "sysctl":
                found.add(op.get("key"))
        if "sysctl" in item.get("apply", ""):
            parts = item["apply"].split()
            for part in parts:
                if part.startswith(("kernel.", "vm.", "fs.", "net.")):
                    found.add(part.split("=")[0])
    return found


def used_gsettings(items):
    found = set()
    for item in items:
        for op in item.get("ops") or []:
            if op.get("kind") == "gsettings":
                found.add((op.get("schema"), op.get("key")))
    return found


def live_sysctl():
    keys = set()
    try:
        dump = subprocess.check_output(["sysctl", "-a"], text=True, stderr=subprocess.DEVNULL)
    except Exception:
        return keys
    for line in dump.splitlines():
        if "=" in line:
            keys.add(line.split("=", 1)[0].strip())
    return keys


def finish(item: dict, source: str, os_name: str) -> dict:
    item["source_url"] = source
    item["verified_on"] = ""
    item["description_status"] = "ru-en"
    item["ci_status"] = "pending"
    item["title"] = fill_text(item["title"]["ru"], item["title"]["en"])
    item["description"] = fill_text(item["description"]["ru"], item["description"]["en"])
    if os_name == "windows":
        item["min_os"], item["max_os"] = "10.0.19041", "10.0.26100"
    else:
        item["min_os"], item["max_os"] = "5.15", "6.12"
        if any(op.get("kind") == "gsettings" for op in item.get("ops") or []):
            item["applies_to"] = ["gnome"]
    return item


def main() -> None:
    windows = load("windows")
    linux = load("linux")
    ids = {item["id"] for item in windows + linux}
    reg = used_registry(windows)
    added_w = 0
    for source, row in WINDOWS:
        key = (row["path"].lower(), row["name"].lower())
        if row["id"] in ids or key in reg:
            continue
        windows.append(finish(make_windows_reg(row), source, "windows"))
        ids.add(row["id"])
        reg.add(key)
        added_w += 1

    live = live_sysctl()
    sys_used = used_sysctl(linux)
    gs_used = used_gsettings(linux)
    added_l = 0
    for source, key, value, en, ru in LINUX_SYSCTL:
        ident = "linux_sysctl_" + key.replace(".", "_").replace("-", "_")
        if key not in live or key in sys_used or ident in ids:
            continue
        linux.append(finish(make_linux_sysctl(key, value, ru, en), source, "linux"))
        sys_used.add(key)
        ids.add(ident)
        added_l += 1
    for schema, key, value, en, ru in LINUX_GSETTINGS:
        ident = "linux_gs_" + schema.replace(".", "_") + "_" + key.replace("-", "_")
        if (schema, key) in gs_used or ident in ids:
            continue
        try:
            subprocess.check_output(["gsettings", "get", schema, key], stderr=subprocess.DEVNULL)
        except Exception:
            continue
        linux.append(
            finish(
                make_linux_gsettings(ident, schema, key, value, ru, en, f"{en}.", f"{ru}."),
                GSETTINGS,
                "linux",
            )
        )
        gs_used.add((schema, key))
        ids.add(ident)
        added_l += 1

    save("windows", windows)
    save("linux", linux)
    print({"windows": len(windows), "linux": len(linux), "added_windows": added_w, "added_linux": added_l})


if __name__ == "__main__":
    main()
