#!/usr/bin/env python3
"""MENU in category pages (XLAB 16, on Pro Max v1.3): a title bar with the category's name and eight
segments, LEFT / RIGHT change the category, every page has at most six rows and does not scroll.

    python3 scripts/m9_menu_tabs.py            # prints the pages and the layout of the new code

    Color            saturation, contrast, sharpening, enhanced AWB, WB shift, colour management
    Image quality    DR optimizer, high ISO NR, high quality JPG, DNG setup
    Film simulation  film look, grain effect, date print            (Pro Max's own table, unchanged)
    Exposure         AUTO ISO, exp. comp. setup, bracketing, flash sync, auto slow sync
    Shooting         self timer, advance, lens detection, save user profile
    Display & card   auto review, histogram, monitor brightness, format SD card, folders, USB
    Camera           auto power off, acoustic signal, date, time, language
    Service          sensor cleaning, pixel mapping, reset, firmware

How Pro Max v1.3 shows a sub-page (static reading of its BF547 and its tools/filmmenu.py, 2026-12-20):
the MENU list object is built again from another row table. uiroot_build_menus 0x48cac calls fp_init
0xd2024 in place of menulist_init 0x54400; fp_init picks the table by the word fm_mode 0xc0a78 (0 main
list, 1 film, 2 picture) from the three pointers at 0x42338. With fm_mode != 0 the list is laid out by
fp_layout 0xd2164 (34 px rows from y = 32, no scrolling) and its draw 0x60cd0 adds a title line.
fp_key 0xd2064 opens a page on SET and goes back on MENU / LEFT.

What this patch does with that:
  * the main table 0x2aec8 stays ONE table, so Leica's own loops keep working on it as before: the
    mask loop 0x42f20 walks it to the terminator and sets every entry's state (hidden / shown), three
    more look for entries by setting id or options among the first 31 (see m9_menu_order). Its rows are
    put in page order, Pro Max's five picture rows move in from their table 0x42344, and the three rows
    that opened pages or the INFO layout (0x10fb, 0x10fc, 0x10f7) go: 36 entries and a terminator in
    the 38 slots the table has had since v1.2.
  * a page is a run of neighbours in that table (or all of Pro Max's film table). menulist_build 0x5430c
    takes an entry when its state is 0 or 2; the patch at 0x54368 asks tab_state instead, which answers
    "hidden" for the MENU list's entries outside the open page. Every other list gets the state as before.
    The film rows are not in the main table, so the mask loop never touches them; Pro Max kept them out
    of the snapshot profile by hiding the row that led to them. tab_state gives them the state of the
    Firmware row (same mask, no special case in the loop), so the film page is hidden there too.
  * fm_mode is the page, 1..8, and never 0 (its initial value becomes 1), so every page uses Pro Max's
    page layout and title line. tab_init (called where fp_init was) picks the page's table and, if the
    page has no visible row (snapshot profile: only saturation, format, date, time and language are
    shown), goes on to the next one in the direction of the last key.
  * keys: the list's key slot 0xfcfc4 points at tab_key. LEFT / RIGHT with no popup open change the
    page and build the list again the way Pro Max's SET-on-a-page-row did (uiroot_build_menus with
    0x00010001: selection back to the first row). Everything else goes to the handler that was in the
    slot (0xd6380); its last step no longer enters fp_key but the handler behind it (0xd4eb4), so MENU
    closes the menu from every page and fp_key 0xd2064..0xd2164 is not reached any more.
  * title line: the page's name on the left (tab_title), eight segments on the right (tab_bars; the
    open page's is red) in place of "MENU: back". The note under the film rows is drawn on page 3.
  * layout: a row whose state has become 1 since the list was built is hidden and takes no place
    (lay_ext), as Leica's own layout does.

Room for the new code (REGIONS): fp_key (256 bytes, see above), Pro Max's custom-INFO card routine
0xd4d30..0xd4eb4 (388 bytes) and draw 0xcc9f0..0xcca66 (118 bytes), and the end of the scheme-24 routine
0x2794c..0x279e2 (150 bytes, behind XLAB's meter code). The card routine is reached only from the
custom-INFO draw, which XLAB's "INFO off" patch takes out of the INFO page's method table (m9_base12);
check() makes sure that every reference into it comes from that draw or from the routine's own detour
0xa70d8..0xa710c, and apply() refuses an image in which the draw is still in the method table.
"""
from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
for _tools in (ROOT.parent / "tools", ROOT / "third_party/leica-m9-lijianle/tools"):
    if (_tools / "bfasm.py").exists():
        sys.path.insert(0, str(_tools))
