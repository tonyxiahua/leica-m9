#!/usr/bin/env python3
"""Record an operation demo of an XLAB version in the emulator, for the support page on xlabfilm.com: every key
press and the screen it leads to. The result is a folder of 320x240 screens and steps.json; scripts/m9_demo_video.py
turns them into a video and a timeline (which key is down when, where each chapter starts).

Start state: camera on, no menu open, interface language --lang, white balance Auto, film look and grain off,
ISO 160, shutter dial on A. The emulator must have been started with M9_MCU_INFO=<file> (emu_lab/README.md).
It ends in the same state, with the MENU on its first page.

    python3 scripts/m9_emu_demo.py --mcu-info FILE --lang zh_s --out emu_lab/demo/xlab17/zh
    python3 scripts/m9_emu_demo.py --mcu-info FILE --lang zh_s --to en --out emu_lab/demo/xlab17/en   # switch first

Every move is read back from the screen (scripts/m9_emu_tabs.py); the recording stops when the screen is not what
the step expects, so a lost key press cannot end up in the video as something else.
"""
import argparse
import json
import struct
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))
from m9_emu_tabs import Tabs, red  # noqa: E402

BV, TV = 1622, 1792                  # the fake controller's answer: ISO 160, 1/125 s exposed right
P_COLOR, P_FILM, P_CAMERA, P_SERVICE, R_FIRMWARE = 1, 3, 7, 8, 3
WB_AUTO = 3                          # the white balance list opens on Auto: Daylight is three up (XLAB 17, 18, 19)


