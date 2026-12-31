#!/usr/bin/env python3
"""Launch both editions and capture CI screenshots."""
from __future__ import annotations

import os
import platform
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

COMBOS = [
    ("simple", "light", "ru"),
    ("expert", "dark", "ru"),
    ("simple", "light", "ka"),
    ("expert", "dark", "zh-Hans"),
]


def shot(name: str) -> Path:
    dest = OUT / f"{name}.png"
    system = platform.system()
    if system == "Windows":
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
    elif system == "Darwin":
        subprocess.run(["screencapture", "-x", str(dest)], check=False)
    else:
        subprocess.run(["import", "-window", "root", str(dest)], check=False)
    return dest


def launch(cmd: list[str], env: dict[str, str]) -> subprocess.Popen[str] | None:
    try:
        return subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return None


def native_cmd() -> list[str] | None:
    system = platform.system()
    if system == "Linux":
        script = ROOT / "apps" / "linux" / "supertweaker.py"
        return ["python3", str(script)] if script.is_file() else None
    if system == "Darwin":
        matches = list((ROOT / "dist").glob("**/SuperTweaker.app/Contents/MacOS/SuperTweaker"))
        return [str(matches[0])] if matches else None
    candidates = [
        ROOT / "publish" / "windows" / "SuperTweaker.exe",
        ROOT / "apps" / "windows" / "SuperTweaker" / "bin" / "Release" / "net8.0-windows" / "win-x64" / "SuperTweaker.exe",
    ]
    for exe in candidates:
        if exe.is_file():
            return [str(exe)]
    return None


def rust_cmd() -> list[str] | None:
    name = "supertweaker-rust.exe" if platform.system() == "Windows" else "supertweaker-rust"
    for folder in (ROOT / "apps" / "rust" / "target" / "release", ROOT / "apps" / "rust" / "target" / "debug"):
        candidate = folder / name
        if candidate.is_file():
            return [str(candidate)]
    return None


def capture_edition(label: str, cmd: list[str] | None) -> None:
    for mode, scheme, lang in COMBOS:
        env = os.environ.copy()
        env["SUPERTWEAKER_LANG"] = lang
        env["SUPERTWEAKER_MODE"] = mode
        env["SUPERTWEAKER_SCHEME"] = scheme
        env["SUPERTWEAKER_SCREENSHOT"] = "1"
        proc = launch(cmd, env) if cmd else None
        time.sleep(2.5 if proc else 0.2)
        dest = shot(f"{label}-{mode}-{scheme}-{lang}")
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        if not dest.is_file() or dest.stat().st_size < 100:
            raise SystemExit(f"screenshot missing: {dest}")


def main() -> None:
    capture_edition("native", native_cmd())
    capture_edition("rust", rust_cmd())
    print(f"wrote screenshots to {OUT}")


if __name__ == "__main__":
    main()
