#!/usr/bin/env python3
"""Multi-language text + film-look labels on top of the registered Pro Max base.

    python3 scripts/m9_promax_l10n.py report [DATA]                 # what changes, per language, with widths
    python3 scripts/m9_promax_l10n.py build output/NAME.upd [DATA]  # into the base, through the gate

DATA defaults to l10n/promax_l10n.json (XLAB 13 and before, on Pro Max v1.0); XLAB 14 on uses
l10n/promax12_l10n.json (Pro Max v1.2). "_base" in the data names the registered base (default: the first),
"_film_looks": false leaves the colour data (LUTS/PROCESS/LUTS) as the base has it.
Leaves that differ from the base: GUI/TRANS (text), LUTS/PROCESS/LUTS (film looks, if used), and BF547 at
the places the "_bf547_*" entries name.
The text data: {"<lang>.qm": {"<English key>": "<translation>"}}.
A key that the language already has is replaced; a key it lacks is added (the gate only accepts added
keys that some other language of the base already translates, i.e. strings BF547 really looks up).

The PWAD re-packing follows tools/m9fw.py of LiJianle/leica-m9 (MIT): directory at offset 12,
blobs 4-byte aligned in directory order. Re-packing the unchanged base reproduces it byte for byte.
"""
from __future__ import annotations

import json
import os
import struct
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))
import m9_film_looks as fl  # noqa: E402
import m9_gate as g  # noqa: E402
import m9_trans_tool as tt  # noqa: E402

DATA = LAB / "l10n" / "promax_l10n.json"


# ------------------------------------------------------------------ PWAD
def parse_wad(buf: bytes):
    if buf[:4] != b"PWAD":
        return None
    n, diroff = struct.unpack_from("<II", buf, 4)
    if n > 10000 or diroff + 16 * n > len(buf):
        return None
    out = []
    for i in range(n):
        off, size, raw = struct.unpack_from("<II8s", buf, diroff + 16 * i)
        blob = bytes(buf[off: off + size])
        sub = parse_wad(blob) if size >= 12 else None
        out.append({"raw": raw, "name": raw.split(b"\0")[0].decode("latin1"), "data": None if sub else blob, "children": sub})
    return out


def build_wad(children) -> bytes:
    n = len(children)
    head = bytearray(b"PWAD" + struct.pack("<II", n, 12) + b"\0" * (16 * n))
    body = bytearray()
    cur = 12 + 16 * n
    for i, ch in enumerate(children):
        blob = build_wad(ch["children"]) if ch["children"] is not None else ch["data"]
        pad = (-cur) % 4
        body += b"\0" * pad
        cur += pad
        struct.pack_into("<II8s", head, 12 + 16 * i, cur, len(blob), ch["raw"])
        body += blob
        cur += len(blob)
    return bytes(head + body)


def set_leaf(tree, path: str, data: bytes) -> None:
    parts = path.split("/")
    nodes = tree
    for k, name in enumerate(parts):
        hit = [nd for nd in nodes if nd["name"] == name]
        if len(hit) != 1:
            raise KeyError(path)
        if k == len(parts) - 1:
            if hit[0]["children"] is not None:
                raise KeyError(f"{path} is a directory")
            hit[0]["data"] = data
        else:
            nodes = hit[0]["children"]


# ------------------------------------------------------------------ TRANS
def apply_text(trans: bytes, data: dict) -> tuple[bytes, list[dict]]:
    parsed = tt.parse_trans(trans)
    log = []
    names = {l["name"] for l in parsed["languages"] if not l.get("empty")}
    for name in data:
        if name not in names:
            raise SystemExit(f"unknown language table {name}")
    for lang in parsed["languages"]:
        if lang.get("empty") or lang["name"] not in data:
            continue
        have: dict[str, list] = {}
        for p in lang["pairs"]:
            have.setdefault(p["src"], []).append(p)  # the stock tables hold some keys twice
        for src, new in data[lang["name"]].items():
            if src in have:
                for p in have[src]:
                    if p["dst"] != new:
                        log.append({"lang": lang["name"], "key": src, "old": p["dst"], "new": new, "kind": "replace"})
                        p["dst"], p["dst_hex"] = new, new.encode("utf-8").hex()
            else:
                log.append({"lang": lang["name"], "key": src, "old": None, "new": new, "kind": "add"})
                lang["pairs"].append({"src": src, "dst": new, "src_hex": src.encode("utf-8").hex(),
                                      "dst_hex": new.encode("utf-8").hex()})
        # BF547 does a binary search: keys in descending byte order
        lang["pairs"].sort(key=lambda p: bytes.fromhex(p["src_hex"]), reverse=True)
        lang["count"] = len(lang["pairs"])
    return tt.build_trans(parsed, target_size=None), log


