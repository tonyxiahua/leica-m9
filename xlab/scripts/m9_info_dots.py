#!/usr/bin/env python3
"""INFO page: black / grey / red, dot-matrix numbers sized by importance, bars under battery and
remaining shots (Pro Max base, BF547 1.216 + Pro Max v1.0). Applied on top of m9_info_i18n and
m9_info_iso, instead of scripts/m9_info_grid.py (XLAB v9, never flashed).

Sizes: shutter speed largest (65 px in variant 3, 52 px in variant 4), ISO next (39 px), battery,
remaining shots and the lens small (21 px). The dots of ISO and of the small digits are the same.

    variant "3"   row 1: shutter (a red A in the corner in aperture priority)
                  row 2: ISO | lens    row 3: battery | shots
    variant "4"   rows 1-3: shutter, ISO, lens, each across the page (label left, value
                  right-aligned)    row 4: battery | shots
    variant "4m"  as "4a", plus the exposure indicator > o < in manual exposure: one call of
                  m9_info_meter's meter_full, which reads the meter and draws (see that file);
                  the "M" in front of a manual shutter speed is left out, the indicator stands for it
    variant "4a"  as "4", and auto ISO reads "Auto" in dot letters in every language (as "Bulb"
                  does; "4" shows the camera language's word for it in the font)
    variant "4c"  as "4m" without the lens: row 3 is three cells (lens | white balance | exposure
                  compensation), which scripts/m9_v22_cells.py draws; here only its two dividers

Battery and shots, as Pro Max's page had them: label, "100 %" / the count with the digits in dots,
then ten cells (charge) / a row of ticks (free part of the card). A red cursor ends the lit part
of both bars; below 20 % charge, or with less than a tenth of the card free, the lit part is red.

The large digits are Pro Max's dot digits (its table at 0x2a986: one dot per pixel of the small
font), with "/" and "." as two new glyphs in the same format; the small digits are a 5 x 7 set of
their own. "Bulb" has four dot letters in the style of the large digits; all other letters stay
in the fonts.

What changes in the program: 0x2a00c..0x2a986 as a whole. That is Pro Max's dotnum, ifit, iwrap
(only its own INFO routine called them) and its INFO routine 0x2a336, whose entry stays where the
method table slot 0xfcd08 points. The new helpers sit in front of the entry, the data behind the
routine; the rest is NOP. Nothing is read that the page did not read before; nothing is written.

STATUS: variant "4" is the INFO page of XLAB v10 (safety policy set "INFO 页点阵版式"), variant "4a"
that of XLAB 11 (set "INFO 页点阵版式（Auto 点阵）"), variant "4m" that of XLAB 12 (set "INFO 页曝光指示",
together with m9_info_meter's patches, which apply() adds); l10n/promax_l10n.json picks one with
"_bf547_info_dots". Variant "3" and everything under `test` (fixed values, the fixed indicator
`meter`) exist for emulator screenshots only: such a build does not pass the gate.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import m9_info_grid as G  # noqa: E402
import m9_info_meter as M  # noqa: E402
from m9_info_grid import (A, B, BATT, CANVAS, CHILD_VISIBLE, DRAW, DRAW_END, DRAW_TEXT, FILL_RECT, FILLR, FONT1,  # noqa: E402
                          FONT2, FREE_MB, ISO_FMT, LENS, S_D, S_PIC, SHOTS, SHUTTER, SLOT, SPRINTF, STOCK, TEXT,
                          TOTAL_MB, TR, TW, UDIV, rgb)

START = 0x2A00C                             # Pro Max dotnum; ifit 0x2a0d8, iwrap 0x2a192, info_draw 0x2a336
DOTD = 0x2A986                              # Pro Max dot digits '0'..'9', '-': 28 bytes each (advance, 0, 13 x u16)
K_BATT, K_SHOTS, K_SHUTTER, K_LENS = 0x28286, 0x2828D, 0x282A0, 0x282AD   # keys (m9_info_i18n)
EXTERNAL_OK: dict = {}                      # pc -> target of calls into the replaced range that cannot run (m9_base12)

COL = {k: rgb(v) for k, v in {"bg": "#000000", "line": "#3a3a40", "grey": "#8e8e93", "dim": "#3a3a40",
                              "white": "#ffffff", "red": "#e20613"}.items()}
X0, X1, XM = 8, 312, 160                    # frame, column split
Y0, YB = 4, 236                             # frame top / bottom
TX1, TX2 = X0 + 8, XM + 8                   # text / bar left edge in a left / right cell
RIGHT = X1 - 8                              # right edge of right-aligned values
LAB_DY = 3                                  # label below a row's top line
SMALL, LETTERS = 0x10, 0x20                 # dmix size = dot pitch (+ SMALL: the 5 x 7 set; + LETTERS: also B u l b
                                            # in dots, or > o < in the small set)
AUTO = 0x40                                 # + AUTO (with LETTERS, variant "4a"): also A t o in dots
P_ISO, P_SMALL = 3, 3 | SMALL               # ISO; battery, shots, lens (the shutter: per layout)
SMALL_H = 7 * 3                             # height of the small digits
BASE1, BASE2 = 14, 19                       # text() y = bottom of the dots - this (FONT1, FONT2): baselines level
CELLS, CELL_P, CELL_W = 10, 13, 10          # battery: ten cells
TICKS, TICK_P, TICK_W = 42, 3, 2            # card: ticks
BAR_H = 8                                   # the cursor is 3 px taller on both sides
SLASH = (5, [3 << (8 - (3 - r // 4)) for r in range(13)])       # 2 dots wide, right top to left bottom
PERIOD = (4, [0] * 11 + [0x180, 0x180])
# "Bulb" in the style of the large digits (2 px strokes; capital 13 rows, x-height 9): advance, 13 rows
LETTER_GLYPHS = {
    "B": (10, "1111111000 1111111100 1100000110 1100000110 1100000110 1111111100 1111111100 1100000110 1100000110 "
              "1100000110 1100000110 1111111100 1111111000"),
    "u": (9, "0 0 0 0 1100001100 1100001100 1100001100 1100001100 1100001100 1100001100 1100011100 0111111100 0011101100"),
    "l": (4, " ".join(["1100000000"] * 13)),
    "b": (9, "1100000000 1100000000 1100000000 1100000000 1101110000 1111111000 1110001100 1100001100 1100001100 "
             "1100001100 1110001100 1111111000 1101110000"),
}
# "Auto": A t o in the same style (u is above); only variant "4a" has them, after the four letters above
AUTO_GLYPHS = {
    "A": (11, "0000110000 0001111000 0001111000 0011001100 0011001100 0011001100 0110000110 0110000110 0111111110 "
              "0111111110 1100000011 1100000011 1100000011"),
    "t": (6, "0 0 0110000000 0110000000 1111100000 1111100000 0110000000 0110000000 0110000000 0110000000 0110000000 "
             "0111100000 0011100000"),
    "o": (9, "0 0 0 0 0011110000 0111111000 1110011100 1100001100 1100001100 1100001100 1110011100 0111111000 0011110000"),
}
# small digits "0123456789-/." : 5 x 7, in the same record format (rows 8-13 empty)
SMALL_GLYPHS = [
    "01110 10001 10001 10001 10001 10001 01110", "00100 01100 00100 00100 00100 00100 01110",
    "01110 10001 00001 00010 00100 01000 11111", "11111 00010 00100 00010 00001 10001 01110",
    "00010 00110 01010 10010 11111 00010 00010", "11111 10000 11110 00001 00001 10001 01110",
    "00110 01000 10000 11110 10001 10001 01110", "11111 00001 00010 00100 01000 01000 01000",
    "01110 10001 10001 01110 10001 10001 01110", "01110 10001 10001 01111 00001 00010 01100",
    "00000 00000 00000 11111 00000 00000 00000", "00000 00001 00010 00100 01000 10000 00000",
    "00000 00000 00000 00000 00000 11000 11000",
]
SMALL_ADV = [6] * 12 + [3]
MARK_GLYPHS = ["10000 11000 11100 11110 11100 11000 10000", "01110 11111 11111 11111 11111 11111 01110",
               "00010 00110 01110 11110 01110 00110 00010"]                  # > o < (test builds only)
MARK_ADV = [6, 7, 6]
METER = {-2: ">", -1: ">o", 0: "o", 1: "o<", 2: "<"}     # under by a stop or more ... over by a stop or more

# row tops; "small" = top of the battery | shots row
LAYOUT = {
    "3": {"shut": Y0, "iso": 100, "small": 170, "p_shut": 5},
    "4": {"shut": Y0, "iso": 82, "lens": 134, "small": 170, "p_shut": 4},
    "4a": {"shut": Y0, "iso": 82, "lens": 134, "small": 170, "p_shut": 4},
    "4m": {"shut": Y0, "iso": 82, "lens": 134, "small": 170, "p_shut": 4},
    "4c": {"shut": Y0, "iso": 82, "lens": 134, "small": 170, "p_shut": 4},
}
SMALL_VAL, SMALL_BAR = 25, 51               # dots / bar below the top of the battery | shots row
CELL_X = (142, 224)                         # variant "4c": the dividers of row 3


def code1(variant: str, test: dict | None, lab: dict) -> A:
    a = A(START)
    C, L = COL, LAYOUT[variant]
    cells = variant == "4c"
    four = variant in ("4", "4a", "4m", "4c")
    marks = bool(four and test and test.get("meter") is not None)     # the exposure indicator: test builds only
    auto = variant in ("4a", "4m", "4c")
    meter = variant in ("4m", "4c") and not marks
    ys, yi, yb, P_SHUT = L["shut"], L["iso"], L["small"], L["p_shut"]
    yl = L["lens"] if four else yi
    bar_y = yb + SMALL_BAR
    buf = lambda r="R0": (a.mov(r, "FP"), a.add7(r, -0x30))

    def child(r, off):
        a.mov(r, "P5"); a.li("R2", off); a.add(r, r, "R2")

    def dmix(x, y, font, size):
        buf(); a.li("R1", x); a.li("R2", y); a.li("R3", font); a.li("P0", size); a.call("dmix")

    def valr(y, limit, size):                # buf right-aligned at RIGHT, dots from y; R0 = 0 when wider than limit
        buf(); a.li("R1", limit); a.li("R2", y); a.li("P0", size); a.call("valr")

    # ================================================================ helpers, in front of the entry
    # ------------------------------------------------ dmix(R0 str, R1 x, R2 y, R3 font, P0 size), colour R4 -> R0 = end x
    # '0'-'9' '-' '/' '.' as dot glyphs with their top at y (size = dot pitch, + SMALL for the 5 x 7 set; the dot
    # is a square of pitch - 1); every other run of bytes in the font, baseline level with the bottom of the dots
    a.label("dmix")
    a.push(4, 3); a.link(0x64)   # FP-4 font, -8 y, -0xc rows left, -0x10 column x, -0x14 advance, -0x18 pitch,
    a.st32("FP", -4, "R3"); a.st32("FP", -8, "R2")              # -0x1c dot, -0x20 small, -0x24 rows, -0x54..-0x25 run
    a.mov("P3", "R0"); a.mov("R5", "R1")
    a.mov("R3", "P0"); a.mov("R1", "R3"); a.lsr("R1", 4); a.st32("FP", -0x20, "R1")
    a.li("R2", 15); a.and_("R3", "R3", "R2"); a.st32("FP", -0x18, "R3"); a.add7("R3", -1); a.st32("FP", -0x1C, "R3")
    a.li("R2", 13); a.btst("R1", 0); a.if_cc("dm_big", neg=True)
    a.li("R2", 7)
    a.label("dm_big")
    a.st32("FP", -0x24, "R2")
    a.label("dm_loop")
    a.ldb("R0", "P3", 0); a.cmp("R0", "==", 0); a.if_far("dm_done")
    a.ld32("R3", "FP", -0x20); a.call("gly")
    a.cmp("P4", "==", 0); a.if_cc("dm_run")
    a.add7("P3", 1)
    a.ld32("R6", "FP", -8)
    a.ldb("R0", "P4", 0); a.st32("FP", -0x14, "R0"); a.add7("P4", 2)
    a.ld32("R0", "FP", -0x24); a.st32("FP", -0xC, "R0")
    a.label("dm_row")
    a.ldw("R7", "P4", 0); a.add7("P4", 2)
    a.st32("FP", -0x10, "R5"); a.li("P5", 10)
    a.label("dm_col")
    a.btst("R7", 9); a.if_cc("dm_skip", neg=True)
    a.ld32("R0", "FP", -0x10); a.mov("R1", "R6"); a.ld32("R2", "FP", -0x1C); a.mov("R3", "R2"); a.call(FILLR)
    a.label("dm_skip")
    a.shl("R7", 1)
    a.ld32("R0", "FP", -0x10); a.ld32("R1", "FP", -0x18); a.add("R0", "R0", "R1"); a.st32("FP", -0x10, "R0")
    a.add7("P5", -1); a.cmp("P5", "==", 0); a.if_cc("dm_col", neg=True)
    a.ld32("R0", "FP", -0x18); a.add("R6", "R6", "R0")
    a.ld32("R0", "FP", -0xC); a.add7("R0", -1); a.st32("FP", -0xC, "R0"); a.cmp("R0", "==", 0); a.if_cc("dm_row", neg=True)
    a.ld32("R0", "FP", -0x14); a.ld32("R1", "FP", -0x18); a.mul("R0", "R1"); a.add("R5", "R5", "R0")
    a.jump_s("dm_loop")
    a.label("dm_run")
    a.mov("P5", "FP"); a.add7("P5", -0x40); a.add7("P5", -0x14)
    a.label("dm_rc")
    a.ldb("R0", "P3", 0); a.cmp("R0", "==", 0); a.if_cc("dm_re")
    a.ld32("R3", "FP", -0x20); a.call("gly")
    a.cmp("P4", "==", 0); a.if_cc("dm_re", neg=True)
    a.stb("P5", 0, "R0"); a.add7("P5", 1); a.add7("P3", 1)
    a.jump_s("dm_rc")
    a.label("dm_re")
    a.li("R0", 0); a.stb("P5", 0, "R0")
    a.ld32("R0", "FP", -0x18); a.ld32("R1", "FP", -0x24); a.mul("R0", "R1"); a.ld32("R2", "FP", -8); a.add("R2", "R2", "R0")
    a.ld32("R3", "FP", -4)
    a.li("R7", BASE2); a.cmp("R3", "==", FONT2); a.if_cc("dm_f2")
    a.li("R7", BASE1)
    a.label("dm_f2")
    a.sub("R2", "R2", "R7")
    a.mov("R0", "FP"); a.add7("R0", -0x40); a.add7("R0", -0x14); a.mov("R1", "R5")
    a.call(TEXT)
    a.mov("R0", "FP"); a.add7("R0", -0x40); a.add7("R0", -0x14); a.ld32("R1", "FP", -4)
    a.call(TW)
    a.add("R5", "R5", "R0")
    a.jump_s("dm_loop")
    a.label("dm_done")
    a.mov("R0", "R5")
    a.unlink(); a.pop(4, 3); a.rts()

    # ------------------------------------------------ gly(R0 byte, R3 size >> 4) -> P4 = its dot glyph, 0 if none; keeps R0
    a.label("gly")
    a.mov("R1", "R0"); a.add7("R1", -48); a.li("R2", 10); a.cmp("R1", "<u", "R2"); a.if_cc("gl_have")
    for k, ch in ((10, "-"), (11, "/"), (12, ".")):
        a.li("R1", k); a.li("R2", ord(ch)); a.cmp("R0", "==", "R2"); a.if_cc("gl_have")
    a.btst("R3", 1); a.if_cc("gl_none", neg=True)            # letters only where the caller asks for them
    a.btst("R3", 0); a.if_cc("gl_marks" if marks else "gl_none")     # the small set has no letters
    for k, ch in enumerate(LETTER_GLYPHS, 13):
        a.li("R1", k); a.li("R2", ord(ch)); a.cmp("R0", "==", "R2"); a.if_cc("gl_have")
    if auto:                                 # A t o: only where the caller asks for them as well
        a.btst("R3", 2); a.if_cc("gl_none", neg=True)
        for k, ch in enumerate(AUTO_GLYPHS, 13 + len(LETTER_GLYPHS)):
            a.li("R1", k); a.li("R2", ord(ch)); a.cmp("R0", "==", "R2"); a.if_cc("gl_have")
    if marks:
        a.jump_s("gl_none")
        a.label("gl_marks")
        for k, ch in enumerate("> o <".split(), 13):
            a.li("R1", k); a.li("R2", ord(ch)); a.cmp("R0", "==", "R2"); a.if_cc("gl_have")
    a.label("gl_none")
    a.li("P4", 0)
    a.rts()
    a.label("gl_have")
    a.la("P4", "g_small"); a.btst("R3", 0); a.if_cc("gl_mul")
    a.li("P4", DOTD); a.li("R2", 11); a.cmp("R1", "<", "R2"); a.if_cc("gl_mul")
    a.la("P4", "g_slash"); a.add7("R1", -11)
    a.label("gl_mul")
    a.li("R2", 28); a.mul("R1", "R2"); a.mov("P0", "R1"); a.add("P4", "P4", "P0")
    a.rts()

    # ------------------------------------------------ valr(R0 str, R1 widest, R2 y, P0 size) -> R0 = 1 drawn, 0 too wide
    # white, right-aligned at RIGHT. The width comes from drawing it once in the page colour.
    a.label("valr")
    a.push(4, 3); a.link(0xC)
    a.mov("R5", "R0"); a.mov("R7", "R1"); a.mov("R6", "R2"); a.mov("P3", "P0")
    a.li("R4", C["bg"]); a.li("R1", TX1); a.li("R3", FONT2); a.call("dmix")
    a.add7("R0", -TX1)                        # width
    a.cmp("R0", "<=", "R7"); a.if_cc("vr_ok")
    a.li("R0", 0)
    a.jump_s("vr_r")
    a.label("vr_ok")
    a.li("R1", RIGHT); a.sub("R1", "R1", "R0")
    a.li("R4", C["white"]); a.mov("R0", "R5"); a.mov("R2", "R6"); a.li("R3", FONT2); a.mov("P0", "P3"); a.call("dmix")
    a.li("R0", 1)
    a.label("vr_r")
    a.unlink(); a.pop(4, 3); a.rts()

    # ------------------------------------------------ bar(R0 x, R1 lit, R2 pieces, R3 pitch, P0 width), lit colour R4
    # pieces from x: the first `lit` in R4, the rest dim; a red cursor right after the lit part
    a.label("bar")
    a.push(4, 3); a.link(0x1C)   # FP-4 lit colour, -8 lit, -0xc x
    a.st32("FP", -4, "R4"); a.st32("FP", -8, "R1"); a.st32("FP", -0xC, "R0")
    a.mov("R5", "R0"); a.mov("R6", "R1"); a.mov("R7", "R2"); a.mov("P3", "R3"); a.mov("P4", "P0")
    a.label("ba_l")
    a.li("R4", C["dim"])
    a.cmp("R6", "<=", 0); a.if_cc("ba_d")
    a.ld32("R4", "FP", -4)
    a.label("ba_d")
    a.mov("R0", "R5"); a.li("R1", bar_y); a.mov("R2", "P4"); a.li("R3", BAR_H); a.call(FILLR)
    a.mov("R0", "P3"); a.add("R5", "R5", "R0")
    a.add7("R6", -1); a.add7("R7", -1); a.cmp("R7", "==", 0); a.if_cc("ba_l", neg=True)
    a.ld32("R0", "FP", -8); a.mov("R1", "P3"); a.mul("R0", "R1"); a.ld32("R1", "FP", -0xC); a.add("R0", "R0", "R1")
    a.add7("R0", -2); a.li("R1", bar_y - 3); a.li("R2", 2); a.li("R3", BAR_H + 6); a.li("R4", C["red"]); a.call(FILLR)
    a.unlink(); a.pop(4, 3); a.rts()

    # ------------------------------------------------ sapp(R0 dst, R1 src, R2 max bytes) -> R0 = end of dst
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

    # ------------------------------------------------ tbox(R0 text, R1 -> rect {x0,y0,x1,y1}, R2 font), colour R4
    a.label("tbox")
    a.link(0x18)
    a.st32("SP", 0xC, "R2"); a.st32("SP", 0x10, "R4"); a.li("R2", 0xF); a.st32("SP", 0x14, "R2")
    a.mov("R2", "R1"); a.mov("R1", "R0")
    a.li("P2", CANVAS); a.ld32("R0", "P2", 0)
    a.call(DRAW_TEXT)
    a.unlink(); a.rts()

    a.label("h_end")
    a.data(bytes(DRAW - lab.get("h_end", DRAW)))

    # ================================================================ INFO draw (slot 0xfcd08), R0 = INFO widget
    a.label("info_draw")
    a.push(4, 3); a.link(0x54 if meter else 0x50)   # text buffer FP-0x30..-1 (48 bytes); SP+0..0x1f for calls;
                                                    # variant "4m": FP-0x34 = 1 in manual exposure
    a.mov("P5", "R0")
    a.ld32("R0", "P5", 0x14); a.cmp("R0", "==", 0); a.if_far("id_stock", neg=True)
    a.ld32("R0", "P5", 0x18); a.cmp("R0", "==", 0); a.if_far("id_stock", neg=True)
    a.li("R0", 0)
    for off in CHILD_VISIBLE:
        a.stb("P5", off, "R0")
    a.li("P2", CANVAS); a.ld32("R0", "P2", 0)
    a.mov("R1", "P5"); a.add7("R1", 0x14); a.li("R2", C["bg"])
    a.call(FILL_RECT)

    # ---- shutter text of the stock child ("A 1/125s", "1/125s", "8s", "Bulb"), largest; the "s" after a
    #      fraction is dropped ("1/125"), kept after seconds ("8s"); "Bulb" in dots as well
    if test and test.get("shutter"):
        a.la("P3", "t_shut")
    else:
        child("R0", SHUTTER); a.mov("P3", "R0")
    if meter:
        # manual exposure ("M 1/125s"): the exposure indicator > o < as in the viewfinder, left of the value.
        # meter_full(widget) of m9_info_meter (called below, after the value) reads the meter, draws and keeps
        # the three symbols up to date. The "M " is left out: the indicator stands for it.
        a.li("R0", 0); a.st32("FP", -0x34, "R0")
        a.ldb("R0", "P3", 0); a.li("R1", ord("M")); a.cmp("R0", "==", "R1"); a.if_cc("sh_m", neg=True)
        a.ldb("R0", "P3", 1); a.li("R1", 0x20); a.cmp("R0", "==", "R1"); a.if_cc("sh_m", neg=True)
        a.add7("P3", 2); a.li("R0", 1); a.st32("FP", -0x34, "R0")
        a.label("sh_m")
    if not four:                              # "A " becomes a small red A in the corner
        a.ldb("R0", "P3", 0); a.li("R1", ord("A")); a.cmp("R0", "==", "R1"); a.if_cc("sh_m", neg=True)
        a.ldb("R0", "P3", 1); a.li("R1", 0x20); a.cmp("R0", "==", "R1"); a.if_cc("sh_m", neg=True)
        a.add7("P3", 2)
        a.li("R4", C["red"]); a.la("R0", "s_a"); a.li("R1", X1 - 18); a.li("R2", ys + LAB_DY); a.li("R3", FONT1)
        a.call(TEXT)
        a.label("sh_m")
    buf(); a.mov("R1", "P3"); a.li("R2", 47); a.call("sapp")
    a.mov("P0", "R0"); buf(); a.mov("P1", "R0")
    a.label("sh_sc")
    a.ldb("R0", "P1", 0); a.cmp("R0", "==", 0); a.if_cc("sh_d")
    a.add7("P1", 1); a.li("R1", ord("/")); a.cmp("R0", "==", "R1"); a.if_cc("sh_sc", neg=True)
    a.ldb("R0", "P0", -1); a.li("R1", ord("s")); a.cmp("R0", "==", "R1"); a.if_cc("sh_d", neg=True)
    a.li("R0", 0); a.stb("P0", -1, "R0")
    a.label("sh_d")
    if four:
        valr(ys + 22, 300, P_SHUT | LETTERS)
    else:
        a.li("R4", C["white"]); dmix(TX1, ys + 25, FONT2, P_SHUT | LETTERS)

    if meter:                                 # after the value: valr draws it once in black from the left edge
        a.ld32("R0", "FP", -0x34); a.cmp("R0", "==", 0); a.if_cc("sh_nm")
        a.mov("R0", "P5"); a.call(M.METER_FULL)
        a.label("sh_nm")
    # ---- a fixed exposure indicator from a test value (design sheets only; the real one is drawn above)
    if marks:
        mx, my = TX1, ys + 40
        for ch, x in ((">", mx), ("o", mx + 20), ("<", mx + 43)):
            a.li("R4", C["red"] if ch in METER[test["meter"]] else C["dim"])
            a.la("R0", "s_m" + str(ord(ch))); a.li("R1", x); a.li("R2", my); a.li("R3", FONT1)
            a.li("P0", 3 | SMALL | LETTERS); a.call("dmix")

    # ---- ISO: what iso_fmt writes ("160": dots; "Auto" in the camera's language: FONT2)
    if test and test.get("iso"):
        buf(); a.la("R1", "t_iso"); a.li("R2", 20); a.call("sapp")
    else:
        buf(); a.call(ISO_FMT)
    if auto:                                  # not a number: auto ISO, whatever the language calls it -> "Auto"
        buf(); a.mov("P0", "R0")
        a.ldb("R1", "P0", 0); a.add7("R1", -48); a.li("R2", 10); a.cmp("R1", "<u", "R2"); a.if_cc("iso_num")
        buf(); a.la("R1", "s_auto"); a.li("R2", 8); a.call("sapp")
        a.label("iso_num")
        valr(yi + 6, 300, P_ISO | LETTERS | AUTO)
    elif four:
        valr(yi + 6, 300, P_ISO)
    else:
        a.li("R4", C["white"]); dmix(TX1, yi + 25, FONT2, P_ISO)

    # ---- lens text through tr(): digits in small dots when it fits, else in the font in its cell
    if not cells:
        a.la("R0", "t_lens") if test else child("R0", LENS)
        a.call(TR)
        a.mov("R1", "R0"); buf(); a.li("R2", 47); a.call("sapp")
        if four:
            valr(yl + 8, 190, P_SMALL)
            a.cmp("R0", "==", 0); a.if_cc("l_done", neg=True)
        else:
            ly = yi + 25 + 13 * P_ISO - SMALL_H                               # bottom level with the ISO digits
            a.li("R4", C["bg"]); dmix(TX2, ly, FONT2, P_SMALL)               # drawn in the page colour: its width
            a.li("R1", RIGHT); a.cmp("R0", "<=", "R1"); a.if_cc("l_box", neg=True)
            a.li("R4", C["white"]); dmix(TX2, ly, FONT2, P_SMALL)
            a.jump_s("l_done")
            a.label("l_box")
        a.li("R4", C["white"]); buf(); a.la("R1", "r_lens"); a.li("R2", FONT2 if four else FONT1); a.call("tbox")
        a.label("l_done")

    # ---- battery "75 %": small dots; ten cells, charge / 10 of them lit; red below 20 %
    a.li("R7", test["batt"]) if test else a.ld32("R7", "P5", BATT)
    a.cmp("R7", "<", 0); a.if_cc("b_lo", neg=True)
    a.li("R7", 0)
    a.label("b_lo")
    a.li("R0", 100); a.cmp("R0", "<", "R7"); a.if_cc("b_hi", neg=True)
    a.mov("R7", "R0")
    a.label("b_hi")
    buf(); a.li("R1", S_D); a.mov("R2", "R7"); a.call(SPRINTF)
    buf(); a.mov("R1", "R0"); a.li("R2", 8); a.call("sapp")
    a.la("R1", "s_pct"); a.li("R2", 2); a.call("sapp")
    a.li("R4", C["white"])
    a.li("R0", 20); a.cmp("R7", "<", "R0"); a.if_cc("b_w", neg=True)
    a.li("R4", C["red"])
    a.label("b_w")
    dmix(TX1, yb + SMALL_VAL, FONT1, P_SMALL)
    a.mov("R0", "R7"); a.li("R1", 10); a.call(UDIV)
    a.mov("R1", "R0"); a.li("R0", TX1); a.li("R2", CELLS); a.li("R3", CELL_P); a.li("P0", CELL_W); a.call("bar")

    # ---- card (R5 free MB, R6 total MB): R7 = lit ticks = free part
    if test:
        a.li("R5", test["free"]); a.li("R6", test["total"])
    else:
        a.ld32("R5", "P5", FREE_MB); a.ld32("R6", "P5", TOTAL_MB)
    a.li("R7", 0)
    a.cmp("R6", "<=", 0); a.if_cc("c_none")
    a.cmp("R6", "<u", "R5"); a.if_cc("c_ok", neg=True)
    a.mov("R5", "R6")                         # never more free than the card holds
    a.label("c_ok")
    a.mov("R0", "R5"); a.li("R1", TICKS); a.mul("R0", "R1"); a.mov("R1", "R6"); a.call(UDIV)
    a.mov("R7", "R0")
    a.jump_s("c_shots")
    a.label("c_none")
    a.li("R5", 0); a.li("R6", 0)
    a.label("c_shots")
    # ---- remaining shots in small dots, then the unit (key "pic") unless the language has a blank there
    buf()
    a.la("R1", "t_shots") if test else child("R1", SHOTS)
    a.li("R2", 12); a.call("sapp")
    a.li("R4", C["white"]); dmix(TX2, yb + SMALL_VAL, FONT1, P_SMALL)
    a.mov("P3", "R0")
    a.li("R0", S_PIC); a.call(TR)
    a.mov("P4", "R0")
    a.ldb("R0", "P4", 0); a.li("R1", 0x20); a.cmp("R0", "<=u", "R1"); a.if_cc("s_bar")
    a.mov("R0", "P4"); a.mov("R1", "P3"); a.add7("R1", 3); a.li("R2", yb + SMALL_VAL + SMALL_H - BASE1)
    a.li("R3", FONT1); a.call(TEXT)
    a.label("s_bar")
    a.li("R4", C["white"])
    a.mov("R0", "R5"); a.li("R1", 10); a.mul("R0", "R1"); a.cmp("R0", "<u", "R6"); a.if_cc("s_w", neg=True)
    a.li("R4", C["red"])                      # less than a tenth of the card left
    a.label("s_w")
    a.li("R0", TX2); a.mov("R1", "R7"); a.li("R2", TICKS); a.li("R3", TICK_P); a.li("P0", TICK_W); a.call("bar")

    # ---- grid lines and labels last: valr measures by drawing across the row in the page colour
    hl = (Y0, yi, yl, yb, YB) if four else (Y0, yi, yb, YB)
    lines = [(X0, y, X1 - X0 + 1, 1) for y in hl] + [(X0, Y0, 1, YB - Y0 + 1), (X1, Y0, 1, YB - Y0 + 1),
                                                     (XM, yb if four else yi, 1, YB - (yb if four else yi))]
    if cells:
        lines += [(x, yl, 1, yb - yl) for x in CELL_X]
    a.li("R4", C["line"]); a.la("P4", "lines"); a.li("R7", len(lines))
    a.label("gl")
    a.ldw("R0", "P4", 0); a.ldw("R1", "P4", 2); a.ldw("R2", "P4", 4); a.ldw("R3", "P4", 6)
    a.call(FILLR)
    a.add7("P4", 8); a.add7("R7", -1); a.cmp("R7", "==", 0); a.if_cc("gl", neg=True)
    # labels: the keys through tr(), small and grey
    labels = [(K_BATT, TX1, yb + LAB_DY), (K_SHOTS, TX2, yb + LAB_DY)]
    if four:                                  # ISO, lens: on the baseline of the values
        labels += [(K_SHUTTER, TX1, ys + LAB_DY), (lab.get("s_iso", 0), TX1, yi + 6 + 13 * P_ISO - BASE1)]
        if not cells:
            labels += [(K_LENS, TX1, yl + 8 + SMALL_H - BASE1)]
    else:
        labels += [(K_SHUTTER, TX1, ys + LAB_DY), (lab.get("s_iso", 0), TX1, yi + LAB_DY), (K_LENS, TX2, yi + LAB_DY)]
    a.li("R4", C["grey"]); a.la("P4", "labels"); a.li("R7", len(labels))
    a.label("ll")
    a.ld32("R0", "P4", 0); a.call(TR)
    a.ldw("R1", "P4", 4); a.ldw("R2", "P4", 6); a.li("R3", FONT1); a.call(TEXT)
    a.add7("P4", 8); a.add7("R7", -1); a.cmp("R7", "==", 0); a.if_cc("ll", neg=True)

    a.li("R0", 0)
    a.st32("P5", 0x40, "R0")                  # paint state clean, as widget_default_draw does
    a.unlink(); a.pop(4, 3); a.rts()
    a.label("id_stock")
    a.mov("R0", "P5")
    a.unlink(); a.pop(4, 3)
    a.jump_l(STOCK)

    a.align(4)
    a.label("lines")
    for r in lines:
        a.data(struct.pack("<4H", *r))
    a.label("labels")
    for key, x, y in labels:
        a.data(struct.pack("<IHH", key, x, y))
    lens = (118, yl + 1, X1 - 4, yb - 1) if four else (XM + 4, yi + 20, X1 - 4, yb - 1)
    a.label("r_lens"); a.data(struct.pack("<4I", *lens))
    a.label("g_slash")                        # "/", ".", then the letters, in the order gly counts them
    for adv, grows in (SLASH, PERIOD):
        a.data(bytes((adv, 0)) + b"".join(struct.pack("<H", r) for r in grows))
    for adv, g in list(LETTER_GLYPHS.values()) + (list(AUTO_GLYPHS.values()) if auto else []):
        a.data(bytes((adv, 0)) + b"".join(struct.pack("<H", int(r, 2)) for r in g.split()))
    a.label("g_small")
    for adv, g in zip(SMALL_ADV + (MARK_ADV if marks else []), SMALL_GLYPHS + (MARK_GLYPHS if marks else [])):
        a.data(bytes((adv, 0)) + b"".join(struct.pack("<H", int(r, 2) << 5) for r in g.split()) + bytes(12))
    for name, s in (("s_pct", " %"), ("s_iso", "ISO"), ("s_a", "A")):
        a.label(name); a.data(s.encode() + b"\0")
    if auto:
        a.label("s_auto"); a.data(b"Auto\0")
    if marks:
        for ch in "><o":
            a.label("s_m" + str(ord(ch))); a.data(ch.encode() + b"\0")
    if test:
        for name, k in (("t_lens", "lens"), ("t_shots", "shots"), ("t_shut", "shutter"), ("t_iso", "iso")):
            if test.get(k):
                a.label(name); a.data(test[k].encode() + b"\0")
    a.align(2)
    return a


def code(variant: str, test: dict | None = None) -> A:
    """assembled until the addresses that go into data (labels, the gap in front of the entry) settle"""
    lab: dict = {}
    for _ in range(5):
        a = code1(variant, test, lab)
        a.assemble()
        if a.labels == lab:
            break
        lab = dict(a.labels)
    else:
        raise SystemExit("m9_info_dots: label addresses do not settle")
    assert a.labels["info_draw"] == DRAW, f"entry at {a.labels['info_draw']:#x}"
    return a


def check_base(img: bytes) -> None:
    G.check_base(img)
    want = bytes.fromhex("0a007800fc00cc008601860186018601860186018601cc00fc007800")
    assert img[DOTD - B:DOTD - B + 28] == want, "Pro Max dot digits are not at 0x2a986"
    G.entry(img, START, bytes.fromhex("e305" "00e80900"), "Pro Max dotnum")
    for addr, key in ((K_BATT, b"Batt.\0"), (K_SHOTS, b"Shots\0"), (K_SHUTTER, b"Shutter\0"), (K_LENS, b"Lens \0")):
        assert img[addr - B:addr - B + len(key)] == key, f"key {key!r} is not at {addr:#x} (apply m9_info_i18n first)"
    # nothing outside 0x2a00c..0x2a986 jumps or points into it, except the method table slot (the entry)
    for o in range(0, len(img) - 3, 2):
        pc = B + o
        if START <= pc < DRAW_END:
            continue
        w0, w1 = struct.unpack_from("<HH", img, o)
        if w0 & 0xFF00 in (0xE200, 0xE300):
            off = ((w0 & 0xFF) << 16) | w1
            t = pc + (off - (1 << 24) if off & 0x800000 else off) * 2
            assert not START <= t < DRAW_END or EXTERNAL_OK.get(pc) == t, f"{pc:#x} jumps into the replaced range ({t:#x})"
        v = struct.unpack_from("<I", img, o)[0]
        assert not START <= v < DRAW_END or (pc == SLOT and v == DRAW), f"{pc:#x} holds an address in the range ({v:#x})"


def patches(img: bytes, variant: str = "4", test: dict | None = None) -> list[dict]:
    check_base(img)
    a = code(variant, test); body = a.assemble()
    assert len(body) <= DRAW_END - START, f"{len(body)} bytes, room for {DRAW_END - START}"
    ps = [{"addr": START, "old": img[START - B:DRAW_END - B], "new": body.ljust(DRAW_END - START, b"\0"),
           "used": len(body), "verified": G.verify(a), "helpers": a.labels["h_end"] - START,
           "what": f"INFO page, dot design {variant}: helpers {a.labels['h_end'] - START} bytes in front of the entry, "
                   f"routine and data {len(body) - (DRAW - START)} bytes, rest NOP"}]
    if variant in ("4m", "4c"):               # the code the routine calls, and the page's event method
        ps += M.patches(img)
    return ps


def apply(img: bytes, variant: str = "4", test: dict | None = None) -> bytes:
    out = bytearray(img)
    for p in patches(img, variant, test):
        o = p["addr"] - B
        assert out[o:o + len(p["old"])] == p["old"]
        out[o:o + len(p["new"])] = p["new"]
    return bytes(out)


if __name__ == "__main__":
    import m9_film_looks as fl
    import m9_info_i18n
    import m9_info_iso
    _g, _pol, st, base = fl.stock_luts()
    img = m9_info_iso.apply(m9_info_i18n.apply(base.leaf("BF547")))
    for v in LAYOUT:
        p = patches(img, v)[0]
        print(f"{v}: {p['what']}; instructions checked against the disassembler: {p['verified']}")
