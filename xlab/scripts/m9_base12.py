#!/usr/bin/env python3
"""XLAB on Pro Max v1.2 (XLAB 14 on): where XLAB's main-program patches go in v1.2, and what v1.2 must
hold for them. The XLAB scripts were written for Pro Max v1.0; configure() points them at v1.2.

    python3 scripts/m9_base12.py          # checks the registered v1.2 base and prints the layout

Pro Max v1.2 (LiJianle/leica-m9, M9-2_012.UPD, rebuilt here from the official 1.216 with its
mods/m9-plus/mod-menu41.json; same SHA-256 as its release) differs from v1.0 where XLAB worked in three ways
(static reading, 2026-12-14):

1. Its INFO page has "Custom INFO" (its step 31): the page's method table points draw / key / hide at its
   own code (0xcc9f0 / 0xcabac / 0xcca66). That draw calls Pro Max's info_draw 0x2a336 first and then, for a
   card that shows another item or is selected, its card routine 0xd4d30, which calls ifit 0x2a0d8 and
   iwrap 0x2a192. XLAB's dot-matrix page replaces 0x2a00c..0x2a986 as a whole (ifit and iwrap included)
   and keeps its own layout, so XLAB puts the three slots back to the values they have in v1.0
   (0x2a336, the stock 0x4f028, the stock 0x4f060; Pro Max documents these as "orig"). Then nothing
   reaches 0xcc9f0, 0xcabac, 0xcca66 or 0xd4d30 any more: each is referred to only by the slot / the
   one call checked below. The MENU row of that feature is taken out by m9_menu_order (see there).
   The rest of step 31 stays: its menu, popup, value and settings-record hooks pass everything that is
   not its own row on to the previous handlers, and its settings record entry is still written.
2. The free code space XLAB used behind Pro Max's step 26 (0x50f1c..0x51140) holds Pro Max's steps 36,
   39 and 40 now. XLAB's iso_fmt and the first part of the exposure indicator move to Pro Max's
   scheme-24 INFO draw routine 0x27606..0x279e2: it has not been called since Pro Max's step 5 (its
   docs: "方案 24 的代码还在，但不再被调用"); check() makes sure no jump, call, pointer or
   immediate-value pair in v1.2 refers into it. The other part of the indicator stays at 0x4a8b0.
3. XLAB's INFO page calls the translator tr 0x50dcc itself (unchanged in v1.2), so the 16-byte stub and the
   twelve redirected calls of v1.0 are left out (they lay in the scheme-24 routine and in info_draw, both
   replaced now). The title keys stay at 0x28286.. (in v1.2 only those two routines refer to the strings).

Pro Max v1.3 (M9-2_013.UPD, its steps 42-87; XLAB 15 on) keeps all of the above byte for byte: the INFO
slots, the custom-INFO entry points, the card routine and its callers, the scheme-24 routine and the
title strings are the same, and check() passes on it (static reading of its mods/m9-plus/mod-menu87.json,
2026-12-20). One thing moved: its step 49 put new code into 0x4a8b0..0x4a9aa and calls it from 0x368dc and
0xc9bb2, so the second part of the exposure indicator cannot stay there. It goes into the scheme-24 room
behind the first part (0x27804..0x279e2, 478 bytes for its 326). configure("v1.3") sets that up.

Pro Max v1.4 (M9-2_014.UPD, its steps 88-141; XLAB 22 on) keeps the scheme-24 room, the custom-INFO draw, key
and hide routines, the card routine and the title strings byte for byte (2026-12-26, read from the release).
What changed: the INFO page's three method slots now hold the routines of its DELETE quick panel (step 92:
pn_draw 0xc20ec, pn_key 0x9fa62, pn_hide 0x36988). The panel lives on the INFO page object; when it is not
open, those routines leave for the custom-INFO routines with a JUMP.L: one for draw (0xc20fc), three for key
(0x8dc0a, 0x9faa2, 0xcae34), two for hide (0x36998, 0x369b6). XLAB 22 keeps the panel, so it leaves the slots
alone and points those six jumps at what XLAB put into the slots on v1.3: its own draw 0x2a336, the stock key
handler 0x4f028 and the stock hide 0x4f060. After that nothing reaches 0xcc9f0, 0xcabac or 0xcca66, as on
v1.3. configure("v1.4") is configure("v1.3") plus that; check(img, "v1.4") is the check for it.
"""
from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

