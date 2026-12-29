#!/usr/bin/env python3
"""XLAB 20, on XLAB 19's main program (BF547): the film page explains what the cursor is on, and black and
white is a row of its own.

The owner (2026-12-23): every film simulation needs an introduction a beginner understands; the line "JPG only,
DNG unchanged" stands out too much; black and white and sepia should be an item of their own, not two more
levels of the saturation. Decided by the owner: the lower half of the film page describes the item, with an
emblem in the look of the film's own packaging, the maker's name replaced by a made-up one ("Kodok"), all emblems
to one specification.

What changes
  * Film page: four rows, Film look, Black & White, Grain effect, Date print (a new table of four entries; the
    page's record in m9_menu_tabs' table points at it). Under the rows, in place of the hint line, `desc` draws:
    a rule, the emblem (88 x 52 at 10, 182), the item's name, a small "JPG" tag, two lines of text.
    What is described: the row under the cursor with its current value (DESC: id, value or any).
    The two lines of a film look, of black and white and of sepia: what it is and the light it suits, then what the
    picture looks like (the owner, 2026-12-23: one descriptive sentence each).
  * Black & White is a setting that exists only in the menu (id BW_ID): its value is read from the saturation
    (0 off, 1 black and white, 2 vintage = "sepia") and written back to it. Both chains start with a JUMP.L
    (0x42530 values, 0x42854 dispatch); bw_get and bw_set become their first links. Off while a colour level
    is set changes nothing; off from black and white goes to Standard (the level before is not kept).
  * Saturation: its list ends after High (the list's sixth record becomes the end record). The row of the
    snapshot profile (another list, 0xe6074) stays as it is.
  * Emblems: a face and a band drawn as rectangles, then up to four pieces, each one character of FONT1 drawn
    in one colour (m9_v20_font puts the characters into the font: brand, stock name, bar code).
  * Film look: six options, Off, 5207, 5219, 800T, Pro 400H, X-TRA 400 (two Kodak Vision3 and two Fujifilm stocks;
    their colour data are written by m9_v20_looks into the places of Pro Max's look values 5, 4, 1, 3). Pro Max reads the stored values 1, 3
    and 4 back as 5207 / 800T (three conditional moves in its sp_put2): those become NOPs. A new option list; the
    INFO page's code and Pro Max's INFO card table point to it. The small picture's matrices (lk_mats10) follow the
    new colour data. A popup of six options covers the right part of the description: while it is open, the
    description is the emblem and the name only, left of the popup (x < SIDE_W).

Rooms (m9_rooms.py: routines of Leica's own program that nothing refers to; check() looks again, at every byte):
  C1 0x6e958..0x6ec34, C2 0xa5d6c..0xa5e7c code;  0xa88c8..0xa8b1c, 0xa45f4..0xa475c, 0xa7894..0xa79a0,
  0xa87b4..0xa8884 tables and texts (DATA_ROOMS; nothing is executed there).

    python3 scripts/m9_v20.py IMAGE_OF_XLAB_19     # prints the patches
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import m9_menu_tabs as mt  # noqa: E402
import m9_rooms  # noqa: E402
import m9_v17 as v17  # noqa: E402
import m9_v20_looks as lk  # noqa: E402

B = 0x20000
C1, C2 = (0x6E958, 0x6EC34), (0xA5D6C, 0xA5E7C)
DATA_ROOMS = [(0xA88C8, 0xA8B1C), (0xA45F4, 0xA475C), (0xA7894, 0xA79A0), (0xA87B4, 0xA8884)]
# Pro Max v1.4 took the second of these and 104 bytes in the middle of the first for its own code (0xa89b0, 0xa4600,
# 0xa46ac). On it: what is left of the first, 0x9f344..0x9f4c8 (stock code nothing refers to; check() looks) and the
# part of m9_menu_tabs' room N1 that it leaves for this.
DATA_ROOMS14 = [(0xA88C8, 0xA89B0), (0x9F344, 0x9F4C8), (0xA7894, 0xA79A0), (0xA87B4, 0xA8884), (0xA8A1C, 0xA8B1C),
                (mt.N1_CODE_END, mt.STATE14)]


def data_rooms() -> list:
    return DATA_ROOMS14 if mt.V14 else DATA_ROOMS
SATV_ID = 0x10FD                                         # the saturation row of the menu (see bw_get)
SATV_ID14 = 0x10FB                                       # on Pro Max v1.4, where 0x10fd is its "C mode": the id of the row
#                                                          "Film simulation", which m9_menu_tabs takes out of the menu (as
#                                                          BW_ID is the one of "Image quality"); check() looks for both


def satv_id() -> int:
    return SATV_ID14 if mt.V14 else SATV_ID
W_POPUP, W_OPTS, W_N, W_SEL = 0x50, 0x98, 0x9C, 0xA0     # a row's widget: its popup, option list, options, option under the cursor
ROW_Y, ROW_H = 32, 34
SAT_ID, BW_ID, LOOK_ID, GRAIN_ID, DATE_ID = 0x100D, 0x10FC, 0x10F8, 0x10F9, 0x10FA
SAT_TAB, SAT_KEEP = 0xE5E88, 5                           # the saturation list; its first five records stay
S_OFF, S_BW, S_VINT, S_LOOK, S_GRAIN, S_DATE = 0xF45CC, 0xF362C, 0xF363C, 0xC0AA2, 0xC0AEA, 0xC0AB7
S_5207, S_800T = 0x6D3A4, 0xC0AE5
LOOK_TAB = v17.LOOK_TAB                                  # Pro Max's option list of the film look: Off, 5207, 800T
INFO_CARD = 0xD24FC                                      # Pro Max's INFO card table: the film look's option list
SP_PUT = 0x47660                                         # Pro Max's sp_put2: stored look 4 -> 2, 3 -> 5, 1 -> 5
SP_OLD = "08e16c0a" "48e10c00" "3860" "4154" "2060" "0108" "1060" "0807" "1860" "0108" "2860" "0807" "0860" "0108" "2860" "0807" "03e2"
SP_MOVES = (0x47672, 0x4767A, 0x47682)                   # its three IF CC R1 = R0
# the film look's options in menu order: name (an address, or a string of this patch), value
N_MONO = "Monochrome"                                    # the black and white row's name with mt.ORDER23
N_400H, N_XTRA = "Pro 400H", "X-TRA 400"
LOOK_OPTS = [(S_OFF, 0), (S_5207, 5), ("5219", 4), (S_800T, 2), (N_400H, 1), (N_XTRA, 3)]
import m9_v20_edition as _ed  # noqa: E402
if _ed.ED:                                               # an edition (m9_v20_edition.py): its four looks, 800T where "menu" has 4
    LOOK_OPTS = [(S_OFF, 0)] + [(S_800T, 2) if i == 4 else (_ed.ED["looks"][i]["label"], _ed.VALUES[i]) for i in _ed.ED["menu"]]
SIDE_W = 160                                             # a popup starts at x = 160
POP_END = 235                                            # the film look's popup (six options from the first row) ends above this line
TR, TEXT, TW, FILLR = 0xCF3E0, v17.TEXT, v17.TW, v17.FILLR
GET_HEAD, DISP_HEAD = v17.GET_HEAD, v17.DISP_HEAD
HINT, HINT_END = 0x60D58, 0x60D7C                        # list draw: the hint of the film page
L_N, L_SEL, L_ENT = 0x2328, 0x232C, 0x2260               # the list: rows, selected row, entry pointers
FONT1 = 3
ANY = 0xFF


def col(r, g, b):
    return b << 24 | g << 16 | r << 8


WHITE, SUB, DIM, BLACK = v17.WHITE, v17.SUB, v17.DIM, 0
RULE = col(0x34, 0x34, 0x34)
AREA_Y, AREA_H, RULE_Y = 174, 66, 176
EX, EY, EW, EH, BAND_Y, BAND_H = 10, 182, 88, 52, 5, 11  # the emblem and its band
TX, TX_E = 10, 108                                       # text starts here without / with an emblem
Y_TITLE, Y_L1, Y_L2 = 180, 199, 218
TAG_GAP, TAG_PAD, TAG_Y, TAG_H = 8, 4, 181, 17

YELLOW, KRED, INK = col(250, 182, 23), col(226, 24, 28), col(18, 18, 18)
BOXRED, PAPER, CREAM, BROWN, DBROWN = col(206, 28, 34), col(236, 236, 236), col(228, 208, 172), col(92, 58, 30), col(72, 44, 20)
GREY3, AMBER = col(52, 52, 52), col(255, 150, 20)
HPGREEN, HPGREEN2 = col(60, 200, 110), col(0, 132, 62)        # on the black band, on the white face
FGREEN, FPURPLE, FLIME, FBLUE = col(0, 146, 70), col(104, 52, 150), col(214, 238, 120), col(24, 70, 190)

# name -> face, band, [(piece, where, colour)]; a piece is a key of l10n/v20_pieces.json
# where: "b1" band, from the left; "b2" band, behind b1; "name" centred under the band; "s" bottom left; "bar" bottom right
EMBLEMS = {
    "5207": (YELLOW, INK, [("kodok", "b1", KRED), ("cine", "b2", WHITE), ("n5207", "name", INK), ("s250d", "s", INK), ("bar", "bar", INK)]),
    # the two Fujifilm stocks, after their boxes: Pro 400H green over purple with white lettering, Superia X-TRA 400 green
    # with a white brand band and the blue 400; the maker's name is made up, as Kodok is
    "400H": (FPURPLE, FGREEN, [("fujifolm", "b1", WHITE), ("pro", "b2", FLIME), ("n400h", "name", WHITE), ("s400", "s", WHITE), ("bar", "bar", WHITE)]),
    "XTRA": (FGREEN, PAPER, [("fujifolm", "b1", INK), ("s400", "b2", FBLUE), ("nxtra", "name", WHITE), ("siso", "s", FLIME), ("bar", "bar", WHITE)]),
    "5219": (YELLOW, INK, [("kodok", "b1", KRED), ("cine", "b2", WHITE), ("n5219", "name", INK), ("s500t", "s", INK), ("bar", "bar", INK)]),
    "800T": (BOXRED, INK, [("cinestell", "b1", WHITE), ("n800t", "name", WHITE), ("stung", "s", WHITE), ("bar", "bar", WHITE)]),
    # black and white: after the box of Ilford HP5 Plus (the owner, 2026-12-23), white with black lettering and the
    # stock's green; the maker's name is made up, as Kodok is
    "bw": (PAPER, INK, [("ilfort", "b1", WHITE), ("plus", "b2", HPGREEN), ("nhp5", "name", INK), ("s400", "s", HPGREEN2), ("bar", "bar", INK)]),
    "sepia": (CREAM, BROWN, [("xlab", "b1", CREAM), ("film", "b2", WHITE), ("nsepia", "name", DBROWN), ("swarm", "s", DBROWN), ("bar", "bar", DBROWN)]),
    "grain": (BLACK, GREY3, [("xlab", "b1", KRED), ("film", "b2", WHITE), ("ngrain", "name", WHITE), ("siso", "s", SUB), ("dots", "bar", SUB)]),
    "date": (BLACK, GREY3, [("xlab", "b1", KRED), ("film", "b2", WHITE), ("ndate", "name", AMBER), ("sday", "s", SUB), ("bar", "bar", SUB)]),
}
if _ed.ED:                                               # an edition: its emblems in place of the four looks' (colours: a name above, or [r, g, b])
    _c = lambda c: globals()[c] if isinstance(c, str) else col(*c)
    EMBLEMS = {**{k: (_c(e["face"]), _c(e["band"]), [(p, w, _c(c)) for p, w, c in e["pieces"]]) for k, e in _ed.ED["emblems"].items()},
               **{k: e for k, e in EMBLEMS.items() if k not in ("5207", "400H", "XTRA", "5219")}}
PAD, WORD_GAP, NAME_Y, NAME_H, FOOT_Y = 6, 4, 18, 20, 41


def place(pieces: list, chars: dict) -> list:
    """[(piece, dx, dy, colour)] inside the emblem; chars: piece -> (character, width[, height])"""
    out, x = [], PAD
    for piece, where, colour in pieces:
        w = chars[piece][1]
        h = chars[piece][2] if len(chars[piece]) > 2 else 7
        if where in ("b1", "b2"):
            out.append((piece, x, BAND_Y + (BAND_H - 7) // 2, colour)); x += w + WORD_GAP
        elif where == "name":
            out.append((piece, (EW - w) // 2, NAME_Y + (NAME_H - h) // 2, colour))
        elif where == "s":
            out.append((piece, PAD, FOOT_Y, colour))
        else:
            out.append((piece, EW - PAD - w, FOOT_Y, colour))
    return out


# id, value (ANY: every other value), emblem, title (address of a string the program already has, or a string of this patch)
# Row n of this list has the lines 2n and 2n + 1 of every language in l10n/v20_desc.json.
DESC = [
    (LOOK_ID, 1, "400H", N_400H),
    (LOOK_ID, 5, "5207", S_5207),
    (LOOK_ID, 3, "XTRA", N_XTRA),
    (LOOK_ID, 4, "5219", "5219"),
    (LOOK_ID, 2, "800T", S_800T),
    (LOOK_ID, ANY, None, S_LOOK),
    (BW_ID, 1, "bw", S_BW),
    (BW_ID, 2, "sepia", S_VINT),
    (BW_ID, ANY, None, S_BW),
    (GRAIN_ID, ANY, "grain", S_GRAIN),
    (DATE_ID, ANY, "date", S_DATE),
]
if _ed.ED:                                               # an edition: rows 0..3 are its looks, in the order of its "looks"
    DESC[:4] = [(LOOK_ID, v, l["emblem"], l["label"]) for l, v in zip(_ed.ED["looks"], _ed.VALUES)]
WIDE = [n for n, d in enumerate(DESC) if d[2] is None]   # rows without an emblem: their lines may be LINE_WIDE px
LINE_PX, LINE_WIDE = 204, 300
TAG = "JPG"
# The description texts are not in the word list (GUI/TRANS): fonts and word list are copied to one buffer at boot and
# only 800 bytes of it are left before the memory of the grain effect (see m9_gate.gui_ram). They lie in unused bytes
# of FONT1, which the camera copies to FONT_RAM: a block  MAGIC, u16 offset[language][line], strings (m9_v20_font).
LANG_ID, LANGS = 0x101F, ["en", "de", "fr", "it", "es", "jp", "zh", "zh_s", "ru"]   # the Language setting's values
NS = 2 * len(DESC)
MAGIC = 0x30324C58                                       # "XL20"; the texts are drawn only if the block is where it should be
FONT_RAM = 0x141C700                                     # where FONT1 lies after boot


def check(img: bytes) -> dict:
    """What the patch relies on in XLAB 19's main program."""
    at = v17._at
    at(img, GET_HEAD, "04e2", "head of the value chain")
    at(img, DISP_HEAD, "04e2", "head of the dispatch chain")
    old_get, old_disp = v17._target(img, GET_HEAD), v17._target(img, DISP_HEAD)
    assert img[old_disp - B:old_disp - B + 4] == bytes.fromhex("23e10240"), "the dispatch chain does not start with XLAB 17's wb_disp"
    at(img, HINT - 4, struct.pack("<H", 0x0C06 | mt.FILM_PAGE << 3).hex() + "1310", "list draw: the film page's test")
    at(img, HINT, "00e1cd0a" "40e10c00", "list draw: the hint's text")
    at(img, HINT_END, "01e80000", "list draw: UNLINK behind the hint")
    assert v17._target(img, HINT + 8) == TR and v17._target(img, HINT + 0x20) == TEXT
    sat = v17._opts(img, SAT_TAB, 7)
    assert [e[1] for e in sat[:7]] == list(range(7)) and sat[7][0] == 0 and sat[5][0] == S_BW and sat[6][0] == S_VINT, "the saturation list"
    assert [mt._cstr(img, a) for a in (S_OFF, S_BW, S_VINT, S_LOOK, S_GRAIN, S_DATE, S_5207, S_800T)] == \
        ["Off", "Black & White", "Vintage B & W", "Film look", "Grain effect", "Date print", "5207", "800T"]
    film = [struct.unpack_from("<8I", img, mt.FILM - B + i * 32) for i in range(4)]
    assert [f[1] for f in film[:3]] == [LOOK_ID, GRAIN_ID, DATE_ID] and film[3][:3] == (0, 0, 1), "Pro Max's film table"
    rec = struct.pack("<3I", mt.FILM, mt.FILM, mt.FILM + 3 * 32)
    o = img.find(rec)
    assert o >= 0 and img.find(rec, o + 1) < 0, "the film page's record in the page table was not found once"
    # nothing knows the new id
    for o2 in range(0, len(img) - 3, 2):
        w0, w1 = struct.unpack_from("<HH", img, o2)
        assert not (w0 & 0xFF00 == 0xE100 and w1 in (BW_ID, satv_id()) and not w0 & 0x40), f"{B + o2:#x}: a constant {w1:#x}"
    # the rooms: nothing refers to them
    rooms = [C1, C2] + data_rooms()
    for lo, hi in rooms:
        # (on v1.4 the first data room is in two parts, and the stock code in one calls into the other)
        own = rooms + ([(mt.N1, mt.N1_END)] if mt.V14 else [])      # ... and the last one is a part of m9_menu_tabs' N1
        refs = [r for r in m9_rooms.room_refs(img, lo, hi) if not any(a <= r[0] < b for a, b in own)]
        assert not refs, f"room {lo:#x}..{hi:#x} is referred to: {[(hex(a), hex(t), k) for a, t, k in refs[:4]]}"
    lang = [struct.unpack_from("<8I", img, mt.MAIN - B + n * 32) for n in range(mt.MAIN_N)]
    lang = [e for e in lang if mt._cstr(img, e[0]) == "Language"]
    assert len(lang) == 1 and lang[0][1] == LANG_ID, "the Language setting"
    names = [mt._cstr(img, o[0]) for o in v17._opts(img, lang[0][5], len(LANGS))][:len(LANGS)]
    assert names == ["English", "German", "French", "Italian", "Spanish", "Japanese", "Trad. Chinese", "Simpl. Chinese", "Russian"], names
    tab_key = struct.unpack_from("<I", img, mt.KEY_SLOT - B)[0]
    assert tab_key != mt.OLD_KEY, "the MENU list's key slot does not hold XLAB 16's tab_key"
    # the film look: Pro Max's list of three, who points to it, and the routine that reads removed looks back as others
    look = v17._opts(img, LOOK_TAB, 3)
    assert [(mt._cstr(img, e[0]), e[1]) for e in look[:3]] == [("Off", 0), ("5207", 5), ("800T", 2)] and look[3][0] == 0, "the film look list"
    assert film[0][5] == LOOK_TAB
    words = [B + i for i in range(0, len(img) - 3, 2) if struct.unpack_from("<I", img, i)[0] == LOOK_TAB]
    assert words == [mt.FILM + 0x14, INFO_CARD], f"pointers to the film look list: {[hex(w) for w in words]}"
    lo, hi = struct.pack("<H", LOOK_TAB & 0xFFFF), struct.pack("<H", LOOK_TAB >> 16)
    li = [B + i for i in range(0, len(img) - 7, 2)
          if img[i + 1] == 0xE1 and img[i] & 0xC0 == 0 and img[i + 2:i + 4] == lo and img[i + 5] == 0xE1 and img[i + 4] & 0xC0 == 0x40 and img[i + 6:i + 8] == hi]
    assert len(li) == 1 and img[li[0] - B] == 0x0C and img[li[0] - B + 4] == 0x4C, f"code that loads the film look list: {[hex(x) for x in li]}"   # P4, XLAB 17's INFO page
    at(img, SP_PUT, SP_OLD, "Pro Max's sp_put2")
    for m in SP_MOVES:
        at(img, m, "0807", "sp_put2: IF CC R1 = R0")
    assert struct.unpack_from("<5I", img, lk.PLACE_LIST - B) == tuple(lk.PLACES), "the places of the looks' correction tables"
    return {"old_get": old_get, "old_disp": old_disp, "film": film, "page_rec": B + o, "tab_key": tab_key, "look_li": li[0]}


