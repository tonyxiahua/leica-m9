#!/usr/bin/env python3
"""Run the camera's own firmware update inside the Pro Max project's emulator and compare what
it wrote to flash with the package.

    python3 scripts/m9_emu_update.py --port 8771 --state x1 PACKAGE.upd [--shots DIR]
The emulator (emu/live.py) must be running on that port with --state emu/work/<state> and
--sd emu/work/<state>/sd.img, and the emulated camera must be switched off.
Steps: copy the package to the card image as M9-1_216.UPD, switch on, answer Yes to the update
question, wait for the updater to finish, switch off, emu/mkflash.py --check.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

from m9_emu_drive import Emu

LAB = Path(__file__).resolve().parent.parent
REPO = LAB / "third_party" / "leica-m9-lijianle"      # the lab; in the published fork the repository is LAB's parent
if not (REPO / "emu").exists() and (LAB.parent / "emu").exists():
    REPO = LAB.parent


def put_on_card(img: Path, upd: Path):
    out = subprocess.run(["hdiutil", "attach", "-nobrowse", "-imagekey", "diskimage-class=CRawDiskImage", str(img)],
                         capture_output=True, text=True, check=True).stdout
    dev = out.split()[0]
    mp = next(l.split("\t")[-1].strip() for l in out.splitlines() if "/Volumes/" in l)
    try:
        (Path(mp) / "M9-1_216.UPD").write_bytes(upd.read_bytes())
    finally:
        subprocess.run(["hdiutil", "detach", dev], capture_output=True, check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--state", default="x1")
    ap.add_argument("--shots", default=None)
    ap.add_argument("upd", type=Path)
    a = ap.parse_args()
    work = REPO / "emu" / "work" / a.state
    e = Emu(a.port, a.shots or LAB / "emu_lab" / "shots" / "update")
    if e.state()["power"] != "off":
        sys.exit("the emulated camera must be off")
    put_on_card(work / "sd.img", a.upd)
    log = work / "sim.log"
    start = log.stat().st_size
    tag = a.upd.stem
    if not e.on():
        sys.exit("the camera did not come up")
    if log.stat().st_size < start:          # switching on may start the log anew
        start = 0
    time.sleep(6)
    for _ in range(60):                     # the question comes later on a loaded machine; a key pressed before it is lost
        im = e.frame()
        if im is not None and im.convert("L").getextrema()[1] >= 8:
            break
        time.sleep(1)
    else:
        sys.exit("the update question did not come up")
    e.settle()
    e.shot(f"{tag}_1_question")
    e.press("right")
    e.press("set")
    t0 = time.time()
    done = False
    while time.time() - t0 < 900:
        time.sleep(10)
        new = log.read_bytes()[start:]
        if b"update body: 0" in new and b"deleting" in new:
            done = True
            break
    steps = [l.decode("latin1") for l in log.read_bytes()[start:].splitlines() if l.startswith((b"update ", b"IDs:"))]
    print("\n".join(steps))
    time.sleep(3)
    e.shot(f"{tag}_2_result")
    print("updater finished" if done else "updater did NOT finish", f"after {round(time.time() - t0)} s")
    print("off:", e.off())
    r = subprocess.run([sys.executable, "-I", str(REPO / "emu" / "mkflash.py"), str(a.upd), "--out", str(work), "--check"],
                       capture_output=True, text=True)
    print(r.stdout.strip())
    return 0 if done and r.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
