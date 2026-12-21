#!/usr/bin/env python3
"""Walk the category pages of XLAB 16 / 17's MENU (scripts/m9_menu_tabs.py) in the emulator and save the screens.
Every move is read back from the screen (which page mark is red, which row has the cursor bar); the walk
stops instead of pressing on when the screen is not what it expects.

Start state: MENU open on any page, interface language given by --lang.
    python3 scripts/m9_emu_tabs.py --lang zh_s --out emu_lab/shots/v16 langs en de fr ...   # every page per language
    python3 scripts/m9_emu_tabs.py --lang en --out emu_lab/shots/v16 rows                   # SET on every row, MENU back
    python3 scripts/m9_emu_tabs.py --lang en --out emu_lab/shots/v16 keys                   # wrap-around, memory
"""
import argparse
import time

from m9_emu_drive import Emu

LANGS = ["en", "de", "fr", "it", "es", "jp", "zh", "zh_s", "ru"]
NP = 8
ROWS = [6, 4, 3, 5, 4, 6, 5, 4]            # rows of the pages in the normal user profile
BAR_X, BAR_PITCH, BAR_Y = 186, 16, 15      # page marks in the title line
ROW_Y, ROW_H = 32, 34
P_COLOR, P_CAMERA, P_SERVICE = 1, 7, 8
R_LANGUAGE, R_PIXMAP, R_FIRMWARE = 4, 1, 3


def red(p):
    return p[0] > 150 and p[1] < 70 and p[2] < 70


