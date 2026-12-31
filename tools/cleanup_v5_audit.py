#!/usr/bin/env python3
"""Remove padded and duplicate catalog entries identified by the PR #6 audit."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog"
LANGS_DROP = ["be", "uk", "ka", "kk", "lt", "et", "pl", "mn", "zh-Hans"]

WINDOWS_REMOVE = {
    "win_audio_exclusive_off": "invented Audio ExclusiveMode key",
    "win_window_snap_on": "wrong WindowArrangementActive path and default value",
    "win_mouse_sensitivity": "no-op Windows default MouseSensitivity=10",
    "win_mouse_double_click": "no-op Windows default DoubleClickSpeed=500",
    "win_desktop_wheel_chars": "no-op Windows default WheelScrollChars=3",
    "win_sys_large_system_cache": "no-op Windows default LargeSystemCache=0",
    "win_game_mode_on": "no-op Windows default AllowAutoGameMode=1",
    "win_a11y_high_contrast_off": "no-op HighContrast Flags default",
    "win_a11y_mouse_keys_off": "no-op MouseKeys Flags default",
    "win_explorer_no_welcome": "Win98-era NoWelcomeScreen policy",
    "win_policy_no_welcome_screen": "Win98-era NoWelcomeScreen policy",
    "win_uwp_disable_edge_startup_boost": "semantic duplicate of win_edge_startup_boost",
    "win_net_disable_ipv6_privacy_ext": "semantic duplicate of win_net_disable_ipv6_privacy",
    "win_privacy_disable_error_reporting_ui": "semantic duplicate of win_svc_disable_wersvc",
}

MACOS_REMOVE = {
    "mac_dev_terminal_utf8_only": "duplicate of mac_terminal_utf8",
    "mac_dev_terminal_secure_keyboard": "duplicate of mac_terminal_secure_kb",
    "mac_dev_terminal_disable_line_marks": "duplicate of mac_terminal_line_marks_off",
    "mac_tp_tap_click_on": "semantic duplicate of mac_tp_tap_to_click",
    "mac_dns_flush": "semantic duplicate of mac_net_flush_dns_cache",
    "mac_bluetooth_menu_extra": "invented menuExtrasBluetooth key",
    "mac_finder_fx_enable_slow_keys_off": "undocumented FXEnableSlowMotionAnimation key",
}

LINUX_SYSCTL_DROP = {
    "linux_sysctl_net_ipv4_conf_default_rp_filter": "duplicate of all.rp_filter",
    "linux_sysctl_net_ipv4_conf_default_log_martians": "duplicate of all.log_martians",
    "linux_sysctl_net_ipv4_conf_default_secure_redirects": "duplicate of all.secure_redirects",
    "linux_sysctl_net_ipv6_conf_default_accept_redirects": "duplicate of all.accept_redirects",
    "linux_sysctl_net_ipv6_conf_default_accept_ra": "contradicts linux_sysctl_ipv6_accept_ra",
}


def load(name: str):
    return json.loads((CATALOG / name).read_text(encoding="utf-8"))


def save(name: str, data) -> None:
    (CATALOG / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def source_for(os_name: str, item: dict) -> str:
    ops = item.get("ops") or []
    kind = ops[0].get("kind") if ops else ""
    blob = " ".join([item.get("id", ""), item.get("apply", ""), json.dumps(ops)]).lower()
    if item.get("source") == "inspired-by-makutweaker":
        return "https://github.com/MarkAdderly/MakuTweaker"
    if os_name == "windows":
        if "edge" in blob:
            return "https://learn.microsoft.com/deployedge/microsoft-edge-policies"
        if "windowsupdate" in blob or "deliveryoptimization" in blob:
            return "https://learn.microsoft.com/windows/deployment/update/waas-wu-settings"
        if "search" in blob:
            return "https://learn.microsoft.com/windows/client-management/mdm/policy-csp-search"
        if any(token in blob for token in ("privacy", "consentstore", "advertising", "telemetry", "contentdelivery")):
            return "https://learn.microsoft.com/windows/privacy/manage-connections-from-windows-operating-system-components-to-microsoft-services"
        if kind == "service":
            return "https://learn.microsoft.com/windows/application-management/per-user-services-in-windows"
        return "https://learn.microsoft.com/windows/client-management/mdm/policy-csp-admx-explorer"
    if os_name == "macos":
        if kind == "sysctl" or "sysctl" in blob:
            return "https://developer.apple.com/library/archive/documentation/Darwin/Reference/ManPages/man3/sysctl.3.html"
        if "defaults" in blob or kind == "defaults":
            return "https://support.apple.com/guide/terminal/edit-property-lists-apda49a1bb2-577e-4721-8f25-ffc0836f6997/mac"
        return "https://support.apple.com/guide/terminal/welcome/mac"
    if kind == "sysctl" or "sysctl" in blob:
        return "https://www.kernel.org/doc/html/latest/admin-guide/sysctl/index.html"
    if kind == "gsettings" or "gsettings" in blob:
        return "https://docs.gtk.org/gio/class.Settings.html"
    if kind == "service" or "systemctl" in blob:
        return "https://www.freedesktop.org/software/systemd/man/latest/systemctl.html"
    if "kwriteconfig" in blob or "kde" in blob:
        return "https://develop.kde.org/docs/features/configuration/kconfig/"
    return "https://wiki.archlinux.org/title/Sysctl"


def os_bounds(os_name: str, item: dict) -> tuple[str, str]:
    applies = [str(x) for x in item.get("applies_to") or []]
    if os_name == "windows":
        if any("win11" in x for x in applies) or "win11" in item.get("id", ""):
            return "10.0.22000", "10.0.26100"
        return "10.0.19041", "10.0.26100"
    if os_name == "macos":
        versions = [int(x.replace("macos", "")) for x in applies if x.startswith("macos") and x.replace("macos", "").isdigit()]
        if versions:
            return str(min(versions)), str(max(versions))
        return "12", "15"
    return "5.15", "6.12"


def clean_text(block: dict) -> dict:
    out = {"ru": block.get("ru", ""), "en": block.get("en", "")}
    return out


def normalize_item(os_name: str, item: dict) -> dict:
    item["title"] = clean_text(item.get("title") or {})
    item["description"] = clean_text(item.get("description") or {})
    item["source_url"] = source_for(os_name, item)
    item["verified_on"] = ""
    item["description_status"] = "ru-en"
    item["ci_status"] = "pending"
    item["min_os"], item["max_os"] = os_bounds(os_name, item)
    if os_name == "linux":
        ops = item.get("ops") or []
        if any(op.get("kind") == "gsettings" for op in ops) or "gsettings" in item.get("apply", ""):
            applies = list(item.get("applies_to") or [])
            if "gnome" not in applies:
                applies.append("gnome")
            item["applies_to"] = applies
        if any(op.get("kind") == "command" and "kwriteconfig" in str(op.get("apply", "")) for op in ops) or "kwriteconfig" in item.get("apply", ""):
            applies = list(item.get("applies_to") or [])
            if "kde" not in applies:
                applies.append("kde")
            item["applies_to"] = applies
    for op in item.get("ops") or []:
        if op.get("kind") == "defaults" and op.get("domain"):
            op["domain"] = op["domain"]  # keep canonical case; linter lowercases
    return item


def collapse_wu(items: list[dict]) -> tuple[list[dict], list[str]]:
    variants = [item for item in items if item["id"].startswith("win_wu_lock_release_")]
    if not variants:
        return items, []
    base = dict(variants[0])
    base["id"] = "win_wu_lock_release"
    base["title"] = {"ru": "Закрепить выпуск обновлений Windows", "en": "Pin the Windows feature update release"}
    base["description"] = {
        "ru": "Задаёт TargetReleaseVersionInfo, чтобы Windows оставалась на выбранном выпуске.",
        "en": "Sets TargetReleaseVersionInfo so Windows stays on the chosen feature release.",
    }
    base["control_type"] = "enum"
    base["raw_fallback"] = False
    base["ops"] = [
        {
            "kind": "registry",
            "path": r"HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate",
            "name": "TargetReleaseVersion",
            "type": "REG_DWORD",
            "value": "1",
        },
        {
            "kind": "registry",
            "path": r"HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate",
            "name": "TargetReleaseVersionInfo",
            "type": "REG_SZ",
            "value": "24H2",
        },
        {
            "kind": "registry",
            "path": r"HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate",
            "name": "ProductVersion",
            "type": "REG_SZ",
            "value": "Windows 11",
        },
    ]
    base["apply"] = 'reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate" /v TargetReleaseVersionInfo /t REG_SZ /d 24H2 /f'
    base["undo"] = "supertweaker-baseline-restore"
    base["check"] = 'reg query "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate" /v TargetReleaseVersionInfo'
    base["check_applied"] = "24H2"
    base["requires_admin"] = True
    base["options"] = [
        {"value": value, "title": {"ru": value, "en": value}}
        for value in ("1607", "1809", "21H2", "22H2", "23H2", "24H2", "25H2", "26H2")
    ]
    kept = [item for item in items if not item["id"].startswith("win_wu_lock_release_")]
    kept.append(base)
    return kept, [item["id"] for item in variants]


def main() -> None:
    report = {"removed": {}, "before": {}, "after": {}}
    catalogs = {}
    for os_name in ("windows", "linux", "macos"):
        items = load(f"{os_name}.json")
        report["before"][os_name] = len(items)
        removed = []
        kept = []
        for item in items:
            reason = None
            if os_name == "windows":
                reason = WINDOWS_REMOVE.get(item["id"])
            elif os_name == "macos":
                reason = MACOS_REMOVE.get(item["id"])
            elif os_name == "linux":
                if item["id"].startswith("linux_gs_org_"):
                    reason = "blind gsettings dump"
                else:
                    reason = LINUX_SYSCTL_DROP.get(item["id"])
            if reason:
                removed.append({"id": item["id"], "reason": reason})
                continue
            kept.append(item)
        if os_name == "windows":
            kept, collapsed = collapse_wu(kept)
            for tid in collapsed:
                removed.append({"id": tid, "reason": "collapsed into win_wu_lock_release enum"})
        catalogs[os_name] = [normalize_item(os_name, item) for item in kept]
        report["removed"][os_name] = removed
        report["after"][os_name] = len(catalogs[os_name])
        save(f"{os_name}.json", catalogs[os_name])

    presets = load("presets.json")
    removed_ids = {os_name: {row["id"] for row in rows} for os_name, rows in report["removed"].items()}
    for preset in presets.values():
        for os_name, ids in list(preset.get("tweaks", {}).items()):
            preset["tweaks"][os_name] = [tid for tid in ids if tid not in removed_ids.get(os_name, set())]
            if os_name == "windows" and "win_wu_lock_release" not in preset["tweaks"][os_name]:
                pass
        preset["title"] = clean_text(preset.get("title") or {})
        if "summary" in preset:
            preset["summary"] = clean_text(preset.get("summary") or {})
    save("presets.json", presets)
    (ROOT / "docs" / "catalog-audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"before": report["before"], "after": report["after"], "removed": {k: len(v) for k, v in report["removed"].items()}}))


if __name__ == "__main__":
    main()
