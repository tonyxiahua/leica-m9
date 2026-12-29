#!/usr/bin/env python3
"""XLAB 17, on top of XLAB 16's main program (Pro Max v1.3 + INFO patches + m9_menu_tabs + m9_about):

  * MENU pages: a 16 x 16 icon in front of the page's title (scripts/m9_icons.py), the title moves to x = 32;
  * the row "Firmware" opens a new about page: wordmark and "Leica M9" on top, "XLAB Version" and the version
    number in large dots, a red mark. No author, no address, no "free, open source" line;
  * SET > white balance: Daylight first, then a new entry "3100 K", then "Kelvin setting", then the others
    (Auto, Tungsten, Fluorescent 1 / 2, Flash, Cloudy, Shade, Manual). "3100 K" is the Kelvin setting with
    3100 K put in: the value the camera stores is still "Kelvin" (9), so everything behind the menu sees
    a setting it knows;
  * INFO page: in the ISO row, above the label, the white balance as its icon (Pro Max's SET page icons, in
    FONT1) with the temperature after it in Kelvin mode (the number alone: the icon is a K), and, when they
    are on, the film look (icon and name) and the grain effect (icon). Widest case, 16 px from the left:
    K icon, five digits, film icon, "5207", grain icon = 183 px; a four-digit ISO starts at x = 192.

    python3 scripts/m9_v17.py IMAGE_OF_XLAB_16 [VERSION]     # prints the patches

Where the new code and data go (rooms): places that nothing reaches in XLAB 16, or no more with this patch.
  RA 0xca84e..0xcabac  the body of the popup draw of the row 0x10f7 ("INFO layout"). XLAB 15 and 16 have
     no such row (no entry of any menu table has that id), so the test in front of it, at 0xca846, never
     holds; the branch into the body is taken out here (NOP), so the body is unreachable by construction.
  RE 0xd4f1c..0xd506e  the same for that page's key handler (test at 0xd4f14).
  RB 0x42338..0x424b4  the list of page tables, the picture page table and a text table of Pro Max: read
     only by fp_init 0xd2024..0xd203e, which m9_menu_tabs no longer calls (tab_init took its call site).
  XLAB 16's about page, which the new page replaces (its draw now leaves at 0xa5752):
  OB 0xa5756..0xa57e6  the rest of that draw;  OT 0xd3f4c..0xd3fd8  its text and card tables;
  OL 0xcabac..0xcabec  the first 64 bytes of m9_about's `logo` routine (the wordmark behind it stays in use).
check() makes sure of all of this in the image it is given.

How "3100 K" works: an option entry is {label, value, icon, flags, sub-editor}. The new entry has the value
10. Choosing an option ends in the dispatch chain at 0x42854 (R0 object, R1 setting id, R2 value, a flag
on the stack). wb_disp sits at its head: for (0x4002, 10) it first sends (0x4003, 11) - the Kelvin setting,
11 = "3100 K" in its list - and then (0x4002, 9). Pro Max's icon routine 0x8722a gets the value 10 as 9.
Seen in the emulator: the SET menu keeps the chosen entry (10) for its row until it is opened the next time, so
the list marks "3100 K" as current while the menu stays open and "Kelvin setting" afterwards; what is stored
(and what a user profile saves and loads back) is Kelvin with 3100 K.

XLAB 18 (the owner, after using XLAB 17: "3100 K" was meant to be the tungsten preset the camera has): the
same program with another list, WB_ORDER18 = Daylight, Tungsten, Kelvin setting, Auto, the rest; no "3100 K"
entry. Only the list (and the version number of the about page) differ, both in RB; the list keeps its place
and its room of twelve records, so nothing else moves. wb_disp and the icon wrapper stay as they are and never
see the value 10 again.

XLAB 19 = XLAB 18 with a QR code on the about page (qr = the address it holds; scripts/m9_qr.py makes it):
a white square at the left under the rule with the code in it (modules of 4 px, a border of two modules; a
version 3 code of 29 x 29 modules makes a square of 132 px, from y = 74 to the number's bottom line at 206),
"XLAB Version" moves to the right, above the number, and the red mark under the number. A number too wide to
stay clear of the square is drawn with smaller dots (digits_desc). The number and the code are drawn by one routine, `dots`,
from a description {x, y, columns, rows, pitch, size (u16 each), colour, then one u32 a row, column 0 in bit 0}.
Room for it: `dots` takes the place of the number's own loop in RE, ie_num moves from RE to RA, and RA gives
one icon (64 bytes) to a new data room,
  RW 0xe7aa8..0xe7b84  the stock white balance list. Every pointer to it (WB_REFS, and one in RB) is turned
     to the new list by this patch since XLAB 17, so nothing reads it any more; check() looks for pointers
     into any part of it. It holds data only (the code's description and the icon): nothing is executed there.
The white balance list takes the room it needs (eleven records) instead of twelve.

Tables read as 32-bit words sit on 4-byte boundaries (layout() and the assertion in assemble()): a misaligned
read is an exception on this CPU, and OB does not start on one.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import m9_about as ab  # noqa: E402
import m9_icons  # noqa: E402
import m9_menu_tabs as mt  # noqa: E402

B = 0x20000
RA, RA_END, RA_TEST = 0xCA84E, 0xCABAC, 0xCA83E
RE, RE_END, RE_TEST = 0xD4F1C, 0xD506E, 0xD4F0C
RB, RB_END = 0x42338, 0x424B4
OB, OB_END = 0xA5756, ab.AB_TAIL                         # XLAB 16's about page: rest of the draw,
OT, OT_END = ab.LINES, ab.CARDS + 4 * ab.N_CARDS         # its tables,
OL, OL_END = ab.KEYH, ab.KEYH + 64                       # the head of its logo routine
FP_INIT, FP_INIT_END = 0xD2024, 0xD203E
ID_LAYOUT = 0x10F7

FILLR, TEXT, TW = 0x27418, 0x2744C, 0x291D8
GET_HEAD, DISP_HEAD = 0x42530, 0x42854
FONT1 = 3
WHITE, SUB, DIM, RED = 0xFFFFFF00, 0x948E8E00, 0x504A4A00, 0x1306E200
PAL_BLACK = [0, 0x55555500, 0xAAAAAA00, 0xFFFFFF00]       # the four grey levels on black

# ---- MENU title
T_X_SITE, T_BARS_SITE = 0x60D04, 0x60D20
ICON_X, ICON_Y, TITLE_X = 10, 7, 32
TITLE_MAX_PX = mt.BAR_X - 10 - TITLE_X
PAGE_ICONS = ["color", "quality", "film", "exposure", "shooting", "display", "camera", "service"]
PAGE_ICONS23 = ["film", "color", "quality", "exposure", "shooting", "camera", "service", "display"]   # with mt.ORDER23


def page_icons() -> list:
    return PAGE_ICONS23 if mt.ORDER23 else PAGE_ICONS

# ---- about page
AB_BODY = 0xA5752                                         # where the page draw starts its own work
AB_M9, AB_VER = "Leica M9", "XLAB Version"
DOT_PITCH, DOT_SIZE, DOT_Y = 14, 12, 110
DOT_BOTTOM = DOT_Y + 6 * DOT_PITCH + DOT_SIZE              # 206: the number's bottom line
QR_PX, QR_QUIET, QR_X = 4, 8, 20                          # XLAB 19: 4 px a module, 8 px of white around, the square's left edge
QR_SIZES = (25, 29)                                       # modules a side the page has room for (versions 2 and 3)
QR_GAP = 12                                               # at least this much between the square and the number
MARK19 = (300 - 24, DOT_BOTTOM + 7)                       # the red mark with a code on the page: under the number
RW, RW_END = 0xE7AA8, 0xE7AA8 + 11 * 20                   # the stock white balance list (XLAB 19's data room)
DIGITS = {"0": "01110 10001 10011 10101 11001 10001 01110", "1": "010 110 010 010 010 010 111",
          "2": "01110 10001 00001 00010 00100 01000 11111", "3": "11110 00001 00001 01110 00001 00001 11110",
          "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
          "6": "01110 10000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
          "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00001 01110",
          ".": "0 0 0 0 0 0 1"}                             # XLAB 2.2.0 ("2.2"): one dot on the bottom line, a column clear on each side

# ---- white balance
WB_ID, K_ID, WB_KELVIN, WB_NEW = 0x4002, 0x4003, 9, 10
WB_TAB, WB_N, K_TAB, K_N, K_SUB = 0xE7AA8, 10, 0xE7570, 63, 0xE7A70
K_PRESET = "3100 K"
WB_ORDER = [4, WB_NEW, 9, 0, 1, 2, 3, 5, 6, 7, 8]         # Daylight, 3100 K, Kelvin setting, Auto, ...
WB_ORDER18 = [4, 1, 9, 0, 2, 3, 5, 6, 7, 8]                # XLAB 18: Daylight, Tungsten, Kelvin setting, Auto, ...
WB_ROOM = 12 * 20                                         # the list's room: eleven entries and the end record
WB_REFS = [0xD248C, 0xD50A8, 0xE8578, 0x102DE0]           # every pointer to the list outside RB
IB_ICON = 0x8722A                                         # Pro Max: wb_icon(R0 x, R1 y, R2 value), colour R4
ICON_STR = 0x00AB80E5                                     # its first icon as a UTF-8 character; + value << 16
INFO_CELLS = False                                        # XLAB 22 with m9_v22_cells: the white balance has a cell of its own in row 3 (no icon here),
#                                                           and while the DELETE cursor is on the page the film look shows when it is off, too
PN_FLAG, TR = 0xC3324, 0x50DCC                            # Pro Max v1.4: the word "the DELETE panel is open"; tr()
LAST_LABELS: dict = {}                                    # the labels of the last patches() (m9_v22_cells hooks the end of info_ext)

# ---- INFO page
LOOK_ID, GRAIN_ID, LOOK_TAB = 0x10F8, 0x10F9, 0x6D318
INFO_LO, INFO_HI = 0x2A00C, 0x2A986
INFO_TAIL = bytes.fromhex("28e61000" "01e80000" "a305" "1000")     # [P5+0x40] = R0; UNLINK; pop; RTS
INFO_X, INFO_Y_TXT, INFO_Y_BMP = 16, 89, 91                # pen start; top of a text line; top of a picture
INFO_ICON_ADV, INFO_GAP = 21, 8                            # from a FONT1 icon to its text; behind a text


def _at(img, addr, hexs, what):
    got = img[addr - B:addr - B + len(hexs) // 2].hex()
    assert got == hexs, f"{what} at {addr:#x}: {got}, expected {hexs}"


def _opts(img, tab, n):
    return [struct.unpack_from("<5I", img, tab - B + i * 20) for i in range(n + 1)]


def _target(img, pc):
    w0, w1 = struct.unpack_from("<HH", img, pc - B)
    assert w0 & 0xFE00 == 0xE200, f"{pc:#x}: not a CALL / JUMP.L"
    off = ((w0 & 0xFF) << 16) | w1
    return pc + (off - (1 << 24) if off & 0x800000 else off) * 2


def info_tail(img: bytes) -> int:
    """address of the UNLINK at the end of XLAB's INFO draw"""
    i = img.find(INFO_TAIL, INFO_LO - B, INFO_HI - B)
    assert i >= 0 and img.find(INFO_TAIL, i + 1, INFO_HI - B) < 0, "the end of the INFO draw was not found once"
    assert img[i - 2:i] == bytes.fromhex("0060"), "INFO draw: R0 = 0 expected in front of its end"
    return B + i + 4


