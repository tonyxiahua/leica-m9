#!/usr/bin/env python3
"""Derive Leica M9 colour matrices and tone curves from manufacturer film data.

Data: spektrafilm profiles (CC BY-SA 4.0, Andrea Volpato), digitised from Kodak /
Fujifilm data-sheets: spectral sensitivity, characteristic curves, dye spectral
density, for the film and (for negatives) its print paper.  Only the JSON files
are read.  The chain below follows spektrafilm's stage order (film exposure ->
DIR couplers -> development -> enlarger -> paper -> viewing) but is a reduced,
pure-Python re-implementation; it is NOT spektrafilm and differs as listed in
SIMPLIFICATIONS.

The M9 can hold, per look, one pair of 3x3 matrices (pixels with G<=R / G>R)
and one tone curve shared by R, G and B (11-bit linear in, 8-bit out).  The
look is fitted to that form and what does not fit is reported.

  python3 scripts/m9_film_looks.py derive            -> film_looks/looks.json
  python3 scripts/m9_film_looks.py build OUT.upd     -> package on the Pro Max base, gated
  python3 scripts/m9_film_looks.py preview IMG...    -> film_looks/preview/*.jpg
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import struct
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))
SPK = LAB / "third_party/spektrafilm/src/spektrafilm/data"
OUT = LAB / "film_looks"

SIMPLIFICATIONS = [
    "场景光谱用合成的平滑反射率（sigmoid 二次族）代替 spektrafilm 的 RGB→光谱上采样",
    "沿用 spektrafilm 默认开启的“感光度适配”（带通窗口 + 随色度变化的曝光修正）；这是该项目按每款胶片拟合的修正，"
    "不是厂家数据表内容，对饱和度影响明显（不加时三款都更浓，见 looks.json 的 F_datasheet_only）",
    "D55 / D50 用同色温黑体光谱近似；标准观察者用 Wyman 2013 解析拟合",
    "做了黑场补偿：相纸/胶片的最黑映射到 0，M9 的削波点映射到 255，中灰与原厂标准档同亮度",
    "放大机滤色片用“每层相纸曝光独立配平到中灰中性”代替二向色滤片数据库",
    "DIR 耦合剂只算层间抑制，不算空间扩散；颗粒、光晕、眩光都不算",
    "反转片按中灰配平后的结果拟合（胶片自身的整体偏色不进入矩阵）",
    "假定 M9 标准档（饱和度标准）的输出是色度准确的线性 sRGB，胶片风格是叠加在它上面的偏离",
]

# look -> (film profile, saturation slot 0..4, contrast slot 0..4)
LOOKS = [
    {"id": "portra400", "film": "kodak_portra_400", "sat": 0, "con": 0, "menu": "饱和度 低 + 反差 低"},
    {"id": "ektar100", "film": "kodak_ektar_100", "sat": 3, "con": 3, "menu": "饱和度 中高 + 反差 中高"},
    {"id": "velvia100", "film": "fujifilm_velvia_100", "sat": 4, "con": 4, "menu": "饱和度 高 + 反差 高"},
]
STD_SAT, STD_CON = 2, 2
MID_8BIT = 118  # stock standard curve output at the mid-grey anchor
WL = [380 + 5 * i for i in range(81)]


# ------------------------------------------------------------------ small maths
def interp(x, xs, ys):
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    lo, hi = 0, len(xs) - 1
    while hi - lo > 1:
        m = (lo + hi) // 2
        if xs[m] <= x:
            lo = m
        else:
            hi = m
    d = xs[hi] - xs[lo]
    return ys[lo] if d == 0 else ys[lo] + (x - xs[lo]) / d * (ys[hi] - ys[lo])


def mat_vec(m, v):
    return [m[r][0] * v[0] + m[r][1] * v[1] + m[r][2] * v[2] for r in range(3)]


def mat_mul(a, b):
    return [[sum(a[r][k] * b[k][c] for k in range(3)) for c in range(3)] for r in range(3)]


def mat_inv(m):
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    return [[(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
            [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
            [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det]]


def solve(a, b):
    """Gaussian elimination for a small dense system."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c:
                k = m[r][c] / m[c][c]
                m[r] = [x - k * y for x, y in zip(m[r], m[c])]
    return [m[i][n] / m[i][i] for i in range(n)]


