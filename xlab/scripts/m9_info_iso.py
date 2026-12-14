#!/usr/bin/env python3
"""INFO page: the bottom-left card shows the ISO setting instead of the SD card's free space
(Pro Max base, BF547 1.216 + Pro Max v1.0). Applied on top of scripts/m9_info_i18n.py.

What Pro Max draws there: title "SD卡" (string 0x2829a, key "Card" after m9_info_i18n) and the
free space as "3.9 GB" / "29 GB" (code 0x2a89c..0x2a8fa: format into the buffer FP-0x20, then
`ifit` draws that buffer at 0x2a8fa). The card's free space stays visible as the tick bar under
the remaining-shots number, which this patch does not touch.

This patch
  1. title string 0x2829a -> "ISO" (same 6-byte slot; "ISO" is not a TRANS key, so every
     language shows "ISO");
  2. the first 10 bytes of the GB formatting at 0x2a89c ->
         R0 = FP; R0 += -0x20; CALL iso_fmt; JUMP.S 0x2a8fa
     (the rest of the old GB code is left in place and is no longer reached);
  3. new routine iso_fmt(R0 = buffer) at 0x50f2c, right after the m9_info_i18n stub, inside the
     region Pro Max took for its own code (a duplicate playback page constructor that nothing
     calls, per its docs; 0x50f2c..0x51140 still holds the official bytes of that function).

iso_fmt reads the ISO setting the way the firmware's own USB getter (ptp_prop_get_iso 0x7fd20)
does: settings object [0xe2fc8], current profile [+0x488], profile record 0xac bytes, ISO at
+0x80. The value is an index into the ISO table 0xe99ec (1 = 80, 4 = 160 ... 16 = 2500) or
0xff = AUTO ISO (option table 0xe7228). Index <= 16: "%d" of iso_value_from_index (0x70fa8).
Anything else: the translation of the key "Auto " (trailing space: "Auto" is a stock key whose
German / Spanish / Russian translations are too long for the card). It only reads; nothing is
written to the settings.
"""
from __future__ import annotations

import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Pro Max's tools: in the lab under third_party/, in the published fork one level above xlab/
for _tools in (ROOT.parent / "tools", ROOT / "third_party/leica-m9-lijianle/tools"):
    if (_tools / "bfasm.py").exists():
        sys.path.insert(0, str(_tools))
from bfasm import Asm, norm  # noqa: E402  (Pro Max's small assembler, MIT)

B = 0x20000
TITLE = 0x2829A                     # "SD卡\0" in Pro Max, "Card\0\0" after m9_info_i18n
SITE, SITE_END = 0x2A89C, 0x2A8A6   # start of the GB formatting; the patch ends before 0x2a8a6
RESUME = 0x2A8FA                    # R4 = white; ifit(buffer FP-0x20, x 14, width 82)
ORG, AREA_END = 0x50F2C, 0x51140
SETTINGS, PROFILE, REC, ISO_OFF = 0xE2FC8, 0x488, 0xAC, 0x80
ISO_VALUE, SPRINTF, TR = 0x70FA8, 0xC5A60, 0x50DCC
KEY_AUTO = "Auto "
BFDIS = ROOT / "emu_lab/bin/m9_bfdis"


def code() -> Asm:
    a = Asm(ORG)
    a.label("iso_fmt")                           # R0 = buffer (32 bytes at the caller's FP-0x20)
    a.push(None, 5); a.link(0xC)
    a.mov("P5", "R0")
    a.li("P2", SETTINGS); a.ld32("P2", "P2", 0)  # settings object
    a.ld32("R0", "P2", PROFILE)                  # current user profile
    a.li("R1", REC); a.mul("R0", "R1")
    a.mov("P1", "R0"); a.add("P2", "P1", "P2")
    a.ld32("R0", "P2", ISO_OFF)                  # ISO setting: table index, 0xff = AUTO ISO
    a.li("R1", 0x10); a.cmp("R0", "<=u", "R1"); a.if_cc("auto", neg=True)
    a.call(ISO_VALUE)                            # R0 index -> R0 ISO value
    a.mov("R2", "R0"); a.la("R1", "s_d"); a.mov("R0", "P5")
    a.call(SPRINTF)
    a.jump_s("done")
    a.label("auto")
    a.la("R0", "s_auto"); a.call(TR)             # R0 = text in the current language
    a.mov("P2", "R0"); a.li("R1", 31)            # copy at most 31 bytes
    a.label("copy")
    a.ldb("R0", "P2", 0)
    a.cmp("R0", "==", 0); a.if_cc("end")
    a.cmp("R1", "==", 0); a.if_cc("end")
    a.stb("P5", 0, "R0"); a.add7("P2", 1); a.add7("P5", 1); a.add7("R1", -1)
    a.jump_s("copy")
    a.label("end")
    a.li("R0", 0); a.stb("P5", 0, "R0")
    a.label("done")
    a.unlink(); a.pop(None, 5); a.rts()
    a.label("s_d"); a.data(b"%d\0")
    a.label("s_auto"); a.data(KEY_AUTO.encode() + b"\0")
    a.align(4)
    return a