def check(img: bytes) -> dict:
    """What the patch relies on in XLAB 16's main program."""
    # XLAB 16 is in place: tab menu and its about page
    assert struct.unpack_from("<I", img, mt.KEY_SLOT - B)[0] != mt.OLD_KEY, "apply m9_menu_tabs first"
    _at(img, ab.AB_TAIL, "01e2", "about page of XLAB 16 (apply m9_about first)")
    assert _target(img, ab.AB_TAIL) == ab.KEYH
    # the rooms
    _at(img, RA_TEST, "02e1f710" "42e10000" "1108" "0318", "popup draw of the INFO layout row: its test")
    assert img[RA_TEST + 12 - B:RA_TEST + 14 - B] == bytes.fromhex("fbe2"), "popup draw: JUMP.L to the next one"
    _at(img, RE_TEST, "01e1f710" "41e10000" "0808" "0318" "00e2ab00", "key handler of the INFO layout page: its test")
    # Pro Max v1.4 has that row again, in what its "Quick controls" page is filled from (mt.ROWS14). That page is its
    # mode 3, which m9_menu_tabs leaves no way into: SET on the row 0x10e0 comes from mode 1 and so opens mode 4, and
    # the way back from mode 4 is tab_back. Both are looked at here.
    layout_ok = []
    if mt.V14:
        layout_ok = [mt.ROWS14 + 4]
        _at(img, mt.OPEN14_TEST, "480c", "m9_menu_tabs on v1.4: SET on the row 0x10e0 opens its page from mode 1")
        assert mt._refs(img, mt.BACK14, mt.BACK14 + 2) == [], "m9_menu_tabs on v1.4: the way back to mode 3 is still there"
    for o in range(0, len(img) - 3, 2):
        assert struct.unpack_from("<I", img, o)[0] != ID_LAYOUT or B + o in layout_ok, f"{B + o:#x}: a table entry with the id {ID_LAYOUT:#x}"
    assert mt._refs(img, RA, RA_END) == [], "room RA is referred to"
    re_refs = mt._refs(img, RE, RE_END)
    # 0xd1588 loads the constant 0x314d5055 ("UPM1"); its low half pairs up with another "R0.H = 0xd" by chance
    _at(img, 0xD1588, "00e15550" "40e14d31", "the constant at 0xd1588")
    assert re_refs in ([], [(0xD1588, 0xD5055)]), f"room RE is referred to: {re_refs}"
    assert mt._refs(img, FP_INIT, FP_INIT_END) == [], "fp_init is still called"
    assert mt._refs(img, RB, RB_END) == [(0xD202E, RB)], "room RB is referred to from elsewhere than fp_init"
    assert mt._refs(img, OB, OB_END) == [], "the old about draw is referred to"
    assert all(OB <= a < OB_END for a, _t in mt._refs(img, OT, OT_END)), "the old about tables are read from elsewhere"
    assert mt._refs(img, OL, OL_END) == [(ab.AB_TAIL, ab.KEYH)], "the logo routine is referred to from elsewhere"
    assert struct.unpack_from("<4I", img, ab.KEYH + 96 - B)[0] == ab.palette()[0], "logo: its palette is not 96 bytes in"
    # MENU title
    _at(img, T_X_SITE, "5160" "2a60" "1b60", "list draw: x, y, font of the title")
    _at(img, T_BARS_SITE, "00e80300", "list draw: LINK in front of the segments")
    tab_bars = _target(img, T_BARS_SITE + 4)
    _at(img, T_BARS_SITE + 8, "1620", "list draw: JUMP.S behind the segments")
    # about page
    _at(img, AB_BODY, "e405" "00e80400", "about page draw: its frame")
    _at(img, FILLR, "00e80700", "fillr")
    # white balance
    wb = _opts(img, WB_TAB, WB_N)
    assert [e[1] for e in wb[:WB_N]] == list(range(WB_N)) and wb[WB_N][0] == 0, "the white balance list is not the stock one"
    assert all(e[3] == 0x100 for e in wb[:WB_N]) and wb[WB_KELVIN][4] == K_SUB and all(e[4] == 0 for e in wb[:WB_KELVIN])
    assert mt._cstr(img, wb[4][0]) == "Daylight" and mt._cstr(img, wb[9][0]) == "Kelvin setting"
    refs = sorted(a for a, _t in mt._refs(img, WB_TAB, WB_TAB + 4))
    in_rb = [] if mt.V14 else [0x4241C]                   # a pointer in RB's text table; v1.4's sixth picture row took its place
    assert refs == sorted(WB_REFS + in_rb), f"the white balance list is referred to from {[hex(r) for r in refs]}"
    assert mt._refs(img, WB_TAB + 4, RW_END) == [], "a part of the stock white balance list is referred to"
    for o in range(len(img) - 3):
        v = struct.unpack_from("<I", img, o)[0]
        assert not WB_TAB < v < RW_END, f"{B + o:#x}: a word that points into the stock white balance list"
        assert v != WB_TAB or B + o in WB_REFS + in_rb, f"{B + o:#x}: one more pointer to the stock white balance list"
    kel = _opts(img, K_TAB, K_N)
    assert [e[1] for e in kel[:K_N]] == list(range(K_N)) and kel[K_N][0] == 0
    k_idx = next(i for i, e in enumerate(kel[:K_N]) if mt._cstr(img, e[0]) == K_PRESET)
    assert struct.unpack_from("<4I", img, K_SUB - B) == (wb[9][0], WB_ID, WB_KELVIN, K_ID), "the Kelvin sub-editor's record"
    _at(img, IB_ICON, "6005" "00e80400" "08e17872" "48e10800", "Pro Max's icon routine")
    _at(img, IB_ICON + 0x28, "03e1e580" "43e1ab00", "its icon character")
    _at(img, GET_HEAD, "04e2", "head of the value chain")
    _at(img, DISP_HEAD, "04e2", "head of the dispatch chain")
    # INFO page
    look = _opts(img, LOOK_TAB, 3)
    assert [mt._cstr(img, e[0]) for e in look[:3]] == ["Off", "5207", "800T"] and look[3][0] == 0, "the film look list"
    return {"tab_bars": tab_bars, "wb": wb, "k_idx": k_idx, "k_label": kel[k_idx][0],
            "old_disp": _target(img, DISP_HEAD), "info_tail": info_tail(img)}


