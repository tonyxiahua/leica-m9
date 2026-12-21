#!/usr/bin/env python3
"""The 16 x 16 icons of XLAB 17: one for each MENU page and two for the INFO page (film, grain).

    python3 scripts/m9_icons.py            # writes l10n/xlab_icons.txt (name, width, height, hex)
    python3 scripts/m9_icons.py OUT.png    # also a preview, 8 x, on black

Drawn here with Pillow at 16 x and reduced to four grey levels, two bits a pixel, four pixels a byte from
the low bits up, rows from the top: the format scripts/m9_about.py uses for the XLAB FILM wordmark. The
main program draws them with its rectangle fill, one pixel at a time (scripts/m9_v17.py).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "l10n" / "xlab_icons.txt"
N, SS = 16, 16
NAMES = ["color", "quality", "film", "exposure", "shooting", "display", "camera", "service", "grain"]


def _canvas():
    from PIL import Image, ImageDraw
    im = Image.new("L", (N * SS, N * SS), 0)
    return im, ImageDraw.Draw(im)


def _s(*v):
    return [round(x * SS) for x in v]


def _line(d, pts, w, fill=255):
    p = [(x * SS, y * SS) for x, y in pts]
    d.line(p, fill=fill, width=round(w * SS), joint="curve")
    r = w * SS / 2
    for x, y in (p[0], p[-1]):
        d.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def _ring(d, cx, cy, r, w):
    d.ellipse(_s(cx - r, cy - r, cx + r, cy + r), fill=255)
    d.ellipse(_s(cx - r + w, cy - r + w, cx + r - w, cy + r - w), fill=0)


def _frame(d, x0, y0, x1, y1, r, w):
    d.rounded_rectangle(_s(x0, y0, x1, y1), round(r * SS), fill=255)
    d.rounded_rectangle(_s(x0 + w, y0 + w, x1 - w, y1 - w), round(max(r - w, 0.4) * SS), fill=0)


def color():
    """three discs"""
    im, d = _canvas()
    for cx, cy in ((8, 4.9), (4.5, 10.9), (11.5, 10.9)):
        d.ellipse(_s(cx - 3.5, cy - 3.5, cx + 3.5, cy + 3.5), fill=255)
    return im


def quality():
    """a picture: frame, hill, sun"""
    im, d = _canvas()
    _frame(d, 0.5, 2.5, 15.5, 13.5, 2, 1.4)
    d.polygon([tuple(_s(2.6, 11.6)), tuple(_s(6.4, 6.8)), tuple(_s(9, 9.8)), tuple(_s(10.6, 8.4)), tuple(_s(13.4, 11.6))], fill=255)
    d.ellipse(_s(10.2, 4.6, 12.6, 7.0), fill=255)
    return im


def film():
    """a strip of film: one frame between two rows of perforations"""
    im, d = _canvas()
    d.rounded_rectangle(_s(0.5, 1.5, 15.5, 14.5), round(1.2 * SS), fill=255)
    d.rectangle(_s(3, 5.4, 13, 10.6), fill=0)
    for x in (2.2, 5.6, 9, 12.4):
        for y in (2.9, 11.9):
            d.rectangle(_s(x, y, x + 1.4, y + 1.3), fill=0)
    return im


def exposure():
    """the plus / minus square of exposure compensation"""
    im, d = _canvas()
    _frame(d, 0.5, 0.5, 15.5, 15.5, 2.2, 1.4)
    _line(d, [(4.2, 11.8), (11.8, 4.2)], 1.1)
    _line(d, [(3.4, 5.2), (6.8, 5.2)], 1.2)
    _line(d, [(5.1, 3.5), (5.1, 6.9)], 1.2)
    _line(d, [(9.2, 10.9), (12.6, 10.9)], 1.2)
    return im


def shooting():
    """a shutter release: ring and button"""
    im, d = _canvas()
    _ring(d, 8, 8, 7.5, 1.5)
    d.ellipse(_s(4.2, 4.2, 11.8, 11.8), fill=255)
    return im


def display():
    """a memory card: cut corner, contacts"""
    im, d = _canvas()
    d.polygon([tuple(_s(2.5, 0.5)), tuple(_s(10, 0.5)), tuple(_s(13.5, 4)), tuple(_s(13.5, 15.5)), tuple(_s(2.5, 15.5))], fill=255)
    d.polygon([tuple(_s(3.9, 1.9)), tuple(_s(9.4, 1.9)), tuple(_s(12.1, 4.6)), tuple(_s(12.1, 14.1)), tuple(_s(3.9, 14.1))], fill=0)
    for x in (5.2, 7.3, 9.4):
        d.rectangle(_s(x, 3.4, x + 1.1, 6.6), fill=255)
    return im


def camera():
    """a camera body with its lens"""
    im, d = _canvas()
    d.rounded_rectangle(_s(0.5, 4, 15.5, 14), round(1.8 * SS), fill=255)
    d.rounded_rectangle(_s(2.4, 2.2, 6.4, 5), round(0.8 * SS), fill=255)
    d.ellipse(_s(5.6, 5.9, 11.8, 12.1), fill=0)
    d.ellipse(_s(7.2, 7.5, 10.2, 10.5), fill=255)
    d.rectangle(_s(12.2, 5.6, 13.9, 6.9), fill=0)
    return im


def service():
    """a gear"""
    im, d = _canvas()
    for k in range(8):
        a = k * math.pi / 4
        _line(d, [(8 + 4.6 * math.cos(a), 8 + 4.6 * math.sin(a)), (8 + 6.7 * math.cos(a), 8 + 6.7 * math.sin(a))], 2.3)
    d.ellipse(_s(2.8, 2.8, 13.2, 13.2), fill=255)
    d.ellipse(_s(5.6, 5.6, 10.4, 10.4), fill=0)
    return im


def grain():
    """film grain: scattered specks"""
    im, d = _canvas()
    for x, y, r in ((3, 3.2, 1.3), (9.2, 2.4, 1.0), (13.2, 5.4, 1.3), (6.2, 7.4, 1.5), (11, 9.6, 1.1), (2.6, 10.6, 1.1),
                    (6.6, 13, 1.3), (13, 13.2, 1.0), (9.6, 5.8, 0.8), (3.6, 6.8, 0.8), (9.6, 12.6, 0.8)):
        d.ellipse(_s(x - r, y - r, x + r, y + r), fill=255)
    return im


def render() -> dict[str, bytes]:
    from PIL import Image
    out = {}
    for name in NAMES:
        im = globals()[name]().resize((N, N), Image.LANCZOS)
        px = [min(3, max(0, round(v / 85))) for v in im.getdata()]
        data = bytearray()
        for i in range(0, N * N, 4):
            data.append(px[i] | px[i + 1] << 2 | px[i + 2] << 4 | px[i + 3] << 6)
        out[name] = bytes(data)
    return out


def load() -> dict[str, bytes]:
    """the icons as checked in (no Pillow needed)"""
    out = {}
    for line in OUT.read_text().splitlines():
        name, w, h, hx = line.split()
        assert (int(w), int(h)) == (N, N) and len(hx) == N * N // 4 * 2
        out[name] = bytes.fromhex(hx)
    assert list(out) == NAMES
    return out


def preview(icons: dict[str, bytes], path: str, scale: int = 8) -> None:
    from PIL import Image
    im = Image.new("L", (len(icons) * (N + 4) + 4, N + 8), 0)
    for k, data in enumerate(icons.values()):
        for i in range(N * N):
            v = data[i // 4] >> (i % 4 * 2) & 3
            im.putpixel((4 + k * (N + 4) + i % N, 4 + i // N), v * 85)
    big = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
    sheet = Image.new("L", (big.width, big.height + (N + 8) * 2), 0)
    sheet.paste(big, (0, 0))
    sheet.paste(im.resize((im.width * 2, im.height * 2), Image.NEAREST), (0, big.height))
    sheet.save(path)


if __name__ == "__main__":
    icons = render()
    OUT.write_text("".join(f"{k} {N} {N} {v.hex()}\n" for k, v in icons.items()))
    print(OUT, len(icons), "icons")
    if len(sys.argv) > 1:
        preview(icons, sys.argv[1])
