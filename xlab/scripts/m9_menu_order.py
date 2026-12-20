#!/usr/bin/env python3
"""Main menu in five groups (XLAB 13): the entries of Pro Max's main menu table in a new order.

    python3 scripts/m9_menu_order.py            # prints the old and the new order (Pro Max v1.0)
    python3 scripts/m9_menu_order.py v1.2       # the same on Pro Max v1.2 (XLAB 14 on)

Pro Max keeps the main menu in its own copy of the table at 0x2aec8: 35 entries of 32 bytes
{label, setting id, state, visibility mask, flags, options, widget, handler} and a terminator. On the M9
33 of them are visible (one is the saturation list of another model, mask 1; "Bracketing setup" is
there twice and the firmware shows one of the two). The order was Leica's, with Pro Max's five new
items appended, so picture settings sat in three places. The new order makes five runs of seven
(the last has five); the list scrolls row by row, so a group is a run of neighbours, not a fixed page:

    picture     saturation, contrast, sharpening, WB shift, AWB fine-tune, tone detail, high ISO NR
    shooting    auto ISO, exp. comp. setup, bracketing, self timer, advance, flash sync, auto slow sync
    lens/files  lens detection, DNG setup, colour space, folders, auto review, histogram, brightness
    camera      save profile, auto power off, signals, date, time, language, USB
    card/care   format card, sensor cleaning, pixel mapping, reset, firmware

Only the order of whole entries changes; no entry is altered, none added or removed, and the
terminator stays where it is. What the program does with the table (static reading, 2026-12-14):
  - built by the generic menu constructor, which walks to the terminator (0x48e12 / 0x48e1e load the
    address; 0x42f36 / 0x42f3e when the menu is switched);
  - three loops of Leica's code set the state word of some entries (grey out / pick the variant). They
    find their entries by setting id or by options pointer, never by position, but they only look at
    the first 31 entries (the size of Leica's own table): 0x4264c ids 0x1026 folders and 0x1021 format
    card; 0x42ad4 the two bracketing variants (options 0xe6288 / 0xe62d8); 0x42bdc ids 0x1005
    sharpening, 0x100d saturation, 0x1006 contrast, 0x1016 colour space (and 0x1028, not in this table).
    check() makes sure every one of them is among the first 31 entries of the new order, and that the
    instructions with those bounds are the ones read.
Variants stay next to each other in their old order.
"""
import hashlib
import struct

B = 0x20000
TABLE, N, REC = 0x2AEC8, 35, 32
LOOKED_AT = 31                     # entries Leica's state loops look at
BY_ID = (0x1026, 0x1021, 0x1005, 0x100D, 0x1006, 0x1016)
BY_OPTIONS = (0xE6288, 0xE62D8)
TABLE_SHA = "b96634ac"             # first 8 hex digits of the SHA-256 of the 35 entries in the base

# (label in the program, which of several entries with that label)
ORDER = [
    ("Color saturation", 0), ("Color saturation", 1), ("Contrast", 0), ("Sharpening", 0), ("WB shift", 0),
    ("AWB fine-tune", 0), ("Tone detail", 0), ("High ISO NR", 0),
    ("AUTO ISO setup", 0), ("Exp. comp. setup", 0), ("Bracketing setup", 0), ("Bracketing setup", 1),
    ("Self timer", 0), ("Advance", 0), ("Flash sync", 0), ("Auto slow sync", 0),
    ("Lens detection", 0), ("DNG setup", 0), ("Color managem.", 0), ("Folder managem.", 0), ("Auto review", 0),
    ("Histogram", 0), ("Monitor brightness", 0),
    ("Save user profile", 0), ("Auto power off", 0), ("Acoustic signal", 0), ("Date", 0), ("Time", 0),
    ("Language", 0), ("USB connection", 0),
    ("Format SD card", 0), ("Sensor cleaning", 0), ("Pixel mapping", 0), ("Reset", 0), ("Firmware", 0),
]
GROUPS = [("picture", 7), ("shooting", 7), ("lens / files / display", 7), ("camera", 7), ("card / care", 5)]
DROP: list = []                    # entries taken out of the menu (their slot becomes a terminator copy)

