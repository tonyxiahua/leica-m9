#!/usr/bin/env python3
"""Walk XLAB 22 (Pro Max v1.4 base) in the emulator, language by language, and save the screens.

What it looks at, each read back from the screen where the menu shows it (m9_emu_tabs.Tabs):
    p1..p8          the eight pages
    f0..f5          the film page with the look list open, one screen an option (emblem and description)
    d1..d5          each look chosen in turn: the film look row with the look's emblem, name and two description lines;
                    then off again, and the page is as it was
    g1..g3          the film page's other rows (black and white, grain, date print) with their descriptions
    q3_about        the about page            q4_pixmap   v1.4's pixel mapping prompt (closed with MENU, nothing is shot)
    r_info          the INFO page at rest: its third row is three cells (lens, white balance, exposure compensation as a ruler)
    c_look, c_iso, c_lens, c_wb, c_ev      the INFO page with the cursor on each cell (up or down on the page shows it; the
                    cell is read from where the red bar stands); on ISO one step right and back; then the page at rest again
    k_menu, k_set, k_play, k_iso   the screen after MENU, SET, PLAY and ISO were pressed while the cursor was on: the menu,
                    the SET menu, PLAY's screen (the emulator's card has no picture: Leica's "no image" notice) and the
                    ISO list. Each is compared with the same key from the dark screen and from the INFO page at rest
                    (2026-12-27, the user: "改成直接生效", "改成进菜单", "SET 和 PLAY 也改成直接生效")
    s_setmenu, t_wb_list   the SET menu and its white balance list
It also checks that DELETE changes nothing: on the INFO page at rest, with the cursor on, and on the dark screen; that
up and down do nothing on the dark screen; and that the camera still answers after an arrow key was held for 1.3 s on the
dark screen, on the INFO page and with the cursor on (Pro Max v1.4 as published stops answering there: m9_v22_cells.REPEAT_OLD).

Start state: nothing on the LCD or the MENU open, interface language given by --lang.
    python3 scripts/m9_emu_v22.py --port 8774 --out emu_lab/shots/v22 --lang en en de fr it es jp zh zh_s ru
    ... --menu 2.3                              # XLAB 2.3.0: the same walk with the pages in the order of m9_menu_tabs.PAGES23
"""
import argparse
import time

import m9_v22_cells as cells
import m9_emu_tabs as tabs
from m9_emu_tabs import LANGS, Tabs, P_COLOR, P_SERVICE, R_FIRMWARE, R_PIXMAP, red

P_FILM = 3
NP = 8
CELL = {cells.F_LOOK: "look", cells.F_ISO: "iso", cells.F_LENS: "lens", cells.F_WB: "wb", cells.F_EV: "ev"}


def menu23():
    """the page numbers and rows of XLAB 2.3.0"""
    global P_FILM, P_SERVICE
    P_FILM, P_SERVICE = 1, 7
    tabs.P_COLOR, tabs.P_CAMERA, tabs.P_SERVICE = 2, 6, 7
    tabs.ROWS = [4, 6, 5, 5, 4, 5, 4, 6]


