#!/usr/bin/env python3
"""INFO page and exposure indicator in the emulator: A mode, manual balanced / under / over, back to A, and how
often the page asks the controller (command 33) in 3 s with the page closed, in A and in manual.

The emulator must have been started with M9_MCU_INFO=<file> and M9_MCU_LOG=1 (see emu_lab/README.md, "假控制器的
测光回答"); this script writes the fake controller's answer into that file. Start state: camera on, no menu open.

    python3 scripts/m9_emu_info_states.py --mcu-info FILE --out emu_lab/shots/v15 --sheet emu_lab/shots/v15_info_states.png
"""
import argparse
import struct
import subprocess
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))
from m9_emu_drive import Emu  # noqa: E402

LOG = LAB / "third_party/leica-m9-lijianle/emu/work/x1/sim.log"
BV, TV = 1622, 1792          # ISO 160, 1/125 s exposed right: d = 1280 + Tv - Sv - Bv = 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--mcu-info", required=True, type=Path)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sheet", required=True)
    a = ap.parse_args()
    e = Emu(a.port, a.out)
    shots = []

    def meter(bv, tv=TV, mode=1):
        d = bytearray(27)
        struct.pack_into("<h", d, 2, bv)
        d[13] = mode
        struct.pack_into("<h", d, 14, tv)
        a.mcu_info.write_text(d.hex())

    def shot(n):
        e.settle()
        e.shot(n)
        shots.append(str(Path(a.out) / f"{n}.png"))

    def queries(sec=3):
        n0 = LOG.read_text(errors="replace").count("mcu command 33")
        time.sleep(sec)
        return LOG.read_text(errors="replace").count("mcu command 33") - n0

    meter(BV)
    print("page closed:", queries(), flush=True)
    e.press("info"); time.sleep(2); shot("m1_info_A"); print("A:", queries(), flush=True)
    e.ctl(op="dial", pos=7); time.sleep(3); shot("m2_M_ok"); print("M:", queries(), flush=True)
    meter(BV - 300); time.sleep(2); shot("m3_M_under")
    meter(BV + 300); time.sleep(2); shot("m4_M_over")
    meter(BV); e.ctl(op="dial", pos=0); time.sleep(3); shot("m5_A_again")
    e.press("info"); time.sleep(1.5); e.settle()
    print("closed again:", queries(), flush=True)
    subprocess.run([sys.executable, str(LAB / "scripts/m9_emu_sheet.py"), a.sheet, "5"] + shots, check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