B = 0x20000
BASE_ID = "promax_v1.2"
BASE_IDS = {"v1.2": "promax_v1.2", "v1.3": "promax_v1.3", "v1.4": "promax_v1.4"}
R2_V13_SHA = "d55fa156"                        # v1.3 bytes at 0x27804..0x279e2 (the scheme-24 routine's tail)
OLD_INFO, OLD_INFO_END = 0x27606, 0x279E2      # scheme-24 INFO draw; 0x279e2 starts another function (live)
OLD_INFO_SHA = "c66978e0"                      # first 8 digits of the SHA-256 of those bytes in v1.2
CODE_ORG = 0x27608                             # XLAB code starts here (4-aligned, behind the routine's first push)
INFO_SLOTS = [(0xFCD08, 0xCC9F0, 0x2A336, "draw"), (0xFCD0C, 0xCABAC, 0x4F028, "key"), (0xFCD20, 0xCCA66, 0x4F060, "hide")]
IC_DRAW, IC_DRAW_END = 0xCC9F0, 0xCCA66        # Pro Max's INFO draw (custom cards)
CARD = 0xD4D30                                 # its card routine, called from IC_DRAW only
DEAD_CALLERS = {0xCC9F8: 0x2A336, 0xD4EA4: 0x2A192, 0xD4EA8: 0x2A0D8}   # calls into 0x2a00c..0x2a986, unreachable
# Pro Max v1.4: the slots hold the DELETE panel's routines; these JUMP.L leave them for the custom-INFO routines
PANEL_SLOTS = [(0xFCD08, 0xC20EC, "draw"), (0xFCD0C, 0x9FA62, "key"), (0xFCD20, 0x36988, "hide")]
INFO_JUMPS = [(0xC20FC, 0xCC9F0, 0x2A336, "draw"), (0x8DC0A, 0xCABAC, 0x4F028, "key"), (0x9FAA2, 0xCABAC, 0x4F028, "key"),
              (0xCAE34, 0xCABAC, 0x4F028, "key"), (0x36998, 0xCCA66, 0x4F060, "hide"), (0x369B6, 0xCCA66, 0x4F060, "hide")]
VIA_PANEL = False                              # configure("v1.4"): "INFO off" is INFO_JUMPS, not INFO_SLOTS


def jump_l(pc: int, target: int) -> bytes:
    off = (target - pc) // 2
    assert (target - pc) % 2 == 0 and -(1 << 23) <= off < (1 << 23)
    return struct.pack("<HH", 0xE200 | (off >> 16) & 0xFF, off & 0xFFFF)


def pcrel_refs(img: bytes, lo: int, hi: int) -> list:
    """(pc, target) of every CALL / JUMP.L outside [lo, hi) whose target lies inside it"""
    out = []
    for o in range(0, len(img) - 3, 2):
        pc = B + o
        w0, w1 = struct.unpack_from("<HH", img, o)
        if w0 & 0xFE00 == 0xE200 and not lo <= pc < hi:
            off = ((w0 & 0xFF) << 16) | w1
            t = pc + (off - (1 << 24) if off & 0x800000 else off) * 2
            if lo <= t < hi:
                out.append((pc, t))
    return out


def word_refs(img: bytes, lo: int, hi: int) -> list:
    return [(B + o, v) for o in range(0, len(img) - 3, 2)
            for v in [struct.unpack_from("<I", img, o)[0]] if lo <= v < hi and not lo <= B + o < hi]


def imm_refs(img: bytes, lo: int, hi: int) -> list:
    """(pc, value) where a low-half load and a high-half load of the same register, at most 24 bytes
    apart, build an address in [lo, hi) (LDIMMhalf: 0xE1 Z H S grp reg)"""
    halves = {}
    for o in range(0, len(img) - 3, 2):
        w0, w1 = struct.unpack_from("<HH", img, o)
        if w0 & 0xFF00 == 0xE100:
            halves.setdefault(w0 & 0x1F, []).append((B + o, bool(w0 & 0x40), w1))
    out = []
    for _reg, hs in halves.items():
        for i, (pa, ha, va) in enumerate(hs):
            if ha:
                continue
            for pb, hb, vb in hs[max(0, i - 8):i + 9]:
                if hb and abs(pb - pa) <= 24 and lo <= (vb << 16 | va) < hi and not lo <= pa < hi:
                    out.append((pa, vb << 16 | va))
    return out