def load_text(path: Path) -> dict:
    """a text file; one with "_from" is another text file with single keys replaced (an edition's file), and that one
    may be made of a third the same way (an edition of XLAB 22: promax22_<edition> <- promax22 <- promax20)"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if "_from" in data:
        over = data
        data = load_text(path.parent / over.pop("_from"))
        for addr, slot in over.pop("_bf547_text", {}).items():
            data["_bf547_text"][addr] = dict(data["_bf547_text"][addr], **slot)
        for name in [k for k in over if not k.startswith("_")]:      # a language table: key by key, null takes a key out
            table = dict(data.get(name, {}), **over.pop(name))
            data[name] = {k: v for k, v in table.items() if v is not None}
        data.update(over)
    return data


def load_inputs(path: Path = DATA):
    data = load_text(path)
    _g, pol, st, base = fl.stock_luts()
    bid = data.get("_base", pol["bases"][0]["id"])
    base = g.Base(next(b for b in pol["bases"] if b["id"] == bid), st.key)
    base.id = bid
    extra = {k: data[k] for k in ("_bf547_text", "_bf547_info_i18n", "_bf547_info_iso", "_bf547_info_grid", "_bf547_info_dots",
                                   "_bf547_menu_order", "_bf547_menu_tabs", "_bf547_about", "_bf547_v17", "_bf547_v18", "_bf547_v20", "_bf547_v22_cells", "_bf547_menu_order23", "_qr_url", "_film_looks",
                                   "_edition", "_about_version")
             if k in data}
    # an edition of XLAB 20 (scripts/m9_v20_edition.py): named here, before the XLAB 20 scripts are loaded
    ed = extra.get("_edition", "")
    if ed or os.environ.get("M9_EDITION"):
        if os.environ.setdefault("M9_EDITION", ed) != ed or any(m in sys.modules for m in ("m9_v20", "m9_v20_looks", "m9_v20_font")):
            raise SystemExit("the edition of this text file and M9_EDITION differ, or the XLAB 20 scripts are loaded already")
    data = {k: v for k, v in data.items() if not k.startswith("_")}
    data.update(extra)
    return st, base, data


def patch_text_slots(bf547: bytes, slots: dict) -> bytes:
    """Replace fixed-size text slots in the main program (address = file offset + 0x20000). The
    slot must hold the expected old text followed only by NULs; the new text is NUL padded."""
    out = bytearray(bf547)
    for addr, s in slots.items():
        o, size = int(addr, 16) - 0x20000, int(s["size"])
        old, new = s["old"].encode("ascii"), s["new"].encode("ascii")
        if out[o:o + size] != old.ljust(size, b"\0"):
            raise SystemExit(f"BF547 {addr}: slot does not hold {s['old']!r}")
        if len(new) >= size:
            raise SystemExit(f"BF547 {addr}: {s['new']!r} does not fit {size - 1} characters")
        out[o:o + size] = new.ljust(size, b"\0")
    return bytes(out)


PM_BASES = {"promax_v1.2": "v1.2", "promax_v1.3": "v1.3", "promax_v1.4": "v1.4"}     # XLAB on Pro Max: m9_base12.configure()


def make(st, base, data):
    try:
        return _make(st, base, data)
    finally:
        if getattr(base, "id", "") in PM_BASES:
            import m9_base12
            m9_base12.restore()


def _make(st, base, data):
    data = dict(data)
    slots = data.pop("_bf547_text", {})
    edition = data.pop("_edition", "")                    # an edition of XLAB 20: load_inputs has named it
    about_version = data.pop("_about_version", "")        # the number of the about page, when the version text does not end in it
    info_i18n = data.pop("_bf547_info_i18n", False)
    info_iso = data.pop("_bf547_info_iso", False)
    info_grid = data.pop("_bf547_info_grid", False)
    info_dots = data.pop("_bf547_info_dots", "")          # layout variant of m9_info_dots ("4"), "" = not applied
    menu_order = data.pop("_bf547_menu_order", False)     # main menu in five groups (m9_menu_order)
    menu_tabs = data.pop("_bf547_menu_tabs", False)       # MENU in category pages (m9_menu_tabs, Pro Max v1.3)
    about = data.pop("_bf547_about", False)               # XLAB FILM about page (m9_about, Pro Max v1.3)
    v17 = data.pop("_bf547_v17", False)                   # XLAB 17: page icons, new about page, white balance list, INFO icons
    v18 = data.pop("_bf547_v18", False)                   # XLAB 18: XLAB 17 with Daylight, Tungsten first and no "3100 K"
    qr_url = data.pop("_qr_url", "")                      # XLAB 19: the address of the QR code on the about page
    v20 = data.pop("_bf547_v20", False)                   # XLAB 20: film page with descriptions and emblems, black and white row
    v22_cells = bool(data.pop("_bf547_v22_cells", False)) # XLAB 22: the DELETE panel as a cursor on the INFO page (m9_v22_cells)
    order23 = bool(data.pop("_bf547_menu_order23", False))    # the menu order of XLAB 2.3.0 (m9_menu_tabs.PAGES23)
    film_looks = data.pop("_film_looks", True)
    pm = PM_BASES.get(getattr(base, "id", ""))            # XLAB on Pro Max v1.2 / v1.3 / v1.4
    v12 = pm is not None
    trans, log = apply_text(base.leaf("GUI/TRANS"), data)
    tree = parse_wad(base.dec)
    if build_wad(tree) != base.dec:
        raise SystemExit("re-packing the unchanged base does not reproduce it; refusing to build")
    set_leaf(tree, "GUI/TRANS", trans)
    for path in getattr(base, "info", {}).get("derived_leaves") or {}:     # Pro Max v1.4: the fonts with the Latin letters
        set_leaf(tree, path, base.leaf(path))                              # of v1.3 (m9_v22_font.py, pinned in the policy)
    if film_looks:
        looks = json.load(open(fl.OUT / "looks.json", encoding="utf-8"))
        set_leaf(tree, "LUTS/PROCESS/LUTS", fl.apply_looks(base.leaf("LUTS/PROCESS/LUTS"), looks))
    if slots or info_i18n:
        bf = patch_text_slots(base.leaf("BF547"), slots)
        if v12:                                           # XLAB on Pro Max v1.2: its own INFO page off, new layout
            import m9_base12
            m9_base12.check(base.leaf("BF547"), pm) if pm == "v1.4" else m9_base12.check(base.leaf("BF547"))
            m9_base12.configure(pm)
            if info_i18n:
                bf = m9_base12.apply_info_off(bf)
        if info_i18n:
            import m9_info_i18n
            bf = m9_info_i18n.apply(bf)
        if info_iso:
            if not info_i18n:
                raise SystemExit("_bf547_info_iso needs _bf547_info_i18n")
            import m9_info_iso
            bf = m9_info_iso.apply(bf)
        if info_grid:
            if not info_iso:
                raise SystemExit("_bf547_info_grid needs _bf547_info_iso")
            import m9_info_grid
            bf = m9_info_grid.apply(bf)
        if info_dots:
            if not info_iso or info_grid:
                raise SystemExit("_bf547_info_dots needs _bf547_info_iso and excludes _bf547_info_grid")
            import m9_info_dots
            bf = m9_info_dots.apply(bf, str(info_dots))
        if menu_order:
            if menu_tabs:
                raise SystemExit("_bf547_menu_order and _bf547_menu_tabs both rewrite the main menu table")
            import m9_menu_order
            bf = m9_menu_order.apply(bf)
        if v22_cells and not (pm == "v1.4" and str(info_dots) == "4c" and v17 and menu_tabs):
            raise SystemExit("_bf547_v22_cells needs Pro Max v1.4, _bf547_info_dots \"4c\", _bf547_menu_tabs and _bf547_v17")
        if str(info_dots) == "4c" and not v22_cells:
            raise SystemExit("_bf547_info_dots \"4c\" leaves the third row to _bf547_v22_cells")
        if menu_tabs or v17:                              # what the other stages do differently with it (set both ways)
            import m9_menu_tabs
            import m9_v17
            m9_v17.INFO_CELLS = v22_cells
            if order23 and not (v22_cells and v20):
                raise SystemExit("_bf547_menu_order23 needs _bf547_v22_cells and _bf547_v20")
            m9_menu_tabs.order23(order23)
            m9_menu_tabs.panel_row(not v22_cells)
        if menu_tabs or about:
            if pm not in ("v1.3", "v1.4") or not info_i18n:
                raise SystemExit("_bf547_menu_tabs / _bf547_about need Pro Max v1.3 or v1.4 and _bf547_info_i18n (their room is free only then)")
        if menu_tabs:
            import m9_menu_tabs
            bf = m9_menu_tabs.apply(bf)
        if about:
            import m9_about
            bf = m9_about.apply(bf)
        if v17:
            if not (menu_tabs and about and info_dots):
                raise SystemExit("_bf547_v17 needs _bf547_menu_tabs, _bf547_about and _bf547_info_dots")
            import m9_v17
            ver = about_version or next(iter(slots.values()))["new"].split()[-1]      # "XLAB 17" -> "17", the number the about page shows
            if qr_url and not v18:
                raise SystemExit("_qr_url needs _bf547_v18")
            if edition:                                       # an edition says what it is where the page says "XLAB Version"
                import m9_v20_edition
                m9_v17.AB_VER = m9_v20_edition.about_label(base.leaf("GUI/FONT1")) or m9_v17.AB_VER
            bf = m9_v17.apply(bf, ver, m9_v17.WB_ORDER18 if v18 else None, qr_url or None)
        elif v18 or qr_url:
            raise SystemExit("_bf547_v18 and _qr_url need _bf547_v17")
        if v20:
            if not (v17 and v18 and qr_url):
                raise SystemExit("_bf547_v20 needs XLAB 19 (_bf547_v17, _bf547_v18, _qr_url)")
            import m9_v20
            import m9_v20_font
            import m9_v20_looks
            if film_looks:
                raise SystemExit("_bf547_v20 writes its own film looks: _film_looks must be false")
            font, chars, block = m9_v20_font.apply(base.leaf("GUI/FONT1"))
            luts0 = base.leaf("LUTS/PROCESS/LUTS")
            luts = m9_v20_looks.apply(luts0)                  # the four Vision3 looks in the places of look values 1, 3, 4, 5
            bf = m9_v20.apply(bf, chars, block, (m9_v20_looks.thumb_mats(luts0), m9_v20_looks.thumb_mats(luts)))
            set_leaf(tree, "GUI/FONT1", font)
            set_leaf(tree, "LUTS/PROCESS/LUTS", luts)
        if v22_cells:
            import m9_v22_cells
            bf = m9_v22_cells.apply(bf)
        set_leaf(tree, "BF547", bf)
    return build_wad(tree), trans, log


def report(path: Path = DATA) -> int:
    st, base, data = load_inputs(path)
    _dec, trans, log = make(st, base, data)
    f1 = g._font_map(base.leaf("GUI/FONT1"))
    width = lambda s: max(sum(f1.get(ord(c), 0) for c in line) for line in s.split("\n"))
    old = len(base.leaf("GUI/TRANS"))
    print(f"TRANS {old} -> {len(trans)} bytes (+{len(trans) - old})")
    for name in sorted({e["lang"] for e in log}):
        rows = [e for e in log if e["lang"] == name]
        print(f"\n{name}: {sum(e['kind'] == 'replace' for e in rows)} replaced, {sum(e['kind'] == 'add' for e in rows)} added")
        for e in rows:
            print(f"  {e['kind'][0]} {width(e['new']):4d}px {e['key']!r} : {e['old']!r} -> {e['new']!r}")
    return 0


def build(out: Path, path: Path = DATA) -> int:
    st, base, data = load_inputs(path)
    dec, _trans, log = make(st, base, data)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(g.seal_upd(dec, st.key))
    r = g.run_gate(out, legacy=True)
    g.write_receipt(r)
    g.print_report(r)
    print(f"text entries: {len(log)} ({sum(e['kind'] == 'add' for e in log)} added)")
    if r["verdict"] != "PASS":
        out.unlink()
        print("门禁未通过，已删除输出文件")
        return 1
    return 0


def main() -> int:
    if len(sys.argv) in (2, 3) and sys.argv[1] == "report":
        return report(*(Path(a) for a in sys.argv[2:]))
    if len(sys.argv) in (3, 4) and sys.argv[1] == "build":
        return build(Path(sys.argv[2]), *(Path(a) for a in sys.argv[3:]))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
