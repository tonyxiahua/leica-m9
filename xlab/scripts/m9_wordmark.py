#!/usr/bin/env python3
"""Draw the XLAB FILM wordmark for the firmware's about page (scripts/m9_about.py): Helvetica Neue Bold,
capitals, 0.3 em tracking, every letter's left edge on a pixel boundary, four grey levels.

    python3 scripts/m9_wordmark.py 12 OUT_PREFIX     # capital height in pixels -> OUT_PREFIX.txt, OUT_PREFIX.png

The .txt holds "W H HEX": H rows of W / 4 bytes, two bits a pixel, the leftmost pixel in the low bits
(0 = background .. 3 = full). l10n/xlab_film_wordmark.txt is the 12-pixel one the build uses; the build
does not need this script or the typeface (macOS's HelveticaNeue.ttc), only that file.
"""
import sys
from PIL import Image, ImageDraw, ImageFont

cap, out = int(sys.argv[1]), sys.argv[2]
SS = 16
TEXT = "XLAB FILM"
P = "/System/Library/Fonts/HelveticaNeue.ttc"
# font size at which the capital height is exactly cap * SS
lo_s, hi_s = 10.0, 2000.0
for _ in range(40):
    mid = (lo_s + hi_s) / 2
    f = ImageFont.truetype(P, mid, index=1)
    bb = f.getbbox("H")
    if bb[3] - bb[1] < cap * SS:
        lo_s = mid
    else:
        hi_s = mid
f = ImageFont.truetype(P, hi_s, index=1)
em = hi_s
track = 0.3 * em
im = Image.new("L", (int(em * 12), int(em * 2)), 0)
d = ImageDraw.Draw(im)
top = f.getbbox("H")[1]
x = float(SS * 4)
for ch in TEXT:
    if ch != " ":
        ink = f.getbbox(ch)[0]
        xs = round((x + ink) / SS) * SS - ink          # the letter's left edge on a pixel boundary
        d.text((xs, SS * 4 - top), ch, font=f, fill=255)
    x += f.getlength(ch) + track
box = im.getbbox()
im = im.crop((box[0], SS * 4, box[2], SS * 4 + cap * SS))
# pad to a multiple of SS and of 4 final pixels
w = -(-im.width // SS)
w4 = -(-w // 4) * 4
h = -(-im.height // SS)
big = Image.new("L", (w4 * SS, h * SS), 0)
big.paste(im, (0, 0))
small = big.resize((w4, h), Image.BOX)
q = small.point(lambda v: min(3, (v + 42) // 85))
rows = []
for y in range(h):
    row = bytearray()
    for x0 in range(0, w4, 4):
        b = 0
        for i in range(4):
            b |= q.getpixel((x0 + i, y)) << (2 * i)
        row.append(b)
    rows.append(bytes(row))
data = b"".join(rows)
open(out + ".txt", "w").write(f"{w4} {h} {data.hex()}\n")
# preview on the card colour
pal = [(0x1C, 0x1C, 0x1F)] + [tuple(round(c + (255 - c) * k / 3) for c in (0x1C, 0x1C, 0x1F)) for k in (1, 2, 3)]
pv = Image.new("RGB", (w4, h))
for y in range(h):
    for x in range(w4):
        pv.putpixel((x, y), pal[q.getpixel((x, y))])
pv.resize((w4 * 6, h * 6), Image.NEAREST).save(out + ".png")
print(w4, h, len(data), "bytes; non-zero pixels", sum(1 for v in q.getdata() if v))