def site(target: int) -> Asm:
    a = Asm(SITE)
    a.mov("R0", "FP"); a.add7("R0", -0x20)
    a.call(target)
    a.jump_s(RESUME)
    return a


def verify(a: Asm) -> int:
    """Disassemble what was assembled with libopcodes (emu_lab/bin/m9_bfdis) and compare every
    instruction with the text the assembler intended. Returns the number checked (0: tool missing)."""
    if not BFDIS.exists():
        return 0
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(a.code); f.flush()
        out = subprocess.run([str(BFDIS), f.name, f"{a.org:x}", f"{a.org:x}", f"{a.org + len(a.code):x}"],
                             capture_output=True, text=True, check=True).stdout
    got = {}
    for line in out.splitlines():
        m = re.match(r"^\s*([0-9a-f]+):\t(.*?)\t;", line)
        if m:
            got[int(m.group(1), 16)] = re.sub(r"/\*.*?\*/", "", m.group(2)).strip()
    bad = [f"{pc:#x} {b.hex()}: want {t!r} got {got.get(pc)!r}" for pc, b, t in a.listing
           if norm(got.get(pc, "<none>")) != norm(t)]
    if bad:
        raise SystemExit("m9_info_iso: disassembly does not match:\n" + "\n".join(bad))
    return len(a.listing)


def patches(img: bytes) -> list[dict]:
    """[{addr, old, new, what}] against an image that already has m9_info_i18n applied."""
    out = []
    old = b"Card\0\0"
    assert img[TITLE - B:TITLE - B + 6] == old, "title slot is not 'Card' (apply m9_info_i18n first)"
    out.append({"addr": TITLE, "old": old, "new": b"ISO\0\0\0", "what": "title key 'Card' -> 'ISO'"})
    # the site: R0.L = 0x2800; R0.H = 0; CC = R5 < R0;  then (untouched) IF CC JUMP
    want = bytes.fromhex("00e10028" "40e10000" "8508")
    assert img[SITE - B:SITE_END - B] == want, "GB formatting is not where expected"
    assert img[RESUME - B:RESUME - B + 8] == bytes.fromhex("04e100ff" "44e1ffff"), "resume point is not 'R4 = white'"
    a = code(); body = a.assemble()
    assert ORG + len(body) <= AREA_END
    s = site(a.labels["iso_fmt"]); sb = s.assemble()
    assert len(sb) == SITE_END - SITE
    out.append({"addr": SITE, "old": want, "new": sb, "what": "GB formatting -> R0 = buffer; CALL iso_fmt; JUMP.S resume"})
    out.append({"addr": ORG, "old": img[ORG - B:ORG - B + len(body)], "new": body,
                "what": f"iso_fmt ({len(body)} bytes): ISO setting -> text"})
    # the things the new code relies on
    assert img[ISO_VALUE - B:ISO_VALUE - B + 4] == bytes.fromhex("8160080a"), "iso_value_from_index is not where expected"
    assert img[TR - B:TR - B + 4] == bytes.fromhex("00e80a00"), "tr() is not where expected"
    assert struct.unpack_from("<5I", img, 0xE7228 - B)[1] == 0xFF, "AUTO ISO option value is not 0xff"
    assert struct.unpack_from("<I", img, 0xE99EC - B + 16 * 4)[0] == 160, "ISO table index 4 is not 160"
    out[-1]["verified"] = verify(a) + verify(s)
    return out


def apply(img: bytes) -> bytes:
    out = bytearray(img)
    for p in patches(img):
        o = p["addr"] - B
        assert out[o:o + len(p["old"])] == p["old"]
        out[o:o + len(p["new"])] = p["new"]
    return bytes(out)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "scripts"))
    import m9_film_looks as fl
    import m9_info_i18n
    _g, _pol, st, base = fl.stock_luts()
    img = m9_info_i18n.apply(base.leaf("BF547"))
    stock = st.leaf("BF547")
    ps = patches(img)
    for p in ps:
        same = stock[p["addr"] - B:p["addr"] - B + len(p["old"])] == p["old"]
        print(f"{p['addr']:#08x} {len(p['new']):3d} B  {p['old'].hex()} -> {p['new'].hex()}  {p['what']}"
              + ("  [bytes here are still the official ones]" if same else ""))
    print("instructions checked against the disassembler:", ps[-1].get("verified"))
    a = code(); a.assemble()
    for pc, b, t in a.listing:
        print(f"  {pc:#x}  {b.hex():<16} {t}")
