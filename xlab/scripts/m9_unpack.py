#!/usr/bin/env python3
"""
Leica M9 (.upd) Firmware Unpacker & Repacker
Handles:
  1. 4084-byte (0x0ff4) repeating XOR obfuscation
  2. Trailing 8-byte footer (magic 0x12345678 + 4-byte checksum)
  3. Recursive PWAD container extraction with JSON manifest for bit-exact repacking
"""

import json
import os
import struct
import sys
from pathlib import Path

XOR_KEY_LEN = 4084  # 0x0ff4
FOOTER_MAGIC = 0x12345678


def find_xor_key(data: bytes) -> bytes:
    """Recover the exact 4084-byte repeating XOR key from zero-padded aligned blocks."""
    k = XOR_KEY_LEN
    for off in range(0, len(data) - k * 2, k):
        if data[off:off + k] == data[off + k:off + k * 2]:
            cand = data[off:off + k]
            hdr = bytes(data[i] ^ cand[i] for i in range(4))
            if hdr == b"PWAD":
                return cand
    raise ValueError("Could not automatically recover 4084-byte XOR key matching PWAD header")


def xor_transform(data: bytes, key: bytes) -> bytes:
    k = len(key)
    out = bytearray(len(data))
    # Fast chunked XOR
    for off in range(0, len(data), k):
        chunk = data[off:off + k]
        n = len(chunk)
        out[off:off + n] = bytes(a ^ b for a, b in zip(chunk, key[:n]))
    return bytes(out)


def safe_name(raw_name: bytes, index: int) -> str:
    # PWAD lump names are 8 bytes, NUL-terminated (sometimes with garbage after NUL!)
    nul = raw_name.find(b"\x00")
    if nul != -1:
        clean = raw_name[:nul]
    else:
        clean = raw_name
    text = clean.decode("ascii", errors="replace").strip()
    if not text:
        text = f"lump_{index}"
    # Sanitize filesystem chars
    for ch in ("/", "\\", ":", "*", "?", '"', "<", ">", "|"):
        text = text.replace(ch, "_")
    return text


def extract_pwad(buf: bytes, out_dir: Path) -> dict:
    magic, numlumps, infotableofs = struct.unpack("<4sII", buf[:12])
    if magic != b"PWAD":
        raise ValueError(f"Expected PWAD magic, got {magic!r}")

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "type": "PWAD",
        "total_size": len(buf),
        "numlumps": numlumps,
        "infotableofs": infotableofs,
        "lumps": [],
    }

    for idx in range(numlumps):
        entry_off = infotableofs + idx * 16
        filepos, size, raw_name = struct.unpack("<II8s", buf[entry_off:entry_off + 16])
        name = safe_name(raw_name, idx)
        lump_data = buf[filepos:filepos + size]

        entry_info = {
            "index": idx,
            "name": name,
            "raw_name_hex": raw_name.hex(),
            "filepos": filepos,
            "size": size,
            "is_pwad": len(lump_data) >= 12 and lump_data[:4] == b"PWAD",
        }

        if entry_info["is_pwad"]:
            sub_dir = out_dir / f"{idx:02d}_{name}"
            # Also save raw lump for easy reference
            raw_path = out_dir / f"{idx:02d}_{name}.pwad"
            raw_path.write_bytes(lump_data)
            entry_info["dir"] = str(sub_dir.name)
            entry_info["raw_file"] = str(raw_path.name)
            entry_info["sub_manifest"] = extract_pwad(lump_data, sub_dir)
        else:
            ext = ".bin"
            if name == "RULES":
                ext = ".xml"
            elif name == "BODY":
                ext = ".srec"
            elif name == "FPGA":
                ext = ".coe"
            elif name.endswith(".map"):
                ext = ""
            elif lump_data[:2] == b"\xff\xd8":
                ext = ".jpg"
            elif lump_data[36:40] == b"acsp":
                ext = ".icc"
            file_path = out_dir / f"{idx:02d}_{name}{ext}"
            file_path.write_bytes(lump_data)
            entry_info["file"] = str(file_path.name)

        manifest["lumps"].append(entry_info)

    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def unpack_upd(upd_path: Path, out_root: Path) -> None:
    raw = upd_path.read_bytes()
    out_root.mkdir(parents=True, exist_ok=True)

    # Split footer (last 8 bytes are NOT XORed; magic is 0x12345678 little-endian)
    footer_magic, footer_cksum = struct.unpack("<II", raw[-8:])
    if footer_magic != FOOTER_MAGIC:
        raise ValueError(f"Unexpected footer magic: 0x{footer_magic:08x}")

    payload_enc = raw[:-8]
    key = find_xor_key(payload_enc)
    payload_dec = xor_transform(payload_enc, key)

    (out_root / "xor_key_4084.bin").write_bytes(key)
    (out_root / "decrypted_payload.pwad").write_bytes(payload_dec)

    pwad_dir = out_root / "unpacked"
    manifest = extract_pwad(payload_dec, pwad_dir)

    top_meta = {
        "source_file": str(upd_path),
        "total_size": len(raw),
        "payload_size": len(payload_enc),
        "xor_key_len": len(key),
        "footer_magic": f"0x{footer_magic:08x}",
        "footer_checksum": f"0x{footer_cksum:08x}",
        "manifest": manifest,
    }
    (out_root / "firmware_meta.json").write_text(json.dumps(top_meta, indent=2), encoding="utf-8")
    print(f"Unpacked {upd_path.name} -> {out_root}")
    print(f"  Payload size : {len(payload_enc)} bytes (0x{len(payload_enc):x})")
    print(f"  XOR key len  : {len(key)} bytes")
    print(f"  Footer magic : 0x{footer_magic:08x}")
    print(f"  Footer cksum : 0x{footer_cksum:08x}")


if __name__ == "__main__":
    upd = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("firmware/m9-1_216.upd")
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("extracted")
    unpack_upd(upd, out)