def digits(version: str) -> bytes:
    """the version number as dots: u16 columns, then seven rows of 16 bits, the leftmost column in bit 0"""
    assert (version.isdigit() and 1 <= len(version) <= 2) or (len(version) == 3 and version[1] == "." and (version[0] + version[2]).isdigit()), version
    rows, cols = [0] * 7, 0
    for k, ch in enumerate(version):
        g = DIGITS[ch].split()
        if k:
            cols += 1
        for r, bits in enumerate(g):
            for c, bit in enumerate(bits):
                rows[r] |= (bit == "1") << (cols + c)
        cols += len(g[0])
    assert cols <= 16
    return struct.pack("<8H", cols, *rows)


def dots_desc(x, y, rows: list[int], cols: int, pitch: int, size: int, colour: int) -> bytes:
    """what `dots` draws: six u16, the colour, then a u32 a row with column 0 in bit 0"""
    assert all(0 <= r < 1 << cols for r in rows) and cols <= 32
    return struct.pack("<6HI", x, y, cols, len(rows), pitch, size, colour) + struct.pack(f"<{len(rows)}I", *rows)


def digits_desc(version: str, left: int = 0) -> bytes:
    """the version number for `dots`: right-aligned at x = 300, standing on y = 206, not further left than `left`"""
    cols, *rows = struct.unpack("<8H", digits(version))
    for pitch, size in ((DOT_PITCH, DOT_SIZE), (12, 10), (10, 8)):
        x = 300 + pitch - size - cols * pitch
        if x >= left:
            return dots_desc(x, DOT_BOTTOM - 6 * pitch - size, rows, cols, pitch, size, WHITE)
    raise AssertionError(f"the number {version} has no room right of x = {left}")


