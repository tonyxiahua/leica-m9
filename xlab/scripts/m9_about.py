#!/usr/bin/env python3
"""The about page of the MENU row "Firmware" as XLAB FILM's (XLAB 16, on Pro Max v1.3).

    python3 scripts/m9_about.py            # prints the patches

Pro Max v1.3 draws that page itself (its tools/setpage.py, step 67; popup draw 0xa573c for the row
0x10f2): black screen, three cards from the table 0xd3fcc {y, height}, then eight texts from the table
0xd3f4c {string, colour, x (negative: from the right edge), y, font}. The strings sit in one block at
0x3a64c: "About", "Free, open source, unofficial", "Author" (translated through TRANS), then its title,
its author's name, "GitHub" and the address.

This patch keeps the routine and changes what it shows:
  * first card: the XLAB FILM wordmark (a 132 x 12 picture in four grey levels, l10n/xlab_film_wordmark.txt,
    drawn by the new routine `logo` with the firmware's rectangle fill, one pixel at a time), under it
    "Leica M9 · XLAB Version" and the translated "Free, open source, unofficial";
  * second card: "Author" / "XLAB FILM";  third card: "Website" (a new TRANS key) / "xlabfilm.com";
  * the first three strings stay where they are; the others are packed into the rest of the block.
The routine's last instructions (R0 = 0; UNLINK; restore; RTS) become a jump to `logo`, which ends the
same way. `logo` and its picture go into Pro Max's custom-INFO key handler 0xcabac..0xcadd4 (552 bytes),
which nothing reaches once XLAB's "INFO off" patch has put the stock handler back into the INFO page's
method table (m9_base12); check() makes sure the slot is the only reference into it.
The LICENSE of the repository and its README keep Pro Max's author and copyright.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import m9_menu_tabs as mt  # noqa: E402  (XAsm, reference search, instruction check)

B = 0x20000
AB_POP, AB_TAIL = 0xA573C, 0xA57E6                # popup draw; its "R0 = 0; UNLINK; ..." ending
LINES, N_LINES, CARDS, N_CARDS = 0xD3F4C, 8, 0xD3FCC, 3
STR, STR_END = 0x3A64C, 0x3A6B6
KEEP = [("About", 0x3A64C), ("Free, open source, unofficial", 0x3A652), ("Author", 0x3A670)]
FREE_STR = 0x3A677                                # the block from here on is rewritten
T_BACK = 0xC0AC2                                  # "MENU: back"
KEYH, KEYH_END, KEYH_SLOT = 0xCABAC, 0xCADD4, 0xFCD0C      # Pro Max's custom-INFO key handler and its slot
KEYH_END14 = 0xCADAC                                  # where that handler ends in Pro Max v1.4
FILLR = 0x27418
WHITE, SUB, CARD_BG = 0xFFFFFF00, 0x948E8E00, 0x1F1C1C00   # Pro Max's colours (#ffffff, #8e8e94, #1c1c1f)
FONT1 = 3
TITLE, NAME, SITE_KEY, SITE = "Leica M9 \u00b7 XLAB Version", "XLAB FILM", "Website", "xlabfilm.com"
LOGO_X, LOGO_Y = 16, 46
WORDMARK = ROOT / "l10n" / "xlab_film_wordmark.txt"
# string, colour, x, y of the line (the firmware's pen position for a 20 px line box in font 1 is its top)
PAGE = [("About", WHITE, 10, 5), (T_BACK, SUB, -10, 5),
        (TITLE, WHITE, 16, 68), ("Free, open source, unofficial", SUB, 16, 92),
        ("Author", SUB, 16, 132), (NAME, WHITE, -16, 132),
        (SITE_KEY, SUB, 16, 177), (SITE, WHITE, 16, 203)]
PAGE_CARDS = [(34, 84), (122, 40), (166, 66)]


def wordmark() -> tuple[int, int, bytes]:
    w, h, hx = WORDMARK.read_text().split()
    w, h, data = int(w), int(h), bytes.fromhex(hx)
    assert w % 4 == 0 and len(data) == w // 4 * h
    return w, h, data


def palette() -> list[int]:
    """the four grey levels on the card colour, in the firmware's colour words (B, G, R, 0 from the top byte)"""
    def mix(k):
        ch = [(CARD_BG >> s) & 0xFF for s in (24, 16, 8)]
        ch = [round(c + (255 - c) * k / 3) for c in ch]
        return ch[0] << 24 | ch[1] << 16 | ch[2] << 8
    return [CARD_BG] + [mix(k) for k in (1, 2, 3)]