def check(img: bytes, base: str = "v1.2") -> None:
    """What XLAB relies on in the v1.2 / v1.3 main program, or with base "v1.4" in that one (before any XLAB patch)."""
    v14 = base == "v1.4"
    if v14:
        for slot, now, what in PANEL_SLOTS:
            assert struct.unpack_from("<I", img, slot - B)[0] == now, f"INFO {what} slot {slot:#x} is not Pro Max v1.4's"
        for pc, old, _new, what in INFO_JUMPS:
            assert img[pc - B:pc - B + 4] == jump_l(pc, old), f"{pc:#x} is not the panel's JUMP.L to the custom-INFO {what} routine"
    else:
        for slot, now, _orig, what in INFO_SLOTS:
            assert struct.unpack_from("<I", img, slot - B)[0] == now, f"INFO {what} slot {slot:#x} is not Pro Max v1.2's"
    o = img[OLD_INFO - B:OLD_INFO_END - B]
    assert hashlib.sha256(o).hexdigest()[:8] == OLD_INFO_SHA, "the scheme-24 routine is not the one of v1.2"
    assert img[OLD_INFO - B:OLD_INFO - B + 6] == bytes.fromhex("e305" "00e81000"), "scheme-24 routine moved"
    assert img[OLD_INFO_END - B:OLD_INFO_END - B + 2] == bytes.fromhex("e305"), "no function start at 0x279e2"
    for f in (pcrel_refs, word_refs, imm_refs):
        r = f(img, OLD_INFO, OLD_INFO_END)
        assert not r, f"something refers into the scheme-24 routine: {[(hex(a), hex(b)) for a, b in r]}"
    # Pro Max's custom-INFO entries: only the method table refers to them; its card routine only from its draw
    for slot, now, _orig, what in INFO_SLOTS:
        refs = pcrel_refs(img, now, now + 2) + word_refs(img, now, now + 2) + imm_refs(img, now, now + 2)
        want = sorted((pc, old) for pc, old, _n, _w in INFO_JUMPS if old == now) if v14 else [(slot, now)]
        assert sorted(refs) == want, f"{what} {now:#x} is referred to elsewhere: {refs}"
    calls = pcrel_refs(img, CARD, CARD + 2)
    assert calls and all(IC_DRAW <= pc < IC_DRAW_END for pc, _t in calls), f"card routine called from {calls}"
    assert not word_refs(img, CARD, CARD + 2) and not imm_refs(img, CARD, CARD + 2)
    # the calls into the range XLAB's INFO page replaces come only from that dead code
    ext = {pc: t for pc, t in pcrel_refs(img, 0x2A00C, 0x2A986)}
    assert ext == DEAD_CALLERS, f"calls into 0x2a00c..0x2a986: {ext}"
    for pc in DEAD_CALLERS:
        assert IC_DRAW <= pc < IC_DRAW_END or CARD <= pc < 0xD4EB4, f"{pc:#x} is not in the custom-INFO draw path"


def info_off_patches(img: bytes) -> list[dict]:
    """The INFO page's draw / key / hide slots back to their v1.0 values; on v1.4 (configure) the panel's six jumps
    to the custom-INFO routines go to those values instead."""
    if VIA_PANEL:
        return [{"addr": pc, "old": jump_l(pc, old), "new": jump_l(pc, new),
                 "what": f"DELETE panel, not open: INFO {what} JUMP.L {old:#x} -> {new:#x} (what XLAB has in the slot on v1.3)"}
                for pc, old, new, what in INFO_JUMPS]
    return [{"addr": slot, "old": struct.pack("<I", now), "new": struct.pack("<I", orig),
             "what": f"INFO {what} slot: Pro Max custom INFO {now:#x} -> {orig:#x} (as in v1.0)"}
            for slot, now, orig, what in INFO_SLOTS]


def apply_info_off(img: bytes) -> bytes:
    out = bytearray(img)
    for p in info_off_patches(img):
        o = p["addr"] - B
        assert out[o:o + 4] == p["old"]
        out[o:o + 4] = p["new"]
    return bytes(out)


_saved: list = []