# Pro Max v1.2 (XLAB 14 on, m9_base12): 37 entries; its two new rows "JPEG quality+" (0x10f6) and
# "Custom INFO" (0x10f7) sit at the end (0x2b328, 0x2b348), the terminator at 0x2b368. XLAB keeps its own
# INFO page, so "Custom INFO" is taken out: its slot gets a copy of the terminator, as v1.0 had there.
# "JPEG quality+" goes next to "DNG setup" (both choose what the file holds), so that group has eight rows.
# With that one more entry in front of it, "Format SD card" would be entry 32, beyond the 31 that Leica's
# loops look at (and the other model's saturation entry must stay among them too: the loop at 0x42bdc
# handles both saturation entries, as in the stock table). So the two last groups swap places: card / care
# comes before camera settings. Every group keeps its rows and their order.
_P, _S, _L, _C, _K = ORDER[:8], ORDER[8:16], ORDER[16:23], ORDER[23:30], ORDER[30:]
V12 = {
    "N": 37, "TABLE_SHA": "74d3af79", "DROP": [("Custom INFO", 0)],
    "ORDER": _P + _S + _L[:2] + [("JPEG quality+", 0)] + _L[2:] + _K + _C,
    "GROUPS": [("picture", 7), ("shooting", 7), ("lens / files / display", 8), ("card / care", 5), ("camera", 7)],
}


# Pro Max v1.3 (XLAB 15 on): 34 entries. Its steps 45-68 moved "AWB fine-tune", "Tone detail" (now
# dynamic range optimiser), "WB shift", "High ISO NR" and "JPEG quality+" into the "Image quality" sub-page
# (0x10fc) and added the "Film simulation" sub-page (0x10fb); a sub-page swaps in another row table and
# goes back to the main table at 0x2aec8 (its own pointer at 0x42338). The main table keeps Leica's 28 rows
# plus "Firmware" (0x10f2: SET opens Pro Max's about page), "Film simulation", "Image quality",
# "INFO layout" (0x10f7) and "Pixel mapping". XLAB keeps its own INFO page, so "INFO layout" is taken out.
# Picture group: saturation, contrast, sharpening and the two sub-page rows; the other groups as in
# XLAB 14 (lens / files / display without "JPEG quality+", which is in the sub-page now). 31 visible rows;
# "Format SD card" is entry 21, the last of the ids Leica's loops look for is entry 21 too.
V13 = {
    "N": 34, "TABLE_SHA": "7efb8201", "DROP": [("INFO layout", 0)],
    "ORDER": _P[:4] + [("Image quality", 0), ("Film simulation", 0)] + _S + _L + _K + _C,
    "GROUPS": [("picture", 5), ("shooting", 7), ("lens / files / display", 7), ("card / care", 5), ("camera", 7)],
}

V10 = {"N": N, "TABLE_SHA": TABLE_SHA, "DROP": DROP, "ORDER": ORDER, "GROUPS": GROUPS}


def use(base: str) -> None:
    """Switch the table description to a Pro Max base: "v1.0" (the default), "v1.2" or "v1.3"."""
    global N, TABLE_SHA, DROP, ORDER, GROUPS
    d = {"v1.0": V10, "v1.2": V12, "v1.3": V13}[base]
    N, TABLE_SHA, DROP, ORDER, GROUPS = (d[k] for k in ("N", "TABLE_SHA", "DROP", "ORDER", "GROUPS"))


def _cstr(img: bytes, addr: int) -> str:
    o = addr - B
    return img[o:img.index(b"\0", o)].decode("latin-1")


def entries(img: bytes, table: bytes = None, n: int = None) -> list:
    """[(key, record bytes, fields)] of the n (default: all N) entries; key = (label, n-th entry with that label)."""
    t = table if table is not None else img[TABLE - B:TABLE - B + N * REC]
    out, seen = [], {}
    for i in range(N if n is None else n):
        rec = t[i * REC:(i + 1) * REC]
        f = struct.unpack("<8I", rec)
        lab = _cstr(img, f[0])
        k = seen.get(lab, 0)
        seen[lab] = k + 1
        out.append(((lab, k), rec, f))
    return out


def visible(ents: list) -> list:
    """Labels as the M9 shows them: mask bit 2 set, the second of two equal neighbours dropped."""
    out = []
    for (lab, k), _rec, f in ents:
        if f[3] & 2 and not (out and out[-1] == lab):
            out.append(lab)
    return out


