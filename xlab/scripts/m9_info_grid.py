#!/usr/bin/env python3
"""INFO page laid out as a grid, in the style of the Leica M11 INFO screen (Pro Max base,
BF547 1.216 + Pro Max v1.0). Applied on top of scripts/m9_info_i18n.py and scripts/m9_info_iso.py.

Step 1: layout and colours only. The page shows the same six things as before, read from the same
places; nothing new is read from the camera and nothing is written.

    INFO
    +-----------------------------+-----------------------------+
    | 75 %                        | 3.9 / 3.9 GB                |   battery %, card free / total
    | [bar: charge, red < 20 %]   | [bar: used part of the card,|
    |                             |  red when < 1/10 is free]   |
    +-----------------------------+-----------------------------+
    |           ISO 160           |          A 1/125s           |   ISO setting, shutter text
    +-----------------------------+---------------+-------------+
    |              lens name                      |   463 pic   |   lens text, remaining shots
    +---------------------------------------------+-------------+

What changes in the program: the body of Pro Max's INFO draw routine (0x2a336..0x2a986, the one
the INFO method table slot 0xfcd08 points at) is replaced as a whole. Entry address, the test that
falls back to the stock draw (0x4f254), hiding the stock child widgets and the "paint state clean"
store at the end are the same as in Pro Max's routine. The rest of the 1616 bytes is NOP (0x0000).
Nothing outside that range changes: Pro Max's helpers before it (dotnum, ifit, iwrap) and its data
after it (0x2a986..) stay, unused by this page.

Read, as before: battery % [w+0x710], card free / total MB [w+0x798] / [w+0x794], and the stock
child widgets' texts for remaining shots (w+0x2e5), shutter (w+0x489) and lens (w+0x62d); the ISO
setting through iso_fmt (scripts/m9_info_iso.py, 0x50f2c). Called: gfx_fill_rect 0x88a58 (through
Pro Max's fillr 0x27418), gfx_draw_text_in_rect 0x8928c (directly, flags 0x0f = centred in the
cell, and through Pro Max's text() 0x2744c), gfx_text_width (through tw 0x291d8), sprintf 0xc5a60,
unsigned divide 0xb4a4c, tr() 0x50dcc for the unit after the shot count (key "pic").
"""
from __future__ import annotations

import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Pro Max's tools: in the lab under third_party/, in the published fork one level above xlab/
for _tools in (ROOT.parent / "tools", ROOT / "third_party/leica-m9-lijianle/tools"):
    if (_tools / "bfasm.py").exists():
        sys.path.insert(0, str(_tools))
from bfasm import Asm, norm, regnum  # noqa: E402  (Pro Max's small assembler, MIT)

B = 0x20000
DRAW, DRAW_END = 0x2A336, 0x2A986          # Pro Max info_draw; its dot-digit table starts at 0x2a986
SLOT, STOCK = 0xFCD08, 0x4F254
CANVAS = 0x25676C
FILL_RECT, DRAW_TEXT, SPRINTF, UDIV = 0x88A58, 0x8928C, 0xC5A60, 0xB4A4C
FILLR, TEXT, TW = 0x27418, 0x2744C, 0x291D8
TR, ISO_FMT = 0x50DCC, 0x50F2C
CHILD_VISIBLE = [0x8C, 0x154, 0x21C, 0x2E4, 0x3C0, 0x488, 0x564, 0x62C, 0x708, 0x790]
BATT, FREE_MB, TOTAL_MB, SHOTS, SHUTTER, LENS = 0x710, 0x798, 0x794, 0x2E5, 0x489, 0x62D
S_D, S_PIC = 0x282B4, 0x28296              # "%d" and the key "pic" (both already in the program)
FONT1, FONT2 = 3, 2
BFDIS = ROOT / "emu_lab/bin/m9_bfdis"

