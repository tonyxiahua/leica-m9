#!/usr/bin/env python3
"""Make the lettering of XLAB 20's film emblems: l10n/v20_pieces.json (name -> width, height, coverage 0..16).

Each piece becomes one character of FONT1 (m9_v20_font.py) and is drawn in one colour by m9_v20's `emblem`.
  * brand words and the small word at the bottom: a 5 x 7 dot alphabet of this project, one pixel a dot;
  * the stock's name: Arial Black from this Mac (rendered here once; the build reads the JSON, not the font);
  * a bar code and a patch of grain: drawn here from a fixed seed.

    python3 scripts/m9_v20_pieces.py [--preview OUT.png]
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "l10n" / "v20_pieces.json"
HEAVY = "/System/Library/Fonts/Supplemental/Arial Black.ttf"
NAME_W, NAME_H = 78, 17                                   # the room a name has

DOT = {
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110", "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111", "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01110", "I": "111 010 010 010 010 010 111",
    "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001", "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001", "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110", "P": "11110 10001 10001 11110 10000 10000 10000",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110", "W": "10001 10001 10001 10101 10101 11011 10001",
    "X": "10001 10001 01010 00100 01010 10001 10001", "Y": "10001 10001 01010 00100 00100 00100 00100",
    "0": "01110 10001 10011 10101 11001 10001 01110", "2": "01110 10001 00001 00010 00100 01000 11111",
    "4": "00010 00110 01010 10010 11111 00010 00010",
    "1": "010 110 010 010 010 010 111", "6": "01110 10000 10000 11110 10001 10001 01110",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00001 01110",
    "H": "10001 10001 10001 11111 10001 10001 10001", "V": "10001 10001 10001 10001 10001 01010 00100",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "Z": "11111 00001 00010 00100 01000 10000 11111",
    "7": "11111 00001 00010 00100 00100 00100 00100", "+": "000 000 010 111 010 000 000", "-": "000 000 000 111 000 000 000",
    "3": "11110 00001 00001 01110 00001 00001 11110", "5": "11111 10000 11110 00001 00001 10001 01110", " ": "00 00 00 00 00 00 00",
}
# name -> ("dot", text) | ("heavy", text) | ("bar", width) | ("grain", width)
PIECES = {
    "kodok": ("dot", "KODOK"), "cine": ("dot", "CINE"), "cinestell": ("dot", "CINESTELL"), "xlab": ("dot", "XLAB"), "film": ("dot", "FILM"),
    "n5207": ("heavy", "5207"), "n800t": ("heavy", "800T"), "nhp5": ("heavy", "HP5"), "nsepia": ("heavy", "SEPIA"),
    "ngrain": ("heavy", "GRAIN"), "ndate": ("heavy", "DATE"),
    "s250d": ("dot", "250D"), "stung": ("dot", "3200K"), "s400": ("dot", "400"), "swarm": ("dot", "WARM"),
    "siso": ("dot", "ISO"), "sday": ("dot", "PRINT"),
    "bar": ("bar", 28), "dots": ("grain", 28),
    "n5219": ("heavy", "5219"), "s500t": ("dot", "500T"),
    "fujifolm": ("dot", "FUJIFOLM"), "pro": ("dot", "PRO"),
    "n400h": ("heavy", "400H"), "nxtra": ("heavy", "X-TRA"),
    "ilfort": ("dot", "ILFORT"), "plus": ("dot", "PLUS"),
}
sys.path.insert(0, str(ROOT / "scripts"))
import m9_v20_edition as _ed  # noqa: E402
if _ed.ED:                                                # an edition (m9_v20_edition.py): its own lettering and file
    OUT = _ed.data_file("pieces")
    PIECES = {k: v for k, v in PIECES.items() if k not in _ed.ED.get("drop", [])}
    PIECES.update({k: tuple(v) for k, v in _ed.ED.get("pieces", {}).items()})


def dot_word(text: str):
    rows, w = [[] for _ in range(7)], 0
    for i, ch in enumerate(text):
        g = DOT[ch].split()
        for r in range(7):
            rows[r] += ([0] if i else []) + [16 * int(c) for c in g[r]]
    return len(rows[0]), 7, bytes(v for r in rows for v in r)


def heavy_word(text: str):
    for px in range(20, 8, -1):
        f = ImageFont.truetype(HEAVY, px * 4)
        im = Image.new("L", (NAME_W * 4 * 2, NAME_H * 4 * 3), 0)
        ImageDraw.Draw(im).text((8, 8), text, font=f, fill=255)
        x0, y0, x1, y1 = im.getbbox()
        x0 -= x0 % 4; y0 -= y0 % 4
        w, h = -(-(x1 - x0) // 4), -(-(y1 - y0) // 4)
        if w <= NAME_W and h <= NAME_H:
            small = im.crop((x0, y0, x0 + w * 4, y0 + h * 4)).resize((w, h), Image.BOX)
            return w, h, bytes((v * 16 + 127) // 255 for v in small.tobytes())
    raise SystemExit(f"{text!r} does not fit")


def bar(w: int):
    rnd, cols, x = random.Random(20), [0] * w, 0
    while x < w:
        n = rnd.choice([1, 1, 2, 3])
        for i in range(x, min(x + n, w)):
            cols[i] = 16
        x += n + rnd.choice([1, 1, 2])
    cols[0] = cols[w - 1] = 16
    return w, 7, bytes(cols) * 7


def grain(w: int):
    rnd = random.Random(7)
    return w, 7, bytes(rnd.choice([0, 0, 0, 16, 10, 5]) for _ in range(w * 7))


def make() -> dict:
    out = {}
    for name, (kind, arg) in PIECES.items():
        w, h, data = {"dot": dot_word, "heavy": heavy_word, "bar": bar, "grain": grain}[kind](arg)
        assert len(data) == w * h and max(data) <= 16 and w < 256 and h < 256
        out[name] = {"w": w, "h": h, "data": data.hex()}
    return out


def load() -> dict:
    if _ed.ED and _ed.ED.get("pick"):                     # a pick has no file: its pieces are in the files of XLAB 20 and its editions
        pool = {}
        for f in sorted(OUT.parent.glob("v20_pieces*.json")):
            for k, v in json.load(open(f)).items():
                assert pool.setdefault(k, v) == v, f"{f.name}: another picture of {k}"
        return {k: (pool[k]["w"], pool[k]["h"], bytes.fromhex(pool[k]["data"])) for k in PIECES}
    return {k: (v["w"], v["h"], bytes.fromhex(v["data"])) for k, v in json.load(open(OUT)).items()}


def preview(path: str) -> None:
    """The emblems as m9_v20 draws them (pieces at the top-left of their place), four times enlarged."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import m9_v20 as v
    pieces = load()
    rgb = lambda c: (c >> 8 & 255, c >> 16 & 255, c >> 24 & 255)
    sheet = Image.new("RGB", (3 * (v.EW + 8) + 8, -(-len(v.EMBLEMS) // 3) * (v.EH + 8) + 8), (0, 0, 0))
    for i, (name, (face, band, plist)) in enumerate(v.EMBLEMS.items()):
        im = Image.new("RGB", (v.EW, v.EH), rgb(face))
        ImageDraw.Draw(im).rectangle((0, v.BAND_Y, v.EW - 1, v.BAND_Y + v.BAND_H - 1), fill=rgb(band))
        for piece, dx, dy, colour in v.place(plist, {k: (None, p[0], p[1]) for k, p in pieces.items()}):
            w, h, data = pieces[piece]
            for y in range(h):
                for x in range(w):
                    a = data[y * w + x]
                    if a and 0 <= dx + x < v.EW and 0 <= dy + y < v.EH:
                        d = im.getpixel((dx + x, dy + y))
                        im.putpixel((dx + x, dy + y), tuple(d[k] + ((rgb(colour)[k] - d[k]) * a >> 4) for k in range(3)))
        sheet.paste(im, (8 + (i % 3) * (v.EW + 8), 8 + (i // 3) * (v.EH + 8)))
    sheet.resize((sheet.width * 4, sheet.height * 4), Image.NEAREST).save(path)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--preview":
        preview(sys.argv[2])
    else:
        assert not (_ed.ED and _ed.ED.get("pick")), "a pick has no file of pieces"
        OUT.write_text(json.dumps(make(), indent=1) + "\n")
        p = load()
        print(len(p), "pieces,", sum(4 + w * h for w, h, _d in p.values()), "bytes in the font:", {k: (w, h) for k, (w, h, _d) in p.items()})
