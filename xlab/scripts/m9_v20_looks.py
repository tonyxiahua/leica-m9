#!/usr/bin/env python3
"""XLAB 20: four film looks (two Kodak Vision3, two Fujifilm), written into the colour data file of Pro Max v1.3 (LUTS/PROCESS/LUTS).

Pro Max v1.3 keeps a film look as data only (upstream tools/filmlook.py, lookfix.py, looklat.py, hlknee78.py):
    two tone tables u8[2048]        table 60 + 2 (look - 1) for the normal ISO family, + 1 for PULL 80
    matrix pairs (Q13)              entry 13 + (look - 1) for sRGB, 5 entries later for Adobe RGB
    a correction table              9 x 13 x 13 nodes u32, 6084 bytes, at PLACES[look - 1]
It has five look values. Its menu offers two (5 = 5207, 2 = 800T); the tables of 1, 3 and 4 (upstream's 5207+, STV MCY,
500T, taken out of the menu in its steps 67, 73, 80) are still in the file, unused.

XLAB 20 writes   1 = Pro 400H   5 = 5207 (250D)   3 = X-TRA 400   4 = 5219 (500T)   and leaves 2 = 800T as it is.
(Until 2026-12-23 evening values 1 and 3 held Vision3 5203 and 5213; the owner had them replaced by the two Fujifilm stocks.)
The looks come from film_looks/vision3.json (scripts/m9_vision3.py) and film_looks/fuji.json (scripts/m9_fuji.py); both are
CC BY-SA 4.0, derived from spektrafilm's profiles.
The file keeps its size; no byte outside the places of looks 1, 3, 4, 5 changes (spans()).

How a look's curve is stored (the image chip gets highlight-folded data when a look is on):
    stored = remap(curve(t))        curve: upstream step 59 (one more stop above white, a toe that keeps the stops apart)
                                    remap: upstream step 78 (the fold starts at 0.6 of white, 1.5 x white lands on white)
    PULL 80:  the same for pull(t)  pull: the look seen through the stock curve of that ISO family
Upstream's curve() also lifts the deepest shadows of its own looks by up to 7 levels; these four looks are stored
without that lift. Up to 0.42 of white a stored table is the look's own curve; above it the curve bends so that white
lands 9 levels under the table's top and 1.5 x white on the top (what the camera does for every look).
selftest() rebuilds upstream's own tables 64..67 of the base from its published curves, byte for byte.

    python3 scripts/m9_v20_looks.py            # self-test, then what would be written
"""
from __future__ import annotations

import bisect
import json
import math
import struct
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))

DATA = LAB / "film_looks" / "vision3.json"
DATA_FUJI = LAB / "film_looks" / "fuji.json"
# (file, name in the file) -> look value
SOURCES = {(DATA_FUJI, "400H"): 1, (DATA, "5207"): 5, (DATA_FUJI, "XTRA400"): 3, (DATA, "5219"): 4}
import m9_v20_edition as _ed  # noqa: E402
if _ed.THIS:                                                     # an edition: another set of four looks (m9_v20_edition.py)
    SOURCES = {(LAB / "film_looks" / l["file"], l["look"]): v for l, v in zip(_ed.THIS["looks"], _ed.VALUES)}
LOOK_OF = {name: look for (_f, name), look in SOURCES.items()}
LOOKS = sorted(LOOK_OF.values())
SIZE = 565005
SIZE14 = 566032                                                  # Pro Max v1.4: 1027 bytes more at the end, other tables changed;
#                                                                  header, PLACE_LIST and every byte of spans() as in v1.3 (2026-12-26)
TABS, MATS = 0x648C0, 0xB44                                      # header words 1 and 2
LOOK_T, LOOK_M, NLOOK = 60, 13, 5
PLACES = [0x5000, 0x66F4, 0x7DE8, 0x94DC, 0x878C0]               # correction tables of looks 1..5 (BF547: PLACE_LIST)
PLACE_LIST = 0x4A940
NY, NC = 9, 13
FIXLEN, SHARE = NY * NC * NC * 4, 4 * NC * 4                     # 6084; neighbours in the hole share 208 bytes
TOADOBE = [[.7152, .2848, 0], [0, 1, 0], [0, .0412, .9588]]
KNEE51, KNEE78, W = (6553, 13107, 11469, 17875), (9830, 9830, 13106, 17526), 0x3FFF
X0, D = .42, 9
TOE = ((-12, 0), (-10, 1), (-9, 2), (-8, 4), (-7, 7), (-6, 7), (-5, 4), (-4, 1.5), (-3, 0))
PAIR_STEP = 64                                                   # the two matrices of a pair may differ by this much at G = R (of 8192)