def qr_side(text: str) -> int:
    import m9_qr
    n = len(m9_qr.matrix(text))
    assert n in QR_SIZES, f"{text!r} makes a code of {n} modules; the page has room for {QR_SIZES}"
    return n * QR_PX + 2 * QR_QUIET


def qr_desc(text: str) -> bytes:
    """the QR code for `dots`: black modules (the white square, which ends on y = 206, is drawn first)"""
    import m9_qr
    m = m9_qr.matrix(text)
    rows = [sum(bit << c for c, bit in enumerate(row)) for row in m]
    return dots_desc(QR_X + QR_QUIET, DOT_BOTTOM - qr_side(text) + QR_QUIET, rows, len(m), QR_PX, QR_PX, 0)


# which room holds which icon
ICON_ROOM = {"color": "RA", "quality": "RA", "film": "RA", "exposure": "RA", "shooting": "OL", "display": "OT",
             "camera": "OT", "service": "OB", "grain": "RB"}
ICON_ROOM19 = dict(ICON_ROOM, exposure="RW")                # XLAB 19: RA gives one icon away


def layout(img: bytes, version: str, wb_order=None, qr=None) -> dict:
    """The data whose addresses do not depend on the code (RB, OT, OB, OL)."""
    k = check(img)
    icons = m9_icons.load()
    wb = {e[1]: e for e in k["wb"][:WB_N]}
    wb[WB_NEW] = (k["k_label"], WB_NEW, 0, 0x100, 0)
    order = WB_ORDER if wb_order is None else list(wb_order)
    assert len(set(order)) == len(order) and set(order) <= set(wb) and len(order) * 20 + 20 <= WB_ROOM
    table = b"".join(struct.pack("<5I", *wb[v]) for v in order)
    table = table + bytes(20) if qr else table.ljust(WB_ROOM, b"\0")
    rooms = {"RB": (RB, RB_END, bytearray()), "OT": (OT, OT_END, bytearray()), "OB": (OB, OB_END, bytearray()), "OL": (OL, OL_END, bytearray())}
    if qr:
        rooms["RW"] = (RW, RW_END, bytearray())
    icon_room = ICON_ROOM19 if qr else ICON_ROOM
    pos = {}

    def add(room, name, data, align=4):
        lo, hi, buf = rooms[room]
        while (lo + len(buf)) % align:                        # a misaligned 32-bit read is an exception on this CPU
            buf.append(0)
        pos[name] = lo + len(buf)
        buf.extend(data)
        assert lo + len(buf) <= hi, f"room {room}: {len(buf)} bytes, room {hi - lo}"

    add("RB", "wb_tab", table)
    add("RB", "pal", b"".join(struct.pack("<I", c) for c in PAL_BLACK))
    add("RB", "digits", digits_desc(version, QR_X + qr_side(qr) + QR_GAP) if qr else digits(version))
    add("RB", "s_m9", AB_M9.encode() + b"\0", 1)
    add("RB", "s_ver", AB_VER.encode() + b"\0", 1)
    add("OB", "icon_tab", bytes(4 * len(page_icons())))            # filled in when the code is laid out
    if qr:
        add("RW", "qr", qr_desc(qr))
    for name, room in icon_room.items():
        if room in rooms:
            add(room, "i_" + name, icons[name])
    w, h, data = ab.wordmark()
    wm = ab.code(); wm.assemble()
    assert img[wm.labels["lg_data"] - B:wm.labels["lg_data"] - B + len(data)] == data, "the wordmark is not where m9_about put it"
    return {"k": k, "pos": pos, "rooms": rooms, "icons": icons, "wm": (w, h), "wm_data": wm.labels["lg_data"], "wb_order": order,
            "qr": qr, "icon_room": icon_room}


