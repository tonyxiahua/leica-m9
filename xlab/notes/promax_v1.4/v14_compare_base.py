#!/usr/bin/env python3
"""v1.4's colour data, fonts and main program against v1.3's, with XLAB's places in view. Reads only.

    python3 notes/promax_v1.4/v14_compare_base.py
"""
import struct, sys
from pathlib import Path
LAB = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(LAB / "scripts"))
import m9_gate as g
import m9_v20_looks as lk
import m9_v20_font as vf
import m9_v20
import m9_rooms

pol = g.load_policy(); st = g.Stock(pol)
dec, nodes = g.open_upd((LAB / "bases/promax_v1.4/M9-2_014.UPD").read_bytes(), st.key)
b13 = g.Base([b for b in pol["bases"] if b["id"] == "promax_v1.3"][0], st.key)
new = lambda p: g.blob(dec, nodes[p])

def runs(a, b, gap=16):
    out = []
    for i in range(min(len(a), len(b))):
        if a[i] != b[i]:
            if out and i - out[-1][1] <= gap: out[-1][1] = i + 1
            else: out.append([i, i + 1])
    return out

print("== LUTS/PROCESS/LUTS")
a, b = b13.leaf("LUTS/PROCESS/LUTS"), new("LUTS/PROCESS/LUTS")
print("size", len(a), "->", len(b), "| header v1.3", struct.unpack_from("<13I", a, 0), "| v1.4", struct.unpack_from("<13I", b, 0))
r = runs(a, b)
print("differing stretches within the first", len(a), "bytes:", len(r), "bytes:", sum(1 for i in range(len(a)) if a[i] != b[i]))
for lo, hi in r[:40]:
    print("  ", hex(lo), hi - lo)
own = bytearray(len(a))
for lo, hi, _w in lk.spans(): own[lo:hi] = b"\1" * (hi - lo)
print("XLAB's look places: bytes that differ between v1.3 and v1.4 there:", sum(1 for i in range(len(a)) if own[i] and a[i] != b[i]), "of", sum(own))
print("look 2 (800T) places differ:", any(a[i] != b[i] for i in range(lk.PLACES[1], lk.PLACES[1] + lk.FIXLEN)))

print("== GUI/FONT1 and GUI/FONT2")
for leaf in ("GUI/FONT1", "GUI/FONT2"):
    fa, fb = b13.leaf(leaf), new(leaf)
    ta, ea = vf.entries(fa); tb, eb = vf.entries(fb)
    print(leaf, "table offset", hex(ta), "->", hex(tb), "| code points", len(ea), "->", len(eb))
    drawn = lambda e: bool((e[2] and e[3]) or e[5])
    newly = [cp for cp in range(min(len(ea), len(eb))) if not drawn(ea[cp]) and drawn(eb[cp])]
    gone = [cp for cp in range(min(len(ea), len(eb))) if drawn(ea[cp]) and not drawn(eb[cp])]
    def pic(f, e):
        x, y, w, h, adv, aa, bmp = e
        p = f[bmp:bmp + ((w + 7) // 8) * h] if w and h else b""
        q = f[aa:aa + 4 + f[aa + 2] * f[aa + 3]] if aa else b""
        return (x, y, w, h, adv, p, q)
    changed = [cp for cp in range(min(len(ea), len(eb))) if drawn(ea[cp]) and drawn(eb[cp]) and pic(fa, ea[cp]) != pic(fb, eb[cp])]
    def blocks(cps):
        out = []
        for cp in cps:
            if out and cp - out[-1][1] <= 1: out[-1][1] = cp
            else: out.append([cp, cp])
        return [(hex(x), hex(y), y - x + 1) for x, y in out]
    print("  drawn in both, picture or metrics changed:", len(changed), blocks(changed)[:14])
    print("  newly drawn code points:", len(newly), blocks(newly)[:14])
    print("  no longer drawn:", len(gone), blocks(gone)[:8])
    adv = sum(1 for cp in changed if ea[cp][4] != eb[cp][4])
    print("  of the changed ones, advance width changed:", adv, "| space U+0020 advance:", ea[0x20][4], "->", eb[0x20][4])
    ua, ub = vf.used_map(fa), vf.used_map(fb)
    print("  picture area bytes not read by any entry:", ua.count(0), "->", ub.count(0), "| free runs of 64+ bytes:", len(vf.free_runs(ua, 64)), "->", len(vf.free_runs(ub, 64)))
    blank = lambda ents: [cp for cp in range(vf.FIRST_CP, len(ents)) if ents[cp][2] == 0 and ents[cp][3] == 0 and ents[cp][5] == 0]
    print("  blank code points from", hex(vf.FIRST_CP), ":", len(blank(ea)), "->", len(blank(eb)), "| first ones in v1.4:", [hex(x) for x in blank(eb)[:4]])
    if leaf == "GUI/FONT1":
        try:
            out = vf.apply(fb)
            print("  XLAB 20's own font step on v1.4's FONT1: fits;", len(out[1]) if isinstance(out, tuple) and len(out) > 1 and hasattr(out[1], "__len__") else "", "check_font errors:", vf.check_font(out[0], fb)[:2])
        except Exception as e:
            print("  XLAB 20's own font step on v1.4's FONT1 fails:", type(e).__name__, str(e)[:200])

print("== BF547: XLAB 20's rooms in v1.4")
ia, ib = b13.leaf("BF547"), new("BF547")
B = m9_v20.B
for name, (lo, hi) in [("C1", m9_v20.C1), ("C2", m9_v20.C2)] + [(f"D{i+1}", r) for i, r in enumerate(m9_v20.DATA_ROOMS)]:
    ch = runs(ia[lo - B:hi - B], ib[lo - B:hi - B], 4)
    refs = m9_rooms.room_refs(ib, lo, hi)
    print(f"  {name} {lo:#x}..{hi:#x} ({hi - lo} B): v1.4 writes {sum(y - x for x, y in ch)} B at {[(hex(lo + x), y - x) for x, y in ch]}; referred to in v1.4: {len(refs)} {[(hex(a), hex(t), k) for a, t, k in refs[:3]]}")
print("== free rooms (routines nothing reaches), 200+ bytes: Leica's stock as base")
for label, img in (("v1.3", ia), ("v1.4", ib)):
    rs = m9_rooms.rooms(img, st.leaf("BF547"))
    tot = sum(r[1] - r[0] if isinstance(r, (list, tuple)) else 0 for r in rs)
    print(f"  {label}: {len(rs)} rooms, {tot} bytes; largest: {sorted(((r[1] - r[0]), hex(r[0])) for r in rs)[-6:]}")