def code_set(a, k: dict, pos: dict) -> None:
    """Room C2: the two settings that exist only in the menu (black and white, the saturation row)."""
    # ---------------------------------------------------------------- getv(R0 id) -> R0 value, through the whole chain
    a.label("getv")
    a.link(0x14)
    a.mov("R1", "R0"); a.li("R0", -1); a.st32("FP", -4, "R0"); a.mov("R2", "FP"); a.add7("R2", -4)
    a.call(GET_HEAD)
    a.ld32("R0", "FP", -4); a.unlink(); a.rts()

    # ---------------------------------------------------------------- sat() -> R0 the saturation, from the old chain
    a.label("sat")
    a.link(0x14)
    a.li16("R1", SAT_ID); a.li("R0", -1); a.st32("FP", -4, "R0"); a.mov("R2", "FP"); a.add7("R2", -4)
    a.call(k["old_get"])
    a.ld32("R0", "FP", -4); a.unlink(); a.rts()

    # ---------------------------------------------------------------- value chain: R1 id, R2 where the value goes
    # s = the saturation as the camera keeps it: 0..4 a colour level, 5 black and white, 6 vintage.
    # MEM = the colour level last seen or chosen (a word in the data room, Standard after power on).
    a.label("bw_get")
    a.li16("R3", BW_ID); a.cmp("R1", "==", "R3"); a.if_cc("bg_do")
    a.li16("R3", satv_id()); a.cmp("R1", "==", "R3"); a.if_far(k["old_get"], neg=True)
    a.label("bg_do")
    a.link(0x14); a.st32("FP", -4, "R2"); a.st32("FP", -8, "R1")
    a.call("sat")
    a.li32("P1", pos["mem"])
    a.ld32("R1", "FP", -8); a.li16("R3", satv_id()); a.li("R2", 4); a.cmp("R0", "<=u", "R2"); a.if_cc("bg_mono", neg=True)
    a.st32("P1", 0, "R0")                                    # colour: remember the level
    a.cmp("R1", "==", "R3"); a.if_cc("bg_out")               # saturation row: the level;  black and white row: off
    a.li("R0", 0); a.jump_s("bg_out")
    a.label("bg_mono")
    a.cmp("R1", "==", "R3"); a.if_cc("bg_m2", neg=True)
    a.ld32("R0", "P1", 0); a.jump_s("bg_out")                # saturation row under black and white: the level kept
    a.label("bg_m2"); a.add7("R0", -4)                       # 5 -> 1, 6 -> 2
    a.label("bg_out")
    a.ld32("P0", "FP", -4); a.st32("P0", 0, "R0"); a.li("R0", 0); a.unlink(); a.rts()

    # ---------------------------------------------------------------- dispatch chain: R0 object, R1 id, R2 value, [SP + 0xc] flag
    a.label("bw_set")
    a.li16("R3", BW_ID); a.cmp("R1", "==", "R3"); a.if_cc("bs_do")
    a.li16("R3", satv_id()); a.cmp("R1", "==", "R3"); a.if_far(k["old_disp"], neg=True)
    a.label("bs_do")
    a.push(5); a.link(0x10); a.mov("R7", "R0"); a.mov("R6", "R1"); a.mov("R5", "R2")
    a.call("sat")
    a.li32("P1", pos["mem"])
    a.li("R1", 4); a.cmp("R0", "<=u", "R1"); a.if_cc("bs_c", neg=True)
    a.st32("P1", 0, "R0")
    a.label("bs_c")
    a.li16("R3", satv_id()); a.cmp("R6", "==", "R3"); a.if_cc("bs_bw", neg=True)
    a.st32("P1", 0, "R5")                                    # saturation row: keep the level; it applies unless black and white is on
    a.cmp("R0", "<=u", "R1"); a.movcc("R0", "R5"); a.jump_s("bs_go")
    a.label("bs_bw")
    a.cmp("R5", "==", 0); a.if_cc("bs_off")
    a.mov("R0", "R5"); a.add7("R0", 4); a.jump_s("bs_go")    # 1 -> 5 black and white, 2 -> 6 vintage
    a.label("bs_off"); a.ld32("R0", "P1", 0)                 # off: the colour level kept
    a.label("bs_go")
    a.mov("R2", "R0"); a.mov("R0", "R7"); a.li16("R1", SAT_ID)
    a.unlink(); a.pop(5); a.jump_l(k["old_disp"])


