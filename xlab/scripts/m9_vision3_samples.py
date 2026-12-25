#!/usr/bin/env python3
"""
Sample pictures of the film looks, made on this computer from a camera JPG (standard saturation and contrast, sRGB):
the JPG is taken back to the camera's colour stage and put through each look's matrices, tone table and correction
table (scripts/m9_vision3.py). They show what the look data do; they are not pictures out of a camera.

  python3 scripts/m9_vision3_samples.py IMG...            -> film_looks/vision3_preview/samples/<name>-<look>.jpg and a sheet
  python3 scripts/m9_vision3_samples.py --web DIR N IMG   -> DIR/m9-shot-N-film-off.jpg, m9-shot-N-film-5203.jpg ... (support page)
  python3 scripts/m9_vision3_samples.py --looks film_looks/fuji.json IMG...   the same for another set of looks (scripts/m9_fuji.py)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))

import m9_film_looks as fl  # noqa: E402
import m9_vision3 as v3  # noqa: E402

OUT = LAB / "film_looks" / "vision3_preview" / "samples"
LABELS = {"off": "原厂标准", "5203": "5203 · Vision3 50D", "5207": "5207 · Vision3 250D", "5213": "5213 · Vision3 200T", "5219": "5219 · Vision3 500T"}
NOTE = "电脑按数据表换算的模拟样片 · 数据来自 spektrafilm（CC BY-SA 4.0）"
FONTS = ["/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/STHeiti Medium.ttc"]


def looks(path=None):
    res = json.load(open(path or LAB / "film_looks" / "vision3.json", encoding="utf-8"))
    for l in res["looks"]:
        LABELS.setdefault(l["name"], l["film"])
    return [(l["name"], ([l["m"][0], l["m"][1]], l["t"], v3.unpack(bytes.fromhex(l["fix"])))) for l in res["looks"]]


def renderer():
    """-> f(image, look) -> image; every colour of the picture is worked out exactly once"""
    from PIL import Image
    _g, _pol, _st, std, std_curve = v3.stock_side()
    inv, last = [None] * 256, 0
    for v in range(256):
        xs = [x for x in range(2048) if std_curve[x] == v]
        inv[v] = sum(xs) / len(xs) if xs else last
        last = inv[v]
    i1 = fl.mat_inv([[v / 8192 for v in r] for r in std[0]])
    i2 = fl.mat_inv([[v / 8192 for v in r] for r in std[1]])

    def render(im, look):
        pair, curve, grid = look
        cache, out = {}, []
        for px in im.getdata():
            v = cache.get(px)
            if v is None:
                x = (inv[px[0]], inv[px[1]], inv[px[2]])
                cam = fl.mat_vec(i1, x)
                if cam[1] > cam[0]:
                    cam = fl.mat_vec(i2, x)
                y = v3.ycc(v3.camera8(pair, curve, cam))
                d = v3.lookup(grid, *y)
                v = cache[px] = tuple(min(255, max(0, round(c))) for c in v3.rgb_of(*[min(255.0, max(0.0, a + b)) for a, b in zip(y, d)]))
            out.append(v)
        tile = Image.new("RGB", im.size)
        tile.putdata(out)
        return tile
    return render


def main():
    from PIL import Image, ImageDraw, ImageFont
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--web", nargs=2, metavar=("DIR", "N"))
    ap.add_argument("--looks", help="look data file; default film_looks/vision3.json")
    ap.add_argument("--only", help="comma-separated look names")
    ap.add_argument("images", nargs="+")
    a = ap.parse_args()
    render, all_looks = renderer(), looks(a.looks)
    if a.only:
        all_looks = [l for l in all_looks if l[0] in a.only.split(",")]
    tag = f"-{Path(a.looks).stem}" if a.looks else ""
    font = next((ImageFont.truetype(f, 22) for f in FONTS if Path(f).exists()), None)
    for p in a.images:
        im = Image.open(p).convert("RGB")
        tiles = [("off", im)] + [(name, render(im, look)) for name, look in all_looks]
        if a.web:
            d, n = Path(a.web[0]), a.web[1]
            for name, tile in tiles:
                dst = d / f"m9-shot-{n}-film-{name.lower()}.jpg"
                tile.save(dst, quality=92, subsampling=0)
                print("wrote", dst, tile.size)
            continue
        OUT.mkdir(parents=True, exist_ok=True)
        w, h = im.size
        rows_n = -(-len(tiles) // 3)
        sheet = Image.new("RGB", (w * 3 + 16 * 4, (h + 44) * rows_n + 16 * (rows_n + 1) + 44), (9, 11, 12))
        draw = ImageDraw.Draw(sheet)
        for i, (name, tile) in enumerate(tiles):
            tile.save(OUT / f"{Path(p).stem}{tag}-{name}.jpg", quality=92, subsampling=0)
            x0, y0 = 16 + i % 3 * (w + 16), 16 + i // 3 * (h + 44 + 16)
            draw.text((x0, y0 + 6), LABELS[name], fill=(244, 244, 244), font=font)
            sheet.paste(tile, (x0, y0 + 44))
        draw.text((16, sheet.size[1] - 44), NOTE, fill=(146, 152, 157), font=font)
        dst = OUT / f"{Path(p).stem}{tag}-sheet.jpg"
        sheet.save(dst, quality=90)
        print("wrote", dst, sheet.size)


if __name__ == "__main__":
    main()