def code() -> mt.XAsm:
    w, h, data = wordmark()
    a = mt.XAsm(KEYH)
    # entered by a jump from the end of Pro Max's popup draw: its frame is still there, R4-R7 / P4-P5 are free
    a.label("logo")
    a.la("P5", "lg_data"); a.li("R7", 0)
    a.label("lg_y"); a.li("R6", 0)
    a.label("lg_b"); a.ldb("R5", "P5", 0); a.add7("P5", 1); a.li("P4", 4)
    a.label("lg_p")
    a.li("R0", 3); a.and_("R0", "R5", "R0"); a.lsr("R5", 2); a.cmp("R0", "==", 0); a.if_cc("lg_s")
    a.la("P0", "lg_pal"); a.mov("P1", "R0"); a.idx("P0", "P0", "P1"); a.ld32("R4", "P0", 0)
    a.mov("R0", "R6"); a.add7("R0", LOGO_X); a.mov("R1", "R7"); a.add7("R1", LOGO_Y); a.li("R2", 1); a.li("R3", 1); a.call(FILLR)
    a.label("lg_s")
    a.add7("R6", 1); a.add7("P4", -1); a.cmp("P4", "==", 0); a.if_cc("lg_p", neg=True)
    a.li16("R0", w); a.cmp("R6", "<", "R0"); a.if_cc("lg_b")
    a.add7("R7", 1); a.li("R0", h); a.cmp("R7", "<", "R0"); a.if_cc("lg_y")
    a.li("R0", 0); a.unlink(); a.pop(4, 4); a.rts()
    a.align(4); a.label("lg_pal"); a.data(b"".join(struct.pack("<I", c) for c in palette()))
    a.label("lg_data"); a.data(data)
    return a


