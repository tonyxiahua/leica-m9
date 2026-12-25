#!/usr/bin/env python3
"""Editions of XLAB 20: the same firmware with another set of four film looks (l10n/v20_editions.json).

XLAB 20 as released (5207, 5219, 800T, Pro 400H, X-TRA 400) is what every script builds when no edition is named;
nothing of it changes. An edition replaces, and nothing else:
    the four looks at the look values 1, 5, 3, 4        m9_v20_looks.SOURCES
    their names, emblems and descriptions               m9_v20.LOOK_OPTS / EMBLEMS / DESC, l10n/v20_desc_<edition>.json
    the lettering of the emblems                        m9_v20_pieces.PIECES, l10n/v20_pieces_<edition>.json
    the text of the menu's Firmware row                 l10n/promax20_<edition>_l10n.json
800T (value 2, with the halo that upstream's code adds for that value) stays in every edition.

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
NAME = os.environ.get("M9_EDITION", "")
VALUES = [1, 5, 3, 4]                                     # the look values an edition fills, in the order of its "looks"


def editions() -> dict:
    return json.load(open(FILE, encoding="utf-8")) if FILE.exists() else {}


def get(name: str | None = None) -> dict | None:
    """the edition named (default: the one of this run); None for XLAB 20 as released"""
    name = NAME if name is None else name
    if not name:
        return None
    eds = editions()
    assert name in eds, f"no edition {name!r} in {FILE.name} (there are: {', '.join(eds)})"
    ed = dict(eds[name], id=name)
    assert len(ed["looks"]) == 4 and all(set(l) >= {"file", "look", "label", "emblem"} for l in ed["looks"])
    assert sorted(ed["menu"]) == [0, 1, 2, 3, 4] and len(ed["version"]) <= 7
    return ed


ED = get()


ABOUT_PX = 136                                            # the about page's label: right of the code's square (x = 164..300)


def about_label(font1: bytes, ed: dict | None = None) -> str:
    """the text an edition shows on the about page in place of "XLAB Version"; checked against the font"""
    import m9_v20_font
    adv = m9_v20_font.advances(font1)
    text = (ed or ED)["about"]
    assert all(ord(c) in adv for c in text) and sum(adv[ord(c)] for c in text) <= ABOUT_PX, text
    return text


def data_file(kind: str) -> Path:
    """l10n/v20_<kind>.json of XLAB 20, l10n/v20_<kind>_<edition>.json of an edition"""
    return ROOT / "l10n" / (f"v20_{kind}_{NAME}.json" if NAME else f"v20_{kind}.json")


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
        for k, e in editions().items():
            print(f"{k:<8} {e['version']:<8} {e['title']}: " + ", ".join(l["label"] for l in e["looks"]))