def check(img: bytes) -> list:
    """Everything the new order relies on; returns the entries of the base."""
    o = TABLE - B
    old = img[o:o + N * REC]
    assert hashlib.sha256(old).hexdigest()[:8] == TABLE_SHA, "the menu table is not the one of the base"
    assert img[o + N * REC:o + N * REC + 4] == b"\0\0\0\0", f"no terminator after {N} entries"
    ents = entries(img)
    assert sorted(k for k, _r, _f in ents) == sorted(ORDER + DROP), "ORDER and DROP do not name every entry exactly once"
    for _k, _rec, f in ents:
        assert f[6] == 0, "the widget word is not empty in the image"      # filled in at run time
    # the instructions that hold the address and the bounds
    for addr, code in ((0x48E1E, "02e1c8ae"),      # R2.L = 0xaec8      (constructor)
                       (0x42F3E, "00e1c8ae"),      # R0.L = 0xaec8      (menu switch)
                       (0x42642, "0ae1d0ae"),      # P2.L = 0xaed0      (entry 0, state word)
                       (0x4264A, "f968"),          # P1 = 0x1f          (31 turns)
                       (0x42AD4, "0de1d0ae"),      # P5.L = 0xaed0
                       (0x42ADE, "2ae1e003"),      # P2 = 0x3e0         (31 entries)
                       (0x42BE0, "0de1ccae"),      # P5.L = 0xaecc      (entry 0, setting id)
                       (0x42C0A, "2ae1e403"),      # P2 = 0x3e4
                       (0x42CB2, "2ae1e403")):
        got = img[addr - B:addr - B + len(code) // 2].hex()
        assert got == code, f"{addr:#x}: {got}, expected {code}"
    return ents


def new_table(img: bytes) -> bytes:
    ents = check(img)
    by_key = {k: (rec, f) for k, rec, f in ents}
    term = img[TABLE - B + N * REC:TABLE - B + (N + 1) * REC]
    new = b"".join(by_key[k][0] for k in ORDER) + term * len(DROP)
    ne = entries(img, new, len(ORDER))
    # what Leica's loops look for must be among the entries they look at
    first = ne[:LOOKED_AT]
    for sid in BY_ID:
        assert any(f[1] == sid for _k, _r, f in ne), f"setting {sid:#x} is not in the table"
        assert all(f[1] != sid for _k, _r, f in ne[LOOKED_AT:]), f"setting {sid:#x} would lie beyond entry {LOOKED_AT}"
    for opt in BY_OPTIONS:
        assert sum(1 for _k, _r, f in first if f[5] == opt) == 1, f"options {opt:#x} not among the first {LOOKED_AT}"
    # variants stay neighbours in their old order
    pos = {k: i for i, (k, _r, _f) in enumerate(ne)}
    for lab in ("Color saturation", "Bracketing setup"):
        assert pos[(lab, 1)] == pos[(lab, 0)] + 1, f"the two {lab!r} entries are not neighbours"
    kept = [r for k, r, _f in ents if k not in DROP]
    assert sorted(new[i:i + REC] for i in range(0, len(ORDER) * REC, REC)) == sorted(kept), "not a permutation of the entries"
    assert new[len(ORDER) * REC:] == term * len(DROP)
    assert len(visible(ne)) == len(visible(ents)) - len(DROP) == sum(n for _g, n in GROUPS)
    return new


def patches(img: bytes) -> list:
    new = new_table(img)
    o = TABLE - B
    return [{"addr": TABLE, "old": img[o:o + N * REC], "new": new,
             "what": f"main menu table: {len(ORDER)} of its {N} entries in five groups"
                     + (f", {', '.join(k[0] for k in DROP)} taken out" if DROP else "")}]


def apply(img: bytes) -> bytes:
    out = bytearray(img)
    for p in patches(img):
        o = p["addr"] - B
        assert out[o:o + len(p["old"])] == p["old"]
        out[o:o + len(p["new"])] = p["new"]
    return bytes(out)


def positions(img: bytes) -> dict:
    """Row number (0-based, as the M9 shows the list) of every label in the new order."""
    return {lab: i for i, lab in enumerate(visible(entries(img, new_table(img), len(ORDER))))}


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path
    LAB = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(LAB / "scripts"))
    import m9_film_looks as fl
    import m9_gate as g
    _g, pol, st, _b = fl.stock_luts()
    if len(sys.argv) > 1 and sys.argv[1] == "v1.2":
        import m9_base12
        bf = m9_base12.base_bf547()
        use("v1.2")
    else:
        bf = g.Base(json.load(open(g.POLICY_PATH, encoding="utf-8"))["bases"][0], st.key).leaf("BF547")
    old, new = visible(entries(bf)), visible(entries(bf, new_table(bf), len(ORDER)))
    print("old:", ", ".join(old))
    i = 0
    for name, n in GROUPS:
        print(f"{name:24s}", ", ".join(new[i:i + n]))
        i += n
    p = patches(bf)[0]
    print(f"{p['addr']:#x}: {len(p['new'])} bytes, {sum(a != b for a, b in zip(p['old'], p['new']))} differ")
