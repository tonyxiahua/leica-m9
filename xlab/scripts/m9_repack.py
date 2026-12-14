#!/usr/bin/env python3
"""
Leica M9 (.upd) Firmware Repacker & Round-Trip Verifier
Rebuilds nested PWAD containers from an unpacked directory + manifest.json,
applies the 1021-byte repeating XOR key (BF547 @ 0xc9f38), appends magic
0x12345678 and the exact BF547 CRC-32 (IEEE 0xEDB88320, init=0, xorout=0)
over (encrypted_payload + magic).

Modes:
  default            : Dynamic 4-byte aligned PWAD rebuild of all components
  --preserve-layout  : Bit-exact layout preservation (for round-trip verification)
  --luts-only        : Safe partial update containing ONLY RULES (luts) + LUTS
"""

from __future__ import annotations

import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

XOR_KEY_LEN = 1021  # 0x03fd (stored at BF547 offset 0xc9f34)
FOOTER_MAGIC = 0x12345678

LUTS_ONLY_RULES_XML = b"""<?xml version="1.0" ?>\r
<!DOCTYPE updaterules SYSTEM "updaterules.dtd" >\r
\r
<updaterules>\r
   <component name="luts">\r
      <file name="LUTS" >\r
         <ccd-id>\r
            <range min="0" max="16" />\r
         </ccd-id>\r
         <ccdboard-id>\r
            <range min="0" max="4" />\r
         </ccdboard-id>\r
         <ctrlboard-id>\r
            <range min="0" max="11" />\r
         </ctrlboard-id>\r
         <body-id>\r
            <range min="0" max="3"/>\r
         </body-id>\r
      </file>\r
   </component>\r
</updaterules>\r
"""

LUTS_GUI_ONLY_RULES_XML = b"""<?xml version="1.0" ?>\r
<!DOCTYPE updaterules SYSTEM "updaterules.dtd" >\r
\r
<updaterules>\r
   <component name="gui">\r
      <file name="GUI" >\r
         <ccd-id>\r
            <range min="0" max="16" />\r
         </ccd-id>\r
         <ccdboard-id>\r
            <range min="0" max="4" />\r
         </ccdboard-id>\r
         <ctrlboard-id>\r
            <range min="0" max="11" />\r
         </ctrlboard-id>\r
         <body-id>\r
            <range min="0" max="3"/>\r
         </body-id>\r
      </file>\r
   </component>\r
   <component name="luts">\r
      <file name="LUTS" >\r
         <ccd-id>\r
            <range min="0" max="16" />\r
         </ccd-id>\r
         <ccdboard-id>\r
            <range min="0" max="4" />\r
         </ccdboard-id>\r
         <ctrlboard-id>\r
            <range min="0" max="11" />\r
         </ctrlboard-id>\r
         <body-id>\r
            <range min="0" max="3"/>\r
         </body-id>\r
      </file>\r
   </component>\r
</updaterules>\r
"""


def m9_crc32(data: bytes) -> int:
    """
    Exact CRC-32 implemented in BF547 @ 0x000d3300 (table @ 0x000fb570):
      poly = 0xEDB88320 (reflected), init = 0x00000000, xorout = 0x00000000.
    """
    return (zlib.crc32(data, 0xFFFFFFFF) ^ 0xFFFFFFFF) & 0xFFFFFFFF


def xor_transform(data: bytes, key: bytes) -> bytes:
    k = len(key)
    out = bytearray(len(data))
    for off in range(0, len(data), k):
        chunk = data[off:off + k]
        n = len(chunk)
        out[off:off + n] = bytes(a ^ b for a, b in zip(chunk, key[:n]))
    return bytes(out)


def build_pwad_from_entries(entries: list[tuple[bytes, bytes]]) -> bytes:
    """Build a standard 4-byte aligned PWAD container from [(raw_name_8b, blob), ...]."""
    numlumps = len(entries)
    infotableofs = 12
    cur_off = 12 + numlumps * 16
    dir_entries = bytearray()
    body = bytearray()
    for raw_name, blob in entries:
        assert len(raw_name) == 8
        pad = (4 - (cur_off % 4)) % 4
        if pad:
            body.extend(b"\x00" * pad)
            cur_off += pad
        dir_entries.extend(struct.pack("<II8s", cur_off, len(blob), raw_name))
        body.extend(blob)
        cur_off += len(blob)
    header = struct.pack("<4sII", b"PWAD", numlumps, infotableofs)
    return header + bytes(dir_entries) + bytes(body)


