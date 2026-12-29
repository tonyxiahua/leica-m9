#!/usr/bin/env python3
"""Register Pro Max v1.4 as a base and XLAB 22 on it in safety/m9_safety_policy.json.

    python3 scripts/m9_register_v14.py base                 # the base, with no XLAB patch set (a package may not differ from it)
    python3 scripts/m9_register_v14.py xlab22 [EVIDENCE.txt]  # XLAB 22: its patch set, its FONT1 and its colour data,
                                                            # and the same three for each of its editions
                                                            # (l10n/v22_editions.json: Kodok, Fujifolm, black and white, sepia)
    python3 scripts/m9_register_v14.py v230                 # XLAB 2.3.0: the five packages of l10n/v23_editions.json, each an
                                                            # alternative to XLAB 22's set; what is registered stays as it is

What is different from the bases before (notes/promax_v1.4/PLAN.md):
  * the fonts. Upstream v1.4 draws 90 Latin letters, digits and signs in another typeface (LG1052). The owner keeps the
    one before (2026-12-26). So what a package is compared with is not the file's FONT1 / FONT2 but what
    scripts/m9_v22_font.py makes of them and Pro Max v1.3's ("latin_from"): v1.3's pictures and advances for those 90
    characters, everything else v1.4's, FONT1's smooth pictures packed so that XLAB's emblems find room, FONT2 made
    32768 bytes shorter (bytes no character reads), which is what lets the word list of nine languages fit into the
    memory the camera has for fonts and words ("trans_max_size" of this base). Both results are pinned here by
    SHA-256 ("derived_leaves"); the gate makes them again and refuses the base when they differ.
  * one patch set. XLAB 22 is registered whole: every run of bytes in which its main program differs from v1.4's
    (the text slot of the menu's Firmware row apart). The stages it is made of are the ones of XLAB 15-21
    (scripts/m9_base12.py, m9_info_*.py, m9_menu_tabs.py, m9_about.py, m9_v17.py, m9_v20.py), each with its own checks.
  * the editions (2026-12-27, the user: "四个胶片版本也做成 22 再公布"): each is registered whole as well, as an
    alternative to XLAB 22's set ("alternative_to"), with a FONT1 and a colour data file of its own. The gate takes the
    one member of the family whose every patch is there. Each is built in a process of its own (the XLAB 20 scripts
    read the edition once).
  * no picks ("picks": false): scripts/m9_pick.py knows Pro Max v1.3 only.
  * nothing of upstream's steps 113-141 has been on a real camera (upstream's own notes); XLAB 22 has not either.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))
import m9_gate as g  # noqa: E402

B = 0x20000
ID, ID13 = "promax_v1.4", "promax_v1.3"
SHA = "66831ecb0c96d197b0b6f9f0be00728f7ce970da5beac6d251aceb3ab68be79e"
FONTS = {"GUI/FONT1": "9de776ab284aab283b807c6fd1bbbe29457cd5e61d62ebf449b6e8ebe50390cb",
         "GUI/FONT2": "c334aaf7d1d71fbcddd7817dc832a7e77c66754c8722285a9f83b40ddd1608cd"}
ROOM = 0x175B000 - 0x141C700                      # as v1.3: upstream's tools/m9fw.py check_limits is unchanged in v1.4
DATA = LAB / "l10n" / "promax22_l10n.json"
V22 = "XLAB 22：XLAB 21 混合款的菜单、INFO 页、关于页和胶片页，装在 Pro Max v1.4 上"
FONT22 = "XLAB 22 的 FONT1：胶片标志的字形和九种语言的说明文字（英文数字是 v1.3 的字形）"
LUTS22 = "XLAB 22 的色彩数据：四款胶片风格（Pro 400H、5207、X-TRA 400、5219，XLAB 21 的调子）"
NO_CAMERA = ("上游第 113–141 步（C 档、自拍档、曝光矫正、DELETE 快调面板、AWB 矫正和动态范围重调等）没有真机证据"
             "（上游自己的说明：未上机）；本项目也没有任何基于 v1.4 的包上过相机。")
EV_ED = ("2026-12-27 静态核对：与 XLAB 22 混合款同一套脚本和断言（m9_base12.check、m9_menu_tabs.check、m9_about.check、m9_v17.check、"
         "m9_v20.check、m9_v22_cells.check_base；字库按 m9_v20_font.check_font，色彩数据按 m9_v20_looks.check_luts），各在自己的进程里做出。实机未验证。" + NO_CAMERA)
EV22 = ("2026-12-27 静态核对（各阶段脚本的断言：m9_base12.check、m9_menu_tabs.check、m9_about.check、m9_v17.check、"
        "m9_v20.check、m9_v22_cells.check_base；字库按 m9_v22_font.check / check_same，色彩数据按 m9_v20_looks.check_luts）。实机未验证。" + NO_CAMERA)


REL230 = "2.3.0"
EV230 = ("2026-12-28 静态核对：与 2.2.0 同一套脚本和断言（m9_base12.check、m9_menu_tabs.check、m9_about.check、m9_v17.check、m9_v20.check、"
         "m9_v22_cells.check_base；字库按 m9_v20_font.check_font，色彩数据按 m9_v20_looks.check_luts），各在自己的进程里做出。2.3.0 只有混合款刷过一台 M9（2026-12-28，用户报告“正常”，没有逐项），四个胶片版本没有上过相机。"
         "2.2.0 只有混合款刷过一台 M9（2026-12-28，用户报告“正常”），没有逐项；上游第 113–141 步没有逐项的真机证据。")


def slot13(pol: dict) -> list:
    """the text slot of the Firmware row: the same eight bytes at the same place in v1.4 (checked here)"""
    b13 = next(b for b in pol["bases"] if b["id"] == ID13)
    slots = json.loads(json.dumps(b13["bf547_text_slots"]))
    st = g.Stock(pol)
    i13 = g.Base(b13, st.key).leaf("BF547")
    return slots, st, i13


def base_entry(pol: dict) -> dict:
    slots, st, i13 = slot13(pol)
    b13 = next(b for b in pol["bases"] if b["id"] == ID13)
    info = {
        "id": ID, "name": "LiJianle Pro Max v1.4", "path": "bases/promax_v1.4/M9-2_014.UPD", "sha256": SHA,
        "evidence": ("上游作者发布（LiJianle/leica-m9 Release v1.4，第 141 步，M9-2_014.UPD）；2026-12-26 经用户同意（“下载并核对”）"
                     "从该 Release 下载，SHA-256 与发布说明一致；其 BF547、BF561 与本机按 mods/m9-plus/mod-menu141.json 的补丁数据"
                     "在官方 1.216 上拼出的逐字节相同（notes/promax_v1.4/PLAN.md 第 9 节）。" + NO_CAMERA),
        "allowed_diff_leaves": ["GUI/TRANS", "GUI/FONT1", "LUTS/PROCESS/LUTS"],
        "luts_rule": "film_looks",
        "picks": False,
        "latin_from": {"id": ID13, "path": b13["path"], "sha256": b13["sha256"]},
        "derived_leaves": dict(FONTS),
        "trans_max_size": 0,                         # set below: what the two derived fonts leave of ROOM
        "note": ("XLAB 22 的基础包。相对 v1.3 改了 BF547、BF561、LUTS/PROCESS/LUTS（末尾多 1027 字节，另有 8 张曲线和三小处；"
                 "XLAB 写四款胶片风格的位置一个字节没变）、GUI/TRANS、GUI/FONT1、GUI/FONT2。"
                 "字库不按文件里的比：上游 v1.4 把 90 个英文、数字、符号换成了 LG1052 字形，用户不要（2026-12-26），"
                 "所以比的是 scripts/m9_v22_font.py 用 v1.3 的字形换回去以后的 FONT1 / FONT2（derived_leaves 里登记了两份的 SHA-256，"
                 "门禁每次重新算一遍，对不上就不认这个基础包）。换回去的 FONT2 比文件里的短 32768 字节：字库和词库开机时一起拷进"
                 "一块内存，两份字库从原厂起大小没变过，只给词库留 155296 字节；v1.4 自己的词库 140484，加上 XLAB 另外六种语言的"
                 "译文是 167 KB，放不下。FONT2 里有 620 KB 没有任何字符读到，m9_v22_font.shrink 把表格和文件末尾往前挪 32768 字节，"
                 "原来落在那一段里的图片搬到前面没人读的地方（每个字符的两张图片逐字节相同，check_shrunk）。装载器按名字找分段、"
                 "按文件末尾的记录找表格（0x4bd8c），主程序里没有任何指令装载 FONT2 或词库在内存里的地址（2026-12-26 逐条找过）；"
                 "FONT1 大小不变。这样词库上限是 trans_max_size（本条）。字库变短这件事没有上过相机。"
                 "派生包的 FONT2 必须就是换回去的那一份；"
                 "FONT1 只能是 font_variants 里登记的字库（在换回去的那一份上加胶片标志的字形和说明文字）；"
                 "LUTS 只能是 luts_variants 里登记的色彩数据；BF547 只能整套应用登记的补丁。"
                 "没有自选版（picks: false，scripts/m9_pick.py 只认 v1.3）。"
                 "C 档、自拍档和 INFO 页布局那一页（上游的“快捷操作”页）在 XLAB 22 里没有入口：菜单模式 3 从不设置，"
                 "DELETE 快调面板的设置页直接挂在“拍摄”页最后一行。"),
        "bf547_text_slots": slots,
        "bf547_patch_sets": [],
    }
    base = g.Base(info, st.key)
    for s in slots:                                # the slot holds the same text as in v1.3
        o, n = int(s["addr"], 16) - B, int(s["size"])
        assert base.leaf("BF547")[o:o + n] == i13[o:o + n], f"the text slot {s['addr']} is not what it is in v1.3"
    import m9_v22_font                             # the derived fonts come out as pinned; FONT1 with the size of the file's
    size = {p: len(g.blob(base.dec, base.nodes[p])) for p in FONTS}
    assert len(base.leaf("GUI/FONT1")) == size["GUI/FONT1"] and len(base.leaf("GUI/FONT2")) == size["GUI/FONT2"] - m9_v22_font.SHRINK2
    info["trans_max_size"] = (ROOM - sum((len(base.leaf(p)) + 31) & ~31 for p in FONTS)) & ~31
    return info


def write(pol: dict) -> None:
    pol["updated"] = "2026-12-27"
    Path(g.POLICY_PATH).write_text(json.dumps(pol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def cmd_base() -> int:
    pol = json.load(open(g.POLICY_PATH, encoding="utf-8"))
    cur = next((b for b in pol["bases"] if b["id"] == ID), None)
    info = base_entry(pol)
    if cur:                                        # what is registered on it stays
        info["bf547_patch_sets"] = cur.get("bf547_patch_sets", [])
    pol["bases"] = [b for b in pol["bases"] if b["id"] != ID] + [info]
    pol["gui_ram"]["room"][ID] = ROOM
    # the colour data lump of v1.4 is 1024 bytes larger than v1.3's: the cap on that lump goes up to its size
    st = g.Stock(pol)
    size = g.Base(info, st.key).nodes["LUTS"]["size"]
    cap = pol["component_max_size"]
    if cap.get("LUTS", 0) < size:
        cap["LUTS"] = size
        pol["component_max_size_note"] += (f" 2026-12-26：Pro Max v1.4 的 LUTS 为 {size}（比 v1.3 多 1024 字节：动态范围重调的一张表），"
                                           "上限提到这个大小；离分区容量 5242880 还远。基于 v1.3 的包仍然必须与 v1.3 的色彩数据文件一样大"
                                           "（scripts/m9_v20_looks.check_luts），基于 v1.4 的同理。")
    write(pol)
    print("registered the base", ID, "with", len(info["bf547_patch_sets"]), "patch set(s)")
    return 0


def built(path: Path = DATA):
    """XLAB 22, or an edition of it (its text file), as scripts/m9_promax_l10n.py makes it:
    (base, patches of the main program, FONT1, colour data, FONT2), no gate"""
    import m9_promax_l10n as l10n
    import m9_register_v13 as r13
    st, base, data = l10n.load_inputs(path)
    slots = data["_bf547_text"]
    dec, _trans, _log = l10n.make(st, base, data)
    _dec, nodes = g.open_upd(g.seal_upd(dec, st.key), st.key)
    leaf = lambda p: g.blob(_dec, nodes[p])
    bf = bytearray(leaf("BF547"))
    b0 = base.leaf("BF547")
    for addr, s in slots.items():                  # the text slot is not a part of the set
        o = int(addr, 16) - B
        bf[o:o + s["size"]] = b0[o:o + s["size"]]
    runs = r13.diff_runs(b0, bytes(bf), 4)
    patches = [{"addr": hex(B + o), "old": b0[o:o + n].hex(), "new": bytes(bf[o:o + n]).hex()} for o, n in runs]
    return base, patches, leaf("GUI/FONT1"), leaf("LUTS/PROCESS/LUTS"), leaf("GUI/FONT2")


def checked(base, font1: bytes, luts: bytes, font2: bytes) -> None:
    import m9_v20_font
    import m9_v20_looks
    assert font2 == base.leaf("GUI/FONT2"), "FONT2 is not the derived one"
    assert m9_v20_font.check_font(font1, base.leaf("GUI/FONT1")) == [], m9_v20_font.check_font(font1, base.leaf("GUI/FONT1"))[:3]
    assert m9_v20_looks.check_luts(luts, base.leaf("LUTS/PROCESS/LUTS")) == []


def cmd_built() -> int:
    """(a process of one edition) built TEXT.json OUT.json: its patches and the SHA-256 of its FONT1 and colour data"""
    base, patches, font1, luts, font2 = built(Path(sys.argv[2]))
    checked(base, font1, luts, font2)
    Path(sys.argv[3]).write_text(json.dumps({"patches": patches, "font1": g.sha256(font1), "luts": g.sha256(luts)}), encoding="utf-8")
    return 0


def edition_builds(editions: dict | None = None) -> dict:
    """edition of XLAB 22 -> its record with patches, font1, luts (SHA-256); or the same for the editions given, the mix included"""
    import os
    import subprocess
    import tempfile
    import m9_v20_edition as ed
    out = {}
    env = {k: v for k, v in os.environ.items() if k != "M9_EDITION"}
    with tempfile.TemporaryDirectory(prefix="m9v22ed_") as d:
        for name, e in (editions or ed.editions22()).items():
            if editions is None and e.get("plain"):   # mix22 is XLAB 22 itself: the set the others are alternatives to
                continue
            f = Path(d) / f"{name}.json"
            subprocess.run([sys.executable, str(Path(__file__).resolve()), "built", str(LAB / "l10n" / e["text"]), str(f)], check=True, env=env)
            out[name] = dict(e, **json.loads(f.read_text(encoding="utf-8")))
    return out


def cmd_xlab22() -> int:
    ev = Path(sys.argv[2]).read_text(encoding="utf-8").strip() if len(sys.argv) > 2 else EV22
    pol = json.load(open(g.POLICY_PATH, encoding="utf-8"))
    info = next((b for b in pol["bases"] if b["id"] == ID), None)
    assert info, "run `m9_register_v14.py base` first"
    later = lambda rows: [x for x in rows if x.get("release")]           # 2.3.0 and after stay registered
    keep = {k: later([x for x in rows if k == "sets" or x.get("base") == ID]) for k, rows in
            (("sets", info["bf547_patch_sets"]), ("font", pol.get("font_variants", [])), ("luts", pol.get("luts_variants", [])))}
    base, patches, font1, luts, font2 = built()    # first: this names the process's own edition (mix22) before the edition script is loaded
    checked(base, font1, luts, font2)
    eds = edition_builds()                         # each in a process of its own, which does not inherit this one's edition
    info["bf547_patch_sets"] = [{
        "name": V22,
        "requires": [],
        "evidence": ev,
        "note": ("scripts/m9_promax_l10n.py 按 l10n/promax22_l10n.json 做出的主程序与上游 v1.4 的全部差别（菜单“固件”一行的文字位置除外），"
                 f"{len(patches)} 段、{sum(len(p['new']) // 2 for p in patches)} 字节，整套应用或者不用。内容："
                 "① INFO 页：v1.4 把 INFO 页的三个方法槽给了 DELETE 快调面板，XLAB 22 不动槽，改面板里六处跳转，"
                 "把“面板没开时”的画、按键、隐藏接到 XLAB 的 INFO 页（scripts/m9_base12.py INFO_JUMPS）；"
                 "② 菜单八页：上游的画质设置、胶片模拟两个子页和“快捷操作”页不再有入口，"
                 "“曝光矫正”一行进“画质”页（这一页有自己的表，在 0xcb55c）；“DELETE 快调面板”一行不放进菜单"
                 "（scripts/m9_menu_tabs.py 的 v1.4 一节，panel_row(False)），它的设置页的代码留着、没有入口；"
                 "③ 关于页、页图标、白平衡列表（日光、白炽灯在前）、二维码（m9_about.py、m9_v17.py）；"
                 "④ 胶片页的标志和说明、黑白单列一行（m9_v20.py；饱和度一行的菜单编号在 v1.4 上用 0x10fb，因为 0x10fd 是上游的 C 档）；"
                 "⑤ 2026-12-27 快调并进 INFO 页（scripts/m9_v22_cells.py，用户定的“甲，原位改”）：INFO 页第三行分成镜头、白平衡、"
                 "曝光补偿三格（m9_info_dots.py 的 4c 版式；曝光补偿画成尺子：19 个刻度从 -3 到 +3，红色标记在当前值上，刻度上方写 -3、0、+3，用尺子自己的小点阵数字——3×5 个点、每点 1 像素、点距 2 像素、灰色，逐点调画矩形的例程画出，不用菜单字体；用户“改一下曝光改为曝光尺子”“加上一些数字吧”“曝光的字体还需要打磨，现在突兀”“我觉得 D不错”）；在 INFO 页上按上或下，光标落到一格上（其余压暗一半、左边一条红条），"
                 "上下换格（胶片风格、ISO、镜头、白平衡、曝光补偿，顺序和个数写死），左右或拨轮改值，约 2 秒不按键或再按 INFO 退出；"
                 "用的是上游面板的开关、位置和计时，画面只在 XLAB 的 INFO 页上画，上游面板自己的画法和它的十一个子例程的位置"
                 "改放新代码（这些子例程此后没有调用者；尺子的代码用的是其中 pd_zh 的位置，各段代码按大小重新分配位置）。DELETE 键在黑屏和 INFO 页上都直接交回徕卡原来的处理，不开任何东西"
                 "（用户：DELETE 是删除，不该在这里有反应）。"
                 "光标在时按 MENU、SET、PLAY、ISO：光标收起，这个键照 INFO 页平时那样起作用（用户 2026-12-27：“改成直接生效”；改的是上游 pn_ka 里“不是 INFO 就吞掉”那一个跳转，0xcae1e 两个字节）。"
                 "INFO 页上按 MENU、SET、PLAY（光标在不在都一样）和黑屏时按一样直接生效（用户 2026-12-27：“改成进菜单”“SET 和 PLAY 也改成直接生效”；徕卡原来 MENU 只关 INFO 页、SET 和 PLAY 不做事）。"
                 "新例程 ikey 接 INFO 页上不归光标管的键：MENU 回答 -12（没有按键处理的页面给的就是这个数），徕卡主界面自己的 MENU 入口见到小于 -1 的回答就走它“打开菜单”的例程（0x48af4），那里本来就有 INFO 页的一支（模式 6：收起 INFO 部件、显示菜单），主界面一个字节没改；"
                 "SET、PLAY 回答 -0x7f00，徕卡主界面查按键表之前那一条指令（0x498de）改成跳到新例程 rmenu：回答是 -0x7f00 就先调主界面自己的“回到主状态”（0x4829c，收起页面、状态字回到黑屏时的），再照旧查表；其余键照旧交给徕卡的 0x4f028。别的键、别的页面不会给 -0x7f00。"
                 "⑥ 2026-12-27 修上游 v1.4 自带的一处毛病：它把一段说明文字写在徕卡“按键重复”的默认处理（0x57714）上，又把自己的一段代码写在 USB 存储的一个“返回 0”小例程（0x9bbdc）上，"
                 "而表里还有 26 + 1 处指着它们（上游的例程清单把这两个例程记在入口后两个字节的 LINK 上，所以看上去没人用）。模拟器里在黑屏或 INFO 页上按住方向键约一秒就停在 0x5771c 的非法指令上，此后不再响应，要关机再开；"
                 "徕卡 1.216 和 XLAB 20（Pro Max v1.3）同样按不会。XLAB 22 把这 27 个表项改指到内容相同、没被动过的例程（0x57704、0xd747c），上游写的东西原样留着。"
                 "按键重复那一处在模拟器里按过（黑屏、INFO 页、光标在、菜单里各按住 1.6 秒后相机仍响应）；USB 那一处只是照代码读出来的，没有在模拟器里走到。"
                 "C 档、自拍档的代码原样留着，没有入口；上游用户如果在 v1.4 里开过 C 档，换到 XLAB 22 后没有菜单可以关它（推断，未验证）。"
                 + NO_CAMERA),
        "patches": patches,
    }]
    for name, e in eds.items():                    # the editions: a whole set each, in the stead of XLAB 22's
        info["bf547_patch_sets"].append({
            "name": e["set"], "alternative_to": V22, "edition": name, "requires": [], "evidence": EV_ED,
            "note": (f"scripts/m9_promax_l10n.py 按版本线 {name}（l10n/v22_editions.json，scripts/m9_v20_edition.py）在 Pro Max v1.4 上做出，整套登记："
                     f"与「{V22}」是同一套脚本、同样的功能（菜单分页、INFO 页和它的光标、关于页、按键），不同的只有胶片页的四款名字、标志、说明"
                     f"（取自 XLAB 20 的 {e['layout']} 版）、缩略图的色彩矩阵、胶片风格那一行说明里的版本标记（{e['relabel'][1]}）和关于页上的版本标注（{e['about']}）。"
                     "门禁在这一族里只认每一处都对得上的那一套。"),
            "patches": e["patches"],
        })
    fsha, lsha = g.sha256(font1), g.sha256(luts)
    pol["font_variants"] = [x for x in pol.get("font_variants", []) if x.get("base") != ID] + [{
        "path": "GUI/FONT1", "base": ID, "sha256": fsha, "name": FONT22, "with_set": V22, "evidence": ev,
        "note": ("scripts/m9_v20_font.py 在换回 v1.3 英文数字字形的 FONT1（scripts/m9_v22_font.py）上做出，规则与 XLAB 20 的字库相同："
                 "新码位是胶片标志的文字，另有九种语言的说明文字；已有字形一个字节不变（check_font 比的是换回去的那一份）。"
                 "2026-12-27 夜起，四款彩色风格的第二行说明取自 l10n/v22_desc_looks.json（按 film_looks/lab.json 的色彩重写；"
                 "用户经主对话：“按新色彩改写”“按这稿定”），字库因此换了一份，主程序和色彩数据没有变。"),
    }]
    pol["luts_variants"] = [x for x in pol.get("luts_variants", []) if x.get("base") != ID] + [{
        "path": "LUTS/PROCESS/LUTS", "base": ID, "sha256": lsha, "with_set": V22, "name": LUTS22, "evidence": ev,
        "note": ("scripts/m9_v20_looks.py 按版本线 mix22（film_looks/lab.json，XLAB 21 混合款的四款）写进 v1.4 的色彩数据文件："
                 "四款的位置与 v1.3 相同，位置之外一个字节不变（v1.4 自己改的 8 张曲线、末尾多出的 1027 字节都原样）。"),
    }]
    for name, e in eds.items():
        pol["font_variants"].append({
            "path": "GUI/FONT1", "base": ID, "sha256": e["font1"], "name": f"{e['line']} {e['title']}的 FONT1：这一版的胶片标志字形和说明文字（英文数字是 v1.3 的字形）",
            "with_set": e["set"], "evidence": EV_ED,
            "note": (f"scripts/m9_v20_font.py 按版本线 {name} 在换回 v1.3 英文数字字形的 FONT1 上做出，规则与 XLAB 22 混合款的字库相同（check_font）。"
                     + ("四款彩色风格的第二行说明取自 l10n/v22_desc_looks.json（按新色彩重写）。" if e.get("second_lines") else "说明文字与 XLAB 20 的这一版相同。"))})
        pol["luts_variants"].append({
            "path": "LUTS/PROCESS/LUTS", "base": ID, "sha256": e["luts"], "with_set": e["set"],
            "name": f"{e['line']} {e['title']}的色彩数据：" + "、".join(l["label"] for l in e["looks"]), "evidence": EV_ED,
            "note": (f"scripts/m9_v20_looks.py 按版本线 {name}（film_looks/{e['data']}）写进 v1.4 的色彩数据文件：四款的位置与 v1.3 相同，"
                     "位置之外一个字节不变（check_luts）。")})
    assert len({x["sha256"] for x in pol["font_variants"] if x.get("base") == ID}) == 1 + len(eds), "two editions with the same font"
    assert len({x["sha256"] for x in pol["luts_variants"] if x.get("base") == ID}) == 1 + len(eds), "two editions with the same colour data"
    info["bf547_patch_sets"] += keep["sets"]
    pol["font_variants"] += keep["font"]
    pol["luts_variants"] += keep["luts"]
    pol["bases"] = [b for b in pol["bases"] if b["id"] != ID] + [info]
    write(pol)
    print(V22, len(patches), "patches,", sum(len(p["new"]) // 2 for p in patches), "bytes; FONT1", fsha[:12], "LUTS", lsha[:12])
    for name, e in eds.items():
        print(" ", name, len(e["patches"]), "patches,", sum(len(p["new"]) // 2 for p in e["patches"]), "bytes; FONT1", e["font1"][:12], "LUTS", e["luts"][:12])
    return 0


def cmd_v230() -> int:
    """the five packages of XLAB 2.3.0: a whole set each in the stead of XLAB 22's, with the font and the colour data each needs"""
    import m9_v20_edition as ed
    pol = json.load(open(g.POLICY_PATH, encoding="utf-8"))
    info = next((b for b in pol["bases"] if b["id"] == ID), None)
    assert info and info["bf547_patch_sets"] and info["bf547_patch_sets"][0]["name"] == V22, "run `m9_register_v14.py xlab22` first"
    eds = edition_builds(ed.editions23())
    earlier = lambda rows: [x for x in rows if x.get("release") != REL230]
    old = {x["name"]: x["patches"] for x in earlier(info["bf547_patch_sets"])}
    info["bf547_patch_sets"] = earlier(info["bf547_patch_sets"])
    for k in ("font_variants", "luts_variants"):
        pol[k] = earlier(pol[k])
    pinned = {k: {x["sha256"] for x in pol[k] if x.get("base") == ID} for k in ("font_variants", "luts_variants")}
    for name, e in eds.items():
        assert e["patches"] not in old.values(), name
        info["bf547_patch_sets"].append({
            "name": e["set"], "alternative_to": V22, "edition": name, "release": REL230, "requires": [], "evidence": EV230,
            "note": (f"scripts/m9_promax_l10n.py 按 l10n/{e['text']}（版本线 {name}，l10n/v23_editions.json）在 Pro Max v1.4 上做出，整套登记。"
                     "用户 2026-12-28 看过模拟器里的试验包后定：“采用，做成 2.3.0”。与 2.2.0 的同一款是同一套脚本、同样的功能和色彩，不同的只有菜单："
                     "页序改成胶片模拟、色彩、画质、曝光、拍摄、相机、系统维护、存储显示（m9_menu_tabs.PAGES23；最后一页原叫“显示存储”，格式化 SD 卡、文件夹、USB 提到前三行），"
                     "“曝光矫正”挪到“动态范围优化”下面，页图标跟着页走，胶片页“黑白”一行改叫“单色”；另有“固件”一行的文字、关于页数字 2.3"
                     + (f"和胶片风格说明里的版本标记（{e['relabel'][1]}）" if e.get("relabel") else "") + "。门禁在这一族里只认每一处都对得上的那一套。"),
            "patches": e["patches"],
        })
        for k, path, leaf, what in (("font_variants", "GUI/FONT1", "font1", "FONT1"), ("luts_variants", "LUTS/PROCESS/LUTS", "luts", "色彩数据")):
            same = e[leaf] in pinned[k]                # 2.2.0's file of the same edition, registered with this set as well
            assert same or k == "font_variants", f"{name}: the colour data is not 2.2.0's"
            pol[k].append({"path": path, "base": ID, "sha256": e[leaf], "with_set": e["set"], "release": REL230,
                           "name": f"{e['line']} {e['title']}的{what}", "evidence": EV230,
                           "note": "与 2.2.0 的同一款是同一个文件，逐字节相同。" if same else "只有胶片风格说明里的版本标记和 2.2.0 的同一款不同（规则相同：m9_v20_font.check_font）。"})
        print(" ", name, len(e["patches"]), "patches,", sum(len(p["new"]) // 2 for p in e["patches"]), "bytes; FONT1", e["font1"][:12],
              "(as 2.2.0)" if e["font1"] in pinned["font_variants"] else "", "LUTS", e["luts"][:12], "(as 2.2.0)")
    pol["updated"] = "2026-12-28"
    Path(g.POLICY_PATH).write_text(json.dumps(pol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    sys.exit(cmd_base() if cmd == "base" else cmd_xlab22() if cmd == "xlab22" else cmd_v230() if cmd == "v230" else cmd_built() if cmd == "built" else (print(__doc__) or 2))