# ---- layout (320 x 240) -------------------------------------------------------------------------
X0, X1 = 8, 312                             # grid left / right line
Y0, Y1, Y2, Y3 = 26, 94, 162, 230           # grid horizontal lines
XM, XL = 160, 210                           # column split of rows 1-2, of row 3
BAR_W, BAR_H, BAR_Y, TEXT_Y = 132, 8, 70, 37
BX1, BX2 = X0 + 10, XM + 10                 # left edge of the text and bar in the two top cells
LINES = [(X0, Y0, X1 - X0 + 1, 1), (X0, Y1, X1 - X0 + 1, 1), (X0, Y2, X1 - X0 + 1, 1), (X0, Y3, X1 - X0 + 1, 1),
         (X0, Y0, 1, Y3 - Y0 + 1), (X1, Y0, 1, Y3 - Y0 + 1), (XM, Y0, 1, Y2 - Y0), (XL, Y2, 1, Y3 - Y2)]
RECTS = {"r_iso": (X0 + 1, Y1 + 1, XM, Y2), "r_shut": (XM + 1, Y1 + 1, X1, Y2),
         "r_lens": (X0 + 6, Y2 + 1, XL - 4, Y3), "r_shots": (XL + 1, Y2 + 1, X1, Y3)}
LENS_F2_MAX = RECTS["r_lens"][2] - RECTS["r_lens"][0] - 4    # wider than this in FONT2: use FONT1


def rgb(h: str) -> int:
    """#RRGGBB -> canvas colour word 0xBBGGRR00"""
    return (int(h[5:7], 16) << 24) | (int(h[3:5], 16) << 16) | (int(h[1:3], 16) << 8)


COLOURS = {"bg": "#0d1a2b", "line": "#2e4058", "track": "#70839a", "green": "#7ddc4a", "white": "#ffffff", "red": "#e20613"}
BG, LINE, TRACK, GREEN, WHITE, RED = (rgb(COLOURS[k]) for k in ("bg", "line", "track", "green", "white", "red"))


class A(Asm):
    def li(self, d, v):
        """as Asm.li, plus the 4-byte sign-extended 16-bit load  Rn = imm16 (X)"""
        v &= 0xFFFFFFFF
        sv = v - (1 << 32) if v & 0x80000000 else v
        g, n = regnum(d)
        if -64 <= sv < 64 or not -32768 <= sv < 32768:
            return super().li(d, v)
        self._emit(4, lambda pc: [0xE120 | g << 3 | n, sv & 0xFFFF], f"{d} = {'-' if sv < 0 else ''}{abs(sv):#x} (X);")


