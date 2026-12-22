#!/usr/bin/env python3
"""The wall of screens beside "how it is made" on the support page.

Two strips. Each strip is one screen of XLAB 19 in the nine interface languages, top to bottom,
as the emulator showed it (emu_lab/shots/v19, taken when the version was checked): the first page
of MENU and the INFO page. A screen is 320 x 240, with a clear gap between two of them; the
strips start with different languages, so one row of the wall is never one language.

    python3 scripts/m9_web_wall.py [--out output/web_support/media]

The file names carry a version (m9-wall-2-a.png): the site's cache keeps a file under its name.
"""
import argparse
from pathlib import Path

from PIL import Image

LAB = Path(__file__).resolve().parent.parent
SHOTS = LAB / "emu_lab/shots/v19"
VERSION = 2
LANGS = ["en", "de", "fr", "it", "es", "jp", "zh", "zh_s", "ru"]
# strip -> (screen, how many languages further down the list it starts)
STRIPS = {"a": ("p1", 0), "b": ("r_info", 4)}
CELL, GAP = (320, 240), 8


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(LAB / "output/web_support/media"))
    out = Path(parser.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    for strip, (screen, start) in STRIPS.items():
        tall = len(LANGS) * CELL[1] + (len(LANGS) - 1) * GAP
        sheet = Image.new("RGBA", (CELL[0], tall), (0, 0, 0, 0))
        for row in range(len(LANGS)):
            lang = LANGS[(row + start) % len(LANGS)]
            picture = Image.open(SHOTS / f"{lang}_{screen}.png").convert("RGB")
            assert picture.size == (640, 480) and picture.getbbox(), (lang, screen, picture.size)
            sheet.paste(picture.resize(CELL, Image.NEAREST), (0, row * (CELL[1] + GAP)))
        target = out / f"m9-wall-{VERSION}-{strip}.png"
        sheet.save(target, optimize=True)
        print(target.name, sheet.size, target.stat().st_size)


if __name__ == "__main__":
    raise SystemExit(main())
