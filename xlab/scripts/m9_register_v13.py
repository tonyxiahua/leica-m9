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
V20 = "XLAB 20：胶片页的说明和标志，黑白单列一行"
V20_VERSION = "20"
EV20 = "2026-12-23 静态核对（脚本断言、新代码逐条反汇编比对）；模拟器、实机未验证。"
FONT20 = "XLAB 20 的 FONT1：胶片标志的字形和九种语言的说明文字"
EV_EDITION = "2026-12-24 静态核对（与 XLAB 20 同一套脚本和断言；色彩数据、字库各按门禁的规则查过）；模拟器、实机未验证。"
LUTS20 = "XLAB 20 的色彩数据：四款胶片风格（Pro 400H、5207、X-TRA 400、5219）"
EV_LUTS20 = ("2026-12-23 静态核对（scripts/m9_v20_looks.py：用上游公布的 STV MCY、500T 曲线按同一套写法重建基础包的影调表 64–67，"
             "四张都是 2048 字节逐字节相同；写入后只有四款风格的位置与基础包不同，800T 的表和矩阵一个字节不变）。"
             "拍照和 JPEG 流程在模拟器里不运行；实机未验证。")
# 字库 + 词库在内存里的位置（上游 tools/m9fw.py 的 check_limits，第 87 步）：开机时 FONT1、FONT2、TRANS 依次拷进
# 0x141c700 起的 4 MB 缓冲区，每份向上取整到 32 字节；Pro Max v1.3 的颗粒 / 日期水印从 0x175b000 起用这个缓冲区的末尾。
GUI_RAM = {
    "base": "0x141c700", "buffer": 0x400000, "lumps": ["GUI/FONT1", "GUI/FONT2", "GUI/TRANS"], "round": 32,
    "room": {"promax_v1.3": 0x175B000 - 0x141C700},
    "note": ("开机时 FONT1、FONT2、TRANS 依次拷进 0x141c700 起的 4 MB 内存，每份向上取整到 32 字节，放不下的那一份会被悄悄丢掉。"
             "Pro Max v1.3 的颗粒效果和日期水印把自己的数据放在这块内存的末尾，从 0x175b000 起，所以基于 v1.3 的包三份合计不能超过 "
             "3401984 字节（上游 tools/m9fw.py check_limits、docs/m9-plus.md 第 87 步；上游在模拟器里看到装载器写到 0x17567a0）。"
             "XLAB 19 合计 3401184，只剩 800 字节。2026-12-23 做 XLAB 20 时才发现门禁没有这一条，之前的词库上限 160000 是错的。"
             "FONT1 排在最前面这一点 2026-12-23 在模拟器里核对过（在 0x141c700 + 文件偏移处读到 XLAB 20 写进 FONT1 的标记）。"),
}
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