def code(test: dict | None = None) -> A:
    """test (emulator only, never in a package): {"batt": int, "free": MB, "total": MB, "shots": str, "lens": str}"""
    a = A(DRAW)
    buf = lambda r="R0": (a.mov(r, "FP"), a.add7(r, -0x30))

    def child(r, off):                       # r = widget + off
        a.mov(r, "P5"); a.li("R2", off); a.add(r, r, "R2")

    def draw_at(x):                          # buf, FONT2, white, top-left at (x, TEXT_Y)
        a.li("R4", WHITE); buf(); a.li("R1", x); a.li("R2", TEXT_Y); a.li("R3", FONT2); a.call(TEXT)

    def bar(x, wreg=None):                   # track, or the filled part (width in wreg)
        a.li("R0", x); a.li("R1", BAR_Y)
        a.mov("R2", wreg) if wreg else a.li("R2", BAR_W)
        a.li("R3", BAR_H); a.call(FILLR)

    def box(rect, font=FONT2):               # buf centred in a cell
        a.li("R4", WHITE); buf(); a.la("R1", rect)
        a.mov("R2", font) if isinstance(font, str) else a.li("R2", font)
        a.call("tbox")

    # ================================================================ INFO draw (slot 0xfcd08), R0 = INFO widget
    a.label("info_draw")
    a.push(4, 3); a.link(0x50)               # text buffer FP-0x30..-1 (48 bytes); SP+0..0x1f for calls
    a.mov("P5", "R0")
    a.ld32("R0", "P5", 0x14); a.cmp("R0", "==", 0); a.if_far("id_stock", neg=True)
    a.ld32("R0", "P5", 0x18); a.cmp("R0", "==", 0); a.if_far("id_stock", neg=True)
    a.li("R0", 0)
    for off in CHILD_VISIBLE:
        a.stb("P5", off, "R0")
    a.li("P2", CANVAS); a.ld32("R0", "P2", 0)
    a.mov("R1", "P5"); a.add7("R1", 0x14); a.li("R2", BG)
    a.call(FILL_RECT)
    # grid lines
    a.li("R4", LINE); a.la("P4", "lines"); a.li("R7", len(LINES))
    a.label("gl")
    a.ldw("R0", "P4", 0); a.ldw("R1", "P4", 2); a.ldw("R2", "P4", 4); a.ldw("R3", "P4", 6)
    a.call(FILLR)
    a.add7("P4", 8); a.add7("R7", -1); a.cmp("R7", "==", 0); a.if_cc("gl", neg=True)
    # title
    a.li("R4", WHITE); a.la("R0", "s_info"); a.li("R1", X0); a.li("R2", 4); a.li("R3", FONT1); a.call(TEXT)

    # ---- battery %, clamped to 0..100 (R7): "75 %", bar = charge (red below 20 %)
    if test:
        a.li("R7", test["batt"])
    else:
        a.ld32("R7", "P5", BATT)
    a.cmp("R7", "<", 0); a.if_cc("b_lo", neg=True)
    a.li("R7", 0)
    a.label("b_lo")
    a.li("R0", 100); a.cmp("R0", "<", "R7"); a.if_cc("b_hi", neg=True)
    a.mov("R7", "R0")
    a.label("b_hi")
    buf(); a.li("R1", S_D); a.mov("R2", "R7"); a.call(SPRINTF)
    buf(); a.mov("R1", "R0"); a.li("R2", 8); a.call("sapp")
    a.la("R1", "s_pct"); a.li("R2", 2); a.call("sapp")
    draw_at(BX1)
    a.li("R4", TRACK); bar(BX1)
    a.mov("R0", "R7"); a.li("R1", BAR_W); a.mul("R0", "R1"); a.li("R1", 100); a.call(UDIV)
    a.cmp("R0", "==", 0); a.if_cc("b_done")
    a.mov("R6", "R0")
    a.li("R4", GREEN)
    a.li("R0", 20); a.cmp("R7", "<", "R0"); a.if_cc("b_green", neg=True)
    a.li("R4", RED)
    a.label("b_green")
    bar(BX1, "R6")
    a.label("b_done")

    # ---- card: "free / total GB" (R5 free MB, R6 total MB), bar = used part; no card: "---"
    if test:
        a.li("R5", test["free"]); a.li("R6", test["total"])
    else:
        a.ld32("R5", "P5", FREE_MB); a.ld32("R6", "P5", TOTAL_MB)
    a.cmp("R6", "<=", 0); a.if_cc("c_none")
    a.cmp("R6", "<u", "R5"); a.if_cc("c_ok", neg=True)
    a.mov("R5", "R6")                         # never more free than the card holds
    a.label("c_ok")
    a.mov("R0", "R5"); buf("R1"); a.call("gb")
    a.la("R1", "s_of"); a.li("R2", 3); a.call("sapp")
    a.mov("R1", "R0"); a.mov("R0", "R6"); a.call("gb")
    a.la("R1", "s_gb"); a.li("R2", 3); a.call("sapp")
    a.sub("R0", "R6", "R5"); a.li("R1", BAR_W); a.mul("R0", "R1"); a.mov("R1", "R6"); a.call(UDIV)
    a.mov("R7", "R0")
    a.jump_s("c_draw")
    a.label("c_none")
    buf(); a.la("R1", "s_dash"); a.li("R2", 3); a.call("sapp")
    a.li("R7", 0)
    a.label("c_draw")
    draw_at(BX2)
    a.li("R4", TRACK); bar(BX2)
    a.cmp("R7", "==", 0); a.if_cc("c_done")
    a.li("R4", GREEN)
    a.mov("R0", "R5"); a.li("R1", 10); a.mul("R0", "R1"); a.cmp("R0", "<u", "R6"); a.if_cc("c_green", neg=True)
    a.li("R4", RED)                           # less than a tenth of the card left
    a.label("c_green")
    bar(BX2, "R7")
    a.label("c_done")

    # ---- ISO setting: "ISO " + what iso_fmt writes ("160", or "Auto " in the camera's language)
    buf(); a.la("R1", "s_iso"); a.li("R2", 4); a.call("sapp")
    a.call(ISO_FMT)                           # R0 = where to write (at most 32 bytes)
    box("r_iso")
    # ---- shutter text of the stock child widget
    buf(); child("R1", SHUTTER); a.li("R2", 47); a.call("sapp")
    box("r_shut")
    # ---- lens text of the stock child widget, through tr() as the stock label does when it draws:
    #      FONT2 when it fits on one line, else FONT1 (wraps in the cell)
    if test:
        a.la("R0", "t_lens")
    else:
        child("R0", LENS)
    a.call(TR)                                # "Uncoded" has a translation; a lens name comes back unchanged
    a.mov("R1", "R0"); buf(); a.li("R2", 47); a.call("sapp")
    buf(); a.li("R1", FONT2); a.call(TW)
    a.li("R1", LENS_F2_MAX); a.cmp("R0", "<=", "R1")
    a.li("R6", FONT2); a.if_cc("l_f2")
    a.li("R6", FONT1)
    a.label("l_f2")
    box("r_lens", "R6")
    # ---- remaining shots: the stock text ("463" or "---"); a space and the unit (key "pic") unless the
    #      language translates the unit as a blank
    buf()
    if test:
        a.la("R1", "t_shots")
    else:
        child("R1", SHOTS)
    a.li("R2", 12); a.call("sapp")
    a.mov("R7", "R0")
    a.li("R0", S_PIC); a.call(TR)
    a.mov("P4", "R0")                         # several languages translate the unit as a blank: number only
    a.ldb("R0", "P4", 0); a.li("R1", 0x20); a.cmp("R0", "<=u", "R1"); a.if_cc("s_draw")
    a.mov("R0", "R7"); a.la("R1", "s_sp"); a.li("R2", 1); a.call("sapp")
    a.mov("R1", "P4"); a.li("R2", 20); a.call("sapp")
    a.label("s_draw")
    box("r_shots")

    a.li("R0", 0)
    a.st32("P5", 0x40, "R0")                  # paint state clean, as widget_default_draw does
    a.unlink(); a.pop(4, 3); a.rts()

    a.label("id_stock")
    a.mov("R0", "P5")
    a.unlink(); a.pop(4, 3)
    a.jump_l(STOCK)

    # ------------------------------------------------ sapp(R0 dst, R1 src, R2 max bytes) -> R0 = end of dst
    # copies until a byte below 0x20 or max bytes, writes the final NUL; dst == src just finds the end
    a.label("sapp")
    a.mov("P0", "R0"); a.mov("P1", "R1")
    a.label("sa_l")
    a.cmp("R2", "==", 0); a.if_cc("sa_e")
    a.ldb("R0", "P1", 0); a.li("R3", 0x20); a.cmp("R0", "<u", "R3"); a.if_cc("sa_e")
    a.stb("P0", 0, "R0"); a.add7("P0", 1); a.add7("P1", 1); a.add7("R2", -1)
    a.jump_s("sa_l")
    a.label("sa_e")
    a.li("R0", 0); a.stb("P0", 0, "R0"); a.mov("R0", "P0")
    a.rts()

    # ------------------------------------------------ gb(R0 MB, R1 dst) -> R0 = end of dst
    # GB rounded down: one decimal below 10 GB ("3.9"), whole GB from 10 GB on ("29")
    a.label("gb")
    a.push(6, 5); a.link(0x18)
    a.mov("P5", "R1"); a.mov("R7", "R0")
    a.li("R1", 10240); a.cmp("R7", "<u", "R1"); a.if_cc("gb_dec")
    a.mov("R0", "R7"); a.li("R1", 1024); a.call(UDIV); a.mov("R2", "R0"); a.li("R1", S_D)
    a.jump_s("gb_fmt")
    a.label("gb_dec")
    a.mov("R0", "R7"); a.li("R1", 10); a.mul("R0", "R1"); a.li("R1", 1024); a.call(UDIV); a.mov("R7", "R0")   # tenths
    a.li("R1", 10); a.call(UDIV); a.mov("R6", "R0")                                                         # whole GB
    a.li("R1", 10); a.mul("R0", "R1"); a.sub("R0", "R7", "R0"); a.st32("SP", 0xC, "R0")                     # tenth digit
    a.mov("R2", "R6"); a.la("R1", "s_fmt1")
    a.label("gb_fmt")
    a.mov("R0", "P5"); a.call(SPRINTF)
    a.mov("R0", "P5"); a.mov("R1", "P5"); a.li("R2", 12); a.call("sapp")
    a.unlink(); a.pop(6, 5); a.rts()

    # ------------------------------------------------ tbox(R0 text, R1 -> rect {x0,y0,x1,y1}, R2 font), colour R4
    # gfx_draw_text_in_rect with flags 0x0f: centred both ways, wraps at the cell's right edge
    a.label("tbox")
    a.link(0x18)
    a.st32("SP", 0xC, "R2"); a.st32("SP", 0x10, "R4"); a.li("R2", 0xF); a.st32("SP", 0x14, "R2")
    a.mov("R2", "R1"); a.mov("R1", "R0")
    a.li("P2", CANVAS); a.ld32("R0", "P2", 0)
    a.call(DRAW_TEXT)
    a.unlink(); a.rts()

    a.align(4)
    a.label("lines")
    for r in LINES:
        a.data(struct.pack("<4H", *r))
    for name, r in RECTS.items():
        a.label(name); a.data(struct.pack("<4I", *r))
    for name, s in (("s_info", "INFO"), ("s_pct", " %"), ("s_of", " / "), ("s_gb", " GB"), ("s_dash", "---"),
                    ("s_iso", "ISO "), ("s_sp", " "), ("s_fmt1", "%d.%d")):
        a.label(name); a.data(s.encode() + b"\0")
    if test:
        a.label("t_lens"); a.data(test["lens"].encode() + b"\0")
        a.label("t_shots"); a.data(test["shots"].encode() + b"\0")
    a.align(2)
    return a