def code_main(a, lay: dict) -> None:
    k, pos = lay["k"], lay["pos"]

    # ---------------------------------------------------------------- blit(R0 x, R1 y, R2 w, R3 h, P0 data, P1 palette)
    # two bits a pixel, four pixels a byte from the low bits up; 0 draws nothing
    a.label("blit")
    a.push(4, 3); a.link(0x1C)
    a.st32("FP", -4, "R0"); a.st32("FP", -8, "R1"); a.st32("FP", -12, "R2"); a.st32("FP", -16, "R3")
    a.mov("P5", "P0"); a.mov("P3", "P1"); a.li("R7", 0)
    a.label("bl_y"); a.li("R6", 0)
    a.label("bl_b"); a.ldb("R5", "P5", 0); a.add7("P5", 1); a.li("P4", 4)
    a.label("bl_p")
    a.li("R0", 3); a.and_("R0", "R5", "R0"); a.lsr("R5", 2); a.cmp("R0", "==", 0); a.if_cc("bl_s")
    a.mov("P1", "R0"); a.idx("P0", "P3", "P1"); a.ld32("R4", "P0", 0)
    a.ld32("R0", "FP", -4); a.add("R0", "R0", "R6"); a.ld32("R1", "FP", -8); a.add("R1", "R1", "R7")
    a.li("R2", 1); a.li("R3", 1); a.call(FILLR)
    a.label("bl_s")
    a.add7("R6", 1); a.add7("P4", -1); a.cmp("P4", "==", 0); a.if_cc("bl_p", neg=True)
    a.ld32("R0", "FP", -12); a.cmp("R6", "<", "R0"); a.if_cc("bl_b")
    a.add7("R7", 1); a.ld32("R0", "FP", -16); a.cmp("R7", "<", "R0"); a.if_cc("bl_y")
    a.unlink(); a.pop(4, 3); a.rts()

    # ---------------------------------------------------------------- getv(R0 id) -> R0 value (-1: unknown id)
    a.label("getv")
    a.link(0x14)
    a.mov("R1", "R0"); a.li("R0", -1); a.st32("FP", -4, "R0"); a.mov("R2", "FP"); a.add7("R2", -4)
    a.call(GET_HEAD)
    a.ld32("R0", "FP", -4); a.unlink(); a.rts()

    # ---------------------------------------------------------------- MENU: segments, then the page's icon
    a.label("title_ext")
    a.link(0xC)
    a.call(k["tab_bars"])
    a.li32("P0", mt.PAGE_W); a.ld32("R0", "P0", 0); a.add7("R0", -1)
    a.li("R1", mt.NT - 1); a.cmp("R0", "<=u", "R1"); a.if_cc("te_x", neg=True); a.mov("P1", "R0")
    a.li32("P0", pos["icon_tab"]); a.idx("P0", "P0", "P1"); a.ld32("P0", "P0", 0)
    a.li32("P1", pos["pal"]); a.li("R0", ICON_X); a.li("R1", ICON_Y); a.li("R2", 16); a.li("R3", 16); a.call("blit")
    a.label("te_x"); a.unlink(); a.rts()

    # ---------------------------------------------------------------- white balance
    a.label("wb_disp")                       # R0 object, R1 id, R2 value, [SP + 0xc] flag
    a.li16("R3", WB_ID); a.cmp("R1", "==", "R3"); a.if_far(k["old_disp"], neg=True)
    a.li("R3", WB_NEW); a.cmp("R2", "==", "R3"); a.if_far(k["old_disp"], neg=True)
    a.push(7); a.link(0x10); a.mov("R7", "R0")
    a.li16("R1", K_ID); a.li("R2", k["k_idx"]); a.li("R0", 1); a.st32("SP", 0xC, "R0"); a.mov("R0", "R7"); a.call(k["old_disp"])
    a.mov("R0", "R7"); a.li16("R1", WB_ID); a.li("R2", WB_KELVIN)
    a.unlink(); a.pop(7); a.jump_l(k["old_disp"])
    a.label("wb_icon")                       # in front of Pro Max's icon routine: "3100 K" has the Kelvin icon
    a.li("R3", WB_NEW); a.cmp("R2", "==", "R3"); a.if_cc("wi_g", neg=True); a.li("R2", WB_KELVIN)
    a.label("wi_g"); a.push(4); a.link(0x10); a.jump_l(IB_ICON + 6)

    # ---------------------------------------------------------------- INFO page, at the end of its draw (frame still up)
    a.label("info_ext")
    a.li("R6", INFO_X)
    if not INFO_CELLS:
        a.li16("R0", WB_ID); a.call("getv"); a.mov("R7", "R0")
        a.li("R0", WB_KELVIN); a.cmp("R7", "<=u", "R0"); a.if_cc("ie_film", neg=True)
        a.mov("R0", "R7"); a.shl("R0", 16); a.li32("R1", ICON_STR); a.add("R0", "R0", "R1"); a.st32("FP", -0x30, "R0")
        a.mov("R0", "FP"); a.add7("R0", -0x30); a.mov("R1", "R6"); a.li16("R2", INFO_Y_TXT); a.li("R3", FONT1); a.li32("R4", WHITE); a.call(TEXT)
        a.add7("R6", INFO_ICON_ADV)
        a.li("R0", WB_KELVIN); a.cmp("R7", "==", "R0"); a.if_cc("ie_film", neg=True)
        a.li16("R0", K_ID); a.call("getv"); a.li("R1", K_N - 1); a.cmp("R0", "<=u", "R1"); a.if_cc("ie_film", neg=True)
        a.li("R1", 20); a.mul("R0", "R1"); a.li32("R1", K_TAB); a.add("R0", "R0", "R1"); a.mov("P0", "R0"); a.ld32("P0", "P0", 0)
        a.mov("R5", "FP"); a.add7("R5", -0x30); a.call("ie_num"); a.call("ie_text")
    a.label("ie_film")
    a.li16("R0", LOOK_ID); a.call("getv")
    if INFO_CELLS:                           # off: shown only while the cursor is on the page
        a.cmp("R0", "==", 0); a.if_cc("ie_on", neg=True)
        a.li32("P0", PN_FLAG); a.ld32("R1", "P0", 0); a.cmp("R1", "==", 0); a.if_cc("ie_grain")
        a.label("ie_on")
    else:
        a.cmp("R0", "==", 0); a.if_cc("ie_grain")
    a.mov("R5", "R0"); a.li32("P4", LOOK_TAB)
    a.label("ie_fl")
    a.ld32("R0", "P4", 0); a.cmp("R0", "==", 0); a.if_cc("ie_grain")
    a.ld32("R1", "P4", 4); a.cmp("R1", "==", "R5"); a.if_cc("ie_ff"); a.add7("P4", 20); a.jump_s("ie_fl")
    a.label("ie_ff")
    a.la("P0", "i_film"); a.call("ie_icon"); a.ld32("R5", "P4", 0)
    if INFO_CELLS:                           # "Off" is a word of the camera's language
        a.mov("R0", "R5"); a.call(TR); a.mov("R5", "R0")
    a.call("ie_text")
    a.label("ie_grain")
    a.li16("R0", GRAIN_ID); a.call("getv"); a.cmp("R0", "==", 0); a.if_cc("ie_end")
    a.li("R1", 3); a.cmp("R0", "<=u", "R1"); a.if_cc("ie_end", neg=True)
    a.li32("P0", pos["i_grain"]); a.call("ie_icon")
    a.label("ie_end")
    a.li("R0", 0); a.unlink(); a.pop(4, 3); a.rts()
    a.label("ie_icon")                       # P0 = picture, at the pen (R6); the pen moves on
    a.link(0xC)
    a.li32("P1", pos["pal"]); a.mov("R0", "R6"); a.li16("R1", INFO_Y_BMP); a.li("R2", 16); a.li("R3", 16); a.call("blit")
    a.add7("R6", 20); a.unlink(); a.rts()
    a.label("ie_text")                       # R5 = text, at the pen; the pen moves on
    a.link(0xC)
    a.mov("R0", "R5"); a.mov("R1", "R6"); a.li16("R2", INFO_Y_TXT); a.li("R3", FONT1); a.li32("R4", WHITE); a.call(TEXT)
    a.mov("R0", "R5"); a.li("R1", FONT1); a.call(TW); a.add("R6", "R6", "R0"); a.add7("R6", INFO_GAP)
    a.unlink(); a.rts()
    if lay["qr"]:
        code_ie_num(a)
    a.align(4)
    for name, room in lay["icon_room"].items():
        if room == "RA":
            a.label("i_" + name); a.data(lay["icons"][name])


