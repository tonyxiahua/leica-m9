#!/usr/bin/env python3
"""Walk the emulated camera's menus in every interface language and save the screens.

Start state: main menu open (cursor anywhere), interface language given by --lang.
    python3 scripts/m9_emu_langs.py --port 8771 --lang zh_s --out emu_lab/shots/langs de fr ...
Every cursor move is checked on the screen (see Walker.step); the walk stops instead of pressing on
when the screen is not what it expects.
Menu layout: --layout promax is the order of the Pro Max base (33 items; Contrast 7, Language 24, Pixel
mapping 32, up to XLAB 12), --layout groups the five groups of m9_menu_order.py (XLAB 13), --layout groups12
the groups on Pro Max v1.2 (XLAB 14 on: 34 items, JPEG quality+ added, card / care before camera settings),
--layout groups13 the groups on Pro Max v1.3 (XLAB 15: 31 items; the Image quality and Film simulation rows open
upstream's sub-pages, which are photographed too, and leaving one with the left key must put the cursor back on its row).
"""
import argparse
import time

from m9_emu_drive import Emu

N = 33
ROWS = 7
LANGS = ["en", "de", "fr", "it", "es", "jp", "zh", "zh_s", "ru"]
CONTRAST, LANGUAGE, PIXMAP = 7, 24, 32
SATURATION, FIRMWARE, PAGES = 6, 27, (0, 14, 21)            # rows of the Pro Max order
LAYOUTS = {     # row of: contrast, language, pixel mapping, saturation, firmware; rows to photograph; items
    "promax": (7, 24, 32, 6, 27, (0, 14, 21), 33),
    "groups": (1, 26, 30, 0, 32, (0, 14, 21), 33),
    "groups12": (1, 32, 24, 0, 26, (0, 14, 27), 34),
    "groups13": (1, 29, 21, 0, 23, (0, 13, 26), 31),
}
SUBPAGES = {"groups13": (3, 4)}     # rows that open a sub-page
SUBS = ()


