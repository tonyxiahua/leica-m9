#!/usr/bin/env python3
"""XLAB 20 in the emulator: the film simulation page with its descriptions, per language, and the black and white row.

Start state: MENU open on any page, interface language given by --lang, film look / black and white / grain /
date print off, saturation Standard. The walk leaves the settings as it found them.

    python3 scripts/m9_emu_v20.py --lang en --out emu_lab/shots/v20 film en de fr it es jp zh zh_s ru
    python3 scripts/m9_emu_v20.py --lang en --out emu_lab/shots/v20 mono        # black and white against the saturation row
    python3 scripts/m9_emu_v20.py --lang en --out emu_lab/shots/v20 info        # the INFO page with every film look
    python3 scripts/m9_emu_v20.py --lang en --out emu_lab/shots/v20 power       # every look, black and white: kept over power off / on
"""
import argparse
import time

import m9_emu_tabs as tabs

P_FILM = 3
tabs.ROWS[P_FILM - 1] = 4
LOOKS = ["5207", "5219", "800t", "400h", "xtra"]         # the film look's options after Off, in menu order


class V20(tabs.Tabs):
    def popup(self):
        """SET on the row under the cursor; -> True if its options are in the row itself (LEFT / RIGHT), False for a list.
        Pressed again if nothing opened (a key press can get lost)."""
        for _ in range(4):
            before = self.frame()
            self.press("set", tries=1)
            time.sleep(0.8); self.settle()
            now = self.frame()
            if before is not None and now is not None and before.tobytes() != now.tobytes():
                return self.inline_edit()
        raise RuntimeError("SET opened nothing")

    def pick(self, inline, steps):
        """move the popup's cursor by steps (+ towards the end of the list)"""
        self.k(("right" if steps > 0 else "left") if inline else ("down" if steps > 0 else "up"), abs(steps))

    def film(self, lang):
        s = lambda name: (time.sleep(0.6), self.settle(), self.shot(f"{lang}_{name}"))
        self.to_page(P_FILM)
        s("f01_look_off")
        # six options: the popup covers the right part of the description, which shrinks to emblem and name
        inline = self.popup()
        for n, name in enumerate(LOOKS, 2):
            self.pick(inline, 1); s(f"f{n:02d}_popup_{name}")            # the popup's cursor: the description follows it
        self.k("set"); s(f"f07_{LOOKS[-1]}_set")                                 # popup closed: the whole description
        for n, name in zip(range(8, 12), LOOKS[-2::-1]):
            inline = self.popup(); self.pick(inline, -1); self.k("set"); s(f"f{n:02d}_{name}_set")
        inline = self.popup(); self.pick(inline, -1); self.k("set")      # back to off
        self.must(P_FILM, 0, "film look popup closed")
        self.to_row(1); s("f12_bw_off")
        inline = self.popup(); self.pick(inline, 1); s("f13_bw")
        self.pick(inline, 1); s("f14_sepia")
        self.k("set"); s("f15_sepia_set")
        inline = self.popup(); self.pick(inline, -2); self.k("set")      # back to off
        self.must(P_FILM, 1, "black and white popup closed")
        self.to_row(2); s("f16_grain")
        self.popup(); s("f17_grain_popup"); self.k("menu"); time.sleep(0.6)
        self.must(P_FILM, 2, "grain popup closed")
        self.to_row(3); s("f18_date")
        self.popup(); s("f19_date_popup"); self.k("menu"); time.sleep(0.6)
        self.must(P_FILM, 3, "date popup closed")
        self.to_row(0)
        s("f20_end")                                                     # as f01: everything off again

    def mono(self, lang):
        """High, black and white on (the saturation row still says High), another level chosen under black and white,
        off again (that level applies), Standard; then black and white on, power off and on (the level kept is Standard
        again), off."""
        s = lambda name: (time.sleep(0.6), self.settle(), self.shot(f"{lang}_{name}"))
        self.to_page(tabs.P_COLOR)
        self.popup(); s("m1_saturation_list"); self.k("down", 2); self.k("set"); s("m2_high")
        self.to_page(P_FILM); self.to_row(1)
        self.popup(); self.k("down"); self.k("set"); s("m3_bw_on")
        self.to_page(tabs.P_COLOR); s("m4_color_page_under_bw")
        self.popup(); self.k("up"); self.k("set"); s("m5_medium_high_chosen_under_bw")
        self.to_page(P_FILM); self.to_row(1); s("m6_bw_still_on")
        self.popup(); self.k("up"); self.k("set"); s("m7_bw_off")
        self.to_page(tabs.P_COLOR); s("m8_medium_high_applies")
        self.popup(); self.k("up"); self.k("set"); s("m9_standard")
        self.to_page(P_FILM); self.to_row(1)
        self.popup(); self.k("down", 2); self.k("set"); s("m10_sepia_on")
        self.popup(); self.k("up", 2); self.k("set"); s("m11_off_again")


    def info(self, lang):
        """the INFO page with every film look: its icon and name"""
        s = lambda name: (time.sleep(0.6), self.settle(), self.shot(f"{lang}_{name}"))
        self.to_page(P_FILM)
        for n, name in enumerate(LOOKS, 1):
            inline = self.popup(); self.pick(inline, 1); self.k("set"); time.sleep(0.6)
            self.must(P_FILM, 0, "look chosen")
            self.k("menu"); time.sleep(1.0)
            self.k("info"); time.sleep(1.8); s(f"i{n}_info_{name}")
            self.k("info"); time.sleep(1.0)
            if not self.black():
                self.k("info"); time.sleep(1.0)
            self.k("menu"); time.sleep(1.5)
            self.must(P_FILM, 0, "MENU reopened on the film page")
        inline = self.popup(); self.pick(inline, -len(LOOKS)); self.k("set"); time.sleep(0.6)
        s("i6_off_again")

    def cycle(self):
        self.k("menu"); time.sleep(1.0)
        self.off(); time.sleep(1.0); self.on(); time.sleep(4.0)
        self.key("menu"); time.sleep(3.0); self.settle()

    def power(self, lang):
        """every film look, and black and white, after power off and on: the film page must look as before.
        (Pro Max v1.3 read the stored looks 1, 3, 4 back as 5207 / 800T; XLAB 20 keeps them.)"""
        s = lambda name: (time.sleep(0.6), self.settle(), self.shot(f"{lang}_{name}"))
        self.to_page(P_FILM)
        for n, name in enumerate(LOOKS, 1):
            inline = self.popup(); self.pick(inline, 1); self.k("set"); time.sleep(0.6)
            self.must(P_FILM, 0, "look chosen")
            self.settle(); before = self.frame().tobytes()
            self.cycle()
            self.to_page(P_FILM); self.to_row(0)
            s(f"w{n}_{name}_after_power")
            print(f"  {name}: film page after power off and on", "as before" if self.frame().tobytes() == before else "DIFFERENT", flush=True)
        inline = self.popup(); self.pick(inline, -len(LOOKS)); self.k("set"); time.sleep(0.6)
        self.to_row(1)
        inline = self.popup(); self.pick(inline, 1); self.k("set"); time.sleep(0.6)   # black and white on
        self.settle(); before = self.frame().tobytes()
        self.cycle()
        self.to_page(P_FILM); self.to_row(1)
        s("w6_bw_after_power")
        print("  black and white: film page after power off and on", "as before" if self.frame().tobytes() == before else "DIFFERENT", flush=True)
        self.to_page(tabs.P_COLOR); s("w7_color_page_under_bw")
        self.to_page(P_FILM); self.to_row(1)
        inline = self.popup(); self.pick(inline, -1); self.k("set"); time.sleep(0.6)
        self.to_row(0); s("w8_all_off")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--out", default="emu_lab/shots/v20")
    ap.add_argument("--lang", required=True)
    ap.add_argument("mode", choices=["film", "mono", "info", "power"])
    ap.add_argument("langs", nargs="*")
    a = ap.parse_args()
    w = V20(a.port, a.out)
    if a.mode != "film":
        getattr(w, a.mode)(a.lang)
        return
    now = a.lang
    for lang in a.langs:
        if lang != now:
            w.language(lang, now)
            now = lang
        w.film(lang)
        print("done", lang, flush=True)


if __name__ == "__main__":
    main()