NOTE_V20 = ("scripts/m9_v20.py（XLAB 20），在 XLAB 19 的主程序上改胶片模拟页。"
            "① 胶片页改成四行：胶片风格、黑白、颗粒效果、日期水印。四条表项加结束项是一张新表，页表里胶片页的那条记录改指它；上游原来的三行表不动。"
            "② “黑白”是只在菜单里存在的设置（编号 0x10fc）：读的时候从饱和度换算（0–4 → 关闭，5 → 黑白，6 → 褐色），写的时候写回饱和度"
            "（黑白 5、褐色 6，关闭时回到记住的彩色档）。色彩页的饱和度一行也换成只在菜单里存在的编号 0x10fd：黑白开着的时候它显示并只改“记住的彩色档”"
            "（内存里的一个字，开机后是标准），黑白关掉后才生效。两条设置链（取值 0x42530、分发 0x42854）的第一环改成 bw_get、bw_set，"
            "不是这两个编号的请求原样交给原来的第一环；相机内部和照片里保存的仍是原厂的饱和度 0–6，快照模式那一行和它的列表不动。"
            "③ 饱和度列表（0xe5e88）在“高”之后结束：第六条记录改成结束项，黑白、复古黑白两条不再出现在这一行。"
            "④ 列表绘制里胶片页原来画“仅 JPG，DNG 不变”的 36 字节（0x60d58）改成调用 desc：行下面画一条细线、当前项的名字、一个灰色小框里的 JPG、"
            "两行说明；胶片风格 5207 / 800T、黑白、褐色、颗粒、日期各有一块 88×52 的标志（底色和色带是程序画的矩形，上面的字是 FONT1 里新加的字形）。"
            "弹窗开着时说明跟弹窗里光标所在的选项走（行控件 +0x98 选项表、+0x9c 选项数、+0xa0 光标）；弹窗会盖到说明区的行（颗粒、日期）不重画。"
            "列表只在建立时画标题一行，所以 MENU 列表的按键槽（0xfcfc4）改指 key_ext：先走原来的 tab_key，再在胶片页上重画说明。"
            "⑤ 说明文字不在词库里（字库加词库的内存只剩 800 字节，见 gui_ram），放在 FONT1 没有字形用到的字节里：标记 XL20、每种语言每行的偏移、"
            "UTF-8 字符串；程序按“语言”设置（0x101f，0–8）取行，标记不对就不画说明。"
            "新代码 264 + 660 字节，放在原厂两段没有任何引用的例程里（0xa5d6c–0xa5e7c、0x6e958–0x6ec34）；表和标志的描述放在另外两段"
            "（0xa88c8–0xa8b1c、0xa45f4–0xa475c，只放数据）。这四段在官方 1.216 和 XLAB 19 里逐字节相同，scripts/m9_rooms.py 和 m9_v20.check "
            "逐字节扫描确认没有调用、跳转、指针或立即数指进去（只有静态证据：模拟器不跑拍照和 JPEG 流程）。"
            "按门禁的规则，本组登记的补丁盖住它写到的早先各组的整段（主菜单表、页表所在的那段、列表绘制、按键槽），"
            "还有关于页的版本数字 20 所在的那一段（0x42338，与「XLAB 19」那一段只差这几个点阵数字）。"
            "⑥ 胶片风格是六个选项：关闭、5207、5219、800T、Pro 400H、X-TRA 400（设置值 0、5、4、2、1、3）。5207、5219 和两款富士的色彩数据由 "
            "scripts/m9_v20_looks.py 写进色彩数据文件里上游风格 1、5、3、4 的位置（见 luts_variants；门禁要求本组和那份色彩数据同时出现）。"
            "新的选项表放在数据段里，胶片页的表项、XLAB 17 的 INFO 页代码（0xca9f4 的一对半字装载）和上游 INFO 卡片表（0xd24fc）改指它；"
            "上游的三项表（0x6d318）不动，只有上游那张已经不用的三行页表还指着它。上游 sp_put2（0x47660）里把存着的 4 读成 2、3 读成 5、1 读成 5 的三条条件传送"
            "（0x47672、0x4767a、0x47682）改成 NOP，存着的值原样保留。小图用的平均矩阵（lk_mats10，0x6d3ac，180 字节）按新的色彩数据重算。"
            "六个选项的弹窗会盖住说明区的右半边：这时说明区只画弹窗左边的 160 像素（标志和名字），不画 JPG 小框和两行说明。"
            "（上面 ④ 里的代码字节数和数据段以本组登记的补丁为准：代码 264 + 726 字节；数据另用 0xa7894–0xa79a0、0xa87b4–0xa8884 两段，"
            "同样是没有任何引用的原厂例程。）")


def mats20(luts: bytes) -> tuple:
    """the small picture's matrices before and after XLAB 20's colour data"""
    import m9_v20_looks as lk
    return lk.thumb_mats(luts), lk.thumb_mats(lk.apply(luts))


