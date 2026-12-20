#!/usr/bin/env python3
"""Exposure indicator > o < on the INFO page (manual exposure), as in the viewfinder (XLAB 12).

What the camera does on its own (read from the programs, see PROJECT_HANDOFF.md, 2026-12-13/14):
  * The top-cover controller lights the viewfinder's > o < from
        d = 1280 + Tv - Sv - Bv + comp          (units of 1/256 stop; controller 0xc5088)
    Tv: the shutter speed in use (the dial, in manual), Sv: the ISO, Bv: the metered brightness,
    comp: the exposure compensation. d > 0: the shutter is too fast (under-exposure).
  * The main processor can ask for Bv and Tv at any time with controller command 33, as the stock
    "Body Debug Data" service page does from the UI thread (ioctl 0x4001 -> body_cmd33_read_info
    0x3eebc). It knows Sv and comp itself: they are the values it sent the controller (ISO table
    0xe99ec, compensation table 0xe5170, indices in the user profile at +0x80 / +0x84).

What this adds (BF547 only; the controller's program is not touched):
  region 1, the unused part of the region that already holds iso_fmt (0x50fb4..0x51140):
       hook(widget, event, a, b)     the INFO page's event method (table slot 0xfcd18): a tick -> meter_tick,
                                     everything else -> Pro Max's method 0x27340 as before
       meter_tick, meter_draw, four state words
  region 2, the unused rest of the never-called second copy of the root screen constructor
  (0x4a8b0..0x4aa00; Pro Max's own code ends at 0x4a8b0, tools/deadcode.py SPARE region A):
       meter_full(widget)                 called by the INFO draw routine in manual exposure
                                          (m9_info_dots variant "4m")
       meter_read()                       ask the controller, work out d -> which symbols are lit
       the three dot symbols

When it draws: only while the shutter text starts with "M ", which is manual exposure ("M 1/125s",
"M 8s"; the page then leaves the "M" out: the indicator stands for it); "A ...", "Bulb" and "---"
draw nothing. Auto ISO draws the three symbols unlit and does not ask the controller (the ISO it
would pick is not known here). Lit = red, unlit = dark grey:
        d >= +192       >          (under by 3/4 stop or more)
   +64 <= d < +192      > o
   -64 <  d < +64         o
  -192 <  d <= -64        o <
        d <= -192           <      (over by 3/4 stop or more)
The controller cross-fades the LEDs over the same range (dot gone at one stop).

How it refreshes: the controller sends nothing when the light changes in manual mode, so the page
keeps itself going with ticks: UI event 0x15 with a value of 0x10000 or more. Event 0x15 is the one
the INFO page already listens to (stock values 0..3: card and shutter news); its other listener,
the message box (0x41374), acts on 1 and 3 only, and the root screen passes it on unseen. (A new
event number is not possible: the table of 50 listeners is full; the emulator shows 20 refused
registrations in the unchanged program.) A full draw starts a chain of ticks unless one ran within
the last second. A tick sleeps TICK system ticks (10 ms each); every EVERY-th tick asks the meter
and, if the verdict changed, redraws the three symbols (same pixels, only the colour changes: no
flicker) between the canvas's begin and end calls, as the root screen does around every paint
(0x48a80; outside them the canvas has no valid address), and posts the next tick. A tick ends its
chain when the page is not visible (menu, ISO grid, playback, page closed: checked in the
emulator), when the mode is no longer manual, or when its number is not the current chain's (so
two chains never run side by side). The auto power-off timer is restarted by the power manager
only (0x72c0c: keys, release, controller activity messages); these events and the meter request
do not reach it, so auto power off is as before.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import m9_info_grid as G  # noqa: E402
import m9_info_iso as ISO  # noqa: E402
from m9_info_grid import A, B, FILLR, SHUTTER  # noqa: E402

R1, R1_END = 0x50FB4, ISO.AREA_END           # behind iso_fmt (136 bytes from 0x50f2c)
R2, R2_END = 0x4A8B0, 0x4AA00                # rest of uiroot_ctor_dup behind Pro Max's fp_erase
R2_STOCK_SHA = "7101de8f"                    # SHA-256 (first 8 digits) of the stock bytes the region must still hold
R2_AFTER_FP_ERASE = True                     # region 2 starts right behind Pro Max's fp_erase (v1.0 / v1.2); not on v1.3
SLOT, STOCK_EVENT = 0xFCD18, 0x27340        # INFO page event method: Pro Max wrapper of infoscr_on_event
ACQ, ACQ_IOCTL, REQ_INFO = 0xE2F68, 0x34E20, 0x4001
SETTINGS, PROFILE, REC, ISO_OFF, COMP_OFF = ISO.SETTINGS, ISO.PROFILE, ISO.REC, ISO.ISO_OFF, 0x84
ISO_TAB, COMP_TAB = 0xE99EC, 0xE5170        # 17 entries of 16 bytes, Sv << 8 at +4; 19 signed words, 1/256 stop
POST = 0x5326C                              # ui_post_event(id, a, b)
DELAY, NOW = 0xC0030, 0xC0064               # cyg_thread_delay(ticks lo, hi); cyg_current_time() -> R0 (low word)
VISIBLE = 0x57800                           # widget_is_visible(w)
EVT, TICK_A = 0x15, 0x10000                 # the tick: UI event 0x15 with a value a >= 0x10000 (stock: a = 0..3)
K = 1280
TICK, EVERY, ALIVE = 4, 4, 100              # 40 ms a tick, the meter every 4th (6 times a second); chain alive: 1 s
MX, MY, PITCH = G.X0 + 8, 44, 3             # as in the design sheet: left of the shutter value, under the label
RED, DIM = G.rgb("#e20613"), G.rgb("#3a3a40")
GLYPHS = [(0, "10000 11000 11100 11110 11100 11000 10000"),      # x offset, 7 rows of 5 dots
          (20, "01110 11111 11111 11111 11111 11111 01110"),
          (43, "00010 00110 01110 11110 01110 00110 00010")]
OUT = 0x3C                                  # body_cmd33_read_info's result: Bv << 8 at +4, Tv << 8 at +0x24
GEN, LAST, PHASE, MASK = 0, 4, 8, 12        # state words: chain number (| TICK_A), time of its last tick
                                            # (0: none), tick counter, the symbols as drawn (bit 0 > 1 o 2 <)


def manual(a: A, ptr: str, no: str) -> None:
    """jump to no unless the shutter text at ptr starts with "M " (uses R0, R1)"""
    a.ldb("R0", ptr, 0); a.li("R1", ord("M")); a.cmp("R0", "==", "R1"); a.if_cc(no, neg=True)
    a.ldb("R0", ptr, 1); a.li("R1", 0x20); a.cmp("R0", "==", "R1"); a.if_cc(no, neg=True)


def code1(lab: dict) -> A:
    """region 1: hook, meter_tick, meter_draw, state"""
    a = A(R1)
    # ---------------------------------------------- hook(R0 widget, R1 event, R2 a, stack b): event method
    a.label("hook")
    a.li("R3", EVT); a.cmp("R1", "==", "R3"); a.if_cc("h_stock", neg=True)
    a.mov("R3", "R2"); a.lsr("R3", 16); a.cmp("R3", "==", 0); a.if_cc("meter_tick", neg=True)
    a.label("h_stock")
    a.jump_l(STOCK_EVENT)

    # ---------------------------------------------- meter_tick(R0 widget, R2 chain number): one self-posted tick
    a.label("meter_tick")
    a.push(None, 3); a.link(0xC)
    a.mov("P5", "R0"); a.la("P4", "state")
    a.ld32("R0", "P4", GEN); a.cmp("R0", "==", "R2"); a.if_cc("mt_out", neg=True)     # an older chain: let it end
    a.mov("R0", "P5"); a.call(VISIBLE); a.cmp("R0", "==", 0); a.if_cc("mt_stop")
    a.mov("R0", "P5"); a.li("R1", SHUTTER); a.add("R0", "R0", "R1"); a.mov("P2", "R0"); manual(a, "P2", "mt_stop")
    a.li("R0", TICK); a.li("R1", 0); a.call(DELAY)
    a.call(NOW); a.li("R1", 1); a.or_("R0", "R0", "R1"); a.st32("P4", LAST, "R0")
    a.ld32("R0", "P4", PHASE); a.add7("R0", 1); a.st32("P4", PHASE, "R0")
    a.li("R1", EVERY - 1); a.and_("R0", "R0", "R1"); a.cmp("R0", "==", 0); a.if_cc("mt_post", neg=True)
    a.call(lab.get("meter_read", R2))
    a.ld32("R1", "P4", MASK); a.cmp("R0", "==", "R1"); a.if_cc("mt_post")             # nothing to change
    a.st32("P4", MASK, "R0")
    # drawing outside the page's own paint: as the root screen does around a paint (0x48a80), canvas begin
    # (method +0x20: lock, frame buffer address) and end (+0x24, 1: push the frame, unlock). Without them
    # the canvas has no valid address (0x400a8 poisons it after each paint).
    a.li("P2", G.CANVAS); a.ld32("P3", "P2", 0)
    a.mov("R0", "P3"); a.ld32("P2", "P3", 0); a.ld32("P2", "P2", 0x20); a.call_p("P2")
    a.ld32("R0", "P4", MASK); a.call("meter_draw")
    a.mov("R0", "P3"); a.li("R1", 1); a.ld32("P2", "P3", 0); a.ld32("P2", "P2", 0x24); a.call_p("P2")
    a.label("mt_post")
    a.li("R0", EVT); a.ld32("R1", "P4", GEN); a.li("R2", 0); a.call(POST)
    a.jump_s("mt_out")
    a.label("mt_stop")
    a.li("R0", 0); a.st32("P4", LAST, "R0")
    a.label("mt_out")
    a.li("R0", 0)
    a.unlink(); a.pop(None, 3); a.rts()

    # ---------------------------------------------- meter_draw(R0 mask): the three symbols, lit red / unlit grey
    a.label("meter_draw")
    a.push(4, 3); a.link(0x18)               # FP-4 x of the symbol, FP-8 symbols left, FP-0xc rows left
    a.mov("R7", "R0"); a.li("P5", lab.get("glyphs", R2))
    a.li("R0", len(GLYPHS)); a.st32("FP", -8, "R0")
    a.label("md_g")
    a.li("R4", DIM); a.btst("R7", 0); a.if_cc("md_dim", neg=True)
    a.li("R4", RED)
    a.label("md_dim")
    a.lsr("R7", 1)
    a.ldb("R0", "P5", 0); a.add7("P5", 1); a.add7("R0", MX); a.st32("FP", -4, "R0")
    a.li("P3", MY); a.li("R0", 7); a.st32("FP", -0xC, "R0")
    a.label("md_row")
    a.ldb("R6", "P5", 0); a.add7("P5", 1); a.ld32("R5", "FP", -4); a.li("P4", 5)
    a.label("md_col")
    a.btst("R6", 4); a.if_cc("md_skip", neg=True)
    a.mov("R0", "R5"); a.mov("R1", "P3"); a.li("R2", PITCH - 1); a.li("R3", PITCH - 1); a.call(FILLR)
    a.label("md_skip")
    a.shl("R6", 1); a.add7("R5", PITCH); a.add7("P4", -1)
    a.cmp("P4", "==", 0); a.if_cc("md_col", neg=True)
    a.add7("P3", PITCH)
    a.ld32("R0", "FP", -0xC); a.add7("R0", -1); a.st32("FP", -0xC, "R0"); a.cmp("R0", "==", 0); a.if_cc("md_row", neg=True)
    a.ld32("R0", "FP", -8); a.add7("R0", -1); a.st32("FP", -8, "R0"); a.cmp("R0", "==", 0); a.if_cc("md_g", neg=True)
    a.unlink(); a.pop(4, 3); a.rts()

    a.align(4)
    a.label("state"); a.data(bytes(16))                      # variables (GEN, LAST, PHASE, MASK)
    a.label("end1")
    return a


def code2(lab: dict) -> A:
    """region 2: meter_full, meter_read, symbols"""
    a = A(R2)
    state, draw = lab.get("state", R1), lab.get("meter_draw", R1)
    # ---------------------------------------------- meter_full(R0 widget): from the draw routine, manual exposure
    a.label("meter_full")
    a.push(None, 4); a.link(0xC)
    a.mov("P5", "R0"); a.li("P4", state)
    a.call("meter_read"); a.st32("P4", MASK, "R0"); a.call(draw)
    a.call(NOW); a.mov("R2", "R0")
    a.ld32("R1", "P4", LAST); a.cmp("R1", "==", 0); a.if_cc("mf_start")
    a.sub("R0", "R0", "R1"); a.li("R1", ALIVE); a.cmp("R0", "<u", "R1"); a.if_cc("mf_out")   # a chain is running
    a.label("mf_start")
    a.li("R1", 1); a.or_("R2", "R2", "R1"); a.st32("P4", LAST, "R2")
    a.ld32("R1", "P4", GEN); a.add7("R1", 1); a.li("R0", TICK_A); a.or_("R1", "R1", "R0"); a.st32("P4", GEN, "R1")
    a.li("R0", EVT); a.li("R2", 0); a.call(POST)
    a.label("mf_out")
    a.unlink(); a.pop(None, 4); a.rts()

    # ---------------------------------------------- meter_read() -> R0 = symbols to light (bit 0 > 1 o 2 <):
    #                                                asks the controller and works out d
    a.label("meter_read")
    a.push(None, 4); a.link(0x14 + OUT)      # result FP-0x3c..-1; SP+0xc, SP+0x10: stack arguments
    a.li("P4", SETTINGS); a.ld32("P2", "P4", 0)                             # P5 = the profile in use
    a.ld32("R0", "P2", PROFILE); a.li("R1", REC); a.mul("R0", "R1"); a.mov("P1", "R0"); a.add("P5", "P1", "P2")
    a.ld32("R0", "P5", ISO_OFF); a.li("R1", 16); a.cmp("R0", "<=u", "R1"); a.if_cc("ms_none", neg=True)   # auto ISO
    a.li("R0", 0); a.st32("SP", 0xC, "R0")
    a.mov("R0", "FP"); a.add7("R0", -OUT); a.st32("SP", 0x10, "R0")
    a.ld32("R0", "P4", ACQ - SETTINGS); a.li("R1", REQ_INFO); a.li("R2", 0); a.call(ACQ_IOCTL)
    a.cmp("R0", "<", 0); a.if_cc("ms_none")
    a.ld32("R0", "P5", ISO_OFF)
    a.shl("R0", 4); a.mov("P1", "R0"); a.li("P0", ISO_TAB); a.add("P0", "P0", "P1")
    a.ld32("R2", "P0", 4); a.asr("R2", 8)                                   # Sv
    a.li("R3", 0)
    a.ld32("R0", "P5", COMP_OFF); a.li("R1", 18); a.cmp("R0", "<=u", "R1"); a.if_cc("ms_nocomp", neg=True)
    a.shl("R0", 1); a.mov("P1", "R0"); a.li("P0", COMP_TAB); a.add("P0", "P0", "P1")
    a.ldw("R3", "P0", 0, signed=True)                                       # comp
    a.label("ms_nocomp")
    a.ld32("R0", "FP", -OUT + 0x24); a.asr("R0", 8)                         # Tv
    a.ld32("R1", "FP", -OUT + 4); a.asr("R1", 8)                            # Bv
    a.sub("R0", "R0", "R2"); a.sub("R0", "R0", "R1"); a.add("R0", "R0", "R3")
    a.li("R1", K); a.add("R0", "R0", "R1")                                  # d
    a.li("R2", 0)                                                           # bit 0 >, bit 1 o, bit 2 <
    a.li("R1", 64); a.cmp("R0", "<", "R1"); a.if_cc("ms_a")
    a.li("R2", 1)
    a.label("ms_a")
    a.li("R1", -64); a.cmp("R0", "<=", "R1"); a.if_cc("ms_b", neg=True)
    a.li("R2", 4)
    a.label("ms_b")
    a.li("R1", 192); a.cmp("R0", "<", "R1"); a.if_cc("ms_c", neg=True)
    a.li("R1", -192); a.cmp("R0", "<=", "R1"); a.if_cc("ms_c")
    a.li("R1", 2); a.or_("R2", "R2", "R1")
    a.label("ms_c")
    a.mov("R0", "R2")
    a.jump_s("ms_out")
    a.label("ms_none")
    a.li("R0", 0)
    a.label("ms_out")
    a.unlink(); a.pop(None, 4); a.rts()

    a.label("glyphs")
    for x, rows in GLYPHS:
        a.data(bytes([x] + [int(r, 2) for r in rows.split()]))
    a.label("end2")
    return a


def code() -> tuple[A, A]:
    lab: dict = {}
    for _ in range(4):
        a1, a2 = code1(lab), code2(lab)
        a1.assemble(); a2.assemble()
        new = {**a1.labels, **a2.labels}
        if new == lab:
            return a1, a2
        lab = new
    raise AssertionError("the meter code does not settle")


METER_FULL = R2                             # m9_info_dots calls this address


def check_base(img: bytes) -> None:
    import hashlib
    assert struct.unpack_from("<I", img, SLOT - B)[0] == STOCK_EVENT, "INFO event method slot is not Pro Max's"
    assert img[STOCK_EVENT - B:STOCK_EVENT - B + 6] == bytes.fromhex("c504" "00e80400"), "Pro Max event method moved"
    assert img[ACQ_IOCTL - B:ACQ_IOCTL - B + 4] == bytes.fromhex("23e1ed78"), "acq_body_ioctl is not where expected"
    assert img[0x3EEBC - B + 6:0x3EEBC - B + 6 + 2] == bytes.fromhex("3830"), "body_cmd33_read_info moved"
    assert struct.unpack_from("<I", img, 0xE5AA8 - B + 4 * (EVT - 3))[0] == 0x41A5A, "message box event table moved"
    assert img[0x41374 - B:0x41374 - B + 14] == bytes.fromhex("fc05" "190c" "00e80300" "2832" "3c18" "090c"), \
        "the message box no longer ignores event 0x15 values other than 1 and 3"
    assert struct.unpack_from("<I", img, 0xE8A38 - B + 4 * (EVT - 5))[0] == 0x48F72, "root screen event table moved"
    assert img[0x5326C - B + 0x28:0x5326C - B + 0x2C] == bytes.fromhex("20e1204e"), "ui_post_event moved"
    assert struct.unpack_from("<4i", img, ISO_TAB - B + 16 * 4) == (160, 1450 << 8, 1, 4), "ISO table moved"
    assert struct.unpack_from("<19h", img, COMP_TAB - B)[::9] == (-768, 0, 768), "compensation table moved"
    assert ISO.ORG + len(ISO.code().assemble()) <= R1, "iso_fmt reaches into the meter code"
    if R2_AFTER_FP_ERASE:
        assert img[R2 - 2 - B:R2 - B] == bytes.fromhex("1000"), "Pro Max's fp_erase does not end with RTS at 0x4a8ae"
    assert hashlib.sha256(img[R2 - B:R2_END - B]).hexdigest()[:8] == R2_STOCK_SHA, "region 2 is not the stock dead code"
    # nothing outside region 2 jumps or points into it
    for o in range(0, len(img) - 3, 2):
        pc = B + o
        if R2 <= pc < R2_END:
            continue
        w0, w1 = struct.unpack_from("<HH", img, o)
        if w0 & 0xFF00 in (0xE200, 0xE300):
            off = ((w0 & 0xFF) << 16) | w1
            t = pc + (off - (1 << 24) if off & 0x800000 else off) * 2
            assert not R2 <= t < R2_END, f"{pc:#x} jumps into region 2 ({t:#x})"
        v = struct.unpack_from("<I", img, o)[0]
        assert not R2 <= v < R2_END, f"{pc:#x} holds an address in region 2 ({v:#x})"


def patches(img: bytes) -> list[dict]:
    check_base(img)
    a1, a2 = code(); b1, b2 = a1.assemble(), a2.assemble()
    assert a2.labels["meter_full"] == METER_FULL
    assert R1 + len(b1) <= R1_END, f"region 1: {len(b1)} bytes, room for {R1_END - R1}"
    assert R2 + len(b2) <= R2_END, f"region 2: {len(b2)} bytes, room for {R2_END - R2}"
    n1, n2 = ISO.verify(a1), ISO.verify(a2)
    return [
        {"addr": R1, "old": img[R1 - B:R1 - B + len(b1)], "new": b1, "verified": n1,
         "what": f"exposure indicator, region 1: event hook, tick, drawing, {len(b1)} bytes of {R1_END - R1} "
                 f"(the last 16 bytes are its variables)"},
        {"addr": R2, "old": img[R2 - B:R2 - B + len(b2)], "new": b2, "verified": n2,
         "what": f"exposure indicator, region 2: meter read, deviation, symbols, {len(b2)} bytes of {R2_END - R2}"},
        {"addr": SLOT, "old": struct.pack("<I", STOCK_EVENT), "new": struct.pack("<I", a1.labels["hook"]),
         "what": f"INFO page event method: Pro Max wrapper {STOCK_EVENT:#x} -> hook {a1.labels['hook']:#x}"},
    ]


def apply(img: bytes) -> bytes:
    out = bytearray(img)
    for p in patches(img):
        o = p["addr"] - B
        assert out[o:o + len(p["old"])] == p["old"]
        out[o:o + len(p["new"])] = p["new"]
    return bytes(out)


if __name__ == "__main__":
    a1, a2 = code()
    for a, lo, hi in ((a1, R1, R1_END), (a2, R2, R2_END)):
        n = len(a.assemble())
        print(f"{lo:#x}..{lo + n:#x}: {n} bytes, room for {hi - lo}; {ISO.verify(a)} instructions verified")
        for k, v in sorted(a.labels.items(), key=lambda kv: kv[1]):
            if k in ("hook", "meter_tick", "meter_draw", "glyphs", "state", "meter_full", "meter_read"):
                print(f"  {k:11s} {v:#x}")
