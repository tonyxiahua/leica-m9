#!/usr/bin/env python3
"""
Leica M9 (.upd) Firmware Verifier
Independently simulates BF547's exact update checks (0x0009e468, 0x0009e400,
0x000d3300, 0x00077f70, 0x0009e508, 0x00080664) plus deep structural validation
of nested PWAD lumps and PROCESS/LUTS tables before real-hardware flashing.
"""

from __future__ import annotations

import struct
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

XOR_KEY_LEN = 1021
FOOTER_MAGIC = 0x12345678


def m9_crc32(data: bytes) -> int:
    return (zlib.crc32(data, 0xFFFFFFFF) ^ 0xFFFFFFFF) & 0xFFFFFFFF


def xor_transform(data: bytes, key: bytes) -> bytes:
    k = len(key)
    out = bytearray(len(data))
    for off in range(0, len(data), k):
        chunk = data[off:off + k]
        n = len(chunk)
        out[off:off + n] = bytes(a ^ b for a, b in zip(chunk, key[:n]))
    return bytes(out)


def check_pwad(buf: bytes, label: str = "ROOT") -> dict[str, bytes]:
    if len(buf) < 12 or buf[:4] != b"PWAD":
        raise ValueError(f"[{label}] Missing PWAD magic")
    numlumps, infotableofs = struct.unpack("<II", buf[4:12])
    if infotableofs + numlumps * 16 > len(buf):
        raise ValueError(f"[{label}] Directory table out of bounds")
    lumps = {}
    for i in range(numlumps):
        filepos, size, raw_name = struct.unpack("<II8s", buf[infotableofs + i * 16 : infotableofs + (i + 1) * 16])
        if filepos + size > len(buf):
            raise ValueError(f"[{label}] Lump {i} out of bounds (off=0x{filepos:x}, size=0x{size:x}, len=0x{len(buf):x})")
        name = raw_name.split(b"\x00", 1)[0].decode("ascii", errors="replace")
        blob = buf[filepos:filepos + size]
        lumps[name] = blob
        if len(blob) >= 12 and blob[:4] == b"PWAD":
            check_pwad(blob, f"{label}/{name}")
    return lumps


def verify_upd(upd_path: Path, key_path: Path) -> bool:
    raw = upd_path.read_bytes()
    key = key_path.read_bytes()[:XOR_KEY_LEN]
    if len(key) != XOR_KEY_LEN:
        raise ValueError(f"Key file must contain at least {XOR_KEY_LEN} bytes")

    print(f"=== Verifying {upd_path.name} ({len(raw):,} bytes) ===")
    if len(raw) < 20:
        print("FAIL: File too small")
        return False

    magic, stored_crc = struct.unpack("<II", raw[-8:])
    print(f"[1] Footer magic : 0x{magic:08x} ({'PASS' if magic == FOOTER_MAGIC else 'FAIL'})")
    if magic != FOOTER_MAGIC:
        return False

    calc_crc = m9_crc32(raw[:-4])
    crc_ok = (calc_crc == stored_crc)
    print(f"[2] BF547 CRC-32 : stored=0x{stored_crc:08x}, calc=0x{calc_crc:08x} ({'PASS' if crc_ok else 'FAIL'})")
    if not crc_ok:
        return False

    dec = xor_transform(raw[:-8], key)
    print(f"[3] XOR decrypt  : 1021-byte key applied, header={dec[:4]!r} ({'PASS' if dec[:4] == b'PWAD' else 'FAIL'})")
    if dec[:4] != b"PWAD":
        return False

    lumps = check_pwad(dec, "TOP")
    print(f"[4] PWAD tree    : PASS ({len(lumps)} top lumps: {list(lumps.keys())})")

    if "RULES" not in lumps:
        print("FAIL: Missing RULES lump")
        return False

    root = ET.fromstring(lumps["RULES"].decode("utf-8", errors="replace"))
    comps = []
    for comp in root.findall("component"):
        cname = comp.attrib.get("name")
        fnode = comp.find("file")
        fname = fnode.attrib.get("name") if fnode is not None else None
        if fname not in lumps:
            print(f"FAIL: RULES references '{fname}' (component '{cname}') which is missing from PWAD")
            return False
        comps.append(f"{cname}->{fname} ({len(lumps[fname]):,} B)")
    print(f"[5] RULES XML    : PASS ({', '.join(comps)})")

    if "LUTS" in lumps:
        luts_sub = check_pwad(lumps["LUTS"], "LUTS")
        proc_sub = check_pwad(luts_sub["PROCESS"], "LUTS/PROCESS")
        plut = proc_sub["LUTS"]
        num_iso, lut_ofs, mat_ofs = struct.unpack_from("<III", plut, 0)
        num_luts, lut_len, _, num_mats = struct.unpack_from("<IIII", plut, 0x18)
        ok_lut = (len(plut) == 427744 and num_iso == 13 and lut_ofs == 0x0cf8 and mat_ofs == 0x0b44 and num_luts == 20 and lut_len == 2048 and num_mats == 22)
        print(f"[6] PROCESS/LUTS : {'PASS' if ok_lut else 'WARN'} (size={len(plut)}, ISOs={num_iso}, matrices={num_mats}, 11LUT8={num_luts}x{lut_len})")
        if not ok_lut:
            return False

    print("ALL CHECKS PASSED!")
    return True


if __name__ == "__main__":
    upd = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("firmware/m9-1_216.upd")
    key = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("extracted/xor_key_4084.bin")
    ok = verify_upd(upd, key)
    sys.exit(0 if ok else 1)