from bfasm import Asm, regnum  # noqa: E402  (Pro Max's small assembler, MIT)

B = 0x20000
REC = 32
MAIN, MAIN_N, MAIN_SLOTS = 0x2AEC8, 34, 38        # Pro Max v1.3: 34 entries, then terminator copies up to slot 37
PICT, PICT_N = 0x42344, 5                         # its picture page
FILM, FILM_N = 0x5AF8C, 3                         # its film page
MAIN_SHA, PICT_SHA, FILM_SHA = "7efb8201", "a6fe5154", "5035eb6f"
LOOKED_AT = 31
BY_ID = (0x1026, 0x1021, 0x1005, 0x100D, 0x1006, 0x1016)
BY_OPTIONS = (0xE6288, 0xE62D8)
T_FILM, T_PICT = 0xC0A84, 0xC0A94                 # "Film simulation", "Image quality" (Pro Max's page titles)

# title key, rows (label, n-th entry with that label) or None = Pro Max's film table
PAGES = [
    ("Color", [("Color saturation", 0), ("Color saturation", 1), ("Contrast", 0), ("Sharpening", 0),
               ("Enhanced AWB", 0), ("WB shift", 0), ("Color managem.", 0)]),
    ("Image quality", [("DR optimizer", 0), ("High ISO NR", 0), ("High quality JPG", 0), ("DNG setup", 0)]),
    ("Film simulation", None),
    ("Exposure", [("AUTO ISO setup", 0), ("Exp. comp. setup", 0), ("Bracketing setup", 0), ("Bracketing setup", 1),
                  ("Flash sync", 0), ("Auto slow sync", 0)]),
    ("Shooting", [("Self timer", 0), ("Advance", 0), ("Lens detection", 0), ("Save user profile", 0)]),
    ("Display & card", [("Auto review", 0), ("Histogram", 0), ("Monitor brightness", 0), ("Format SD card", 0),
                        ("Folder managem.", 0), ("USB connection", 0)]),
    ("Camera", [("Auto power off", 0), ("Acoustic signal", 0), ("Date", 0), ("Time", 0), ("Language", 0)]),
    ("Service", [("Sensor cleaning", 0), ("Pixel mapping", 0), ("Reset", 0), ("Firmware", 0)]),
]
NT = len(PAGES)
FILM_PAGE = 1 + next(i for i, (_t, rows) in enumerate(PAGES) if rows is None)
DROP = [("Film simulation", 0), ("Image quality", 0), ("INFO layout", 0)]
NEW_TITLES = [t for t, _r in PAGES if t not in ("Image quality", "Film simulation")]
ROWS_MAX = 6                                      # rows a page can show (34 px each from y = 32)
MAIN_END = MAIN + MAIN_SLOTS * REC
# Leica's profile loop (0x42f20) hides entries by their mask, but only walks the main table. Pro Max kept the film
# rows out of the snapshot profile by hiding the row that led to them; here they follow an entry of the main table
# with the same mask (6) and no special case in that loop.
MASK_REF_KEY = ("Firmware", 0)
MASK_REF = MAIN + [k for _t, rows in PAGES if rows for k in rows].index(MASK_REF_KEY) * REC
PROFILE_LOOP, PROFILE_LOOP_END, PROFILE_LOOP_SHA = 0x42F20, 0x42FFE, "f13c1ec1"

# Pro Max v1.3 / stock addresses
UIROOT_P, MENU_OFF = 0x256768, 0x22F8             # pointer to uiroot; the MENU list inside it
FM_MODE = 0xC0A78                                 # +0 page, +4 direction of the last change (was: saved row)
MENU_INIT, MENU_BUILD, BUILD_MENUS = 0x54400, 0x5430C, 0x48CAC
IS_VISIBLE, FILLR = 0x57800, 0x27418
FP_INIT, FP_IS, FP_KEY, FP_KEY_END, KL_MAP = 0xD2024, 0xD203E, 0xD2064, 0xD2164, 0xB83D8
OLD_KEY, KEY_CHAIN = 0xD6380, 0xD4EB4             # handler in the slot; the one behind fp_key
KEY_SLOT = 0xFCFC4
LAY_NEXT = 0xD222A                                # fp_layout: next entry without moving down
CARD, CARD_END = 0xD4D30, 0xD4EB4                 # custom-INFO card routine (dead with "INFO off")
IC_DRAW, IC_DRAW_END = 0xCC9F0, 0xCCA66
DETOUR, DETOUR_END = 0xA70D8, 0xA710C             # piece of the card routine that lies elsewhere
ROOM, ROOM_END = 0x2794C, 0x279E2                   # tail of Pro Max's scheme-24 routine behind XLAB's meter code
REGIONS = [(FP_KEY, FP_KEY_END), (CARD, CARD_END), (IC_DRAW, IC_DRAW_END), (ROOM, ROOM_END)]
DIMTXT, RED = 0x504A4A00, 0x1306E200              # Pro Max's colours #4a4a50 and #e20613
BAR_W, BAR_H, BAR_PITCH, BAR_Y = 12, 3, 16, 14
BAR_X = 310 - (NT * BAR_PITCH - (BAR_PITCH - BAR_W))
TITLE_MAX_PX = BAR_X - 10 - 10                    # the title starts at x = 10


