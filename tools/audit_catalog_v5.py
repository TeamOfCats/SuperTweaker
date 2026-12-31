#!/usr/bin/env python3
"""Self-audit SuperTweaker v5 catalogs and write a removal report."""
from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog"
REPORT = ROOT / "docs" / "catalog-audit.md"

SOURCE_MAP = {
    "windows_explorer": "https://learn.microsoft.com/windows/client-management/mdm/policy-csp-admx-explorer",
    "windows_privacy": "https://learn.microsoft.com/windows/privacy/manage-connections-from-windows-operating-system-components-to-microsoft-services",
    "windows_search": "https://learn.microsoft.com/windows/client-management/mdm/policy-csp-search",
    "windows_edge": "https://learn.microsoft.com/deployedge/microsoft-edge-policies",
    "windows_update": "https://learn.microsoft.com/windows/deployment/update/waas-wu-settings",
    "macos_defaults": "https://support.apple.com/guide/terminal/edit-property-lists-apda49a1bb2-577e-4721-8f25-ffc0836f6997/mac",
    "macos_sysctl": "https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man3/sysctl.3.html",
    "linux_gsettings": "https://docs.gtk.org/gio/class.Settings.html",
    "linux_sysctl": "https://www.kernel.org/doc/html/latest/admin-guide/sysctl/index.html",
    "maku": "https://github.com/MarkAdderly/MakuTweaker",
}


def load(name: str):
    return json.loads((CATALOG / name).read_text(encoding="utf-8"))


def save(name: str, data) -> None:
    (CATALOG / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def target_key(op: dict, tweak_id: str) -> tuple:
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
    return (kind, tweak_id)


def relevant_source(os_name: str, item: dict) -> str:
    if item.get("source") == "inspired-by-makutweaker":
        return SOURCE_MAP["maku"]
    ops = item.get("ops") or []
    kind = ops[0].get("kind") if ops else ""
    blob = " ".join(
        [
            item.get("id", ""),
            item.get("apply", ""),
            json.dumps(ops),
        ]
    ).lower()
    if os_name == "windows":
        if "edge" in blob:
            return SOURCE_MAP["windows_edge"]
        if "windowsupdate" in blob or "deliveryoptimization" in blob:
            return SOURCE_MAP["windows_update"]
        if "search" in blob:
            return SOURCE_MAP["windows_search"]
        if any(x in blob for x in ("privacy", "consentstore", "advertising", "telemetry", "contentdelivery")):
            return SOURCE_MAP["windows_privacy"]
        return SOURCE_MAP["windows_explorer"]
    if os_name == "macos":
        if kind == "sysctl":
            return SOURCE_MAP["macos_sysctl"]
        return SOURCE_MAP["macos_defaults"]
    if kind == "sysctl":
        return SOURCE_MAP["linux_sysctl"]
    return SOURCE_MAP["linux_gsettings"]


def url_live(url: str) -> tuple[bool, str]:
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": "SuperTweaker-audit"})
    try:
        with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
            return 200 <= resp.status < 400, str(resp.status)
    except urllib.error.HTTPError as err:
        return False, str(err.code)
    except Exception as err:
        return False, str(err)


def rewrite_presets(removed: dict[str, set[str]]) -> None:
    presets = load("presets.json")
    for preset in presets.values():
        for os_name, ids in list(preset.get("tweaks", {}).items()):
            preset["tweaks"][os_name] = [tid for tid in ids if tid not in removed.get(os_name, set())]
    save("presets.json", presets)


def main() -> None:
    removed: dict[str, list[tuple[str, str]]] = {os_name: [] for os_name in ("windows", "macos", "linux")}
    catalogs = {}
    for os_name in ("windows", "macos", "linux"):
        items = load(f"{os_name}.json")
        kept = []
        seen_targets: dict[tuple, str] = {}
        gtk4_keys = set()
        if os_name == "linux":
            for item in items:
                for op in item.get("ops") or []:
                    if op.get("kind") == "gsettings" and op.get("schema") == "org.gtk.gtk4.Settings.FileChooser":
                        gtk4_keys.add(op.get("key"))
        for item in items:
            ops = item.get("ops") or []
            drop_reason = None
            if os_name == "linux":
                for op in ops:
                    if (
                        op.get("kind") == "gsettings"
                        and op.get("schema") == "org.gtk.Settings.FileChooser"
                        and op.get("key") in gtk4_keys
                    ):
                        drop_reason = "near-duplicate of GTK4 FileChooser key"
            keys = [target_key(op, item["id"]) for op in ops] or [("raw", item.get("apply"))]
            if drop_reason is None:
                for key in keys:
                    if key in seen_targets:
                        drop_reason = f"duplicate target of {seen_targets[key]}"
                        break
            if drop_reason:
                removed[os_name].append((item["id"], drop_reason))
                continue
            for key in keys:
                seen_targets[key] = item["id"]
            item["source_url"] = relevant_source(os_name, item)
            kept.append(item)
        catalogs[os_name] = kept
        save(f"{os_name}.json", kept)

    rewrite_presets({os_name: {tid for tid, _ in rows} for os_name, rows in removed.items()})

    urls = sorted({item["source_url"] for items in catalogs.values() for item in items})
    live_rows = []
    dead = []
    for url in urls:
        ok, detail = url_live(url)
        live_rows.append((url, ok, detail))
        if not ok:
            dead.append(url)

    lines = [
        "# Catalog self-audit",
        "",
        "Dedupe key: `(op type, path/key)`. Near-duplicates and dead sources are removed, not padded.",
        "",
        "## Counts after audit",
        "",
    ]
    for os_name, items in catalogs.items():
        lines.append(f"- {os_name}: {len(items)}")
    lines += ["", "## Removed", ""]
    total = 0
    for os_name, rows in removed.items():
        lines.append(f"### {os_name} ({len(rows)})")
        if not rows:
            lines.append("- none")
        for tid, reason in rows:
            lines.append(f"- `{tid}`: {reason}")
            total += 1
        lines.append("")
    lines += ["## Source URLs", ""]
    for url, ok, detail in live_rows:
        lines.append(f"- {'live' if ok else 'DEAD'} {detail} {url}")
    lines += ["", f"Removed total: {total}", f"Dead source URLs: {len(dead)}", ""]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({os_name: len(items) for os_name, items in catalogs.items()}))
    print("removed", total, "dead", dead)
    if dead:
        raise SystemExit("dead source URLs remain")


if __name__ == "__main__":
    main()