class Tabs(Emu):
    def look(self):
        """(page 1..8 or None, cursor row or None) as the screen shows them"""
        for _ in range(10):
            self.settle()
            im = self.frame()
            if im is not None:
                break
            time.sleep(0.3)
        marks = [i + 1 for i in range(NP) if red(im.getpixel((BAR_X + i * BAR_PITCH + 6, BAR_Y)))]
        ys = [y for y in range(ROW_Y, 240) for x in (3, 5, 7) if red(im.getpixel((x, y)))]
        row = None if not ys else int((sum(ys) / len(ys) - ROW_Y) // ROW_H)
        return (marks[0] if len(marks) == 1 else None), row

    def must(self, page=None, row=None, what=""):
        for _ in range(8):
            got = self.look()
            if (page is None or got[0] == page) and (row is None or got[1] == row):
                return got
            time.sleep(0.4)
        raise RuntimeError(f"{what}: page {got[0]} row {got[1]}, expected page {page} row {row}")

    def step(self, key, want):
        """press key until look() gives want = (page, row); a None in want is not compared"""
        ok = lambda got: all(w is None or w == g for w, g in zip(want, got))
        start = self.look()
        for _ in range(6):
            self.press(key, tries=1)
            got, odd = start, 0
            for _ in range(14):
                got = self.look()
                if ok(got):
                    return got
                if got == start:                           # the press was dropped: press again
                    break
                if None in got:                            # caught in the middle of a redraw: look again
                    time.sleep(0.3)
                    continue
                odd += 1
                if odd >= 3:                               # somewhere else for good: stop instead of pressing on
                    raise RuntimeError(f"{key}: page {got[0]} row {got[1]}, expected {want} (was {start})")
                time.sleep(0.3)
            else:
                raise RuntimeError(f"{key}: page {got[0]} row {got[1]}, expected {want} (was {start})")
        raise RuntimeError(f"{key}: no effect after 6 presses (still {start})")

    def to_page(self, n):
        page, _row = self.must(what="to_page")
        if page is None:
            raise RuntimeError("the MENU is not on screen")
        d = (n - page) % NP
        key, k = ("right", d) if d <= NP - d else ("left", NP - d)
        for _ in range(k):
            page = page % NP + 1 if key == "right" else (page - 2) % NP + 1
            self.step(key, (page, 0))                      # a new page always starts on its first row
        return n

    def to_row(self, r):
        page, row = self.must(what="to_row")
        while row != r:
            key = "down" if r > row else "up"
            row += 1 if r > row else -1
            self.step(key, (page, row))

    def k(self, name, n=1):
        for _ in range(n):
            if not self.press(name):
                print(f"  ! {name}: the screen did not change", flush=True)

    def black(self):
        im = self.frame()
        return im is None or im.convert("L").getextrema()[1] < 8

    def inline_edit(self):
        im = self.frame()
        return any(red(im.getpixel((x, y))) for x in (316, 317, 318, 319) for y in range(ROW_Y, 240, 2))

    # ---- walks ---------------------------------------------------------------------------------
    def language(self, lang, now):
        self.to_page(P_CAMERA)
        self.to_row(R_LANGUAGE)
        self.k("set")
        d = LANGS.index(lang) - LANGS.index(now)
        self.k("down" if d > 0 else "up", abs(d))
        self.k("set")
        time.sleep(3.0)                                    # the new language is loaded, the menu redrawn late
        self.settle(quiet=1.5, limit=10.0)
        self.must(P_CAMERA, R_LANGUAGE, f"after switching to {lang}")

    def walk(self, lang, wb_list=False):
        s = lambda name: self.shot(f"{lang}_{name}")
        for p in range(1, NP + 1):                         # all pages, to the right, from the camera page round
            self.to_page(p)
            s(f"p{p}")
        self.to_page(P_COLOR)
        self.k("set"); time.sleep(0.8); s("q1_saturation_popup"); self.k("set"); time.sleep(0.6)
        self.must(P_COLOR, 0, "saturation popup closed")
        self.to_row(1)
        self.k("set"); time.sleep(0.8); s("q2_contrast_popup"); self.k("set"); time.sleep(0.6)
        self.must(P_COLOR, 1, "contrast popup closed")
        self.to_page(P_SERVICE)
        self.to_row(R_FIRMWARE)
        self.k("set"); time.sleep(1.2); self.settle(); s("q3_about")
        self.k("menu"); time.sleep(1.0)
        self.must(P_SERVICE, R_FIRMWARE, "about page closed")
        self.to_row(R_PIXMAP)
        self.k("set")
        self.k("right" if self.inline_edit() else "down")
        self.k("set")
        time.sleep(2.5); self.settle(); s("q4_pixmap_prompt")
        self.k("set"); self.settle()
        self.must(P_SERVICE, R_PIXMAP, "pixel mapping prompt closed")
        self.k("menu"); time.sleep(1.0)
        self.k("info"); time.sleep(1.5); s("r_info")
        self.k("info"); time.sleep(1.0)
        if not self.black():
            self.k("info"); time.sleep(1.0)
        self.k("set"); time.sleep(1.5); s("s_setmenu")
        if wb_list:                                         # XLAB 17: the white balance list (the SET cursor is on its row)
            self.k("set"); time.sleep(1.0); self.settle(); s("t_wb_list")
            self.k("menu"); time.sleep(0.8)                 # closes the list, the SET menu stays
        self.k("menu"); time.sleep(1.0)
        if not self.black():
            self.k("menu"); time.sleep(1.0)
        self.k("menu"); time.sleep(1.5)
        self.must(P_SERVICE, R_PIXMAP, "MENU reopened")     # page and row are remembered

    def rows(self, lang):
        for p in range(1, NP + 1):
            self.to_page(p)
            for r in range(ROWS[p - 1]):
                self.to_row(r)
                self.k("set"); time.sleep(1.0); self.settle()
                self.shot(f"{lang}_set_p{p}r{r}")
                self.k("menu"); time.sleep(0.8); self.settle()
                if self.black():                            # MENU closed everything: open again
                    self.k("menu"); time.sleep(1.2)
                    print(f"  page {p} row {r}: MENU closed the menu too", flush=True)
                got = self.look()
                if got != (p, r):
                    self.k("menu"); time.sleep(1.0)         # a second level (prompt over a popup)
                self.must(p, r, f"page {p} row {r}: after SET, MENU")
            print("page", p, "ok", flush=True)

    def keys(self, lang):
        s = lambda name: self.shot(f"{lang}_{name}")
        self.to_page(1)
        self.step("left", (NP, 0)); s("k1_left_from_first")
        self.step("right", (1, 0)); s("k2_right_from_last")
        self.step("up", (1, ROWS[0] - 1)); s("k3_up_from_first_row")
        self.step("down", (1, 0))
        self.to_page(6); self.to_row(3)
        self.k("menu"); time.sleep(1.0)
        if not self.black():
            raise RuntimeError("MENU did not close the menu")
        self.k("menu"); time.sleep(1.5)
        self.must(6, 3, "MENU reopened"); s("k4_reopened")
        self.ctl(op="wheel", steps=1); time.sleep(0.8)
        print("wheel +1:", self.look(), flush=True); s("k5_wheel_plus")
        self.ctl(op="wheel", steps=-1); time.sleep(0.8)
        print("wheel -1:", self.look(), flush=True)
        self.to_row(0)
        self.k("set"); time.sleep(0.8)                      # a popup is open: left / right belong to it
        before = self.look()
        self.k("right"); time.sleep(0.6)
        after = self.look()
        s("k6_right_in_popup")
        if after[0] != before[0]:
            raise RuntimeError("RIGHT changed the page while a popup was open")
        self.k("menu"); time.sleep(0.8)
        self.must(6, 0, "popup closed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--out", default="emu_lab/shots/v16")
    ap.add_argument("--lang", required=True)
    ap.add_argument("--wb-list", action="store_true", help="langs: also the white balance list of the SET menu (XLAB 17)")
    ap.add_argument("mode", choices=["langs", "rows", "keys"])
    ap.add_argument("langs", nargs="*")
    a = ap.parse_args()
    w = Tabs(a.port, a.out)
    if a.mode == "langs":
        now = a.lang
        for lang in a.langs:
            if lang != now:
                w.language(lang, now)
                now = lang
            w.walk(lang, a.wb_list)
            print("done", lang, flush=True)
    elif a.mode == "rows":
        w.rows(a.lang)
    else:
        w.keys(a.lang)


if __name__ == "__main__":
    main()