class Walker(Emu):

    top = 0          # index of the first row on screen
    row = 0          # row of the cursor on screen (0..6)

    def k(self, name, n=1):
        for _ in range(n):
            if not self.press(name):
                print(f"  ! {name}: the screen did not change", flush=True)

    # --- where the cursor is, read from the screen -------------------------------------------
    def cursor_row(self, im=None):
        """Row (0..6) of the red cursor bar at the left edge of the main menu, None if not there."""
        im = im or self.frame()
        ys = [y for y in range(240) for x in (3, 5, 7) if self._red(im.getpixel((x, y)))]
        return None if not ys else int((sum(ys) / len(ys)) // (240 / ROWS))

    @staticmethod
    def _red(p):
        return p[0] > 150 and p[1] < 70 and p[2] < 70

    def row_text(self, im, row):
        y0 = int(row * 240 / ROWS)
        return im.crop((12, y0, 316, y0 + 34)).tobytes()

    def step(self, name):
        """One cursor move (up / down) in the main menu, checked on the screen: the cursor bar must
        land on the expected row; when the list scrolls instead, the text under the cursor must change.
        The firmware's key scan drops presses now and then, so retry until the screen agrees."""
        t, r = self.top, self.row
        # the list keeps one row of context: the cursor stops on the second / second-last row and
        # the list scrolls under it, until the list's own end is reached
        if name == "down":
            t2, r2 = ((0, 0) if t + r == N - 1 else (t, r + 1) if r < ROWS - 2 or t == N - ROWS
                      else (t + 1, r))
        else:
            t2, r2 = ((N - ROWS, ROWS - 1) if t + r == 0 else (t, r - 1) if r > 1 or t == 0
                      else (t - 1, r))
        for _ in range(6):
            self.settle()
            before = self.frame()
            self.press(name, tries=1)
            self.settle()
            after = self.frame()
            got = self.cursor_row(after)
            for _ in range(8):                # caught in the middle of a redraw: look again
                if got is not None:
                    break
                time.sleep(0.3)
                after = self.frame()
                got = self.cursor_row(after)
            moved = got == r2 if r2 != r else (got == r and self.row_text(after, r) != self.row_text(before, r))
            if moved:
                self.top, self.row = t2, r2
                return True
            if got != r:                      # somewhere unexpected: stop instead of pressing on
                raise RuntimeError(f"{name}: cursor on row {got}, expected {r2} (was {r})")
        raise RuntimeError(f"{name}: no effect after 6 presses")

    @property
    def cur(self):
        return self.top + self.row

    def sync(self):
        """Find out where the cursor is: go up until it jumps from the top row to the bottom row,
        which only happens when the list wraps from the first item to the last (the top row is
        only ever reached on the first item)."""
        self.settle()
        last = self.cursor_row()
        if last is None:
            raise RuntimeError("the main menu is not on screen")
        for _ in range(N + ROWS + 6):
            self.press("up", tries=2)
            self.settle()
            now = self.cursor_row()
            if last == 0 and now == ROWS - 1:
                self.top, self.row = N - ROWS, ROWS - 1
                return
            last = now
        raise RuntimeError("could not find the end of the menu")

    def goto(self, idx):
        d = (idx - self.cur) % N
        for _ in range(d if d <= N - d else N - d):
            self.step("down" if d <= N - d else "up")
        time.sleep(0.3)

    def inline_edit(self):
        """True when the row under the cursor is in edit mode (red outline reaching the right edge)."""
        im = self.frame()
        for x in (316, 317, 318, 319):
            for y in range(0, 240, 2):
                r, g_, b = im.getpixel((x, y))
                if r > 150 and g_ < 70 and b < 70:
                    return True
        return False

    def black(self):
        im = self.frame()
        return im is None or im.convert("L").getextrema()[1] < 8

    def language(self, lang, now):
        self.goto(LANGUAGE)
        self.k("set")
        d = LANGS.index(lang) - LANGS.index(now)
        self.k("down" if d > 0 else "up", abs(d))
        self.k("set")
        # loading another language takes a moment and the menu is redrawn late: wait until it is quiet
        time.sleep(3.0)
        self.settle(quiet=1.5, limit=10.0)

    def walk(self, lang):
        s = lambda name: self.shot(f"{lang}_{name}")
        s("1_language")
        self.goto(FIRMWARE); s("2_firmware")
        self.goto(PIXMAP)
        s("2_end")
        self.k("set")
        # two short options are edited in the row (left/right), longer ones in a popup (up/down)
        self.k("right" if self.inline_edit() else "down")
        self.k("set")
        time.sleep(2.5)                    # the prompt page comes up after a moment
        self.settle()
        s("3_pixmap_prompt")
        self.k("set")                      # "Got it"
        self.settle()
        self.goto(CONTRAST)
        s("4_page_contrast")
        self.k("set")
        time.sleep(0.8)
        s("5_contrast_popup")
        self.k("set")
        time.sleep(0.6)
        self.goto(SATURATION)              # saturation popup
        self.k("set"); time.sleep(0.8)
        s("6_saturation_popup")
        self.k("set"); time.sleep(0.6)
        for i, r in enumerate(SUBS):         # upstream sub-pages: open, photograph, leave with the left key
            self.goto(r)
            before = self.frame()
            self.k("set"); time.sleep(1.0); self.settle()
            s(f"6{'abcdef'[i]}_subpage{r}")
            self.k("left"); time.sleep(1.0); self.settle()
            after = self.frame()
            if self.cursor_row(after) != self.row or self.row_text(after, self.row) != self.row_text(before, self.row):
                raise RuntimeError(f"sub-page {r}: back on screen row {self.cursor_row(after)}, expected {self.row}")
        self.goto(PAGES[0]); s("7_page0")
        self.goto(PAGES[1]); s("8_page14")
        self.goto(PAGES[2]); s("9_page21")
        self.k("menu")                     # close the menu
        time.sleep(1.0)
        self.k("info"); time.sleep(1.5)
        s("a_info")
        self.k("info"); time.sleep(1.0)
        if not self.black():
            self.k("info"); time.sleep(1.0)
        self.k("set"); time.sleep(1.5)
        s("b_setmenu")
        self.k("menu"); time.sleep(1.0)
        if not self.black():               # SET menu closed into something else: close that too
            self.k("menu"); time.sleep(1.0)
        self.k("menu"); time.sleep(1.5)    # main menu again (the cursor is remembered)
        self.sync()                        # the page may be laid out differently after reopening


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--out", default="emu_lab/shots/langs")
    ap.add_argument("--lang", required=True)
    ap.add_argument("--layout", choices=sorted(LAYOUTS), default="promax")
    ap.add_argument("langs", nargs="+")
    a = ap.parse_args()
    global CONTRAST, LANGUAGE, PIXMAP, SATURATION, FIRMWARE, PAGES, N, SUBS
    CONTRAST, LANGUAGE, PIXMAP, SATURATION, FIRMWARE, PAGES, N = LAYOUTS[a.layout]
    SUBS = SUBPAGES.get(a.layout, ())
    w = Walker(a.port, a.out)
    now = a.lang
    w.sync()
    for lang in a.langs:
        w.language(lang, now)
        now = lang
        w.walk(lang)
        print("done", lang, "cursor", w.cur, flush=True)


if __name__ == "__main__":
    main()