def code(a, k: dict, pos: dict, G: dict) -> None:
    """Room C1: what the film page draws under its rows."""
    # ---------------------------------------------------------------- emblem(P3 its record): face, band, pieces
    a.label("emblem")
    a.link(0xC)
    a.li("R0", EX); a.li16("R1", EY); a.li16("R2", EW); a.li("R3", EH); a.ld32("R4", "P3", 0); a.call(FILLR)
    a.li("R0", EX); a.li16("R1", EY + BAND_Y); a.li16("R2", EW); a.li("R3", BAND_H); a.ld32("R4", "P3", 4); a.call(FILLR)
    a.add7("P3", 8)
    a.label("em_l")
    a.ldb("R0", "P3", 0); a.cmp("R0", "==", 0); a.if_cc("em_x")
    a.mov("R0", "P3"); a.ldb("R1", "P3", 4); a.add7("R1", EX); a.ldb("R2", "P3", 5); a.li16("R3", EY); a.add("R2", "R2", "R3")
    a.li("R3", FONT1); a.ld32("R4", "P3", 8); a.call(TEXT)
    a.add7("P3", 12); a.jump_s("em_l")
    a.label("em_x"); a.unlink(); a.rts()

    # ---------------------------------------------------------------- line(R0 line number, R2 y): at x = R7, in SUB
    a.label("line")
    a.link(0x14)
    a.st32("FP", -4, "R2"); a.st32("FP", -8, "R0")
    a.li16("R0", LANG_ID); a.call(G["getv"])
    a.li("R1", len(LANGS) - 1); a.li("R2", 0); a.cmp("R0", "<=u", "R1"); a.movcc("R0", "R2", neg=True)
    a.li32("P1", FONT_RAM + pos["block"]); a.ld32("R1", "P1", 0); a.li32("R2", MAGIC); a.cmp("R1", "==", "R2"); a.if_cc("ln_x", neg=True)
    a.li("R1", NS); a.mul("R0", "R1"); a.ld32("R1", "FP", -8); a.add("R0", "R0", "R1"); a.shl("R0", 1)
    a.mov("R1", "P1"); a.add("R0", "R0", "R1"); a.mov("P0", "R0"); a.ldw("R0", "P0", 4); a.add("R0", "R0", "R1")
    a.mov("R1", "R7"); a.ld32("R2", "FP", -4); a.li("R3", FONT1); a.li32("R4", SUB); a.call(TEXT)
    a.label("ln_x"); a.unlink(); a.rts()

    # ---------------------------------------------------------------- the MENU list's key slot: R0 list, R1 key
    # The list draws its title line only when it is built; after a key (cursor, a new value) the description is drawn again.
    a.label("key_ext")
    a.push(6); a.link(0xC); a.mov("R7", "R0")
    a.call(k["tab_key"]); a.mov("R6", "R0")
    a.li32("P0", mt.UIROOT_P); a.ld32("R0", "P0", 0); a.li16("R1", mt.MENU_OFF); a.add("R0", "R0", "R1")
    a.cmp("R7", "==", "R0"); a.if_cc("ke_x", neg=True)
    a.li32("P0", mt.PAGE_W); a.ld32("R0", "P0", 0); a.li("R1", mt.FILM_PAGE); a.cmp("R0", "==", "R1"); a.if_cc("ke_x", neg=True)
    a.mov("R0", "R7"); a.call(mt.IS_VISIBLE); a.zb("R0", "R0"); a.cmp("R0", "==", 0); a.if_cc("ke_x")
    a.mov("R0", "R7"); a.call("desc")
    a.label("ke_x"); a.mov("R0", "R6"); a.unlink(); a.pop(6); a.rts()

    # ---------------------------------------------------------------- desc(R0 list): under the rows of the film page
    a.label("desc")
    a.push(4, 3); a.link(0x14)
    a.mov("P5", "R0"); a.li16("R0", 320); a.st32("FP", -4, "R0")          # [FP - 4]: how wide the area is
    a.ld32("R0", "P5", L_N); a.cmp("R0", "==", 0); a.if_cc("d_x")
    a.ld32("P1", "P5", L_SEL); a.idx("P1", "P5", "P1"); a.ld32("P1", "P1", L_ENT); a.cmp("P1", "==", 0); a.if_cc("d_x")
    a.ld32("R6", "P1", 4)
    # a popup open on the row: describe the option under its cursor. A popup that reaches into this area keeps it,
    # but for the film look, where the area shrinks to what is left of the popup: emblem and name
    a.ld32("R0", "P1", 0x18); a.cmp("R0", "==", 0); a.if_cc("d_cur")
    a.mov("P3", "R0"); a.li16("R1", W_POPUP); a.add("R0", "R0", "R1"); a.call(mt.IS_VISIBLE); a.zb("R0", "R0"); a.cmp("R0", "==", 0); a.if_cc("d_cur")
    a.ld32("R0", "P3", W_SEL); a.ld32("R1", "P3", W_N); a.cmp("R0", "<u", "R1"); a.if_cc("d_cur", neg=True)
    a.ld32("R2", "P5", L_SEL); a.add("R2", "R2", "R1"); a.li("R3", ROW_H); a.mul("R2", "R3"); a.li16("R3", AREA_Y - ROW_Y)
    a.cmp("R2", "<=", "R3"); a.if_cc("d_fit")
    a.li16("R1", LOOK_ID); a.cmp("R6", "==", "R1"); a.if_cc("d_x", neg=True)
    a.mov("R5", "R0"); a.li16("R0", SIDE_W); a.st32("FP", -4, "R0")
    a.li16("R1", POP_END); a.mov("R2", "R0"); a.li("R3", 240 - POP_END); a.li("R4", 0); a.call(FILLR)   # the strip under the popup
    a.mov("R0", "R5")
    a.label("d_fit")
    a.li("R1", 20); a.mul("R0", "R1"); a.ld32("R1", "P3", W_OPTS); a.add("R0", "R0", "R1"); a.mov("P0", "R0"); a.ld32("R5", "P0", 4)
    a.jump_s("d_draw")
    a.label("d_cur")
    a.mov("R0", "R6"); a.call(G["getv"]); a.mov("R5", "R0")
    a.label("d_draw")
    a.li("R0", 0); a.li16("R1", AREA_Y); a.ld32("R2", "FP", -4); a.li16("R3", AREA_H); a.li("R4", 0); a.call(FILLR)
    a.li("R0", 10); a.li16("R1", RULE_Y); a.ld32("R2", "FP", -4); a.add7("R2", -20); a.li("R3", 1); a.li32("R4", RULE); a.call(FILLR)
    a.li32("P4", pos["desc_tab"])
    a.label("d_l")
    a.ldw("R0", "P4", 0); a.cmp("R0", "==", 0); a.if_cc("d_x")
    a.cmp("R0", "==", "R6"); a.if_cc("d_n", neg=True)
    a.ldw("R0", "P4", 2); a.cmp("R0", "==", "R5"); a.if_cc("d_hit")
    a.li16("R1", ANY); a.cmp("R0", "==", "R1"); a.if_cc("d_hit")
    a.label("d_n"); a.add7("P4", 16); a.jump_s("d_l")
    a.label("d_hit")
    a.li("R7", TX)
    a.ld32("R0", "P4", 4); a.cmp("R0", "==", 0); a.if_cc("d_t")
    a.mov("P3", "R0"); a.call("emblem"); a.li16("R7", TX_E)
    a.label("d_t")                                           # the name, then the tag behind it
    a.ld32("R0", "P4", 8); a.call(TR); a.mov("R6", "R0")
    a.li("R1", FONT1); a.call(TW); a.add("R5", "R7", "R0")                                          # R5: where the name ends
    a.ld32("R1", "FP", -4); a.cmp("R5", "<=", "R1"); a.if_cc("d_x", neg=True)                       # a name that would run under the popup
    a.mov("R0", "R6"); a.mov("R1", "R7"); a.li16("R2", Y_TITLE); a.li("R3", FONT1); a.li32("R4", WHITE); a.call(TEXT)
    a.ld32("R0", "FP", -4); a.li16("R1", 320); a.cmp("R0", "==", "R1"); a.if_cc("d_x", neg=True)    # beside a popup: no tag, no lines
    a.mov("R6", "R5"); a.add7("R6", TAG_GAP)
    a.li32("R0", pos["s_tag"]); a.li("R1", FONT1); a.call(TW); a.mov("R5", "R0")
    a.mov("R0", "R6"); a.li16("R1", TAG_Y); a.mov("R2", "R5"); a.add7("R2", 2 * TAG_PAD); a.li("R3", TAG_H); a.li32("R4", DIM); a.call(FILLR)
    a.mov("R0", "R6"); a.add7("R0", 1); a.li16("R1", TAG_Y + 1); a.mov("R2", "R5"); a.add7("R2", 2 * TAG_PAD - 2); a.li("R3", TAG_H - 2)
    a.li("R4", 0); a.call(FILLR)
    a.li32("R0", pos["s_tag"]); a.mov("R1", "R6"); a.add7("R1", TAG_PAD); a.li16("R2", Y_TITLE); a.li("R3", FONT1); a.li32("R4", SUB); a.call(TEXT)
    a.ldw("R0", "P4", 12); a.li16("R2", Y_L1); a.call("line")
    a.ldw("R0", "P4", 14); a.li16("R2", Y_L2); a.call("line")
    a.label("d_x")
    a.unlink(); a.pop(4, 3); a.rts()