class XAsm(Asm):
    """Asm with labels of other regions (G) and a few more instruction forms."""
    G: dict = {}

    def addr(self, t):
        if isinstance(t, str):
            return self.labels[t] if t in self.labels else XAsm.G.get(t, self.org)
        return t

    def la(self, d, label):
        g, n = regnum(d)
        self._emit(4, lambda pc: [0xE100 | g << 3 | n, self.addr(label) & 0xFFFF], lambda pc: f"{d}.L = {self.addr(label) & 0xffff:#x};")
        self._emit(4, lambda pc: [0xE140 | g << 3 | n, self.addr(label) >> 16], lambda pc: f"{d}.H = {self.addr(label) >> 16:#x};")

    def li32(self, d, v):                         # always .L + .H (8 bytes)
        self.lo(d, v); self.hi(d, v >> 16)

    def li16(self, d, v):                         # d = signed 16-bit constant (4 bytes)
        g, n = regnum(d); assert -0x8000 <= v < 0x8000
        self._emit(4, lambda pc: [0xE120 | g << 3 | n, v & 0xFFFF], f"{d} = {v:#x} (X);")

    def idx(self, d, base, i):                    # d = base + (i << 2), pointer registers
        (_, nd), (_, nb), (_, ni) = regnum(d), regnum(base), regnum(i)
        self._emit(2, lambda pc: [0x5E00 | nd << 6 | ni << 3 | nb], f"{d} = {base} + ({i} << 0x2);")

    def zb(self, d, s):                           # d = s.B (Z)
        (_, nd), (_, ns) = regnum(d), regnum(s)
        self._emit(2, lambda pc: [0x4340 | ns << 3 | nd], f"{d} = {s}.B (Z);")

    def jump_p(self, p):
        _, n = regnum(p)
        self._emit(2, lambda pc: [0x0050 | n], f"JUMP ({p});")


def _wrap(a, reg, tmp):
    """reg = page number after a step: below 1 -> the last page, beyond the last -> 1"""
    a.li(tmp, NT); a.cmp(reg, "<", 1); a.movcc(reg, tmp)
    a.cmp(reg, "<=", tmp); a.li(tmp, 1); a.movcc(reg, tmp, neg=True)


def ch_key(a):
    # the MENU list's key slot: R0 list, R1 key
    a.label("tab_key")
    a.li32("P0", UIROOT_P); a.ld32("R2", "P0", 0); a.li16("R3", MENU_OFF); a.add("R3", "R3", "R2")
    a.cmp("R0", "==", "R3"); a.if_far(OLD_KEY, neg=True)
    a.zb("R3", "R1")
    a.li16("R2", ord("l")); a.cmp("R3", "==", "R2"); a.if_cc("tk_go")
    a.li16("R2", ord("r")); a.cmp("R3", "==", "R2"); a.if_far(OLD_KEY, neg=True)
    a.label("tk_go")
    a.push(6, 5); a.link(0xC)
    a.mov("P5", "R0"); a.mov("R7", "R1"); a.mov("R6", "R3")
    # a popup open on the selected row: the key is the popup's
    a.ld32("R0", "P5", 0x2328); a.cmp("R0", "==", 0); a.if_cc("tk_sw")
    a.ld32("P1", "P5", 0x232C); a.idx("P1", "P5", "P1"); a.ld32("P1", "P1", 0x2260); a.cmp("P1", "==", 0); a.if_cc("tk_sw")
    a.ld32("R0", "P1", 0x18); a.cmp("R0", "==", 0); a.if_cc("tk_sw")
    a.li16("R1", 0x50); a.add("R0", "R0", "R1"); a.call(IS_VISIBLE); a.zb("R0", "R0"); a.cmp("R0", "==", 0); a.if_cc("tk_pass", neg=True)
    a.label("tk_sw")
    a.li("R1", 1); a.li16("R0", ord("l")); a.cmp("R6", "==", "R0"); a.li("R0", -1); a.movcc("R1", "R0")
    a.li32("P0", FM_MODE); a.st32("P0", 4, "R1"); a.ld32("R0", "P0", 0); a.add("R0", "R0", "R1")
    _wrap(a, "R0", "R2")
    a.st32("P0", 0, "R0")
    a.li32("P0", UIROOT_P); a.ld32("R0", "P0", 0); a.li32("R1", 0x00010001); a.call(BUILD_MENUS)
    a.li("R0", 0); a.unlink(); a.pop(6, 5); a.rts()
    a.label("tk_pass")
    a.mov("R0", "P5"); a.mov("R1", "R7"); a.unlink(); a.pop(6, 5); a.jump_l(OLD_KEY)