def code_ie_num(a) -> None:
    # ---------------------------------------------------------------- INFO page: a helper of info_ext
    a.label("ie_num")                        # P0 = "3100 K": its number alone goes to the buffer R5
    a.mov("P1", "R5"); a.li("R2", 7)
    a.label("in_l")
    a.ldb("R0", "P0", 0); a.add7("P0", 1); a.li("R1", 0x20); a.cmp("R0", "==", "R1"); a.if_cc("in_d")
    a.cmp("R0", "==", 0); a.if_cc("in_d")
    a.stb("P1", 0, "R0"); a.add7("P1", 1); a.add7("R2", -1); a.cmp("R2", "==", 0); a.if_cc("in_l", neg=True)
    a.label("in_d"); a.li("R0", 0); a.stb("P1", 0, "R0"); a.rts()


def code_dots(a) -> None:
    # ---------------------------------------------------------------- dots(P0 description): squares for the set bits
    # description: +0 x, +2 y, +4 columns, +6 rows, +8 pitch, +10 size (u16), +12 colour, +16 a u32 a row
    a.label("dots")
    a.push(4, 3); a.link(0xC)
    a.mov("P5", "P0"); a.mov("P4", "P0"); a.add7("P4", 16); a.li("R7", 0)
    a.label("dt_r"); a.ld32("R5", "P4", 0); a.add7("P4", 4); a.li("R6", 0)
    a.label("dt_c")
    a.li("R0", 1); a.and_("R0", "R5", "R0"); a.lsr("R5", 1); a.cmp("R0", "==", 0); a.if_cc("dt_s")
    a.ldw("R2", "P5", 8); a.mov("R0", "R6"); a.mul("R0", "R2"); a.ldw("R1", "P5", 0); a.add("R0", "R0", "R1")
    a.mov("R1", "R7"); a.mul("R1", "R2"); a.ldw("R3", "P5", 2); a.add("R1", "R1", "R3")
    a.ldw("R2", "P5", 10); a.mov("R3", "R2"); a.ld32("R4", "P5", 12); a.call(FILLR)
    a.label("dt_s")
    a.add7("R6", 1); a.ldw("R0", "P5", 4); a.cmp("R6", "<", "R0"); a.if_cc("dt_c")
    a.add7("R7", 1); a.ldw("R0", "P5", 6); a.cmp("R7", "<", "R0"); a.if_cc("dt_r")
    a.unlink(); a.pop(4, 3); a.rts()


