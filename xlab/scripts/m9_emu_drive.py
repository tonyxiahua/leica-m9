#!/usr/bin/env python3
"""Drive the Pro Max project's M9 emulator (third_party/leica-m9-lijianle/emu/live.py) over its
local HTTP interface and save screens as PNG. Used to look at a firmware package before it goes
on a card. The emulator runs the real BF547 program; sensor, FPGA and BF561 are not emulated.

    python3 scripts/m9_emu_drive.py --port 8771 SCRIPT...
SCRIPT words, run in order:
    on | off            main switch S / OFF (on waits for the camera to come up)
    <key>               press a key: menu set info up down left right key_t key_x key_v
    <key>*N             press it N times
    wheel:+N | wheel:-N thumb wheel steps
    wait:SEC            wait
    shot:NAME           save the screen as <out>/NAME.png (2x)
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image

W, H = 320, 240


class Emu:
    def __init__(self, port, out):
        self.base = f"http://127.0.0.1:{port}"
        self.out = Path(out)
        self.out.mkdir(parents=True, exist_ok=True)

    def ctl(self, **c):
        req = urllib.request.Request(self.base + "/ctl", json.dumps(c).encode(), {"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10).read()

    def state(self):
        return json.loads(urllib.request.urlopen(self.base + "/state", timeout=10).read())

    def frame(self):
        r = urllib.request.urlopen(self.base + "/frame?after=-1", timeout=10)
        b = r.read()
        if len(b) != W * H * 3:
            return None
        # the firmware stores a pixel as red, blue, green
        rgb = bytearray(len(b))
        rgb[0::3], rgb[1::3], rgb[2::3] = b[0::3], b[2::3], b[1::3]
        return Image.frombytes("RGB", (W, H), bytes(rgb))

    def raw(self):
        return urllib.request.urlopen(self.base + "/frame?after=-1", timeout=10).read()

    def key(self, name, hold=0.2, gap=0.6):
        self.ctl(op="key", name=name, down=True)
        time.sleep(hold)
        self.ctl(op="key", name=name, down=False)
        time.sleep(gap)

    def settle(self, quiet=0.45, limit=4.0):
        """Wait until the screen has stopped changing; returns the frame."""
        t0 = time.time()
        last, since = self.raw(), time.time()
        while time.time() - t0 < limit:
            time.sleep(0.15)
            now = self.raw()
            if now != last:
                last, since = now, time.time()
            elif time.time() - since >= quiet:
                break
        return last

    def press(self, name, tries=4):
        """Press a key and wait until the screen changes; press again when it did not (the
        firmware's keypad scan misses presses that come too close together). Returns False
        when the screen never changed."""
        before = self.settle()
        for _ in range(tries):
            self.ctl(op="key", name=name, down=True)
            time.sleep(0.22)
            self.ctl(op="key", name=name, down=False)
            t0 = time.time()
            while time.time() - t0 < 1.6:
                time.sleep(0.12)
                if self.raw() != before:
                    time.sleep(0.25)       # let the redraw finish
                    return True
        return False

    def on(self, timeout=180):
        self.ctl(op="switch", pos="S")
        t0 = time.time()
        while time.time() - t0 < timeout:
            st = self.state()
            if st["power"] == "on" and any("13 00" in l for l in st["log"]):
                time.sleep(3)
                return True
            time.sleep(1)
        return False

    def off(self, timeout=200):
        self.ctl(op="switch", pos="OFF")
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.state()["power"] == "off":
                return True
            time.sleep(1)
        return False

    def shot(self, name):
        im = self.frame()
        if im is None:
            print(f"{name}: no frame")
            return None
        p = self.out / f"{name}.png"
        im.resize((W * 2, H * 2), Image.NEAREST).save(p)
        dark = im.convert("L").getextrema()[1] < 8
        print(f"{name}: saved{' (screen is black)' if dark else ''}")
        return p

    def run(self, words):
        for w in words:
            if w == "on":
                print("on:", self.on())
            elif w == "off":
                print("off:", self.off())
            elif w.startswith("wait:"):
                time.sleep(float(w[5:]))
            elif w.startswith("shot:"):
                self.shot(w[5:])
            elif w.startswith("wheel:"):
                n = int(w[6:])
                for _ in range(abs(n)):
                    self.ctl(op="wheel", steps=1 if n > 0 else -1)
                    time.sleep(0.5)
            else:
                name, _, n = w.partition("*")
                for _ in range(int(n or 1)):
                    self.key(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--out", default="emu_lab/shots")
    ap.add_argument("script", nargs="+")
    a = ap.parse_args()
    Emu(a.port, a.out).run(a.script)


if __name__ == "__main__":
    main()
