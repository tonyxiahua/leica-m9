#!/usr/bin/env python3
"""
The other Kodak film looks for the Pro Max v1.3 colour stage, derived on this computer the same way as the Vision3 and
Fujifilm looks (scripts/m9_vision3.py and m9_fuji.py, which this file only imports): each look is two 3x3 matrices, one
tone table and one 9 x 13 x 13 correction table.

Source: spektrafilm profiles (CC BY-SA 4.0, Andrea Volpato). Each profile holds the curves of Kodak's own data sheet for
that stock (spectral sensitivity, characteristic curves, spectral dye density), digitised by that project; nothing here
was read from kodak.com again. Still negatives are printed on the profile's own paper (Kodak Portra Endura), the cine
negative on Kodak 2383, slides are viewed directly. The looks are stored as the data sheets give them (no shadow lift).

  python3 scripts/m9_kodak.py derive [NAME ...]    -> film_looks/kodak.json (all stocks, or only the named ones added)
  python3 scripts/m9_kodak.py table                -> the figures of every look in kodak.json, vision3.json, fuji.json
  python3 scripts/m9_kodak.py check                -> every look through the gate's rules for a film look
  python3 scripts/m9_kodak.py sheet OUT.jpg IMG    -> one camera JPG through every look of kodak.json

Nothing here touches a firmware package. The firmware has five look positions and all five are in use (XLAB 20).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))

import m9_film_looks as fl  # noqa: E402
import m9_fuji as fj  # noqa: E402
import m9_vision3 as v3  # noqa: E402

STOCKS = [("EKTAR", "kodak_ektar_100"), ("GOLD200", "kodak_gold_200"), ("ULTRAMAX", "kodak_ultramax_400"),
          ("PORTRA160", "kodak_portra_160"), ("PORTRA400", "kodak_portra_400"), ("PORTRA800", "kodak_portra_800"),
          ("PORTRA800P1", "kodak_portra_800_push1"), ("PORTRA800P2", "kodak_portra_800_push2"),
          ("VERITA", "kodak_verita_200d"), ("E100", "kodak_ektachrome_100"), ("K64", "kodak_kodachrome_64")]
OUT = LAB / "film_looks" / "kodak.json"
SOURCE = ("spektrafilm profiles (CC BY-SA 4.0, Andrea Volpato), digitised from Kodak data sheets; still negatives printed "
          "on Kodak Portra Endura, the cine negative on Kodak 2383, slides viewed directly")


def derive_one(name, stock, std, std_curve, xg):
    chain = fl.Chain(stock)
    lin, curve, _cal, spread = fl.tone_curve(chain, xg)
    fit = fl.fit_look(chain, lin, xg, std)
    pair = fl.quantise(fit["composed"], std)
    rows, held = v3.samples(chain, xg, std, v3.GAINS), v3.samples(chain, xg, std, v3.GAINS_TEST)
    grid = v3.fit_grid(rows, pair, curve)
    e = {"matrices_and_curve": round(v3.error(rows, pair, curve), 2), "with_table": round(v3.error(rows, pair, curve, grid), 2),
         "held_out_matrices_and_curve": round(v3.error(held, pair, curve), 2), "held_out_with_table": round(v3.error(held, pair, curve, grid), 2)}
    ext = [[min(d[c] for d in grid), max(d[c] for d in grid)] for c in range(3)]
    m = fj.measures(pair, curve, grid, std, std_curve)
    info = chain.film.info
    print(f"{name:<12} {info['name']:<26} {info['type']:<8} rms8 {e}  grey spread {spread}", flush=True)
    return {"name": name, "film": info["name"], "type": info["type"], "print": None if chain.film.positive else chain.paper.info["name"],
            "light": info["reference_illuminant"], "m": pair, "t": curve, "fix": v3.pack(grid).hex(), "rms8": e, "table_range": ext, "measures": m}


def derive(only):
    _g, _pol, _st, std, std_curve = v3.stock_side()
    xg = fl.anchor(std_curve)
    res = {"source": SOURCE, "license": "CC BY-SA 4.0", "grid": [v3.NY, v3.NC, v3.NC], "looks": []}
    if only and OUT.exists():
        res = json.load(open(OUT, encoding="utf-8"))
    for name, stock in STOCKS:
        if only and name not in only:
            continue
        look = derive_one(name, stock, std, std_curve, xg)
        res["looks"] = [l for l in res["looks"] if l["name"] != name] + [look]
        res["looks"].sort(key=lambda l: [n for n, _s in STOCKS].index(l["name"]))
        json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print("wrote", OUT)


def all_looks():
    out = []
    for f in ("vision3.json", "fuji.json", "kodak.json"):
        p = LAB / "film_looks" / f
        if p.exists():
            out += [(f, l) for l in json.load(open(p, encoding="utf-8"))["looks"]]
    return out


def table():
    _g, _pol, _st, std, std_curve = v3.stock_side()
    print(f"{'look':<12} {'film':<26} rms8  grey 24/64/118/180/230 -> Y            sat: red orange yellow green foliage cyan sky blue magenta skin")
    for f, l in all_looks():
        m = l.get("measures")
        if m is None:                          # vision3.json has none: measure here
            m = fj.measures([l["m"][0], l["m"][1]], l["t"], v3.unpack(bytes.fromhex(l["fix"])), std, std_curve)
            m = json.loads(json.dumps(m))
        g = " ".join(f"{m['grey'][str(k)]['Y']:5.1f}" for k in (24, 64, 118, 180, 230))
        s = " ".join(f"{m['colour'][k]['sat']:5.2f}" for k in ("red", "orange", "yellow", "green", "foliage", "cyan", "sky", "blue", "magenta", "skin"))
        cast = f"shadow Cb/Cr {m['grey']['24']['Cb']:+.0f}/{m['grey']['24']['Cr']:+.0f}  light Cb/Cr {m['grey']['180']['Cb']:+.0f}/{m['grey']['180']['Cr']:+.0f}"
        print(f"{l['name']:<12} {l['film']:<26} {l['rms8']['with_table']:4.2f}  {g}   {s}   {cast}")


def check():
    """the gate's rules for a film look (scripts/m9_v20_looks.check_luts), with each look written into all four positions"""
    import m9_v20_looks as lk
    base = lk.base_luts()
    bad = 0
    for f, l in all_looks():
        fix = bytes.fromhex(l["fix"])
        look = {k: {"name": l["name"], "m": l["m"], "t": l["t"], "fix": fix} for k in lk.LOOKS}
        try:
            errs = lk.check_luts(lk.apply(base, look), base)
        except AssertionError as e:
            errs = [f"apply: {e}"]
        bad += bool(errs)
        print(f"{l['name']:<12} {'ok' if not errs else errs}")
    return bad


