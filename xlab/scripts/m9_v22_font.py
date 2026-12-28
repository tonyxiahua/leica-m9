#!/usr/bin/env python3
"""XLAB 22 (on Pro Max v1.4): the Latin letters, digits and signs of FONT1 and FONT2 as Pro Max v1.3 had them.

Pro Max v1.4 redrew the smooth pictures of about ninety characters below U+3000 in each of the two fonts from
another typeface (its "LG1052") and gave most of them another advance: the digits are no longer all 10 px (FONT1)
/ 12 px (FONT2) wide, the space is a pixel narrower. The owner keeps the lettering XLAB has had so far, and XLAB's
own pages and texts were laid out with those widths.

What relatin() does with a v1.4 font and the v1.3 font of the same name (the format is described in m9_v20_font):
  * the characters it touches: code points below U+3000 whose advance or smooth picture differs between the two
    (Leica's one-bit picture and its box must be the same in both, and are);
  * each gets v1.3's advance, and v1.3's smooth picture written into bytes of v1.4's file that no entry reads -
    counting the pictures these very characters had in v1.4 as unread, since nothing points at them any more.
    The smallest stretch that holds a picture is taken (ties: the lowest address), characters in ascending order,
    so the result is the same every time and the large stretches stay for what XLAB 20's script adds;
  * every other entry (Chinese, Japanese, v1.4's dot-matrix characters from U+E100 up, its new characters), every
    byte an entry reads, the size and the end of the file stay as they are in v1.4.

FONT1 needs one more step, pack(). XLAB 20's script writes the lettering of the film emblems (27 pictures, up to
1140 bytes each) and the description texts (one block of about 5.4 KB) into bytes of FONT1 that no entry reads, and
takes the largest such stretches. Pro Max v1.3 left 347 KB unread with stretches of up to 10 KB; v1.4 filled most
of that with its dot-matrix characters: 104 KB are left in 2185 pieces, one of 6.8 KB and none of the others
longer than 512 bytes. pack() makes room without changing what any character looks like: it empties the two
longest stretches that hold no picture of Leica's (KEEP_FREE; 10.8 and 7.7 KB) and places every smooth picture
again, the largest first, each into the smallest gap that holds it, outside those two. Leica's one-bit pictures
stay where they are. Entries change in their three offset bytes only. check_same() compares the result with the
font it was made from, character by character: box, advance, both pictures; and looks for two pictures on one byte.

FONT2 gets shorter, shrink(). The camera copies FONT1, FONT2 and the word list GUI/TRANS one behind the other into
4 MB of memory, and Pro Max keeps its grain and date-stamp data in the end of those from 0x175b000 on, so the three
together may take 3401984 bytes. The two fonts have had the same size since the stock firmware and leave 155 KB for
the word list. Pro Max v1.4's own word list is 140 KB; with XLAB's six other languages it is 167 KB (XLAB 19 on
v1.3: 154.5 KB, 800 bytes to spare). FONT2 holds 620 KB that no entry reads. shrink() takes SHRINK2 = 32768 bytes
out of it: the table and the end of the file move down by that much, and the pictures that lay in the last 32768
bytes of the picture area go into unread stretches below (the largest first, each into the smallest stretch that
holds it; an entry changes in the offset of a moved picture only). What the loader needs is in the file itself:
0x4bd8c finds the lump and its size by name, copies it, takes the last 20 bytes as the font's record and adds the
address it copied to onto the table's offset in it; the word list is found the same way (0x4be1c). No instruction
of the main program loads an address inside the copy of FONT2 or of the word list (looked for 2026-12-26: only
0x141c700, FONT1's start, and addresses from 0x175b000 up). FONT1 keeps its size, so everything XLAB reads in it
by address stays where it is. check_shrunk() compares the result with the font it was made from.

The gate does not take a font like this as a "change": for the base Pro Max v1.4 the fonts it compares a package
with are derive(...) of this file (m9_gate.Base.leaf, the base's "latin_from"), and their SHA-256 is in the policy.

    python3 scripts/m9_v22_font.py               # prints what changes in the two fonts
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import m9_v20_font as vf  # noqa: E402

LIMIT_CP = 0x3000
MIN_RUN = 8
KEEP_FREE = 2                                            # pack(): this many of the longest stretches stay empty
SHRINK2 = 0x8000                                         # shrink(): FONT2 gets this much shorter (a multiple of 32)


def _smooth(font: bytes, e) -> bytes:
    aa = e[5]
    return font[aa:aa + 4 + font[aa + 2] * font[aa + 3]] if aa else b""


def _leica(font: bytes, e) -> bytes:
    return font[e[6]:e[6] + ((e[2] + 7) // 8) * e[3]] if e[2] and e[3] else b""


def which(new: bytes, old: bytes) -> list[int]:
    """The code points relatin() puts back: below U+3000, advance or smooth picture not as in `old`."""
    tn, en = vf.entries(new)
    to, eo = vf.entries(old)
    assert (len(new), tn, len(en)) == (len(old), to, len(eo)), "the two fonts are not laid out alike"
    out = []
    for cp in range(min(LIMIT_CP, len(en))):
        a, b = eo[cp], en[cp]
        if a[4] == b[4] and _smooth(old, a) == _smooth(new, b):
            continue
        assert a[:4] == b[:4] and _leica(old, a) == _leica(new, b), f"U+{cp:04X}: Leica's picture differs too"
        out.append(cp)
    return out


def relatin(new: bytes, old: bytes) -> bytes:
    """`new` (Pro Max v1.4's font) with the advances and smooth pictures of `old` (v1.3's) for which(new, old)."""
    cps = which(new, old)
    table, en = vf.entries(new)
    _t, eo = vf.entries(old)
    out = bytearray(new)
    # entries of the characters first lose their smooth picture: what only they read becomes room
    for cp in cps:
        out[table + cp * 12 + 5:table + cp * 12 + 8] = bytes(3)
    used = vf.used_map(bytes(out))
    runs = [list(r) for r in vf.free_runs(used, MIN_RUN)]
    for cp in cps:
        x, y, w, h, adv, _aa, bmp = eo[cp]
        pic = _smooth(old, eo[cp])
        pos = 0
        if pic:
            fit = [r for r in runs if r[1] - r[0] >= len(pic)]
            assert fit, f"U+{cp:04X}: no {len(pic)} unread bytes left in the font"
            run = min(fit, key=lambda r: (r[1] - r[0], r[0]))
            pos = run[0]; run[0] += len(pic)
            assert 0 < pos < 1 << 24 and pos + len(pic) <= table
            out[pos:pos + len(pic)] = pic
        out[table + cp * 12:table + cp * 12 + 12] = struct.pack("<bbBBB", x, y, w, h, adv) + pos.to_bytes(3, "little") + struct.pack("<I", bmp)
    res = bytes(out)
    problems = check(res, new, old)
    assert not problems, problems
    return res


def check(res: bytes, new: bytes, old: bytes) -> list[str]:
    """What must hold for res = relatin(new, old), looked at from the outside."""
    errs = []
    if len(res) != len(new) or res[-16:] != new[-16:]:
        return ["the size or the end of the font changed"]
    table, en = vf.entries(new)
    _t, eo = vf.entries(old)
    _t, er = vf.entries(res)
    if res[table + len(en) * 12:] != new[table + len(en) * 12:]:
        errs.append("bytes behind the table changed")
    cps = set(which(new, old))
    for cp, (a, b, r) in enumerate(zip(eo, en, er)):
        if cp in cps:
            if r[:5] != a[:5] or r[6] != a[6] or _smooth(res, r) != _smooth(old, a) or _leica(res, r) != _leica(old, a):
                errs.append(f"U+{cp:04X} is not v1.3's character")
        elif r != b or _smooth(res, r) != _smooth(new, b) or _leica(res, r) != _leica(new, b):
            errs.append(f"U+{cp:04X} changed, or a byte it reads did")
    # no two smooth pictures of the result share a byte unless they did so in v1.4
    spans = sorted((r[5], r[5] + 4 + res[r[5] + 2] * res[r[5] + 3], cp) for cp, r in enumerate(er) if cp in cps and r[5])
    for (a0, a1, c0), (b0, _b1, c1) in zip(spans, spans[1:]):
        if b0 < a1:
            errs.append(f"U+{c0:04X} and U+{c1:04X} overlap")
    return errs


def _spans(font: bytes):
    """-> table offset, entries, bytearray with 1 where a picture of Leica's lies, {smooth offset: size}"""
    table, ents = vf.entries(font)
    leica = bytearray(table)
    smooth = {}
    for _x, _y, w, h, _adv, aa, bmp in ents:
        if w and h:
            n = ((w + 7) // 8) * h
            leica[bmp:bmp + n] = b"\1" * n
        if aa:
            smooth[aa] = 4 + font[aa + 2] * font[aa + 3]
    return table, ents, leica, smooth


def pack(font: bytes, keep_free: int = KEEP_FREE) -> bytes:
    """The same characters with the smooth pictures placed again, so that the longest stretches are unread."""
    table, ents, leica, smooth = _spans(font)
    gaps = [list(r) for r in vf.free_runs(leica, 1)]                 # where no picture of Leica's lies
    longest = sorted(gaps, key=lambda r: (r[0] - r[1], r[0]))[:keep_free]
    gaps = [g for g in gaps if g not in longest]
    out = bytearray(font)
    for lo, hi in gaps + longest:                                    # what was there is no picture any more
        out[lo:hi] = bytes(hi - lo)
    new = {}
    for aa, n in sorted(smooth.items(), key=lambda kv: (-kv[1], kv[0])):
        fit = [g for g in gaps if g[1] - g[0] >= n]
        assert fit, f"no gap of {n} bytes left for the picture at {aa:#x}"
        g = min(fit, key=lambda r: (r[1] - r[0], r[0]))
        new[aa] = g[0]
        out[g[0]:g[0] + n] = font[aa:aa + n]
        g[0] += n
    for cp, e in enumerate(ents):
        if e[5]:
            out[table + cp * 12 + 5:table + cp * 12 + 8] = new[e[5]].to_bytes(3, "little")
    res = bytes(out)
    problems = check_same(res, font)
    assert not problems, problems
    used = vf.used_map(res)
    assert all(not any(used[lo:hi]) for lo, hi in longest)
    return res


def check_same(res: bytes, ref: bytes) -> list[str]:
    """res draws what ref draws: every entry but its smooth offset, both pictures of every character; in res no two
    pictures share a byte."""
    if len(res) != len(ref) or res[-16:] != ref[-16:]:
        return ["the size or the end of the font changed"]
    table, ea = vf.entries(ref)
    _t, eb = vf.entries(res)
    errs = []
    if res[table + len(ea) * 12:] != ref[table + len(ea) * 12:]:
        errs.append("bytes behind the table changed")
    for cp, (a, b) in enumerate(zip(ea, eb)):
        if a[:5] != b[:5] or a[6] != b[6] or bool(a[5]) != bool(b[5]) or _smooth(ref, a) != _smooth(res, b) or _leica(ref, a) != _leica(res, b):
            errs.append(f"U+{cp:04X} is not the same character")
    _t, _e, leica, smooth = _spans(res)
    seen = bytearray(leica)
    for aa, n in sorted(smooth.items()):
        if aa + n > table or any(seen[aa:aa + n]):
            errs.append(f"the picture at {aa:#x} lies on another one or outside the picture area")
        seen[aa:aa + n] = b"\1" * n
    return errs[:20]


def _pictures(font: bytes, ents) -> list:
    """per entry: ((offset, size) of Leica's picture or None, (offset, size) of the smooth one or None)"""
    out = []
    for _x, _y, w, h, _adv, aa, bmp in ents:
        out.append(((bmp, ((w + 7) // 8) * h) if w and h else None, (aa, 4 + font[aa + 2] * font[aa + 3]) if aa else None))
    return out


def shrink(font: bytes, n: int = SHRINK2) -> bytes:
    """The same characters in a file n bytes shorter (see the head of this file)."""
    table, ents = vf.entries(font)
    assert n > 0 and n % 32 == 0
    cut = table - n
    pics = _pictures(font, ents)
    move = sorted({p for pair in pics for p in pair if p and p[0] + p[1] > cut}, key=lambda p: (-p[1], p[0]))
    gaps = [list(r) for r in vf.free_runs(vf.used_map(font)[:cut], 1)]
    if gaps and gaps[0][0] == 0:
        gaps[0][0] = 4                                   # the offset 0 means "no smooth picture"
    out = bytearray(font[:cut])
    new = {}
    for off, size in move:
        fit = [g for g in gaps if g[1] - g[0] >= size]
        assert fit, f"no unread stretch of {size} bytes below {cut:#x}"
        g = min(fit, key=lambda r: (r[1] - r[0], r[0]))
        new[(off, size)] = g[0]
        out[g[0]:g[0] + size] = font[off:off + size]
        g[0] += size
    tab = bytearray(font[table:])
    for cp, (leica, smooth) in enumerate(pics):
        if leica in new:
            struct.pack_into("<I", tab, cp * 12 + 8, new[leica])
        if smooth in new:
            tab[cp * 12 + 5:cp * 12 + 8] = new[smooth].to_bytes(3, "little")
    assert struct.unpack_from("<I", tab, len(tab) - 8)[0] == table
    struct.pack_into("<I", tab, len(tab) - 8, cut)
    res = bytes(out) + bytes(tab)
    problems = check_shrunk(res, font, n)
    assert not problems, problems
    return res


def check_shrunk(res: bytes, ref: bytes, n: int = SHRINK2) -> list[str]:
    """res is ref made n bytes shorter and draws what ref draws: the same entries (a picture's offset apart), both
    pictures of every character byte for byte; below the new table only bytes no entry of ref reads are different;
    a picture that moved lies on no other picture."""
    table, ea = vf.entries(ref)
    cut = table - n
    if len(res) != len(ref) - n:
        return [f"the font is {len(ref) - len(res)} bytes shorter, not {n}"]
    tb, eb = vf.entries(res)
    if tb != cut or len(ea) != len(eb):
        return ["the table is not where it should be, or has another number of entries"]
    errs = []
    if res[-16:-8] + res[-4:] != ref[-16:-8] + ref[-4:] or res[tb + len(eb) * 12:-16] != ref[table + len(ea) * 12:-16]:
        errs.append("bytes behind the table changed")
    used = vf.used_map(ref)
    if any(res[i] != ref[i] and used[i] for i in range(cut)):
        errs.append("a byte that an entry reads changed below the table")
    seen = bytearray(used[:cut])
    pa, pb = _pictures(ref, ea), _pictures(res, eb)
    placed = set()
    for cp, (a, b) in enumerate(zip(ea, eb)):
        (la, sa), (lb, sb) = pa[cp], pb[cp]
        same = a[:5] == b[:5] and (la is None) == (lb is None) and (sa is None) == (sb is None)
        if same and la is None:
            same = a[6] == b[6]                                        # an entry that draws nothing keeps its word
        for x, y in ((la, lb), (sa, sb)):
            if same and x:
                same = x[1] == y[1] and ref[x[0]:x[0] + x[1]] == res[y[0]:y[0] + y[1]] and y[0] + y[1] <= cut \
                    and (x[0] == y[0] or x[0] + x[1] > cut)            # only a picture that reached past the cut moves
                if same and x[0] != y[0] and y not in placed:
                    if any(seen[y[0]:y[0] + y[1]]):
                        errs.append(f"the picture moved to {y[0]:#x} lies on another one")
                    seen[y[0]:y[0] + y[1]] = b"\1" * y[1]
                    placed.add(y)
        if not same:
            errs.append(f"U+{cp:04X} is not the same character")
    return errs[:20]


def derive(leaf: str, new: bytes, old: bytes) -> bytes:
    """The font XLAB 22 starts from: leaf is GUI/FONT1 or GUI/FONT2, new Pro Max v1.4's, old v1.3's."""
    res = relatin(new, old)
    return pack(res) if leaf == "GUI/FONT1" else shrink(res)


if __name__ == "__main__":
    import m9_gate as g
    pol = g.load_policy()
    st = g.Stock(pol)
    b13 = g.Base(next(b for b in pol["bases"] if b["id"] == "promax_v1.3"), st.key)
    info = next((b for b in pol["bases"] if b["id"] == "promax_v1.4"), None) or \
        {"id": "promax_v1.4", "name": "Pro Max v1.4", "path": "bases/promax_v1.4/M9-2_014.UPD",
         "sha256": "66831ecb0c96d197b0b6f9f0be00728f7ce970da5beac6d251aceb3ab68be79e"}
    b14 = g.Base({k: v for k, v in info.items() if k not in ("latin_from", "derived_leaves")}, st.key)      # the file's own fonts
    for leaf in ("GUI/FONT1", "GUI/FONT2"):
        new, old = b14.leaf(leaf), b13.leaf(leaf)
        cps = which(new, old)
        res = derive(leaf, new, old)
        table, _e = vf.entries(new)
        t2, _e = vf.entries(res)
        print(f"{leaf}: {len(cps)} characters back to v1.3's: {''.join(chr(c) for c in cps if c > 0x20 and c != 0xA0)}")
        print(f"  size {len(new)} -> {len(res)}, sha256 {g.sha256(res)}")
        print(f"  bytes that differ from v1.4: picture area {sum(1 for i in range(t2) if res[i] != new[i])}, table "
              f"{sum(1 for i in range(len(res) - t2) if res[t2 + i] != new[table + i])}; unread bytes {vf.used_map(new).count(0)} -> {vf.used_map(res).count(0)}")
        runs = sorted((b - a for a, b in vf.free_runs(vf.used_map(res), 256)), reverse=True)
        print(f"  unread stretches of 256 bytes and more: {len(runs)}, the longest {runs[:6]}")
        print(f"  sha256 {g.sha256(res)}")