class Rec(Tabs):
    """Tabs that writes down every key press that changed the screen, and the screen it led to."""

    def __init__(self, port, out):
        super().__init__(port, out)
        self.events, self.on_air, self.chapter = [], False, None

    def grab(self):
        for _ in range(12):
            self.settle()
            im = self.frame()
            if im is not None:
                return im
            time.sleep(0.3)
        raise RuntimeError("no screen from the emulator")

    def commit(self):
        """the screen as it stands is what the last event led to"""
        if self.on_air and self.events and "file" not in self.events[-1]:
            ev = self.events[-1]
            ev["file"] = f"{len(self.events):03d}.png"
            self.grab().save(self.out / ev["file"])

    def event(self, key=None, what=None):
        self.events.append({"key": key, "what": what, "chapter": self.chapter})

    def press(self, name, tries=4):
        self.commit()
        ok = super().press(name, tries)
        if ok and self.on_air:
            self.event(key=name)
        return ok

    def act(self, what, do, wait):
        """something that is not a key on the back: the shutter dial, the light in front of the camera"""
        self.commit()
        do()
        time.sleep(wait)
        if self.on_air:
            self.event(what=what)

    def hold(self, seconds):
        """the screen the last event led to stays this long in the video"""
        if self.on_air and self.events:
            self.events[-1]["hold"] = seconds

    def start(self, chapter):
        self.commit()
        self.chapter = chapter
        if not self.on_air:                                  # the first screen of the video: before any key
            self.on_air = True
            self.event(what="start")
            self.commit()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--mcu-info", required=True, type=Path)
    ap.add_argument("--lang", required=True, help="the interface language now")
    ap.add_argument("--to", default=None, help="switch to this language first (and record in it)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    e = Rec(a.port, a.out)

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

    def popup():
        e.settle()
        im = e.frame()
        return im is not None and any(red(im.getpixel((x, y))) for x in range(166, 173) for y in range(4, 236, 2))

    def set_row():
        im = e.frame()
        ys = [y for y in range(0, 240) for x in (3, 5, 7) if red(im.getpixel((x, y)))]
        return None if not ys else int(sum(ys) / len(ys) // 40)

    def open_list():
        e.k("set"); time.sleep(1.2); e.settle()
        if e.black() or popup() or set_row() != 0:
            raise RuntimeError(f"the SET menu is not open on its first row (row {set_row()})")
        e.k("set"); time.sleep(1.0)
        if not popup():
            raise RuntimeError("the white balance list did not open")

    def choose():
        e.k("set"); time.sleep(1.2)
        if popup():
            raise RuntimeError("the list did not close")
        if set_row() != 0:
            raise RuntimeError("not on the white balance row any more")

    def pick(row, down):
        """MENU page: SET on a row opens its list, down, SET takes the entry"""
        e.to_row(row)
        page = e.look()[0]
        e.k("set"); time.sleep(0.8)
        e.k("down" if down > 0 else "up", abs(down))
        e.k("set"); time.sleep(0.8)
        e.must(page, row, "the list closed")

    meter(BV)
    if not e.black():
        raise RuntimeError("start with no menu open")

    # ---- not recorded: the language, and the MENU on its first page
    e.k("menu"); time.sleep(1.2)
    if a.to and a.to != a.lang:
        e.language(a.to, a.lang)
    e.to_page(P_COLOR); e.to_row(0)
    close_all()
    time.sleep(1.0)

    # ---- 1. the menu: eight pages, left and right change the page
    e.start("menu")
    e.hold(1.0)
    e.k("menu"); time.sleep(1.2)
    e.must(P_COLOR, 0, "MENU opened"); e.hold(1.4)
    for p in range(2, 9):
        e.to_page(p)
    e.hold(1.2)
    e.to_page(P_COLOR); e.hold(1.2)                          # right from the last page: the first again

    # ---- 2. film: a look and grain, each from its list
    e.start("film")
    e.to_page(P_FILM); e.hold(1.2)
    pick(0, 1); e.hold(1.0)                                  # Off, 5207, 800T
    pick(1, 1); e.hold(1.4)                                  # Off, weak, medium, heavy
    close_all(); e.hold(0.8)

    # ---- 3. white balance: SET, the list, Daylight is the first entry
    e.start("wb")
    open_list(); e.hold(1.2)
    e.k("up", WB_AUTO); e.hold(1.0)
    choose(); e.hold(1.4)
    close_all(); e.hold(0.8)

    # ---- 4. the INFO page: the settings that shape the picture, the exposure indicator in manual
    e.start("info")
    e.k("info"); time.sleep(1.8); e.hold(2.4)
    e.act("dial_m", lambda: e.ctl(op="dial", pos=7), 3.0); e.hold(1.8)
    e.act("under", lambda: meter(BV - 300), 2.0); e.hold(1.6)
    e.act("over", lambda: meter(BV + 300), 2.0); e.hold(1.6)
    e.act("right", lambda: meter(BV), 2.0); e.hold(1.8)
    e.k("info"); time.sleep(1.0); e.settle(); e.hold(0.8)
    if not e.black():
        raise RuntimeError("the INFO page did not close")

    # ---- 5. the about page: the MENU opens where it was left
    e.start("about")
    e.k("menu"); time.sleep(1.2)
    e.must(P_FILM, 1, "MENU reopened on the film page"); e.hold(1.2)
    e.to_page(P_SERVICE)
    e.to_row(R_FIRMWARE); e.hold(1.0)
    e.k("set"); time.sleep(1.2); e.settle(); e.hold(3.0)
    e.k("menu"); time.sleep(1.0)
    e.must(P_SERVICE, R_FIRMWARE, "about page closed"); e.hold(0.8)
    close_all(); e.hold(1.0)
    e.commit()
    e.on_air = False

    # ---- not recorded: back to the start state
    e.ctl(op="dial", pos=0); time.sleep(3.0)
    e.k("menu"); time.sleep(1.2)
    e.to_page(P_FILM)
    pick(1, -1)
    pick(0, -1)
    e.to_page(P_COLOR); e.to_row(0)
    close_all()
    open_list()
    e.k("down", WB_AUTO)
    choose()
    close_all()

    (e.out / "steps.json").write_text(json.dumps({"lang": a.to or a.lang, "events": e.events}, indent=1) + "\n")
    print(len(e.events), "events ->", e.out / "steps.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
