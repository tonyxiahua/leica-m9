#!/usr/bin/env python3
"""
Leica M9 Custom Firmware Automated Acceptance Test Suite (T1 - T7)
Produces:
  1. Human-readable Chinese terminal report
  2. Structured JSON report (output/acceptance_report.json) for the Simulator UI
  3. Intuitive visual proof card (output/acceptance_visual_proof.png)
"""

from __future__ import annotations

import hashlib
import json
import struct
import sys
import xml.etree.ElementTree as ET
import zlib
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageDraw

# Reuse simulator helpers
sys.path.insert(0, str(Path(__file__).resolve().parent))
from m9_lut_sim import M9Luts, make_test_chart, mat3_inv, mat3_mul, simulate_pipeline
from m9_trans_tool import parse_trans, verify_trans_bytes

XOR_KEY_LEN = 1021
FOOTER_MAGIC = 0x12345678
STOCK_UPD_DEFAULT = Path("firmware/m9-1_216.upd")
KEY_PATH_DEFAULT = Path("extracted/xor_key_4084.bin")

ALL_COMPONENTS = ["BF547", "BF561", "FPGA", "BODY", "GUI", "LUTS"]
CRITICAL_COMPONENTS = {"BF547", "BF561", "FPGA", "BODY"}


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


def parse_pwad_recursive(buf: bytes, label: str = "ROOT") -> dict[str, bytes]:
    if len(buf) < 12 or buf[:4] != b"PWAD":
        raise ValueError(f"[{label}] 缺少 PWAD 文件头魔数")
    numlumps, infotableofs = struct.unpack("<II", buf[4:12])
    if infotableofs + numlumps * 16 > len(buf):
        raise ValueError(f"[{label}] PWAD 目录表越界")
    out = {}
    for i in range(numlumps):
        filepos, size, raw_name = struct.unpack("<II8s", buf[infotableofs + i * 16 : infotableofs + (i + 1) * 16])
        if filepos + size > len(buf):
            raise ValueError(f"[{label}] 分段 #{i} 越界 (off=0x{filepos:x}, size=0x{size:x})")
        name = raw_name.split(b"\x00", 1)[0].decode("ascii", errors="replace")
        blob = buf[filepos:filepos + size]
        out[name] = blob
        if len(blob) >= 12 and blob[:4] == b"PWAD":
            parse_pwad_recursive(blob, f"{label}/{name}")
    return out


def extract_process_luts(luts_blob: bytes) -> bytes:
    luts_sub = parse_pwad_recursive(luts_blob, "LUTS")
    proc_sub = parse_pwad_recursive(luts_sub["PROCESS"], "LUTS/PROCESS")
    return proc_sub["LUTS"]