def verify(a: A) -> int:
    """Disassemble what was assembled with libopcodes (emu_lab/bin/m9_bfdis) and compare every
    instruction with the text the assembler intended. Returns the number checked (0: tool missing)."""
    if not BFDIS.exists():
        return 0
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(a.code); f.flush()
        out = subprocess.run([str(BFDIS), f.name, f"{a.org:x}", f"{a.org:x}", f"{a.org + len(a.code):x}"],
                             capture_output=True, text=True, check=True).stdout
    got = {}
    for line in out.splitlines():
        m = re.match(r"^\s*([0-9a-f]+):\t(.*?)\t;", line)
        if m:
            got[int(m.group(1), 16)] = re.sub(r"/\*.*?\*/", "", m.group(2)).strip()
    bad = [f"{pc:#x} {b.hex()}: want {t!r} got {got.get(pc)!r}" for pc, b, t in a.listing
           if norm(got.get(pc, "<none>")) != norm(t)]
    if bad:
        raise SystemExit("m9_info_grid: disassembly does not match:\n" + "\n".join(bad))
    return len(a.listing)


def entry(img: bytes, addr: int, first: bytes, what: str) -> None:
    assert img[addr - B:addr - B + len(first)] == first, f"{what} is not where expected ({addr:#x})"


def check_base(img: bytes) -> None:
    """Everything the new routine relies on, in an image that has m9_info_i18n and m9_info_iso applied."""
    import m9_base12
    if m9_base12.VIA_PANEL:                       # Pro Max v1.4: the slot holds the DELETE panel's draw, which jumps here
        pc = next(pc for pc, _o, n, _w in m9_base12.INFO_JUMPS if n == DRAW)
        assert img[pc - B:pc - B + 4] == m9_base12.jump_l(pc, DRAW), "the panel's draw does not jump to Pro Max's routine"
    else:
        assert struct.unpack_from("<I", img, SLOT - B)[0] == DRAW, "INFO draw slot does not point at Pro Max's routine"
    entry(img, DRAW, bytes.fromhex("e305" "00e80c00" "2832"), "Pro Max info_draw")       # push; LINK 0x30; P5 = R0
    entry(img, DRAW_END - 12, bytes.fromhex("4530" "01e80000" "a305"), "end of Pro Max info_draw")
    link = lambda n: struct.pack("<HH", 0xE800, n >> 2)
    entry(img, FILLR, link(0x1C), "fillr")
    entry(img, TEXT, link(0x28), "text()")
    entry(img, TW, link(0xC), "tw")
    entry(img, TR, link(0x28), "tr()")
    entry(img, ISO_FMT, bytes.fromhex("c504" "00e80300"), "iso_fmt (apply m9_info_iso first)")
    entry(img, S_D, b"%d\0", "'%d'")
    entry(img, S_PIC, b"pic\0", "key 'pic' (apply m9_info_i18n first)")
    # fillr / text / tw call the three gfx routines this page also relies on
    for fn, tgt in ((FILLR, FILL_RECT), (TEXT, DRAW_TEXT)):
        calls = []
        for o in range(fn - B, fn - B + 0x50, 2):
            w0, w1 = struct.unpack_from("<HH", img, o)
            if w0 & 0xFF00 == 0xE300:
                off = ((w0 & 0xFF) << 16) | w1
                calls.append(B + o + (off - (1 << 24) if off & 0x800000 else off) * 2)
        assert tgt in calls, f"{fn:#x} does not call {tgt:#x}"
    # no code outside the routine jumps or points into it (only the method table slot holds its entry)
    for o in range(0, len(img) - 3, 2):
        pc = B + o
        if DRAW <= pc < DRAW_END:
            continue
        w0, w1 = struct.unpack_from("<HH", img, o)
        if w0 & 0xFF00 in (0xE200, 0xE300):
            off = ((w0 & 0xFF) << 16) | w1
            t = pc + (off - (1 << 24) if off & 0x800000 else off) * 2
            assert not DRAW < t < DRAW_END, f"{pc:#x} jumps into the routine ({t:#x})"
        v = struct.unpack_from("<I", img, o)[0]
        assert not DRAW <= v < DRAW_END or pc == SLOT, f"{pc:#x} holds an address inside the routine ({v:#x})"