def check(img: bytes) -> None:
    def at(addr, hexs, what):
        got = img[addr - B:addr - B + len(hexs) // 2].hex()
        assert got == hexs, f"{what} at {addr:#x}: {got}, expected {hexs}"
    at(AB_POP, "0032" "01e41600" "02e1f210", "about page draw")
    at(0xA5772, "0de1cc3f4de10d00" "1f60", "about page: cards table and count")
    at(0xA57A6, "0ce14c3f4ce10d00" "4760", "about page: text table and count")
    at(AB_TAIL - 6, "ff67" "070c" "e613" "0060" "01e80000" "a405" "1000", "about page: end of the text loop and return")
    at(FILLR, "00e80700", "fillr")
    old = b"About\0Free, open source, unofficial\0Author\0Leica M9 Pro Max\0" + "布乐松".encode() + b"\0GitHub\0github.com/LiJianle/leica-m9\0"
    assert img[STR - B:STR_END - B] == old, "the about page's strings are not Pro Max v1.3's"
    for s, addr in KEEP:
        assert img[addr - B:addr - B + len(s) + 1] == s.encode() + b"\0"
    assert mt._cstr(img, T_BACK) == "MENU: back"
    want = [(0x3A64C, WHITE, 10, 5, 3), (T_BACK, SUB, -10, 5, 3), (0x3A677, WHITE, 16, 46, 2), (0x3A652, SUB, 16, 76, 3),
            (0x3A670, SUB, 16, 120, 3), (0x3A688, WHITE, -16, 120, 3), (0x3A692, SUB, 16, 165, 3), (0x3A699, WHITE, 16, 191, 3)]
    got = [struct.unpack_from("<IIhhI", img, LINES - B + i * 16) for i in range(N_LINES)]
    assert got == want, "the about page's text table is not Pro Max v1.3's"
    assert struct.unpack_from("<6H", img, CARDS - B) == (34, 72, 110, 40, 154, 68), "the about page's cards changed"
    refs = sorted(a for a, _t in mt._refs(img, STR, STR_END))
    assert refs == sorted(LINES + i * 16 for i in (0, 2, 3, 4, 5, 6, 7)), f"the string block is referred to from {[hex(r) for r in refs]}"
    # Pro Max v1.4: the handler is 40 bytes shorter and the DELETE panel's key code follows it (0xcadac, entered
    # from 0x8dbfa); the logo still fits in front of that
    kh = mt._refs(img, KEYH, KEYH_END14 if mt.V14 else KEYH_END)
    assert kh in ([(KEYH_SLOT, KEYH)], []), f"custom-INFO key handler: {kh}"


def patches(img: bytes) -> list[dict]:
    check(img)
    out = []

    def put(addr, new, what):
        out.append({"addr": addr, "old": img[addr - B:addr - B + len(new)], "new": bytes(new), "what": what})

    # strings: the three translated keys stay, the rest of the block is packed anew
    pos, blob = {s: a for s, a in KEEP}, b""
    for s in (TITLE, NAME, SITE_KEY, SITE):
        pos[s] = FREE_STR + len(blob)
        blob += s.encode("utf-8") + b"\0"
    assert FREE_STR + len(blob) <= STR_END
    put(FREE_STR, blob.ljust(STR_END - FREE_STR, b"\0"), "about page strings: title, name, 'Website', address")
    table = b"".join(struct.pack("<IIhhI", s if isinstance(s, int) else pos[s], c, x, y, FONT1) for s, c, x, y in PAGE)
    assert len(PAGE) == N_LINES and len(PAGE_CARDS) == N_CARDS
    put(LINES, table, "about page text table")
    put(CARDS, b"".join(struct.pack("<HH", *c) for c in PAGE_CARDS), "about page cards")
    a = code(); body = a.assemble()
    end = KEYH_END14 if mt.V14 else KEYH_END
    assert KEYH + len(body) <= end, f"logo: {len(body)} bytes, room {end - KEYH}"
    s = mt.XAsm(AB_TAIL); s.jump_l(a.labels["logo"]); sb = s.assemble()
    put(AB_TAIL, sb, "about page draw: return -> JUMP.L logo")
    put(KEYH, body, f"logo ({len(body)} of {end - KEYH} bytes): draws the wordmark, then returns as the page draw did")
    import m9_info_iso
    out[-1]["verified"] = m9_info_iso.verify(s) + mt._verify_code(a, a.listing)
    return out


def apply(img: bytes) -> bytes:
    assert struct.unpack_from("<I", img, KEYH_SLOT - B)[0] != KEYH, "apply XLAB's INFO patches first: the room is Pro Max's custom-INFO key handler"
    assert not mt.V14 or mt._refs(img, KEYH, KEYH_END14) == [], "apply XLAB's INFO patches first: the panel's key code still goes to the custom-INFO key handler"
    out = bytearray(img)
    for p in patches(img):
        o = p["addr"] - B
        assert out[o:o + len(p["old"])] == p["old"]
        out[o:o + len(p["new"])] = p["new"]
    return bytes(out)


if __name__ == "__main__":
    import m9_base12
    m9_base12.configure("v1.3")
    try:
        bf = m9_base12.base_bf547()
    finally:
        m9_base12.restore()
    for p in patches(bf):
        print(f"{p['addr']:#x}: {len(p['new'])} bytes  {p['what']}" + (f"  [{p['verified']} instructions checked]" if "verified" in p else ""))