def layout(img: bytes, k: dict, chars: dict | None, block: int) -> dict:
    """Tables and texts in the data rooms. chars: piece -> its character of FONT1 (None: emblems without pieces)."""
    rooms = [[lo, hi, bytearray()] for lo, hi in data_rooms()]
    pos = {"block": block}

    def add(name, data, align=1, room=None):
        for r in rooms if room is None else [rooms[room]]:
            lo, hi, buf = r
            pad = -(lo + len(buf)) % align
            if lo + len(buf) + pad + len(data) <= hi:
                buf += bytes(pad)
                pos[name] = lo + len(buf)
                buf += data
                return pos[name]
        raise AssertionError(f"no room for {name} ({len(data)} bytes)")

    # the film page: four entries and the end record
    f = k["film"]
    bw_opts = add("bw_opts", bytes(4 * 20), 4)
    text = lambda t: t if isinstance(t, int) else pos["s_" + t]
    for t, _v in LOOK_OPTS:
        if not isinstance(t, int):
            add("s_" + t, t.encode() + b"\0")
    add("look_opts", b"".join(struct.pack("<5I", text(t), v, 0, 0x100, 0) for t, v in LOOK_OPTS) + bytes(20), 4)
    # with the menu order after 2.2.0 the row is "Monochrome" (Off, Black & White, Sepia), not the name of one of its values
    mono = add("s_" + N_MONO, N_MONO.encode() + b"\0") if mt.ORDER23 else S_BW
    look_row = f[0][:5] + (pos["look_opts"],) + f[0][6:]
    table = b"".join(struct.pack("<8I", *e) for e in (look_row, (mono, BW_ID, 0, 6, 0, bw_opts, 0, 0), f[1], f[2], f[3]))
    add("film", table, 4)
    for name, (face, band, pieces) in EMBLEMS.items():
        rec = struct.pack("<2I", face, band)
        for piece, dx, dy, colour in place(pieces, chars) if chars else []:
            rec += chars[piece][0].encode("utf-8").ljust(4, b"\0") + struct.pack("<BBHI", dx, dy, 0, colour)
        add("e_" + name, rec + bytes(4), 4)
    add("mem", struct.pack("<I", 2), 4)                     # the colour level kept (a variable): Standard
    add("s_tag", TAG.encode() + b"\0")
    rec = b""
    for n, (i, v, e, t) in enumerate(DESC):
        if (i, v) == (BW_ID, ANY):
            t = mono
        rec += struct.pack("<2H2I2H", i, v, pos["e_" + e] if e else 0, text(t), 2 * n, 2 * n + 1)
    add("desc_tab", rec + bytes(4), 4)
    opts = struct.pack("<5I", S_OFF, 0, 0, 0x100, 0) + struct.pack("<5I", S_BW, 1, 0, 0x100, 0) + struct.pack("<5I", S_VINT, 2, 0, 0x100, 0) + bytes(20)
    lo, _hi, buf = next(r for r in rooms if r[0] <= bw_opts < r[1])
    buf[bw_opts - lo:bw_opts - lo + 80] = opts
    return {"pos": pos, "rooms": rooms}


