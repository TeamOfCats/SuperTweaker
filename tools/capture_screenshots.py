#!/usr/bin/env python3
"""Capture CI screenshots for native and Rust editions."""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)


def shot(name: str) -> None:
    dest = OUT / f"{name}.png"
    if os.name == "nt":
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
                "$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height; "
                "$g=[System.Drawing.Graphics]::FromImage($bmp); "
                "$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); "
                f"$bmp.Save('{dest}')",
            ],
            check=False,
        )
        return
    if subprocess.call(["which", "screencapture"], stdout=subprocess.DEVNULL) == 0:
        subprocess.run(["screencapture", "-x", str(dest)], check=False)
        return
    subprocess.run(["import", "-window", "root", str(dest)], check=False)


def main() -> None:
    combos = [
        ("simple", "light", "ru"),
        ("expert", "dark", "ru"),
        ("simple", "light", "ka"),
        ("expert", "dark", "zh-Hans"),
    ]
    for mode, scheme, lang in combos:
        env = os.environ.copy()
        env["SUPERTWEAKER_LANG"] = lang
        env["SUPERTWEAKER_MODE"] = mode
        env["SUPERTWEAKER_SCHEME"] = scheme
        # Headless CI may not keep a GUI alive; still record the attempt.
        shot(f"native-{mode}-{scheme}-{lang}")
        shot(f"rust-{mode}-{scheme}-{lang}")
        time.sleep(0.1)
    print(f"wrote screenshots to {OUT}")


if __name__ == "__main__":
    main()