# ------------------------------------------------------------------ the stored form of a curve
def knee(kc, x):
    k1, c1, k2, c2 = kc
    y = x - (((x - k1) * c1) >> 15) if x > k1 else x
    return y - (((y - k2) * c2) >> 15) if y > k2 else y


def interp(x, xp, fp):
    """numpy.interp for increasing xp (equal neighbours: the later one counts)"""
    if x <= xp[0]:
        return fp[0]
    if x >= xp[-1]:
        return fp[-1]
    j = bisect.bisect_right(xp, x) - 1
    if xp[j + 1] == xp[j]:
        return fp[j]
    return fp[j] + (x - xp[j]) * (fp[j + 1] - fp[j]) / (xp[j + 1] - xp[j])


_V = list(range(2 * W + 1))
_K51 = [knee(KNEE51, a) for a in _V]
_K78 = [knee(KNEE78, a) for a in _V]
_IDX = list(range(2048))
_TOE_X, _TOE_Y = [p[0] for p in TOE], [p[1] for p in TOE]


def curve(t, toe=True):
    """upstream looklat.curve: a look's table for highlight-folded data (fold of step 51). toe: upstream's lift of the
    deepest shadows (at most 7 levels, 10 to 3 stops under white), which it gives every look of its own."""
    n = len(t) - 1
    pad = [t[0]] * 8 + list(t) + [t[-1]] * 8
    sm = [sum(pad[i:i + 17]) / 17 for i in range(n + 1)]
    T = lambda x: interp(x * n, _IDX, sm)
    white = t[-1]
    xs, ys = [X0, 1., 2.], [T(X0), white - D, white]
    m0 = (T(X0 + .02) - T(X0 - .02)) / .04
    dl = [(ys[1] - ys[0]) / (xs[1] - xs[0]), (ys[2] - ys[1]) / (xs[2] - xs[1])]
    m1 = 3 * dl[0] * dl[1] / (dl[0] + 2 * dl[1]) if min(dl) > 0 else 0.
    m = [min(m0, 3 * dl[0]), m1, 0.]
    out = []
    for i in range(n + 1):
        x = interp(i / n * W, _K51, _V) / W
        if x > X0:
            j = min(1, max(0, bisect.bisect_right(xs, x) - 1)); h = xs[j + 1] - xs[j]; s = (x - xs[j]) / h
            o = (ys[j] * (2 * s**3 - 3 * s**2 + 1) + h * m[j] * (s**3 - 2 * s * s + s)
                 + ys[j + 1] * (3 * s * s - 2 * s**3) + h * m[j + 1] * (s**3 - s * s))
        else:
            o = interp(x * n, _IDX, t)
        out.append(o + (interp(math.log2(max(i, .01) / n), _TOE_X, _TOE_Y) if toe else 0))
    r, top = [], 0
    for o in out:
        top = max(top, min(255, max(0, round(o)))); r.append(top)
    r[0] = t[0]
    return r


def remap(t):
    """upstream hlknee78.remap: the same picture with the gentler fold of step 78"""
    n = len(t) - 1
    return [round(interp(knee(KNEE51, round(interp(i / n * W, _K78, _V))) / W * n, _IDX, t)) for i in range(n + 1)]


def pull(look, t0, t1):
    """upstream filmlook.pull: the look for the PULL 80 family; t0 / t1 = the stock standard tables of the two families"""
    def smooth(t):
        run, top = [], 0
        for v in t:
            top = max(top, v); run.append(top)
        lv = sorted(set(run))
        c = []
        for l in lv:
            xs = [i for i, v in enumerate(run) if v == l]
            c.append(sum(xs) / len(xs))
        c[0] = 0
        c[-1] = min(i for i, v in enumerate(run) if v == lv[-1])
        return c, lv
    c0, l0 = smooth(t0); c1, l1 = smooth(t1)
    out = []
    for i in range(2048):
        veq = interp(interp(i, c1, l1), l0, c0)
        out.append(min(255, max(0, round(interp(veq, _IDX, look)))))
    return out


def table(luts: bytes, i: int) -> list:
    return list(luts[TABS + 2048 * i:TABS + 2048 * (i + 1)])