def srgb_enc(v):
    v = max(0.0, min(1.0, v))
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def srgb_dec(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


# ------------------------------------------------------------------ colorimetry
def _g(l, mu, s1, s2):
    return math.exp(-0.5 * ((l - mu) / (s1 if l < mu else s2)) ** 2)


CMF = [(1.056 * _g(l, 599.8, 37.9, 31.0) + 0.362 * _g(l, 442.0, 16.0, 26.7) - 0.065 * _g(l, 501.1, 20.4, 26.2),
        0.821 * _g(l, 568.8, 46.9, 40.5) + 0.286 * _g(l, 530.9, 16.3, 31.1),
        1.217 * _g(l, 437.0, 11.8, 36.0) + 0.681 * _g(l, 459.0, 26.0, 13.8)) for l in WL]
XYZ2RGB = [[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]]
BRAD = [[0.8951, 0.2664, -0.1614], [-0.7502, 1.7135, 0.0367], [0.0389, -0.0685, 1.0296]]
D65 = [0.95047, 1.0, 1.08883]


def planck(temp):
    v = [l ** -5 / (math.exp(1.4388e7 / (l * temp)) - 1) for l in WL]
    s = sum(v) / len(v)
    return [x / s for x in v]


def xyz_of(light, illum):
    yn = sum(i * c[1] for i, c in zip(illum, CMF))
    return [sum(l * c[k] for l, c in zip(light, CMF)) / yn for k in range(3)]


def to_srgb_matrix(illum):
    """XYZ (white = illum) -> linear sRGB (D65), Bradford adapted."""
    ws = xyz_of(illum, illum)
    rs, rd = mat_vec(BRAD, ws), mat_vec(BRAD, D65)
    scale = [[rd[0] / rs[0], 0, 0], [0, rd[1] / rs[1], 0], [0, 0, rd[2] / rs[2]]]
    return mat_mul(XYZ2RGB, mat_mul(mat_inv(BRAD), mat_mul(scale, BRAD)))


def kg3():
    pts = sorted((float(a), float(b)) for a, b in csv.reader(open(SPK / "filters/heat_absorbing/schott/KG3.csv")))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [interp(l, xs, ys) for l in WL]


def test_reflectances():
    """Smooth synthetic reflectances; each shape is also blended toward grey (natural saturation)."""
    sig = lambda x: 0.5 + x / (2 * math.sqrt(1 + x * x))
    u = [(l - 380) / 400 for l in WL]
    shapes = []
    for c0 in (-80, -30, -12, 12, 30, 80):
        for mu in (-0.1, 0.05, 0.2, 0.35, 0.5, 0.65, 0.8, 0.95, 1.1):
            for c2 in (-1.5, 0, 1.5):
                shapes.append([sig(c0 * (x - mu) ** 2 + c2) for x in u])
    for c1 in (-12, -5, -2, 2, 5, 12):
        for mu in (0.3, 0.5, 0.7):
            shapes.append([sig(c1 * (x - mu)) for x in u])
    out = []
    for s in shapes:
        mean = sum(s) / len(s)
        for a in (0.25, 0.5, 0.75, 1.0):
            out.append([a * v + (1 - a) * mean for v in s])
    return out


# ------------------------------------------------------------------ film model
class Emulsion:
    # DIR-coupler matrices (donor row, receiver column) as preset in spektrafilm's params_builder.
    # They are that project's tuned values, not data-sheet data, and they drive saturation.
    COUPLERS_NEG = [[0.336, 0.353, 0.302], [0.154, 0.319, 0.353], [0.168, 0.226, 0.273]]
    COUPLERS_POS = [[0.12, 0.12, 0.06], [0.08, 0.08, 0.06], [0.06, 0.06, 0.06]]
    COUPLERS_STOCK = {"fujifilm_velvia_100": [[0.108, 0.108, 0.054], [0.072, 0.072, 0.054], [0.054, 0.054, 0.054]],
                      "fujifilm_provia_100f": [[0.156, 0.156, 0.078], [0.104, 0.104, 0.078], [0.078, 0.078, 0.078]]}

    def __init__(self, stock, couplers=True):
        d = json.load(open(SPK / "profiles" / f"{stock}.json", encoding="utf-8"))
        self.info, x = d["info"], d["data"]
        self.positive = self.info["type"] == "positive"
        self.COUPLERS = self.COUPLERS_STOCK.get(stock, self.COUPLERS_POS if self.positive else self.COUPLERS_NEG)
        if not couplers or self.info.get("stage") == "printing":
            self.COUPLERS = [[0.0] * 3 for _ in range(3)]
        f = lambda v: 0.0 if v is None or v != v else 10 ** v
        self.sens = [[f(r[k]) for r in x["log_sensitivity"]] for k in range(3)]
        self.chd = [[(r[k] if r[k] is not None and r[k] == r[k] else 0.0) for k in range(3)] for r in x["channel_density"]]
        self.base = [b if b is not None and b == b else None for b in x["base_density"]]
        self.window = x.get("hanatos2025_adaptation_window_params")
        self.surface = x.get("hanatos2025_adaptation_surface_params")
        self.le = x["log_exposure"]
        mins = [min(r[k] for r in x["density_curves"]) for k in range(3)]
        self.cur = [[r[k] - mins[k] for r in x["density_curves"]] for k in range(3)]
        self.dmax = [max(c) for c in self.cur]
        # curves before the couplers act, so a grey ramp still follows the data-sheet curves
        self.cur0 = []
        for m in range(3):
            le0 = [self.le[i] - sum(self._silver(k, self.cur[k][i]) * self.COUPLERS[k][m] for k in range(3))
                   for i in range(len(self.le))]
            if any(le0[i] >= le0[i + 1] for i in range(len(le0) - 1)):
                raise RuntimeError(f"{stock}: coupler correction folds the curve of layer {m}")
            self.cur0.append([interp(e, le0, self.cur[m]) for e in self.le])

    def _silver(self, k, dens):
        return self.dmax[k] - dens if self.positive else dens

    def develop(self, log_raw):
        d = [interp(log_raw[k], self.le, self.cur[k]) for k in range(3)]
        corr = [sum(self._silver(k, d[k]) * self.COUPLERS[k][m] for k in range(3)) for m in range(3)]
        return [interp(log_raw[m] - corr[m], self.le, self.cur0[m]) for m in range(3)]

    def transmit(self, dens, light):
        out = []
        for i, l in enumerate(light):
            if self.base[i] is None:
                out.append(0.0)
            else:
                out.append(l * 10 ** -(self.base[i] + sum(self.chd[i][k] * dens[k] for k in range(3))))
        return out

    def expose(self, light):
        return [sum(l * s for l, s in zip(light, self.sens[k])) for k in range(3)]


class Chain:
    """scene spectrum -> display linear sRGB, for one film (and its paper when negative)."""

    def __init__(self, stock, adaptation=True):
        self.film = Emulsion(stock)
        self.scene = planck(5500 if self.film.info["reference_illuminant"] == "D55" else 3200)
        # spektrafilm's per-stock "sensitivity adaptation" (on by default there): a band-pass window on
        # the data-sheet sensitivities and a per-layer exposure correction that depends on chromaticity.
        # Both are that project's fitted corrections, not manufacturer data; both leave neutrals alone.
        self.surface = None
        if adaptation and self.film.window and self.film.surface:
            cu, su, ci, si = self.film.window
            w = [0.25 * (1 + math.erf((l - cu) / (su * 2 ** 0.5))) * (1 - math.erf((l - ci) / (si * 2 ** 0.5))) for l in WL]
            self.film.sens = [[a * b for a, b in zip(ch, w)] for ch in self.film.sens]
            self.surface = self.film.surface
            self.tc0 = self._tc(self.scene)
        self.view = planck(5000)
        self.view_m = to_srgb_matrix(self.view)
        self.scene_m = to_srgb_matrix(self.scene)
        grey = [0.184 * s for s in self.scene]
        self.raw_mid = self.film.expose(grey)
        self.paper = None
        if not self.film.positive:
            self.paper = Emulsion(self.film.info["target_print"])
            self.enl = [a * b for a, b in zip(planck(3400), kg3())]
            mid_d = self.film.develop([0.0, 0.0, 0.0])
            self.print_mid = self.paper.expose(self.film.transmit(mid_d, self.enl))
        self.bal = [0.0, 0.0, 0.0]  # log10 per-channel balance (paper exposure, or scan gain for slides)
        self.shift = 0.0            # log10 overall: print exposure (negative) or scene exposure (slide)

    def reference(self, refl, gain=1.0):
        return mat_vec(self.scene_m, xyz_of([gain * r * s for r, s in zip(refl, self.scene)], self.scene))

    @staticmethod
    def _tc(light):
        """CIE xy chromaticity in spektrafilm's square ("tri2quad") coordinates."""
        xyz = [sum(l * c[k] for l, c in zip(light, CMF)) for k in range(3)]
        s = max(sum(xyz), 1e-12)
        x, y = xyz[0] / s, xyz[1] / s
        return (min(1.0, max(0.0, (1 - x) ** 2)), min(1.0, max(0.0, y / max(1 - x, 1e-10))))

    def _surface_stops(self, light):
        tc = self._tc(light)
        x, y = tc[0] - self.tc0[0], tc[1] - self.tc0[1]
        terms = [x, y, x * x, y * y, x * y, x ** 3, y ** 3, x * x * y, x * y * y,
                 x ** 4, y ** 4, x ** 3 * y, x * x * y * y, x * y ** 3]
        out = []
        for k in range(3):
            z = sum(c * v for c, v in zip(self.surface[k][1:], terms))
            out.append(z / math.sqrt(1 + (z / 2.0) ** 2))
        return out

    def film_log_raw(self, refl, gain=1.0):
        light = [gain * r * s for r, s in zip(refl, self.scene)]
        raw = self.film.expose(light)
        out = [math.log10(max(raw[k] / self.raw_mid[k], 1e-10)) for k in range(3)]
        if self.surface:
            out = [v + s * math.log10(2) for v, s in zip(out, self._surface_stops(light))]
        return out

    def render(self, log_raw):
        if self.film.positive:
            dens = self.film.develop([v + self.shift for v in log_raw])
            rgb = mat_vec(self.view_m, xyz_of(self.film.transmit(dens, self.view), self.view))
            return [rgb[k] * 10 ** self.bal[k] for k in range(3)]
        dens = self.film.develop(log_raw)
        raw = self.paper.expose(self.film.transmit(dens, self.enl))
        lr = [math.log10(max(raw[k] / self.print_mid[k], 1e-10)) + self.bal[k] + self.shift for k in range(3)]
        pd = [interp(lr[k], self.paper.le, self.paper.cur[k]) for k in range(3)]
        return mat_vec(self.view_m, xyz_of(self.paper.transmit(pd, self.view), self.view))

    def calibrate(self, e_max):
        """Neutral mid-grey; black-point compensated mid-grey / clip ratio equal to the stock anchor.
        Black and clip are taken per channel, so the two ends of the grey scale are neutral too."""
        target = srgb_dec(MID_8BIT / 255)
        sign = 1.0 if self.film.positive else -1.0  # more paper exposure -> darker
        for _ in range(80):
            self.top, self.blk = self.render([e_max] * 3), self.render([-4.0] * 3)
            mid = self.display([0.0] * 3)
            mean = sum(mid) / 3
            if not self.film.positive:  # a slide is balanced by the per-channel black / clip levels
                for c in range(3):
                    self.bal[c] -= math.log10(mean / mid[c]) / 2.5
            self.shift += sign * 0.6 * math.log10(target / mean)
        self.top, self.blk = self.render([e_max] * 3), self.render([-4.0] * 3)
        mid = self.display([0.0] * 3)
        return {"mid_display": [round(v, 5) for v in mid], "target": round(target, 5),
                "print_black_8bit_before_compensation": [round(255 * srgb_enc(max(0.0, b / t_))) for b, t_ in zip(self.blk, self.top)],
                "balance_log10": [round(v, 4) for v in self.bal], "shift_log10": round(self.shift, 4)}

    def display(self, log_raw):
        """Display-linear RGB, 0 = film/print black, 1 = clip level of the M9 curve."""
        return [(v - b) / (t_ - b) for v, b, t_ in zip(self.render(log_raw), self.blk, self.top)]


# ------------------------------------------------------------------ M9 side
def stock_luts():
    import m9_gate as g
    pol = g.load_policy()
    st = g.Stock(pol)
    base = g.Base(pol["bases"][0], st.key)
    return g, pol, st, base


def read_pair(luts, p):
    v = struct.unpack_from("<18h", luts, 0xB44 + 36 * p)
    return [[v[r * 3 + c] for c in range(3)] for r in range(3)], [[v[9 + r * 3 + c] for c in range(3)] for r in range(3)]


def read_curve(luts, i):
    return list(luts[0xCF8 + i * 2048: 0xCF8 + (i + 1) * 2048])


def anchor(curve):
    return next(x for x in range(2048) if curve[x] >= MID_8BIT)


def tone_curve(chain, xg):
    """Shared curve: 11-bit linear in (mid-grey at xg) -> display linear, plus per-channel spread."""
    cal = chain.calibrate(math.log10(2047 / xg))
    lin, spread = [], 0
    for x in range(2048):
        rgb = chain.display([math.log10(max(x, 0.02) / xg)] * 3)
        lin.append(min(1.0, max(0.0, sum(rgb) / 3)))
        ch = [round(255 * srgb_enc(v)) for v in rgb]
        spread = max(spread, max(ch) - min(ch))
    lin[0] = 0.0
    for x in range(1, 2048):
        lin[x] = max(lin[x], lin[x - 1])
    lin[2047] = 1.0
    return lin, [round(255 * srgb_enc(v)) for v in lin], cal, spread


def enc8(lin, x):
    """Continuous 8-bit output of the shared curve for a (fractional) 11-bit input."""
    if x <= 0:
        return 0.0
    if x >= 2047:
        return 255.0
    i = int(x)
    return 255 * srgb_enc(lin[i] + (x - i) * (lin[i + 1] - lin[i]))


def chroma8(rgb):
    r, g_, b = [v / 255 for v in rgb]
    return math.sqrt(((r - g_) ** 2 + (g_ - b) ** 2 + (b - r) ** 2) / 2)


def gauss_newton(theta, residuals, iters=25):
    lam = 1e-2
    r = residuals(theta)
    cost = sum(v * v for v in r)
    for _ in range(iters):
        n = len(theta)
        jac = []
        for j in range(n):
            th = theta[:]
            th[j] += 1e-4
            rj = residuals(th)
            jac.append([(a - b) / 1e-4 for a, b in zip(rj, r)])
        jtj = [[sum(x * y for x, y in zip(jac[i], jac[j])) for j in range(n)] for i in range(n)]
        jtr = [sum(x * y for x, y in zip(jac[i], r)) for i in range(n)]
        improved = False
        for _try in range(8):
            a = [[jtj[i][j] + (lam * jtj[i][i] if i == j else 0) for j in range(n)] for i in range(n)]
            step = solve(a, [-v for v in jtr])
            th = [x + s for x, s in zip(theta, step)]
            r2 = residuals(th)
            c2 = sum(v * v for v in r2)
            if c2 < cost:
                theta, r, cost, lam, improved = th, r2, c2, lam / 3, True
                break
            lam *= 4
        if not improved:
            break
    return theta, cost


def fit_look(chain, lin, xg, std_pair):
    """Fit the matrices so that  curve(matrix . camera)  matches the film in 8-bit display units.
    (a) composed: one transform F on top of the stock standard pair;
    (b) pair: separate G<=R / G>R matrices, continuous at G = R."""
    m1 = [[v / 8192 for v in r] for r in std_pair[0]]
    m2 = [[v / 8192 for v in r] for r in std_pair[1]]
    i1, i2 = mat_inv(m1), mat_inv(m2)
    rows = []
    for refl in test_reflectances():
        for gain in (0.4, 0.8):
            ref = chain.reference(refl, gain)
            if min(ref) < 0.002 or max(ref) > 0.9:
                continue
            xr = [xg * v / 0.184 for v in ref]
            if max(xr) > 1900:
                continue
            film8 = [255 * srgb_enc(min(1.0, max(0.0, v))) for v in chain.display(chain.film_log_raw(refl, gain))]
            std8 = [enc8(STD_LIN[0], x) for x in xr] if STD_LIN else film8
            cam = mat_vec(i1, xr)
            if cam[1] > cam[0]:
                cam = mat_vec(i2, xr)
            sat = chroma8([255 * srgb_enc(min(1.0, v)) for v in ref])
            rows.append({"xr": xr, "cam": cam, "film8": film8, "std8": std8, "sat": sat,
                         "w": 1.0 if sat < 0.35 else 0.35})

    def pred_composed(th, row):
        f = [[th[0], th[1], 1 - th[0] - th[1]], [th[2], th[3], 1 - th[2] - th[3]], [th[4], th[5], 1 - th[4] - th[5]]]
        return [enc8(lin, v) for v in mat_vec(f, row["xr"])]

    rs = [sum(m1[c]) for c in range(3)]

    def pair_of(th):
        p1 = [[th[3 * c], th[3 * c + 1], rs[c] - th[3 * c] - th[3 * c + 1]] for c in range(3)]
        p2 = [[p1[c][0] + th[3 * c + 2], p1[c][1] - th[3 * c + 2], p1[c][2]] for c in range(3)]
        return p1, p2

    def pred_pair(th, row):
        p1, p2 = pair_of(th)
        cam = row["cam"]
        return [enc8(lin, v) for v in mat_vec(p2 if cam[1] > cam[0] else p1, cam)]

    def resid(pred):
        return lambda th: [math.sqrt(r["w"]) * (a - b) for r in rows for a, b in zip(pred(th, r), r["film8"])]

    th_c, _ = gauss_newton([1.0, 0.0, 0.0, 1.0, 0.0, 0.0], resid(pred_composed))
    f = [[th_c[0], th_c[1], 1 - th_c[0] - th_c[1]], [th_c[2], th_c[3], 1 - th_c[2] - th_c[3]],
         [th_c[4], th_c[5], 1 - th_c[4] - th_c[5]]]
    comp = (mat_mul(f, m1), mat_mul(f, m2))
    start = [v for c in range(3) for v in (comp[0][c][0], comp[0][c][1], comp[1][c][0] - comp[0][c][0])]
    th_p, _ = gauss_newton(start, resid(pred_pair))
    pair = pair_of(th_p)

    def stats(pred):
        b = {}
        for r in rows:
            k = "low" if r["sat"] < 0.15 else "mid" if r["sat"] < 0.35 else "high"
            pr = pred(r)
            s = b.setdefault(k, [0, 0.0, 0.0, 0.0, 0.0])
            s[0] += 1
            s[1] += sum((a - c) ** 2 for a, c in zip(pr, r["film8"])) / 3
            s[2] += chroma8(r["std8"])
            s[3] += chroma8(r["film8"])
            s[4] += chroma8(pr)
        return {k: {"n": s[0], "rms8": round(math.sqrt(s[1] / s[0]), 1), "chroma_film_vs_stock": round(s[3] / s[2], 3),
                    "chroma_fit_vs_stock": round(s[4] / s[2], 3)} for k, s in b.items()}

    def total(pred):
        return math.sqrt(sum(r["w"] * sum((a - c) ** 2 for a, c in zip(pred(r), r["film8"])) / 3 for r in rows)
                         / sum(r["w"] for r in rows))

    return {"n": len(rows), "F": f, "composed": comp, "pair": pair,
            "rms8_curve_only": total(lambda r: [enc8(lin, v) for v in r["xr"]]),
            "rms8_composed": total(lambda r: pred_composed(th_c, r)), "rms8_pair": total(lambda r: pred_pair(th_p, r)),
            "stats_composed": stats(lambda r: pred_composed(th_c, r)), "stats_pair": stats(lambda r: pred_pair(th_p, r))}


STD_LIN = []  # [display-linear stock standard curve], set by derive() for the saturation comparison


def quantise(pair, std_pair):
    q1 = [[round(v * 8192) for v in r] for r in pair[0]]
    q2 = [[round(v * 8192) for v in r] for r in pair[1]]
    for r in range(3):
        want = sum(std_pair[0][r])
        k = max(range(3), key=lambda c: abs(q1[r][c]))
        q1[r][k] += want - sum(q1[r])
        q2[r][2] = q1[r][2]
        q2[r][1] = q1[r][0] + q1[r][1] - q2[r][0] + (std_pair[1][r][0] + std_pair[1][r][1] - std_pair[0][r][0] - std_pair[0][r][1])
    if any(abs(v) > 32767 for m in (q1, q2) for r in m for v in r):
        raise RuntimeError("matrix coefficient outside s16")
    return q1, q2


def derive():
    _g, _pol, _st, base = stock_luts()
    luts = base.leaf("LUTS/PROCESS/LUTS")
    res = {"source": "spektrafilm profiles (CC BY-SA 4.0, Andrea Volpato); Kodak / Fujifilm data-sheets",
           "simplifications": SIMPLIFICATIONS, "looks": []}
    for look in LOOKS:
        chain = Chain(look["film"])
        entry = {**look, "name": chain.film.info["name"], "print": chain.paper.info["name"] if chain.paper else None,
                 "groups": []}
        for grp in (0, 1):
            std = read_pair(luts, 5 * grp + STD_SAT)
            std_curve = read_curve(luts, 5 * grp + STD_CON)
            xg = anchor(std_curve)
            STD_LIN[:] = [[srgb_dec(v / 255) for v in std_curve]]
            lin, curve, cal, spread = tone_curve(chain, xg)
            fit = fit_look(chain, lin, xg, std)
            plain = Chain(look["film"], adaptation=False)
            lin_p, _c, _cal, _s = tone_curve(plain, xg)
            fit_plain = fit_look(plain, lin_p, xg, std)
            # The pair fit can put very different slopes on the two sides of G = R (seen on Ektar:
            # R<-R 1.2 vs 2.2), which risks hue breaks around yellow-green for a small gain in error.
            # Always use the composed fit: one film transform on top of the stock standard pair.
            use = "composed"
            q = quantise(fit[use], std)
            xg_pull = anchor(read_curve(luts, 10 + 5 * grp + STD_CON))
            _lin2, curve_pull, _cal2, _sp2 = tone_curve(chain, xg_pull)
            entry["groups"].append({
                "group": grp, "matrix_pair_index": 5 * grp + look["sat"], "curve_index": 5 * grp + look["con"],
                "curve_index_pull": 10 + 5 * grp + look["con"], "xg": xg, "xg_pull": xg_pull,
                "matrix_q13": q, "curve": curve, "curve_pull": curve_pull, "fit_used": use, "samples": fit["n"],
                "F": [[round(v, 4) for v in r] for r in fit["F"]],
                "F_datasheet_only": [[round(v, 4) for v in r] for r in fit_plain["F"]],
                "rms_8bit_datasheet_only": round(fit_plain["rms8_composed"], 2),
                "rms_8bit": {"curve_only": round(fit["rms8_curve_only"], 2), "composed": round(fit["rms8_composed"], 2),
                             "pair": round(fit["rms8_pair"], 2)},
                "by_saturation": fit["stats_" + use],
                "calibration": cal, "channel_spread_8bit_on_grey_ramp": spread})
            g0 = entry["groups"][-1]
            print(f"{entry['name']:<20} grp{grp} xg {xg} n {fit['n']} rms8: curve only {g0['rms_8bit']['curve_only']} "
                  f"composed {g0['rms_8bit']['composed']} pair {g0['rms_8bit']['pair']} -> {use}; grey-ramp spread {spread}; "
                  f"print black before compensation {cal['print_black_8bit_before_compensation']}")
            print("   F", g0["F"])
            print("   curve", [curve[i] for i in (0, 8, 16, 64, 128, 243, 512, 1024, 1536, 2047)], "pull", [curve_pull[i] for i in (0, 64, 462, 1024, 2047)])
            print("   ", g0["by_saturation"])
        res["looks"].append(entry)
    OUT.mkdir(exist_ok=True)
    json.dump(res, open(OUT / "looks.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote", OUT / "looks.json")
    return res


def apply_looks(luts: bytes, res: dict) -> bytes:
    out = bytearray(luts)
    for look in res["looks"]:
        for grp in look["groups"]:
            q1, q2 = grp["matrix_q13"]
            flat = [v for r in q1 for v in r] + [v for r in q2 for v in r]
            struct.pack_into("<18h", out, 0xB44 + 36 * grp["matrix_pair_index"], *flat)
            for idx, key in ((grp["curve_index"], "curve"), (grp["curve_index_pull"], "curve_pull")):
                out[0xCF8 + idx * 2048: 0xCF8 + (idx + 1) * 2048] = bytes(grp[key])
    return bytes(out)


def build(out_path: Path):
    g, _pol, st, base = stock_luts()
    res = json.load(open(OUT / "looks.json", encoding="utf-8"))
    node = base.nodes["LUTS/PROCESS/LUTS"]
    new = apply_looks(base.leaf("LUTS/PROCESS/LUTS"), res)
    dec = bytearray(base.dec)
    dec[node["off"]: node["off"] + node["size"]] = new
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(g.seal_upd(bytes(dec), st.key))
    r = g.run_gate(out_path, legacy=True)
    g.write_receipt(r)
    g.print_report(r)
    if r["verdict"] != "PASS":
        out_path.unlink()
        print("门禁未通过，已删除输出文件")
        return 1
    return 0


def preview(paths, width=900):
    """Re-render stock JPEGs (standard saturation / contrast, sRGB) through each look."""
    from PIL import Image
    _g, _pol, _st, base = stock_luts()
    luts = base.leaf("LUTS/PROCESS/LUTS")
    res = json.load(open(OUT / "looks.json", encoding="utf-8"))
    (OUT / "preview").mkdir(parents=True, exist_ok=True)
    std_curve = read_curve(luts, STD_CON)
    inv = [0] * 256  # 8-bit -> 11-bit linear (inverse of the stock standard curve)
    for v in range(256):
        xs = [x for x in range(2048) if std_curve[x] == v]
        inv[v] = sum(xs) / len(xs) if xs else None
    last = 0
    for v in range(256):
        if inv[v] is None:
            inv[v] = last
        last = inv[v]
    std = read_pair(luts, STD_SAT)
    i1 = mat_inv([[v / 8192 for v in r] for r in std[0]])
    i2 = mat_inv([[v / 8192 for v in r] for r in std[1]])
    made = []
    for p in paths:
        im = Image.open(p).convert("RGB")
        im.thumbnail((width, width))
        w, h = im.size
        src = list(im.getdata())
        sheet = Image.new("RGB", (w * 2, h * 2), "white")
        sheet.paste(im, (0, 0))
        for n, look in enumerate(res["looks"]):
            grp = look["groups"][0]
            q1 = [[v / 8192 for v in r] for r in grp["matrix_q13"][0]]
            q2 = [[v / 8192 for v in r] for r in grp["matrix_q13"][1]]
            curve = grp["curve"]
            cache, out = {}, []
            for px in src:
                key = (px[0] >> 1, px[1] >> 1, px[2] >> 1)
                v = cache.get(key)
                if v is None:
                    x = (inv[px[0]], inv[px[1]], inv[px[2]])
                    cam = mat_vec(i1, x)
                    m = q1
                    if cam[1] > cam[0]:
                        cam = mat_vec(i2, x)
                        m = q2
                    y = mat_vec(m, cam)
                    v = tuple(curve[min(2047, max(0, int(c + 0.5)))] for c in y)
                    cache[key] = v
                out.append(v)
            tile = Image.new("RGB", (w, h))
            tile.putdata(out)
            sheet.paste(tile, ((n + 1) % 2 * w, (n + 1) // 2 * h))
        dst = OUT / "preview" / f"{Path(p).stem}_looks.jpg"
        sheet.save(dst, quality=90)
        made.append(dst)
        print("wrote", dst, "(左上 原厂标准 / 右上 Portra 400 / 左下 Ektar 100 / 右下 Velvia 100)")
    return made


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("derive")
    b = sub.add_parser("build")
    b.add_argument("out", type=Path)
    p = sub.add_parser("preview")
    p.add_argument("images", nargs="+", type=Path)
    a = ap.parse_args()
    if a.cmd == "derive":
        derive()
    elif a.cmd == "build":
        return build(a.out)
    else:
        preview(a.images)
    return 0


if __name__ == "__main__":
    sys.exit(main())
