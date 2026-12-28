#!/usr/bin/env python3
"""XLAB 22 on Pro Max v1.4: quick controls inside the INFO page ("design 甲", 2026-12-27); DELETE does nothing.

Upstream's DELETE panel is a page of its own (one function in large type, the others as a strip). XLAB's INFO page
shows the same settings already, so the panel becomes a cursor on that page:

    at rest     the INFO page; its third row is three cells: lens | white balance | exposure compensation
                (m9_info_dots variant "4c" draws the dividers, `cells` here the contents)
    up or down  on that page: the same page with everything but one cell at half brightness and a red bar at the
                cell's left edge; up / down move to the next cell, left / right (and the wheel) change its value;
                two seconds without a key and the page is as before (upstream's timer, as Leica's ISO page);
                INFO closes the page as always
    DELETE      does nothing, on the dark screen and on the INFO page ("delete" is no place to look for settings:
                the user, 2026-12-27). Upstream opened its panel while DELETE was held.

    cells, in the order up / down walk them: film look, ISO, lens, white balance, exposure compensation

What is patched (all of it Pro Max v1.4's panel code, steps 92..141 of upstream, which has no real-camera evidence):
    q_keys     DELETE on the dark screen: Leica's own routine, whatever the switch "Hold DELETE" says
    qk_ikey    DELETE on the INFO page: Leica's own routine (it swallows the key), panel open or not
    pn_key     panel closed: up / down open it (was: DELETE), with the timer running as after DELETE was let go
    pn_ka      panel open: a key that is no arrow and no wheel (MENU, SET, PLAY, ISO) closes it and goes on to Leica's
               routine, as INFO always did; upstream swallowed them ("改成直接生效": the user, 2026-12-27)
    tables     27 table words that led to two stubs Pro Max v1.4 wrote over now lead to intact twins (a held arrow key
               froze the camera in the emulator; see REPEAT_OLD below)
    ikey, rmenu  MENU, SET and PLAY on the INFO page (cursor on or not) act as on the dark screen. MENU: the page answers
               -12 and Leica's own routine opens the menu from the INFO page. SET, PLAY: the page answers DIRECT and
               Leica's root, before its key table, first goes back to its main state (see ROOT_TABLE below)
    pn_k2      the four key codes swap places: up / down move, left / right change
    pn_step    left / right are not turned round for ISO and the like (right = more, as the wheel)
    pk_bld     the ring of functions is fixed: grid positions 0..4, and the grid's order starts with the five cells
    pn_draw    open: INFO draw, then `adj` dims and marks (the panel's own draw, pd_draw, is no longer called)
    info_ext   (XLAB 17) its end goes on to `cells`
The new code sits in pieces of the panel's draw that nothing reaches any more (ROOMS, checked in check_base).

Needs in the same build: m9_info_dots "4c", m9_v17 with INFO_CELLS, m9_menu_tabs.panel_row(False) (the row that
opened the panel's setup page is gone: the functions are fixed, and there is no switch).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import m9_info_dots as dots  # noqa: E402
import m9_menu_tabs as mt  # noqa: E402
import m9_v17 as v17  # noqa: E402

B = 0x20000
FILLR, TEXT, TW, TR, DRAW_TEXT, CANVAS = 0x27418, 0x2744C, 0x291D8, 0x50DCC, 0x8928C, 0x25676C
FONT1, FONT2 = 3, 2
WHITE, GREY, RED = dots.COL["white"], dots.COL["grey"], dots.COL["red"]
INFO_DRAW = 0x2A336                        # XLAB's INFO draw (m9_info_dots)
QK_ITEM, IC_GETV, IC_VAL = 0x2D9BE, 0xCF3FE, 0xCF554
IC_GETV_HEAD = "00e80500" "0830"             # LINK 0x14; R1 = R0
IC_INV_HEAD = "00e80300" "1032"              # LINK 0xc; P2 = R0
F_ISO, F_WB, F_EV, F_LENS, F_LOOK = 0, 1, 2, 5, 8          # the panel's function numbers

# ---- the panel's code and data that change
PN_HOOK, PN_END = 0xC211A, 0xC217E         # pn_draw from "the panel is open" to its end
PD_CALL = 0xC213A                          # ... where it called pd_draw
KEYS = [(0xC4054, 0x75, 0x6C), (0xC405E, 0x64, 0x72), (0xC407C, 0x6C, 0x75), (0xC4086, 0x72, 0x64)]   # R1 = key: u, d, l, r
# Two of Leica's stubs that Pro Max v1.4 wrote over although tables still point to them (its list of routines has them
# at their LINK, two bytes after the entry the tables use, so they looked uncalled). Found 2026-12-27 in the emulator:
# an arrow key held for about a second on the dark screen or the INFO page ends in "EXCEPTION 0x21 ... 0x5771C" and the
# camera no longer answers; Leica's 1.216 and Pro Max v1.3 do not do that. The tables are pointed at intact twins.
REPEAT_OLD, REPEAT_NEW = 0x57714, 0x57704  # the default key-repeat method (returns -12): v1.4 put a text at 0x57718;
                                           # 0x57704 is the same five instructions (the default of the slot before it)
REPEAT_WORDS = (0xFBB2C, 0xFC6A8, 0xFC744, 0xFC790, 0xFC7DC, 0xFC828, 0xFC874, 0xFC8C0, 0xFC90C, 0xFC958, 0xFC9A4, 0xFCAB0, 0xFCAF8,
                0xFCB88, 0xFCBD4, 0xFCC28, 0xFCD14, 0xFCE4C, 0xFCEE8, 0xFCF84, 0xFD014, 0xFD05C, 0xFD0A4, 0xFD134, 0xFD20C, 0xFD254)
RET0_WORD, RET0_OLD, RET0_NEW = 0xFF41C, 0x9BBDC, 0xD747C   # a "return 0" method of the USB mass storage dispatcher: v1.4 put
                                           # a routine of its own at 0x9bbe0 (read from the code; not tried in the emulator)
STUB_M12 = bytes.fromhex("0000" "00e80000" "a063" "01e80000" "1000")   # NOP; LINK 0; R0 = -12; UNLINK; RTS
STUB_0 = bytes.fromhex("0000" "00e80000" "0060" "01e80000" "1000")     # NOP; LINK 0; R0 = 0; UNLINK; RTS
# MENU, SET and PLAY on the INFO page do what they do on the dark screen (2026-12-27, the user: "改成进菜单", then "SET 和
# PLAY 也改成直接生效"). How Leica's root (uiroot_on_key 0x497dc) treats a key while the INFO page is up: the page
# answers, and the root looks the key up in its own table (0xe8ac0, at 0x498de), as on the dark screen.
#   MENU (entry 0x49b60): the answer -1, which Leica's INFO page gives, leads to 0x483ec, which puts a page away; an
#     answer below -1 leads to 0x48af4, the routine that opens the menu, and that routine has a case of its own for the
#     INFO page (mode 6: 0x48b42 hides the INFO widget, then shows the menu). So the page now answers MENU_ANSWER
#     (-12, what a page without a key routine answers), and Leica's code does the rest; nothing of the root is changed.
#   SET, PLAY (entries 0x49b20, 0x49a6c): the root's state word masks them while the INFO page is up, and the entries
#     return at once. The page now answers DIRECT for these two, and before the table the root, on that answer alone,
#     calls its own "back to the main state" (0x4829c: the page is put away, the state word is the dark screen's) and
#     goes on to the table. Nothing else answers DIRECT, so other keys and other pages are as before.
ROOT_TABLE = 0x498DE                       # uiroot_on_key: R0 = -0x53 (X), the first instruction of the table look-up (R5 = key, R6 = root, R7 = answer)
ROOT_MAIN = 0x4829C                        # uiroot: back to the main state
ROOT_MENU_OPEN, ROOT_MENU_INFO = 0x48AF4, 0x48B42   # uiroot: MENU opens the menu, by mode (table 0xe89fc); its case for mode 6, the INFO page
ROOT_KEYS = {"m": 0x49B60, "s": 0x49B20, "v": 0x49A6C}   # the table's entries for MENU, SET, PLAY
MENU_ANSWER, DIRECT = -12, -0x7F00
PN_KA_OTHER = 0xCAE1E                      # pn_ka (cursor on), a key that is no arrow and no wheel: "not INFO -> swallow it"
STEP_MASK = 0x87DDA                        # R2 = 0x5a15: the functions whose up means "more"
INFO_KEY = 0x4F028                         # Leica's key routine of the INFO page: d l r u x swallowed, the rest back to the root
ROOT_X = 0x499DE                           # Leica's DELETE on the dark screen
Q_KEYS, IKEY_X = 0x9FA2C, 0x9FA74          # the root's DELETE entry; the INFO key slot (0x9fa62) where the key is DELETE
PN_KEY_X, PN_KEY_END = 0x8DBFE, 0x8DC60    # pn_key, panel closed: from "is it DELETE" to its end; P0 = PN_FLAG, R2 = key
PN_FLAG, PN_START, IC_INV = 0xC3324, 0x7E948, 0xCF53A   # +4: DELETE is down, +8: opened on the INFO page; start the timer; redraw
PK_DEF, PK_DEF_OLD = 0x3A6C4, "23e1ff0f" "5a54" "010c" "0410" "23e10302" "9a56"
ORDER, ORDER_OLD = 0x98D74, bytes.fromhex("02010b000c0304090a08050d")
ORDER_NEW = bytes([F_LOOK, F_ISO, F_LENS, F_WB, F_EV, 0x0B, 0x0C, 3, 4, 9, 10, 0x0D])
CFG, QK_N, RING = 0x98D68, 0x98D6C, 0xC3340
CFG_OLD, RING_OLD = 0x00801203, bytes.fromhex("0201080" "00c0304090a08")
CFG_NEW = (CFG_OLD & ~0xFFF) | 0x1F
RING_NEW = ORDER_NEW[:5] + RING_OLD[5:]

# pieces of the panel's draw nothing reaches once pd_draw is not called: (start, bytes, upstream's name, SHA-256[:16])
ROOMS = [(0x77A88, 152, "pd_cvz"), (0x882F8, 132, "pd_cvt"), (0x8A930, 128, "pd_nth"), (0x7F808, 116, "pd_val"),
         (0xB1430, 104, "pd_ctr"), (0x8B484, 88, "pd_idx"), (0x4782C, 76, "pd_draw"), (0x6ECA4, 52, "pd_data"),
         (0x83BBC, 48, "pd_opts"), (0x6D6FC, 112, "pd_one"), (0x5B3D8, 112, "pd_head"), (0xD5218, 146, "pd_zh")]
DEAD = [(0x2CBDC, 40, "pd_set")]           # reached from those alone as well; not used as a room
PN_ROOM = (PN_HOOK + 4, PN_END)            # and the rest of pn_draw behind the new jump

# ---- geometry (320 x 240)
ROW2, ROW3, ROW4 = dots.LAYOUT["4c"]["iso"], dots.LAYOUT["4c"]["lens"], dots.LAYOUT["4c"]["small"]
X0, X1 = dots.X0, dots.X1
CX1, CX2 = dots.CELL_X
LOOK_X1, LOOK_Y1 = 184, ROW2 + 28          # the film look's corner of the ISO row
TEXT_Y, LABEL_Y, ICON_Y = ROW3 + 9, ROW3 + 9, ROW3 + 9
CUT_MAX = 63                               # bytes of a text that is cut to fit
GAP = 6
# cell records of `cells`: content from x0 to x1, flags (1 = when both do not fit the picture stays, not the text), y and colour of the lead
CELLS = {"lens": (X0 + 8, CX1 - 6, 0, LABEL_Y, GREY), "wb": (CX1 + 6, CX2 - 6, 1, ICON_Y, WHITE)}
# the third cell: the exposure compensation ruler. 19 ticks 4 px apart, centred between the cursor's bar and the page's edge
BAR_W = 3                                  # the cursor's red bar
EV_ID = 0x4001                             # Leica's setting; its list (0xe73e0) has the values 0 (-3) .. 18 (+3), 9 is zero
RULER_N, RULER_SHIFT, RULER_TICK_W = 19, 2, 2
RULER_W = ((RULER_N - 1) << RULER_SHIFT) + RULER_TICK_W
RULER_X = (CX2 + 2 + BAR_W + X1 - RULER_W) // 2
RULER_Y = ROW3 + 33                        # the ticks' feet
RULER_H = (4, 8, 12)                       # a third, a whole stop, zero
RULER_MARK = (4, 16, 1)                    # the red mark: width, height, how far below the feet it ends
# the figures above the ticks: (text, x of its first column). Their own dot figures, 3 x 5 points, a point one screen
# pixel, 2 from point to point, grey (2026-12-27, the user on the same figures in the menu font: "曝光的字体还需要打磨，
# 现在突兀"; of the styles shown the user chose this one, "我觉得 D不错"). A figure is 5 px wide and 9 tall, 8 from figure
# to figure; "-3" and "+3" are 13 wide
RULER_GLYPH = {"-": "000 000 111 000 000", "+": "000 010 111 010 000", "0": "111 101 101 101 111", "3": "111 001 111 001 111"}
RULER_PITCH, RULER_ADV = 2, 8
RULER_NUM_W = lambda t: RULER_ADV * len(t) - 3
RULER_NUM = [("-3", RULER_X), ("0", RULER_X + (RULER_N // 2 << RULER_SHIFT) + RULER_TICK_W // 2 - 3), ("+3", RULER_X + RULER_W - RULER_NUM_W("+3"))]
RULER_NUM_Y = ROW3 + 6                     # their top row; the last one is 8 below
assert all(c in RULER_GLYPH for t, _x in RULER_NUM for c in t) and all(0 < x - CX2 and x + RULER_NUM_W(t) - CX2 <= 255 for t, x in RULER_NUM)
assert CX2 + 2 + BAR_W + 3 <= RULER_X - 1 and RULER_X + RULER_W + 1 <= X1 - 3, "the ruler does not fit its cell"
# adjust state: function, band 1 (y0, y1, x0, x1) and band 2 that stay bright, the bar (x, y, height); x in steps of 2
ADJ = [(F_LOOK, (ROW2 + 1, LOOK_Y1, X0, LOOK_X1), (0, 0, 0, 0), (X0 + 2, ROW2 + 7, 18)),
       (F_ISO, (ROW2 + 1, LOOK_Y1, LOOK_X1, X1 + 2), (LOOK_Y1, ROW3, X0, X1 + 2), (X0 + 2, LOOK_Y1 + 2, 20)),
       (F_LENS, (ROW3 + 1, ROW4, X0, X1 + 2), (0, 0, 0, 0), (X0 + 2, ROW3 + 9, 20)),      # the whole row: the lens's full name
       (F_WB, (ROW3 + 1, ROW4, CX1, CX2), (0, 0, 0, 0), (CX1 + 2, ROW3 + 9, 20)),
       (F_EV, (ROW3 + 1, ROW4, CX2, X1 + 2), (0, 0, 0, 0), (CX2 + 2, ROW3 + 9, 20))]
W, H = 320, 240


def _adj_rec(fn, b1, b2, bar) -> bytes:
    for b in (b1, b2):
        assert b[2] % 2 == 0 and b[3] % 2 == 0 and b[3] <= W, b
    assert bar[0] % 2 == 0
    return bytes([fn, b1[0], b1[1], b1[2] // 2, b1[3] // 2, b2[0], b2[1], b2[2] // 2, b2[3] // 2, bar[0] // 2, bar[1], bar[2]])


# ================================================================ the code, in units that each go into one room
def u_adj(a):
    # ---- pn_draw, panel open (R0 = INFO page): the page, then all but the cell of the function in hand at half brightness
    a.label("adj")
    a.push(4, 3); a.link(0xC)
    a.call(INFO_DRAW)
    a.li("R0", 0); a.call(QK_ITEM)
    a.la("P5", "adj_tab"); a.li("R1", len(ADJ))
    a.label("ad_f")
    a.ldb("R2", "P5", 0); a.cmp("R2", "==", "R0"); a.if_cc("ad_go")
    a.add7("P5", 12); a.add7("R1", -1); a.cmp("R1", "==", 0); a.if_cc("ad_f", neg=True)
    a.jump_s("ad_out")
    a.label("ad_go")
    a.li32("P0", CANVAS); a.ld32("P0", "P0", 0); a.ld32("R6", "P0", 0xE8); a.ld32("R5", "P0", 0xEC)
    a.mov("R0", "R5"); a.shl("R5", 1); a.add("R5", "R5", "R0")              # bytes a row (3 a pixel)
    a.li("R7", 0)
    a.label("ad_row")
    a.call("adrow")
    a.add("R6", "R6", "R5"); a.add7("R7", 1); a.li16("R0", H); a.cmp("R7", "==", "R0"); a.if_cc("ad_row", neg=True)
    a.ldb("R0", "P5", 0); a.li("R1", F_LENS); a.cmp("R0", "==", "R1"); a.if_cc("ad_bar", neg=True)
    a.call("adlens")
    a.label("ad_bar")
    a.ldb("R0", "P5", 9); a.shl("R0", 1); a.ldb("R1", "P5", 10); a.li("R2", BAR_W); a.ldb("R3", "P5", 11); a.li32("R4", RED); a.call(FILLR)
    a.label("ad_out")
    a.li("R0", 0); a.unlink(); a.pop(4, 3); a.rts()


def u_adrow(a):
    # ---- one row: R7 = y, R6 = its first byte, P5 = record. Dim left of the bright stretch and right of it.
    a.label("adrow")
    a.link(0xC)
    a.li("R2", 0); a.li("R3", 0)
    for off, nxt in ((1, "ar_2"), (5, "ar_k")):
        a.ldb("R0", "P5", off); a.cmp("R7", "<", "R0"); a.if_cc(nxt)
        a.ldb("R0", "P5", off + 1); a.cmp("R7", "<", "R0"); a.if_cc(nxt, neg=True)
        a.ldb("R2", "P5", off + 2); a.ldb("R3", "P5", off + 3)
        if off == 1:
            a.jump_s("ar_k")
            a.label("ar_2")
    a.label("ar_k")
    a.li("R0", 6); a.mul("R2", "R0"); a.mul("R3", "R0"); a.mov("R4", "R3")   # bytes: x / 2 * 6
    a.mov("P0", "R6"); a.mov("R1", "R2"); a.call("dimrun")
    a.add("R0", "R6", "R4"); a.mov("P0", "R0"); a.li16("R1", 3 * W); a.sub("R1", "R1", "R4"); a.call("dimrun")
    a.unlink(); a.rts()


def u_dimrun(a):
    # ---- R1 bytes from P0: each to half. Words where the address allows.
    def one():
        a.ldb("R0", "P0", 0); a.lsr("R0", 1); a.stb("P0", 0, "R0"); a.add7("P0", 1); a.add7("R1", -1)
    a.label("dimrun")
    a.label("dr_a")
    a.cmp("R1", "<=", 0); a.if_cc("dr_x")
    a.mov("R0", "P0"); a.li("R2", 3); a.and_("R0", "R0", "R2"); a.cmp("R0", "==", 0); a.if_cc("dr_w0")
    one(); a.jump_s("dr_a")
    a.label("dr_w0")
    a.li32("R3", 0x7F7F7F7F); a.li("R2", 4)
    a.label("dr_w")
    a.cmp("R1", "<", "R2"); a.if_cc("dr_t")
    a.ld32("R0", "P0", 0); a.lsr("R0", 1); a.and_("R0", "R0", "R3"); a.st32("P0", 0, "R0"); a.add7("P0", 4); a.add7("R1", -4)
    a.jump_s("dr_w")
    a.label("dr_t")
    a.cmp("R1", "<=", 0); a.if_cc("dr_x")
    one(); a.jump_s("dr_t")
    a.label("dr_x")
    a.rts()


def u_cells(a):
    # ---- the end of info_ext (in the INFO draw's frame: text buffer FP-0x30..-1): the three cells of row 3
    a.label("cells")
    a.li("R0", F_LENS); a.mov("R1", "FP"); a.add7("R1", -0x30); a.call(IC_VAL); a.mov("R5", "R0")
    a.li("R6", 0)                              # no label: what it says is a lens
    a.la("P4", "c_lens"); a.call("cell")
    a.jump_l("cells2")


def u_cells2(a):
    a.label("cells2")
    # white balance: its own picture (as XLAB 17 drew it in row 2); in Kelvin the figure instead
    a.li16("R0", v17.WB_ID); a.call(IC_GETV); a.mov("R7", "R0")
    a.li("R6", 0); a.li("R5", 0)
    a.li("R0", v17.WB_KELVIN); a.cmp("R7", "==", "R0"); a.if_cc("cw_k")
    a.cmp("R7", "<=u", "R0"); a.if_cc("cw_c", neg=True)
    a.mov("R0", "R7"); a.shl("R0", 16); a.li32("R1", v17.ICON_STR); a.add("R0", "R0", "R1"); a.st32("FP", -0x30, "R0")
    a.mov("R6", "FP"); a.add7("R6", -0x30)
    a.jump_s("cw_c")
    a.label("cw_k")
    a.li("R0", F_WB); a.mov("R1", "FP"); a.add7("R1", -0x30); a.call(IC_VAL); a.mov("R5", "R0")
    a.label("cw_c")
    a.la("P4", "c_wb"); a.call("cell")
    a.call("ruler")                            # exposure compensation: a ruler, not a figure
    a.jump_l("rnum")                           # ... with its ends and zero named above the ticks; rnum ends the INFO draw


def u_ruler(a):
    """Exposure compensation as a ruler: 19 ticks from -3 to +3 (a third each: short and grey; whole stops taller and
    white; zero the tallest) and a red mark on the tick of the value in use. In the INFO draw's frame; R4..R7 are free."""
    a.label("ruler")
    a.link(0)
    a.li16("R0", EV_ID); a.call(IC_GETV); a.mov("R7", "R0")          # 0 (-3) .. 9 (0) .. 18 (+3)
    a.li("R6", 0); a.li("R5", 0)                                     # tick, tick mod 3
    a.label("ru_tick")
    a.mov("R0", "R6"); a.shl("R0", RULER_SHIFT); a.li16("R1", RULER_X); a.add("R0", "R0", "R1")
    a.li("R3", RULER_H[0]); a.li32("R4", GREY)
    a.cmp("R5", "==", 0); a.if_cc("ru_h", neg=True)
    a.li("R3", RULER_H[1]); a.li32("R4", WHITE)
    a.li("R1", RULER_N // 2); a.cmp("R6", "==", "R1"); a.if_cc("ru_h", neg=True)
    a.li("R3", RULER_H[2])
    a.label("ru_h")
    a.li16("R1", RULER_Y); a.sub("R1", "R1", "R3"); a.li("R2", RULER_TICK_W); a.call(FILLR)
    a.add7("R6", 1); a.add7("R5", 1)
    a.cmp("R5", "==", 3); a.if_cc("ru_n", neg=True)
    a.li("R5", 0)
    a.label("ru_n")
    a.li("R0", RULER_N - 1); a.cmp("R6", "<=u", "R0"); a.if_cc("ru_tick")
    a.cmp("R7", "<=u", "R0"); a.if_cc("ru_end", neg=True)            # a value the list does not have: no mark
    a.mov("R0", "R7"); a.shl("R0", RULER_SHIFT); a.li16("R1", RULER_X - (RULER_MARK[0] - RULER_TICK_W) // 2); a.add("R0", "R0", "R1")
    a.li16("R1", RULER_Y - RULER_MARK[1] + RULER_MARK[2]); a.li("R2", RULER_MARK[0]); a.li("R3", RULER_MARK[1]); a.li32("R4", RED); a.call(FILLR)
    a.label("ru_end")
    a.unlink(); a.rts()


def u_rnum(a):
    """The ruler's figures above the ticks: -3 at its left end, 0 over the middle, +3 at its right end, in the ruler's
    own dot figures. rn_tab: for each figure its x from the cell's left edge, then its five rows (three points from
    bit 7 down); a 0 for x ends it. Jumped to from cells2 as the last thing of the INFO draw, whose end is here."""
    a.label("rnum")
    a.la("P5", "rn_tab"); a.li32("R4", GREY)
    a.label("rn_g")
    a.mov("P4", "P5")                                                # the figure's x
    a.ldb("R0", "P5", 0); a.cmp("R0", "==", 0); a.if_cc("rn_end")
    a.add7("P5", 1); a.li16("R6", RULER_NUM_Y)                       # y of the row
    a.label("rn_row")
    a.ldb("R5", "P5", 0); a.add7("P5", 1)
    a.ldb("R7", "P4", 0); a.li16("R0", CX2); a.add("R7", "R7", "R0")  # x of the row's first point
    a.label("rn_px")
    a.cmp("R5", "==", 0); a.if_cc("rn_rend")                         # no point left in this row
    a.btst("R5", 7); a.if_cc("rn_skip", neg=True)
    a.mov("R0", "R7"); a.mov("R1", "R6"); a.li("R2", 1); a.li("R3", 1); a.call(FILLR)
    a.label("rn_skip")
    a.shl("R5", 1); a.zb("R5", "R5"); a.add7("R7", RULER_PITCH); a.jump_s("rn_px")
    a.label("rn_rend")
    a.add7("R6", RULER_PITCH); a.li16("R0", RULER_NUM_Y + 5 * RULER_PITCH); a.cmp("R6", "==", "R0"); a.if_cc("rn_row", neg=True)
    a.jump_s("rn_g")
    a.label("rn_end")
    a.li("R0", 0); a.unlink(); a.pop(4, 3); a.rts()                  # the INFO draw's own end


def u_rtab(a):
    a.label("rn_tab")
    a.data(b"".join(bytes([x + RULER_ADV * i - CX2] + [int(row, 2) << 5 for row in RULER_GLYPH[c].split()])
                    for t, x in RULER_NUM for i, c in enumerate(t)) + b"\0\0")       # the end, and one to make it even


def u_cell(a):
    # ---- one cell: P4 = record, R5 = text or 0, R6 = lead (label or picture) or 0. Lead and text stand together at
    #      the cell's right edge. Both do not fit: the one the record names stays; the text alone too wide: cfit.
    a.label("cell")
    a.link(0x70)                               # FP-0x14 text width, -0x18 lead width (+ gap), -0x58..-0x19 the text when it is cut
    a.li("R0", 0); a.st32("FP", -0x14, "R0"); a.st32("FP", -0x18, "R0")
    a.cmp("R5", "==", 0); a.if_cc("ce1")
    a.mov("R0", "R5"); a.li("R1", FONT1); a.call(TW); a.st32("FP", -0x14, "R0")
    a.label("ce1")
    a.cmp("R6", "==", 0); a.if_cc("ce2")
    a.mov("R0", "R6"); a.li("R1", FONT1); a.call(TW)
    a.cmp("R5", "==", 0); a.if_cc("ce1b")
    a.add7("R0", GAP)
    a.label("ce1b")
    a.st32("FP", -0x18, "R0")
    a.label("ce2")
    a.ldw("R0", "P4", 0); a.ldw("R1", "P4", 2); a.sub("R1", "R1", "R0")       # the room
    a.ld32("R2", "FP", -0x14); a.ld32("R3", "FP", -0x18); a.add("R0", "R3", "R2")
    a.cmp("R0", "<=", "R1"); a.if_cc("ce_d")
    a.ldw("R0", "P4", 4); a.btst("R0", 0); a.if_cc("ce_l")
    a.li("R6", 0)                              # the text alone
    a.cmp("R2", "<=", "R1"); a.if_cc("ce_d")
    a.jump_l("cfit")
    a.label("ce_l")                            # the lead alone
    a.li("R5", 0); a.st32("FP", -0x14, "R5"); a.add7("R3", -GAP); a.st32("FP", -0x18, "R3")
    a.label("ce_d")
    a.jump_l("cdraw")


def u_cdraw(a):
    # ---- ... drawn (in cell's frame)
    a.label("cdraw")
    a.cmp("R6", "==", 0); a.if_cc("cd_t")
    a.ldw("R1", "P4", 2); a.ld32("R0", "FP", -0x14); a.sub("R1", "R1", "R0"); a.ld32("R0", "FP", -0x18); a.sub("R1", "R1", "R0")
    a.mov("R0", "R6"); a.ldw("R2", "P4", 6); a.li("R3", FONT1); a.ld32("R4", "P4", 8); a.call(TEXT)
    a.label("cd_t")
    a.cmp("R5", "==", 0); a.if_cc("cd_x")
    a.ldw("R1", "P4", 2); a.ld32("R0", "FP", -0x14); a.sub("R1", "R1", "R0")
    a.mov("R0", "R5"); a.li16("R2", TEXT_Y); a.li("R3", FONT1); a.li32("R4", WHITE); a.call(TEXT)
    a.label("cd_x")
    a.unlink(); a.rts()


def u_cfit(a):
    # ---- the text is wider than the cell (in cell's frame): a copy, cut at its last space (no space: its last
    #      character) until it fits; then as any text
    a.label("cfit")
    a.mov("P0", "R5"); a.mov("R0", "FP"); a.add7("R0", -0x40); a.add7("R0", -0x18); a.mov("P1", "R0"); a.li("R1", CUT_MAX)
    a.label("cf_c")
    a.ldb("R0", "P0", 0); a.stb("P1", 0, "R0"); a.cmp("R0", "==", 0); a.if_cc("cf_m")
    a.add7("P0", 1); a.add7("P1", 1); a.add7("R1", -1); a.cmp("R1", "==", 0); a.if_cc("cf_c", neg=True)
    a.stb("P1", 0, "R1")
    a.label("cf_m")
    a.mov("R5", "FP"); a.add7("R5", -0x40); a.add7("R5", -0x18)
    a.mov("R0", "R5"); a.li("R1", FONT1); a.call(TW); a.st32("FP", -0x14, "R0")
    a.ldw("R1", "P4", 0); a.ldw("R2", "P4", 2); a.sub("R2", "R2", "R1"); a.cmp("R0", "<=", "R2"); a.if_cc("cf_d")
    a.jump_l("cfcut")
    a.label("cf_d")
    a.jump_l("cdraw")                          # R6 = 0: the text alone


def u_cfcut(a):
    a.label("cfcut")                           # R5 = the copy, not empty
    a.mov("P0", "R5"); a.li("R2", 0); a.li("R3", 32)
    a.label("cu_s")
    a.ldb("R0", "P0", 0); a.cmp("R0", "==", 0); a.if_cc("cu_e")
    a.cmp("R0", "==", "R3"); a.if_cc("cu_n", neg=True)
    a.mov("R2", "P0")
    a.label("cu_n")
    a.add7("P0", 1); a.jump_s("cu_s")
    a.label("cu_e")
    a.cmp("R2", "==", 0); a.if_cc("cu_c")
    a.mov("P0", "R2"); a.jump_s("cu_z")
    a.label("cu_c")                            # no space: one character less (UTF-8: its bytes 10xxxxxx, then the first)
    a.add7("P0", -1); a.ldb("R0", "P0", 0); a.lsr("R0", 6); a.cmp("R0", "==", 2); a.if_cc("cu_c")
    a.label("cu_z")
    a.li("R0", 0); a.stb("P0", 0, "R0")
    a.jump_l("cf_m")


def u_adlens(a):
    # ---- adjust state, the lens in hand: row 3 is the lens's full name (the other two cells make way)
    a.label("adlens")
    a.link(0x58)                               # FP-0x10..-1 a rectangle, -0x40..-0x11 text; SP+0..0x17 for the call
    a.li("R0", X0 + 1); a.li16("R1", ROW3 + 1); a.li16("R2", X1 - X0 - 1); a.li("R3", ROW4 - ROW3 - 1); a.li("R4", 0); a.call(FILLR)
    a.li("R0", F_LENS); a.mov("R1", "FP"); a.add7("R1", -0x40); a.call(IC_VAL); a.mov("R1", "R0")
    for off, v in ((-0x10, X0 + 6), (-0xC, ROW3 + 1), (-8, X1 - 2), (-4, ROW4)):
        a.li16("R0", v); a.st32("FP", off, "R0")
    a.li32("R0", WHITE); a.st32("SP", 0x10, "R0"); a.li("R0", FONT1); a.st32("SP", 0xC, "R0"); a.li("R0", 0xF); a.st32("SP", 0x14, "R0")
    a.mov("R2", "FP"); a.add7("R2", -0x10)
    a.li32("P2", CANVAS); a.ld32("R0", "P2", 0)
    a.call(DRAW_TEXT)
    a.unlink(); a.rts()


def u_tab(a):
    a.align(4)
    a.label("adj_tab")
    for rec in ADJ:
        a.data(_adj_rec(*rec))


def u_recs(a):
    a.align(4)
    for name in ("lens", "wb"):
        x0, x1, flags, y, colour = CELLS[name]
        a.label("c_" + name); a.data(struct.pack("<4HI", x0, x1, flags, y, colour))


def u_ikey(a):
    """the INFO page's keys that are not the cursor's (R0 = page, R1 = key): MENU answers MENU_ANSWER, SET and PLAY
    answer DIRECT, the rest is Leica's routine"""
    a.label("ikey")
    a.zb("R3", "R1")
    a.li16("R2", ord("m")); a.cmp("R3", "==", "R2"); a.if_cc("ik_m")
    for key in "sv":
        a.li16("R2", ord(key)); a.cmp("R3", "==", "R2"); a.if_cc("ik_y")
    a.jump_l(INFO_KEY)
    a.label("ik_m")
    a.li("R0", MENU_ANSWER); a.rts()
    a.label("ik_y")
    a.li16("R0", DIRECT); a.rts()


def u_rmenu(a):
    """uiroot_on_key before its key table (R5 = key, R6 = root, R7 = the page's answer): on DIRECT the root goes back
    to its main state first (the INFO page is put away); then the instruction replaced"""
    a.label("rmenu")
    a.li16("R0", DIRECT); a.cmp("R7", "==", "R0"); a.if_cc("rm_o", neg=True)
    a.mov("R0", "R6"); a.call(ROOT_MAIN)
    a.label("rm_o")
    a.li16("R0", -0x53); a.jump_l(ROOT_TABLE + 4)


ALIGNED = (u_tab, u_recs)                  # these start with align(4); rooms and units are even, so 2 at most is lost
UNITS = [u_cell, u_cdraw, u_cfit, u_cfcut, u_cells2, u_adj, u_adlens, u_dimrun, u_adrow, u_cells, u_tab, u_recs, u_ruler, u_rnum, u_rtab, u_ikey, u_rmenu]


def assemble():
    """-> labels, [(room start, room end, XAsm, [unit names])]. Units go into the rooms largest first, each into the
    tightest room that takes it, as long as the rest still fits."""
    rooms = sorted([(lo, lo + n) for lo, n, _name in ROOMS] + [PN_ROOM], key=lambda r: r[0] - r[1])
    sizes = {}
    for u in UNITS:                                                   # a unit's size does not depend on where it is,
        a = mt.XAsm(0x80000); u(a); n = len(a.assemble())             # but for the units that start on a multiple of 4
        assert n % 2 == 0, f"{u.__name__}: {n} bytes; code after it would stand on an odd address"
        sizes[u] = n + (2 if u in ALIGNED else 0)
    left = {r: r[1] - r[0] for r in rooms}
    where: dict = {r: [] for r in rooms}
    order = sorted(UNITS, key=lambda u: -sizes[u])

    def place(i):
        """unit i and all after it; the tightest room that takes it first, the next one when the rest does not fit"""
        if i == len(order):
            return True
        u = order[i]
        for r in sorted((r for r in rooms if left[r] >= sizes[u]), key=lambda r: left[r]):
            where[r].append(u); left[r] -= sizes[u]
            if place(i + 1):
                return True
            where[r].pop(); left[r] += sizes[u]
        return False
    assert place(0), f"the units do not fit the rooms: {sorted(sizes.values())} into {sorted(left.values())}"
    keep = dict(mt.XAsm.G)
    try:
        for _pass in range(3):
            regs = []
            for (lo, hi), us in where.items():
                if not us:
                    continue
                a = mt.XAsm(lo)
                for u in us:
                    u(a)
                a.assemble()
                assert lo + len(a.code) <= hi, f"room {lo:#x}: {len(a.code)} bytes, room {hi - lo}"
                mt.XAsm.G.update(a.labels)
                regs.append((lo, hi, a, [u.__name__[2:] for u in us]))
        labels = dict(mt.XAsm.G)
    finally:
        mt.XAsm.G.clear(); mt.XAsm.G.update(keep)
    return labels, regs


def _sha(b: bytes) -> str:
    import hashlib
    return hashlib.sha256(b).hexdigest()[:16]


def check_base(img: bytes) -> int:
    """Everything this relies on, in an image with XLAB 17 (INFO_CELLS) applied. -> the end of info_ext"""
    import m9_rooms as R

    def at(addr, hexs, what):
        assert img[addr - B:addr - B + len(hexs) // 2].hex() == hexs, f"{what}: {addr:#x} holds {img[addr - B:addr - B + len(hexs) // 2].hex()}"

    assert v17.INFO_CELLS and not mt.PANEL_ROW, "m9_v22_cells needs m9_v17.INFO_CELLS and m9_menu_tabs.panel_row(False)"
    at(Q_KEYS, "08e1688d" "48e10900", "q_keys"); at(Q_KEYS + 0x1A, mt._far(Q_KEYS + 0x1A, ROOT_X).hex(), "q_keys: JUMP.L Leica's routine")
    at(IKEY_X - 0x12, "22e1ff00" "9154" "23e17800" "1a08" "0318", "INFO key slot: is it DELETE"); at(IKEY_X, "08e12433", "INFO key slot: DELETE")
    at(PN_KEY_X - 4, mt._far(PN_KEY_X - 4, 0xCADAC).hex() + "03e17800" "43e10000" "1a08" "0318" + mt._far(PN_KEY_X + 12, INFO_KEY).hex(),
       "pn_key: panel open -> pn_ka; DELETE?; JUMP.L the INFO page's keys")
    at(PN_KEY_END - 4, "0060" "1000", "pn_key: its end")
    at(PN_START, "00e80700", "pn_timer2"); at(IC_INV, IC_INV_HEAD, "ic_inv")
    for addr, old, _new in KEYS:
        at(addr, "21e1%02x00" % old, "pn_k2: R1 = key")
    at(STEP_MASK, "22e1155a", "pn_step: R2 = 0x5a15")
    # the two stubs v1.4 wrote over: every table word that leads to them is known, and the twins are whole
    words = lambda t: tuple(a for a in range(0xE8000, B + len(img) - 3, 4) if struct.unpack_from("<I", img, a - B)[0] == t)
    assert words(REPEAT_OLD) == REPEAT_WORDS and words(RET0_OLD) == (RET0_WORD,), "the tables that point at the two overwritten stubs changed"
    at(REPEAT_NEW, STUB_M12.hex(), "the twin of the key-repeat default"); at(RET0_NEW, STUB_0.hex(), "the twin of the return-0 stub")
    at(REPEAT_OLD, "0000" "00e8" + b"Self-timer".hex(), "v1.4's text over the key-repeat default")
    at(RET0_OLD, "0000" "00e8" "7805" "00e80500", "v1.4's routine over the return-0 stub")
    import m9_rooms as R2
    for t in (REPEAT_OLD, REPEAT_OLD + 2, RET0_OLD, RET0_OLD + 2):
        assert t not in R2.far_targets(img) and t not in R2.imm_values(img), f"{t:#x} is also reached by a call or an address pair"
    at(PN_KA_OTHER - 10, "03e16900" "43e10000" "1a08" "f013" "38e4ffff" "00e3e447" "38e4ffff" "39e4feff" "01e80000" + mt._far(PN_KA_OTHER + 22, INFO_KEY).hex(),
       "pn_ka: INFO? else swallow; close the panel (0xd3dec) and JUMP.L the INFO page's keys")
    at(0xD3DEC, "00e80400" "38e6ffff" "0060" "08e12433" "48e10c00" "00e60000", "pn_close: PN_FLAG = 0")
    # the root: Leica's, untouched by upstream
    at(ROOT_TABLE, "20e1adff" "0550" "4043" "2961" "080a" "c217" "0032" "4ae10e00" "0ae1c08a" "825e" "5291" "5200",
       "uiroot_on_key: the key table (R5 = key)")
    for key, entry in ROOT_KEYS.items():
        assert struct.unpack_from("<I", img, 0xE8AC0 + 4 * (ord(key) - 0x53) - B)[0] == entry, f"the root's key table: {key!r}"
    at(ROOT_MAIN, "c504" "2832" "00e80300" "0960" + mt._far(ROOT_MAIN + 10, 0x48244, call=True).hex() + "4ae10300" "0ae10d27" "955a" "0060" "109b", "uiroot: back to the main state")
    at(ROOT_MENU_OPEN, "c504" "2832" "4ae10300" "0ae10d27" "00e80300" "955a" "1099" "000c" "3010" "0000" "0000" "69ad" "790e" "1214" "4ae10e00" "0ae1fc89" "8a5e" "5291" "5200",
       "uiroot: MENU opens the menu, by mode")
    assert struct.unpack_from("<I", img, 0xE89FC + 4 * 6 - B)[0] == ROOT_MENU_INFO, "MENU opens the menu: the case for mode 6"
    at(ROOT_MENU_INFO, "20e1700a" "4d30" "0150" + mt._far(ROOT_MENU_INFO + 8, 0x56138, call=True).hex() + "6a91" "4530" "21e1f822" "4850" "d2ae" "6200" "0860" "68b1",
       "MENU from the INFO page: hide the INFO widget, show the menu, mode 1")
    at(0x4832E, "4530" "6200" "3060" "68b1", "uiroot_key_info: the INFO page is mode 6")
    at(ROOT_KEYS["m"], "0e32" "4ae10300" "0ae10827" "915a" "1091" "0048" "7f16" "bf0c" "2118" "3f0c" "7b16" "0630" + mt._far(ROOT_KEYS["m"] + 28, 0x483EC, call=True).hex(),
       "uiroot_on_key: MENU")
    at(ROOT_KEYS["s"], "0632" "4ae10300" "0ae10827" "905a" "1091" "0848" "9f16" "870c" "9d16" "0630" + mt._far(ROOT_KEYS["s"] + 24, 0x48BA0, call=True).hex(), "uiroot_on_key: SET")
    at(ROOT_KEYS["v"], "0e32" "4ae10300" "0ae10827" "915a" "1091" "2048" "f916" "870c" "f716" "0630" + mt._far(ROOT_KEYS["v"] + 24, 0x486D0, call=True).hex(), "uiroot_on_key: PLAY")
    at(PK_DEF, PK_DEF_OLD, "pk_bld: no function chosen -> the default three")
    at(PK_DEF + 16, "0ae14033", "pk_bld: what follows")
    assert img[ORDER - B:ORDER - B + 12] == ORDER_OLD, "the grid's order changed"
    assert struct.unpack_from("<2I", img, CFG - B) == (CFG_OLD, 3) and img[RING - B:RING - B + 10] == RING_OLD, "the panel's defaults changed"
    at(PN_HOOK, "6005" "00e80300", "pn_draw, panel open: push, LINK")
    at(PD_CALL, "fce3792b", "pn_draw: CALL pd_draw (0x4782c)")
    at(PN_END - 8, "01e80000" "2005" "1000", "pn_draw: UNLINK, pop, RTS")
    at(INFO_DRAW, "e305", "XLAB's INFO draw")
    at(IC_VAL, "ed05" "00e80500", "ic_val"); at(IC_GETV, IC_GETV_HEAD, "ic_getv"); at(QK_ITEM, "02e2fde2", "qk_item: JUMP.L 0x89fb8")
    # the rooms: nothing but the panel's own draw refers into them (far jumps and calls, address words, .L/.H pairs)
    cut = bytearray(img); cut[PD_CALL - B:PD_CALL - B + 4] = bytes(4)
    cut = bytes(cut)
    far, words, imms = R.far_targets(cut), R.word_values(cut), R.imm_values(cut)
    spans = [(lo, lo + n) for lo, n, _ in ROOMS + DEAD] + [(PN_HOOK, PN_END)]

    def inside(pc):
        return any(lo <= pc < hi for lo, hi in spans)
    for lo, n, name in ROOMS + DEAD:
        for src in (far, words, imms):
            for t, pcs in src.items():
                if lo <= t < lo + n:
                    bad = [pc for pc in pcs if not inside(pc)]
                    assert not bad, f"room {name} ({lo:#x}): {t:#x} is referred to from {[hex(p) for p in bad]}"
    end = v17.LAST_LABELS.get("ie_end")
    assert end, "m9_v22_cells: apply m9_v17 first (in the same run)"
    at(end, "0060" "01e80000" "a305" "1000", "the end of info_ext")
    return end


def patches(img: bytes) -> list[dict]:
    """[{addr, old, new, what}] against an image with everything of XLAB 22 before this stage."""
    end = check_base(img)
    labels, regs = assemble()
    out = []

    def put(addr, new, what):
        out.append({"addr": addr, "old": img[addr - B:addr - B + len(new)], "new": bytes(new), "what": what})

    def site(addr, fn, n, what):
        s = mt.XAsm(addr); fn(s); b = s.assemble()
        assert len(b) == n, (what, len(b), n)
        put(addr, b, what)
        return s

    for addr, old, new in KEYS:
        put(addr + 2, bytes([new]), f"pn_k2: key {chr(old)!r} -> {chr(new)!r} (up / down move, left / right change)")
    put(STEP_MASK + 2, b"\0\0", "pn_step: no function turns left / right round")
    for a in REPEAT_WORDS:
        put(a, struct.pack("<I", REPEAT_NEW), f"table word {a:#x}: the key-repeat default {REPEAT_OLD:#x} (overwritten by Pro Max v1.4) -> its twin {REPEAT_NEW:#x}")
    put(RET0_WORD, struct.pack("<I", RET0_NEW), f"table word {RET0_WORD:#x}: the return-0 stub {RET0_OLD:#x} (overwritten by Pro Max v1.4) -> its twin {RET0_NEW:#x}")
    put(PN_KA_OTHER, b"\0\0", "pn_ka: with the cursor on, MENU, SET, PLAY and ISO close it and act as on the INFO page at rest (were swallowed)")
    def open_keys(s):                          # pn_key, panel closed: R0 = page, R2 = key, P0 = PN_FLAG
        for key in "ud":
            s.li16("R3", ord(key)); s.cmp("R2", "==", "R3"); s.if_cc("open")
        s.jump_l(labels["ikey"])
        s.label("open")
        s.li("R3", 1); s.st32("P0", 0, "R3"); s.st32("P0", 8, "R3"); s.li("R3", 0); s.st32("P0", 4, "R3")
        s.link(0x10); s.st32("FP", -4, "R0"); s.call(PN_START); s.ld32("R0", "FP", -4); s.call(IC_INV)
        s.li("R0", 0); s.unlink(); s.rts()
        while s.assemble() and len(s.code) < PN_KEY_END - PN_KEY_X:
            s.nop()
    sites = [
        site(Q_KEYS, lambda s: s.jump_l(ROOT_X), 4, "DELETE on the dark screen: Leica's routine at once (no panel)"),
        site(IKEY_X, lambda s: s.jump_l(INFO_KEY), 4, "DELETE on the INFO page: Leica's routine, which swallows it (panel open or not)"),
        site(PN_KEY_X, open_keys, PN_KEY_END - PN_KEY_X, "pn_key, panel closed: up / down open it and start the two seconds; other keys as before"),
        site(PK_DEF, lambda s: (s.lsr("R2", 12), s.shl("R2", 12), s.li("R3", 0x1F), s.or_("R2", "R2", "R3"), [s.nop() for _ in range(4)]), 16,
             "pk_bld: the first five grid positions, always"),
        site(PN_KA_OTHER + 22, lambda s: s.jump_l(labels["ikey"]), 4, "pn_ka, the cursor put away: on to ikey (was Leica's INFO key routine)"),
        site(ROOT_TABLE, lambda s: s.jump_l(labels["rmenu"]), 4, "uiroot_on_key, before its key table: on to rmenu (SET and PLAY from the INFO page: back to the main state first, then as on the dark screen)"),
        site(PN_HOOK, lambda s: s.jump_l(labels["adj"]), 4, "pn_draw, panel open -> adj (the INFO page, dimmed around the cell in hand)"),
        site(end, lambda s: (s.jump_l(labels["cells"]), s.nop()), 6, "the end of info_ext -> cells"),
    ]
    put(ORDER, ORDER_NEW, "the grid's order: film look, ISO, lens, white balance, exposure compensation first")
    put(CFG, struct.pack("<2I", CFG_NEW, 5), "defaults: grid positions 0..4, five functions")
    put(RING, RING_NEW, "default ring: the five cells")
    import m9_info_iso
    n = sum(m9_info_iso.verify(s) for s in sites)
    for lo, hi, a, names in regs:
        put(lo, a.code, f"code at {lo:#x} ({len(a.code)} of {hi - lo} bytes): " + ", ".join(names))
        n += mt._verify_code(a, a.listing)
    out[-1]["verified"] = n
    return out


def apply(img: bytes) -> bytes:
    out = bytearray(img)
    for p in patches(img):
        o = p["addr"] - B
        assert out[o:o + len(p["old"])] == p["old"]
        out[o:o + len(p["new"])] = p["new"]
    return bytes(out)