def unpack_raw_upd(upd_path: Path, key: bytes) -> tuple[bool, dict]:
    raw = upd_path.read_bytes()
    info = {
        "path": str(upd_path),
        "size": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    if len(raw) < 20:
        return False, {**info, "error": "文件体积过小"}
    magic, stored_crc = struct.unpack("<II", raw[-8:])
    calc_crc = m9_crc32(raw[:-4])
    info["magic"] = f"0x{magic:08x}"
    info["stored_crc"] = f"0x{stored_crc:08x}"
    info["calc_crc"] = f"0x{calc_crc:08x}"
    if magic != FOOTER_MAGIC or stored_crc != calc_crc:
        return False, {**info, "error": f"尾部魔数或 CRC32 校验失败 (magic={info['magic']}, crc={info['stored_crc']} vs {info['calc_crc']})"}
    dec = xor_transform(raw[:-8], key)
    if dec[:4] != b"PWAD":
        return False, {**info, "error": "1021字节 XOR 解密后未发现 PWAD 文件头"}
    try:
        lumps = parse_pwad_recursive(dec, "TOP")
    except Exception as e:
        return False, {**info, "error": str(e)}
    info["lumps"] = lumps
    return True, info


def render_acceptance_visual(
    report: dict,
    stock_m9: M9Luts,
    cand_m9: M9Luts | None,
    out_path: Path,
) -> None:
    """Create an intuitive, executive-readable visual proof image for flashing decision."""
    W, H = 1440, 960
    img = Image.new("RGB", (W, H), (18, 20, 25))
    draw = ImageDraw.Draw(img)

    verdict = report["verdict"]
    v_color = (52, 211, 153) if verdict == "GO" else ((251, 191, 36) if verdict == "CAUTION" else (248, 113, 113))
    draw.rectangle([0, 0, W, 68], fill=(26, 30, 38))
    draw.rectangle([20, 14, 170, 54], fill=v_color)
    draw.text((42, 26), f"VERDICT: {verdict}", fill=(12, 16, 20))
    draw.text((195, 16), f"Leica M9 Firmware Acceptance Report  |  Target: {Path(report['candidate_file']).name}", fill=(240, 244, 250))
    draw.text((195, 38), f"Risk Tier: {report.get('risk_tier_en', report['risk_tier'])}  |  Passed: {report['summary']['passed']}/{report['summary']['total']}  |  SHA256: {report['candidate_sha256'][:16]}...", fill=(170, 180, 198))

    # Left Column: T1 - T8 Test Cards
    y = 82
    draw.text((24, y), "1. Automated Acceptance Gates (T1 - T8)", fill=(215, 222, 235))
    y += 22
    card_h = 56 if len(report["tests"]) >= 8 else 66
    step_y = card_h + 7
    for t in report["tests"]:
        st = t["status"]
        badge_col = (34, 197, 94) if st == "PASS" else ((245, 158, 11) if st == "WARN" else (239, 68, 68))
        draw.rectangle([24, y, 680, y + card_h], fill=(28, 32, 40), outline=(55, 62, 76))
        draw.rectangle([24, y, 32, y + card_h], fill=badge_col)
        draw.rectangle([44, y + 7, 100, y + 26], fill=badge_col)
        draw.text((54, y + 10), st, fill=(12, 16, 20))
        draw.text((112, y + 9), f"{t['id']} {t['name_en']}", fill=(235, 240, 248))
        detail = t["summary_en"][:88]
        draw.text((44, y + 34), detail, fill=(165, 175, 192))
        y += step_y

    # Partition Blast-Radius Map (Bottom Left)
    y += 10
    draw.text((24, y), "2. Flash Partition Blast-Radius Map (Which chips get written?)", fill=(215, 222, 235))
    y += 24
    p_map = report["partition_status"]
    bw = 102
    for idx, comp in enumerate(ALL_COMPONENTS):
        px = 24 + idx * (bw + 8)
        st = p_map.get(comp, "UNTOUCHED")
        if st == "UNTOUCHED":
            fill = (30, 44, 38)
            outl = (52, 211, 153)
            txt = "LOCKED"
        elif st == "MODIFIED":
            fill = (60, 46, 24) if comp not in CRITICAL_COMPONENTS else (72, 28, 32)
            outl = (251, 191, 36) if comp not in CRITICAL_COMPONENTS else (248, 113, 113)
            txt = "MODIFIED"
        else:
            fill = (32, 38, 48)
            outl = (96, 165, 250)
            txt = "STOCK"
        draw.rectangle([px, y, px + bw, y + 64], fill=fill, outline=outl, width=2)
        draw.text((px + 12, y + 12), comp, fill=(240, 244, 250))
        draw.text((px + 12, y + 38), txt, fill=outl)

    # Right Column Top: Curve Comparison (Stock dashed vs Modified solid)
    rx = 710
    ry = 86
    draw.text((rx, ry), "3. Modified 11LUT8 Tone Curves (Gray=Stock, Bright=Modified)", fill=(215, 222, 235))
    ry += 24
    pw, ph = 700, 320
    draw.rectangle([rx, ry, rx + pw, ry + ph], fill=(26, 30, 38), outline=(60, 68, 82))
    for g in range(1, 4):
        draw.line([(rx + pw * g // 4, ry), (rx + pw * g // 4, ry + ph)], fill=(42, 46, 56))
        draw.line([(rx, ry + ph * g // 4), (rx + pw, ry + ph * g // 4)], fill=(42, 46, 56))
    draw.line([(rx, ry + ph), (rx + pw, ry)], fill=(58, 64, 78))

    mod_luts = report.get("lut_diff", {}).get("modified_lut_indices", [])
    show_luts = mod_luts[:5] if mod_luts else [2, 3, 4]
    palette = [(96, 165, 250), (52, 211, 153), (251, 191, 36), (244, 114, 182), (248, 113, 113)]
    for k, lidx in enumerate(show_luts):
        sc = stock_m9.luts[lidx]
        s_pts = [(rx + int(s / 2047.0 * pw), ry + ph - int(sc[s] / 255.0 * ph)) for s in range(0, 2048, 16)]
        draw.line(s_pts, fill=(110, 118, 132), width=1)
        if cand_m9 is not None:
            cc = cand_m9.luts[lidx]
            c_pts = [(rx + int(s / 2047.0 * pw), ry + ph - int(cc[s] / 255.0 * ph)) for s in range(0, 2048, 12)]
            draw.line(c_pts, fill=palette[k % len(palette)], width=2)
        draw.text((rx + 14, ry + 12 + k * 18), f"LUT[{lidx}] {'MODIFIED' if lidx in mod_luts else 'STOCK'}", fill=palette[k % len(palette)])

    # Right Column Bottom: Visual Before/After on Test Chart
    iy = ry + ph + 28
    draw.text((rx, iy), "4. Visual Image Proof: Stock sRGB Std vs Modified Slot(s)", fill=(215, 222, 235))
    iy += 24
    chart = make_test_chart(336, 220)
    ref_inv = mat3_inv(stock_m9.matrices[4])
    ref_lut = stock_m9.luts[2]

    # Show 2x2 visual proof: Stock Std, Stock B&W, Mod Color (slot 6 or 2), Mod B&W (slot 20)
    use_m9 = cand_m9 if cand_m9 is not None else stock_m9
    mod_mats = report.get("lut_diff", {}).get("modified_matrix_indices", [])
    color_slot = next((m for m in mod_mats if m < 20), 6)
    color_lut = next((l for l in mod_luts if l in (2, 3)), 2)
    bw_lut = 4 if 4 in mod_luts else 2

    tiles = [
        ("Stock: sRGB Std", [[1, 0, 0], [0, 1, 0], [0, 0, 1]], stock_m9.luts[2]),
        (f"Candidate: Matrix[{color_slot}] + LUT[{color_lut}]", mat3_mul(use_m9.matrices[color_slot], ref_inv), use_m9.luts[color_lut]),
        ("Stock: B&W (Rec.709)", mat3_mul(stock_m9.matrices[20], ref_inv), stock_m9.luts[2]),
        (f"Candidate: B&W Matrix[20] + LUT[{bw_lut}]", mat3_mul(use_m9.matrices[20], ref_inv), use_m9.luts[bw_lut]),
    ]
    for idx, (lbl, rmat, lut) in enumerate(tiles):
        r, c = divmod(idx, 2)
        tx = rx + c * 356
        ty = iy + r * 246
        ren = simulate_pipeline(chart, rmat, lut, ref_lut2048=ref_lut)
        draw.rectangle([tx, ty, tx + 336, ty + 22], fill=(32, 36, 46))
        draw.text((tx + 6, ty + 4), lbl, fill=(130, 225, 175) if "Candidate" in lbl else (200, 210, 225))
        img.paste(ren, (tx, ty + 22))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)


def run_acceptance_suite(
    candidate_upd: Path,
    stock_upd: Path = STOCK_UPD_DEFAULT,
    key_path: Path = KEY_PATH_DEFAULT,
    out_dir: Path = Path("output"),
) -> dict:
    key = key_path.read_bytes()[:XOR_KEY_LEN]
    tests = []

    def add_test(tid: str, name_zh: str, name_en: str, status: str, summary_zh: str, summary_en: str, details: dict | None = None):
        tests.append({
            "id": tid,
            "name_zh": name_zh,
            "name_en": name_en,
            "status": status,  # PASS | WARN | FAIL
            "summary_zh": summary_zh,
            "summary_en": summary_en,
            "details": details or {},
        })

    # Unpack stock reference first
    stock_ok, stock_info = unpack_raw_upd(stock_upd, key)
    stock_lumps = stock_info.get("lumps", {})
    stock_m9, stock_luts_err = None, None
    if stock_ok:
        try:
            stock_m9 = M9Luts(extract_process_luts(stock_lumps["LUTS"]))
        except ValueError as e:      # a base whose colour data has another layout (Pro Max v1.3 on)
            stock_luts_err = str(e)

    # T1: Candidate Container & BF547 Checksum Integrity
    cand_ok, cand_info = unpack_raw_upd(candidate_upd, key)
    if cand_ok:
        add_test(
            "T1", "容器与 BF547 校验完整性", "Container & BF547 CRC32", "PASS",
            f"魔数 {cand_info['magic']}、CRC32 {cand_info['calc_crc']}、1021B XOR 与 PWAD 树全部通过",
            f"Magic {cand_info['magic']}, CRC32 {cand_info['calc_crc']}, 1021B XOR & PWAD tree OK",
            {"magic": cand_info["magic"], "crc32": cand_info["calc_crc"], "size": cand_info["size"]},
        )
    else:
        add_test(
            "T1", "容器与 BF547 校验完整性", "Container & BF547 CRC32", "FAIL",
            f"校验失败: {cand_info.get('error')}",
            f"Integrity check failed: {cand_info.get('error')}",
        )

    cand_lumps = cand_info.get("lumps", {}) if cand_ok else {}

    # T2: RULES XML & Flash Partition Scope / Size Limits
    rules_comps = []
    partition_status = {c: "UNTOUCHED" for c in ALL_COMPONENTS}
    t2_fail = []
    if cand_ok and "RULES" in cand_lumps:
        try:
            root = ET.fromstring(cand_lumps["RULES"].decode("utf-8", errors="replace"))
            for comp in root.findall("component"):
                fnode = comp.find("file")
                fname = fnode.attrib.get("name") if fnode is not None else None
                if not fname or fname not in cand_lumps:
                    t2_fail.append(f"RULES 引用的 {fname} 缺失")
                    continue
                rules_comps.append(fname)
                stock_sz = len(stock_lumps[fname]) if fname in stock_lumps else 0
                cand_sz = len(cand_lumps[fname])
                if stock_sz and cand_sz > stock_sz:
                    t2_fail.append(f"{fname} 体积超出原厂上限 ({cand_sz} > {stock_sz})")
                if fname in stock_lumps and cand_lumps[fname] == stock_lumps[fname]:
                    partition_status[fname] = "STOCK"
                else:
                    partition_status[fname] = "MODIFIED"
            if not rules_comps:
                t2_fail.append("RULES 中未声明任何刷写组件")
        except Exception as e:
            t2_fail.append(f"RULES XML 解析异常: {e}")
    else:
        t2_fail.append("缺少 RULES 分段或外层解包失败")

    if not t2_fail:
        add_test(
            "T2", "刷写范围与分区体积上限", "RULES Scope & Partition Size", "PASS",
            f"仅刷写 {rules_comps}，所有分段尺寸均 ≤ 原厂 FIS 分区大小",
            f"Updates only {rules_comps}; all lump sizes <= stock FIS limits",
            {"rules_components": rules_comps, "partition_status": partition_status},
        )
    else:
        add_test(
            "T2", "刷写范围与分区体积上限", "RULES Scope & Partition Size", "FAIL",
            "; ".join(t2_fail),
            "; ".join(t2_fail),
        )

    # T3: Critical System Code Immutability Check (BF547 / BF561 / FPGA / BODY)
    touched_critical = [c for c in CRITICAL_COMPONENTS if partition_status.get(c) == "MODIFIED"]
    flashed_critical_stock = [c for c in CRITICAL_COMPONENTS if partition_status.get(c) == "STOCK"]
    if not touched_critical and not flashed_critical_stock:
        risk_tier = "L1 (极低风险 - 仅数据分区)" if partition_status.get("GUI") == "UNTOUCHED" else "L2 (低风险 - LUTS/GUI 数据)"
        add_test(
            "T3", "核心引导与系统代码零触碰", "Core System Isolation", "PASS",
            "BF547 / BF561 / FPGA / BODY 完全不在本次刷写范围内，零变砖引导风险",
            "BF547/BF561/FPGA/BODY completely untouched (zero boot/brick risk)",
            {"touched_critical": [], "flashed_stock_critical": []},
        )
    elif not touched_critical:
        risk_tier = "L1-Full (中低风险 - 全包刷写但核心代码零改动)"
        add_test(
            "T3", "核心引导与系统代码零触碰", "Core System Isolation", "WARN",
            f"核心代码与官方 100% 逐字节一致，但属于全包刷写({flashed_critical_stock})；建议优先使用 --luts-only 局部包",
            f"Core code bit-identical to stock, but full-flash includes {flashed_critical_stock}; --luts-only recommended",
            {"touched_critical": [], "flashed_stock_critical": flashed_critical_stock},
        )
    else:
        risk_tier = "L3 (高风险 - 含可执行代码修改)"
        add_test(
            "T3", "核心引导与系统代码零触碰", "Core System Isolation", "WARN",
            f"检测到核心可执行分段被修改: {touched_critical}，务必先做指令级静态核验再上机",
            f"Executable core partitions modified: {touched_critical}; extra review required",
            {"touched_critical": touched_critical},
        )

    # Parse candidate LUTS if present
    cand_m9 = None
    lut_diff = {"modified_matrix_indices": [], "modified_lut_indices": [], "modified_gauss_isos": []}
    if cand_ok and "LUTS" in cand_lumps and stock_m9 is not None:
        try:
            cand_m9 = M9Luts(extract_process_luts(cand_lumps["LUTS"]))
        except Exception as e:
            add_test("T4", "色彩矩阵数值安全", "Color Matrix Safety", "FAIL", f"PROCESS/LUTS 解析失败: {e}", str(e))
            add_test("T5", "11LUT8 色调曲线安全", "11LUT8 Curve Safety", "FAIL", "无法解析 LUTS", "Cannot parse LUTS")
            add_test("T6", "UM_Gauss3LUT 锐化核安全", "Sharpening LUT Safety", "FAIL", "无法解析 LUTS", "Cannot parse LUTS")

    if stock_luts_err is not None and cand_ok:
        # The reference's colour data is not in the layout this parser knows. T4-T6 can then only pass when the
        # candidate's colour data is that very data, byte for byte (XLAB on Pro Max v1.3 does not change it).
        same = cand_lumps.get("LUTS") == stock_lumps.get("LUTS")
        for tid, zh, en in (("T4", "色彩矩阵数值安全", "Color Matrix Safety"),
                            ("T5", "11LUT8 色调曲线安全", "11LUT8 Curve Safety"),
                            ("T6", "UM_Gauss3LUT 锐化核安全", "Sharpening LUT Safety")):
            if same:
                add_test(tid, zh, en, "PASS", f"色彩数据与参照包逐字节相同（参照包的格式旧解析器不认：{stock_luts_err}）",
                         f"Colour data identical to the reference (reference layout not parsed: {stock_luts_err})")
            else:
                add_test(tid, zh, en, "FAIL", f"参照包的色彩数据解析不了（{stock_luts_err}），候选包的又与它不同",
                         f"Reference colour data not parsed ({stock_luts_err}) and the candidate's differs")

    if cand_m9 is not None and stock_m9 is not None:
        # T4: Color Matrix Safety (22 x 3x3 Q3.13)
        mat_warns = []
        mat_fails = []
        for idx in range(22):
            cm = cand_m9.matrices[idx]
            sm = stock_m9.matrices[idx]
            if cm != sm:
                lut_diff["modified_matrix_indices"].append(idx)
            for r in range(3):
                rsum = sum(cm[r])
                if not (0.5 <= rsum <= 1.5):
                    mat_fails.append(f"Matrix[{idx}] row {r} sum={rsum:.3f} 异常")
                elif abs(rsum - 1.0) > 0.15:
                    mat_warns.append(f"Matrix[{idx}] row {r} sum={rsum:.3f} (刻意色偏/调色)")
                for c in range(3):
                    if abs(cm[r][c]) > 3.9:
                        mat_fails.append(f"Matrix[{idx}][{r}][{c}]={cm[r][c]:.3f} 接近 Q3.13 溢出")
        if mat_fails:
            add_test("T4", "色彩矩阵数值安全", "Color Matrix Safety", "FAIL", "; ".join(mat_fails[:3]), "; ".join(mat_fails[:3]))
        elif mat_warns:
            add_test(
                "T4", "色彩矩阵数值安全", "Color Matrix Safety", "WARN",
                f"修改了 {len(lut_diff['modified_matrix_indices'])} 组矩阵 ({lut_diff['modified_matrix_indices']})，含刻意色调偏移: {mat_warns[0]}",
                f"Modified {len(lut_diff['modified_matrix_indices'])} matrices {lut_diff['modified_matrix_indices']} with tint shift",
                {"modified_indices": lut_diff["modified_matrix_indices"], "warnings": mat_warns},
            )
        else:
            add_test(
                "T4", "色彩矩阵数值安全", "Color Matrix Safety", "PASS",
                f"全部 22 组 Q3.13 矩阵无溢出且行和中性平衡；已修改槽位: {lut_diff['modified_matrix_indices']}",
                f"All 22 Q3.13 matrices safe & balanced; modified slots: {lut_diff['modified_matrix_indices']}",
                {"modified_indices": lut_diff["modified_matrix_indices"]},
            )

        # T5: 11LUT8 Tone Curve Safety
        lut_fails = []
        lut_warns = []
        for idx in range(20):
            cc = cand_m9.luts[idx]
            sc = stock_m9.luts[idx]
            if cc != sc:
                lut_diff["modified_lut_indices"].append(idx)
            non_mono = sum(1 for i in range(1, 2048) if cc[i] < cc[i - 1])
            max_jump = max(abs(cc[i] - cc[i - 1]) for i in range(1, 2048))
            if non_mono > 0:
                lut_fails.append(f"LUT[{idx}] 存在 {non_mono} 处非单调反转")
            if cc[2047] < 200 or cc[0] > 40:
                lut_warns.append(f"LUT[{idx}] 端点偏窄 ({cc[0]}..{cc[2047]})")
            if max_jump > 8:
                lut_warns.append(f"LUT[{idx}] 局部斜率陡峭 (max_step={max_jump})")
        if lut_fails:
            add_test("T5", "11LUT8 色调曲线安全", "11LUT8 Curve Safety", "FAIL", "; ".join(lut_fails[:3]), "; ".join(lut_fails[:3]))
        elif lut_warns:
            add_test("T5", "11LUT8 色调曲线安全", "11LUT8 Curve Safety", "WARN", "; ".join(lut_warns[:3]), "; ".join(lut_warns[:3]))
        else:
            add_test(
                "T5", "11LUT8 色调曲线安全", "11LUT8 Curve Safety", "PASS",
                f"20 条 11LUT8 曲线全部单调平滑无反转断层；已修改槽位: {lut_diff['modified_lut_indices']}",
                f"All 20 11LUT8 curves monotonic & smooth; modified slots: {lut_diff['modified_lut_indices']}",
                {"modified_indices": lut_diff["modified_lut_indices"]},
            )

        # T6: UM_Gauss3LUT Sharpening Coring Safety
        g_fails = []
        for idx in range(13):
            cg = cand_m9.gauss_luts[idx]
            sg = stock_m9.gauss_luts[idx]
            if cg != sg:
                lut_diff["modified_gauss_isos"].append(cand_m9.isos[idx])
            if cg[1024] != 0:
                g_fails.append(f"ISO {cand_m9.isos[idx]} 零点不为 0 ({cg[1024]})")
        if g_fails:
            add_test("T6", "UM_Gauss3LUT 锐化核安全", "Sharpening LUT Safety", "FAIL", "; ".join(g_fails[:3]), "; ".join(g_fails[:3]))
        else:
            add_test(
                "T6", "UM_Gauss3LUT 锐化核安全", "Sharpening LUT Safety", "PASS",
                f"13 档 ISO 锐化死区与零点全部合法；修改档位: {lut_diff['modified_gauss_isos'] or '无(保持原厂)'}",
                f"All 13 ISO sharpening coring LUTs valid; modified ISOs: {lut_diff['modified_gauss_isos'] or 'None'}",
            )
    elif cand_ok and "LUTS" not in cand_lumps:
        for tid, nz, ne in [("T4", "色彩矩阵数值安全", "Color Matrix Safety"), ("T5", "11LUT8 色调曲线安全", "11LUT8 Curve Safety"), ("T6", "UM_Gauss3LUT 锐化核安全", "Sharpening LUT Safety")]:
            add_test(tid, nz, ne, "PASS", "本次更新包未包含 LUTS 分段（跳过）", "LUTS not in package (skipped)")

    # T7: Stock Rollback Image Verification
    if stock_ok:
        add_test(
            "T7", "官方原版无损回滚保障", "Stock Rollback Readiness", "PASS",
            f"官方原版 {stock_upd.name} 已校验完整 (CRC32={stock_info['calc_crc']})，可随时重命名 m9.upd 回滚",
            f"Stock {stock_upd.name} verified (CRC32={stock_info['calc_crc']}) for instant rollback",
            {"stock_sha256": stock_info["sha256"]},
        )
    else:
        add_test("T7", "官方原版无损回滚保障", "Stock Rollback Readiness", "FAIL", "未找到有效的官方原版回滚包", "Missing valid stock rollback .upd")

    # T8: L2 GUI / 00_TRANS.bin Translation Table Verification
    gui_diff = []
    if cand_ok and "GUI" in cand_lumps:
        try:
            gui_sub = parse_pwad_recursive(cand_lumps["GUI"], "GUI")
            stock_gui_sub = parse_pwad_recursive(stock_lumps["GUI"], "STOCK_GUI")
            trans_blob = gui_sub["TRANS"]
            ok_tr, tr_issues, tr_stats = verify_trans_bytes(trans_blob, stock_max_size=len(stock_gui_sub["TRANS"]))
            # Diff zh_s.qm strings vs stock
            s_zhs = {p["src"]: p["dst"] for l in parse_trans(stock_gui_sub["TRANS"])["languages"] if l.get("name") == "zh_s.qm" for p in l["pairs"]}
            c_zhs = {p["src"]: p["dst"] for l in parse_trans(trans_blob)["languages"] if l.get("name") == "zh_s.qm" for p in l["pairs"]}
            for k, v in c_zhs.items():
                if s_zhs.get(k) != v:
                    gui_diff.append({"src": k, "old": s_zhs.get(k), "new": v})
            if ok_tr:
                add_test(
                    "T8", "L2 GUI 菜单词库结构与编码安全", "L2 GUI/TRANS Integrity", "PASS",
                    f"8 语种降序二分索引与 UTF-8 全部合法 (size={len(trans_blob)} B)；中文改动 {len(gui_diff)} 项",
                    f"8 langs sorted_desc & UTF-8 valid ({len(trans_blob)} B); {len(gui_diff)} ZH_S edits",
                    {"zh_s_changes": gui_diff},
                )
            else:
                add_test("T8", "L2 GUI 菜单词库结构与编码安全", "L2 GUI/TRANS Integrity", "FAIL", "; ".join(tr_issues[:2]), "; ".join(tr_issues[:2]))
        except Exception as e:
            add_test("T8", "L2 GUI 菜单词库结构与编码安全", "L2 GUI/TRANS Integrity", "FAIL", f"GUI/TRANS 解析失败: {e}", str(e))
    else:
        add_test(
            "T8", "L2 GUI 菜单词库结构与编码安全", "L2 GUI/TRANS Integrity", "PASS",
            "本次更新包未包含 GUI 分段（L1 纯滤镜模式，跳过）",
            "GUI not in package (L1 LUTS-only mode, skipped)",
        )

    num_fail = sum(1 for t in tests if t["status"] == "FAIL")
    num_warn = sum(1 for t in tests if t["status"] == "WARN")
    num_pass = sum(1 for t in tests if t["status"] == "PASS")
    verdict = "NO-GO" if num_fail > 0 else ("CAUTION" if num_warn > 0 else "GO")

    report = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "candidate_file": str(candidate_upd),
        "candidate_size": cand_info.get("size", 0),
        "candidate_sha256": cand_info.get("sha256", ""),
        "verdict": verdict,
        "risk_tier": risk_tier if cand_ok else "INVALID",
        "risk_tier_en": (
            "L1 (Low Risk - LUTS Data Only)" if risk_tier.startswith("L1 (")
            else ("L2 (Low Risk - LUTS/GUI Data)" if risk_tier.startswith("L2")
            else ("L1-Full (Stock Core + LUTS)" if risk_tier.startswith("L1-Full")
            else ("L3 (HIGH RISK - Core Code Modified)" if risk_tier.startswith("L3") else "INVALID")))
        ) if cand_ok else "INVALID",
        "partition_status": partition_status,
        "lut_diff": lut_diff,
        "gui_diff": gui_diff,
        "summary": {"total": len(tests), "passed": num_pass, "warned": num_warn, "failed": num_fail},
        "tests": tests,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    report_json = out_dir / "acceptance_report.json"
    report_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    visual_png = out_dir / "acceptance_visual_proof.png"
    if stock_m9 is not None:
        render_acceptance_visual(report, stock_m9, cand_m9, visual_png)

    # Pretty terminal print
    print("=" * 72)
    print(f"Leica M9 自制固件自动化验收报告  |  裁决: [{verdict}]")
    print(f"目标文件 : {candidate_upd}")
    print(f"风险等级 : {report['risk_tier']}")
    print(f"分区影响 : {partition_status}")
    print("-" * 72)
    for t in tests:
        print(f"  [{t['status']:4s}] {t['id']} {t['name_zh']:14s} : {t['summary_zh']}")
    print("=" * 72)
    print(f"JSON 报告 : {report_json}")
    print(f"视觉凭证  : {visual_png}")
    return report


if __name__ == "__main__":
    cand = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("output/m9-1_216_luts_only_demo.upd")
    rep = run_acceptance_suite(cand)
    sys.exit(0 if rep["verdict"] != "NO-GO" else 1)
