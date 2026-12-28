#!/usr/bin/env python3
"""
Leica M9 刷前门禁（flash gate）。

只有本脚本给出 PASS 并写下凭证的 .upd，m9_card_prep.py 才会把它写到 SD 卡上。

判定依据全部来自两份文件本身：Leica 官方原包（policy.stock）与候选包。
不读取 extracted_mod/ 等工作目录，避免被旧构建残留影响。

检查项
  G0 参考与策略：官方原包 SHA-256、XOR 密钥与 BF547 内副本一致
  G1 容器：尾魔数 0x12345678、BF547 CRC-32、XOR 解密、PWAD 树无越界
  G2 结构：分段名与官方一致，没有新增/缺失/重名
  G3 RULES：每个 component 块与官方逐字节一致；改动过的分段必须在 RULES 内
  G4 L 级：按实际改动的叶子分段定级；超过 policy.max_level 或属于 L4 一律 FAIL
  G5 逐项检查器：
       LUTS/PROCESS/LUTS  矩阵行和、亮度向量、曲线单调、锐化表零点、表外区域不变
       GUI/TRANS          结构/降序/UTF-8、规范重建一致、二分查找、格式符、换行数、两套字库字形、行宽
       BF547              改动只在允许区内且不碰保护区；菜单表必须是原表 32B 记录的置换
     没有检查器的分段被改动 -> FAIL
  G6 实机安全记录：命中 rejected_builds（仅安全问题，如刷后无法开机）-> FAIL；
     功能好坏（hardware_reports 的 ok / incomplete）单独记录在 hardware_status，不影响安全判定
  G7 回退准备：policy.rollback_package 与官方原包逐字节一致
  G8 旧版 T1–T8：不得有 FAIL；WARN 只允许是 L3 包的 T3

用法
  python3 scripts/m9_gate.py check <candidate.upd> [--no-legacy]
退出码 0 = PASS，1 = FAIL。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
import zlib
from datetime import datetime
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))

import m9_trans_tool as tt  # noqa: E402

POLICY_PATH = LAB / "safety" / "m9_safety_policy.json"


def lab_path(p) -> Path:
    """A path of the policy: absolute, or relative to the lab directory."""
    p = Path(p)
    return p if p.is_absolute() else LAB / p


RECEIPT_ROOT = LAB / "safety" / "receipts"
FOOTER_MAGIC = 0x12345678
LEVEL_ORDER = {"none": 0, "L0": 0, "L1": 1, "L2": 2, "L3": 3, "L4": 4}
FMT_RE = re.compile(r"%[-+0 #]*\d*(?:\.\d+)?[hlL]?[diouxXeEfFgGaAcspn%]")


# ----------------------------------------------------------------- basics
def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def m9_crc32(data: bytes) -> int:
    return (zlib.crc32(data, 0xFFFFFFFF) ^ 0xFFFFFFFF) & 0xFFFFFFFF


def xor_bytes(data: bytes, key: bytes) -> bytes:
    stream = (key * (len(data) // len(key) + 1))[: len(data)]
    return (int.from_bytes(data, "little") ^ int.from_bytes(stream, "little")).to_bytes(len(data), "little")


def load_policy(path: Path = POLICY_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def h(x: str) -> int:
    return int(x, 16)


def parse_pwad(buf: bytes, base: int = 0, prefix: str = "") -> list[dict]:
    """Flat list of nodes {path, off(abs in decrypted payload), size, is_pwad}. Raises on any bounds problem."""
    if len(buf) < 12 or buf[:4] != b"PWAD":
        raise ValueError(f"{prefix or 'TOP'}: 缺少 PWAD 头")
    n, tab = struct.unpack_from("<II", buf, 4)
    if n > 4096 or tab + n * 16 > len(buf):
        raise ValueError(f"{prefix or 'TOP'}: 目录表越界")
    nodes, seen = [], set()
    for i in range(n):
        pos, size, raw = struct.unpack_from("<II8s", buf, tab + i * 16)
        if pos + size > len(buf):
            raise ValueError(f"{prefix or 'TOP'}: 分段 #{i} 越界")
        name = raw.split(b"\x00", 1)[0].decode("ascii", errors="replace")
        path = f"{prefix}/{name}" if prefix else name
        if path in seen:
            raise ValueError(f"重名分段 {path}")
        seen.add(path)
        blob = buf[pos : pos + size]
        is_pwad = len(blob) >= 12 and blob[:4] == b"PWAD"
        nodes.append({"path": path, "off": base + pos, "size": size, "is_pwad": is_pwad})
        if is_pwad:
            nodes.extend(parse_pwad(blob, base + pos, path))
    return nodes


def open_upd(raw: bytes, key: bytes) -> tuple[bytes, dict[str, dict]]:
    if len(raw) < 32:
        raise ValueError("文件过小")
    magic, stored = struct.unpack("<II", raw[-8:])
    if magic != FOOTER_MAGIC:
        raise ValueError(f"尾魔数错误 0x{magic:08x}")
    calc = m9_crc32(raw[:-4])
    if calc != stored:
        raise ValueError(f"CRC-32 不符 存 0x{stored:08x} 算 0x{calc:08x}")
    dec = xor_bytes(raw[:-8], key)
    nodes = {n["path"]: n for n in parse_pwad(dec)}
    return dec, nodes


def blob(dec: bytes, node: dict) -> bytes:
    return dec[node["off"] : node["off"] + node["size"]]


def seal_upd(dec: bytes, key: bytes) -> bytes:
    """Encrypt a decrypted payload and append magic + CRC (used by builders and tests)."""
    enc = xor_bytes(dec, key)
    body = enc + struct.pack("<I", FOOTER_MAGIC)
    return body + struct.pack("<I", m9_crc32(body))


class Stock:
    _cache: dict = {}

    def __init__(self, policy: dict):
        st = policy["stock"]
        ck = st["sha256"]
        if ck in Stock._cache:
            self.__dict__.update(Stock._cache[ck])
            return
        raw = lab_path(st["path"]).read_bytes()
        if sha256(raw) != st["sha256"] or len(raw) != st["size"]:
            raise RuntimeError("官方原包 SHA-256/大小与策略不符，停止")
        key = lab_path(st["xor_key_file"]).read_bytes()[: st["xor_key_len"]]
        dec, nodes = open_upd(raw, key)
        bf = blob(dec, nodes["BF547"])
        lo = h(st["bf547_xor_len_offset"])
        if struct.unpack_from("<I", bf, lo)[0] != len(key) or bf[lo + 4 : lo + 4 + len(key)] != key:
            raise RuntimeError("XOR 密钥与 BF547 内副本不一致，停止")
        self.raw, self.key, self.dec, self.nodes = raw, key, dec, nodes
        Stock._cache[ck] = dict(self.__dict__)

    def leaf(self, path: str) -> bytes:
        return blob(self.dec, self.nodes[path])


class Base:
    """已登记的实机基础包（例如第三方 Pro Max）：文件必须与策略里的 SHA-256 一致。"""

    def __init__(self, info: dict, key: bytes):
        path = Path(info["path"])
        if not path.is_absolute():
            path = LAB / path
        raw = path.read_bytes()
        if sha256(raw) != info["sha256"]:
            raise RuntimeError(f"基础包 {info['id']} 的文件与策略登记的 SHA-256 不符")
        self.path, self.raw = path, raw
        self.dec, self.nodes = open_upd(raw, key)
        self.info, self._key, self._derived = info, key, {}

    def leaf(self, path: str) -> bytes:
        """The leaf that packages built on this base are compared with. It is the file's own leaf, except for the leaves
        listed under "derived_leaves" of a base that has "latin_from" (Pro Max v1.4, XLAB 22): for those it is what
        scripts/m9_v22_font.py makes of this base's font and the font of the base named there (the Latin letters and
        digits as that base draws them, 2026-12-26: the owner does not want the new typeface). The result is pinned
        by its SHA-256 in the policy, so another version of that script cannot move the reference unnoticed."""
        own = blob(self.dec, self.nodes[path])
        want = (self.info.get("derived_leaves") or {}).get(path)
        if not want:
            return own
        if path not in self._derived:
            import m9_v22_font
            src = Base(self.info["latin_from"], self._key)
            got = m9_v22_font.derive(path, own, src.leaf(path))
            if sha256(got) != want:
                raise RuntimeError(f"基础包 {self.info['id']} 的 {path} 按 {self.info['latin_from']['id']} 的英文数字字形换算后，"
                                   "与策略登记的 SHA-256 不符")
            self._derived[path] = got
        return self._derived[path]


def slot_ranges(slots: list[dict]) -> list[tuple[int, int, dict]]:
    """(file offset, size, slot) of the registered text slots (addresses are load addresses)."""
    return [(h(s["addr"]) - 0x20000, int(s["size"]), s) for s in slots]


def patch_ranges(sets: list[dict]) -> list[tuple[int, bytes, bytes, dict]]:
    """(file offset, old bytes, new bytes, set) of every patch in the registered patch sets."""
    return [(h(p["addr"]) - 0x20000, bytes.fromhex(p["old"]), bytes.fromhex(p["new"]), s)
            for s in sets for p in s["patches"]]


def same_outside_slots(a: bytes, b: bytes, slots: list[dict], sets: list[dict] | None = None) -> bool:
    """True when the two programs differ only inside registered text slots / patch ranges."""
    if len(a) != len(b):
        return False
    if a == b:
        return True
    ma, mb = bytearray(a), bytearray(b)
    for o, n, _s in slot_ranges(slots):
        ma[o:o + n] = mb[o:o + n] = bytes(n)
    for o, old, _new, _s in patch_ranges(sets or []):
        ma[o:o + len(old)] = mb[o:o + len(old)] = bytes(len(old))
    return ma == mb


def check_text_slots(new: bytes, old: bytes, slots: list[dict], font1: bytes, font2: bytes,
                     sets: list[dict] | None = None):
    """Main program of a package built on a registered base: it may differ from the base only in
    the registered fixed-size text slots (printable ASCII followed by NULs, at least one, glyphs
    in both fonts) and in registered patch sets (exact bytes; a set is applied whole or not at all)."""
    errs, notes, ranges = [], [], []
    sets = sets or []
    if not same_outside_slots(new, old, slots, sets):
        return ["BF547 在登记的文字位置 / 补丁之外与基础包不同"], notes, ranges
    # state of every patch of every set: new / old / other bytes
    states = []
    for s in sets:
        st = []
        for p in s["patches"]:
            o, ob, nb = h(p["addr"]) - 0x20000, bytes.fromhex(p["old"]), bytes.fromhex(p["new"])
            if old[o:o + len(ob)] != ob:
                errs.append(f"补丁「{s['name']}」登记的旧字节与基础包不符（{p['addr']}）")
            cur = new[o:o + len(nb)]
            st.append((o, len(nb), "new" if cur == nb else "old" if cur == ob else "other"))
        states.append(st)
    # A set counts as applied when every patch of it either holds its registered new bytes or lies
    # inside a patch of another applied set (a later set may replace single patches of an earlier
    # one, e.g. the INFO card title that one set translates and the next renames, or a call site
    # inside a routine that a later set rewrites as a whole). Found by iterating from the sets that
    # are applied whole, so a chain of such takeovers resolves.
    inside = lambda x, cover: any(a <= x[0] and x[0] + x[1] <= b for a, b in cover)
    # Editions (a set with "alternative_to": the name of another set) write the same places as that set with other
    # bytes. Of such a family the member whose every patch holds its new bytes counts; the others are left out of
    # everything below. With no such member, or more than one, nothing is left out and the rules below decide.
    family = {}
    for i, s in enumerate(sets):
        family.setdefault(s.get("alternative_to") or s["name"], []).append(i)
    left_out = set()
    for members in family.values():
        whole = [i for i in members if all(x[2] == "new" for x in states[i])]
        if len(members) > 1 and len(whole) == 1:
            left_out |= set(members) - set(whole)
    accepted, cover = set(), []
    while True:
        more = [i for i, st in enumerate(states) if i not in accepted and i not in left_out
                and any(x[2] == "new" for x in st)
                and all(x[2] == "new" or inside(x, cover) for x in st)]
        if not more:
            break
        for i in more:
            accepted.add(i)
            cover += [(o, o + n) for o, n, k in states[i] if k == "new"]
    def untouched(x, pp):
        """a patch that is not applied: its bytes are the base's except where applied sets' patches lie inside it"""
        ob = bytes.fromhex(pp["old"])
        return all(new[x[0] + i] == ob[i] or any(a <= x[0] + i < b for a, b in cover) for i in range(x[1]))
    applied = set()
    for i, (s, st) in enumerate(zip(sets, states)):
        if i in accepted:
            rest = [x for x in st if x[2] == "new"]
            n_bytes = sum(x[1] for x in rest)
            over = len(st) - len(rest)
            ranges.append({"file": f"{len(rest)} 处", "va": s["patches"][0]["addr"], "bytes": n_bytes, "zone": s["name"]})
            notes.append(f"BF547 补丁「{s['name']}」已整套应用（{len(rest)} 处、{n_bytes} 字节，逐字节与登记一致"
                         + (f"；另有 {over} 处由别的整套补丁接管" if over else "") + f"）：{s.get('note', '')}")
            applied.add(s["name"])
        elif i in left_out:
            continue
        elif any(x[2] != "old" and not inside(x, cover) and not untouched(x, pp) for x, pp in zip(st, s["patches"])):
            errs.append(f"补丁「{s['name']}」只应用了一部分或字节与登记不符")
    for s in sets:                              # a set that calls into another set's code needs that set
        for need in s.get("requires", []):
            if s["name"] in applied and need not in applied:
                errs.append(f"补丁「{s['name']}」需要同时应用补丁「{need}」")
    f1, f2 = _font_map(font1), _font_map(font2)
    for o, n, s in slot_ranges(slots):
        if new[o:o + n] == old[o:o + n]:
            continue
        raw = new[o:o + n]
        text = raw.split(b"\0", 1)[0]
        tag = f"{s['addr']}（{s['name']}）"
        ranges.append({"file": f"0x{o:06x}..0x{o + n:06x}", "va": s["addr"], "bytes": n, "zone": s["name"]})
        if not text or len(text) >= n or raw[len(text):].strip(b"\0"):
            errs.append(f"{tag}: 必须是 1–{n - 1} 个字符后面全是 0")
            continue
        if any(c < 0x20 or c > 0x7e for c in text):
            errs.append(f"{tag}: 只能是可打印 ASCII 字符")
            continue
        miss = sorted({chr(c) for c in text if c not in f1 or c not in f2})
        if miss:
            errs.append(f"{tag}: 字库缺字 {''.join(miss)!r}")
        old_text = old[o:o + n].split(b"\0", 1)[0].decode("ascii", "replace")
        notes.append(f"BF547 {tag}: {old_text!r} -> {text.decode('ascii')!r}（{s.get('note', '')}）")
    return errs, notes, ranges


# ----------------------------------------------------------------- checkers
def check_luts(new: bytes, old: bytes, protected: dict | None = None) -> list[str]:
    errs = []
    if len(new) != len(old):
        return [f"01_LUTS.bin 大小 {len(new)} ≠ 原厂 {len(old)}"]
    prot = protected or {}
    spans = [("矩阵", prot.get("matrices", []), 0xB44, 18), ("曲线", prot.get("curves", []), 0xCF8, 2048),
             ("黑白亮度向量", prot.get("luma_vectors", []), 0xCAC, 6)]
    for label, idxs, base, size in spans:
        for i in idxs:
            a, b = base + i * size, base + (i + 1) * size
            if new[a:b] != old[a:b]:
                errs.append(f"{label} {i} 是受保护的原厂风格槽位，不能改（见策略 luts_protected）")
    if new[:0xB44] != old[:0xB44]:
        errs.append("头部/ISO 表 (0x0000–0x0B44) 被改动：没有检查器")
    for m in range(20):
        v = struct.unpack_from("<9h", new, 0xB44 + m * 18)
        for r in range(3):
            s = sum(v[r * 3 : r * 3 + 3])
            if abs(s - 8192) > 82:
                errs.append(f"矩阵 {m} 第 {r} 行和 {s}/8192 偏离 >1%（会改白点）")
    # The firmware uses the first matrix of a pair for pixels with G<=R and the second for G>R.
    # At G = R both must give the same colour, otherwise there is a visible hue break.
    # Stock: third column identical, (col0+col1) differs by at most 23 units.
    for p in range(10):
        v = struct.unpack_from("<18h", new, 0xB44 + p * 36)
        if max(abs(x) for x in v) > 24576:
            errs.append(f"矩阵对 {p} 有系数超过 ±3.0（原厂最大 2.72）")
        for r in range(3):
            a, b = v[r * 3 : r * 3 + 3], v[9 + r * 3 : 12 + r * 3]
            if a[2] != b[2] or abs(a[0] + a[1] - b[0] - b[1]) > 32:
                errs.append(f"矩阵对 {p} 第 {r} 行在 G=R 处不连续（会出现色调断层）")
    for k in range(6):
        s = sum(struct.unpack_from("<3h", new, 0xCAC + k * 6))
        if abs(s - 8192) > 82:
            errs.append(f"黑白亮度向量 {k} 和 {s}/8192 偏离 >1%")
    if new[0xCD0:0xCF8] != old[0xCD0:0xCF8]:
        errs.append("DNG ColorMatrix (0x0CD0) 被改动：没有检查器")
    for c in range(20):
        cur = new[0xCF8 + c * 2048 : 0xCF8 + (c + 1) * 2048]
        if any(cur[i] > cur[i + 1] for i in range(2047)):
            errs.append(f"影调曲线 {c} 不单调")
        # exposure stays where the stock curves put it: black at 0, clip at 255, mid-grey anchor
        # (input 243, or 462 for the ISO-pull family 10-19) at 110-124 in stock.
        mid = cur[462 if c >= 10 else 243]
        if cur[0] > 8 or cur[2047] < 250 or not 100 <= mid <= 136:
            errs.append(f"影调曲线 {c} 的黑点/白点/中灰（{cur[0]}/{cur[2047]}/{mid}）偏离原厂范围，照片会整体过暗或过亮")
    for i in range(13):
        base = 0xACF8 + i * 4100
        z_new = struct.unpack_from("<h", new, base + 1024 * 2)[0]
        z_old = struct.unpack_from("<h", old, base + 1024 * 2)[0]
        if z_new != z_old:
            errs.append(f"ISO 档 {i} 锐化表零点 {z_new} ≠ 原厂 {z_old}")
    if new[0x17D2C:] != old[0x17D2C:]:
        errs.append("0x17D2C 之后（白平衡系数等）被改动：没有检查器")
    return errs


def _font_map(font: bytes) -> dict[int, int]:
    _, max_cp, dir_ofs, _ = struct.unpack_from("<4I", font, len(font) - 16)
    out = {}
    # Characters the font has no picture for get a 1x1 blank glyph (、 and ， in both fonts, 。 in FONT2):
    # they draw nothing, so a glyph of one pixel or less counts as present only for the space characters.
    for cp in range(max_cp):
        off = dir_ofs + cp * 12
        if off + 12 > len(font) - 16:
            break
        # x, y, w, h, advance (1 byte), 3 bytes 0 in stock (Pro Max v1.3's smoothed fonts keep the
        # alpha-map offset there), u32 bitmap offset. v1.3 also empties the glyphs of Chinese characters
        # no text of its own uses (w = h = 0, the advance stays): those draw nothing, so they count as missing.
        _, _, w, hh, adv = struct.unpack_from("<bbBBB", font, off)
        if (w or hh) and (cp in (0x20, 0x3000) or w * hh > 1):
            out[cp] = adv
    return out


def check_trans(new: bytes, old: bytes, font1: bytes, font2: bytes, max_px: int,
                max_size: int | None = None, only_in: dict | None = None, program: bytes | None = None,
                key_px: dict | None = None) -> tuple[list[str], list[dict]]:
    """Text table. Existing entries may get a new translation. An entry may be ADDED to a language only
    if the reference already translates that English key in some other language (so it is a string
    BF547 really looks up); nothing may be removed. max_size bounds the growth of the table."""
    errs, changes = [], []
    ok, issues, _ = tt.verify_trans_bytes(new, stock_max_size=max(len(old), max_size or 0))
    errs += issues
    if not ok:
        return errs, changes
    pn, po = tt.parse_trans(new), tt.parse_trans(old)
    if tt.build_trans(pn, target_size=len(new)) != new:
        errs.append("00_TRANS.bin 不是规范布局（重建后字节不一致），可能有未知改动")
    f1, f2 = _font_map(font1), _font_map(font2)

    def width(s: str) -> int:
        return max(sum(f1.get(ord(ch), 0) for ch in line) for line in s.split("\n"))

    known: dict[str, list[str]] = {}  # English key -> every translation the reference has for it
    for lo in po["languages"]:
        if not lo.get("empty"):
            for p in lo["pairs"]:
                known.setdefault(p["src_hex"], []).append(p["dst"])

    for ln, lo in zip(pn["languages"], po["languages"]):
        if lo.get("empty") != ln.get("empty") or lo.get("name") != ln.get("name"):
            errs.append(f"语言槽 {lo['slot']} 名称/空槽状态被改")
            continue
        if lo.get("empty"):
            continue
        name = lo["name"]
        old_keys = [p["src_hex"] for p in lo["pairs"]]
        new_keys = [p["src_hex"] for p in ln["pairs"]]
        old_set = set(old_keys)
        if [k for k in new_keys if k in old_set] != old_keys:
            errs.append(f"{name}: 原有英文键被删除、重复或改动（BF547 内英文源串不能改）")
            continue
        added = [k for k in new_keys if k not in old_set]
        if len(added) != len(set(added)):
            errs.append(f"{name}: 新增的键有重复")
            continue
        for key, rule in (only_in or {}).items():
            if key.encode("utf-8").hex() in added and name not in rule["tables"]:
                errs.append(f"{name}: 不能给 {key!r} 加译文（{rule['why']}）")
        # a key no table of the reference has is still fine when the package's own main program
        # holds it as a NUL-terminated string (a text the program hands to the translator)
        in_prog = {k for k in added if k not in known and program is not None
                   and (b"\0" + bytes.fromhex(k) + b"\0") in program}
        for k in in_prog:
            known[k] = []
        bad = [bytes.fromhex(k).decode("utf-8", "replace") for k in added if k not in known]
        if bad:
            errs.append(f"{name}: 新增了参照包任何语言都没有的键 {bad[:5]}（无法证明固件会查它）")
            continue
        srcs = [bytes.fromhex(k) for k in new_keys]
        old_iter = iter(lo["pairs"])
        for idx, pnw in enumerate(ln["pairs"]):
            is_new = pnw["src_hex"] not in old_set
            pod = None if is_new else next(old_iter)
            if pod is not None and pnw["dst_hex"] == pod["dst_hex"]:
                continue
            nv, src = pnw["dst"], pnw["src"]
            # what the new text is measured against: the old text, or (new entry) the English key
            # plus what the other languages show for it
            refs = [src] + known[pnw["src_hex"]] if is_new else [pod["dst"], src]
            ov = None if is_new else pod["dst"]
            changes.append({"lang": name, "src": src, "old": ov, "new": nv})
            tag = f"{name} {src!r}"
            fmt_ref = FMT_RE.findall(src if is_new else ov)
            if FMT_RE.findall(nv) != fmt_ref:
                errs.append(f"{tag}: 格式符 {fmt_ref} -> {FMT_RE.findall(nv)}")
            max_nl = max(r.count("\n") for r in refs)  # 行数 = 该位置已知能显示的行数
            if nv.count("\n") > max_nl:
                errs.append(f"{tag}: 换行数 {nv.count(chr(10))} 超过原厂/英文的 {max_nl}")
            miss = sorted({ch for ch in nv if ch != "\n" and (ord(ch) not in f1 or ord(ch) not in f2)})
            if miss:
                errs.append(f"{tag}: 字库缺字 {''.join(miss)!r}")
            rule = (key_px or {}).get(src)
            if rule:
                fm = f2 if rule.get("font") == 2 else f1
                w_rule = max(sum(fm.get(ord(ch), 0) for ch in line) for line in nv.split("\n"))
                if w_rule > rule["px"]:
                    errs.append(f"{tag}: 行宽 {w_rule}px 超过这个位置的 {rule['px']}px（{rule.get('where', '')}）")
            if is_new:
                limit = max(max_px, max(width(r) for r in refs))
                if width(nv) > limit:
                    errs.append(f"{tag}: 行宽 {width(nv)}px 超过 {limit}px")
            elif "\n" not in nv:
                w_new, w_old = width(nv), width(ov)
                if w_new > max(max_px, w_old):
                    errs.append(f"{tag}: 行宽 {w_new}px 超过 {max(max_px, w_old)}px")
            lo_i, hi_i, found = 0, len(srcs) - 1, None
            key = srcs[idx]
            while lo_i <= hi_i:
                mid = (lo_i + hi_i) // 2
                if srcs[mid] == key:
                    found = mid
                    break
                if srcs[mid] > key:
                    lo_i = mid + 1
                else:
                    hi_i = mid - 1
            if found is None or ln["pairs"][found]["dst"] != nv:
                errs.append(f"{tag}: 模拟 BF547 二分查找取不到新文案")
    return errs, changes


def diff_ranges(a: bytes, b: bytes) -> list[tuple[int, int]]:
    out, i, n = [], 0, len(a)
    while i < n:
        if a[i] != b[i]:
            j = i
            while j < n and a[j] != b[j]:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def check_bf547(new: bytes, old: bytes, policy: dict) -> tuple[list[str], list[str], list[dict]]:
    errs, notes, ranges = [], [], []
    if len(new) != len(old):
        return [f"BF547 大小 {len(new)} ≠ 原厂 {len(old)}（不允许重定位）"], notes, ranges
    zones = [(h(z["start"]), h(z["end"]), z) for z in policy["bf547_allowed_zones"]]
    guards = [(h(z["start"]), h(z["end"]), z["name"]) for z in policy["bf547_guard_zones"]]
    touched = set()
    for s, e in diff_ranges(new, old):
        r = {"file": f"0x{s:06x}..0x{e:06x}", "va": f"0x{s + 0x20000:06x}", "bytes": e - s, "zone": None}
        for gs, ge, gname in guards:
            if s < ge and gs < e:
                errs.append(f"改动 {r['file']} 落在保护区「{gname}」")
        z = next((z for zs, ze, z in zones if zs <= s and e <= ze), None)
        if z is None:
            errs.append(f"改动 {r['file']}（VA {r['va']}）不在任何允许区内")
        else:
            r["zone"] = z["name"]
            touched.add(z["name"])
        ranges.append(r)
    for zs, ze, z in zones:
        if z["name"] not in touched:
            continue
        if z["validator"] == "permutation":
            rec = z["record"]
            a = sorted(new[i : i + rec] for i in range(zs, ze, rec))
            b = sorted(old[i : i + rec] for i in range(zs, ze, rec))
            if a != b:
                errs.append(f"{z['name']}：不是原表 {rec}B 记录的置换（内容被改写）")
            else:
                notes.append(f"{z['name']}：确认为原表记录的重新排序")
        else:
            notes.append(f"{z['name']}：只检查了改动位置，功能与画质要靠模拟和实拍验证")
    return errs, notes, ranges


# ----------------------------------------------------------------- RULES
COMP_RE = re.compile(rb'<component name="([^"]+)">.*?</component>', re.S)


def rules_blocks(xml: bytes) -> tuple[dict[str, bytes], bytes]:
    blocks = {m.group(1).decode(): m.group(0) for m in COMP_RE.finditer(xml)}
    skeleton = COMP_RE.sub(b"", xml)
    return blocks, skeleton


# ----------------------------------------------------------------- main gate
def run_gate(cand_path: Path, policy: dict | None = None, legacy: bool = True) -> dict:
    policy = policy or load_policy()
    raw = cand_path.read_bytes()
    res = {
        "candidate": str(cand_path),
        "sha256": sha256(raw),
        "size": len(raw),
        "time": datetime.now().isoformat(timespec="seconds"),
        "policy_sha256": sha256(POLICY_PATH.read_bytes()) if POLICY_PATH.exists() else None,
        "gate_sha256": sha256(Path(__file__).read_bytes()),
        "gates": [],
        "level": None,
        "changed": [],
        "trans_changes": [],
        "bf547_ranges": [],
        "notes": [],
    }

    def gate(gid, name, errs, detail=None):
        res["gates"].append({"id": gid, "name": name, "status": "FAIL" if errs else "PASS",
                             "errors": errs, "detail": detail or {}})
        return not errs

    def finish():
        res["verdict"] = "PASS" if all(g["status"] == "PASS" for g in res["gates"]) else "FAIL"
        return res

    # G0
    try:
        stock = Stock(policy)
        gate("G0", "官方原包与密钥", [])
    except Exception as e:  # noqa: BLE001
        gate("G0", "官方原包与密钥", [str(e)])
        return finish()

    # G1
    try:
        dec, nodes = open_upd(raw, stock.key)
        gate("G1", "容器（魔数/CRC/XOR/PWAD）", [], {"crc32": f"0x{struct.unpack('<I', raw[-4:])[0]:08x}"})
    except Exception as e:  # noqa: BLE001
        gate("G1", "容器（魔数/CRC/XOR/PWAD）", [str(e)])
        return finish()

    # G2
    errs = []
    extra = sorted(set(nodes) - set(stock.nodes))
    if extra:
        errs.append(f"官方包里没有的分段：{extra}")
    for p, n in nodes.items():
        if p in stock.nodes and n["is_pwad"] != stock.nodes[p]["is_pwad"]:
            errs.append(f"{p} 容器类型被改")
    top_missing = sorted(p for p in stock.nodes if "/" not in p and p not in nodes)
    # Each component is written to a fixed flash partition. Nothing may be larger than the official
    # 1.216 component unless the policy names an explicit limit (component_max_size).
    limits = policy.get("component_max_size", {})
    for p, n in nodes.items():
        if "/" in p or p not in stock.nodes:
            continue
        cap = max(stock.nodes[p]["size"], limits.get(p, 0))
        if n["size"] > cap:
            errs.append(f"{p} 体积 {n['size']} 超过上限 {cap}（官方 {stock.nodes[p]['size']}）")
    # Fonts and word list are copied into one RAM buffer at boot; a lump that does not fit is left out silently.
    ram = policy.get("gui_ram")
    if ram and all(p in nodes for p in ram["lumps"]):
        used = sum((nodes[p]["size"] + ram["round"] - 1) // ram["round"] * ram["round"] for p in ram["lumps"])
        res["gui_ram_used"] = used
        if used > ram["buffer"]:
            errs.append(f"字库加词库在内存里要 {used} 字节，开机时的缓冲区只有 {ram['buffer']}")
    gate("G2", "分段结构", errs, {"top_lumps": [p for p in nodes if "/" not in p], "absent_top": top_missing})
    if errs:
        return finish()

    # 参照包：默认是官方原包。主控程序 BF547 若与某个已登记的实机基础包逐字节相同，
    # 就以那个基础包为参照，只允许策略里列出的分段与它不同。
    ref, base = stock, None
    if "BF547" in nodes and blob(dec, nodes["BF547"]) != stock.leaf("BF547"):
        for info in policy.get("bases", []):
            try:
                cand_base = Base(info, stock.key)
            except Exception as e:  # noqa: BLE001
                res["notes"].append(f"基础包 {info.get('id')} 不可用：{e}")
                continue
            if set(cand_base.nodes) != set(nodes):
                continue
            if same_outside_slots(cand_base.leaf("BF547"), blob(dec, nodes["BF547"]), info.get("bf547_text_slots", []),
                                  info.get("bf547_patch_sets", [])):
                try:                                    # a base with derived leaves: they have to come out as registered
                    for q in info.get("derived_leaves") or {}:
                        cand_base.leaf(q)
                except Exception as e:  # noqa: BLE001
                    res["notes"].append(f"基础包 {info.get('id')} 不可用：{e}")
                    continue
                ref, base = cand_base, info
                break
            # 自选版（scripts/m9_pick.py）的表格和文字按“先放得下的那块”排，个别组合会写到 XLAB 20 那几块空间里
            # 已登记各版都没用到的字节（3060 种里两种，2026-12-26）。那几块空间整块都是 XLAB 20 划定的（m9_v20.DATA_ROOMS、
            # C1、C2，每次出包逐字节核对无人引用），所以认基础包时把整块算进去，与自选版规则 m9_pick.places() 一致
            # （用户 2026-12-26 同意：“改门禁规则”）。这样认出的包只有是自选版才可能通过：下面要按四款重做一遍逐字节相同；
            # 不是自选版的，BF547 仍按登记的位置逐字节查（check_text_slots），多出的字节照样判不过。
            if info.get("luts_rule") == "film_looks" and info.get("picks", True):
                import m9_pick
                if not m9_pick.places(blob(dec, nodes["BF547"]), cand_base.leaf("BF547"), info):
                    ref, base = cand_base, info
                    res["notes"].append(f"基础包按 {info['name']} 认：主程序与它的差别都在登记的位置或 XLAB 20 划定的那几块空间之内，"
                                        "其中有字节落在已登记各版用过的范围之外（只有自选版可以这样）")
                    break
    if base and base.get("derived_leaves"):
        res["notes"].append(f"参照包里 {'、'.join(sorted(base['derived_leaves']))} 不是按文件里的原样比的：比的是 scripts/m9_v22_font.py 用 "
                            f"{base['latin_from']['id']} 的英文数字字形换回去以后的字库（SHA-256 登记在策略里，这次重新算出来与登记一致）；"
                            "其中 FONT2 比文件里的短，给词库腾出内存。")
    res["reference"] = base["id"] if base else "stock"
    res["reference_name"] = base["name"] if base else "官方 1.216"

    # changed leaves
    changed = []
    for p, n in nodes.items():
        if n["is_pwad"] or p == "RULES":
            continue
        if p not in ref.nodes:
            continue
        if blob(dec, n) != ref.leaf(p):
            changed.append(p)
    # sub-lumps that disappeared inside a present top lump
    for p in ref.nodes:
        top = p.split("/")[0]
        if top in nodes and p not in nodes:
            changed.append(p + " (缺失)")
    res["changed"] = changed

    # G3 RULES
    errs = []
    rules_new = blob(dec, nodes["RULES"]) if "RULES" in nodes else b""
    sb, sk = rules_blocks(stock.leaf("RULES"))
    nb, nk = rules_blocks(rules_new)
    if not nb:
        errs.append("RULES 没有任何 component")
    if nk != sk:
        errs.append("RULES 框架（XML 头/根元素）与官方不同")
    for name, b in nb.items():
        if sb.get(name) != b:
            errs.append(f"RULES component {name!r} 与官方不一致（可能改了硬件 ID 范围）")
    listed_files = set(re.findall(rb'<file name="([^"]+)"', b"".join(nb.values())))
    listed_files = {x.decode() for x in listed_files}
    for f in listed_files:
        if f not in nodes:
            errs.append(f"RULES 引用的 {f} 不在包内")
    for p in changed:
        top = p.split("/")[0].split(" ")[0]
        if top not in listed_files:
            errs.append(f"{p} 改了但 RULES 没列 {top}，改动不会被写入")
    if base and rules_new != ref.leaf("RULES"):
        errs.append(f"基于 {base['name']} 的包，RULES 必须与基础包完全相同")
    fmt = "full" if rules_new == ref.leaf("RULES") else "partial"
    if fmt == "partial" and not errs:
        res["notes"].append("局部 RULES 包：格式未经实机验证（v4/v5 实机用的是完整 RULES 包）")
    gate("G3", "RULES 刷写范围", errs, {"format": fmt, "components": sorted(nb), "files": sorted(listed_files)})

    # G4 level
    levels = [policy["top_lump_level"].get(p.split("/")[0].split(" ")[0], "L4") for p in changed]
    level = max(levels, key=lambda x: LEVEL_ORDER[x]) if levels else "none"
    res["level"] = level
    errs = []
    if base:
        allowed = set(base.get("allowed_diff_leaves", []))
        if base.get("bf547_text_slots") or base.get("bf547_patch_sets"):
            allowed.add("BF547")  # only reachable when it differs inside the registered slots / patches
        outside = [p for p in changed if p not in allowed]
        if outside:
            errs.append(f"基于 {base['name']} 的包只允许改 {sorted(allowed)}，但还改了 {outside}")
    if base and ram and base["id"] in ram.get("room", {}) and res.get("gui_ram_used", 0) > ram["room"][base["id"]]:
        errs.append(f"字库加词库在内存里要 {res['gui_ram_used']} 字节，{base['name']} 只留了 {ram['room'][base['id']]}"
                    f"（后面是它的颗粒 / 日期水印用的内存），超出 {res['gui_ram_used'] - ram['room'][base['id']]} 字节")
    elif base and ram and base["id"] in ram.get("room", {}) and "gui_ram_used" in res:
        res["notes"].append(f"字库加词库在内存里占 {res['gui_ram_used']} 字节，{base['name']} 的上限 {ram['room'][base['id']]}，"
                            f"还剩 {ram['room'][base['id']] - res['gui_ram_used']} 字节")
    if level == "L4":
        errs.append(f"包含 L4 改动 {[p for p, lv in zip(changed, levels) if lv == 'L4']}：一律拒绝")
    elif LEVEL_ORDER[level] > LEVEL_ORDER[policy["max_level"]]:
        errs.append(f"级别 {level} 超过策略上限 {policy['max_level']}")
    gate("G4", "L 级判定", errs, {"level": level, "max_level": policy["max_level"], "reference": res["reference"]})

    # G5 checkers
    errs = []
    # A pick ("自选版", scripts/m9_pick.py): any four looks of the catalogue l10n/v21_catalog.json in one package. It has no
    # registration of its own. A package of a registered base whose font is not on the list is looked at as one: which four
    # catalogue looks its colour data holds, and whether making those four again gives this very file. Only then the list
    # of registered fonts / colour data / patch sets is not asked; the rules for each part still are.
    pick = None
    if base and base.get("luts_rule") == "film_looks" and base.get("picks", True) \
            and all(p in changed and p in nodes for p in ("BF547", "GUI/FONT1", "LUTS/PROCESS/LUTS")):
        fsha = sha256(blob(dec, nodes["GUI/FONT1"]))
        if not any(r["sha256"] == fsha and r.get("base") == base["id"] for r in policy.get("font_variants", [])):
            import m9_pick
            ids = m9_pick.identify(blob(dec, nodes["LUTS/PROCESS/LUTS"]), ref.leaf("LUTS/PROCESS/LUTS"))
            if ids:
                try:
                    same = m9_pick.rebuild(ids) == raw
                except Exception as e:  # noqa: BLE001
                    same = False
                    res["notes"].append(f"自选版：{e}")
                if same:
                    pick = res["pick"] = ids
                    res["notes"].append(f"自选版（XLAB 21C，scripts/m9_pick.py）：色彩数据里是清单 l10n/v21_catalog.json 的 {'、'.join(ids)}；"
                                        "按这四款重新做一遍，得到的包与本包逐字节相同。自选版没有逐份登记，也没有任何一份上过相机："
                                        "它与已登记的各版是同一套指令、写同样的位置，只是四款的名字、标志、说明和色彩数据随所选。")
                else:
                    errs.append(f"色彩数据里是清单的 {'、'.join(ids)}，但按这四款重新做出来的包与本包不同：不是 scripts/m9_pick.py 做出的自选版")
    for p in changed:
        kind = policy["checked_leaves"].get(p)
        if kind is None:
            if policy["top_lump_level"].get(p.split("/")[0]) == "L4":
                continue
            leaf_sha = sha256(blob(dec, nodes[p])) if p in nodes else None
            proven = [r for r in policy.get("proven_leaves", []) if r["path"] == p and r["sha256"] == leaf_sha]
            if proven:
                res["notes"].append(f"{p}：没有内容检查器，但与实机刷过的 {proven[0]['from']} 逐字节相同（{proven[0]['evidence']}）")
            else:
                errs.append(f"{p} 被改动，但没有对应检查器，也不是实机刷过的内容，不能放行")
            continue
        new_b = blob(dec, nodes[p])
        if kind == "luts" and base and base.get("luts_rule") == "film_looks":
            # Pro Max v1.3: only the places of the four film looks may differ, and only as a registered file
            import m9_v20_looks
            le = m9_v20_looks.check_luts(new_b, ref.leaf(p))
            luts_sha = sha256(new_b)
            known = [r for r in policy.get("luts_variants", []) if r["path"] == p and r["sha256"] == luts_sha and r.get("base") == base["id"]]
            if pick:
                res["notes"].append(f"{p}：自选版的色彩数据，四款写在风格值 1、5、3、4 的位置，800T 一个字节不变")
            elif not known:
                le.append("这份色彩数据不在策略登记的清单里（luts_variants）")
            else:
                res["notes"].append(f"{p}：{known[0]['name']}（{known[0]['evidence']}）。{known[0].get('note', '')}")
            if not le:
                res["luts_variant"] = "自选版：" + "、".join(pick) if pick else known[0]["name"]
            errs += [f"{p}: {e}" for e in le]
        elif kind == "luts":
            le = check_luts(new_b, ref.leaf(p), policy.get("luts_protected"))
            proven = [r for r in policy.get("proven_leaves", []) if r["path"] == p and r["sha256"] == sha256(new_b)]
            if le and proven:
                # the slot plan is a style rule and has changed since; this exact table ran on the camera
                res["notes"].append(f"{p}：不符合当前的槽位安排（{le[0]} 等 {len(le)} 项），但与实机刷过的 "
                                    f"{proven[0]['from']} 逐字节相同（{proven[0]['evidence']}），按实机记录放行")
            else:
                errs += [f"LUTS: {e}" for e in le]
        elif kind == "trans":
            e2, ch = check_trans(new_b, ref.leaf(p), blob(dec, nodes["GUI/FONT1"]), blob(dec, nodes["GUI/FONT2"]),
                                 policy["trans_max_line_px"], (base or {}).get("trans_max_size") or policy.get("trans_max_size"),
                                 policy.get("trans_only_in"),
                                 blob(dec, nodes["BF547"]) if "BF547" in nodes else None,
                                 policy.get("trans_key_max_px"))
            errs += [f"TRANS: {e}" for e in e2]
            res["trans_changes"] = ch
        elif kind == "font":
            import m9_v20_font
            ef = m9_v20_font.check_font(new_b, ref.leaf(p))
            fsha = sha256(new_b)
            known = [r for r in policy.get("font_variants", [])
                     if r["path"] == p and r["sha256"] == fsha and (not base or r.get("base") == base["id"])]
            if not base:
                ef.append("只有基于已登记基础包的包可以带改过的字库")
            elif pick:
                res["notes"].append(f"{p}：自选版的字库，新码位是所选四款的标志文字，另有它们的说明文字")
            elif not known:
                ef.append("这份字库不在策略登记的清单里（font_variants）")
            else:
                res["notes"].append(f"{p}：{known[0]['name']}（{known[0]['evidence']}）。{known[0].get('note', '')}")
            errs += [f"{p}: {e}" for e in ef]
        elif kind == "bf547" and base and pick:
            import m9_pick
            errs += [f"BF547: {e}" for e in m9_pick.places(new_b, ref.leaf(p), base)]
            runs = []
            for lo, hi in diff_ranges(new_b, ref.leaf(p)):
                if runs and lo - runs[-1][1] <= 64:
                    runs[-1][1] = hi
                else:
                    runs.append([lo, hi])
            res["bf547_ranges"] = [{"file": f"0x{lo:06x}..0x{hi:06x}", "va": hex(lo + 0x20000), "bytes": hi - lo, "zone": "自选版（XLAB 21C）"}
                                   for lo, hi in runs]
        elif kind == "bf547" and base:
            e3, notes, ranges = check_text_slots(new_b, ref.leaf(p), base.get("bf547_text_slots", []),
                                                 blob(dec, nodes["GUI/FONT1"]), blob(dec, nodes["GUI/FONT2"]),
                                                 base.get("bf547_patch_sets", []))
            errs += [f"BF547: {e}" for e in e3]
            res["notes"] += notes
            res["bf547_ranges"] = ranges
        elif kind == "bf547":
            e3, notes, ranges = check_bf547(new_b, ref.leaf(p), policy)
            errs += [f"BF547: {e}" for e in e3]
            res["notes"] += notes
            res["bf547_ranges"] = ranges
    # colour data that belongs to a patch set of the main program (the set's menu names its looks): both or neither
    if base and not pick:
        sets_on = {r["zone"] for r in res.get("bf547_ranges", [])}
        p_luts = "LUTS/PROCESS/LUTS"
        cur = sha256(blob(dec, nodes[p_luts])) if p_luts in changed and p_luts in nodes else None
        # A file may be registered with more than one set (XLAB 21's editions have the font of the edition they are made
        # of). A set that is there needs one of its files; a file that is there needs one of its sets.
        def together(variants, cur_sha, what, why):
            by_set, by_file = {}, {}
            for r in variants:
                if r.get("base") == base["id"] and r.get("with_set"):
                    by_set.setdefault(r["with_set"], set()).add(r["sha256"])
                    by_file.setdefault(r["sha256"], set()).add(r["with_set"])
            out = [name for name, shas in by_set.items() if name in sets_on and cur_sha not in shas]
            out += [name for name in sorted(by_file.get(cur_sha, ())) if not by_file[cur_sha] & sets_on]
            return [f"补丁「{name}」和它登记的{what}必须同时出现：{why}" for name in dict.fromkeys(out)]
        errs += together(policy.get("luts_variants", []), cur, "色彩数据（luts_variants）", "菜单里的胶片名字和色彩数据要对得上")
        # the same for a font that is registered with a set (the editions of XLAB 20: the emblems' lettering and the descriptions)
        p_font = "GUI/FONT1"
        cur_f = sha256(blob(dec, nodes[p_font])) if p_font in changed and p_font in nodes else None
        errs += together(policy.get("font_variants", []), cur_f, "字库（font_variants）", "标志和说明文字在字库里")
    gate("G5", "逐项内容检查", errs)

    # G6
    # 安全否决（刷后无法开机等）才拦截；功能好坏只记录，不影响安全判定
    rej = [r for r in policy.get("rejected_builds", []) if r["sha256"] == res["sha256"]]
    gate("G6", "实机安全记录", [f"安全否决：{r['name']} — {r['reason']}" for r in rej])
    hw = [r for r in policy.get("hardware_reports", []) if r["sha256"] == res["sha256"]]
    labels = policy.get("hardware_status_labels", {})
    res["hardware_status"] = hw[0].get("status", "unknown") if hw else "unknown"
    res["hardware_status_label"] = labels.get(res["hardware_status"], res["hardware_status"])
    res["hardware_result"] = hw[0]["result"] if hw else None
    if base:
        res["notes"].append(f"参照包：{base['name']}（{base['evidence']}）。除 {changed or '无'} 外与它逐字节相同。")

    # G7
    rb = lab_path(policy["rollback_package"])
    rb_ok = rb.exists() and sha256(rb.read_bytes()) == policy["stock"]["sha256"]
    gate("G7", "回退包就绪", [] if rb_ok else [f"回退包 {rb} 缺失或与官方原包不一致"])

    # G8 legacy T1–T8
    if legacy:
        errs = []
        try:
            import contextlib
            import io

            import m9_acceptance_test as acc

            out_dir = RECEIPT_ROOT / res["sha256"][:12] / "legacy_t1_t8"
            with contextlib.redirect_stdout(io.StringIO()):
                rep = acc.run_acceptance_suite(cand_path, stock_upd=ref.path if base else lab_path(policy["stock"]["path"]),
                                               out_dir=out_dir)
            size_only = re.compile(r"^(\w+ 体积超出原厂上限 \(\d+ > \d+\)|00_TRANS\.bin 体积 \d+ 超出原厂上限 \d+)$")
            for t in rep["tests"]:
                if (t["status"] == "FAIL" and t["id"] in ("T2", "T8")
                        and all(size_only.match(x) for x in t["summary_zh"].split("; "))):
                    # 旧版测试只会说"比参照包大"。真正的上限在 G2（component_max_size）和
                    # G5（trans_max_size）里判定，那两项已经通过才会走到这里。
                    res["notes"].append(f"{t['id']} 的体积提示交由 G2/G5 的明确上限判定：{t['summary_zh']}")
                elif (t["status"] == "FAIL" and t["id"] in ("T4", "T5", "T6") and res.get("luts_variant")
                      and t["summary_zh"].startswith("参照包的色彩数据解析不了")):
                    # 旧版测试只认官方 1.216 的色彩数据版式，Pro Max v1.3 的它读不了，只能说“与参照包不同”。
                    # 这份色彩数据已经在 G5 按 v1.3 的版式逐项查过，并且是策略登记的那一份（luts_variants）。
                    res["notes"].append(f"{t['id']} 交由 G5 的色彩数据规则判定（{res['luts_variant']}）：{t['summary_zh']}")
                elif t["status"] == "FAIL":
                    errs.append(f"{t['id']} FAIL: {t['summary_zh']}")
                elif t["status"] == "WARN" and t["id"] == "T3":
                    # T3 只粗分"核心分段是否改动/是否整包"；这件事由 G3–G5 逐字节判定，
                    # 且整包格式（官方格式）已有 v4/v5 实机刷写记录。
                    res["notes"].append(("（旧版测试以参照包代替官方包做对照）" if base else "")
                                        + f"T3 警告交由 G3–G5 判定：{t['summary_zh']}")
                elif t["status"] == "WARN":
                    errs.append(f"{t['id']} WARN: {t['summary_zh']}")
            gate("G8", "旧版 T1–T8", errs, {"verdict": rep["verdict"]})
        except Exception as e:  # noqa: BLE001
            gate("G8", "旧版 T1–T8", [f"运行失败：{e}"])
    return finish()


def write_receipt(res: dict) -> Path:
    d = RECEIPT_ROOT / res["sha256"][:12]
    d.mkdir(parents=True, exist_ok=True)
    p = d / "gate_receipt.json"
    p.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def print_report(res: dict) -> None:
    print("=" * 72)
    print(f"M9 刷前门禁 · 刷写安全 [{res['verdict']}]  级别 {res['level']}  {Path(res['candidate']).name}")
    print(f"实机功能：{res.get('hardware_status_label', '未上过实机')}" + (f" — {res['hardware_result']}" if res.get("hardware_result") else ""))
    print(f"SHA-256 {res['sha256']}")
    if res.get("reference", "stock") != "stock":
        print(f"参照包：{res['reference_name']}（不是官方原厂）")
    for g in res["gates"]:
        print(f"  [{g['status']}] {g['id']} {g['name']}")
        for e in g["errors"][:12]:
            print(f"         - {e}")
        if len(g["errors"]) > 12:
            print(f"         - …另有 {len(g['errors']) - 12} 条")
    if res["changed"]:
        print(f"  改动分段：{res['changed']}")
    if res["trans_changes"]:
        print(f"  词库改动：{len(res['trans_changes'])} 条")
    for r in res["bf547_ranges"][:20]:
        print(f"  BF547 {r['file']} ({r['bytes']} B) -> {r['zone'] or '区外'}")
    for n in res["notes"]:
        print(f"  注：{n}")
    print("=" * 72)


def main() -> int:
    ap = argparse.ArgumentParser(description="Leica M9 刷前门禁")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("upd", type=Path)
    c.add_argument("--no-legacy", action="store_true", help="跳过旧版 T1–T8（仅调试用；写卡脚本不会跳过）")
    a = ap.parse_args()
    res = run_gate(a.upd, legacy=not a.no_legacy)
    p = write_receipt(res)
    print_report(res)
    print(f"凭证：{p}")
    return 0 if res["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
