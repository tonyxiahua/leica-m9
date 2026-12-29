#!/usr/bin/env python3
"""Editions of XLAB 20: the same firmware with another set of four film looks (l10n/v20_editions.json).

XLAB 20 as released (5207, 5219, 800T, Pro 400H, X-TRA 400) is what every script builds when no edition is named;
nothing of it changes. An edition replaces, and nothing else:
    the four looks at the look values 1, 5, 3, 4        m9_v20_looks.SOURCES
    their names, emblems and descriptions               m9_v20.LOOK_OPTS / EMBLEMS / DESC, l10n/v20_desc_<edition>.json
    the lettering of the emblems                        m9_v20_pieces.PIECES, l10n/v20_pieces_<edition>.json
    the text of the menu's Firmware row                 l10n/promax20_<edition>_l10n.json
800T (value 2, with the halo that upstream's code adds for that value) stays in every edition.

An edition may also be another one over again with other colour data and its own version ("of": the other edition, or ""
for XLAB 20 as released; "data": the file its four looks are taken from, by the same names). XLAB 21 is that: the looks
of film_looks/lab.json (scripts/m9_lab_variants.py) in the Kodok edition, the Fujifolm edition and XLAB 20's own mix.
Such an edition has the menu, emblems and descriptions of the one it is "of"; the colour data, the Firmware row's text
and the about page's number are its own, and so is the tag in the film look row's description ("relabel": "20K:" ->
"21K:"), which gives it a font of its own. Made of XLAB 20 itself it has XLAB 20's font, byte for byte.

A pick ("自选版", XLAB 21C) is an edition made on the spot of any four looks of the catalogue l10n/v21_catalog.json: each look
with the menu name, emblem and description of the edition it comes from, in the catalogue's order, 800T as the fifth. It is
named "pick:" and the four looks' ids joined by "+" (M9_EDITION=pick:PORTRA160+VELVIA+5219+TX400); it has no entry in
l10n/v20_editions.json, no files of its own and is not registered: scripts/m9_pick.py builds it, and the gate accepts such a
package only if building the same four looks again gives the same file, byte for byte.

The editions of XLAB 22 (Pro Max v1.4) are in l10n/v22_editions.json, in the same form: each is "of" an edition of
XLAB 20 and has that one's menu, emblems and descriptions, its own tag in the film look row ("20K:" -> "22K:"), its own
text in the Firmware row and 22 on the about page. One with "second_lines" (a file like l10n/v22_desc_looks.json) has,
for its four looks, the second description line from that file: XLAB 22's colours are XLAB 21's (film_looks/lab.json) and
the lines of XLAB 20 describe the earlier ones. "mix22" is XLAB 22's own mix: XLAB 21's mix with those lines.
They are not in l10n/v20_editions.json because everything that goes
through that file (scripts/m9_register_v13.py, the tests of XLAB 20 and 21, the website's scripts) means Pro Max v1.3;
editions() is that file alone, editions22() the other, and an edition named for a build is looked up in all of them.
The five packages of XLAB 2.3.0 (the same looks, another menu order) are in l10n/v23_editions.json: editions23().

The edition is named by the environment variable M9_EDITION, read once when the scripts are loaded;
m9_promax_l10n.py sets it from the key "_edition" of the build's text file. The gate needs no edition: it accepts a
package by its registered patch set, font and colour data (scripts/m9_register_v13.py registers one of each an edition).

    python3 scripts/m9_v20_edition.py                    # the editions
    M9_EDITION=kodak python3 scripts/m9_v20_edition.py dump DIR
        DIR/bf547.bin (XLAB 19's main program with the about page's 20), DIR/font1.bin, DIR/luts.bin (the base's)
        -> DIR/out.json {spans, chars, block} and DIR/bf547.out, DIR/font1.out, DIR/luts.out
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "l10n" / "v20_editions.json"
FILE22 = ROOT / "l10n" / "v22_editions.json"             # the editions of XLAB 22 (on Pro Max v1.4; scripts/m9_register_v14.py)
FILE23 = ROOT / "l10n" / "v23_editions.json"             # XLAB 2.3.0: the same five with the menu in another order
CATALOG = ROOT / "l10n" / "v21_catalog.json"             # the looks a pick is made of
PICK = "pick:"
NAME = os.environ.get("M9_EDITION", "")
VALUES = [1, 5, 3, 4]                                     # the look values an edition fills, in the order of its "looks"


# XLAB 20 as released, in the order of VALUES (m9_v20_looks.SOURCES, m9_v20.DESC)
PLAIN = {"plain": True, "menu": [1, 3, 4, 0, 2], "about": "", "looks": [
    {"file": "fuji.json", "look": "400H", "label": "Pro 400H", "emblem": "400H"},
    {"file": "vision3.json", "look": "5207", "label": "5207", "emblem": "5207"},
    {"file": "fuji.json", "look": "XTRA400", "label": "X-TRA 400", "emblem": "XTRA"},
    {"file": "vision3.json", "look": "5219", "label": "5219", "emblem": "5219"}]}


def _complete(raw: dict, bases: dict) -> dict:
    out = {}
    for name, e in raw.items():
        if "of" in e:
            base = bases[e["of"]] if e["of"] else PLAIN
            assert "of" not in base, name
            e = dict(base, **e, layout=e["of"], looks=[dict(l, file=e["data"]) for l in base["looks"]])
        else:
            e = dict(e, layout=name)
        e.setdefault("line", "XLAB 20")                     # the release it belongs to
        e.setdefault("about_version", "20")                 # the number on the about page
        e.setdefault("text", f"promax20_{name}_l10n.json")  # the text file that builds it
        out[name] = e
    return out


def _raw(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


def editions() -> dict:
    """edition -> its record, complete: one that is "of" another has that one's keys under its own.
    Added keys: layout (the edition whose menu, emblems, descriptions and font it has; "" = XLAB 20's), line, about_version, text"""
    raw = _raw(FILE)
    return _complete(raw, raw)


def editions22() -> dict:
    """the editions of XLAB 22 (l10n/v22_editions.json), in the same form; each is "of" an edition of XLAB 20"""
    out = _complete(_raw(FILE22), _raw(FILE))
    assert not set(out) & set(_raw(FILE)), "an edition of XLAB 22 has the name of one of XLAB 20"
    return out


def editions23() -> dict:
    """the five packages of XLAB 2.3.0 (l10n/v23_editions.json), in the same form"""
    out = _complete(_raw(FILE23), _raw(FILE))
    assert not set(out) & (set(_raw(FILE)) | set(_raw(FILE22))), "an edition of 2.3.0 has the name of an earlier one"
    return out


def catalog() -> dict:
    return json.load(open(CATALOG, encoding="utf-8"))


def pick_name(ids: list) -> str:
    """the name of the pick of these four looks: the catalogue's order, whatever order they are given in"""
    order = [l["id"] for l in catalog()["looks"]]
    assert len(ids) == 4 and len(set(ids)) == 4, f"a pick is four different looks, not {ids}"
    assert all(i in order for i in ids), f"not in {CATALOG.name}: {[i for i in ids if i not in order]} (there are: {', '.join(order)})"
    return PICK + "+".join(sorted(ids, key=order.index))


def pick(name: str) -> dict:
    """the record of a pick, in the form of an edition's: every look as the edition it comes from has it"""
    ids = name[len(PICK):].split("+")
    assert pick_name(ids) == name, f"{name!r}: the four looks are named in the order of {CATALOG.name} ({pick_name(ids)})"
    cat, raw = catalog(), json.load(open(FILE, encoding="utf-8"))
    looks, emblems, more = [], {}, {}
    for c in (next(l for l in cat["looks"] if l["id"] == i) for i in ids):
        src = raw[c["from"]] if c["from"] else PLAIN
        assert "of" not in src, c
        row = next(n for n, l in enumerate(src["looks"]) if l["look"] == c["id"])     # its row among the descriptions of that edition
        l = src["looks"][row]
        looks.append(dict(l, file=c.get("data", l["file"]), src=c["from"], row=row, short=c["short"]))
        emblems[l["emblem"]] = (src.get("emblems") or cat["emblems"])[l["emblem"]]
        more.update(src.get("pieces", {}))
    used = {p for e in emblems.values() for p, _where, _colour in e["pieces"]}
    e = dict(cat["edition"])
    return dict(e, pick=ids, layout="pick", text="", looks=looks, menu=[0, 1, 2, 3, 4], emblems=emblems,
                drop=[p for p in cat["look_pieces"] if p not in used], pieces={k: v for k, v in more.items() if k in used},
                set=f"{e['line']} {e['title']}：" + "、".join(l["label"] for l in looks) + "（800T 不变）")


def get(name: str | None = None) -> dict | None:
    """the edition named (default: the one of this run); None for XLAB 20 as released"""
    name = NAME if name is None else name
    if not name:
        return None
    if name.startswith(PICK):
        ed = dict(pick(name), id=name)
    else:
        eds = dict(editions(), **editions22(), **editions23())
        assert name in eds, f"no edition {name!r} in {FILE.name}, {FILE22.name} or {FILE23.name} (there are: {', '.join(eds)})"
        ed = dict(eds[name], id=name)
    assert len(ed["looks"]) == 4 and all(set(l) >= {"file", "look", "label", "emblem"} for l in ed["looks"])
    assert sorted(ed["menu"]) == [0, 1, 2, 3, 4] and len(ed["version"]) <= 7
    return ed


THIS = get()                                              # this run's edition
ED = None if THIS is None or THIS.get("plain") else THIS  # ... where its menu, emblems and descriptions are not XLAB 20's own
LAYOUT = THIS["layout"] if THIS else ""


ABOUT_PX = 136                                            # the about page's label: right of the code's square (x = 164..300)


def about_label(font1: bytes, ed: dict | None = None) -> str | None:
    """the text an edition shows on the about page in place of "XLAB Version"; checked against the font. None: it keeps that line"""
    import m9_v20_font
    text = (ed or THIS)["about"]
    if not text:
        return None
    adv = m9_v20_font.advances(font1)
    assert all(ord(c) in adv for c in text) and sum(adv[ord(c)] for c in text) <= ABOUT_PX, text
    return text


def relabelled(desc: dict) -> dict:
    """the description lines of the edition this one is made of, with this edition's own tag ("relabel": [old, new];
    the film look row names the edition there, "20K: ..." -> "21K: ...")"""
    if not (THIS and THIS.get("relabel")):
        return desc
    old, new = THIS["relabel"]
    out = {k: ([[line.replace(old, new) for line in item] for item in v] if isinstance(v, list) else v) for k, v in desc.items()}
    assert out != desc, f"{old!r} is in no description line"
    return out


def second_lines(desc: dict) -> dict:
    """the description lines with, for this edition's four looks (rows 0-3, in the edition's order), the second line of
    the file the edition names with "second_lines"; nothing else changes"""
    if not (THIS and THIS.get("second_lines")):
        return desc
    with open(ROOT / "l10n" / THIS["second_lines"], encoding="utf-8") as f:
        new = json.load(f)["looks"]
    out = {}
    for lang, rows in desc.items():
        if isinstance(rows, list):
            rows = [list(r) for r in rows]
            for n, look in enumerate(THIS["looks"]):
                assert rows[n][1] != new[look["look"]][lang], (lang, look["look"])
                rows[n][1] = new[look["look"]][lang]
        out[lang] = rows
    return out


def descriptions(path: Path, width=None, room: int = 0) -> dict:
    """the description lines of this run: an edition's file (with its tag), or for a pick the lines of its four looks
    from the editions they come from, the other rows from XLAB 20, and the film look row naming the four
    (width: text -> px in the font, room: the px that line may have; the four are set apart by ", ", or by "," if that is too wide)"""
    if not (THIS and THIS.get("pick")):
        return second_lines(relabelled(json.load(open(path, encoding="utf-8"))))
    load = lambda src: json.load(open(ROOT / "l10n" / (f"v20_desc_{src}.json" if src else "v20_desc.json"), encoding="utf-8"))
    base, files = load(""), {l["src"]: load(l["src"]) for l in THIS["looks"]}
    head = f"{THIS['tag']} " + ", ".join(l["short"] for l in THIS["looks"])
    if width and width(head) > room:
        head = f"{THIS['tag']} " + ",".join(l["short"] for l in THIS["looks"])
    out = {}
    for lang, rows in base.items():
        if isinstance(rows, list):
            out[lang] = [list(files[l["src"]][lang][l["row"]]) for l in THIS["looks"]] + [list(r) for r in rows[4:]]
            out[lang][5] = [head, rows[5][0]]             # as the editions have it: the tag and the looks, then XLAB 20's first line
    return out


def data_file(kind: str) -> Path:
    """l10n/v20_<kind>.json of XLAB 20, l10n/v20_<kind>_<edition>.json of an edition"""
    return ROOT / "l10n" / (f"v20_{kind}_{LAYOUT}.json" if LAYOUT else f"v20_{kind}.json")


def dump(d: Path) -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import m9_v20
    import m9_v20_font
    import m9_v20_looks as lk
    bf, font1, luts0 = ((d / n).read_bytes() for n in ("bf547.bin", "font1.bin", "luts.bin"))
    font, chars, block = m9_v20_font.apply(font1)
    assert not m9_v20_font.check_font(font, font1)
    luts = lk.apply(luts0)
    assert not lk.check_luts(luts, luts0)
    mats = (lk.thumb_mats(luts0), lk.thumb_mats(luts))
    ps = m9_v20.patches(bf, chars, block, mats)
    (d / "bf547.out").write_bytes(m9_v20.apply(bf, chars, block, mats))
    (d / "font1.out").write_bytes(font)
    (d / "luts.out").write_bytes(luts)
    json.dump({"edition": NAME, "spans": [[p["addr"], len(p["new"])] for p in ps], "block": block,
               "chars": {k: [f"U+{ord(c):04X}", w, h] for k, (c, w, h) in chars.items()},
               "what": [p["what"] for p in ps]}, open(d / "out.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "dump":
        dump(Path(sys.argv[2]))
    else:
        for k, e in dict(editions(), **editions22(), **editions23()).items():
            print(f"{k:<8} {e['version']:<8} {e['line']} {e['title']}: " + ", ".join(l["label"] for l in e["looks"])
                  + f"   ({', '.join(sorted({l['file'] for l in e['looks']}))})")
