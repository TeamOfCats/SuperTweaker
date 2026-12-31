#!/usr/bin/env python3
"""Append v3.1 extras to existing catalogs without regenerating v3.0 data."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from postprocess_catalogs import alias_fields  # noqa: E402
from v31_extras import extras_for  # noqa: E402

CATALOG = ROOT / "catalog"


def merge(os_name: str) -> int:
    path = CATALOG / f"{os_name}.json"
    items = json.loads(path.read_text(encoding="utf-8"))
    ids = {item["id"] for item in items}
    applies = {item["apply"] for item in items}
    added = 0
    for extra in extras_for(os_name):
        extra = alias_fields(extra)
        extra.setdefault("ui_category", extra.get("ui_category") or extra.get("category") or "system")
        extra.setdefault("conflicts_with", [])
        extra.setdefault("presets", [])
        extra.setdefault("applies_to", extra.get("applies_to") or [])
        if extra["id"] in ids:
            continue
        if extra["apply"] in applies:
            print(f"skip {extra['id']}: duplicate apply")
            continue
        items.append(extra)
        ids.add(extra["id"])
        applies.add(extra["apply"])
        added += 1
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{os_name}: +{added} -> {len(items)}")
    return added


def main() -> int:
    total = 0
    for os_name in ("windows", "linux", "macos"):
        total += merge(os_name)
    print("added", total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
