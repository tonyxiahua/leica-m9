#!/usr/bin/env python3
"""XLAB 20: FONT1 carries the lettering of the film emblems as characters (l10n/v20_pieces.json, made by
m9_v20_pieces.py) and the description texts of the film page as a block of bytes (l10n/v20_desc.json).

The font file (Pro Max v1.3's smoothed FONT1): pictures from offset 0, then a table of 12-byte entries, one a code
point, then 16 bytes {?, code points, offset of the table, ?}. An entry: s8 x, s8 y, u8 w, u8 h (Leica's picture, one
bit a pixel), u8 advance, 3 bytes = offset of a smooth picture (0 = none), u32 offset of Leica's picture.
A smooth picture: s8 x, s8 y, u8 w, u8 h, then w * h bytes of coverage 0..16 (Pro Max's aa_char draws it on the LCD in
the text colour). Pro Max emptied the Chinese characters no text of its own uses (w = h = 0) and put its smooth
pictures into their room; 16980 code points draw nothing, and their old pictures are bytes nothing reads.

Here: each piece takes one code point that draws nothing so far (the first ones from FIRST_CP up) and a stretch of
bytes no entry uses. The text block (m9_v20: MAGIC, u16 offset[language][line] from the block's start, strings in
UTF-8 with a NUL each) takes another such stretch, at an offset that is a multiple of 4. The file keeps its size; no
existing entry and no byte an entry uses is touched. check_font() is what the gate runs on a changed FONT1.

    python3 scripts/m9_v20_font.py FONT1.bin      # prints where the pieces go
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import json  # noqa: E402

import m9_v20_pieces  # noqa: E402

import m9_v20_edition  # noqa: E402

DESC = m9_v20_edition.data_file("desc")                 # l10n/v20_desc.json; an edition has its own

FIRST_CP = 0x9E00
MAX_NEW = 32                                             # characters a build may add
MAX_CHANGED = 17408                                      # bytes of the picture area a build may change (until 2026-12-26: 16384;
#                                                          XLAB 20 changes 16.3 thousand, the pick with the longest texts 16685)


def entries(font: bytes):
    """-> offset of the table, [(x, y, w, h, advance, smooth offset, picture offset)] by code point"""
    _a, n, table, _b = struct.unpack_from("<4I", font, len(font) - 16)
    n = min(n, (len(font) - 16 - table) // 12)
    out = []
    for cp in range(n):
        x, y, w, h, adv, a0, a1, a2, bmp = struct.unpack_from("<bbBBBBBBI", font, table + cp * 12)
        out.append((x, y, w, h, adv, a0 | a1 << 8 | a2 << 16, bmp))
    return table, out


def used_map(font: bytes) -> bytearray:
    """1 for every byte of the picture area an entry may read (Leica's pictures counted with whole bytes a row)"""
    table, ents = entries(font)
    used = bytearray(table)
    for _x, _y, w, h, _adv, aa, bmp in ents:
        if w and h:
            n = ((w + 7) // 8) * h
            assert bmp + n <= table, "a picture reaches into the table"
            used[bmp:bmp + n] = b"\1" * n
        if aa:
            aw, ah = font[aa + 2], font[aa + 3]
            assert aa + 4 + aw * ah <= table
            used[aa:aa + 4 + aw * ah] = b"\1" * (4 + aw * ah)
    return used


def free_runs(used: bytearray, least: int) -> list:
    out, i, n = [], 0, len(used)
    while i < n:
        j = used.find(b"\1", i)
        j = n if j < 0 else j
        if j - i >= least:
            out.append((i, j))
        i = j + 1
        while i < n and used[i]:
            i += 1
    return out


def advances(font: bytes) -> dict:
    """code point -> advance, for the characters that draw something (the rule of m9_gate._font_map)"""
    _t, ents = entries(font)
    return {cp: e[4] for cp, e in enumerate(ents) if (e[2] or e[3]) and (cp in (0x20, 0x3000) or e[2] * e[3] > 1)}


def text_block(font: bytes, desc: dict | None = None) -> bytes:
    """The description lines of every language as one block; every line is checked against the font."""
    import m9_v20 as v
    adv = advances(font)
    desc = desc or m9_v20_edition.descriptions(DESC, lambda t: sum(adv.get(ord(c), 999) for c in t), v.LINE_WIDE)
    head = 4 + 2 * len(v.LANGS) * v.NS
    offs, strs, seen = [], b"", {}
    for lang in v.LANGS:
        items = desc[lang]
        assert len(items) == len(v.DESC), f"{lang}: {len(items)} items, the page has {len(v.DESC)}"
        for n, lines in enumerate(items):
            assert len(lines) == 2
            for line in lines:
                miss = [c for c in line if ord(c) not in adv]
                assert not miss, f"{lang} {line!r}: the font has no picture for {''.join(miss)!r}"
                px, limit = sum(adv[ord(c)] for c in line), v.LINE_WIDE if n in v.WIDE else v.LINE_PX
                assert px <= limit, f"{lang} {line!r}: {px} px, the place holds {limit}"
                raw = line.encode("utf-8") + b"\0"
                if raw not in seen:
                    seen[raw] = head + len(strs); strs += raw
                offs.append(seen[raw])
    assert head + len(strs) < 0x10000
    return struct.pack("<I", v.MAGIC) + struct.pack(f"<{len(offs)}H", *offs) + strs


def apply(font: bytes, pieces: dict | None = None, desc: dict | None = None):
    """-> new font, {piece: (character, width, height)}, offset of the text block"""
    pieces = pieces or m9_v20_pieces.load()
    assert len(pieces) <= MAX_NEW
    table, ents = entries(font)
    used = used_map(font)
    block = text_block(font, desc)
    # the unused stretches, largest first; every picture goes into the first one that still has room for it
    runs = [list(r) for r in sorted(free_runs(used, 256), key=lambda r: (r[0] - r[1], r[0]))]
    blank = [cp for cp in range(FIRST_CP, len(ents)) if ents[cp][2] == 0 and ents[cp][3] == 0 and ents[cp][5] == 0]
    assert len(blank) >= len(pieces)
    out, chars = bytearray(font), {}
    for (name, (w, h, data)), cp in zip(pieces.items(), blank):
        need = 4 + w * h
        run = next((r for r in runs if r[1] - r[0] >= need), None)
        assert run, f"no stretch of {need} unused bytes in the font for {name}"
        pos = run[0]; run[0] += need
        assert len(data) == w * h and max(data) <= 16 and 0 < w < 256 and 0 < h < 256 and pos < 1 << 24
        out[pos:pos + need] = struct.pack("<bbBB", 0, 0, w, h) + data
        bmp = ents[cp][6]
        out[table + cp * 12:table + cp * 12 + 12] = struct.pack("<bbBBB", 0, 0, 0, 0, 0) + pos.to_bytes(3, "little") + struct.pack("<I", bmp)
        chars[name] = (chr(cp), w, h)
    trun = next((r for r in runs if r[1] - (r[0] + 3 & ~3) >= len(block)), None)
    assert trun, f"no stretch of {len(block)} unused bytes for the texts"
    at = trun[0] + 3 & ~3
    out[at:at + len(block)] = block
    assert len(out) == len(font)
    return bytes(out), chars, at


def check_font(new: bytes, ref: bytes) -> list:
    """What a changed FONT1 may differ in from the reference font: new smooth-only characters at code points that
    drew nothing, and bytes of the picture area that no entry of the reference reads (the new pictures, the text
    block). Nothing an existing character uses may change. -> problems (Chinese, for the gate)"""
    errs = []
    if len(new) != len(ref):
        return [f"字库大小变了（{len(ref)} -> {len(new)}）"]
    if new[-16:] != ref[-16:]:
        return ["字库尾部 16 字节变了"]
    table, old = entries(ref)
    _t, cur = entries(new)
    if new[table + len(old) * 12:] != ref[table + len(old) * 12:]:
        errs.append("字形表之后的字节变了")
    used = used_map(ref)
    added = []
    for cp, (a, b) in enumerate(zip(old, cur)):
        if a == b:
            continue
        if a[2] or a[3] or a[5]:
            errs.append(f"U+{cp:04X} 原来有字形，不能改"); continue
        if b[2] or b[3] or b[4] or not b[5] or b[6] != a[6]:
            errs.append(f"U+{cp:04X} 的新条目不是“只有平滑字形、不占宽度”的形式"); continue
        aa = b[5]
        if aa + 4 > table:
            errs.append(f"U+{cp:04X} 的字形在字形区之外"); continue
        w, h = new[aa + 2], new[aa + 3]
        if not w or not h or aa + 4 + w * h > table:
            errs.append(f"U+{cp:04X} 的字形大小不对或超出字形区"); continue
        if any(used[aa:aa + 4 + w * h]):
            errs.append(f"U+{cp:04X} 的字形压在原有字形的数据上"); continue
        if max(new[aa + 4:aa + 4 + w * h]) > 16:
            errs.append(f"U+{cp:04X} 的字形有超过 16 的覆盖值"); continue
        added.append((aa, aa + 4 + w * h))
    if len(added) > MAX_NEW:
        errs.append(f"新增字形 {len(added)} 个，超过上限 {MAX_NEW} 个")
    added.sort()
    if any(a[1] > b[0] for a, b in zip(added, added[1:])):
        errs.append("新增字形互相重叠")
    diff = [i for i in range(table) if new[i] != ref[i]]
    hit = [i for i in diff if used[i]]
    if hit:
        errs.append(f"字形区有 {len(hit)} 个字节改在原有字形用到的位置上（第一处 {hit[0]:#x}）")
    if len(diff) > MAX_CHANGED:
        errs.append(f"字形区改了 {len(diff)} 字节，超过上限 {MAX_CHANGED}")
    return errs


if __name__ == "__main__":
    f = Path(sys.argv[1]).read_bytes()
    new, chars, at = apply(f)
    print({k: (f"U+{ord(c):04X}", w, h) for k, (c, w, h) in chars.items()})
    print(f"text block at {at:#x}, {len(text_block(f))} bytes")
    print("check:", check_font(new, f) or "ok", "| changed bytes:", sum(a != b for a, b in zip(new, f)))