def stored_tables(luts: bytes, t: list, toe: bool = False) -> tuple[bytes, bytes]:
    """a look's curve on plain scene values -> its two tables as the camera keeps them.
    XLAB 20's looks get no shadow lift (the owner, 2026-12-23: the looks as the data sheets give them)."""
    return bytes(remap(curve(t, toe))), bytes(remap(curve(pull(t, table(luts, 2), table(luts, 12)), toe)))


def adobe(mat):
    return [[round(sum(TOADOBE[i][k] * mat[k][j] for k in range(3))) for j in range(3)] for i in range(3)]


# ------------------------------------------------------------------ the file
def header_ok(luts: bytes) -> bool:
    h = struct.unpack_from("<13I", luts, 0)
    return len(luts) in (SIZE, SIZE14) and h[1] == TABS and h[2] == MATS


def spans() -> list[tuple[int, int, str]]:
    """the bytes XLAB 20 may write: (from, to, what); everything else is the base's"""
    out = []
    for look in LOOKS:
        i = LOOK_T + 2 * (look - 1)
        out.append((TABS + 2048 * i, TABS + 2048 * (i + 2), f"tone tables {i}, {i + 1} (look {look})"))
        for cs in (0, 1):
            o = MATS + 36 * (LOOK_M + look - 1 + NLOOK * cs)
            out.append((o, o + 36, f"matrix pair {LOOK_M + look - 1 + NLOOK * cs} (look {look})"))
    # look 2 (800T) lies between looks 1 and 3 and shares 208 bytes with each: those stay
    out.append((PLACES[0], PLACES[1], "correction table of look 1, without the 208 bytes it shares with 800T"))
    out.append((PLACES[1] + FIXLEN, PLACES[3] + FIXLEN, "correction tables of looks 3 and 4, without the 208 bytes shared with 800T"))
    out.append((PLACES[4], PLACES[4] + FIXLEN, "correction table of look 5"))
    return sorted(out)


def read_pair(luts: bytes, entry: int):
    v = struct.unpack_from("<18h", luts, MATS + 36 * entry)
    return [list(v[0:3]), list(v[3:6]), list(v[6:9])], [list(v[9:12]), list(v[12:15]), list(v[15:18])]


def load() -> dict:
    """look value -> {name, m, t, fix}"""
    out = {}
    for path in sorted({f for f, _n in SOURCES}):
        d = json.load(open(path, encoding="utf-8"))
        assert d["grid"] == [NY, NC, NC]
        for l in d["looks"]:
            if (path, l["name"]) not in SOURCES:
                continue
            fix = bytes.fromhex(l["fix"])
            assert len(l["t"]) == 2048 and len(fix) == FIXLEN and all(b >= a for a, b in zip(l["t"], l["t"][1:]))
            out[SOURCES[(path, l["name"])]] = {"name": l["name"], "m": l["m"], "t": l["t"], "fix": fix}
    assert sorted(out) == LOOKS
    return out


def apply(luts: bytes, looks: dict | None = None) -> bytes:
    """the base's colour data file -> the same file with XLAB 20's four looks"""
    assert header_ok(luts), "not the colour data file of Pro Max v1.3"
    looks = looks or load()
    out = bytearray(luts)
    for look, l in looks.items():
        i = LOOK_T + 2 * (look - 1)
        t0, t1 = stored_tables(luts, l["t"])
        out[TABS + 2048 * i:TABS + 2048 * (i + 2)] = t0 + t1
        for cs, pair in ((0, l["m"]), (1, [adobe(m) for m in l["m"]])):
            struct.pack_into("<18h", out, MATS + 36 * (LOOK_M + look - 1 + NLOOK * cs), *[v for m in pair for r in m for v in r])
    f = {k: l["fix"] for k, l in looks.items()}
    out[PLACES[0]:PLACES[1]] = f[1][:FIXLEN - SHARE]                          # its last 208 bytes are 800T's first
    out[PLACES[1] + FIXLEN:PLACES[3]] = f[3][SHARE:FIXLEN - SHARE]            # its first 208 are 800T's last, its last 208 look 4's first
    out[PLACES[3]:PLACES[3] + FIXLEN] = f[4]
    out[PLACES[4]:PLACES[4] + FIXLEN] = f[5]
    assert len(out) == len(luts)
    errs = check_luts(bytes(out), luts)
    assert not errs, errs
    return bytes(out)