def ch_init(a):
    # in place of fp_init: R0 list, R1 as given, [SP + 0xc] "selection back to the first row"
    a.label("tab_init")
    a.push(5, 4); a.link(0x14)                    # five registers = 20 bytes
    a.mov("P5", "R0"); a.mov("R7", "R1")
    a.ld32("R6", "FP", 8 + 20 + 0xC)              # the caller's [SP + 0xc]
    a.li("R5", NT)
    a.label("ti_l")
    a.call("tab_rec"); a.ld32("R2", "P0", 0)
    a.st32("SP", 0xC, "R6")
    a.mov("R0", "P5"); a.mov("R1", "R7"); a.call(MENU_INIT)
    a.ld32("R1", "P5", 0x2328); a.cmp("R1", "==", 0); a.if_cc("ti_r", neg=True)
    a.add7("R5", -1); a.cmp("R5", "==", 0); a.if_cc("ti_r")
    # no visible row on this page: the next one in the direction of the last key (forward unless LEFT)
    a.li32("P4", FM_MODE); a.ld32("R1", "P4", 0); a.ld32("R2", "P4", 4)
    a.li("R3", -1); a.cmp("R2", "==", "R3"); a.li("R2", 1); a.movcc("R2", "R3")
    a.add("R1", "R1", "R2")
    _wrap(a, "R1", "R2")
    a.st32("P4", 0, "R1"); a.li("R6", 1); a.jump_s("ti_l")
    a.label("ti_r"); a.unlink(); a.pop(5, 4); a.rts()


def ch_rec(a):
    # -> P0 = record of the open page {table, first entry, end, title}; a page number out of range becomes 1.
    # Leaf: uses R0, R1, P0 only and no stack.
    a.label("tab_rec")
    a.li32("P0", FM_MODE); a.ld32("R0", "P0", 0); a.add7("R0", -1); a.li("R1", NT); a.cmp("R0", "<u", "R1"); a.if_cc("tr_ok")
    a.li("R0", 1); a.st32("P0", 0, "R0"); a.li("R0", 0)
    a.label("tr_ok")
    a.shl("R0", 4); a.la("R1", "tabs"); a.add("R0", "R0", "R1"); a.mov("P0", "R0"); a.rts()


def ch_state(a):
    # menulist_build, in place of "R0 = [P5 + 8]; CC = R0 == 0": P5 entry, P3 list. Leaf: R0, R1, P0, P1.
    a.label("tab_state")
    a.li32("P0", UIROOT_P); a.ld32("R1", "P0", 0); a.li16("R0", MENU_OFF); a.add("R1", "R1", "R0"); a.mov("P0", "R1")
    a.ld32("R0", "P5", 8)
    a.cmp("P3", "==", "P0"); a.if_cc("ts_o", neg=True)
    a.li32("P0", FM_MODE); a.ld32("R1", "P0", 0); a.add7("R1", -1); a.shl("R1", 4); a.la("P0", "tabs"); a.mov("P1", "R1"); a.add("P0", "P0", "P1")
    a.ld32("P1", "P0", 4); a.cmp("P5", "<u", "P1"); a.if_cc("ts_h")
    a.ld32("P1", "P0", 8); a.cmp("P5", "<u", "P1"); a.if_cc("ts_h", neg=True)
    # on the open page. An entry outside the main table (the film page's) is shown when MASK_REF is
    a.li32("P1", MAIN_END); a.cmp("P5", "<u", "P1"); a.if_cc("ts_o")
    a.li32("P0", MASK_REF); a.ld32("R0", "P0", 8); a.jump_s("ts_o")
    a.label("ts_h"); a.li("R0", 1)
    a.label("ts_o"); a.cmp("R0", "==", 0); a.rts()