def pack_pwad(dir_path: Path, preserve_layout: bool = False) -> bytes:
    manifest = json.loads((dir_path / "manifest.json").read_text(encoding="utf-8"))
    lumps_meta = manifest["lumps"]
    numlumps = len(lumps_meta)

    lump_blobs = []
    for entry in lumps_meta:
        if entry["is_pwad"]:
            blob = pack_pwad(dir_path / entry["dir"], preserve_layout=preserve_layout)
        else:
            blob = (dir_path / entry["file"]).read_bytes()
        lump_blobs.append((entry, blob))

    if preserve_layout:
        total_size = manifest["total_size"]
        out = bytearray(total_size)
        struct.pack_into("<4sII", out, 0, b"PWAD", numlumps, manifest["infotableofs"])
        for idx, (entry, blob) in enumerate(lump_blobs):
            filepos = entry["filepos"]
            raw_name = bytes.fromhex(entry["raw_name_hex"])
            if len(blob) != entry["size"]:
                raise ValueError(
                    f"Lump {entry['name']} size changed ({entry['size']} -> {len(blob)}); "
                    "cannot use preserve_layout=True."
                )
            struct.pack_into("<II8s", out, manifest["infotableofs"] + idx * 16, filepos, len(blob), raw_name)
            out[filepos:filepos + len(blob)] = blob
        return bytes(out)

    entries = [(bytes.fromhex(e["raw_name_hex"]), b) for e, b in lump_blobs]
    return build_pwad_from_entries(entries)


def repack_upd(
    extracted_root: Path,
    out_upd: Path,
    preserve_layout: bool = False,
    luts_only: bool = False,
    luts_gui_only: bool = False,
) -> None:
    key_full = (extracted_root / "xor_key_4084.bin").read_bytes()
    key = key_full[:XOR_KEY_LEN]
    if len(key) != XOR_KEY_LEN:
        raise ValueError(f"Expected {XOR_KEY_LEN}-byte XOR key, got {len(key)}")

    unpacked_dir = extracted_root / "unpacked"
    if luts_gui_only:
        luts_pwad = pack_pwad(unpacked_dir / "01_LUTS", preserve_layout=preserve_layout)
        gui_pwad = pack_pwad(unpacked_dir / "04_GUI", preserve_layout=preserve_layout)
        pwad_bytes = build_pwad_from_entries([
            (b"RULES\x00\x00\x00", LUTS_GUI_ONLY_RULES_XML),
            (b"LUTS\x00\x00\x00\x00", luts_pwad),
            (b"GUI\x00\x00\x00\x00\x00", gui_pwad),
        ])
    elif luts_only:
        luts_pwad = pack_pwad(unpacked_dir / "01_LUTS", preserve_layout=preserve_layout)
        pwad_bytes = build_pwad_from_entries([
            (b"RULES\x00\x00\x00", LUTS_ONLY_RULES_XML),
            (b"LUTS\x00\x00\x00\x00", luts_pwad),
        ])
    else:
        pwad_bytes = pack_pwad(unpacked_dir, preserve_layout=preserve_layout)

    enc_payload = xor_transform(pwad_bytes, key)
    magic_bytes = struct.pack("<I", FOOTER_MAGIC)
    crc = m9_crc32(enc_payload + magic_bytes)
    crc_bytes = struct.pack("<I", crc)

    final_upd = enc_payload + magic_bytes + crc_bytes
    out_upd.write_bytes(final_upd)
    mode = "LUTS+GUI-ONLY" if luts_gui_only else ("LUTS-ONLY" if luts_only else ("PRESERVE-LAYOUT" if preserve_layout else "FULL"))
    print(f"Repacked [{mode}] -> {out_upd}")
    print(f"  Payload size : {len(pwad_bytes)} bytes (0x{len(pwad_bytes):x})")
    print(f"  Total size   : {len(final_upd)} bytes (0x{len(final_upd):x})")
    print(f"  Footer magic : 0x{FOOTER_MAGIC:08x}")
    print(f"  Footer CRC32 : 0x{crc:08x}")
    print(f"  SHA-256      : {hashlib.sha256(final_upd).hexdigest()}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    root = Path(args[0]) if len(args) > 0 else Path("extracted")
    out = Path(args[1]) if len(args) > 1 else Path("repacked.upd")
    repack_upd(
        root,
        out,
        preserve_layout="--preserve-layout" in flags,
        luts_only="--luts-only" in flags,
        luts_gui_only="--luts-gui-only" in flags,
    )
