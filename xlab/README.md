# xlab/：XLAB Version 的全部改动

这个目录是 XLAB 在 [LiJianle/leica-m9](https://github.com/LiJianle/leica-m9)（Pro Max，基于徕卡官方 1.216）之上做的全部东西：出包脚本、界面文字数据、刷前门禁、测试和模拟器验证记录。仓库其余部分是上游原样（已并到 v1.4 第 141 步 `647619d`），只有 `emu/m9hle.c` 多了十几行（见[模拟器的改动](#模拟器的改动)）。功能介绍和截图在[首页 README](../README.md)。

> [!WARNING]
> 非官方固件，和徕卡公司没有关系，刷机风险自负。XLAB 版和 Pro Max 一样改了主控程序（BF547）：改坏到开不了机时，SD 卡刷回原厂的入口也会失效。

## 版本记录

| 版本 | 日期 | 基础 | 相对上一版 | 实机（机主在一台 M9 上的报告） |
|---|---|---|---|---|
| 胶片风格 v1 | 2026-12-12 | Pro Max v1.0 | 只改色彩表：三套 JPG 胶片风格 | 已刷，正常 |
| v2 | 2026-12-12 | v1.0 | 胶片名写进反差菜单，八种语言词库 | 作废：模拟器里发现六种语言的白平衡偏移面板显示出错 |
| v7 | 2026-12-12 | v1.0 | 修掉 v2 的问题；INFO 页标题跟随语言；菜单显示版本名 | 已刷，正常 |
| v8 | 2026-12-13 | v1.0 | INFO 页左下卡片由 SD 卡改成 ISO | 已刷，正常 |
| v9 – 11 | 2026-12-13 | v1.0 | INFO 页格子版式 → 四行点阵版式 → 自动 ISO 显示点阵 `Auto` | 没单独刷 |
| **XLAB 12**（tag `xlab-12`） | 2026-12-14 | v1.0 | 手动曝光时的曝光指示 ▶ ● ◀ | 已刷，功能正常 |
| **XLAB 13**（tag `xlab-13`） | 2026-12-14 | v1.0 | 主菜单排成五组（只调换先后） | 没刷，被 14 取代 |
| **XLAB 14**（tag `xlab-14`，有 Release） | 2026-12-14 | v1.2 | 上游 v1.2 的图像处理全收；取消 XLAB 的胶片风格；关掉上游的 INFO 页自定义 | 已刷，功能正常 |
| **XLAB 15** | 2026-12-20 | v1.3 | 上游 v1.3 的动态范围优化、胶片模拟、画质设置全收；沿用 XLAB 的点阵 INFO 页 | 已刷，功能正常（没有逐项报告） |
| **XLAB 16**（tag `xlab-16`） | 2026-12-20 | v1.3 | MENU 分成八个分类页（顶栏页名 + 页标，左右键换页）；固件一行打开 XLAB FILM 关于页 | 没有实机报告；模拟器里全部通过 |
| **XLAB 17**（tag `xlab-17`，有 Release） | 2026-12-20 | v1.3 | 页名四个字加图标；关于页新版式（字标、Leica M9、点阵版本号）；白平衡列表改成日光、3100 K、色温设定在前；INFO 页用图标显示白平衡、胶片风格、颗粒 | 已刷，功能正常（没有逐项报告） |
| XLAB 18 | 2026-12-20 | v1.3 | 白平衡列表改成日光、白炽灯、色温设定在前，去掉“3100 K”（十项都是原厂的项，只调换先后） | 没刷，被 19 取代；模拟器里全部通过 |
| **XLAB 19**（tag `xlab-19`，有 Release） | 2026-12-21 | v1.3 | XLAB 18 的白平衡列表；关于页加二维码，扫出来是 `https://xlabfilm.com/support/leica-m9` | 已刷，刷机成功（2026-12-22，没有逐项报告） |
| **XLAB 20**（tag `xlab-20`，有 Release；支持页上叫“手气不错”） | 2026-12-23 | v1.3 | 胶片模拟页四行（胶片风格、黑白、颗粒效果、日期水印），每项有标志和两行说明；胶片风格六项：关闭、5207、5219、800T、Pro 400H、X-TRA 400；四款的色彩数据按胶片数据表推出 | 这个包写过 SD 卡（2026-12-24），本身没有刷机报告。换款之前的一份（5203、5207、5213、5219、800T）刷进过相机：能开机、进菜单（2026-12-24，没有逐项报告） |
| **XLAB 20 Kodok 版**（tag `xlab-20k`，有 Release） | 2026-12-24 | v1.3 | XLAB 20 的界面；胶片风格换成 Portra 160、Portra 400、Ektar 100、Gold 200、800T；固件一行 `XLAB20K`，关于页 Kodok Edition | 没有实机报告；门禁和模拟器通过 |
| **XLAB 20 Fujifolm 版**（tag `xlab-20f`，有 Release） | 2026-12-24 | v1.3 | 同上；C200、Pro 400H、X-TRA 400、Velvia 100、800T；`XLAB20F`，Fujifolm Edition | 没有实机报告；门禁和模拟器通过 |
| **XLAB 20 黑白版**（tag `xlab-20m`，有 Release） | 2026-12-24 | v1.3 | 同上；Tri-X 200、400、1600、3200（减感一档、正常、增感两档、三档）、800T；`XLAB20M`，Mono Edition | 没有实机报告；门禁和模拟器通过 |
| **XLAB 20 褐色版**（tag `xlab-20s`，有 Release） | 2026-12-24 | v1.3 | 同上；黑白版的四款加褐色调（Sepia 200、400、1600、3200）、800T；`XLAB20S`，Sepia Edition | 没有实机报告；门禁和模拟器通过 |
| **XLAB 2.2.0**（开发时叫 XLAB 22；tag `xlab-v2.2.0`，有 Release） | 2026-12-28 | v1.4 | 基础换成上游 v1.4；INFO 页第三行分成镜头、白平衡、曝光补偿三格，▲▼ 出光标直接改五项设置；INFO 页上 MENU、SET、PLAY 直接生效；四款胶片风格的色彩重新调过；修掉按住方向键后相机不再响应；新编号，固件一行 `v2.2.0`，关于页 2.2 | 已刷，“刷过了，正常”（2026-12-28，没有逐项报告） |
| **XLAB 2.2.0 Kodok 版**（tag `xlab-v2.2.0-kodok`，有 Release） | 2026-12-28 | v1.4 | 2.2.0 的界面；Portra 160、Portra 400、Ektar 100、Gold 200、800T；`v2.2.0K`，Kodok Edition | 没有实机报告；门禁和模拟器通过 |
| **XLAB 2.2.0 Fujifolm 版**（tag `xlab-v2.2.0-fujifolm`，有 Release） | 2026-12-28 | v1.4 | 同上；C200、Pro 400H、X-TRA 400、Velvia 100、800T；`v2.2.0F`，Fujifolm Edition | 没有实机报告；门禁和模拟器通过 |
| **XLAB 2.2.0 黑白版**（tag `xlab-v2.2.0-mono`，有 Release） | 2026-12-28 | v1.4 | 同上；Tri-X 200、400、1600、3200、800T；`v2.2.0M`，Mono Edition | 没有实机报告；门禁和模拟器通过 |
| **XLAB 2.2.0 褐色版**（tag `xlab-v2.2.0-sepia`，有 Release） | 2026-12-28 | v1.4 | 同上；黑白版的四款加褐色调、800T；`v2.2.0S`，Sepia Edition | 没有实机报告；门禁和模拟器通过 |
| **XLAB 2.3.0**（tag `xlab-v2.3.0`，有 Release） | 2026-12-28 | v1.4 | 只改菜单：八页换成新顺序（胶片模拟在前，存储显示在后），“显示存储”改叫“存储显示”、第一行是格式化 SD 卡，“曝光矫正”挪到“动态范围优化”下面，胶片页“黑白”一行改叫“单色”；固件一行 `v2.3.0`，关于页 2.3 | 已刷，“刷过了，正常”（2026-12-28，没有逐项报告） |
| **XLAB 2.3.0 Kodok 版**（tag `xlab-v2.3.0-kodok`，有 Release） | 2026-12-28 | v1.4 | 2.3.0 的菜单；四款胶片风格和 2.2.0 的同一版相同；`v2.3.0K` | 没有实机报告；门禁和模拟器通过 |
| **XLAB 2.3.0 Fujifolm 版**（tag `xlab-v2.3.0-fujifolm`，有 Release） | 2026-12-28 | v1.4 | 同上；`v2.3.0F` | 没有实机报告；门禁和模拟器通过 |
| **XLAB 2.3.0 黑白版**（tag `xlab-v2.3.0-mono`，有 Release） | 2026-12-28 | v1.4 | 同上；`v2.3.0M` | 没有实机报告；门禁和模拟器通过 |
| **XLAB 2.3.0 褐色版**（tag `xlab-v2.3.0-sepia`，有 Release） | 2026-12-28 | v1.4 | 同上；`v2.3.0S` | 没有实机报告；门禁和模拟器通过 |

XLAB 21（胶片色彩重调，基础仍是 v1.3）没有发布，它的色彩数据并进了 2.2.0。

**编号**：从 XLAB 22 起对外用“主版本.次版本.修订号”，XLAB 22 就是 2.2.0。以前的标签和 Release 不改名，对照：12 → 1.2.0，13 → 1.3.0，14 → 1.4.0，16 → 1.6.0，17 → 1.7.0，19 → 1.9.0，20 → 2.0.0。源文件名里的 `22` 不改。

SHA-256（按[自己生成](#自己生成)的步骤，结果应当逐字节相同）：

| 版本 | SHA-256 |
|---|---|
| XLAB 2.3.0（混合款） | `abb51441965a562792525d19d88b8507d03d340070d2f10155829eed855e3e24` |
| XLAB 2.3.0 Kodok 版 | `5478d34c271a33b567e4ce49408288ea4bfa95ce25412692a1f3b4c7ab3d6d00` |
| XLAB 2.3.0 Fujifolm 版 | `9a4e9bc70eb8785d73c773685f6bd096726bd5d27b89eea022d2beaa419beedd` |
| XLAB 2.3.0 黑白版 | `e76d54d3b199bb13329c7bb933df0c67826903f3e9710ca0b4f580f56271465f` |
| XLAB 2.3.0 褐色版 | `ad86acf154e37c2a765c7fac91c7ac68272aca4a9997a6008737d835467a054e` |
| XLAB 2.2.0（混合款） | `f9d2328dae3a33a3fc350088afc961154b6a2fbbed952ea0592096d8265f6a4e` |
| XLAB 2.2.0 Kodok 版 | `1d93a0085bfadeb130ad2b5861954acf9a3f65aa41ed13fbfce60ed1e370fe63` |
| XLAB 2.2.0 Fujifolm 版 | `80d873fb502a0f01010da979890989a4f93012bb43306231506f444c8df8486e` |
| XLAB 2.2.0 黑白版 | `8ee1ec925e449085e508c5059634a6b27c1df307f6c2cf7830255b3f74713cfe` |
| XLAB 2.2.0 褐色版 | `be90c44146f766e3e3f7bfbc4ab674007a0c7955f0a5b5e49e0ec08bb85a0a99` |
| XLAB 20 Kodok 版 | `2a254880734a86b1b5f13901271e60414c0c292551bf844ffcd0802cc2a1c3b4` |
| XLAB 20 Fujifolm 版 | `c002015f28bca1eecdb4cd0e1f0b59b8d07beceea704724741557b134966b885` |
| XLAB 20 黑白版 | `ec5ea615ddafaf0a4a186079cd64c1c27b933b8f918858168433323ac095f75b` |
| XLAB 20 褐色版 | `a9610d3d4633be32d585bdc7949ede2f21280a7eb35918a651e92cdfcab5f5e6` |
| XLAB 20（混合款，“手气不错”） | `9f9c5329255e4b1950de67857000db9f5cc1b86cb98104d7de67223d6dcf3f92` |
| XLAB 19 | `d7200f1bf089a05f2187a6c33b4d9ac80ced6d59c6358485c7b9e03aced8c4fd` |
| XLAB 18 | `2e53ea0ce661b9101249adeafb6c66e31733b27ea87c164c7e487337dfe074a7` |
| XLAB 17 | `0c19c56d5da203c3582dd82c940cd2f6ba370bfcab77f698e5e8e8c0323f9306` |
| XLAB 16 | `f197316e906b22075cba5c626bb32b6b0a388124555fff5c61903b4392436220` |
| XLAB 15 | `e3d98652865f8c4976c5a7cceeae0b7ce4517a5fbb5315ebffc1f1aa59b3d272` |
| XLAB 14 | `d449c3803137930d4647a7800dd537210fcc5c5c407260538d9b8298c49e012a` |
| XLAB 13 | `2370315e8a6436352fcc6c39cfeb9f21d50b7ebcd0bd8f10b439148b13135bfe` |
| XLAB 12 | `32af32e5c1e75c6ef75a9876466829d0ab90cacde430a898cc051261ababe9b4` |

每一版改了什么、为什么这样改，在 [l10n/README.md](l10n/README.md)；模拟器里逐项检查的结果和截图在 [emu_lab/README.md](emu_lab/README.md)。

## 还没确认的事

- XLAB 2.3.0 混合款实机只有“刷过了，正常”一句报告，新的页序和格式化弹窗没有逐项说；四个胶片版本没有刷进过相机。改过的两个名字（“单色”“存储显示”）的译名没有请母语者看过。下面写 2.2.0 的几条对 2.3.0 同样成立：两版只有菜单不同。
- XLAB 2.2.0 混合款实机只有“刷过了，正常”一句报告。INFO 页的光标和按住方向键、有照片时的 PLAY、曝光矫正、降噪、反差和锐度、镜头 EXIF、检测坏点、五款胶片风格的出片，都没有逐项的报告。四个胶片版本没有刷进过相机。
- 上游第 113–141 步没有逐项的真机记录，上游自己标着“未上机”；曝光矫正、快调、降噪、800T 暗场景红晕的最终样子都在这一段里。查到的证据逐条列在 [notes/promax_v1.4/PLAN.md](notes/promax_v1.4/PLAN.md)。
- 上游第 142 步（快速切换“个人设定”时死机的修正）没有收进 2.2.0：INFO 页的光标只有五项，不含个人设定，DELETE 面板没有入口，碰不到上游说的触发方式；徕卡原来的消息函数在信箱满时丢消息的弱点还在。第 143 步修的两处（按住方向键、USB 读卡模式的一个小函数）2.2.0 里已经用自己的办法改掉，五个包逐个核对过；USB 那一处只有静态证据。
- XLAB 2.2.0 简体中文以外八种语言的胶片说明没有请母语者看过；用着“速写”个人设定时 INFO 页的光标仍能改设置；正用着手动白平衡时白平衡一格显示什么没有试。
- XLAB 20 的四个胶片版本（Kodok 版、Fujifolm 版、黑白版、褐色版）没有实机报告：没有经写卡工具写过卡，也没有刷机的记录。模拟器里看过的是界面（胶片页的选项、标志、说明，INFO 页，固件一行和关于页，关机再开设置保留）；模拟器不跑拍照，四个版本的 16 款胶片风格拍出来是什么样，没有在相机上对过。
- 胶片风格的数据是在电脑上按数据表换算的，和真实胶片冲扫出来的照片没有对比过。Fujifolm 版的 Velvia 100 是反转片，推导方法对它不太合适，数据存疑；黑白版的矩阵偏重相机的蓝色通道，高感光度下噪点可能更明显（推断）。
- 胶片模拟页的新代码放在原厂没有任何引用的例程里，这一点只有静态证据（逐字节扫描没有调用、跳转、指针指进去）；模拟器不跑拍照和 JPG 流程。
- XLAB 19 实机只有“刷机成功”一句报告；固件一行的版本号、白平衡列表的新顺序没有逐项对过。手机对着相机的真实屏幕能不能扫出二维码，没有单独的报告（模拟器的截图九种语言都读得出网址）。
- XLAB 17 实机只有“显示 XLAB 17、功能正常”一句报告；分类页、九种语言、白平衡列表、INFO 页的图标没有逐项对过。XLAB 16 没有实机报告。
- “手动”白平衡要对着白色表面拍一张，模拟器没有传感器，这条流程在模拟器里走不了，实机上没有单独的报告；“3100 K”实拍出来的色温也没有对过。
- XLAB 15 实机只有“显示 XLAB 15、功能正常”一句报告；动态范围优化、胶片模拟的画面没有实拍对比。
- 曝光指示和取景器箭头在五种状态下是否完全一致，没有逐项对过（取景器是渐变的，INFO 页是分档的）。
- 只在 Leica M9 上用过。M9-P、M-E、M9 Monochrom 没有测试。

## 目录

| 路径 | 内容 |
|---|---|
| `scripts/m9_promax_l10n.py` | 出包入口：把词库和主控程序补丁叠到 Pro Max 基础包上，过门禁才写出文件 |
| `l10n/promax19_l10n.json`、`promax18_l10n.json`、`promax17_l10n.json`、`promax16_l10n.json`、`promax13_l10n.json`、`promax12_l10n.json`、`promax_l10n.json` | XLAB 19、18、17、16、15、14、13 及以前的界面文字和补丁开关 |
| `scripts/m9_v17.py`、`m9_icons.py`、`l10n/xlab_icons.txt` | XLAB 17：页图标、新关于页、白平衡列表和“3100 K”、INFO 页的白平衡 / 胶片 / 颗粒图标；九个 16×16 图标的位图。XLAB 18 的白平衡列表（`WB_ORDER18`）和 XLAB 19 的二维码（`apply(..., qr=网址)`）也在 `m9_v17.py` 里 |
| `scripts/m9_qr.py`、`m9_qr_read.swift` | XLAB 19：生成关于页的二维码（29×29 格，纠错级别 M）；用 macOS Vision 从截图把它读回来核对 |
| `scripts/m9_github_release.py` | 建 GitHub Release、附上升级文件并下载回来核对 SHA-256 |
| `scripts/m9_emu_demo.py`、`m9_demo_video.py`、`m9_web_*.py` | 支持页（xlabfilm.com/support/leica-m9）用的演示录像、对比图和截图墙，都录自模拟器 |
| `scripts/m9_menu_tabs.py` | 分类菜单（XLAB 16）：菜单表按页重排，建列表时只留当前页的行，新的按键和标题栏代码 |
| `scripts/m9_about.py`、`m9_wordmark.py`、`l10n/xlab_film_wordmark.txt` | XLAB 16 的关于页和字标位图（XLAB 17 沿用字标，版式换了） |
| `scripts/m9_info_i18n.py`、`m9_info_iso.py`、`m9_info_dots.py`、`m9_info_meter.py` | INFO 页的四组补丁：标题跟随语言、ISO、点阵版式、曝光指示 |
| `scripts/m9_base12.py`、`m9_register_v13.py` | 上游 v1.2 / v1.3 上的地址和前提核对；把 v1.3 基础包和各组补丁登记进安全策略 |
| `scripts/m9_menu_order.py` | 主菜单五组（XLAB 13 – 15） |
| `scripts/m9_gate.py`、`safety/` | 刷前门禁和安全策略，见 [safety/README.md](safety/README.md) |
| `scripts/m9_card_prep.py` | 写 SD 卡的唯一入口：当场重跑门禁，写完回读校验 |
| `scripts/m9_emu_*.py`、`emu_lab/` | 驱动上游模拟器做升级、走菜单、截图；验证记录和截图 |
| `scripts/m9_film_looks.py`、`film_looks/looks.json` | XLAB 13 及以前的胶片风格（XLAB 14 起不用）；其中的胶片处理链 XLAB 20 仍在用 |
| `scripts/m9_v20.py`、`m9_v20_font.py`、`m9_v20_pieces.py`、`m9_v20_looks.py`、`m9_rooms.py` | XLAB 20：胶片模拟页（四行、说明区、标志）、放说明文字和标志字形的字库、把四款胶片风格写进色彩数据文件及其门禁规则、找没有入口的旧例程 |
| `scripts/m9_v20_edition.py`、`l10n/v20_editions.json`、`l10n/promax20_<版本>_l10n.json`、`v20_desc_<版本>.json`、`v20_pieces_<版本>.json` | XLAB 20 的四个胶片版本（kodak、fuji、mono、sepia）：每个版本的四款、名字、标志、说明文字 |
| `scripts/m9_vision3.py`、`m9_fuji.py`、`m9_kodak.py`、`m9_bw.py`、`film_looks/*.json` | 胶片风格的数据和推导：Vision3、富士、柯达（由 spektrafilm 的数据推出，CC BY-SA 4.0）和黑白 Tri-X（按厂商数据表）。许可见 [film_looks/LICENSE.md](film_looks/LICENSE.md) |
| `scripts/m9_vision3_samples.py` | 把一张相机标准 JPG 在电脑上过一遍某款风格，出样片（不是相机拍的） |
| `scripts/m9_v22_cells.py`、`m9_v22_font.py`、`m9_register_v14.py`、`m9_emu_v22.py` | XLAB 2.2.0：INFO 页的三格、光标和按键；v1.3 的英文数字字形；把 v1.4 基础包和五套补丁登记进安全策略；在模拟器里走一遍 |
| `l10n/promax22_l10n.json`、`promax22_<版本>_l10n.json`、`v22_editions.json`、`v22_desc_looks.json` | XLAB 2.2.0 和四个胶片版本的文字、版本标注、十款彩色胶片的第二行说明 |
| `l10n/promax23_l10n.json`、`promax23_<版本>_l10n.json`、`v23_editions.json` | XLAB 2.3.0 和四个胶片版本的文字和版本标注；页的内容在 `scripts/m9_menu_tabs.py` 的 `PAGES23`，登记用 `m9_register_v14.py v230` |
| `notes/promax_v1.4/` | 换到上游 v1.4 的方案、第 88–141 步的摘要、只读的比对脚本 |
| `scripts/m9_pick.py`、`l10n/v21_catalog.json` | 自选四款胶片风格出一份固件的工具（没有发布过用它出的包） |
| `scripts/m9_emu_v20.py` | 在模拟器里走 XLAB 20 的胶片页、黑白、INFO 页和关机再开 |
| `tests/` | 门禁和补丁的自动测试 |

主控程序的补丁都用上游的小汇编器 `tools/bfasm.py` 生成，每条指令再用反汇编器核对。

## 自己生成

需要 Python 3.9 以上和 Pillow。以下命令都在 `xlab/` 目录里运行。

1. 从徕卡官网下载 1.216，放到 `firmware/m9-1_216.upd`，再复制一份到 `sd_ready/B_stock_rollback/M9-1_216.UPD`（回退卡用，门禁会核对它和官方包逐字节相同）。
2. 取出密钥：`python3 scripts/m9_unpack.py firmware/m9-1_216.upd extracted`
3. XLAB 2.2.0 和 2.3.0 用上游 v1.4 第 141 步的 `M9-2_014.UPD`，放到 `bases/promax_v1.4/M9-2_014.UPD`（SHA-256 `66831ecb…e79e`）。上游 2026-12-28 把 Release v1.4 里的同名文件换成了第 143 步的（`e6c8c9cb…0182`），门禁不认；第 141 步的要按 `mods/m9-plus/mod-menu141.json` 在本机生成，结果和上面的 SHA-256 是否逐字节相同没有试过。它的英文数字字形取自 v1.3，所以下面的 v1.3 也要有。XLAB 15 – 20 用 Pro Max v1.3：按上游 [docs/DEVELOPMENT.md](../docs/DEVELOPMENT.md)（`tools/mkdata.py`，再 `tools/m9fw.py build mods/m9-plus/mod-menu87.json`）在本机生成，或用上游 Release v1.3 的 `M9-2_013.UPD`，放到 `bases/promax_v1.3/M9-2_013.UPD`（SHA-256 `b29b215a…17f3`）。XLAB 14 用 v1.2（mod-menu41，`bases/promax_v1.2/M9-2_012.UPD`，`f6e95ca9…1807`），XLAB 13 及以前用 v1.0（`7587a37`，mod-menu29，`bases/promax_v1.0/M9-1_216.UPD`，`56db9704…5895`）。
4. 出包和测试：

```bash
python3 scripts/m9_promax_l10n.py build output/m9_v1216_promax14_xlab_v2.3.0.upd l10n/promax23_l10n.json
python3 scripts/m9_promax_l10n.py build output/m9_v1216_promax14_xlab_v22.upd l10n/promax22_l10n.json
python3 scripts/m9_promax_l10n.py build output/m9_v1216_promax13_xlab_v19.upd l10n/promax19_l10n.json
python3 -m unittest discover -s tests
```

门禁通过才会写出文件。XLAB 2.3.0 的四个胶片版本把数据文件换成 `l10n/promax23_kodak_l10n.json`、`_fuji`、`_mono`、`_sepia`；XLAB 2.2.0 的换成 `l10n/promax22_kodak_l10n.json`、`_fuji`、`_mono`、`_sepia`。XLAB 20 的四个胶片版本：`python3 scripts/m9_promax_l10n.py build output/m9_v1216_promax13_xlab_v20_kodak.upd l10n/promax20_kodak_l10n.json`（`kodak` 换成 `fuji`、`mono`、`sepia`；XLAB 20 本身用 `l10n/promax20_l10n.json`），结果应当和上表的 SHA-256 相同。胶片数据已经在 `film_looks/*.json` 里，出包不需要 spektrafilm；要重新推导才需要把它的数据放到 `third_party/spektrafilm`。XLAB 16 把数据文件换成 `l10n/promax16_l10n.json`，XLAB 15 换成 `l10n/promax13_l10n.json`，XLAB 14 换成 `l10n/promax12_l10n.json`。测试要四个基础包都在；另有 5 项用更早期试验的升级包，仓库里没有，会报找不到文件。XLAB 13 及以前的胶片风格还要把 [spektrafilm](https://github.com/andreavolpato/spektrafilm) 克隆到 `third_party/spektrafilm`。

写卡（卡要 FAT32、根目录没有别的升级文件）：

```bash
python3 scripts/m9_card_prep.py upd output/m9_v1216_promax13_xlab_v19.upd --volume /Volumes/卡名
```

## 刷前门禁

门禁把每个候选包和登记过的基础包逐段比较，只接受安全策略（`safety/m9_safety_policy.json`）里写明的差异：

- 词库：新增的键必须是程序里已有的英文词条，文字宽度不能超出控件，用到的字在字库里要有。
- 主控程序：只接受整套登记的补丁，每一处的地址、原字节、新字节都要对上；多一个字节、少一处、两套混用、缺了前提的那一套都拒绝。
- 图像 DSP、FPGA、机身控制器、引导程序、出厂标定：一律拒绝。
- 回退包必须就绪，并且和官方原包逐字节相同。

门禁只能证明“改动在登记的范围内”，不能证明功能正确；功能靠模拟器和实机检查。

## 模拟器的改动

上游模拟器里的顶盖控制器是模拟的，对“读机身状态”（命令 33）原来一律回答 0，没法试曝光指示。`emu/m9hle.c` 加了十几行：环境变量 `M9_MCU_INFO` 指向一个文本文件时，回答取自该文件，运行中可以改“测到的亮度”；不设这个变量时和上游完全一样。用法见 [emu_lab/README.md](emu_lab/README.md)，补丁另存一份在 `emu_lab/m9hle_mcu_info.patch`。

## 许可

- 本目录的代码和文档采用和上游相同的 MIT 许可。
- `film_looks/vision3.json`、`fuji.json`、`kodak.json`（XLAB 20 各版本的胶片风格）和 `lab.json`（XLAB 2.2.0 的）由 spektrafilm 的胶片数据推导，按 CC BY-SA 4.0 署名并以相同许可提供；`bw.json` 直接取自厂商数据表。详见 [film_looks/LICENSE.md](film_looks/LICENSE.md)。
- `film_looks/looks.json` 由 spektrafilm 的胶片数据（CC BY-SA 4.0，Andrea Volpato；原始测量来自柯达、富士的技术数据表）推算而来，是改编内容，同样按 CC BY-SA 4.0 提供，见 [film_looks/README.md](film_looks/README.md) 和 `film_reference/SPEKTRAFILM_LICENSE.txt`。
- 徕卡固件的版权归 Leica Camera AG 所有，仓库里不放原厂文件和由它生成的升级文件。
