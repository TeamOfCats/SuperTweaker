#!/usr/bin/env python3
"""Rasterize the SuperTweaker SVG mark into PNG, ICO, and Linux desktop sizes."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "assets" / "icon" / "supertweaker.svg"
OUT = ROOT / "assets" / "icon"
SIZES = (16, 24, 32, 48, 64, 128, 256, 512, 1024)


def render_png(size: int, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    rsvg = shutil.which("rsvg-convert")
    if rsvg:
        subprocess.check_call([rsvg, "-w", str(size), "-h", str(size), "-o", str(dest), str(SVG)])
        return
    magick = shutil.which("magick") or shutil.which("convert")
    if magick:
        subprocess.check_call([magick, "-background", "none", str(SVG), "-resize", f"{size}x{size}", str(dest)])
        return
    raise SystemExit("Need rsvg-convert or ImageMagick to rasterize the icon")


def write_ico(png_paths: list[Path], dest: Path) -> None:
    magick = shutil.which("magick") or shutil.which("convert")
    if not magick:
        raise SystemExit("Need ImageMagick to write .ico")
    subprocess.check_call([magick, *[str(p) for p in png_paths], str(dest)])


def main() -> int:
    if not SVG.is_file():
        print(f"missing {SVG}", file=sys.stderr)
        return 1
    pngs: dict[int, Path] = {}
    for size in SIZES:
        dest = OUT / f"supertweaker-{size}.png"
        render_png(size, dest)
        pngs[size] = dest
        print(dest)
    write_ico([pngs[s] for s in (16, 24, 32, 48, 64, 128, 256)], OUT / "supertweaker.ico")
    linux_icon = ROOT / "apps" / "linux" / "supertweaker.png"
    shutil.copy2(pngs[256], linux_icon)
    win_icon = ROOT / "apps" / "windows" / "SuperTweaker" / "supertweaker.ico"
    shutil.copy2(OUT / "supertweaker.ico", win_icon)
    mac_png = ROOT / "apps" / "macos" / "AppIcon-1024.png"
    shutil.copy2(pngs[1024], mac_png)
    print("wrote", OUT / "supertweaker.ico", linux_icon, win_icon, mac_png)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
