#!/usr/bin/env python3
"""
Leica M9 L2 GUI Translation Tool (04_GUI/00_TRANS.bin)
Exact binary format reverse-engineered from Leica M9 v1.216:
  - 0x0000 .. 0x0007 : Header u32[2] = (1, 0)
  - 0x0008 .. 0x0287 : 10 x 64-byte language directory slots (8 populated + 2 zero slots):
                       name[52] (NUL-padded ASCII, e.g. 'zh_s.qm'),
                       count (u32), idx_off (u32), str_off (u32)
  - For each language:
      * Index table @ idx_off : count x (src_off: u32, dst_off: u32)
        CRITICAL: Entries MUST remain sorted in DESCENDING byte order of src_en
        (BF547 uses binary search on this exact ordering!).
      * String pool @ str_off : UTF-8 NUL-terminated strings padded with 0xFD
        to 4-byte boundaries (specifically 1..4 bytes of 0xFD so each string
        consumes ((len(utf8) + 1 + 4) & ~3) bytes).
"""

from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

TRANS_STOCK_SIZE = 131704
NUM_LANG_SLOTS = 10


def pad_fd_string(b: bytes) -> bytes:
    """NUL-terminate + pad with 1..4 bytes of 0xFD to 4-byte boundary (exact Leica M9 format)."""
    raw = b + b"\x00"
    rem = len(raw) % 4
    pad_len = 4 - rem  # 1..4 bytes of 0xFD (if rem==0 -> 4 bytes of 0xFD!)
    return raw + (b"\xfd" * pad_len)


def parse_trans(buf: bytes) -> dict:
    hdr0, hdr1 = struct.unpack_from("<2I", buf, 0)
    langs = []
    for i in range(NUM_LANG_SLOTS):
        base = 8 + i * 64
        raw_name = buf[base : base + 52]
        cnt, idx_off, str_off = struct.unpack_from("<III", buf, base + 52)
        name = raw_name.split(b"\x00", 1)[0].decode("ascii", errors="replace")
        if not name and cnt == 0:
            langs.append({"slot": i, "empty": True, "raw_name_hex": raw_name.hex()})
            continue
        pairs = []
        for j in range(cnt):
            o1, o2 = struct.unpack_from("<II", buf, idx_off + j * 8)
            e1 = buf.find(b"\x00", str_off + o1)
            e2 = buf.find(b"\x00", str_off + o2)
            src_b = buf[str_off + o1 : e1]
            dst_b = buf[str_off + o2 : e2]
            pairs.append({
                "src": src_b.decode("utf-8", errors="replace"),
                "dst": dst_b.decode("utf-8", errors="replace"),
                "src_hex": src_b.hex(),
                "dst_hex": dst_b.hex(),
            })
        langs.append({
            "slot": i,
            "empty": False,
            "name": name,
            "raw_name_hex": raw_name.hex(),
            "count": cnt,
            "orig_idx_off": idx_off,
            "orig_str_off": str_off,
            "pairs": pairs,
        })
    return {"header": [hdr0, hdr1], "total_size": len(buf), "languages": langs}