def edition_builds(x19: bytes, about20, font1: bytes, luts0: bytes) -> dict:
    """edition -> its record of l10n/v20_editions.json with what scripts/m9_v20_edition.py dump makes of it: img, font, luts,
    spans, chars. Each edition is made in a process of its own, because the XLAB 20 scripts read the edition once."""
    import os
    import subprocess
    import tempfile
    import m9_v20_edition as ed
    out = {}
    for name, e in ed.editions().items():
        v17_20 = about20(ed.about_label(font1, e), e["about_version"])    # XLAB 19's program with the about page of this edition
        with tempfile.TemporaryDirectory(prefix="m9ed_") as tmp:
            d = Path(tmp)
            (d / "bf547.bin").write_bytes(v17_20); (d / "font1.bin").write_bytes(font1); (d / "luts.bin").write_bytes(luts0)
            subprocess.run([sys.executable, str(LAB / "scripts" / "m9_v20_edition.py"), "dump", str(d)], check=True,
                           env=dict(os.environ, M9_EDITION=name))
            info = json.load(open(d / "out.json", encoding="utf-8"))
            out[name] = dict(e, img=(d / "bf547.out").read_bytes(), font=(d / "font1.out").read_bytes(), luts=(d / "luts.out").read_bytes(),
                             spans=[(a, n) for a, n in info["spans"]] + [(B + o, n) for o, n in diff_runs(x19, v17_20, 0)],
                             chars=info["chars"])
    return out


