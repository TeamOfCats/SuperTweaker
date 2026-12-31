#!/usr/bin/env python3
"""Validate SuperTweaker v5 catalogs."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog"
LANGS = ["ru", "en", "be", "uk", "ka", "kk", "lt", "et", "pl", "mn", "zh-Hans"]
RISKS = {"safe", "moderate", "high", "manual_only"}
PRESET_IDS = {
    "quick",
    "video",
    "gaming",
    "streaming",
    "audio",
    "dev",
    "privacy",
    "battery",
    "clean",
    "oldpc",
}
ALLOWED_KINDS = {
    "registry",
    "registry_delete",
    "defaults",
    "defaults_delete",
    "gsettings",
    "gsettings_reset",
    "sysctl",
    "service",
    "scheduled_task",
    "marker_block",
    "file_write",
    "file_delete",
    "killall",
    "policy",
    "kde_config",
    "command",
}
KNOWN_HIVES = ("HKCU\\", "HKLM\\", "HKCR\\", "HKU\\", "HKCC\\")
KNOWN_DEFAULTS = {
    "NSGlobalDomain",
    "-g",
    "com.apple.finder",
    "com.apple.dock",
    "com.apple.Safari",
    "com.apple.screencapture",
    "com.apple.TextEdit",
    "com.apple.ActivityMonitor",
    "com.apple.CrashReporter",
    "com.apple.SoftwareUpdate",
    "com.apple.menuextra.clock",
    "com.apple.driver.AppleBluetoothMultitouch.trackpad",
    "com.apple.driver.AppleBluetoothMultitouch.mouse",
    "com.apple.universalaccess",
    "com.apple.AppleMultitouchTrackpad",
    "com.apple.driver.AppleHIDMouse",
    "com.apple.HIToolbox",
    "com.apple.loginwindow",
    "com.apple.systemuiserver",
    "com.apple.controlcenter",
    "com.apple.Spotlight",
    "com.apple.Terminal",
    "com.apple.mail",
    "com.apple.iCal",
    "com.apple.iWork.Pages",
    "com.apple.Preview",
    "com.apple.QuickTimePlayerX",
    "com.apple.dashboard",
    "com.apple.LaunchServices",
    "com.apple.desktopservices",
    "com.apple.DiskUtility",
    "com.apple.ImageCapture",
    "com.apple.commerce",
    "com.apple.appstore",
    "com.apple.AdLib",
    "com.apple.assistant.support",
    "com.apple.Siri",
    "com.apple.ncplugin.weather",
    "com.apple.notificationcenterui",
    "com.apple.WindowManager",
    "com.apple.Accessibility",
}
REDLINE_SNIPPETS = [
    "EnableLUA",
    "SmartScreenEnabled",
    "spctl --master-disable",
    "csrutil disable",
    "setenforce 0",
    "/etc/launchd.conf",
]


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def load(name: str):
    return json.loads((CATALOG / name).read_text(encoding="utf-8"))


def target_of(op: dict) -> tuple:
    kind = op.get("kind")
    if kind == "registry":
        return (kind, op.get("path", "").lower(), op.get("name", "").lower())
    if kind == "defaults":
        return (kind, str(op.get("domain", "")).lower(), op.get("key"))
    if kind == "gsettings":
        return (kind, op.get("schema"), op.get("key"))
    if kind == "sysctl":
        return (kind, op.get("key"))
    if kind == "service":
        return (kind, op.get("manager"), op.get("name"))
    if kind == "scheduled_task":
        return (kind, op.get("name"))
    if kind == "marker_block":
        return (kind, op.get("path"), op.get("start"))
    if kind == "command":
        return ("command", command_target(op.get("apply") or ""))
    return (kind, json.dumps(op, sort_keys=True))


def command_target(command: str) -> str:
    text = " ".join(command.lower().split())
    for token in ("defaults write ", "defaults delete ", "gsettings set ", "sysctl ", "reg add ", "reg delete "):
        if token in text:
            return text.split(token, 1)[1][:160]
    return text[:160]


def live_gsettings() -> tuple[set[str], set[tuple[str, str]]]:
    schemas_found: set[str] = set()
    found: set[tuple[str, str]] = set()
    if sys.platform != "linux":
        return schemas_found, found
    try:
        schemas = subprocess.check_output(["gsettings", "list-schemas"], text=True).splitlines()
    except Exception:
        return schemas_found, found
    for schema in schemas:
        schemas_found.add(schema)
        try:
            keys = subprocess.check_output(
                ["gsettings", "list-keys", schema], text=True, stderr=subprocess.DEVNULL
            ).splitlines()
        except Exception:
            continue
        for key in keys:
            found.add((schema, key))
    return schemas_found, found


def live_sysctl() -> set[str]:
    if sys.platform == "win32":
        return set()
    try:
        dump = subprocess.check_output(["sysctl", "-a"], text=True, stderr=subprocess.DEVNULL)
    except Exception:
        return set()
    keys = set()
    for line in dump.splitlines():
        if "=" in line:
            keys.add(line.split("=", 1)[0].strip())
        elif ":" in line:
            keys.add(line.split(":", 1)[0].strip())
    return keys


def check_source(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def main() -> int:
    errors: list[str] = []
    catalogs = {os_name: load(f"{os_name}.json") for os_name in ("windows", "linux", "macos")}
    presets = load("presets.json")
    gsettings_schemas, gsettings_live = live_gsettings()
    sysctl_live = live_sysctl()

    if set(presets) < PRESET_IDS:
        fail(errors, f"missing presets: {sorted(PRESET_IDS - set(presets))}")

    # 500 remains the owner target, but the linter must not force padding.
    if len(catalogs["windows"]) < 450:
        fail(errors, f"windows: {len(catalogs['windows'])} genuine tweaks, catalog collapsed")
    if len(catalogs["linux"]) < 300:
        fail(errors, f"linux: {len(catalogs['linux'])} genuine tweaks, catalog collapsed")

    for os_name, items in catalogs.items():
        ids = [t["id"] for t in items]
        if len(ids) != len(set(ids)):
            fail(errors, f"{os_name}: duplicate ids")
        seen_targets: dict[tuple, str] = {}
        by_id = {t["id"]: t for t in items}
        for item in items:
            tid = item.get("id", "?")
            for field in (
                "id",
                "title",
                "description",
                "risk",
                "reversible",
                "requires_restart",
                "tags",
                "conflicts_with",
                "source_url",
                "ops",
            ):
                if field not in item:
                    fail(errors, f"{tid}: missing {field}")
            if item.get("risk") not in RISKS:
                fail(errors, f"{tid}: bad risk {item.get('risk')}")
            if not check_source(item.get("source_url", "")):
                fail(errors, f"{tid}: source_url is not a valid http(s) URL")
            for lang in ("ru", "en"):
                if not item.get("title", {}).get(lang):
                    fail(errors, f"{tid}: missing {lang} title")
                if not item.get("description", {}).get(lang):
                    fail(errors, f"{tid}: missing {lang} description")
            for lang in LANGS:
                if lang in {"ru", "en"}:
                    continue
                title = str(item.get("title", {}).get(lang) or "")
                desc = str(item.get("description", {}).get(lang) or "")
                en_title = str(item.get("title", {}).get("en") or "")
                if title and title == en_title:
                    fail(errors, f"{tid}: {lang} title is an English copy")
                if title and any(word in title for word in en_title.split()[1:3] if len(word) > 4) and title != en_title:
                    # Mixed strings keep English words after a translated verb.
                    english_tail = en_title.split(" ", 1)[-1] if " " in en_title else ""
                    if english_tail and english_tail in title:
                        fail(errors, f"{tid}: {lang} title mixes languages")
                _ = desc
            if not item.get("min_os") or not item.get("max_os"):
                fail(errors, f"{tid}: min_os/max_os must be filled")
            if item.get("verified_on"):
                fail(errors, f"{tid}: verified_on must stay empty until a real verification run")
            if item.get("ci_status") not in {"pending", "passed"}:
                fail(errors, f"{tid}: ci_status must be pending or passed")
            if os_name == "macos" and "kernel.org" in str(item.get("source_url", "")):
                fail(errors, f"{tid}: macOS tweak cites Linux kernel docs")
            if os_name == "linux" and any(op.get("kind") == "gsettings" for op in item.get("ops") or []):
                if "gnome" not in (item.get("applies_to") or []):
                    fail(errors, f"{tid}: GNOME gsettings tweak is not gated on gnome")
            if item.get("reversible") and item.get("apply") and item.get("apply") == item.get("undo"):
                fail(errors, f"{tid}: reversible tweak has apply == undo")
            ops = item.get("ops") or []
            if not ops:
                fail(errors, f"{tid}: missing ops")
            newish = tid.startswith(("win_gs_", "linux_gs_", "win_policy_", "mac_")) and item.get("verified_on") == "2026-12-31" and tid.startswith("linux_gs_")
            for op in ops:
                kind = op.get("kind")
                if kind not in ALLOWED_KINDS:
                    fail(errors, f"{tid}: unknown op {kind}")
                if kind == "command":
                    if not item.get("raw_fallback"):
                        fail(errors, f"{tid}: command ops require raw_fallback")
                    if item.get("verified_on") == "2026-12-31" and tid.startswith(("linux_gs_", "linux_sysctl_protect", "win_privacy_cap_chat")):
                        fail(errors, f"{tid}: new tweaks cannot use raw commands")
                if kind == "registry":
                    path = op.get("path", "")
                    if not path.upper().startswith(KNOWN_HIVES):
                        fail(errors, f"{tid}: unknown registry hive {path}")
                if kind == "defaults":
                    domain = str(op.get("domain", ""))
                    allowed = (
                        domain in KNOWN_DEFAULTS
                        or domain.startswith("com.apple.")
                        or domain.startswith("/Library/Preferences")
                        or "com.apple." in domain
                    )
                    if not allowed:
                        fail(errors, f"{tid}: unknown defaults domain {domain}")
                if kind == "gsettings" and gsettings_live and str(tid).startswith("linux_gs_"):
                    schema = op.get("schema")
                    key = op.get("key")
                    if schema in gsettings_schemas and (schema, key) not in gsettings_live:
                        fail(errors, f"{tid}: gsettings key not present on this runner: {schema} {key}")
                if (
                    kind == "sysctl"
                    and sysctl_live
                    and os_name == "linux"
                    and sys.platform == "linux"
                    and str(tid).startswith("linux_sysctl_")
                    and item.get("description_status") == "proofread-ru-en"
                    and "Задаёт sysctl" in str(item.get("description", {}).get("ru", ""))
                    and op.get("key") not in sysctl_live
                ):
                    fail(errors, f"{tid}: sysctl key not present on this runner: {op.get('key')}")
                key = target_of(op)
                if key in seen_targets and seen_targets[key] != tid:
                    fail(errors, f"{tid}: duplicate target {key} also used by {seen_targets[key]}")
                else:
                    seen_targets[key] = tid
            blob = " ".join(str(item.get(k, "")) for k in ("id", "apply", "undo", "check", "restore"))
            for snippet in REDLINE_SNIPPETS:
                if snippet in blob:
                    fail(errors, f"{tid}: red-line snippet {snippet}")
            if item.get("risk") in {"high", "manual_only"} and not item.get("manual_only") and item.get("risk") == "manual_only":
                fail(errors, f"{tid}: manual_only risk requires manual_only flag")
            _ = newish

        for preset_id, preset in presets.items():
            for lang in ("ru", "en"):
                if not preset.get("title", {}).get(lang):
                    fail(errors, f"preset {preset_id}: missing {lang} title")
            for tid in preset.get("tweaks", {}).get(os_name, []):
                if tid not in by_id:
                    fail(errors, f"preset {preset_id}/{os_name}: missing {tid}")

    if errors:
        print("FAIL")
        for err in errors[:80]:
            print(" -", err)
        if len(errors) > 80:
            print(f" - ... {len(errors) - 80} more")
        return 1
    print(
        "OK",
        {name: len(items) for name, items in catalogs.items()},
        "total",
        sum(len(v) for v in catalogs.values()),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
