#!/usr/bin/env python3
"""
Leica M9 SD 卡准备：唯一允许把 .upd 写到卡上的入口。

  upd    <candidate.upd> --volume /Volumes/卡名
         写卡前当场重跑完整门禁（m9_gate.run_gate，含 T1–T8），只有 PASS 才写；
         写入名固定为 M9-1_216.UPD，写后回读 SHA-256，记录 safety/flash_log.jsonl。
  dbgcmd <命令…> --volume /Volumes/卡名
         写 L0 调试文件 M9DbgCmd.ini，只接受策略白名单里的命令（默认 song / beep / ps）。

卡的要求：外置/可移除、FAT 文件系统、根目录没有别的 .upd 或 M9DbgCmd.ini（不会替你删除，只会拒绝并列出）。
--test-dir 仅供自动测试：指向一个普通目录代替 SD 卡，不能在 /Volumes 下使用。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))

import m9_gate  # noqa: E402

CARD_NAME = "M9-1_216.UPD"
DBG_NAME = "M9DbgCmd.ini"
LOG = LAB / "safety" / "flash_log.jsonl"


class Refuse(Exception):
    pass


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_volume(vol: Path, test_dir: bool) -> list[str]:
    notes = []
    if test_dir:
        real = vol.resolve()
        if str(vol).startswith("/Volumes") or str(real).startswith("/Volumes") or real.is_mount():
            raise Refuse("--test-dir 不能指向真实卷或挂载点")
        if not vol.is_dir():
            raise Refuse(f"测试目录不存在：{vol}")
        return ["测试目录模式：跳过卷检查"]
    if not str(vol).startswith("/Volumes/") or vol.resolve() == Path("/"):
        raise Refuse("卷路径必须是 /Volumes/<卡名>")
    if not vol.is_mount():
        raise Refuse(f"{vol} 不是已挂载的卷")
    info = plistlib.loads(subprocess.run(["diskutil", "info", "-plist", str(vol)], capture_output=True, check=True).stdout)
    internal = info.get("Internal", True)
    removable = info.get("RemovableMedia") or info.get("Ejectable") or info.get("Removable")
    if internal and not removable:
        raise Refuse(f"{vol} 是内置磁盘，拒绝写入")
    fs = (info.get("FilesystemType") or "").lower()
    if fs != "msdos":
        raise Refuse(f"{vol} 文件系统是 {fs or '未知'}，M9 需要 FAT（FAT32/FAT16）")
    free = shutil.disk_usage(vol).free
    if free < 32 * 1024 * 1024:
        raise Refuse(f"{vol} 剩余空间不足 32 MB")
    notes.append(f"卷 {vol}：{info.get('FilesystemName', fs)}，{info.get('MediaName', '')}，剩余 {free // (1 << 20)} MB")
    return notes


def root_conflicts(vol: Path) -> list[str]:
    out = []
    for p in vol.iterdir():
        n = p.name
        if n.startswith("._"):
            continue
        if n.lower().endswith(".upd") or n.lower() == DBG_NAME.lower():
            out.append(n)
    return out


def log(entry: dict) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def checklist(level: str) -> str:
    lines = [
        "相机上操作前：",
        "  1. 电池充满（固件要求 ≥60%）；",
        f"  2. 卡根目录只有 {CARD_NAME}；",
        "  3. 升级中不要关机、拔电池、取卡；",
        "  4. 回退卡（B 卡，官方原包）就在手边。",
    ]
    if level == "L3":
        lines.append("  L3 提醒：SD 升级器和 BF547 在同一程序里。改版若开机异常，B 卡回退也可能失效，先确认能正常开机进菜单再拍摄。")
    lines.append("刷完核对：固件版本、菜单文案/顺序、自动白平衡实拍，结果告诉我以便写进实机记录。")
    return "\n".join(lines)


def prep_upd(cand: Path, vol: Path, test_dir: bool = False, ack_known_issues: bool = False) -> dict:
    notes = check_volume(vol, test_dir)
    conflicts = root_conflicts(vol)
    if conflicts:
        raise Refuse(f"卡根目录已有 {conflicts}，请先移走（脚本不会替你删除）")
    sha_before = sha256_file(cand)
    res = m9_gate.run_gate(cand, legacy=True)
    receipt = m9_gate.write_receipt(res)
    if res["verdict"] != "PASS":
        bad = [f"{g['id']} {g['name']}: {g['errors'][:3]}" for g in res["gates"] if g["status"] != "PASS"]
        raise Refuse(f"门禁 FAIL，拒绝写卡：{bad}（凭证 {receipt}）")
    if sha256_file(cand) != sha_before or res["sha256"] != sha_before:
        raise Refuse("门禁运行期间候选文件发生变化，拒绝写卡")
    if res.get("hardware_status") == "incomplete" and not ack_known_issues:
        raise Refuse(f"刷写安全已通过，但这个版本实机功能不完善：{res.get('hardware_result')}。"
                     "确认就是要刷它，请加 --ack-known-issues")
    tmp = vol / (CARD_NAME + ".part")
    dst = vol / CARD_NAME
    shutil.copyfile(cand, tmp)
    with tmp.open("rb") as f:
        os.fsync(f.fileno())
    os.replace(tmp, dst)
    back = sha256_file(dst)
    if back != sha_before:
        dst.unlink()
        raise Refuse(f"回读 SHA-256 不一致（{back}），已删除卡上文件")
    entry = {"time": datetime.now().isoformat(timespec="seconds"), "action": "upd", "candidate": str(cand),
             "sha256": sha_before, "level": res["level"], "hardware_status": res.get("hardware_status"),
             "volume": str(vol), "test_dir": test_dir,
             "receipt": str(receipt), "readback": "OK"}
    log(entry)
    print("\n".join(notes))
    print(f"已写入 {dst}（级别 {res['level']}，回读一致）")
    print(checklist(res["level"]))
    return entry


def prep_dbgcmd(cmds: list[str], vol: Path, test_dir: bool = False) -> dict:
    policy = m9_gate.load_policy()
    allow = set(policy["dbgcmd_allowlist"])
    for c in cmds:
        word = c.split()[0] if c.split() else ""
        if word not in allow:
            raise Refuse(f"命令 {c!r} 不在白名单 {sorted(allow)} 内")
        if word == "beep":
            parts = c.split()
            if len(parts) != 3 or not all(x.isdigit() for x in parts[1:]) or not (100 <= int(parts[1]) <= 8000 and 1 <= int(parts[2]) <= 2000):
                raise Refuse("beep 需要两个整数：频率 100–8000、时长 1–2000 ms")
    notes = check_volume(vol, test_dir)
    conflicts = root_conflicts(vol)
    if conflicts:
        raise Refuse(f"卡根目录已有 {conflicts}，请先移走（L0 测试卡不要放 .upd）")
    dst = vol / DBG_NAME
    dst.write_bytes(("# L0 test, written by m9_card_prep.py\n" + "\n".join(cmds) + "\n").encode("ascii"))
    entry = {"time": datetime.now().isoformat(timespec="seconds"), "action": "dbgcmd", "commands": cmds,
             "volume": str(vol), "test_dir": test_dir}
    log(entry)
    print("\n".join(notes))
    print(f"已写入 {dst}：{cmds}。插卡开机即执行；取卡或删文件即恢复。")
    return entry


def main() -> int:
    ap = argparse.ArgumentParser(description="Leica M9 SD 卡准备（必须先过门禁）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("upd")
    u.add_argument("candidate", type=Path)
    u.add_argument("--ack-known-issues", action="store_true", help="确认要刷一个实机功能不完善的版本")
    g = u.add_mutually_exclusive_group(required=True)
    g.add_argument("--volume", type=Path)
    g.add_argument("--test-dir", type=Path)
    d = sub.add_parser("dbgcmd")
    d.add_argument("commands", nargs="+")
    g2 = d.add_mutually_exclusive_group(required=True)
    g2.add_argument("--volume", type=Path)
    g2.add_argument("--test-dir", type=Path)
    a = ap.parse_args()
    vol = a.volume or a.test_dir
    try:
        if a.cmd == "upd":
            prep_upd(a.candidate, vol, test_dir=a.test_dir is not None, ack_known_issues=a.ack_known_issues)
        else:
            prep_dbgcmd(a.commands, vol, test_dir=a.test_dir is not None)
    except Refuse as e:
        print(f"拒绝：{e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