def build_trans(
    parsed: dict,
    zh_s_overrides: dict[str, str] | None = None,
    target_size: int | None = TRANS_STOCK_SIZE,
    lang_overrides: dict[str, dict[str, str]] | None = None,
) -> bytes:
    """
    Rebuild 00_TRANS.bin.
    - Applies lang_overrides ({lang_name: {src_en: new_dst}}) across any of the 8 languages
      (de.qm, fr.qm, it.qm, es.qm, jp.qm, zh.qm, zh_s.qm, ru.qm).
    - Also accepts legacy zh_s_overrides ({src_en: new_dst_zh}) for 'zh_s.qm' (merged on top).
    - Preserves exact descending order of src_en (required by BF547 binary search).
    - If target_size is set (default 131,704 bytes = exact stock size), verifies
      the rebuilt table fits within target_size and pads trailing bytes with 0x00
      so GUI PWAD size never grows past the stock FIS flash partition limit.
    """
    merged_overrides: dict[str, dict[str, str]] = {}
    if lang_overrides:
        for lname, mapping in lang_overrides.items():
            if mapping:
                merged_overrides[lname] = dict(mapping)
    if zh_s_overrides:
        merged_overrides.setdefault("zh_s.qm", {}).update(zh_s_overrides)

    hdr0, hdr1 = parsed["header"]
    header = bytearray(8 + NUM_LANG_SLOTS * 64)
    struct.pack_into("<2I", header, 0, hdr0, hdr1)

    body = bytearray()
    base_data_off = len(header)  # 0x0288 = 648

    for lang in parsed["languages"]:
        slot = lang["slot"]
        slot_off = 8 + slot * 64
        if lang.get("empty"):
            header[slot_off : slot_off + 52] = bytes.fromhex(lang["raw_name_hex"])
            struct.pack_into("<III", header, slot_off + 52, 0, 0, 0)
            continue

        pairs = lang["pairs"]
        cnt = len(pairs)
        idx_off = base_data_off + len(body)
        idx_bytes = bytearray(cnt * 8)
        pool = bytearray()

        ov_map = merged_overrides.get(lang["name"])
        for j, p in enumerate(pairs):
            src_b = bytes.fromhex(p["src_hex"])
            if ov_map and p["src"] in ov_map:
                dst_b = ov_map[p["src"]].encode("utf-8")
            else:
                dst_b = bytes.fromhex(p["dst_hex"])

            o1 = len(pool)
            pool.extend(pad_fd_string(src_b))
            o2 = len(pool)
            pool.extend(pad_fd_string(dst_b))
            struct.pack_into("<II", idx_bytes, j * 8, o1, o2)

        str_off = idx_off + len(idx_bytes)
        body.extend(idx_bytes)
        body.extend(pool)

        header[slot_off : slot_off + 52] = bytes.fromhex(lang["raw_name_hex"])
        struct.pack_into("<III", header, slot_off + 52, cnt, idx_off, str_off)

    out = bytes(header) + bytes(body)
    if target_size is not None:
        if len(out) > target_size:
            raise ValueError(
                f"Rebuilt 00_TRANS.bin ({len(out)} B) exceeds stock limit ({target_size} B) by {len(out) - target_size} B! "
                "Please shorten one or more translated strings."
            )
        if len(out) < target_size:
            out += b"\x00" * (target_size - len(out))
    return out


def verify_trans_bytes(buf: bytes, stock_max_size: int = TRANS_STOCK_SIZE) -> tuple[bool, list[str], dict]:
    """Validate 00_TRANS.bin integrity for T8 acceptance testing."""
    issues = []
    if len(buf) > stock_max_size:
        issues.append(f"00_TRANS.bin 体积 {len(buf)} 超出原厂上限 {stock_max_size}")
    parsed = parse_trans(buf)
    if parsed["header"] != [1, 0]:
        issues.append(f"头部魔数异常: {parsed['header']}")

    lang_stats = {}
    for lang in parsed["languages"]:
        if lang.get("empty"):
            continue
        name = lang["name"]
        pairs = lang["pairs"]
        srcs = [bytes.fromhex(p["src_hex"]) for p in pairs]
        if srcs != sorted(srcs, reverse=True):
            issues.append(f"{name} 源字符串索引未严格降序排列（会破坏 BF547 二分查找）")
        # Validate UTF-8 decodability of every dst string
        for p in pairs:
            try:
                bytes.fromhex(p["dst_hex"]).decode("utf-8")
            except UnicodeDecodeError:
                issues.append(f"{name} 存在非法 UTF-8 字节序列 (src={p['src']!r})")
                break
        lang_stats[name] = len(pairs)

    return len(issues) == 0, issues, {"size": len(buf), "languages": lang_stats}


if __name__ == "__main__":
    trans_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
        "extracted/unpacked/04_GUI/00_TRANS.bin"
    )
    orig = trans_path.read_bytes()
    parsed = parse_trans(orig)
    rebuilt = build_trans(parsed, zh_s_overrides=None, target_size=None)
    h_orig = hashlib.sha256(orig).hexdigest()
    h_reb = hashlib.sha256(rebuilt).hexdigest()
    print(f"Orig size    : {len(orig)} B, SHA-256 = {h_orig}")
    print(f"Rebuilt size : {len(rebuilt)} B, SHA-256 = {h_reb}")
    print(f"Bit-exact    : {orig == rebuilt}")
    if orig != rebuilt:
        # Find first diff
        for i in range(min(len(orig), len(rebuilt))):
            if orig[i] != rebuilt[i]:
                print(f"First diff at 0x{i:06x}: orig=0x{orig[i]:02x} rebuilt=0x{rebuilt[i]:02x}")
                print("  orig ctx   :", orig[max(0,i-16):i+16].hex())
                print("  rebuilt ctx:", rebuilt[max(0,i-16):i+16].hex())
                break
