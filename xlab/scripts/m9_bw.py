#!/usr/bin/env python3
"""
Black-and-white film looks for the Pro Max v1.3 colour stage, with push and pull development: one film rated at several
speeds. A look is the same three things as a colour look (scripts/m9_vision3.py): two 3x3 matrices, one tone table, one
9 x 13 x 13 correction table. For black and white the three rows of each matrix are equal (the film sees one brightness),
the tone table is the negative printed on paper, and the correction table is empty or holds a toner's colour.

Source, read from the makers' own data sheets in the browser on 2026-12-24 and traced from their graphs here
(nothing downloaded, no third-party profile):
  * Kodak F-4017 (KODAK PROFESSIONAL TRI-X 320 and 400 Films, revised 2-16), TRI-X 400 / 400TX, 35 mm:
    characteristic curves in D-76, large tank, 20 C, for 6, 8, 10 and 12 minutes; the spectral sensitivity curve
    (D = 1.0 above gross fog); the development tables (normal 7 3/4 min in a large tank; EI 800 "normal processing";
    EI 1600 = 2-stop push, 10 3/4 min).
  * Ilford MULTIGRADE RC PAPERS technical information (Oct 2020), MULTIGRADE IV RC DELUXE, the curve of filter 2.

What is not from a data sheet (each is a choice of this file, see README): Kodak gives no pull time, EI 200 uses the
6-minute curve (23 % less than normal); the print is made on grade 2 for every speed, exposed so that mid-grey lands
where the camera's standard rendering puts it; print black and the brightest value the camera can hold are mapped to
0 and 255 (as for the colour looks); the sepia toner's colour.

  python3 scripts/m9_bw.py derive      -> film_looks/bw.json
  python3 scripts/m9_bw.py table       -> the figures of every look in bw.json
  python3 scripts/m9_bw.py check       -> every look through the gate's rules for a film look
  python3 scripts/m9_bw.py sheet OUT.jpg IMG   -> one camera JPG through every look of bw.json

Nothing here touches a firmware package.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))

import m9_film_looks as fl  # noqa: E402
import m9_fuji as fj  # noqa: E402
import m9_vision3 as v3  # noqa: E402

OUT = LAB / "film_looks" / "bw.json"
SOURCE = ("traced on 2026-12-24 from Kodak F-4017 (TRI-X 400 / 400TX: characteristic curves in D-76 for 6, 8, 10, 12 min, "
          "spectral sensitivity, development tables) and Ilford MULTIGRADE RC PAPERS technical information (MULTIGRADE IV RC "
          "DELUXE, filter 2)")

# ---------------------------------------------------------------- the data sheets' curves
# TRI-X 400 / 400TX, 35 mm, D-76, large tank, agitation at 1-minute intervals, 20 C; diffuse visual density over
# log exposure (lux-seconds) from -3.4 to +0.3 in steps of 0.1. The four curves lie on each other below -2.9; there
# the values are read from the graph by eye (within 0.02).
LH0, LHSTEP = -3.4, 0.1
TRIX = {
    6: [0.28, 0.28, 0.28, 0.28, 0.288, 0.296, 0.309, 0.325, 0.345, 0.37, 0.397, 0.429, 0.464, 0.504, 0.545, 0.588, 0.633, 0.68, 0.727,
        0.777, 0.831, 0.887, 0.944, 1.001, 1.057, 1.112, 1.166, 1.219, 1.272, 1.324, 1.377, 1.429, 1.481, 1.531, 1.579, 1.627, 1.669, 1.709],
    8: [0.295, 0.30, 0.30, 0.31, 0.32, 0.33, 0.35, 0.375, 0.412, 0.452, 0.499, 0.55, 0.603, 0.659, 0.714, 0.772, 0.831, 0.889, 0.949,
        1.011, 1.074, 1.139, 1.205, 1.269, 1.333, 1.4, 1.464, 1.526, 1.587, 1.647, 1.708, 1.767, 1.823, 1.876, 1.928, 1.977, 2.023, 2.064],
    10: [0.31, 0.315, 0.32, 0.33, 0.35, 0.365, 0.385, 0.425, 0.482, 0.539, 0.601, 0.667, 0.736, 0.804, 0.875, 0.946, 1.017, 1.087, 1.159,
         1.231, 1.302, 1.375, 1.449, 1.523, 1.596, 1.667, 1.739, 1.811, 1.884, 1.951, 2.019, 2.081, 2.139, 2.194, 2.247, 2.299, 2.349, 2.397],
    12: [0.33, 0.34, 0.345, 0.355, 0.38, 0.41, 0.45, 0.50, 0.566, 0.64, 0.72, 0.805, 0.89, 0.977, 1.068, 1.152, 1.236, 1.317, 1.399,
         1.481, 1.564, 1.644, 1.728, 1.806, 1.887, 1.966, 2.04, 2.117, 2.193, 2.269, 2.343, 2.404, 2.463, 2.52, 2.574, 2.627, 2.675, 2.721],
}
# log sensitivity (reciprocal of the exposure in erg/cm2 for D = 1.0 above gross fog) over wavelength, nm
TRIX_SENS = [(300, 2.49), (310, 2.54), (320, 2.58), (330, 2.62), (340, 2.67), (350, 2.69), (360, 2.71), (370, 2.71), (380, 2.72),
             (390, 2.71), (400, 2.70), (410, 2.69), (420, 2.68), (430, 2.65), (440, 2.62), (450, 2.58), (460, 2.53), (470, 2.45),
             (480, 2.37), (490, 2.28), (500, 2.24), (505, 2.23), (510, 2.24), (520, 2.28), (530, 2.32), (540, 2.37), (550, 2.40),
             (560, 2.44), (570, 2.46), (575, 2.46), (580, 2.45), (590, 2.41), (600, 2.38), (605, 2.38), (610, 2.40), (620, 2.42),
             (625, 2.40), (630, 2.32), (635, 2.16), (640, 1.94), (645, 1.51), (650, 1.05), (655, 0.65), (660, 0.36), (665, 0.10),
             (670, -0.2), (680, -0.8), (700, -2.0), (780, -6.0)]
# MULTIGRADE IV RC DELUXE through filter 2: reflection density over relative log exposure
PAPER = [(1.00, 0.02), (1.55, 0.02), (1.68, 0.03), (1.78, 0.05), (1.87, 0.08), (1.94, 0.12), (1.99, 0.16), (2.03, 0.20), (2.06, 0.24),
         (2.10, 0.29), (2.12, 0.33), (2.16, 0.37), (2.19, 0.41), (2.23, 0.46), (2.25, 0.50), (2.28, 0.54), (2.31, 0.58), (2.34, 0.63),
         (2.36, 0.67), (2.39, 0.71), (2.42, 0.75), (2.44, 0.79), (2.46, 0.84), (2.49, 0.88), (2.51, 0.92), (2.54, 0.96), (2.56, 1.01),
         (2.575, 1.05), (2.59, 1.09), (2.62, 1.13), (2.64, 1.18), (2.66, 1.22), (2.67, 1.26), (2.69, 1.30), (2.71, 1.34), (2.73, 1.39),
         (2.74, 1.43), (2.76, 1.47), (2.78, 1.51), (2.79, 1.56), (2.80, 1.60), (2.82, 1.64), (2.84, 1.68), (2.86, 1.73), (2.88, 1.77),
         (2.90, 1.81), (2.92, 1.85), (2.95, 1.89), (2.98, 1.94), (3.04, 1.98), (3.15, 2.02), (3.30, 2.03), (5.00, 2.03)]

# name, label, exposure index, minutes in D-76 (large tank), what Kodak's sheet says of it
SPEEDS = [
    ("TX200", "Tri-X 200", 200, 6.0, "pull 1 stop: no time in the sheet; the 6-minute curve (23 % less than normal)"),
    ("TX400", "Tri-X 400", 400, 7.75, "normal: 7 3/4 min"),
    ("TX800", "Tri-X 800", 800, 7.75, "push 1 stop: one stop under, normal processing"),
    ("TX1600", "Tri-X 1600", 1600, 10.75, "push 2 stops: 10 3/4 min"),
    ("TX3200", "Tri-X 3200", 3200, 12.0, "push 3 stops: 11 min in a small tank; the 12-minute large-tank curve"),
]
# a sepia toner on the print, as Cb / Cr (8-bit) at the correction table's nine brightness levels 0, 32 .. 256:
# strongest in the mid-tones, paper white stays white (a choice, not data)
SEPIA = [(-5, 4), (-10, 8), (-13, 11), (-14, 12), (-13, 11), (-11, 9), (-8, 6), (-4, 3), (0, 0)]


def film_density(minutes: float, log_h: float) -> float:
    ts = sorted(TRIX)
    lo = max([t for t in ts if t <= minutes] or ts[:1])
    hi = min([t for t in ts if t >= minutes] or ts[-1:])
    k = 0.0 if hi == lo else (minutes - lo) / (hi - lo)

    def at(t):
        c = TRIX[t]
        f = (log_h - LH0) / LHSTEP
        if f <= 0:
            return c[0]
        if f >= len(c) - 1:                                   # past the graph: straight on with the last slope
            return c[-1] + (c[-1] - c[-2]) * (f - len(c) + 1)
        i = int(f)
        return c[i] + (c[i + 1] - c[i]) * (f - i)
    return at(lo) + (at(hi) - at(lo)) * k


def paper_density(log_e: float) -> float:
    return fl.interp(log_e, [p[0] for p in PAPER], [p[1] for p in PAPER])


def tone(ei: int, minutes: float, xg: float):
    """-> (display-linear curve over the camera's 11-bit scene values, 8-bit curve, facts)"""
    log_hg = math.log10(8.0 / ei)                             # a metered mid-grey: ten times the speed point's exposure
    dens = [film_density(minutes, log_hg + math.log10(max(x, 0.02) / xg)) for x in range(2048)]
    target = fl.srgb_dec(fl.MID_8BIT / 255)

    def lin(c):
        r = [10 ** -paper_density(c - d) for d in dens]
        blk, top = r[0], r[2047]
        if top - blk < 1e-9:                                  # all paper white or all black: the exposure is far off
            return [0.0 if blk < 0.5 else 1.0] * 2048, blk, top
        return [(v - blk) / (top - blk) for v in r], blk, top
    lo, hi = 0.0, 6.0                                         # more print exposure -> darker
    for _ in range(60):
        c = (lo + hi) / 2
        if lin(c)[0][int(round(xg))] > target:
            lo = c
        else:
            hi = c
    out, blk, top = lin((lo + hi) / 2)
    out[0] = 0.0
    for x in range(1, 2048):
        out[x] = min(1.0, max(out[x], out[x - 1]))
    out[2047] = 1.0
    facts = {"log_h_mid_grey": round(log_hg, 2), "negative_density": {"base": round(dens[0], 2), "mid_grey": round(dens[int(round(xg))], 2),
                                                                       "top": round(dens[2047], 2)},
             "print_density": {"black": round(-math.log10(blk), 2), "white": round(-math.log10(top), 2)},
             "print_log_exposure": round((lo + hi) / 2, 3)}
    return out, [round(255 * fl.srgb_enc(v)) for v in out], facts


def weights():
    """the film's brightness as a mix of the camera's standard linear R, G, B, by least squares over test colours in daylight"""
    xs, ys = [p[0] for p in TRIX_SENS], [p[1] for p in TRIX_SENS]
    sens = [10 ** fl.interp(l, xs, ys) for l in fl.WL]
    scene = fl.planck(5500)
    m = fl.to_srgb_matrix(scene)
    white = sum(a * b for a, b in zip(scene, sens))
    rows = []
    for refl in fl.test_reflectances():
        rgb = fl.mat_vec(m, fl.xyz_of([r * s for r, s in zip(refl, scene)], scene))
        e = sum(r * a * b for r, a, b in zip(refl, scene, sens)) / white
        rows.append((rgb, e))
    # w = (a, b, 1 - a - b): greys stay exact
    s11 = s12 = s22 = t1 = t2 = 0.0
    for (r, g, b), e in rows:
        u, v, y = r - b, g - b, e - b
        s11 += u * u; s12 += u * v; s22 += v * v; t1 += u * y; t2 += v * y
    det = s11 * s22 - s12 * s12
    a, b = (t1 * s22 - t2 * s12) / det, (t2 * s11 - t1 * s12) / det
    w = [a, b, 1 - a - b]
    rms = math.sqrt(sum((sum(x * y for x, y in zip(w, rgb)) - e) ** 2 for rgb, e in rows) / len(rows))
    return w, rms


def mono_pair(w, std):
    """the camera's standard matrices with the film's mix in front: every row is the same"""
    pair = []
    for mat in std:
        row = [round(sum(w[i] * mat[i][j] for i in range(3))) for j in range(3)]
        pair.append([row[:], row[:], row[:]])
    return pair


def toned(colour):
    grid = []
    for n in range(v3.N):
        cb, cr = colour[n // (v3.NC * v3.NC)]
        grid.append([0, cb, cr])
    return grid


def derive():
    _g, _pol, _st, std, std_curve = v3.stock_side()
    xg = fl.anchor(std_curve)
    w, rms = weights()
    pair = mono_pair(w, std)
    print("weights on standard linear R, G, B:", [round(v, 3) for v in w], " rms", round(rms, 4), " matrix row", pair[0][0], pair[1][0])
    res = {"source": SOURCE, "license": "data read from the makers' data sheets; no third-party profile",
           "grid": [v3.NY, v3.NC, v3.NC], "weights": [round(v, 4) for v in w], "weights_rms": round(rms, 4), "looks": []}
    for tint, colour in (("", None), ("S", SEPIA)):
        grid = toned(colour) if colour else [[0, 0, 0]] * v3.N
        for name, label, ei, minutes, what in SPEEDS:
            _lin, curve, facts = tone(ei, minutes, xg)
            m = fj.measures(pair, curve, grid, std, std_curve)
            res["looks"].append({"name": name + tint, "label": label, "film": "Kodak Tri-X 400 (400TX)", "type": "negative",
                                 "print": "Ilford Multigrade IV RC Deluxe, filter 2" + (", sepia toned" if colour else ""),
                                 "light": "D55", "ei": ei, "minutes_d76": minutes, "development": what, "m": pair, "t": curve,
                                 "fix": v3.pack(grid).hex(), "facts": facts, "measures": m})
            g_ = m["grey"]
            print(f"{name + tint:<8} EI {ei:<5} {minutes:5.2f} min  grey 24/64/118/180/230 -> "
                  + " / ".join(f"{g_[k]['Y']:.0f}" for k in (24, 64, 118, 180, 230))
                  + f"   Cb {g_[118]['Cb']:+.0f} Cr {g_[118]['Cr']:+.0f}   {facts['negative_density']}  print {facts['print_density']}", flush=True)
    OUT.write_text(json.dumps(res, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", OUT)


def table():
    d = json.load(open(OUT, encoding="utf-8"))
    print("weights", d["weights"])
    for l in d["looks"]:
        g_, c = l["measures"]["grey"], l["measures"]["colour"]
        print(f"{l['name']:<8} grey " + "/".join(f"{g_[k]['Y']:.0f}" for k in ("24", "64", "118", "180", "230"))
              + "  dY " + " ".join(f"{k} {c[k]['dY']:+.0f}" for k in ("red", "orange", "yellow", "green", "foliage", "sky", "blue", "skin")))


def check():
    import m9_gate as g
    import m9_v20_looks as lk
    pol = g.load_policy(); st = g.Stock(pol)
    base = g.Base(next(b for b in pol["bases"] if b["id"] == "promax_v1.3"), st.key)
    luts = base.leaf("LUTS/PROCESS/LUTS")
    d = json.load(open(OUT, encoding="utf-8"))
    for l in d["looks"]:
        one = {"name": l["name"], "m": l["m"], "t": l["t"], "fix": bytes.fromhex(l["fix"])}
        new = lk.apply(luts, {k: one for k in lk.LOOKS})
        print(l["name"], "ok" if not lk.check_luts(new, luts) else lk.check_luts(new, luts))


def sheet(out, img):
    import site
    sys.path.append(site.getusersitepackages())
    from PIL import Image, ImageDraw
    _g, _pol, _st, std, std_curve = v3.stock_side()
    i1 = fl.mat_inv([[v / 8192 for v in r] for r in std[0]])
    inv, last = [0.0] * 256, 0.0
    for v in range(256):
        xs = [x for x in range(2048) if std_curve[x] == v]
        inv[v] = sum(xs) / len(xs) if xs else last
        last = inv[v]
    src = Image.open(img).convert("RGB")
    src.thumbnail((420, 420))
    d = json.load(open(OUT, encoding="utf-8"))
    tiles = [("camera standard", src)]
    for l in d["looks"]:
        row = [v / 8192 for v in l["m"][0][0]]
        grid = v3.unpack(bytes.fromhex(l["fix"]))
        t = l["t"]
        im = Image.new("RGB", src.size)
        px_in, px_out = src.load(), im.load()
        for y in range(src.size[1]):
            for x in range(src.size[0]):
                cam = fl.mat_vec(i1, [inv[c] for c in px_in[x, y]])
                v = min(2047.0, max(0.0, sum(a * b for a, b in zip(row, cam))))
                i = min(2046, int(v))
                g8 = t[i] + (v - i) * (t[i + 1] - t[i])
                yc = v3.ycc((g8, g8, g8))
                dd = v3.lookup(grid, *yc)
                px_out[x, y] = tuple(int(round(min(255.0, max(0.0, c)))) for c in v3.rgb_of(*[a + b for a, b in zip(yc, dd)]))
        tiles.append((f"{l['label']}{' sepia' if l['name'].endswith('S') else ''}", im))
    cols = 4
    w, h = src.size
    rows = (len(tiles) + cols - 1) // cols
    sh = Image.new("RGB", (cols * (w + 8) + 8, rows * (h + 26) + 8), (20, 20, 20))
    dr = ImageDraw.Draw(sh)
    for n, (name, im) in enumerate(tiles):
        x0, y0 = 8 + n % cols * (w + 8), 8 + n // cols * (h + 26)
        sh.paste(im, (x0, y0)); dr.text((x0, y0 + h + 4), name, fill=(230, 230, 230))
    sh.save(out, quality=90)
    print("wrote", out)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "derive":
        derive()
    elif cmd == "table":
        table()
    elif cmd == "check":
        check()
    elif cmd == "sheet" and len(sys.argv) == 4:
        sheet(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
