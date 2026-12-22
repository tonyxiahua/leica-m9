#!/usr/bin/env python3
"""The still of the camera on the support page: the 3D body's own opening picture.

The picture itself is made by the page's 3D view, so that it is exactly what the body shows when
it takes the still's place. With the site's development server running, open the page and run in
the browser's console

    blob = await window.__m9Stage.still(4800)

and save the PNG (4800 pixels wide, clear background). This script makes the two files the page
uses out of it: smaller, with the edges smoothed by the scaling, as WebP with its clear background.

    python3 scripts/m9_web_still.py still.png [--out output/web_support/media]

The file names carry a version (m9-open-1-2400.webp): the site's cache keeps a file under its name.
"""
import argparse
from pathlib import Path

from PIL import Image

LAB = Path(__file__).resolve().parent.parent
VERSION = 1
WIDTHS = (2400, 1400)
SHAPE = (1720, 1041)  # the still's frame in the page (m9Body.js, STILL.frame)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("picture")
    parser.add_argument("--out", default=str(LAB / "output/web_support/media"))
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    picture = Image.open(args.picture).convert("RGBA")
    assert abs(picture.width / picture.height - SHAPE[0] / SHAPE[1]) < .002, picture.size
    assert picture.getchannel("A").getextrema() == (0, 255), "the picture needs a clear background and a solid body"
    # scale with colour and clearness together, or the body's edge takes a dark rim
    ready = picture.convert("RGBa")
    for width in WIDTHS:
        small = ready.resize((width, round(width * picture.height / picture.width)), Image.LANCZOS).convert("RGBA")
        target = out / f"m9-open-{VERSION}-{width}.webp"
        small.save(target, "WEBP", quality=90, method=6)
        print(target.name, small.size, target.stat().st_size)


if __name__ == "__main__":
    raise SystemExit(main())