def patches(img: bytes, chars: dict | None = None, block: int = 0, mats: tuple | None = None) -> list[dict]:
    """[{addr, old, new, what}] against XLAB 19's main program. chars, block: from m9_v20_font.apply (the emblems' characters,
    the offset of the text block in FONT1). mats: (m9_v20_looks.thumb_mats of the base's colour data, of the new colour data)."""
    k = check(img)
    lay = layout(img, k, chars, block)
    pos = lay["pos"]
    a2 = mt.XAsm(C2[0]); code_set(a2, k, pos); a2.assemble()
    assert C2[0] + len(a2.code) <= C2[1], f"code room C2: {len(a2.code)} bytes, room {C2[1] - C2[0]}"
    a = mt.XAsm(C1[0]); code(a, k, pos, a2.labels); a.assemble()
    assert C1[0] + len(a.code) <= C1[1], f"code room C1: {len(a.code)} bytes, room {C1[1] - C1[0]}"
    L = dict(a2.labels); L.update(a.labels)
    out = []

    def put(addr, new, what):
        out.append({"addr": addr, "old": img[addr - B:addr - B + len(new)], "new": bytes(new), "what": what})

    def site(addr, fn, n, what):
        s = mt.XAsm(addr); fn(s); b = s.assemble()
        assert len(b) <= n, (what, len(b), n)
        while len(b) < n:
            s.nop(); b = s.assemble()
        put(addr, b, what)
        return s

    sites = [
        site(GET_HEAD, lambda s: s.jump_l(L["bw_get"]), 4, "value chain: bw_get first"),
        site(DISP_HEAD, lambda s: s.jump_l(L["bw_set"]), 4, "dispatch chain: bw_set first"),
        site(HINT, lambda s: (s.mov("R0", "R7"), s.call(L["desc"])), HINT_END - HINT, "list draw, film page: the description in place of the hint"),
    ]
    put(mt.KEY_SLOT, struct.pack("<I", L["key_ext"]), "MENU list key slot -> key_ext (tab_key, then the description again)")
    put(mt.MAIN + 4, struct.pack("<I", satv_id()), "main table, the saturation row: the menu-only id (the level stays visible under black and white)")
    put(SAT_TAB + SAT_KEEP * 20, struct.pack("<5I", 0, 0, 0, 0x100, 0), "saturation list: it ends after High")
    put(k["page_rec"], struct.pack("<3I", pos["film"], pos["film"], pos["film"] + 4 * 32), "page table: the film page is the new table of four rows")
    nops = bytearray(img[SP_MOVES[0] - B:SP_MOVES[-1] + 2 - B])
    for m in SP_MOVES:
        nops[m - SP_MOVES[0]:m - SP_MOVES[0] + 2] = b"\0\0"
    put(SP_MOVES[0], nops, "sp_put2: the stored looks 1, 3, 4 stay what they are (three IF CC R1 = R0 -> NOP)")
    sites.append(site(k["look_li"], lambda s: (s.lo("P4", pos["look_opts"] & 0xFFFF), s.hi("P4", pos["look_opts"] >> 16)), 8,
                      "INFO page: the film look's name from the new option list"))
    put(INFO_CARD, struct.pack("<I", pos["look_opts"]), "Pro Max's INFO card table: the new option list")
    if mats:
        o = img.find(mats[0])
        assert o >= 0 and img.find(mats[0], o + 1) < 0 and len(mats[0]) == len(mats[1]) == 180, "the small picture's matrices (lk_mats10) were not found once"
        put(B + o, mats[1], "the small picture's mean matrices (lk_mats10) of the looks 1, 3, 4, 5: from the new colour data")
    for lo, hi, buf in lay["rooms"]:
        if buf:
            names = [n for n, p in sorted(pos.items(), key=lambda x: x[1]) if lo <= p < hi and not n in ("block",)]
            put(lo, buf, f"data at {lo:#x} ({len(buf)} of {hi - lo} bytes): {', '.join(names)}")
    n = sum(__import__("m9_info_iso").verify(s) for s in sites)
    put(C2[0], a2.code, f"code at {C2[0]:#x} ({len(a2.code)} of {C2[1] - C2[0]} bytes): getv, sat, bw_get, bw_set")
    n += mt._verify_code(a2, a2.listing)
    put(C1[0], a.code, f"code at {C1[0]:#x} ({len(a.code)} of {C1[1] - C1[0]} bytes): emblem, line, key_ext, desc")
    n += mt._verify_code(a, a.listing)
    out[-1]["verified"] = n
    return out


def apply(img: bytes, chars: dict | None = None, block: int = 0, mats: tuple | None = None) -> bytes:
    out = bytearray(img)
    for p in patches(img, chars, block, mats):
        o = p["addr"] - B
        assert out[o:o + len(p["old"])] == p["old"]
        out[o:o + len(p["new"])] = p["new"]
    return bytes(out)


if __name__ == "__main__":
    image = Path(sys.argv[1]).read_bytes()
    for p in patches(image):
        print(f"{p['addr']:#x}: {len(p['new'])} bytes  {p['what']}" + (f"  [{p['verified']} instructions checked]" if "verified" in p else ""))