def ch_title(a):
    # list draw: -> R0 = the open page's title key
    a.label("tab_title")
    a.link(0); a.call("tab_rec"); a.ld32("R0", "P0", 0xC); a.unlink(); a.rts()


def ch_bars(a):
    # list draw: one segment per page at the right end of the title line, the open page's in red
    a.label("tab_bars")
    a.push(4); a.link(0xC)
    a.li32("P0", FM_MODE); a.ld32("R7", "P0", 0); a.li("R6", 1); a.li16("R5", BAR_X)
    a.label("tb_l")
    a.li32("R4", DIMTXT); a.li32("R0", RED); a.cmp("R6", "==", "R7"); a.movcc("R4", "R0")
    a.mov("R0", "R5"); a.li("R1", BAR_Y); a.li("R2", BAR_W); a.li("R3", BAR_H); a.call(FILLR)
    a.add7("R5", BAR_PITCH); a.add7("R6", 1); a.li("R0", NT + 1); a.cmp("R6", "==", "R0"); a.if_cc("tb_l", neg=True)
    a.unlink(); a.pop(4); a.rts()


def ch_lay(a):
    # fp_layout, in place of "P2 = [P4]; P3 = [P2 + 0x18]": a row whose state is 1 is hidden and takes no place
    a.label("lay_ext")
    a.ld32("P2", "P4", 0); a.ld32("P3", "P2", 0x18)
    a.ld32("R0", "P2", 8); a.cmp("R0", "==", 1); a.if_cc("le_h"); a.rts()
    a.label("le_h")
    a.link(0xC); a.mov("R0", "P3"); a.li("R1", 0); a.ld32("P2", "P3", 0); a.ld32("P2", "P2", 0x3C); a.call_p("P2"); a.unlink()
    a.li32("P0", LAY_NEXT); a.jump_p("P0")


def ch_data(a, recs=None):
    a.align(4); a.label("tabs")
    n = NT * 16
    if recs is None:
        a.data(bytes(n))
    else:
        a.data(lambda: b"".join(struct.pack("<4I", t, lo, hi, a.addr(title) if isinstance(title, str) else title)
                                for t, lo, hi, title in recs), n)
    for t in NEW_TITLES:
        a.label("s_" + t); a.data(t.encode() + b"\0")


LAYOUT = [(0, (ch_key, ch_rec)), (1, (ch_init, ch_lay, ch_data)), (2, (ch_bars, ch_title)), (3, (ch_state,))]


def assemble(recs=None) -> list:
    """[(region start, region end, XAsm)]; two passes so that every region knows the others' labels."""
    out = []
    for _pass in range(3):
        out = []
        for ri, chunks in LAYOUT:
            lo, hi = REGIONS[ri]
            a = XAsm(lo)
            for c in chunks:
                if c is ch_data:
                    c(a, recs)
                else:
                    c(a)
            a.assemble()
            assert lo + len(a.code) <= hi, f"region {lo:#x}: {len(a.code)} bytes, room {hi - lo}"
            XAsm.G.update(a.labels)
            out.append((lo, hi, a))
    return out


# ------------------------------------------------------------------ tables
def _cstr(img: bytes, addr: int) -> str:
    o = addr - B
    return img[o:img.index(b"\0", o)].decode("latin-1")


def _entries(img: bytes, table: int, n: int) -> list:
    out, seen = [], {}
    for i in range(n):
        rec = img[table - B + i * REC:table - B + (i + 1) * REC]
        f = struct.unpack("<8I", rec)
        lab = _cstr(img, f[0])
        k = seen.get(lab, 0)
        seen[lab] = k + 1
        out.append(((lab, k), rec, f))
    return out


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:8]


def _refs(img: bytes, lo: int, hi: int) -> list:
    import m9_base12 as mb
    return [(a, t) for f in (mb.pcrel_refs, mb.word_refs, mb.imm_refs) for a, t in f(img, lo, hi) if not lo <= a < hi]