def patches(img: bytes, test: dict | None = None) -> list[dict]:
    """[{addr, old, new, what}] against an image that already has m9_info_i18n and m9_info_iso applied."""
    check_base(img)
    a = code(test); body = a.assemble()
    assert len(body) <= DRAW_END - DRAW, f"routine is {len(body)} bytes, room for {DRAW_END - DRAW}"
    new = body.ljust(DRAW_END - DRAW, b"\0")
    return [{"addr": DRAW, "old": img[DRAW - B:DRAW_END - B], "new": new, "used": len(body), "verified": verify(a),
             "what": f"INFO draw routine: grid layout ({len(body)} bytes of code and data, rest NOP)"}]


def apply(img: bytes, test: dict | None = None) -> bytes:
    out = bytearray(img)
    for p in patches(img, test):
        o = p["addr"] - B
        assert out[o:o + len(p["old"])] == p["old"]
        out[o:o + len(p["new"])] = p["new"]
    return bytes(out)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "scripts"))
    import m9_film_looks as fl
    import m9_info_i18n
    import m9_info_iso
    _g, _pol, st, base = fl.stock_luts()
    img = m9_info_iso.apply(m9_info_i18n.apply(base.leaf("BF547")))
    p = patches(img)[0]
    print(f"{p['addr']:#08x} {len(p['new'])} B  {p['what']}")
    print("instructions checked against the disassembler:", p["verified"])
    a = code(); a.assemble()
    if "-l" in sys.argv:
        for pc, b, t in a.listing:
            print(f"  {pc:#x}  {b.hex():<16} {t}")
    for k in ("sapp", "gb", "tbox", "lines"):
        print(f"  {k}: {a.labels[k]:#x}")
