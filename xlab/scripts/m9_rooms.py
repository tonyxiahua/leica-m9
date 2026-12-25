#!/usr/bin/env python3
"""Find routines of the main program (BF547) that nothing reaches any more (read only).

XLAB replaced Pro Max's INFO page, its sub-pages and its about page; what only those called is left
without a caller. This lists such routines, so that new code and data can go there.

A stretch [entry, next entry) counts as unreached when nothing outside it (and outside other unreached
stretches) refers to any address in it:
  - CALL / JUMP.L at any 2-byte position of the image (so data that looks like one counts too),
    also read with the L1 base: the bytes 0x20008..0x2733c run at 0xffa00000 and their calls wrap around
    into SDRAM (the JPEG code lives there and never runs in the emulator);
  - a 32-bit word at any 2-byte position (tables, method pointers);
  - a pair of half loads of one register that builds the address;
  - conditional jumps, JUMP.S and LSETUP found by reading each stretch instruction by instruction.
Entries are the CALL targets and pointed-at addresses of the base (Pro Max) and of the image itself.
Everything is over-counted on purpose: a false reference only hides a room.

    python3 scripts/m9_rooms.py PACKAGE.upd [--min 200]
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import bfin_disasm as dis  # noqa: E402

B, END = 0x20000, 0x1056A8
L1_SRC, L1_END, L1_DST = 0x20008, 0x2733C, 0xFFA00000
CODE_LO, CODE_HI = 0x2C0C0, 0xE3000


def far_targets(img: bytes) -> dict:
    """target -> [pc] for every CALL / JUMP.L pattern, file base and L1 base"""
    out = {}
    for o in range(0, len(img) - 3, 2):
        w0, w1 = struct.unpack_from("<HH", img, o)
        if w0 & 0xFE00 == 0xE200:
            off = ((w0 & 0xFF) << 16) | w1
            off = (off - (1 << 24) if off & 0x800000 else off) * 2
            pc = B + o
            out.setdefault(pc + off, []).append(pc)
            if L1_SRC <= pc < L1_END:
                out.setdefault((L1_DST + pc - L1_SRC + off) & 0xFFFFFFFF, []).append(pc)
    return out


def call_targets(img: bytes) -> set:
    out = set()
    for o in range(0, len(img) - 3, 2):
        w0, w1 = struct.unpack_from("<HH", img, o)
        if w0 & 0xFF00 == 0xE300:
            off = ((w0 & 0xFF) << 16) | w1
            off = (off - (1 << 24) if off & 0x800000 else off) * 2
            for pc in [B + o] + ([L1_DST + B + o - L1_SRC] if L1_SRC <= B + o < L1_END else []):
                t = (pc + off) & 0xFFFFFFFF
                if CODE_LO <= t < CODE_HI:
                    out.add(t)
    return out


def word_values(img: bytes) -> dict:
    out = {}
    for o in range(0, len(img) - 3, 2):
        v = struct.unpack_from("<I", img, o)[0]
        if CODE_LO <= v < CODE_HI:
            out.setdefault(v, []).append(B + o)
    return out


def imm_values(img: bytes) -> dict:
    """value -> [pc] for a low-half and a high-half load of one register at most 24 bytes apart"""
    out, last = {}, {}
    for o in range(0, len(img) - 3, 2):
        w0, w1 = struct.unpack_from("<HH", img, o)
        if w0 & 0xFF00 == 0xE100:
            reg, high = w0 & 0x1F, bool(w0 & 0x40)
            for pc, h, v in last.get(reg, []):
                if h != high and B + o - pc <= 24:
                    val = (w1 << 16 | v) if high else (v << 16 | w1)
                    if CODE_LO <= val < CODE_HI:
                        out.setdefault(val, []).append(B + o)
            last[reg] = [x for x in last.get(reg, []) if B + o - x[0] <= 24] + [(B + o, high, w1)]
    return out


def near_targets(img: bytes, lo: int, hi: int) -> list:
    """(pc, target) of the short jumps and loops of [lo, hi), read instruction by instruction from lo"""
    out, o = [], lo - B
    while o < hi - B:
        n, _text, info = dis.disasm_one(img, o, B)
        if "target" in info and n == 2:
            out.append((B + o, info["target"]))
        w0 = struct.unpack_from("<H", img, o)[0]
        if n == 4 and w0 & 0xFF80 == 0xE080:                       # LSETUP: start and end of the loop
            w1 = struct.unpack_from("<H", img, o + 2)[0]
            out.append((B + o, B + o + (w0 & 0xF) * 2)); out.append((B + o, B + o + (w1 & 0x3FF) * 2))
        o += max(n, 2)
    return out


def rooms(img: bytes, base: bytes, least: int = 200) -> list:
    far, words, imms = far_targets(img), word_values(img), imm_values(img)
    entries = sorted(call_targets(img) | call_targets(base) | {v for v in words if v % 2 == 0} | {v for v in word_values(base) if v % 2 == 0}
                     | {t for t in far if CODE_LO <= t < CODE_HI} | {CODE_LO, CODE_HI})
    segs = list(zip(entries, entries[1:]))
    refs = {}                                                       # target -> [source pc]
    for src in (far, words, imms):
        for t, pcs in src.items():
            if CODE_LO <= t < CODE_HI:
                refs.setdefault(t, []).extend(pcs)
    for lo, hi in segs:
        for pc, t in near_targets(img, lo, hi):
            if CODE_LO <= t < CODE_HI and not lo <= t < hi:
                refs.setdefault(t, []).append(pc)
    import bisect
    targets = sorted(refs)
    dead = set()

    def seg_of(pc):
        i = bisect.bisect_right(entries, pc) - 1
        return i if 0 <= i < len(segs) else None

    changed = True
    while changed:
        changed = False
        for i, (lo, hi) in enumerate(segs):
            if i in dead:
                continue
            a, b = bisect.bisect_left(targets, lo), bisect.bisect_left(targets, hi)
            alive = False
            for t in targets[a:b]:
                for pc in refs[t]:
                    if lo <= pc < hi:
                        continue
                    if seg_of(pc) in dead:
                        continue
                    alive = True; break
                if alive:
                    break
            if not alive:
                dead.add(i); changed = True
    runs, cur = [], None
    for i in sorted(dead):
        lo, hi = segs[i]
        if cur and cur[1] == lo:
            cur[1] = hi
        else:
            cur = [lo, hi]; runs.append(cur)
    return [(lo, hi) for lo, hi in runs if hi - lo >= least]


def room_refs(img: bytes, lo: int, hi: int) -> list:
    """(pc, target, kind) of everything outside [lo, hi) that refers into it. Words are looked for at every byte."""
    out = []
    for t, pcs in far_targets(img).items():
        out += [(pc, t, "far") for pc in pcs if lo <= t < hi and not lo <= pc < hi]
    for o in range(len(img) - 3):
        v = struct.unpack_from("<I", img, o)[0]
        if lo <= v < hi and v % 2 == 0 and not lo <= B + o < hi:     # an instruction starts at an even address
            out.append((B + o, v, "word"))
    for t, pcs in imm_values(img).items():
        out += [(pc, t, "halves") for pc in pcs if lo <= t < hi and not lo <= pc < hi]
    # short jumps: read the routines around the room from their entries (CALL targets), 4 KB each way
    entries = sorted(e for e in call_targets(img) | {lo, hi} if lo - 0x1100 <= e <= hi + 0x1100)
    for a, b in zip(entries, entries[1:]):
        if lo <= a < hi:
            continue
        out += [(pc, t, "near") for pc, t in near_targets(img, a, b) if lo <= t < hi]
    return out


def main() -> int:
    import m9_base12 as mb
    import m9_gate as g
    ap = argparse.ArgumentParser()
    ap.add_argument("package"); ap.add_argument("--min", type=int, default=200)
    a = ap.parse_args()
    pol = g.load_policy(); st = g.Stock(pol)
    dec, nodes = g.open_upd(Path(a.package).read_bytes(), st.key)
    img = g.blob(dec, nodes["BF547"])
    mb.BASE_ID = mb.BASE_IDS["v1.3"]
    base = mb.base_bf547()
    total = 0
    for lo, hi in rooms(img, base, a.min):
        same = img[lo - B:hi - B] == base[lo - B:hi - B]
        print(f"{lo:#x}..{hi:#x}  {hi - lo:6d} bytes  {'as in Pro Max v1.3' if same else 'changed by XLAB'}")
        total += hi - lo
    print(f"{total} bytes in all")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