def code_about(a, lay: dict) -> None:
    pos = lay["pos"]
    # ---------------------------------------------------------------- about page (R0 = popup; entered by a jump)
    a.label("about")
    a.push(4, 3); a.link(0x18)
    a.li("R0", 0); a.li("R1", 0); a.li16("R2", 320); a.li16("R3", 240); a.li("R4", 0); a.call(FILLR)
    a.li("R0", 20); a.li("R1", 24); a.li16("R2", lay["wm"][0]); a.li("R3", lay["wm"][1])
    a.li32("P0", lay["wm_data"]); a.li32("P1", pos["pal"]); a.call("blit")
    a.li32("R7", pos["s_m9"]); a.mov("R0", "R7"); a.li("R1", FONT1); a.call(TW)
    a.li16("R1", 300); a.sub("R1", "R1", "R0"); a.mov("R0", "R7"); a.li("R2", 20); a.li("R3", FONT1); a.li32("R4", SUB); a.call(TEXT)
    a.li("R0", 20); a.li("R1", 54); a.li16("R2", 280); a.li("R3", 1); a.li32("R4", DIM); a.call(FILLR)
    if lay["qr"]:
        # "XLAB Version" right-aligned like "Leica M9", the code on its white square, the number, the red mark under it
        a.li32("R7", pos["s_ver"]); a.mov("R0", "R7"); a.li("R1", FONT1); a.call(TW)
        a.li16("R1", 300); a.sub("R1", "R1", "R0"); a.mov("R0", "R7"); a.li16("R2", 74); a.li("R3", FONT1); a.li32("R4", SUB); a.call(TEXT)
        side = qr_side(lay["qr"])
        a.li("R0", QR_X); a.li16("R1", DOT_BOTTOM - side); a.li16("R2", side); a.mov("R3", "R2"); a.li32("R4", WHITE); a.call(FILLR)
        a.li32("P0", pos["qr"]); a.call("dots")
        a.li32("P0", pos["digits"]); a.call("dots")
        a.li16("R0", MARK19[0]); a.li16("R1", MARK19[1]); a.li("R2", 24); a.li("R3", 3); a.li32("R4", RED); a.call(FILLR)
        a.li("R0", 0); a.unlink(); a.pop(4, 3); a.rts()
        code_dots(a)
        return
    a.li32("R0", pos["s_ver"]); a.li("R1", 20); a.li16("R2", 74); a.li("R3", FONT1); a.li32("R4", SUB); a.call(TEXT)
    # the number, right-aligned at x = 300
    a.li32("P5", pos["digits"]); a.ldw("R0", "P5", 0); a.st32("FP", -4, "R0"); a.add7("P5", 2)
    a.li("R1", DOT_PITCH); a.mul("R0", "R1"); a.li16("R1", 300 + DOT_PITCH - DOT_SIZE); a.sub("R0", "R1", "R0"); a.st32("FP", -8, "R0")
    a.li16("R7", DOT_Y); a.li("P4", 7)
    a.label("ab_r"); a.ldw("R5", "P5", 0); a.add7("P5", 2); a.li("R6", 0)
    a.label("ab_c")
    a.li("R0", 1); a.and_("R0", "R5", "R0"); a.lsr("R5", 1); a.cmp("R0", "==", 0); a.if_cc("ab_s")
    a.mov("R0", "R6"); a.li("R1", DOT_PITCH); a.mul("R0", "R1"); a.ld32("R1", "FP", -8); a.add("R0", "R0", "R1")
    a.mov("R1", "R7"); a.li("R2", DOT_SIZE); a.li("R3", DOT_SIZE); a.li32("R4", WHITE); a.call(FILLR)
    a.label("ab_s")
    a.add7("R6", 1); a.ld32("R0", "FP", -4); a.cmp("R6", "<", "R0"); a.if_cc("ab_c")
    a.add7("R7", DOT_PITCH); a.add7("P4", -1); a.cmp("P4", "==", 0); a.if_cc("ab_r", neg=True)
    a.li("R0", 20); a.li16("R1", DOT_Y + 7 * DOT_PITCH - 5); a.li("R2", 24); a.li("R3", 3); a.li32("R4", RED); a.call(FILLR)
    a.li("R0", 0); a.unlink(); a.pop(4, 3); a.rts()
    code_ie_num(a)
    a.align(4)
    for name, room in lay["icon_room"].items():
        if room == "RE":
            a.label("i_" + name); a.data(lay["icons"][name])