def check(img: bytes) -> dict:
    """Everything the patch relies on in Pro Max v1.3's main program; returns the rows by key."""
    def at(addr, hexs, what):
        got = img[addr - B:addr - B + len(hexs) // 2].hex()
        assert got == hexs, f"{what} at {addr:#x}: {got}, expected {hexs}"
    assert _sha(img[MAIN - B:MAIN - B + MAIN_N * REC]) == MAIN_SHA, "the main menu table is not Pro Max v1.3's"
    assert _sha(img[PICT - B:PICT - B + PICT_N * REC]) == PICT_SHA, "the picture page table is not Pro Max v1.3's"
    assert _sha(img[FILM - B:FILM - B + FILM_N * REC]) == FILM_SHA, "the film page table is not Pro Max v1.3's"
    for i in range(MAIN_N, MAIN_SLOTS):
        s = struct.unpack_from("<8I", img, MAIN - B + i * REC)
        assert s == (0, 0, 1, 0, 0, 0, 0, 0), f"slot {i} of the main table is not a terminator copy"
    assert struct.unpack_from("<I", img, PICT - B + PICT_N * REC)[0] == 0 and struct.unpack_from("<I", img, FILM - B + FILM_N * REC)[0] == 0
    assert struct.unpack_from("<3I", img, 0x42338 - B) == (MAIN, FILM, PICT), "the page table list 0x42338 changed"
    assert _cstr(img, T_FILM) == "Film simulation" and _cstr(img, T_PICT) == "Image quality"
    at(0x48E22, "04e30149", "CALL fp_init")
    at(FP_INIT, "08e1780a48e10c00", "fp_init")
    at(0x54368, "a8a0000c", "menulist_build: state of the entry")
    at(0x5436C, "ee17", "menulist_build: branch on the state")
    at(0x5446E, "ffe34fff", "menulist_init: CALL menulist_build")
    at(OLD_KEY, "e30500e80400", "key handler in the slot")
    at(0xD6454, "ffe208de", "its JUMP.L fp_key")
    assert struct.unpack_from("<I", img, KEY_SLOT - B)[0] == OLD_KEY, "the MENU list's key slot changed"
    at(FM_MODE, "000000000000000000000000", "fm_mode and its two saved words")
    at(0x60CEC, "00e1840a40e10c00" "01e1940a41e10c00" "0b0c" "0106", "list draw: pick the title")
    at(0x60D00, "03e37073", "list draw: CALL tr")
    at(0x60D1C, "01e80000" "00e1c20a40e10c00" "00e80300", "list draw: the hint")
    at(0x60D54, "0e0c1310", "list draw: the note of page 1")
    at(0xD21CA, "22ac93ad55a0", "fp_layout: entry and widget")
    at(LAY_NEXT - 2, "1765" "fe67" "246c" "ffe2caff", "fp_layout: next entry")
    at(FILLR, "00e80700", "fillr")
    at(IS_VISIBLE, img[IS_VISIBLE - B:IS_VISIBLE - B + 2].hex(), "is_visible")
    at(BUILD_MENUS, "f3051832", "uiroot_build_menus")
    at(MENU_INIT, "e4052832", "menulist_init")
    at(KEY_CHAIN, img[KEY_CHAIN - B:KEY_CHAIN - B + 2].hex(), "key handler behind fp_key")
    # Leica's loops over the main table (as m9_menu_order checks them)
    for addr, code in ((0x42F3E, "00e1c8ae"), (0x42642, "0ae1d0ae"), (0x4264A, "f968"), (0x42AD4, "0de1d0ae"),
                       (0x42ADE, "2ae1e003"), (0x42BE0, "0de1ccae"), (0x42C0A, "2ae1e403"), (0x42CB2, "2ae1e403")):
        at(addr, code, "Leica's loop over the main table")
    # who refers to what the patch replaces or reuses
    assert _refs(img, FP_KEY, FP_KEY_END) == [(0xD6454, FP_KEY)], "fp_key is entered from somewhere else"
    assert _refs(img, FP_INIT, FP_IS) == [(0x48E22, FP_INIT)], "fp_init is entered from somewhere else"
    assert _refs(img, KL_MAP, KL_MAP + 0x20) == [(0xD208A, KL_MAP)]
    assert _refs(img, MENU_BUILD, MENU_BUILD + 2) == [(0x5446E, MENU_BUILD)], "menulist_build has another caller"
    assert sorted(a for a, _t in _refs(img, MENU_INIT, MENU_INIT + 2)) == [0x48D7A, 0x48DB2, 0x48DEA, 0xD203A]
    assert sorted(a for a, _t in _refs(img, FM_MODE, FM_MODE + 12)) == [0xD2024, 0xD2058, 0xD20E8], "fm_mode is used elsewhere"
    assert _refs(img, PICT, PICT + (PICT_N + 1) * REC) == [(0x42340, PICT)], "the picture table is referred to elsewhere"
    card = _refs(img, CARD, CARD_END)
    assert card and all(IC_DRAW <= a < IC_DRAW_END or DETOUR <= a < DETOUR_END for a, _t in card), f"card routine: {card}"
    det = _refs(img, DETOUR, DETOUR_END)
    assert det and all(CARD <= a < CARD_END for a, _t in det), f"the card routine's detour is entered from {det}"
    draw = _refs(img, IC_DRAW, IC_DRAW_END)
    assert draw in ([(0xFCD08, IC_DRAW)], []), f"custom-INFO draw: {draw}"      # the slot "INFO off" resets
    ents = {k: (rec, f) for k, rec, f in _entries(img, MAIN, MAIN_N) + _entries(img, PICT, PICT_N)}
    assert len(ents) == MAIN_N + PICT_N
    # the film rows follow MASK_REF in the snapshot profile: same mask as the row that led to them, and as theirs
    assert _sha(img[PROFILE_LOOP - B:PROFILE_LOOP_END - B]) == PROFILE_LOOP_SHA, "Leica's profile loop changed"
    assert ents[MASK_REF_KEY][1][3] == 6 and ents[MASK_REF_KEY][1][2] == 0 and ents[("Film simulation", 0)][1][3] == 6
    assert all(f[3] == 6 and f[2] == 0 for _k, _r, f in _entries(img, FILM, FILM_N))
    assert FILM >= MAIN_END
    for _k, (_rec, f) in ents.items():
        assert f[6] == 0, "the widget word is not empty in the image"
    return ents


def new_main(img: bytes) -> tuple[bytes, list]:
    """The main table in page order, and for every page (first entry, end) as addresses."""
    ents = check(img)
    used = [k for _t, rows in PAGES if rows for k in rows]
    assert sorted(used + DROP) == sorted(ents), "PAGES and DROP do not name every entry exactly once"
    out, spans = b"", []
    for _t, rows in PAGES:
        if rows is None:
            spans.append((FILM, FILM + FILM_N * REC))
            continue
        lo = MAIN + len(out)
        out += b"".join(ents[k][0] for k in rows)
        spans.append((lo, MAIN + len(out)))
        shown = [k for k in rows if ents[k][1][3] & 2 and k[1] == 0]
        assert len(shown) <= ROWS_MAX, f"page {_t!r} has {len(shown)} rows"
    n = len(out) // REC
    assert n < MAIN_SLOTS
    term = img[MAIN - B + MAIN_N * REC:MAIN - B + (MAIN_N + 1) * REC]
    out += term * (MAIN_SLOTS - n)
    ne = [struct.unpack_from("<8I", out, i * REC) for i in range(n)]
    for sid in BY_ID:
        assert any(f[1] == sid for f in ne[:LOOKED_AT]) and all(f[1] != sid for f in ne[LOOKED_AT:]), f"setting {sid:#x} beyond entry {LOOKED_AT}"
    for opt in BY_OPTIONS:
        assert sum(1 for f in ne[:LOOKED_AT] if f[5] == opt) == 1, f"options {opt:#x} not among the first {LOOKED_AT}"
    pos = {k: i for i, k in enumerate(used)}
    for lab in ("Color saturation", "Bracketing setup"):
        assert pos[(lab, 1)] == pos[(lab, 0)] + 1
    assert FILM_N <= ROWS_MAX
    return out, spans


def patches(img: bytes) -> list[dict]:
    """[{addr, old, new, what}] against Pro Max v1.3's BF547 (with or without the XLAB INFO patches)."""
    table, spans = new_main(img)
    titles = [{"Image quality": T_PICT, "Film simulation": T_FILM}.get(t, "s_" + t) for t, _r in PAGES]
    recs = [(FILM if rows is None else MAIN, lo, hi, title) for (_t, rows), (lo, hi), title in zip(PAGES, spans, titles)]
    regs = assemble(recs)
    G = XAsm.G
    out = []

    def put(addr, new, what):
        out.append({"addr": addr, "old": img[addr - B:addr - B + len(new)], "new": bytes(new), "what": what})

    def site(addr, fn, n, what):
        a = XAsm(addr); fn(a); b = a.assemble()
        assert len(b) == n, (what, len(b), n)
        put(addr, b, what)
        return a

    put(MAIN, table, f"main menu table: {sum(len(r) for _t, r in PAGES if r)} entries in page order, terminators behind")
    sites = [
        site(0x48E22, lambda a: a.call(G["tab_init"]), 4, "uiroot_build_menus: CALL fp_init -> CALL tab_init"),
        site(0x54368, lambda a: a.call(G["tab_state"]), 4, "menulist_build: state of the entry -> CALL tab_state"),
        site(0xD6454, lambda a: a.jump_l(KEY_CHAIN), 4, "key handler: JUMP.L fp_key -> the handler behind it"),
        site(0x60CEC, lambda a: (a.call(G["tab_title"]), [a.nop() for _ in range(8)]), 20, "list draw: title of the open page"),
        site(0x60D20, lambda a: (a.link(0xC), a.call(G["tab_bars"]), a.jump_s(0x60D54)), 10, "list draw: segments in place of the hint"),
        site(0x60D54, lambda a: a.cmp("R6", "==", FILM_PAGE), 2, f"list draw: the film note belongs to page {FILM_PAGE}"),
        site(0xD21CA, lambda a: a.call(G["lay_ext"]), 4, "fp_layout: entry and widget -> CALL lay_ext"),
    ]
    put(KEY_SLOT, struct.pack("<I", G["tab_key"]), "MENU list key slot -> tab_key")
    put(FM_MODE, struct.pack("<I", 1), "fm_mode starts as page 1")
    for lo, hi, a in regs:
        put(lo, a.code, f"new code at {lo:#x} ({len(a.code)} of {hi - lo} bytes): " + ", ".join(sorted(a.labels, key=a.labels.get)[:12]))
    import m9_info_iso
    n = sum(m9_info_iso.verify(a) for a in sites)
    for _lo, _hi, a in regs:
        code_only = [(pc, b, t) for pc, b, t in a.listing]
        n += _verify_code(a, code_only)
    out[-1]["verified"] = n
    return out


def _verify_code(a, listing) -> int:
    """Disassemble every instruction on its own (the regions hold data too) and compare."""
    import re
    import subprocess
    import tempfile
    import m9_info_iso
    from bfasm import norm
    if not m9_info_iso.BFDIS.exists():
        return 0
    bad = []
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(a.code); f.flush()
        for pc, b, t in listing:
            out = subprocess.run([str(m9_info_iso.BFDIS), f.name, f"{a.org:x}", f"{pc:x}", f"{pc + len(b):x}"],
                                 capture_output=True, text=True, check=True).stdout
            m = re.match(r"^\s*([0-9a-f]+):\t(.*?)\t;", out.splitlines()[0]) if out.strip() else None
            got = re.sub(r"/\*.*?\*/", "", m.group(2)).strip() if m else "<none>"
            if norm(got) != norm(t):
                bad.append(f"{pc:#x} {b.hex()}: want {t!r} got {got!r}")
    if bad:
        raise SystemExit("m9_menu_tabs: disassembly does not match:\n" + "\n".join(bad))
    return len(listing)


def apply(img: bytes) -> bytes:
    assert struct.unpack_from("<I", img, 0xFCD08 - B)[0] != IC_DRAW, "apply XLAB's INFO patches first: the room is Pro Max's custom-INFO code"
    out = bytearray(img)
    for p in patches(img):
        o = p["addr"] - B
        assert out[o:o + len(p["old"])] == p["old"]
        out[o:o + len(p["new"])] = p["new"]
    return bytes(out)


def pages(img: bytes) -> list:
    """[(title key, [labels as the M9 shows them])]"""
    ents = check(img)
    film = [k[0] for k, _r, _f in _entries(img, FILM, FILM_N)]
    out = []
    for t, rows in PAGES:
        if rows is None:
            out.append((t, film))
        else:
            out.append((t, [k[0] for k in rows if ents[k][1][3] & 2 and k[1] == 0]))
    return out


if __name__ == "__main__":
    import m9_base12
    m9_base12.configure("v1.3")
    try:
        bf = m9_base12.base_bf547()
    finally:
        m9_base12.restore()
    for i, (t, rows) in enumerate(pages(bf), 1):
        print(f"{i} {t:16s}", ", ".join(rows))
    for p in patches(bf):
        print(f"{p['addr']:#x}: {len(p['new'])} bytes  {p['what']}" + (f"  [{p['verified']} instructions checked]" if "verified" in p else ""))
