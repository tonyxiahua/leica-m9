#!/usr/bin/env python3
"""INFO page titles in the camera's language (Pro Max base, BF547 1.216 + Pro Max v1.0).

Pro Max draws the INFO card titles (电池 / 可拍 / 张 / SD卡 / 快门速度 / 镜头) from Chinese strings
in its own code, through its helper text() at 0x2744c, without the translation lookup. Its step
26 (tools/i18n.py) already added tr() at 0x50dcc: R0 key -> R0 text in the current language,
R1-R3 and P0-P2 kept. This patch
  1. replaces the six strings in place by short English keys (same slots, NUL padded);
  2. adds a 16-byte stub  LINK 0x10; CALL tr; UNLINK; JUMP.L text  right after Pro Max's step-26
     code (0x50f1c, inside the region Pro Max took for its own code: a duplicate playback page
     constructor that nothing calls, per its docs);
  3. points the twelve CALL text of those titles (both INFO draw routines) at the stub.
The translations go into GUI/TRANS (l10n/promax_l10n.json). English has no table and shows the
keys. Values (numbers, shutter speed, lens name) are not touched.
"""
from __future__ import annotations

import struct

B = 0x20000
TEXT_FN, TR, STUB = 0x2744C, 0x50DCC, 0x50F1C
# address: (Pro Max text, English key)
STRINGS = {
    0x28286: ("电池", "Batt."),
    0x2828D: ("可拍", "Shots"),
    0x28296: ("张", "pic"),
    0x2829A: ("SD卡", "Card"),
    0x282A0: ("快门速度", "Shutter"),
    0x282AD: ("镜头", "Lens "),  # trailing space: "Lens" is a stock key with other, longer translations
}
# the CALL text that follows each title's address load, in the two draw routines
SITES = [0x276FC, 0x2A498, 0x2771C, 0x2A4B8, 0x278BA, 0x2A80A, 0x278E0, 0x2A4D8, 0x2793C, 0x2A4FE, 0x27990, 0x2A524]
KEYS = [k for _zh, k in STRINGS.values()]
STUB_AND_SITES = True   # False on Pro Max v1.2 (m9_base12): its tt_text 0x50ff8 is the stub; the sites are dead or replaced


def pcrel24(op: int, pc: int, target: int) -> bytes:
    off = (target - pc) >> 1
    assert (target - pc) % 2 == 0 and -(1 << 23) <= off < (1 << 23)
    return struct.pack("<HH", op | ((off >> 16) & 0xFF), off & 0xFFFF)


def call_target(img: bytes, addr: int) -> int | None:
    w0, w1 = struct.unpack_from("<HH", img, addr - B)
    if w0 & 0xFF00 != 0xE300:
        return None
    off = ((w0 & 0xFF) << 16) | w1
    if off & 0x800000:
        off -= 1 << 24
    return addr + off * 2


def patches(base_bf547: bytes) -> list[dict]:
    """[{addr, old, new, what}] against the Pro Max base; checks everything it relies on."""
    img = base_bf547
    link28 = bytes.fromhex("00e80a00")
    assert img[TEXT_FN - B:TEXT_FN - B + 4] == link28, "text() is not where expected"
    assert img[TR - B:TR - B + 4] == link28, "tr() is not where expected"
    out = []
    for addr, (zh, key) in STRINGS.items():
        old = zh.encode() + b"\0"
        assert img[addr - B:addr - B + len(old)] == old, f"{addr:#x}: not {zh!r}"
        assert len(key) < len(old), f"{key!r} does not fit the slot of {zh!r}"
        out.append({"addr": addr, "old": old, "new": key.encode().ljust(len(old), b"\0"), "what": f"{zh!r} -> key {key!r}"})
    if not STUB_AND_SITES:
        return sorted(out, key=lambda p: p["addr"])
    stub = (struct.pack("<HH", 0xE800, 0x10 >> 2) + pcrel24(0xE300, STUB + 4, TR)
            + struct.pack("<HH", 0xE801, 0) + pcrel24(0xE200, STUB + 12, TEXT_FN))
    assert call_target(stub, B + 4) == TR - STUB + B  # decodes back (relative check)
    out.append({"addr": STUB, "old": img[STUB - B:STUB - B + len(stub)], "new": stub,
                "what": "stub: LINK 0x10; CALL tr; UNLINK; JUMP.L text"})
    for s in SITES:
        assert call_target(img, s) == TEXT_FN, f"{s:#x}: not CALL text"
        new = pcrel24(0xE300, s, STUB)
        out.append({"addr": s, "old": img[s - B:s - B + 4], "new": new, "what": "CALL text -> CALL stub"})
    return sorted(out, key=lambda p: p["addr"])


def apply(base_bf547: bytes) -> bytes:
    img = bytearray(base_bf547)
    for p in patches(base_bf547):
        o = p["addr"] - B
        assert img[o:o + len(p["old"])] == p["old"]
        img[o:o + len(p["new"])] = p["new"]
    return bytes(img)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, __file__.rsplit("/", 1)[0])
    import m9_film_looks as fl
    _g, _pol, st, base = fl.stock_luts()
    ps = patches(base.leaf("BF547"))
    stock = st.leaf("BF547")
    for p in ps:
        same = stock[p["addr"] - B:p["addr"] - B + len(p["old"])] == p["old"]
        print(f"{p['addr']:#08x} {len(p['new']):3d} B  {p['old'].hex()} -> {p['new'].hex()}  {p['what']}"
              + ("  [bytes here are still the official ones]" if same else ""))
    print(sum(len(p["new"]) for p in ps), "bytes in", len(ps), "places")
