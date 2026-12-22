#!/usr/bin/env python3
"""Pictures for the support page's comparison of Leica's 1.216 with the XLAB version.

Each pair is the same question asked of both firmwares: the first page of MENU, the INFO page,
the white balance list of the SET menu, and where the firmware names itself. Both sides are
screens of the emulator, 320 x 240, doubled without smoothing.

    stock  emu_lab/shots/stock_compare/      Leica 1.216 (taken 2026-12-21 from the rolled-back flash)
    xlab   emu_lab/demo/xlab17/<lang>/NNN.png the frames of the support page's recording

    python3 scripts/m9_web_compare.py [--out output/web_support/media]

The file names carry a version (m9-compare-1-...): the site's cache keeps a file under its name.
"""
import argparse
from pathlib import Path

from PIL import Image

LAB = Path(__file__).resolve().parent.parent
STOCK = LAB / "emu_lab/shots/stock_compare"
XLAB = LAB / "emu_lab/demo/xlab17"
VERSION = 1

# pair -> (stock screen, frame of the XLAB 17 recording)
PAIRS = {
    "menu": ("{lang}_menu", 2),
    "info": ("{lang}_info", 29),
    "wb": ("{lang}_wb", 22),
    "about": ("{lang}_firmware", 42),
}


def screen(path):
    picture = Image.open(path).convert("RGB")
    if picture.size == (320, 240):
        picture = picture.resize((640, 480), Image.NEAREST)
    assert picture.size == (640, 480), (path, picture.size)
    return picture


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(LAB / "output/web_support/media"))
    out = Path(parser.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    for lang in ("zh", "en"):
        for pair, (stock, frame) in PAIRS.items():
            for side, source in (("stock", STOCK / f"{stock.format(lang=lang)}.png"), ("xlab", XLAB / lang / f"{frame:03d}.png")):
                picture = screen(source)
                assert picture.getbbox(), f"{source} is black"
                target = out / f"m9-compare-{VERSION}-{lang}-{pair}-{side}.png"
                # the screens use a few dozen colours: a palette keeps every pixel and a third of the bytes
                picture.quantize(colors=256, dither=Image.Dither.NONE).save(target, optimize=True)
                print(target.name, target.stat().st_size)


if __name__ == "__main__":
    raise SystemExit(main())
