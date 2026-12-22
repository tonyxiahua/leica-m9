#!/usr/bin/env python3
"""XLAB 17 in the emulator: the white balance list (order, every entry but "Manual" chosen once, what the SET menu row and the
INFO page then show), the Kelvin editor, the INFO page with film look, grain and a four-digit ISO, auto ISO, manual
exposure. Start state: camera on, no menu open, interface zh_s (any language works; names are not read), white
balance Auto, film look and grain off, ISO 160, SET menu cursor on its first row. It ends in the same state.

    python3 scripts/m9_emu_v17.py --mcu-info FILE --out emu_lab/shots/v17_wb
    python3 scripts/m9_emu_v17.py --xlab 18 --mcu-info FILE --out emu_lab/shots/v18_wb     # XLAB 18's list (no "3100 K")

The script cannot read the list's scroll position from the screen, so it counts key presses; look at the sheets it
prints the names of (scripts/m9_emu_sheet.py) to see that every entry was the one meant.
"""
import argparse
import struct
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))
from m9_emu_tabs import Tabs, red  # noqa: E402

NAMES = ["daylight", "3100k", "kelvin", "auto", "tungsten", "fluo1", "fluo2", "flash", "cloudy", "shade", "manual"]
NAMES18 = ["daylight", "tungsten", "kelvin", "auto", "fluo1", "fluo2", "flash", "cloudy", "shade", "manual"]
I_PRESET, I_KELVIN, I_AUTO = 1, 2, 3
K_3100, K_N = 11, 63                 # position of 3100 K in the Kelvin list; its length
BV, TV = 1622, 1792                  # the fake controller's answer: ISO 160, 1/125 s exposed right
ISO_COLS = 3                         # the ISO grid: Auto, PULL 80, 160 / 200 ... / 1600, 2000, 2500
P_FILM = 3


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--mcu-info", required=True, type=Path)
    ap.add_argument("--out", required=True)
    ap.add_argument("--from-kelvin", type=int, default=None, metavar="ENTRY",
                    help="skip the list and the presets; the white balance is on this entry of the list (0 = Daylight)")
    ap.add_argument("--xlab", type=int, default=17, choices=(17, 18), help="which list the firmware has")
    a = ap.parse_args()
    names = NAMES if a.xlab == 17 else NAMES18
    N, preset = len(names), I_PRESET if a.xlab == 17 else None
    e = Tabs(a.port, a.out)
    shots = {}

    def shot(group, name):
        e.settle()
        e.shot(name)
        shots.setdefault(group, []).append(str(Path(a.out) / f"{name}.png"))

    def meter(bv, tv=TV, mode=1):
        d = bytearray(27)
        struct.pack_into("<h", d, 2, bv)
        d[13] = mode
        struct.pack_into("<h", d, 14, tv)
        a.mcu_info.write_text(d.hex())

    def close_all():
        for _ in range(4):
            if e.black():
                return
            e.k("menu"); time.sleep(1.0); e.settle()
        raise RuntimeError("the menus did not close")

    def info(group, name):
        e.k("info"); time.sleep(1.8); shot(group, name)
        e.k("info"); time.sleep(1.0); e.settle()
        if not e.black():
            raise RuntimeError("the INFO page did not close")

    def popup():
        """the list is open: its cursor mark is a red bar at the popup's left edge (x = 166..172 of 320)"""
        e.settle()
        im = e.frame()
        return im is not None and any(red(im.getpixel((x, y))) for x in range(166, 173) for y in range(4, 236, 2))

    def set_row():
        """row of the SET menu the cursor is on (its red bar is at the left edge), None when there is none"""
        im = e.frame()
        ys = [y for y in range(0, 240) for x in (3, 5, 7) if red(im.getpixel((x, y)))]
        return None if not ys else int(sum(ys) / len(ys) // 40)

    def open_list():
        """SET menu, then the white balance list. Every step is checked on the screen: a key press that comes while
        the camera is still drawing is lost, and counting on it once changed other settings instead."""
        e.k("set"); time.sleep(1.2); e.settle()             # the SET menu, cursor on white balance
        if e.black() or popup() or set_row() != 0:
            raise RuntimeError(f"the SET menu is not open on its first row (row {set_row()})")
        for _ in range(3):
            e.k("set"); time.sleep(1.0)                     # its list, cursor on the current entry
            if popup():
                return
        raise RuntimeError("the white balance list did not open")

    def choose():
        e.k("set"); time.sleep(1.2)
        if popup():
            raise RuntimeError("the list did not close")
        if set_row() != 0:
            raise RuntimeError("not on the white balance row any more")

    def iso(steps):
        """hold ISO, move by steps in the grid (positive: right / down), let go; the grid goes by itself"""
        e.ctl(op="key", name="key_t", down=True); time.sleep(1.0)
        rows, cols = divmod(abs(steps), ISO_COLS)
        for key, n in (("down" if steps > 0 else "up", rows), ("right" if steps > 0 else "left", cols)):
            for _ in range(n):
                e.key(key)
        time.sleep(0.6)
        e.ctl(op="key", name="key_t", down=False)
        for _ in range(12):
            time.sleep(0.5)
            if e.black():
                return
        e.k("info"); time.sleep(1.0); e.settle()             # still up: INFO puts it away
        if not e.black():
            raise RuntimeError("the ISO grid did not close")

    meter(BV)
    if not e.black():
        raise RuntimeError("start with no menu open")

    # ---- the list itself: three screens show its eleven entries
    cur = I_AUTO if a.from_kelvin is None else a.from_kelvin
    if a.from_kelvin is None:
        open_list(); shot("list", "l1_open_on_auto")
        e.k("down", 4); shot("list", "l2_down4")
        e.k("down", 4); shot("list", "l3_down8")             # 3 + 8 = 11: round once, cursor on Daylight
        e.k("menu"); time.sleep(0.8)
        close_all()

    # ---- every entry chosen once (the Kelvin editor last), then Auto again. Not "Manual": the camera then asks for
    # a picture of a white surface and waits for it, and the emulator has no sensor (only switching off ends it)
    for i in [j for j in range(N - 1) if j not in (I_KELVIN, I_AUTO)] if a.from_kelvin is None else []:
        open_list()
        e.k("down", (i - cur) % N)
        choose()
        shot("set", f"s{i:02d}_{names[i]}")
        close_all()
        info("info", f"i{i:02d}_{names[i]}")
        cur = I_KELVIN if i == preset else i               # stored as Kelvin: the list opens on "Kelvin setting" next time
    open_list()
    if cur == I_KELVIN:
        raise RuntimeError("unexpected")
    e.k("down", (I_KELVIN - cur) % N)
    e.k("set"); time.sleep(1.2); shot("kelvin", "k1_editor")  # XLAB 17: still 3100 K from the preset
    e.k("down", K_3100 + 1 if a.xlab == 17 else 3); shot("kelvin", "k2_highest")   # XLAB 17: to 2000 K, one more wraps to the highest
    e.k("set"); time.sleep(1.2); shot("kelvin", "k3_set_row")
    close_all()
    cur = I_KELVIN
    info("kelvin", "k4_info")

    # ---- film look 800T, grain weak, ISO 2500: the widest line the INFO page can get
    e.k("menu"); time.sleep(1.2)
    e.to_page(P_FILM)
    e.k("set"); time.sleep(0.8); e.k("down", 2); e.k("set"); time.sleep(0.8)      # Off, 5207, 800T
    e.to_row(1)
    e.k("set"); time.sleep(0.8); e.k("down", 1); e.k("set"); time.sleep(0.8)      # Off, weak, medium, heavy
    shot("film", "f1_film_page")
    close_all()
    iso(12)                                                  # 160 is the third field, 2500 the fifteenth
    info("film", "f2_info_widest")
    iso(-14)                                                 # the first field: auto ISO
    info("film", "f3_info_auto_iso")
    e.ctl(op="dial", pos=7); time.sleep(3)
    e.k("info"); time.sleep(1.8); shot("film", "f4_info_manual")
    meter(BV - 300); time.sleep(2); shot("film", "f5_info_manual_under")
    meter(BV); e.ctl(op="dial", pos=0); time.sleep(3)
    e.k("info"); time.sleep(1.0); e.settle()

    # ---- back to the start state
    iso(2)                                                   # ISO 160
    e.k("menu"); time.sleep(1.2)
    e.must(P_FILM, 1, "MENU reopened on the film page")
    e.k("set"); time.sleep(0.8); e.k("up", 1); e.k("set"); time.sleep(0.8)
    e.to_row(0)
    e.k("set"); time.sleep(0.8); e.k("up", 2); e.k("set"); time.sleep(0.8)
    shot("film", "f6_film_page_off")
    e.to_page(1)
    close_all()
    open_list()
    e.k("down", (I_AUTO - cur) % N)
    choose(); shot("set", "s03_auto")
    close_all()
    info("info", "i03_auto")
    for g, files in shots.items():
        print(g, " ".join(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
