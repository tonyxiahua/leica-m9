#!/usr/bin/env python3
"""Register Pro Max v1.3 as a base in the safety policy, with the five BF547 patch sets XLAB 15 uses,
made by the XLAB scripts themselves on the v1.3 main program (as XLAB 14's were on v1.2).

    python3 scripts/m9_register_v13.py [EVIDENCE_FILE [EVIDENCE_FILE_16 [EVIDENCE_FILE_17 [EVIDENCE_FILE_18]]]]

The evidence text of the patch sets comes from EVIDENCE_FILE (UTF-8) if given; that of the two XLAB 16 sets
(category pages, about page; scripts/m9_menu_tabs.py, scripts/m9_about.py) from EVIDENCE_FILE_16. Re-running replaces the
promax_v1.3 entry (a set's evidence already on record stays unless its file is given; pass "-" as EVIDENCE_FILE to give
only EVIDENCE_FILE_16, "-" for both to give only EVIDENCE_FILE_17, and so on); the other bases are left alone.
The XLAB 17 set (scripts/m9_v17.py) writes inside patches of three earlier sets (INFO draw, category pages, about page);
where it does, its registered patch covers the whole earlier patch, as the gate asks.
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
V17 = "XLAB 17：页图标、关于页、白平衡列表、INFO 图标"
V17_VERSION = "17"
V18 = "XLAB 18：白平衡列表改成日光、白炽灯在前，去掉 3100 K"
V18_VERSION = "18"
V19 = "XLAB 19：关于页加二维码"
V19_VERSION = "19"
V19_DATA = Path(__file__).resolve().parent.parent / "l10n" / "promax19_l10n.json"      # its "_qr_url" is the code's address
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


NOTE_V17 = ("scripts/m9_v17.py（XLAB 17），在 XLAB 16 的主程序上再改四处。"
            "① MENU 每页标题前画一个 16×16 的图标（l10n/xlab_icons.txt，scripts/m9_icons.py 画出），标题从 x = 10 挪到 32："
            "列表绘制 0x60d04 的一条立即数、0x60d20 的调用改成先画页标再画图标。"
            "② “固件”一行打开的关于页换成新版式：上面 XLAB FILM 字标和 Leica M9，一条线，下面 XLAB Version 和点阵的大号版本数字，"
            "左下一条红线；不再有作者、网址和“开源免费 · 非官方固件”。绘制例程 0xa5752 处直接跳到新例程；版本数字的点阵随补丁登记（本组是 17）。"
            "③ SET 菜单的白平衡列表换成新表（11 项）：日光、3100 K、色温设定、自动、白炽灯、荧光灯 1、荧光灯 2、闪光灯、阴天、阴影、手动。"
            "“3100 K”是新加的一项，表里的值是 10；选项派发链的头 0x42854 先经过 wb_disp：遇到（白平衡 0x4002，10）先派发（色温 0x4003，11 = 3100 K），"
            "再派发（0x4002，9 = 色温设定），所以相机里存下的仍是原有的“色温设定”，没有新的取值。指向旧表 0xe7aa8 的四个指针改指新表；"
            "上游画图标的例程 0x8722a 前面加一段，把 10 当 9 画。"
            "④ INFO 页 ISO 一行的左上角画出影响画面的设置：白平衡图标（上游放在 FONT1 里的那一套），色温模式下后面跟色温数字；"
            "胶片风格不是关闭时画胶片图标和风格名；颗粒效果不是关闭时画颗粒图标。INFO 绘制例程结尾 0x2a61c 的 UNLINK 改成跳到 info_ext。"
            "新代码和数据放在这些不再有入口的地方：上游“INFO 页布局”一行（XLAB 15 起菜单里没有这一行，任何菜单表里都没有编号 0x10f7 的表项）"
            "的弹窗绘制例程体 0xca84e–0xcabac 和按键例程体 0xd4f1c–0xd506e（两处判断后面的分支各改成 NOP，例程体从此进不去）；"
            "上游的页表指针和画质子页的表 0x42338–0x424b4（只有 fp_init 读，而 fp_init 自 XLAB 16 起无人调用）；"
            "以及 XLAB 16 关于页被新版式取代后空出来的三段：旧绘制例程余下的 0xa5756–0xa57e6、文字和卡片表 0xd3f4c–0xd3fd8、logo 例程的头 64 字节 "
            "0xcabac–0xcabec（后面的字标位图继续用）。scripts/m9_v17.py 的 check 逐项断言“没有别处指进来”。"
            "本组改到「INFO 页曝光指示」「菜单分类页」「XLAB FILM 关于页」登记过的补丁内部，凡是这样的地方，本组登记的补丁都把那一整段盖住。")
NOTE_V18 = ("scripts/m9_v17.py 的 WB_ORDER18（XLAB 18），叠在「XLAB 17」之上，只改它放在 0x42338 的那一段数据："
            "白平衡列表改成 10 项——日光、白炽灯、色温设定、自动、荧光灯 1、荧光灯 2、闪光灯、阴天、阴影、手动，都是原厂的十个表项，只调换先后，"
            "没有“3100 K”那一项（机主用过 XLAB 17 后说明：他要的是相机自带的白炽灯预设）；关于页的点阵版本数字改成 18。"
            "列表仍在原处、仍占 12 条记录的位置（多出的一条填 0），后面的调色板、数字点阵、文字和图标都不挪动，程序一个字节不改。"
            "XLAB 17 的 wb_disp 和图标前置段照旧留着，列表里不再有取值 10，它们不会再被触发。"
            "按门禁的规则，本组登记的补丁盖住「XLAB 17」登记的那一整段（0x42338 起 360 字节）。")


NOTE_V19 = ("scripts/m9_v17.py 带 qr 参数（XLAB 19），叠在「XLAB 17」之上，内容是 XLAB 18 的白平衡列表再加关于页的二维码："
            "关于页横线下面左边画一块 132 像素见方的白底，里面是 29×29 格、每格 4 像素的二维码（内容是 l10n/promax19_l10n.json 的 _qr_url，"
            "scripts/m9_qr.py 生成，纠错级别 M），“XLAB Version”挪到右边数字上方，红色短线挪到版本数字下面。版本数字和二维码用同一个例程 dots 画，它取代数字原来自己的循环。"
            "为腾地方：INFO 页的小例程 ie_num 从 0xd4f1c 那一段挪到 0xca84e 那一段，“曝光设置”页的图标从 0xca84e 那一段挪到"
            "原厂白平衡列表原来的位置 0xe7aa8–0xe7b84（数据：二维码的描述 132 字节 + 图标 64 字节；这里不放程序）。那张原厂列表自 XLAB 17 起"
            "已没有任何指针指向它（四处指针都改指新列表），m9_v17.check 逐字扫描确认没有别的字指进它的任何位置。"
            "白平衡列表与 XLAB 18 相同（日光、白炽灯、色温设定、自动……），只占 11 条记录的位置。"
            "按门禁的规则，本组登记的补丁盖住「XLAB 17」登记的 0xca84e、0xd4f1c、0x42338、0xa5756 四整段；"
            "包里「XLAB 18」那一套因此不单独成立（它的那一段由本组接管）。")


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
    b7 = m9_about.apply(b6)
    import m9_v17
    return [b0, b1, b2, b3, b4, mo.apply(b4), b6, b7, m9_v17.apply(b7, V17_VERSION),
            m9_v17.apply(b7, V18_VERSION, m9_v17.WB_ORDER18),
            m9_v17.apply(b7, V19_VERSION, m9_v17.WB_ORDER18, qr_url())]


def qr_url() -> str:
    return json.load(open(V19_DATA, encoding="utf-8"))["_qr_url"]


def cover(own: list[tuple[int, int]], earlier: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """own spans, widened so that every earlier span they touch lies inside one of them; overlapping spans joined."""
    spans = [(a, a + n) for a, n in own]
    for a, n in earlier:
        if any(lo < a + n and a < hi for lo, hi in spans):
            spans.append((a, a + n))
    spans.sort()
    out = [list(spans[0])]
    for lo, hi in spans[1:]:
        if lo <= out[-1][1]:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return [(lo, hi - lo) for lo, hi in out]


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
    for k in (1, 2, 3, 4, 5):
        if len(sys.argv) > k and sys.argv[k] == "-":
            sys.argv[k] = ""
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
        own17 = [(q["addr"], len(q["new"])) for q in __import__("m9_v17").patches(s[7], V17_VERSION)]
        spans[V17] = cover(own17, spans[METER] + spans[TABS] + spans[ABOUT])
        spans[V18] = cover([(B + o, n) for o, n in diff_runs(s[8], s[9], 0)], spans[V17])
        assert spans[V18] == [x for x in spans[V17] if x[0] == __import__("m9_v17").RB], spans[V18]
        order = [(OFF, 0, 1, []), (I18N, 1, 2, [OFF]), (ISO, 2, 3, [I18N]), (METER, 3, 4, [OFF, I18N, ISO]), (MENU, 4, 5, []),
                 (TABS, 4, 6, [OFF]), (ABOUT, 6, 7, [OFF]), (V17, 7, 8, [OFF, METER, TABS, ABOUT]),
                 (V18, 8, 9, [V17]), (V19, 9, 10, [V17])]
        v17m = __import__("m9_v17")
        own19 = [(q["addr"], len(q["new"])) for q in v17m.patches(s[7], V19_VERSION, v17m.WB_ORDER18, qr_url())
                 if s[9][q["addr"] - B:q["addr"] - B + len(q["new"])] != q["new"]]
        spans[V19] = cover(own19, spans[V17])
        assert len(spans[V19]) == 5 and all(any(a <= r < a + n for a, n in spans[V19])
                                            for r in (v17m.RA, v17m.RE, v17m.RB, v17m.OB, v17m.RW)), spans[V19]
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
        notes[V17] = NOTE_V17
        notes[V18] = NOTE_V18
        notes[V19] = NOTE_V19
        ev16 = Path(sys.argv[2]).read_text(encoding="utf-8").strip() if len(sys.argv) > 2 and sys.argv[2] else EV16
        ev17 = Path(sys.argv[3]).read_text(encoding="utf-8").strip() if len(sys.argv) > 3 and sys.argv[3] else EV16
        ev18 = Path(sys.argv[4]).read_text(encoding="utf-8").strip() if len(sys.argv) > 4 and sys.argv[4] else EV16
        ev19 = Path(sys.argv[5]).read_text(encoding="utf-8").strip() if len(sys.argv) > 5 and sys.argv[5] else EV16
        sets = []
        for name, i, j, req in order:
            ps = patch_list(b0, s[i], s[j], spans[name])
            ev = ev19 if name == V19 else ev18 if name == V18 else ev17 if name == V17 else ev16 if name in (TABS, ABOUT) else evidence
            given = (len(sys.argv) > 5 and sys.argv[5] if name == V19 else len(sys.argv) > 4 and sys.argv[4] if name == V18 else len(sys.argv) > 3 and sys.argv[3] if name == V17
                     else len(sys.argv) > 2 and sys.argv[2] if name in (TABS, ABOUT)
                     else len(sys.argv) > 1 and sys.argv[1])
            if name in kept and not given:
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