def sheet(out, image, cols=4):
    from PIL import Image, ImageDraw, ImageFont
    import m9_vision3_samples as sm
    render = sm.renderer()
    im = Image.open(image).convert("RGB")
    im.thumbnail((520, 520))
    w, h = im.size
    res = json.load(open(OUT, encoding="utf-8"))
    tiles = [("Standard", im)]
    for l in res["looks"]:
        tiles.append((l["film"], render(im, ([l["m"][0], l["m"][1]], l["t"], v3.unpack(bytes.fromhex(l["fix"]))))))
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 15)
    except OSError:
        font = None
    sh = Image.new("RGB", (w * cols, (h + 24) * ((len(tiles) + cols - 1) // cols)), (18, 18, 18))
    d = ImageDraw.Draw(sh)
    for n, (label, tile) in enumerate(tiles):
        x0, y0 = n % cols * w, n // cols * (h + 24)
        sh.paste(tile, (x0, y0 + 24))
        d.text((x0 + 6, y0 + 4), label, fill=(230, 230, 230), font=font)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sh.save(out, quality=90)
    print("wrote", out)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["derive"]:
        derive(a[1:])
    elif a == ["table"]:
        table()
    elif a == ["check"]:
        sys.exit(1 if check() else 0)
    elif a[:1] == ["sheet"] and len(a) == 3:
        sheet(a[1], a[2])
    else:
        sys.exit(__doc__)