def thumb_mats(luts: bytes) -> bytes:
    """the main program's copy for the small picture (upstream lk_mats10): the mean of each pair, 5 sRGB then 5 Adobe RGB"""
    out = b""
    for e in range(2 * NLOOK):
        a, b = read_pair(luts, LOOK_M + e)
        out += struct.pack("<9h", *[(x + y) // 2 for ra, rb in zip(a, b) for x, y in zip(ra, rb)])
    return out


# ------------------------------------------------------------------ the gate's rule
def check_luts(new: bytes, ref: bytes) -> list[str]:
    """[] if `new` is the base's file with nothing but well-formed film looks in the places of looks 1, 3, 4, 5"""
    if not header_ok(ref):
        return ["参照的色彩数据文件不是 Pro Max v1.3 的版式"]
    if len(new) != len(ref):
        return [f"色彩数据文件大小 {len(new)} ≠ 基础包的 {len(ref)}"]
    errs = []
    ok = spans()
    bad = [i for i in range(len(ref)) if new[i] != ref[i] and not any(lo <= i < hi for lo, hi, _w in ok)]
    if bad:
        errs.append(f"有 {len(bad)} 个字节改在四款胶片风格的位置之外（第一处 {bad[0]:#x}）：别的色彩数据、800T、高光和锐化的表都不许动")
    for look in range(1, NLOOK + 1):
        for fam in (0, 1):
            t = table(new, LOOK_T + 2 * (look - 1) + fam)
            if any(b < a for a, b in zip(t, t[1:])):
                errs.append(f"风格 {look} 的影调表 {LOOK_T + 2 * (look - 1) + fam} 不是单调上升")
        for cs in (0, 1):
            e = LOOK_M + look - 1 + NLOOK * cs
            a, b = read_pair(new, e)
            for mat in (a, b):
                for r in mat:
                    if sum(v for v in r if v > 0) >= 32768:
                        errs.append(f"矩阵 {e} 一行的正系数之和 {sum(v for v in r if v > 0)} 会溢出（上限 32767）")
            for ra, rb in zip(a, b):
                if abs(ra[0] + ra[1] - rb[0] - rb[1]) > PAIR_STEP or abs(ra[2] - rb[2]) > PAIR_STEP:
                    errs.append(f"矩阵 {e} 的两个矩阵在 G = R 处接不上（差超过 {PAIR_STEP} / 8192）")
        words = struct.unpack_from(f"<{FIXLEN // 4}I", new, PLACES[look - 1])
        if any(w & ~(63 << 22 | 127 << 11 | 127) for w in words):
            errs.append(f"风格 {look} 的颜色修正表里有超出三个字段的位")
    return errs


# ------------------------------------------------------------------ checks of this script
def selftest(luts: bytes) -> list[str]:
    """upstream's published curves of STV MCY and 500T -> the base's tables 64..67, with the code above"""
    tools = next(d for d in (LAB.parent / "tools", LAB / "repo" / "leica-m9" / "tools") if (d / "filmlooks.json").exists())
    src = json.load(open(tools / "filmlooks.json", encoding="utf-8"))
    out = []
    for li, look in ((2, 3), (3, 4)):
        assert src[li]["name"] == ("STV MCY", "500T")[li - 2]
        made = stored_tables(luts, src[li]["t"], toe=True)
        for fam in (0, 1):
            i = LOOK_T + 2 * (look - 1) + fam
            have = bytes(table(luts, i))
            same = sum(a == b for a, b in zip(made[fam], have))
            out.append(f"table {i} ({src[li]['name']}, family {fam}): {same} of 2048 bytes as in the base")
            assert made[fam] == have, out[-1]
    return out


def base_luts() -> bytes:
    import m9_gate as g
    pol = g.load_policy(); st = g.Stock(pol)
    info = next(b for b in pol["bases"] if b["id"] == "promax_v1.3")
    return g.Base(info, st.key).leaf("LUTS/PROCESS/LUTS")


if __name__ == "__main__":
    base = base_luts()
    for line in selftest(base):
        print(line)
    new = apply(base)
    diff = [i for i in range(len(base)) if base[i] != new[i]]
    print(f"{len(diff)} bytes differ from the base, all inside:")
    for lo, hi, what in spans():
        print(f"  {lo:#8x}..{hi:#8x}  {sum(1 for i in diff if lo <= i < hi):5d} of {hi - lo:5d}  {what}")
    import hashlib
    print("sha256", hashlib.sha256(new).hexdigest())
