#!/usr/bin/env python3
"""
Kodak Vision3 film looks (50D 5203, 250D 5207, 200T 5213, 500T 5219, printed on 2383) in the form Pro Max v1.3 keeps a
film look in:

    two 3x3 matrices (pixels with G <= R / G > R, Q13)      the image chip's colour stage
    one tone table, 11-bit linear -> 8-bit                  the image chip's colour stage
    a correction table (Y, Cb, Cr) -> (dY, dCb, dCr)        added to the JPG by the main program
        9 x 13 x 13 nodes, Y in steps of 32, Cb / Cr 32..224 in steps of 16, straight lines between the nodes;
        node = (dY + 32) << 22 | (dCb + 64) << 11 | (dCr + 64), u32

Film data: spektrafilm profiles (CC BY-SA 4.0, Andrea Volpato), digitised from Kodak's data sheets. The chain (film ->
print film -> viewing) is scripts/m9_film_looks.py's reduced re-implementation, with its simplifications. What is written
here is a derivative of those profiles and stays CC BY-SA 4.0.

  python3 scripts/m9_vision3.py derive                -> film_looks/vision3.json
  python3 scripts/m9_vision3.py preview IMG...        -> film_looks/vision3_preview/*.jpg

Nothing here touches a firmware package.
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))

import m9_film_looks as fl  # noqa: E402

OUT = LAB / "film_looks"
STOCKS = [("5203", "kodak_vision3_50d"), ("5207", "kodak_vision3_250d"), ("5213", "kodak_vision3_200t"), ("5219", "kodak_vision3_500t")]
NY, NC, CLO = 9, 13, 32
N = NY * NC * NC
GAINS = (0.1, 0.2, 0.4, 0.8, 1.6, 3.2)          # scene exposure of the fitted samples (1 = as metered)
GAINS_TEST = (0.3, 0.6, 1.2)                   # held out
GREY_W, LAMBDA, MU = 20.0, 0.6, 0.02


def ycc(rgb):
    r, g, b = rgb
    return (0.299 * r + 0.587 * g + 0.114 * b, 128 - 0.168736 * r - 0.331264 * g + 0.5 * b, 128 + 0.5 * r - 0.418688 * g - 0.081312 * b)


def rgb_of(y, cb, cr):
    return (y + 1.402 * (cr - 128), y - 0.344136 * (cb - 128) - 0.714136 * (cr - 128), y + 1.772 * (cb - 128))


def cell(y, cb, cr):
    """-> the four nodes around a colour and their weights (tetrahedron, as the firmware's lookup)"""
    fy = min(max(y / 32, 0.0), NY - 1 - 1e-9)
    fb = min(max((cb - CLO) / 16, 0.0), NC - 1 - 1e-9)
    fr = min(max((cr - CLO) / 16, 0.0), NC - 1 - 1e-9)
    iy, ib, ir = int(fy), int(fb), int(fr)
    f = sorted(((fy - iy, NC * NC), (fb - ib, NC), (fr - ir, 1)), reverse=True)
    n0 = (iy * NC + ib) * NC + ir
    n1 = n0 + f[0][1]; n2 = n1 + f[1][1]; n3 = n2 + f[2][1]
    return (n0, n1, n2, n3), (1 - f[0][0], f[0][0] - f[1][0], f[1][0] - f[2][0], f[2][0])


def lookup(grid, y, cb, cr):
    nodes, w = cell(y, cb, cr)
    return [sum(grid[n][c] * k for n, k in zip(nodes, w)) for c in range(3)]


def camera8(pair, curve, cam):
    """the image chip's part: camera RGB (11-bit scale) -> 8-bit RGB (between table entries: straight lines)"""
    m = pair[1] if cam[1] > cam[0] else pair[0]
    out = []
    for r in m:
        v = min(2047.0, max(0.0, sum(a * b for a, b in zip(r, cam)) / 8192))
        i = min(2046, int(v))
        out.append(curve[i] + (v - i) * (curve[i + 1] - curve[i]))
    return out


def samples(chain, xg, std, gains):
    i1 = fl.mat_inv([[v / 8192 for v in r] for r in std[0]])
    i2 = fl.mat_inv([[v / 8192 for v in r] for r in std[1]])
    rows = []
    flat = [1.0] * len(fl.WL)
    grey = [(flat, 0.184 * 2 ** (k / 4), GREY_W) for k in range(-28, 15)]            # -7 .. +3.5 stops round mid-grey
    for refl, gain, w in [(r, g_, 1.0) for r in fl.test_reflectances() for g_ in gains] + (grey if gains is GAINS else []):
        ref = chain.reference(refl, gain)
        xr = [xg * v / 0.184 for v in ref]
        if min(ref) < 0 or max(xr) > 2047:
            continue
        cam = fl.mat_vec(i1, xr)
        if cam[1] > cam[0]:
            cam = fl.mat_vec(i2, xr)
        film8 = [255 * fl.srgb_enc(min(1.0, max(0.0, v))) for v in chain.display(chain.film_log_raw(refl, gain))]
        rows.append((cam, film8, w))
    return rows


def fit_grid(rows, pair, curve):
    """least squares for the node values, with a pull towards smooth and towards zero where no sample reaches"""
    m = [dict() for _ in range(N)]
    rhs = [[0.0] * N for _ in range(3)]
    for cam, film8, w in rows:
        out = camera8(pair, curve, cam)
        a, b = ycc(out), ycc(film8)
        nodes, k = cell(*a)
        for i in range(4):
            for j in range(4):
                m[nodes[i]][nodes[j]] = m[nodes[i]].get(nodes[j], 0.0) + w * k[i] * k[j]
            for c in range(3):
                rhs[c][nodes[i]] += w * k[i] * (b[c] - a[c])
    for n in range(N):
        m[n][n] = m[n].get(n, 0.0) + MU
        iy, ib, ir = n // (NC * NC), n // NC % NC, n % NC
        for ok, step in ((iy < NY - 1, NC * NC), (ib < NC - 1, NC), (ir < NC - 1, 1)):
            if ok:
                o = n + step
                m[n][n] += LAMBDA; m[o][o] = m[o].get(o, 0.0) + LAMBDA
                m[n][o] = m[n].get(o, 0.0) - LAMBDA; m[o][n] = m[o].get(n, 0.0) - LAMBDA
    rowsm = [list(d.items()) for d in m]

    def solve(b):                                                     # conjugate gradients
        x = [0.0] * N; r = b[:]; p = r[:]; rr = sum(v * v for v in r)
        for _ in range(600):
            ap = [sum(v * p[j] for j, v in row) for row in rowsm]
            al = rr / sum(a_ * b_ for a_, b_ in zip(p, ap))
            x = [a_ + al * b_ for a_, b_ in zip(x, p)]
            r = [a_ - al * b_ for a_, b_ in zip(r, ap)]
            rn = sum(v * v for v in r)
            if rn < 1e-10:
                break
            p = [a_ + rn / rr * b_ for a_, b_ in zip(r, p)]; rr = rn
        return x

    sol = [solve(rhs[c]) for c in range(3)]
    lim = ((-32, 31), (-64, 63), (-64, 63))
    return [[min(lim[c][1], max(lim[c][0], round(sol[c][n]))) for c in range(3)] for n in range(N)]


def error(rows, pair, curve, grid=None):
    """root mean square difference to the film, 8-bit RGB (coloured samples only)"""
    s = n = 0
    for cam, film8, w in rows:
        if w != 1.0:
            continue
        out = camera8(pair, curve, cam)
        if grid:
            y = ycc(out); d = lookup(grid, *y)
            out = rgb_of(*[min(255.0, max(0.0, a + b)) for a, b in zip(y, d)])
        s += sum((min(255.0, max(0.0, a)) - b) ** 2 for a, b in zip(out, film8)) / 3; n += 1
    return math.sqrt(s / n)


def pack(grid):
    return b"".join(struct.pack("<I", (d[0] + 32) << 22 | (d[1] + 64) << 11 | (d[2] + 64)) for d in grid)


def unpack(table):
    return [[(w >> 22) - 32, (w >> 11 & 2047) - 64, (w & 2047) - 64] for w in struct.unpack(f"<{N}I", table)]


def stock_side():
    import m9_gate as g
    pol = g.load_policy(); st = g.Stock(pol)
    luts = st.leaf("LUTS/PROCESS/LUTS")
    std = fl.read_pair(luts, fl.STD_SAT); std_curve = fl.read_curve(luts, fl.STD_CON)
    fl.STD_LIN[:] = [[fl.srgb_dec(v / 255) for v in std_curve]]
    return g, pol, st, std, std_curve


def derive():
    _g, _pol, _st, std, std_curve = stock_side()
    xg = fl.anchor(std_curve)
    res = {"source": "spektrafilm profiles (CC BY-SA 4.0, Andrea Volpato), digitised from Kodak data sheets; print film Kodak 2383",
           "license": "CC BY-SA 4.0", "grid": [NY, NC, NC], "looks": []}
    for name, stock in STOCKS:
        chain = fl.Chain(stock)
        lin, curve, cal, spread = fl.tone_curve(chain, xg)
        fit = fl.fit_look(chain, lin, xg, std)
        pair = fl.quantise(fit["composed"], std)
        rows, held = samples(chain, xg, std, GAINS), samples(chain, xg, std, GAINS_TEST)
        grid = fit_grid(rows, pair, curve)
        e = {"matrices_and_curve": round(error(rows, pair, curve), 2), "with_table": round(error(rows, pair, curve, grid), 2),
             "held_out_matrices_and_curve": round(error(held, pair, curve), 2), "held_out_with_table": round(error(held, pair, curve, grid), 2)}
        ext = [[min(d[c] for d in grid), max(d[c] for d in grid)] for c in range(3)]
        grey = [lookup(grid, y, 128, 128) for y in (16, 48, 96, 160, 224)]
        print(f"{name} {chain.film.info['name']:<18} light {chain.film.info['reference_illuminant']:<3} samples {len(rows)} / {len(held)}  rms8 {e}")
        print("   F", [[round(v, 3) for v in r] for r in fit["F"]], " grey-scale spread before the table", spread)
        print("   table range dY dCb dCr", ext, " on grey (Y 16 48 96 160 224):", [[round(v, 1) for v in d] for d in grey])
        res["looks"].append({"name": name, "film": chain.film.info["name"], "print": chain.paper.info["name"],
                             "light": chain.film.info["reference_illuminant"], "m": pair, "t": curve, "fix": pack(grid).hex(),
                             "rms8": e, "table_range": ext})
    OUT.mkdir(exist_ok=True)
    json.dump(res, open(OUT / "vision3.json", "w", encoding="utf-8"), ensure_ascii=False)
    print("wrote", OUT / "vision3.json")


# ------------------------------------------------------------------ preview
KNEE78 = (9830, 9830, 13106, 17526)


def knee78(x):
    """the highlight fold of Pro Max v1.3 (0x3fff = white); its look tables are indexed by the folded value"""
    k1, c1, k2, c2 = KNEE78
    y = x - (((x - k1) * c1) >> 15) if x > k1 else x
    return y - (((y - k2) * c2) >> 15) if y > k2 else y


def firmware_looks():
    """the looks Pro Max v1.3 has in its menu, read from the base package: {name: (pair, table by scene value, grid)}"""
    g, pol, st, _std, _c = stock_side()
    info = next(b for b in pol["bases"] if b["id"] == "promax_v1.3")
    base = g.Base(info, st.key)
    luts, bf = base.leaf("LUTS/PROCESS/LUTS"), base.leaf("BF547")
    h = struct.unpack_from("<13I", luts, 0)
    places = struct.unpack_from("<5I", bf, 0x4A940 - 0x20000)
    out = {}
    for name, look in (("5207 now", 5), ("800T now", 2)):
        v = struct.unpack_from("<18h", luts, h[2] + 36 * (13 + look - 1))
        pair = ([list(v[0:3]), list(v[3:6]), list(v[6:9])], [list(v[9:12]), list(v[12:15]), list(v[15:18])])
        t = luts[h[1] + 2048 * (60 + 2 * (look - 1)):][:2048]
        plain = [t[min(2047, round(knee78(round(i / 2047 * 0x3FFF)) / 0x3FFF * 2047))] for i in range(2048)]
        out[name] = (pair, plain, unpack(luts[places[look - 1]:][:N * 4]))
    return out


def preview(paths, width=560):
    from PIL import Image, ImageDraw
    _g, _pol, _st, std, std_curve = stock_side()
    res = json.load(open(OUT / "vision3.json", encoding="utf-8"))
    looks = [(f"V3 {l['film'].split()[-1]} ({l['name']})", ([l["m"][0], l["m"][1]], l["t"], unpack(bytes.fromhex(l["fix"])))) for l in res["looks"]]
    tiles = [("Standard", None)] + list(firmware_looks().items()) + looks
    inv, last = [None] * 256, 0
    for v in range(256):
        xs = [x for x in range(2048) if std_curve[x] == v]
        inv[v] = sum(xs) / len(xs) if xs else last
        last = inv[v]
    i1 = fl.mat_inv([[v / 8192 for v in r] for r in std[0]])
    i2 = fl.mat_inv([[v / 8192 for v in r] for r in std[1]])
    (OUT / "vision3_preview").mkdir(parents=True, exist_ok=True)
    made = []
    for p in paths:
        im = Image.open(p).convert("RGB")
        im.thumbnail((width, width))
        w, h = im.size
        src = list(im.getdata())
        cols = 4
        sheet = Image.new("RGB", (w * cols, (h + 22) * ((len(tiles) + cols - 1) // cols)), (18, 18, 18))
        draw = ImageDraw.Draw(sheet)
        for n, (label, look) in enumerate(tiles):
            if look is None:
                tile = im
            else:
                pair, curve, grid = look
                cache, out = {}, []
                for px in src:
                    key = (px[0] >> 1, px[1] >> 1, px[2] >> 1)
                    v = cache.get(key)
                    if v is None:
                        x = (inv[px[0]], inv[px[1]], inv[px[2]])
                        cam = fl.mat_vec(i1, x)
                        if cam[1] > cam[0]:
                            cam = fl.mat_vec(i2, x)
                        y = ycc(camera8(pair, curve, cam))
                        d = lookup(grid, *y)
                        v = tuple(min(255, max(0, round(c))) for c in rgb_of(*[min(255.0, max(0.0, a + b)) for a, b in zip(y, d)]))
                        cache[key] = v
                    out.append(v)
                tile = Image.new("RGB", (w, h))
                tile.putdata(out)
            x0, y0 = n % cols * w, n // cols * (h + 22)
            sheet.paste(tile, (x0, y0 + 22))
            draw.text((x0 + 6, y0 + 5), label, fill=(230, 230, 230))
        dst = OUT / "vision3_preview" / f"{Path(p).stem}_vision3.jpg"
        sheet.save(dst, quality=90)
        made.append(dst)
        print("wrote", dst)
    return made


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("mode", choices=["derive", "preview"])
    ap.add_argument("images", nargs="*")
    a = ap.parse_args()
    if a.mode == "derive":
        derive()
    else:
        preview(a.images)


if __name__ == "__main__":
    main()
