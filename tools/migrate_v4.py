#!/usr/bin/env python3
"""Add declarative ops to SuperTweaker catalogs. Unparsed tweaks keep raw_fallback."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog"

REG_ADD = re.compile(
    r'^reg add "(?P<path>[^"]+)" /v "(?P<name>[^"]+)" /t (?P<type>REG_\w+) /d (?P<value>"[^"]*"|[^ ]+) /f$',
    re.I,
)
REG_ADD_VE = re.compile(
    r'^reg add "(?P<path>[^"]+)" /ve /d "(?P<value>[^"]*)" /f$',
    re.I,
)
REG_DELETE = re.compile(
    r'^reg delete "(?P<path>[^"]+)" /v "(?P<name>[^"]+)" /f$',
    re.I,
)
SC_DISABLE = re.compile(
    r"^sc config (?P<name>\S+) start= disabled(?: && sc stop (?P=name))?$",
    re.I,
)
SC_STOP_DISABLE = re.compile(
    r'^sc stop "?(?P<name>[^"\s]+)"? & sc config "?(?P=name)"? start= disabled$',
    re.I,
)
SCHTASKS = re.compile(
    r'^schtasks /Change /TN "(?P<name>[^"]+)" /(?P<flag>Disable|Enable)$',
    re.I,
)
DEFAULTS_WRITE = re.compile(
    r"""^defaults write (?P<domain>\S+) (?P<key>"[^"]+"|'[^']+'|\S+) -(?P<type>bool|int|float|string) (?P<value>.+)$"""
)
GSETTINGS_SET = re.compile(
    r"^gsettings set (?P<schema>\S+) (?P<key>\S+) (?P<value>.+)$"
)
SYSCTL_PRINTF_REDIR = re.compile(
    r"^printf '%s\\n' '(?P<key>[^']+) = (?P<value>[^']+)' > (?P<file>/etc/sysctl\.d/\S+) && sysctl -w (?P=key)=(?P=value)$"
)
SYSCTL_PRINTF_TEE = re.compile(
    r"^printf '%s = %s\\n' '(?P<key>[^']+)' '(?P<value>[^']+)' \| tee (?P<file>/etc/sysctl\.d/\S+) >/dev/null && sysctl -w (?P=key)=(?P=value)$"
)
SYSTEMCTL = re.compile(
    r"^systemctl (?P<verb>enable|disable) --now (?P<name>\S+)$"
)
HOSTS = "supertweaker-hosts-apply"


def unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def parse_windows(apply: str) -> list[dict] | None:
    text = apply.strip()
    if text == HOSTS:
        return [{
            "kind": "marker_block",
            "path": r"C:\Windows\System32\drivers\etc\hosts",
            "start": "# >>> SuperTweaker v3 START",
            "end": "# <<< SuperTweaker v3 END",
            "lines": [
                "0.0.0.0 vortex.data.microsoft.com",
                "0.0.0.0 settings-win.data.microsoft.com",
            ],
        }]
    match = REG_ADD.match(text)
    if match:
        return [{
            "kind": "registry",
            "path": match.group("path"),
            "name": match.group("name"),
            "type": match.group("type"),
            "value": unquote(match.group("value")),
        }]
    match = REG_ADD_VE.match(text)
    if match:
        return [{
            "kind": "registry",
            "path": match.group("path"),
            "name": "",
            "type": "REG_SZ",
            "value": match.group("value"),
        }]
    match = REG_DELETE.match(text)
    if match:
        return [{
            "kind": "registry_delete",
            "path": match.group("path"),
            "name": match.group("name"),
        }]
    match = SC_DISABLE.match(text) or SC_STOP_DISABLE.match(text)
    if match:
        return [{
            "kind": "service",
            "manager": "windows",
            "name": match.group("name"),
            "action": "disable",
        }]
    match = SCHTASKS.match(text)
    if match:
        return [{
            "kind": "scheduled_task",
            "name": match.group("name"),
            "enable": match.group("flag").lower() == "enable",
        }]
    return None


