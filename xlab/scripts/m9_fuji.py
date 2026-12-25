#!/usr/bin/env python3
"""
Fujifilm film looks for the Pro Max v1.3 colour stage, derived on this computer the same way as the Vision3 looks
(scripts/m9_vision3.py, which this file only imports): each look is two 3x3 matrices, one tone table and one
9 x 13 x 13 correction table. Source: spektrafilm profiles (CC BY-SA 4.0, Andrea Volpato), digitised from Fujifilm's
data sheets. Negatives are printed on the profile's own paper (Fujifilm Crystal Archive Type II); slides are viewed directly.

  python3 scripts/m9_fuji.py derive      -> film_looks/fuji.json

Nothing here touches a firmware package. The firmware has five look positions and all five are in use (XLAB 20).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))

import m9_film_looks as fl  # noqa: E402
import m9_vision3 as v3  # noqa: E402

STOCKS = [("C200", "fujifilm_c200"), ("400H", "fujifilm_pro_400h"), ("XTRA400", "fujifilm_xtra_400"),
          ("PROVIA", "fujifilm_provia_100f"), ("VELVIA", "fujifilm_velvia_100")]
OUT = LAB / "film_looks" / "fuji.json"


def measures(pair, curve, grid, std, std_curve):
    """figures to write the descriptions from: the look against the camera's standard rendering, in 8-bit sRGB"""
    i1 = fl.mat_inv([[v / 8192 for v in r] for r in std[0]])
    i2 = fl.mat_inv([[v / 8192 for v in r] for r in std[1]])
    inv, last = [None] * 256, 0
    for v in range(256):
        xs = [x for x in range(2048) if std_curve[x] == v]
        inv[v] = sum(xs) / len(xs) if xs else last
        last = inv[v]

    def through(px):
        x = (inv[px[0]], inv[px[1]], inv[px[2]])
        cam = fl.mat_vec(i1, x)
        if cam[1] > cam[0]:
            cam = fl.mat_vec(i2, x)
        y = v3.ycc(v3.camera8(pair, curve, cam))
        d = v3.lookup(grid, *y)
        return [min(255.0, max(0.0, c)) for c in v3.rgb_of(*[min(255.0, max(0.0, a + b)) for a, b in zip(y, d)])]

    out = {"grey": {}, "colour": {}}
    for g in (24, 64, 118, 180, 230):
        r = through((g, g, g))
        y = v3.ycc(r)
        out["grey"][g] = {"Y": round(y[0], 1), "Cb": round(y[1] - 128, 1), "Cr": round(y[2] - 128, 1)}
    patches = {"red": (180, 60, 50), "orange": (210, 130, 60), "yellow": (210, 190, 70), "green": (80, 140, 70), "foliage": (70, 100, 50),
               "cyan": (70, 160, 170), "sky": (110, 150, 200), "blue": (50, 70, 160), "magenta": (170, 80, 140), "skin": (200, 150, 125)}
    for name, px in patches.items():
        a, b = v3.ycc(px), v3.ycc(through(px))
        sat = lambda y: ((y[1] - 128) ** 2 + (y[2] - 128) ** 2) ** .5
        out["colour"][name] = {"dY": round(b[0] - a[0], 1), "sat": round(sat(b) / max(1e-6, sat(a)), 2),
                               "dCb": round(b[1] - a[1], 1), "dCr": round(b[2] - a[2], 1)}
    return out


def derive():
    _g, _pol, _st, std, std_curve = v3.stock_side()
    xg = fl.anchor(std_curve)
    res = {"source": "spektrafilm profiles (CC BY-SA 4.0, Andrea Volpato), digitised from Fujifilm data sheets; "
                     "negatives printed on Fujifilm Crystal Archive Type II, slides viewed directly",
           "license": "CC BY-SA 4.0", "grid": [v3.NY, v3.NC, v3.NC], "looks": []}
    for name, stock in STOCKS:
        chain = fl.Chain(stock)
        lin, curve, _cal, spread = fl.tone_curve(chain, xg)
        fit = fl.fit_look(chain, lin, xg, std)
        pair = fl.quantise(fit["composed"], std)
        rows, held = v3.samples(chain, xg, std, v3.GAINS), v3.samples(chain, xg, std, v3.GAINS_TEST)
        grid = v3.fit_grid(rows, pair, curve)
        e = {"matrices_and_curve": round(v3.error(rows, pair, curve), 2), "with_table": round(v3.error(rows, pair, curve, grid), 2),
             "held_out_matrices_and_curve": round(v3.error(held, pair, curve), 2), "held_out_with_table": round(v3.error(held, pair, curve, grid), 2)}
        ext = [[min(d[c] for d in grid), max(d[c] for d in grid)] for c in range(3)]
        m = measures(pair, curve, grid, std, std_curve)
        info = chain.film.info
        print(f"{name:<8} {info['name']:<22} {info['type']:<8} rms8 {e}  grey spread {spread}")
        print("   table range dY dCb dCr", ext)
        print("   grey  ", m["grey"])
        print("   colour", m["colour"])
        res["looks"].append({"name": name, "film": info["name"], "type": info["type"],
                             "print": None if chain.film.positive else chain.paper.info["name"],
                             "light": info["reference_illuminant"], "m": pair, "t": curve, "fix": v3.pack(grid).hex(),
                             "rms8": e, "table_range": ext, "measures": m})
    json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print("wrote", OUT)


if __name__ == "__main__":
    if sys.argv[1:] == ["derive"]:
        derive()
    else:
        sys.exit(__doc__)