def stages(b0: bytes, font1: bytes | None = None, luts: bytes | None = None) -> list[bytes]:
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
    out = [b0, b1, b2, b3, b4, mo.apply(b4), b6, b7, m9_v17.apply(b7, V17_VERSION),
           m9_v17.apply(b7, V18_VERSION, m9_v17.WB_ORDER18),
           m9_v17.apply(b7, V19_VERSION, m9_v17.WB_ORDER18, qr_url())]
    if font1 is not None:
        import m9_v20
        import m9_v20_font
        _font, chars, block = m9_v20_font.apply(font1)
        out.append(m9_v20.apply(m9_v17.apply(b7, V20_VERSION, m9_v17.WB_ORDER18, qr_url()), chars, block, mats20(luts)))
    return out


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
    for k in (1, 2, 3, 4, 5, 6, 7, 8):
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
        "allowed_diff_leaves": ["GUI/TRANS", "GUI/FONT1", "LUTS/PROCESS/LUTS"],
        "luts_rule": "film_looks",
        "note": ("XLAB 15 起的基础包。相对 v1.2 改了 BF547、BF561、LUTS/PROCESS/LUTS（动态范围优化、胶片模拟）、GUI/TRANS、"
                 "GUI/FONT1、GUI/FONT2；FPGA、BODY、LENS、GAINMAP 不变。派生包只能在 GUI/TRANS（L2）、"
                 "GUI/FONT1（L2，XLAB 20 起：只能是 font_variants 里登记的字库，已有字形一个字节不变）、"
                 "LUTS/PROCESS/LUTS（L1，XLAB 20 起：只能是 luts_variants 里登记的色彩数据，只有四款胶片风格的位置与基础包不同，"
                 "规则见 scripts/m9_v20_looks.check_luts）和 BF547 的登记位置（L3）上与它不同。XLAB 19 及以前不改色彩数据。"),
        "bf547_text_slots": [dict(s, note=s["note"] + "；Pro Max v1.3 里这一段与 v1.2 相同（2026-12-20 逐字节比对）")
                             for s in v12["bf547_text_slots"]],
    }
    st = g.Stock(pol)
    base = g.Base(info, st.key)
    b0 = base.leaf("BF547")
    mb.check(b0)
    mb.configure("v1.3")
    try:
        font1 = base.leaf("GUI/FONT1")
        import m9_v20_font
        font20 = m9_v20_font.apply(font1)[0]
        assert not m9_v20_font.check_font(font20, font1)
        luts0 = base.leaf("LUTS/PROCESS/LUTS")
        import m9_v20_looks
        luts20 = m9_v20_looks.apply(luts0)
        assert not m9_v20_looks.check_luts(luts20, luts0)
        s = stages(b0, font1, luts0)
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
        import m9_v20
        _f, chars20, block20 = m9_v20_font.apply(font1)
        v17_20 = v17m.apply(s[7], V20_VERSION, v17m.WB_ORDER18, qr_url())           # the about page's version figures
        own20 = ([(q["addr"], len(q["new"])) for q in m9_v20.patches(v17_20, chars20, block20, mats20(luts0))]
                 + [(B + o, n) for o, n in diff_runs(s[10], v17_20, 0)])
        spans[V20] = cover(own20, spans[OFF] + spans[I18N] + spans[ISO] + spans[METER] + spans[TABS] + spans[ABOUT] + spans[V17] + spans[V19])
        order.append((V20, 10, 11, [V19]))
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
        notes[V20] = NOTE_V20
        ev16 = Path(sys.argv[2]).read_text(encoding="utf-8").strip() if len(sys.argv) > 2 and sys.argv[2] else EV16
        ev17 = Path(sys.argv[3]).read_text(encoding="utf-8").strip() if len(sys.argv) > 3 and sys.argv[3] else EV16
        ev18 = Path(sys.argv[4]).read_text(encoding="utf-8").strip() if len(sys.argv) > 4 and sys.argv[4] else EV16
        ev19 = Path(sys.argv[5]).read_text(encoding="utf-8").strip() if len(sys.argv) > 5 and sys.argv[5] else EV16
        ev20 = Path(sys.argv[6]).read_text(encoding="utf-8").strip() if len(sys.argv) > 6 and sys.argv[6] else EV20
        sets = []
        for name, i, j, req in order:
            ps = patch_list(b0, s[i], s[j], spans[name])
            ev = ev20 if name == V20 else ev19 if name == V19 else ev18 if name == V18 else ev17 if name == V17 else ev16 if name in (TABS, ABOUT) else evidence
            given = (len(sys.argv) > 6 and sys.argv[6] if name == V20 else len(sys.argv) > 5 and sys.argv[5] if name == V19 else len(sys.argv) > 4 and sys.argv[4] if name == V18 else len(sys.argv) > 3 and sys.argv[3] if name == V17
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
        # the editions of XLAB 20 (scripts/m9_v20_edition.py): a set each, in the places of XLAB 20's set and in its stead
        ev_dir = Path(sys.argv[8]) if len(sys.argv) > 8 and sys.argv[8] else None      # <edition>.txt: evidence of that edition
        def about20(label, version=V20_VERSION):
            std, v17m.AB_VER = v17m.AB_VER, label or v17m.AB_VER
            try:
                return v17m.apply(s[7], version, v17m.WB_ORDER18, qr_url())
            finally:
                v17m.AB_VER = std
        eds = edition_builds(s[10], about20, font1, luts0)
        earlier20 = spans[OFF] + spans[I18N] + spans[ISO] + spans[METER] + spans[TABS] + spans[ABOUT] + spans[V17] + spans[V19]
        for name, e in eds.items():
            sp = cover(e["spans"], earlier20)
            cov = set()
            for addr, n in sp:
                cov.update(range(addr - B, addr - B + n))
            for o, n in diff_runs(s[10], e["img"], 0):
                assert set(range(o, o + n)) <= cov, f"{e['set']}: {B + o:#x} not registered"
            given = ev_dir is not None and (ev_dir / f"{name}.txt").exists()
            e["evidence"] = ((ev_dir / f"{name}.txt").read_text(encoding="utf-8").strip() if given else kept.get(e["set"], EV_EDITION))
            e["given"] = given
            labels = "、".join(l["label"] for l in e["looks"])
            sets.append({"name": e["set"], "alternative_to": V20, "edition": name, "requires": [V19], "evidence": e["evidence"],
                         "note": (f"scripts/m9_v20.py 按版本线 {name}（l10n/v20_editions.json，scripts/m9_v20_edition.py）做出：与「{V20}」是同一套指令、"
                                  f"写同样的位置，只是胶片页的四款换成 {labels}（选项名字、标志、说明各自不同），800T 不变；"
                                  + (f"关于页“XLAB Version”那一行写的是“{e['about']}”，" if e["about"] else "关于页“XLAB Version”那一行不变，")
                                  + f"关于页的点阵数字是 {e['about_version']}，菜单“固件”一行是“{e['version']}”；"
                                  + (f"菜单、标志、说明与版本线 {e['layout'] or 'XLAB 20 本身'} 相同（胶片风格一行说明里的版本标注随版本），色彩数据是自己的"
                                     f"（{'、'.join(sorted({l['file'] for l in e['looks']}))}）。" if "of" in e else "胶片风格一行的说明第一句列出这条线的四款。")
                                  +
                                  "门禁把它和 XLAB 20 那一组当作二选一：哪一组整套对得上就算哪一组；它的字库和色彩数据必须同时出现。"),
                         "patches": patch_list(b0, s[10], e["img"], sp)})
    finally:
        mb.restore()
    info["bf547_patch_sets"] = sets
    # XLAB 20: FONT1 may differ from the base's, by the rule of m9_v20_font.check_font, and only as a font on this list
    pol["checked_leaves"]["GUI/FONT1"] = "font"
    kept_font = {x["sha256"]: x for x in pol.get("font_variants", [])}
    fsha = g.sha256(font20)
    pol["font_variants"] = [x for x in pol.get("font_variants", []) if x["sha256"] != fsha] + [{
        "path": "GUI/FONT1", "base": "promax_v1.3", "sha256": fsha, "name": FONT20,
        "evidence": ev20 if (len(sys.argv) > 6 and sys.argv[6]) or fsha not in kept_font else kept_font[fsha]["evidence"],
        "note": (f"scripts/m9_v20_font.py 在 Pro Max v1.3 的 FONT1 上做出：文件大小、字形表、已有的每一个字形都不变；{len(chars20)} 个原来不画任何东西的码位"
                 "（U+9E00 起）各得到一个“只有平滑字形、不占宽度”的条目，图形是 l10n/v20_pieces.json 里的标志文字；另有一块说明文字"
                 "（l10n/v20_desc.json，九种语言）。新图形和文字都放在没有任何字形读到的字节里（上游第 58 步清空的生僻字位图）。"),
    }]
    pol["font_variants"] = [x for x in pol["font_variants"] if x["sha256"] == fsha or x.get("base") != "promax_v1.3"]   # one XLAB 20 font
    for name, e in eds.items():                                                      # and one an edition, tied to the edition's set
        sha_f, sha_l = g.sha256(e["font"]), g.sha256(e["luts"])
        assert not m9_v20_font.check_font(e["font"], font1) and not m9_v20_looks.check_luts(e["luts"], luts0)
        ev = lambda sha, kept_: e["evidence"] if e["given"] or sha not in kept_ else kept_[sha]["evidence"]
        if sha_f != fsha:                                                            # XLAB 20's own font is on the list already, with no set
            pol["font_variants"].append({
                "path": "GUI/FONT1", "base": "promax_v1.3", "sha256": sha_f, "name": f"{e['line']} {e['title']}的 FONT1", "with_set": e["set"],
                "evidence": ev(sha_f, kept_font),
                "note": (f"scripts/m9_v20_font.py 按版本线 {e['layout']} 做出，规则与 XLAB 20 的字库相同：{len(e['chars'])} 个新码位是这条线的标志文字"
                         f"（l10n/v20_pieces_{e['layout']}.json），另有这条线的说明文字（l10n/v20_desc_{e['layout']}.json）。"
                         + (f"版本线 {name} 的说明里把版本标注 {e['relabel'][0]} 换成 {e['relabel'][1]}，别的相同。" if e.get("relabel") else ""))})
        else:
            assert e.get("plain"), name
        e["luts_entry"] = {
            "path": "LUTS/PROCESS/LUTS", "base": "promax_v1.3", "sha256": sha_l, "with_set": e["set"],
            "name": f"{e['line']} {e['title']}的色彩数据：四款胶片风格（" + "、".join(l["label"] for l in e["looks"]) + "）",
            "evidence": ev(sha_l, {x["sha256"]: x for x in pol.get("luts_variants", [])}),
            "note": ("scripts/m9_v20_looks.py 按版本线 " + name + " 做出，写法和规则与 XLAB 20 的色彩数据相同：四款写在风格值 1、5、3、4 的位置，"
                     "800T（值 2）一个字节不变。数据来自 " + "；".join(
                         f"film_looks/{f}（{json.load(open(LAB / 'film_looks' / f, encoding='utf-8'))['source']}；"
                         f"{json.load(open(LAB / 'film_looks' / f, encoding='utf-8'))['license']}）"
                         for f in sorted({l["file"] for l in e["looks"]})) + "。")}
    # XLAB 20: the colour data may differ from the base's in the places of the four film looks, and only as a file on this list
    lsha = g.sha256(luts20)
    kept_luts = {x["sha256"]: x for x in pol.get("luts_variants", [])}
    ev_l = Path(sys.argv[7]).read_text(encoding="utf-8").strip() if len(sys.argv) > 7 and sys.argv[7] else EV_LUTS20
    pol["luts_variants"] = [x for x in pol.get("luts_variants", []) if x.get("base") != "promax_v1.3"] + [{   # other bases' stay
        "path": "LUTS/PROCESS/LUTS", "base": "promax_v1.3", "sha256": lsha, "name": LUTS20, "with_set": V20,
        "evidence": ev_l if (len(sys.argv) > 7 and sys.argv[7]) or lsha not in kept_luts else kept_luts[lsha]["evidence"],
        "note": ("scripts/m9_v20_looks.py 在 Pro Max v1.3 的色彩数据文件上做出，文件大小不变。上游一款胶片风格只是数据：两张影调表、"
                 "sRGB 和 Adobe RGB 各一对矩阵、一张 9×13×13 的颜色修正表。上游有五个风格值，菜单里只用两个（5 = 5207、2 = 800T），"
                 "1、3、4 的数据还在文件里没人用。XLAB 20 把 Pro 400H、5207、X-TRA 400、5219 四款写进风格值 1、5、3、4 的位置（用户 2026-12-23 晚把原先放在 1、3 的 5203、5213 换成两款富士；5 原来是上游自己的 5207，"
                 "换成按数据表推出来的版本），800T（值 2）的表、矩阵和修正表一个字节不变。数据来自 film_looks/vision3.json 和 film_looks/fuji.json"
                 "（scripts/m9_vision3.py、m9_fuji.py 由 spektrafilm 的胶片数据推出，CC BY-SA 4.0，公开发布时要署名）。"
                 "影调表按上游第 59、78 步的存法存（高光折叠），不加上游给自己各款风格的暗部抬升（用户 2026-12-23：按数据表原样）。"
                 "规则（check_luts）：四款的位置之外一个字节不许变；五款的影调表单调上升；矩阵每行正系数之和小于 32768、一对矩阵在 G = R 处接得上；"
                 "修正表每个节点只有三个字段的位。DNG 不经过这些数据。"),
    }]
    pol["luts_variants"] += [e["luts_entry"] for e in eds.values()]
    note = pol.get("component_max_size_note", "")
    old_txt = "XLAB 不改色彩数据，所以只放行 v1.3 本身和由它派生的包。"
    if old_txt in note:
        pol["component_max_size_note"] = note.replace(old_txt, "XLAB 19 及以前不改色彩数据；XLAB 20 只改四款胶片风格的位置，文件大小不变。所以只放行 v1.3 本身和由它派生的包。")
    pol["gui_ram"] = dict(GUI_RAM, room=dict(pol.get("gui_ram", {}).get("room", {}), **GUI_RAM["room"]))     # other bases' room stays
    room = GUI_RAM["room"]["promax_v1.3"]
    fixed = sum((len(base.leaf(x)) + 31) & ~31 for x in ("GUI/FONT1", "GUI/FONT2"))
    pol["trans_max_size"] = (room - fixed) & ~31
    pol["trans_max_size_note"] = (f"词库 GUI/TRANS 的大小上限（字节）。官方 131704；Pro Max v1.3 为 137476；XLAB 19 为 154488（实机正常）。"
                                  f"上限 {pol['trans_max_size']} 来自 gui_ram：字库加词库在内存里只到 0x175b000，两份字库取整后占 {fixed}，"
                                  f"剩下 {room - fixed}。2026-12-23 之前这里写的是 160000，没有算颗粒效果占用的内存末尾，是错的"
                                  "（XLAB 12–19 都没有超过真正的上限）。")
    pol["bases"] = [b for b in pol["bases"] if b["id"] != "promax_v1.3"] + [info]
    pol["updated"] = "2026-12-25"
    Path(g.POLICY_PATH).write_text(json.dumps(pol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for x in sets:
        print(x["name"], [(p["addr"], len(p["new"]) // 2) for p in x["patches"]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