def parse_defaults_chain(apply: str) -> list[dict] | None:
    parts = [p.strip() for p in apply.split("&&")]
    ops: list[dict] = []
    pending_kill: list[str] = []
    for part in parts:
        if part.startswith("killall "):
            name = part.split(None, 1)[1].strip()
            if ops and ops[-1]["kind"] == "defaults":
                ops[-1].setdefault("killall", []).append(name)
            else:
                pending_kill.append(name)
            continue
        match = DEFAULTS_WRITE.match(part)
        if not match:
            return None
        ops.append({
            "kind": "defaults",
            "domain": match.group("domain"),
            "key": unquote(match.group("key")),
            "type": match.group("type"),
            "value": unquote(match.group("value")),
            "killall": [],
        })
    if pending_kill and ops:
        ops[-1].setdefault("killall", []).extend(pending_kill)
    return ops or None


def parse_macos(apply: str) -> list[dict] | None:
    text = apply.strip()
    if text == HOSTS:
        return [{
            "kind": "marker_block",
            "path": "/etc/hosts",
            "start": "# >>> SuperTweaker v3 START",
            "end": "# <<< SuperTweaker v3 END",
            "lines": [
                "0.0.0.0 vortex.data.microsoft.com",
                "0.0.0.0 settings-win.data.microsoft.com",
            ],
        }]
    if text.startswith("defaults write ") and "\n" not in text:
        return parse_defaults_chain(text)
    if text.startswith("sysctl -w ") and "&&" not in text:
        key, _, value = text[len("sysctl -w "):].partition("=")
        if key and value:
            return [{"kind": "sysctl", "key": key.strip(), "value": unquote(value.strip())}]
    return None


def parse_linux(apply: str) -> list[dict] | None:
    text = apply.strip()
    if text == HOSTS:
        return [{
            "kind": "marker_block",
            "path": "/etc/hosts",
            "start": "# >>> SuperTweaker v3 START",
            "end": "# <<< SuperTweaker v3 END",
            "lines": [
                "0.0.0.0 vortex.data.microsoft.com",
                "0.0.0.0 settings-win.data.microsoft.com",
            ],
        }]
    match = GSETTINGS_SET.match(text)
    if match and "&&" not in text:
        return [{
            "kind": "gsettings",
            "schema": match.group("schema"),
            "key": match.group("key"),
            "value": unquote(match.group("value")),
        }]
    match = SYSCTL_PRINTF_REDIR.match(text) or SYSCTL_PRINTF_TEE.match(text)
    if match:
        return [{
            "kind": "sysctl",
            "key": match.group("key"),
            "value": match.group("value"),
            "persist": match.group("file"),
        }]
    match = SYSTEMCTL.match(text)
    if match:
        action = "enable-now" if match.group("verb") == "enable" else "disable-now"
        return [{
            "kind": "service",
            "manager": "systemd",
            "name": match.group("name"),
            "action": action,
        }]
    if text.startswith("sysctl -w ") and "&&" not in text:
        key, _, value = text[len("sysctl -w "):].partition("=")
        if key and value:
            return [{"kind": "sysctl", "key": key.strip(), "value": unquote(value.strip())}]
    return None


PARSERS = {
    "windows": parse_windows,
    "macos": parse_macos,
    "linux": parse_linux,
}


def migrate_file(os_name: str) -> tuple[int, int]:
    path = CATALOG / f"{os_name}.json"
    items = json.loads(path.read_text(encoding="utf-8"))
    declarative = 0
    raw = 0
    parser = PARSERS[os_name]
    for item in items:
        ops = parser(item.get("apply") or "")
        if ops:
            item["ops"] = ops
            item["raw_fallback"] = False
            declarative += 1
        else:
            item["ops"] = [{
                "kind": "command",
                "apply": item.get("apply") or "",
                "undo": item.get("undo") or "",
                "check": item.get("check") or "",
                "raw": True,
            }]
            item["raw_fallback"] = True
            raw += 1
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return declarative, raw


def main() -> None:
    for os_name in ("windows", "macos", "linux"):
        declarative, raw = migrate_file(os_name)
        print(f"{os_name}: declarative={declarative} raw_fallback={raw} total={declarative + raw}")


if __name__ == "__main__":
    main()