def _mods():
    import m9_info_dots as dots
    import m9_info_grid as grid
    import m9_info_i18n as i18n
    import m9_info_iso as iso
    import m9_info_meter as meter
    return dots, grid, i18n, iso, meter


_NAMES = [(4, "R1"), (4, "R1_END"), (4, "R2"), (4, "R2_END"), (4, "R2_STOCK_SHA"), (4, "R2_AFTER_FP_ERASE"), (4, "METER_FULL"), (2, "STUB_AND_SITES"), (3, "ORG"), (3, "AREA_END"), (1, "ISO_FMT"), (0, "ISO_FMT"),
          (0, "EXTERNAL_OK")]


def configure(base: str = "v1.2") -> None:
    """Point the XLAB INFO scripts and the menu script at the v1.2 or v1.3 layout; restore() goes back to v1.0."""
    global BASE_ID, VIA_PANEL
    BASE_ID = BASE_IDS[base]
    VIA_PANEL = base == "v1.4"
    v14, base = base == "v1.4", "v1.3" if base == "v1.4" else base      # v1.4: the layout of v1.3
    import m9_menu_order as menu
    dots, grid, i18n, iso, meter = mods = _mods()
    if not _saved:
        _saved.extend((i, n, getattr(mods[i], n)) for i, n in _NAMES)
    i18n.STUB_AND_SITES = False                 # the sites lie in the routines XLAB replaces
    iso.ORG, iso.AREA_END = CODE_ORG, OLD_INFO_END
    n = len(iso.code().assemble())
    meter.R1 = (CODE_ORG + n + 3) & ~3
    meter.R1_END = OLD_INFO_END
    if base == "v1.3":                          # region 2 follows region 1 in the scheme-24 room
        n1 = len(meter.code()[0].assemble())
        meter.R2 = (meter.R1 + n1 + 3) & ~3
        meter.R2_END = meter.R1_END = OLD_INFO_END
        meter.R1_END = meter.R2
        assert meter.R2 == 0x27804, f"region 2 would start at {meter.R2:#x}; R2_V13_SHA is for 0x27804"
        meter.R2_STOCK_SHA = R2_V13_SHA
        meter.R2_AFTER_FP_ERASE = False
        meter.METER_FULL = meter.R2                 # m9_info_dots calls region 2's first routine here
    grid.ISO_FMT = dots.ISO_FMT = CODE_ORG       # iso_fmt is the first label of iso.code()
    dots.EXTERNAL_OK = dict(DEAD_CALLERS)
    if v14:                                     # the panel's draw enters the page at its first instruction, as the slot did
        dots.EXTERNAL_OK.update({pc: n for pc, _o, n, w in INFO_JUMPS if w == "draw"})
    menu.use(base)
    import m9_menu_tabs
    m9_menu_tabs.use("v1.4" if v14 else base)


def restore() -> None:
    import m9_menu_order as menu
    mods = _mods()
    for i, n, v in _saved:
        setattr(mods[i], n, v)
    _saved.clear()
    menu.use("v1.0")
    import m9_menu_tabs
    m9_menu_tabs.use("v1.0")
    global BASE_ID, VIA_PANEL
    BASE_ID, VIA_PANEL = BASE_IDS["v1.2"], False


def layout() -> dict:
    import m9_info_iso as iso
    import m9_info_meter as meter
    return {"iso_fmt": (iso.ORG, iso.ORG + len(iso.code().assemble())),
            "meter region 1": (meter.R1, meter.R1 + len(meter.code()[0].assemble())),
            "meter region 2": (meter.R2, meter.R2 + len(meter.code()[1].assemble())),
            "room": (OLD_INFO, OLD_INFO_END)}


def base_bf547() -> bytes:
    import m9_gate as g
    pol = g.load_policy()
    st = g.Stock(pol)
    info = next(b for b in pol["bases"] if b["id"] == BASE_ID)
    return g.Base(info, st.key).leaf("BF547")


if __name__ == "__main__":
    img = base_bf547()
    check(img)
    print("v1.2 checks passed")
    configure()
    for k, (lo, hi) in layout().items():
        print(f"  {k:15s} {lo:#x}..{hi:#x}  ({hi - lo} bytes)")
    for p in info_off_patches(img):
        print(f"  {p['addr']:#x}: {p['what']}")
