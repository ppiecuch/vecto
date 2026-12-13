#!/usr/bin/env python3
"""Regenerate packaging/macos/Vecto.icns from the brand icon (macOS only).

Each iconset slot is resampled from assets/app/brand/vecto-icon.png and centered
on a transparent canvas at Apple's macOS icon grid (824 of 1024 px of artwork),
using only the system sips and iconutil tools.

  python3 tools/make_macos_icon.py [--source PNG] [--output ICNS]
"""
import argparse
from pathlib import Path
import platform
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ARTWORK = 824 / 1024
SLOTS = [(16, 1), (16, 2), (32, 1), (32, 2), (128, 1), (128, 2), (256, 1), (256, 2),
         (512, 1), (512, 2)]


def sips(*arguments):
    subprocess.run(["sips", *map(str, arguments)], check=True, stdout=subprocess.DEVNULL)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, default=ROOT / "assets/app/brand/vecto-icon.png")
    parser.add_argument("--output", type=Path, default=ROOT / "packaging/macos/Vecto.icns")
    args = parser.parse_args()
    if platform.system() != "Darwin":
        raise SystemExit("make_macos_icon.py needs macOS sips and iconutil")
    with tempfile.TemporaryDirectory() as temporary:
        iconset = Path(temporary, "Vecto.iconset")
        iconset.mkdir()
        for points, scale in SLOTS:
            pixels = points * scale
            name = f"icon_{points}x{points}{'@2x' if scale == 2 else ''}.png"
            artwork = max(1, round(pixels * ARTWORK))
            slot = iconset / name
            sips("-s", "format", "png", "-z", artwork, artwork, args.source, "--out", slot)
            sips("--padToHeightWidth", pixels, pixels, slot, "--out", slot)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["iconutil", "--convert", "icns", "--output", str(args.output),
                        str(iconset)], check=True)
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