class V22(Tabs):
    def awake(self):
        if self.state()["power"] != "on":
            self.ctl(op="switch", pos="OFF"); time.sleep(2)
            assert self.on(), "the camera did not switch on"
            time.sleep(3)
        self.settle()

    def cursor(self):
        """the cell the INFO page's cursor is on (by its red bar), None when the page is at rest"""
        im = self.frame()
        if im is None:
            return None
        on = [CELL[fn] for fn, _, _, (x, y, h) in cells.ADJ if red(im.getpixel((x + 1, y + h // 2)))]
        return on[0] if len(on) == 1 else None

    def tap(self, name):
        """a short press: the cursor leaves after two seconds without a key, so no waiting for the screen here"""
        self.key(name, hold=0.06, gap=0.45)

    def move(self, name):
        was = self.cursor()
        for _ in range(3):
            self.tap(name)
            now = self.cursor()
            if now != was:
                return now
        raise RuntimeError(f"{name}: the cursor stayed on {was}")

    def change(self, name, was):
        """a short press, then the screen once it has changed and stands still; a press the keypad missed is repeated.
        (Never a second press while the first one's redraw is still under way: that would step twice.)"""
        for _ in range(2):
            self.ctl(op="key", name=name, down=True); time.sleep(0.06); self.ctl(op="key", name=name, down=False)
            t0 = time.time()
            while time.time() - t0 < 0.8:
                time.sleep(0.1)
                if self.raw() != was:
                    return self.settle(quiet=0.3, limit=1.0)
        raise RuntimeError(f"{name}: the screen did not change")

    def same(self, rest, what):
        time.sleep(0.6)
        assert self.settle() == rest, what

    def to_dark(self):
        for key in ("menu", "menu", "info", "key_v", "menu"):
            time.sleep(2.6); self.settle()
            if self.black():
                return
            self.key(key, hold=0.15, gap=1.0)
        time.sleep(2.6)
        assert self.black(), "the screen did not go dark"

    def keys_through(self, s):
        """MENU, SET, PLAY and ISO on the INFO page, at rest and with the cursor on, bring up what they bring up from the
        dark screen: the screen after the key is the same (compared). Leica's page: MENU only closes it, SET and PLAY do
        nothing (1.216 in the emulator); ISO was Leica's already. The emulator's card has no picture, so PLAY shows
        Leica's "no image" notice both ways; the review itself is not seen here."""
        for name, key in (("menu", "menu"), ("set", "set"), ("play", "key_v"), ("iso", "key_t")):
            # On a loaded machine the picture can be taken at another moment of what the key brings up (2026-12-28: PLAY's
            # notice, with the load near 30), so the three are measured again, up to three times; the log says when.
            for again in range(3):
                got = []
                for where in ("dark", "rest", "cursor"):
                    assert self.black(), "not dark before " + name
                    if where != "dark":
                        self.k("info"); time.sleep(1.5); rest = self.settle()
                        if where == "cursor":
                            assert self.move("up"), "up did not show the cursor"
                            self.settle(quiet=0.3, limit=0.8)
                    self.ctl(op="key", name=key, down=True); time.sleep(0.7)
                    self.ctl(op="key", name=key, down=False); time.sleep(1.5); self.settle(); after = self.raw()
                    if where == "cursor":
                        s(f"k_{name}")
                    assert not self.black(), f"{name} ({where}) brought nothing up"
                    assert where == "dark" or after != rest, f"{name} ({where}) left the INFO page as it was"
                    got.append(after); self.to_dark()
                if got[1] == got[0] and got[2] == got[0]:
                    break
                print(f"{name}: the three screens differ, measured again ({again + 1})", flush=True)
            assert got[1] == got[0], f"{name} on the INFO page: not the screen it brings up from the dark screen"
            assert got[2] == got[0], f"{name} with the cursor on: not the screen it brings up from the dark screen"

    def holds(self):
        """an arrow key held for 1.3 s: the camera must still answer afterwards"""
        for where, key in (("dark", "left"), ("info", "left"), ("cursor", "down")):
            assert self.black(), "not dark before the hold"
            if where != "dark":
                self.k("info"); time.sleep(1.5); self.settle()
                if where == "cursor":
                    assert self.move("up"), "up did not show the cursor"
            self.ctl(op="key", name=key, down=True); time.sleep(1.3); self.ctl(op="key", name=key, down=False)
            time.sleep(3.2); self.settle()
            if where == "dark":
                assert self.black(), "left lit the dark screen"
                self.k("info"); time.sleep(1.5)
                assert not self.black(), "the camera does not answer after left was held on the dark screen"
            assert self.move("up"), f"the camera does not answer after {key} was held ({where})"
            time.sleep(3.2); self.settle()
            self.k("info"); time.sleep(1.0)
            self.to_dark()

    def info_cells(self, s):
        self.k("info"); time.sleep(1.5)
        rest = self.settle(); s("r_info")
        assert self.cursor() is None, "the INFO page opened with the cursor on"
        self.key("key_x", hold=0.3, gap=0.3)
        self.same(rest, "DELETE changed the INFO page")
        assert self.move("up"), "up did not show the cursor"       # the first press only shows it
        seen = []
        for _ in range(len(CELL)):
            now = self.cursor()
            assert now and now not in seen, (now, seen)
            seen.append(now); s(f"c_{now}")
            self.move("down")
        assert sorted(seen) == sorted(CELL.values()), seen
        while self.cursor() != "iso":
            self.move("down")
        before = self.settle(quiet=0.3, limit=1.0)
        more = self.change("right", before)
        assert self.cursor() == "iso" and more != before, "right did not change ISO"
        assert self.change("left", more) == before, "left did not bring ISO back"
        self.key("key_x", hold=0.3, gap=0.3)
        assert self.cursor() == "iso" and self.raw() == before, "DELETE changed the page while the cursor was on"
        time.sleep(3.5)
        self.same(rest, "the page did not come back to rest")
        self.k("info"); time.sleep(1.0)
        if not self.black():
            self.k("info"); time.sleep(1.0)
        assert self.black(), "INFO did not close the page"
        for name in ("key_x", "up", "down"):
            self.key(name, hold=0.3, gap=0.8)
            assert self.black(), f"{name} lit the dark screen"

    def walk22(self, lang, short=False):
        """short: the eight pages, the film page with its list and rows, the about page and the INFO page at rest
        (what an edition of XLAB 22 has of its own); the rest of the walk is left out. Ends with the MENU open."""
        s = lambda name: self.shot(f"{lang}_{name}")
        for p in range(1, NP + 1):
            self.to_page(p)
            s(f"p{p}")
        # the film page
        self.to_page(P_FILM)
        self.k("set"); time.sleep(0.8); self.settle(); s("f0")
        for i in range(1, 6):
            self.k("down"); time.sleep(0.5); self.settle(); s(f"f{i}")
        self.k("menu"); time.sleep(0.8)                       # the list closes, nothing chosen
        self.must(P_FILM, 0, "look list closed")
        time.sleep(0.5); self.settle()
        off = self.frame().tobytes()
        seen = {off}
        for i in range(1, 6):                                 # each look chosen: the list opens on the look in use, one down is the next
            self.k("set"); time.sleep(0.8)
            self.k("down"); time.sleep(0.5)
            self.k("set"); time.sleep(1.0); self.settle(); s(f"d{i}")
            self.must(P_FILM, 0, f"look {i} chosen")
            now = self.frame().tobytes()
            assert now not in seen, f"look {i}: the page looks like an earlier one"
            seen.add(now)
        self.k("set"); time.sleep(0.8)
        self.k("up", 5); time.sleep(0.5)
        self.k("set"); time.sleep(1.0); self.settle()
        self.must(P_FILM, 0, "film look off again")
        assert self.frame().tobytes() == off, "the film page is not as it was with the film look off"
        for r in (1, 2, 3):
            self.to_row(r); time.sleep(0.4); self.settle(); s(f"g{r}")
        # about page, pixel mapping prompt
        self.to_page(P_SERVICE)
        self.to_row(R_FIRMWARE)
        self.k("set"); time.sleep(1.2); self.settle(); s("q3_about")
        self.k("menu"); time.sleep(1.0)
        self.must(P_SERVICE, R_FIRMWARE, "about page closed")
        if short:
            self.k("menu"); time.sleep(1.0); self.to_dark()
            self.k("info"); time.sleep(1.5); self.settle(); s("r_info")
            assert self.cursor() is None and not self.black(), "the INFO page did not open at rest"
            self.k("info"); time.sleep(1.0); self.to_dark()
            self.k("menu"); time.sleep(1.5)
            self.must(P_SERVICE, R_FIRMWARE, "MENU reopened")
            return
        self.to_row(R_PIXMAP)
        self.k("set")
        self.k("right" if self.inline_edit() else "down")
        self.k("set")
        time.sleep(2.5); self.settle(); s("q4_pixmap")
        self.k("menu"); time.sleep(1.0); self.settle()        # v1.4: SET here would start three exposures
        self.must(P_SERVICE, R_PIXMAP, "pixel mapping prompt closed")
        self.k("menu"); time.sleep(1.0)
        # INFO page and its cursor, SET menu, white balance list
        self.info_cells(s)
        self.keys_through(s)
        self.holds()
        self.k("set"); time.sleep(1.5); s("s_setmenu")
        self.k("set"); time.sleep(1.0); self.settle(); s("t_wb_list")
        self.k("menu"); time.sleep(0.8)
        self.k("menu"); time.sleep(1.0)
        if not self.black():
            self.k("menu"); time.sleep(1.0)
        self.k("menu"); time.sleep(1.5)
        self.must(P_SERVICE, R_PIXMAP, "MENU reopened")        # page and row are remembered


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8774)
    ap.add_argument("--out", default="emu_lab/shots/v22")
    ap.add_argument("--lang", required=True)
    ap.add_argument("--full", type=int, default=None, help="walk only the first N languages in full, the others short (the editions)")
    ap.add_argument("--menu", choices=("2.2", "2.3"), default="2.2", help="the order of the pages")
    ap.add_argument("langs", nargs="+")
    a = ap.parse_args()
    if a.menu == "2.3":
        menu23()
    w = V22(a.port, a.out)
    w.awake()
    for _ in range(4):                                         # the MENU is not open yet (just switched on, the first press can be lost)
        if w.look()[0] is not None:
            break
        w.k("menu"); time.sleep(1.5); w.settle()
    now = a.lang
    for n, lang in enumerate(a.langs):
        assert lang in LANGS, lang
        if lang != now:
            w.language(lang, now)
            now = lang
        w.walk22(lang, short=a.full is not None and n >= a.full)
        print("done", lang, flush=True)
    w.k("menu")


if __name__ == "__main__":
    main()