def assemble(img: bytes, version: str, wb_order=None, qr=None):
    """-> layout, [(room start, room end, XAsm)]"""
    lay = layout(img, version, wb_order, qr)
    keep = dict(mt.XAsm.G)
    try:
        for _pass in range(3):
            regs = []
            for lo, hi, fn in ((RA, RA_END, code_main), (RE, RE_END, code_about)):
                a = mt.XAsm(lo); fn(a, lay); a.assemble()
                assert lo + len(a.code) <= hi, f"room {lo:#x}: {len(a.code)} bytes, room {hi - lo}"
                mt.XAsm.G.update(a.labels)
                regs.append((lo, hi, a))
        labels = dict(mt.XAsm.G)
    finally:
        mt.XAsm.G.clear(); mt.XAsm.G.update(keep)
    pos = lay["pos"]
    pos.update({n: labels[n] for n in ("i_" + k for k, r in lay["icon_room"].items() if r in ("RA", "RE"))})
    lo, _hi, buf = lay["rooms"]["OB"]
    for i, name in enumerate(page_icons()):
        struct.pack_into("<I", buf, pos["icon_tab"] - lo + 4 * i, pos["i_" + name])
    for n in ("wb_tab", "pal", "digits", "icon_tab") + (("qr",) if qr else ()):
        assert pos[n] % 4 == 0, n
    lay["labels"] = labels
    return lay, regs


def patches(img: bytes, version: str, wb_order=None, qr=None) -> list[dict]:
    """[{addr, old, new, what}] against XLAB 16's main program."""
    lay, regs = assemble(img, version, wb_order, qr)
    k, pos, L = lay["k"], lay["pos"], lay["labels"]
    LAST_LABELS.clear(); LAST_LABELS.update(L)
    out = []

    def put(addr, new, what):
        out.append({"addr": addr, "old": img[addr - B:addr - B + len(new)], "new": bytes(new), "what": what})

    def site(addr, fn, n, what):
        s = mt.XAsm(addr); fn(s); b = s.assemble()
        assert len(b) == n, (what, len(b), n)
        put(addr, b, what)
        return s

    sites = [
        site(RA_TEST + 10, lambda s: s.nop(), 2, "popup draw of the INFO layout row: the branch into its body is taken out"),
        site(RE_TEST + 10, lambda s: s.nop(), 2, "key handler of the INFO layout page: the branch into its body is taken out"),
        site(T_X_SITE, lambda s: s.li("R1", TITLE_X), 2, f"list draw: the title starts at x = {TITLE_X}"),
        site(T_BARS_SITE, lambda s: (s.link(0xC), s.call(L["title_ext"]), s.jump_s(0x60D54)), 10, "list draw: segments and the page's icon"),
        site(AB_BODY, lambda s: s.jump_l(L["about"]), 4, "about page draw -> the new page"),
        site(DISP_HEAD, lambda s: s.jump_l(L["wb_disp"]), 4, "dispatch chain: wb_disp first"),
        site(IB_ICON, lambda s: s.jump_l(L["wb_icon"]), 4, "Pro Max's icon routine: wb_icon first"),
        site(k["info_tail"], lambda s: s.jump_l(L["info_ext"]), 4, "INFO draw: its end -> info_ext"),
    ]
    for r in WB_REFS:
        put(r, struct.pack("<I", pos["wb_tab"]), "pointer to the white balance list -> the new list")
    what = {"RB": f"white balance list of {len(lay['wb_order'])}, palette, digits, texts", "OT": "(XLAB 16's about tables)",
            "OB": "(XLAB 16's about draw): the pages' icon pointers", "OL": "(head of XLAB 16's logo routine)",
            "RW": f"(the stock white balance list): QR code {qr!r}"}
    for room, (lo, hi, buf) in lay["rooms"].items():
        names = [n[2:] for n, a_ in sorted(pos.items(), key=lambda x: x[1]) if n.startswith("i_") and lo <= a_ < hi]
        put(lo, buf, f"data in {room} ({len(buf)} of {hi - lo} bytes): {what[room]}" + (f"; icons {', '.join(names)}" if names else ""))
    n = sum(__import__("m9_info_iso").verify(s) for s in sites)
    for lo, hi, a in regs:
        heads = [x for x in sorted(a.labels, key=a.labels.get) if x in ("blit", "getv", "title_ext", "about", "dots", "ie_num", "wb_disp", "wb_icon", "info_ext")
                 or x.startswith("i_")]
        put(lo, a.code, f"code at {lo:#x} ({len(a.code)} of {hi - lo} bytes): " + ", ".join(heads))
        n += mt._verify_code(a, a.listing)
    out[-1]["verified"] = n
    return out


def apply(img: bytes, version: str, wb_order=None, qr=None) -> bytes:
    out = bytearray(img)
    for p in patches(img, version, wb_order, qr):
        o = p["addr"] - B
        assert out[o:o + len(p["old"])] == p["old"]
        out[o:o + len(p["new"])] = p["new"]
    return bytes(out)


if __name__ == "__main__":
    image = Path(sys.argv[1]).read_bytes()
    for p in patches(image, sys.argv[2] if len(sys.argv) > 2 else "17"):
        print(f"{p['addr']:#x}: {len(p['new'])} bytes  {p['what']}" + (f"  [{p['verified']} instructions checked]" if "verified" in p else ""))
