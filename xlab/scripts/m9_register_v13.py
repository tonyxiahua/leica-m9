#!/usr/bin/env python3
"""Register Pro Max v1.3 as a base in the safety policy, with the five BF547 patch sets XLAB 15 uses,
made by the XLAB scripts themselves on the v1.3 main program (as XLAB 14's were on v1.2).

    python3 scripts/m9_register_v13.py [EVIDENCE_FILE [EVIDENCE_FILE_16]]

The evidence text of the patch sets comes from EVIDENCE_FILE (UTF-8) if given; that of the two XLAB 16 sets
(category pages, about page; scripts/m9_menu_tabs.py, scripts/m9_about.py) from EVIDENCE_FILE_16. Re-running replaces the
promax_v1.3 entry (a set's evidence already on record stays unless its file is given; pass "-" as EVIDENCE_FILE to give
only EVIDENCE_FILE_16); the other bases are left alone.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))
import m9_gate as g
import m9_base12 as mb

B = 0x20000
SHA = "b29b215a0f4f38677188870f36b4d0a15cb4fef13f004c2c3db114e5a48117f3"
OFF = "INFO 页：关掉 Pro Max v1.3 自带的 INFO 页布局"
I18N, ISO, METER, MENU = "INFO 页标题跟随语言", "INFO 页左下卡片显示 ISO", "INFO 页曝光指示", "主菜单分组重排"
TABS, ABOUT = "菜单分类页", "XLAB FILM 关于页"
EV16 = "2026-12-20 静态核对（脚本断言、新代码逐条反汇编比对）；模拟器、实机未验证。"
NOTE_TABS = ("scripts/m9_menu_tabs.py（XLAB 16）：MENU 分成八页（色彩、画质设置、胶片模拟、曝光、拍摄、显示与存储、相机、维护），"
             "标题栏左边写页名、右边八个小格标出当前页，左右键换页（到头绕回），上下键和 SET 不变，RIGHT 不再打开选项。"
             "主菜单表 0x2aec8 按页的先后重写成 36 条（上游画质子页的五行并进来；“胶片模拟”“画质设置”“INFO 页布局”三行拿掉），"
             "仍是一张连续的表，原厂三个只看前 31 条的循环要找的表项都在前 31 条内；胶片页用上游自己的表 0x5af8c，不改。"
             "换页不换表：建列表时（0x54368）把不属于当前页的表项当作隐藏，行位置仍由上游子页的排版例程算（0xd21ca 处补一句“隐藏的行不排”）。"
             "fm_mode（0xc0a78）改作页号 1–8，初值 1；页号越界按 1 处理。没有可见行的页（快照模式下）顺着按键方向跳过。"
             "胶片页的三行在上游自己的表里，原厂按预设隐藏表项的循环（0x42f20）只走主菜单表、管不到它们；上游靠隐藏通向子页的那一行，"
             "这里让它们跟随主菜单表里掩码相同（6）、循环里没有特例的“固件”一行：快照模式下胶片页一起隐藏。"
             "新代码 778 字节放在四段不再有人进来的地方：上游子页的按键例程 0xd2064–0xd2164（它唯一的入口 0xd6454 改成直接跳到原厂处理）、"
             "上游 INFO 布局的卡片例程 0xd4d30–0xd4eb4 和绘制例程 0xcc9f0–0xcca66（「关掉 Pro Max 自带的 INFO 页布局」之后无入口，脚本的 check 逐项断言）、"
             "方案 24 例程的尾部 0x2794c–0x279e2。本组覆盖「主菜单分组重排」的那张表，两者不同时应用。")
NOTE_ABOUT = ("scripts/m9_about.py（XLAB 16）：菜单“固件”一行打开的关于页（上游第 67 步，绘制例程 0xa573c）改成 XLAB FILM 的："
              "第一张卡片是 XLAB FILM 字标（132×12、四级灰度的位图，l10n/xlab_film_wordmark.txt，scripts/m9_wordmark.py 用 Helvetica Neue Bold 画出）、"
              "“Leica M9 · XLAB Version”和“开源免费 · 非官方固件”；第二张“作者 / XLAB FILM”；第三张“网站 / xlabfilm.com”。"
              "改的是：字符串块 0x3a677–0x3a6b6（前三个要翻译的键原地不动）、八行文字的表 0xd3f4c、三张卡片的表 0xd3fcc、"
              "绘制例程结尾 0xa57e6 改成跳到新例程 logo（画完字标后照原样返回）。logo 和位图共 508 字节，放在上游 INFO 布局的按键例程 "
              "0xcabac–0xcadd4（「关掉 Pro Max 自带的 INFO 页布局」之后只有已改回的槽 0xfcd0c 指过它，check 断言）。"
              "上游作者的署名和版权保留在仓库的 LICENSE 和 README 里。")


def stages(b0: bytes) -> list[bytes]:
    import m9_info_dots as dots
    import m9_info_i18n as ii
    import m9_info_iso as iso
    import m9_menu_order as mo
    b1 = mb.apply_info_off(b0)
    b2 = ii.apply(b1)
    b3 = iso.apply(b2)
    b4 = dots.apply(b3, "4m")
    import m9_about
    import m9_menu_tabs as tabs
    b6 = tabs.apply(b4)
    return [b0, b1, b2, b3, b4, mo.apply(b4), b6, m9_about.apply(b6)]


def diff_runs(a: bytes, b: bytes, gap: int = 4) -> list[tuple[int, int]]:
    """[(offset, length)] of the places where b differs from a; runs closer than gap bytes are joined."""
    runs, start, prev = [], None, None
    for i in range(len(a)):
        if a[i] != b[i]:
            if start is not None and i - prev - 1 > gap:
                runs.append((start, prev + 1 - start))
                start = None
            if start is None:
                start = i
            prev = i
    if start is not None:
        runs.append((start, prev + 1 - start))
    return runs


def patch_list(b0: bytes, before: bytes, after: bytes, spans: list[tuple[int, int]]) -> list[dict]:
    """The registered form: every span (load address, length) where this stage writes, old = base bytes."""
    out = []
    for addr, n in spans:
        o = addr - B
        assert after[o:o + n] != before[o:o + n] or n == 0
        out.append({"addr": hex(addr), "old": b0[o:o + n].hex(), "new": after[o:o + n].hex()})
    return out


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "-":
        sys.argv[1:2] = []
        sys.argv.insert(1, "")
    evidence = (Path(sys.argv[1]).read_text(encoding="utf-8").strip() if len(sys.argv) > 1 and sys.argv[1] else
                "2026-12-20 静态核对（m9_base12.check、各脚本断言、反汇编比对）；模拟器、实机未验证。")
    pol = json.load(open(g.POLICY_PATH, encoding="utf-8"))
    v12 = next(b for b in pol["bases"] if b["id"] == "promax_v1.2")
    cur = next((b for b in pol["bases"] if b["id"] == "promax_v1.3"), {})
    kept = {x["name"]: x["evidence"] for x in cur.get("bf547_patch_sets", [])}     # evidence already on record stays
    info = {
        "id": "promax_v1.3", "name": "LiJianle Pro Max v1.3", "path": "bases/promax_v1.3/M9-2_013.UPD", "sha256": SHA,
        "evidence": ("上游作者发布（LiJianle/leica-m9 Release v1.3，第 87 步，M9-2_013.UPD，提交 4c8c998）；2026-12-20 经用户同意从该 "
                     "Release 下载，SHA-256 与发布说明一致；其 BF547 与本机按 mods/m9-plus/mod-menu87.json 的补丁数据（原值逐条核对）"
                     "在官方 1.216 上拼出的逐字节相同。上游说明：作者已在自己的 M9 上刷机拍摄使用。本项目用户没有实机刷过 v1.3 本身。"),
        "allowed_diff_leaves": ["GUI/TRANS"],
        "note": ("XLAB 15 起的基础包。相对 v1.2 改了 BF547、BF561、LUTS/PROCESS/LUTS（动态范围优化、胶片模拟）、GUI/TRANS、"
                 "GUI/FONT1、GUI/FONT2；FPGA、BODY、LENS、GAINMAP 不变。XLAB 不改色彩数据和字库，派生包只能在 GUI/TRANS（L2）"
                 "和 BF547 的登记位置（L3）上与它不同。"),
        "bf547_text_slots": [dict(s, note=s["note"] + "；Pro Max v1.3 里这一段与 v1.2 相同（2026-12-20 逐字节比对）")
                             for s in v12["bf547_text_slots"]],
    }
    st = g.Stock(pol)
    base = g.Base(info, st.key)
    b0 = base.leaf("BF547")
    mb.check(b0)
    mb.configure("v1.3")
    try:
        s = stages(b0)
        lay = mb.layout()
        import m9_info_meter as meter
        r1, r2 = lay["meter region 1"], lay["meter region 2"]
        spans = {
            OFF: [(slot, 4) for slot, *_ in mb.INFO_SLOTS],
            I18N: [(p["addr"], len(p["new"])) for p in __import__("m9_info_i18n").patches(s[1])],
            ISO: [(0x2829A, 6), (0x2A89C, 10), (lay["iso_fmt"][0], lay["iso_fmt"][1] - lay["iso_fmt"][0])],
            METER: [(0x2A00C, 0x2A986 - 0x2A00C), (r1[0], r1[1] - r1[0]), (r2[0], r2[1] - r2[0]), (meter.SLOT, 4)],
            MENU: [(0x2AEC8, __import__("m9_menu_order").N * 32)],
            TABS: [(q["addr"], len(q["new"])) for q in __import__("m9_menu_tabs").patches(s[4])],
            ABOUT: [(q["addr"], len(q["new"])) for q in __import__("m9_about").patches(s[6])],
        }
        order = [(OFF, 0, 1, []), (I18N, 1, 2, [OFF]), (ISO, 2, 3, [I18N]), (METER, 3, 4, [OFF, I18N, ISO]), (MENU, 4, 5, []),
                 (TABS, 4, 6, [OFF]), (ABOUT, 6, 7, [OFF])]
        notes = {
            OFF: ("scripts/m9_base12.py（v1.3）：与 v1.2 上同名补丁相同的三个槽（0xfcd08 / 0xfcd0c / 0xfcd20）改回 v1.0 的值；"
                  "v1.3 里这三个槽、上游 INFO 页布局的入口（0xcc9f0 / 0xcabac / 0xcca66）、卡片例程和它的三处调用都与 v1.2 逐字节相同，"
                  "m9_base12.check 在 v1.3 上通过。菜单里“INFO 页布局”一行由「主菜单分组重排」或「菜单分类页」拿掉。"),
            I18N: "scripts/m9_info_i18n.py（v1.2 模式）：与 v1.2 上同名补丁相同；0x28286 起的六个标题在 v1.3 里未变。",
            ISO: "scripts/m9_info_iso.py：与 v1.2 上同名补丁相同（标题 0x2829a、调用点 0x2a89c、iso_fmt 136 字节在方案 24 例程 0x27608）；这些地方在 v1.3 里未变。",
            METER: ("scripts/m9_info_dots.py（变体 4m）+ scripts/m9_info_meter.py：与 v1.2 上同名补丁相同的点阵 INFO 页和曝光指示；"
                    "只有第二段换了地方：v1.3 第 49 步把新代码放进 0x4a8b0–0x4a9aa（0x368dc、0xc9bb2 调用），所以第二段（326 字节）"
                    f"紧跟第一段放在方案 24 例程的剩余空间 {r2[0]:#x}–{r2[1]:#x}（该例程 0x27606–0x279e2 在 v1.3 里同样没有任何跳转、调用、"
                    "指针或高低半字装载指进来）。0x4a8b0 一带不碰。"),
            MENU: ("scripts/m9_menu_order.py v1.3：Pro Max v1.3 的主菜单表（0x2aec8，34 条）调换先后分五组：画质（饱和度、反差、锐度、"
                   "画质设置 ▶、胶片模拟 ▶）、拍摄、镜头文件与显示、存储卡与维护、相机设置，后四组与 XLAB 14 相同（JPEG 高画质已在上游的"
                   "画质设置子页里）。上游的“INFO 页布局”一行拿掉（这一格放结束项的副本）。别的表项一个字节不改；原厂循环找的表项都在前"
                   " 31 条内（格式化 SD 卡是第 21 条）。上游子页换表后回到 0x2aec8 这张表（指针 0x42338 不变）。"),
        }
        notes[TABS] = NOTE_TABS
        notes[ABOUT] = NOTE_ABOUT
        ev16 = Path(sys.argv[2]).read_text(encoding="utf-8").strip() if len(sys.argv) > 2 else EV16
        sets = []
        for name, i, j, req in order:
            ps = patch_list(b0, s[i], s[j], spans[name])
            ev = ev16 if name in (TABS, ABOUT) else evidence
            if name in kept and not (len(sys.argv) > 2 if name in (TABS, ABOUT) else len(sys.argv) > 1 and sys.argv[1]):
                ev = kept[name]
            sets.append({"name": name, "note": notes[name], "requires": req, "evidence": ev, "patches": ps})
        # every byte a stage changes lies in a registered span of that stage
        for name, i, j, _r in order:
            cov = set()
            for addr, n in spans[name]:
                cov.update(range(addr - B, addr - B + n))
            for o, n in diff_runs(s[i], s[j], 0):
                assert set(range(o, o + n)) <= cov, f"{name}: {B + o:#x} not registered"
    finally:
        mb.restore()
    info["bf547_patch_sets"] = sets
    pol["bases"] = [b for b in pol["bases"] if b["id"] != "promax_v1.3"] + [info]
    pol["updated"] = "2026-12-20"
    Path(g.POLICY_PATH).write_text(json.dumps(pol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for x in sets:
        print(x["name"], [(p["addr"], len(p["new"]) // 2) for p in x["patches"]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
