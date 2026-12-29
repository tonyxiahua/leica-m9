# Leica M9 · XLAB Version

**XLAB FILM** 的 Leica M9 固件（xlabfilm.com）。建在 [LiJianle/leica-m9](https://github.com/LiJianle/leica-m9)（Leica M9 Pro Max）之上：画质功能全部沿用上游；XLAB 重做的是**操作界面**，以及每一版上机之前的**验证**。最新一版是 **2.3.0**：一份混合款，加四个**胶片版本**。

> [!WARNING]
> 非官方固件，和徕卡公司没有关系，刷机风险自负。它和 Pro Max 一样改了主控程序，改坏到开不了机时，SD 卡刷回原厂的入口也可能失效。

## XLAB 独有的

<table>
<tr>
<td width="50%"><img src="xlab/emu_lab/shots/demo_tabs.gif" alt="MENU 的八个分类页和 XLAB FILM 关于页" width="100%"></td>
<td width="50%"><img src="xlab/emu_lab/shots/demo_info.gif" alt="INFO 页：光圈先决、手动曝光正确、欠曝、过曝" width="100%"></td>
</tr>
<tr>
<td><sub><b>分类菜单</b>：每页四个字的页名和图标（XLAB 17）</sub></td>
<td><sub><b>点阵 INFO 页和曝光指示</b></sub></td>
</tr>
<tr>
<td width="50%"><img src="xlab/emu_lab/shots/demo_wb.gif" alt="白平衡列表，以及 INFO 页上的白平衡、胶片、颗粒图标" width="100%"></td>
<td width="50%"><img src="xlab/emu_lab/shots/v19_about_zh_s.png" alt="XLAB 19 的关于页，左边是二维码" width="100%"></td>
</tr>
<tr>
<td><sub><b>白平衡和胶片设置上 INFO 页</b>（录自 XLAB 17；XLAB 19 的列表顺序见下文）</sub></td>
<td><sub><b>关于页</b>：扫码打开 <a href="https://xlabfilm.com/support/leica-m9">xlabfilm.com/support/leica-m9</a>（XLAB 19）</sub></td>
</tr>
</table>

| | 原厂 1.216 / Pro Max | **XLAB** |
|---|---|---|
| **MENU** | 一张三十行上下的长表，一行一行滚 | **八个分类页**：顶栏左边是图标和四个字的页名，右边八个小格标出位置，左右键换页；每页最多 6 行，不用滚屏 |
| **INFO 页** | 原厂版式 / 卡片 | **点阵数字四行**：快门；ISO 和胶片风格；镜头、白平衡、曝光补偿；电池和剩余张数。黑 / 红 / 灰三色 |
| **快调** | Pro Max 用 DELETE 键打开面板 | **直接在 INFO 页上改**（2.2.0）：▲▼ 选格，◀▶ 或拨轮改值，曝光补偿是一把尺子。DELETE 键照徕卡原样 |
| **白平衡** | 自动排第一，日光排第五 | 列表改成**日光、白炽灯、色温设定**在最前（XLAB 19） |
| **关于页** | “固件”一行只写版本号 | “固件”一行打开**关于页**：字标、点阵版本号和**二维码**，扫码打开支持页（XLAB 19） |
| **曝光指示** | 只在取景器里 | 手动曝光时 INFO 页上也有 **▶ ● ◀**，和取景器同一套算法，每秒读约 6 次测光值 |
| **界面语言** | Pro Max 的新功能只有中文 | **九种语言全译**，新增的每一条都按该语言的字宽量过；修了原厂中文的错字 |
| **上机之前** | — | **刷前门禁**只放行逐字节登记过的改动；每一版先在模拟器里用相机自己的升级程序装上、逐页检查、刷回原厂 |

## XLAB 2.3.0

和 2.2.0 比只改了菜单：八页换了先后，常用的靠前。基础是上游 Pro Max v1.4。相机里放得下五款胶片风格，所以分成五份固件，界面和功能相同，胶片风格不同；CineStill 800T（带红晕）五份里都有。

| 版本 | 另外四款胶片风格 | 菜单“固件”一行 | 下载 |
|---|---|---|---|
| **混合款** | 5207、5219、Pro 400H、X-TRA 400 | `v2.3.0` | [xlab-v2.3.0](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.3.0) |
| **Kodok 版** | Portra 160、Portra 400、Ektar 100、Gold 200 | `v2.3.0K` | [xlab-v2.3.0-kodok](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.3.0-kodok) |
| **Fujifolm 版** | C200、Pro 400H、X-TRA 400、Velvia 100 | `v2.3.0F` | [xlab-v2.3.0-fujifolm](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.3.0-fujifolm) |
| **黑白版** | Tri-X 200、400、1600、3200（减感一档、正常、增感两档、增感三档） | `v2.3.0M` | [xlab-v2.3.0-mono](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.3.0-mono) |
| **褐色版** | 同样四款 Tri-X，加褐色调 | `v2.3.0S` | [xlab-v2.3.0-sepia](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.3.0-sepia) |

<p align="center"><img src="xlab/emu_lab/shots/v2.3.0_menu_zh_s.png" alt="XLAB 2.3.0 的八个分类页，按新顺序" width="100%"></p>

- **菜单新顺序**（2.3.0）：开机后按 MENU 先到胶片模拟；再按一下 ◀ 就是存储显示，第一行是格式化 SD 卡，弹窗停在「否」。
- **两个名字**（2.3.0）：「显示存储」改叫「存储显示」，胶片模拟页的「黑白」一行改叫「单色」。

下面几项从 2.2.0 起就有：

<p align="center"><img src="xlab/emu_lab/shots/v22_info_quick_en.png" alt="INFO 页平时的样子，和光标停在曝光补偿上的样子" width="100%"></p>

- **INFO 页上直接改设置**：按 ▲ 或 ▼ 出光标，在胶片风格、ISO、镜头、白平衡、曝光补偿之间移动，◀▶ 或拨轮改值。约 2 秒不按键回到平时的样子。
- **INFO 页上按 MENU、SET、PLAY 直接生效**，不用先关页。
- **从上游 v1.4 来的**：曝光矫正、检测坏点自动拍三张、镜头型号写进 EXIF、AWB 矫正和动态范围重调、每档锐度都有效的降噪、800T 暗场景红晕、更快的 JPG 编码。
- **胶片模拟页**：胶片风格、单色、颗粒效果、日期水印四行，每一项有标志和两行说明，九种语言。混合款、Kodok 版、Fujifolm 版的色彩重新调过。
- 胶片风格只作用在 JPG 上，DNG 不变。黑白版和褐色版选的是胶片的影调，相机的 ISO 仍要自己设。

<p align="center"><img src="xlab/emu_lab/shots/v22_editions_en.png" alt="五份固件的胶片模拟页、关于页和固件一行（录自 2.2.0）" width="100%"></p>

**实机情况**：混合款 2026-12-28 刷进一台 M9，机主报告“刷过了，正常”，没有逐项报告。四个胶片版本过了刷前门禁和模拟器，**没有刷进过相机**。上游第 113–141 步没有逐项的真机记录。胶片数据的来源和许可见 [xlab/film_looks/LICENSE.md](xlab/film_looks/LICENSE.md)。

**编号**：从 2.2.0 起用“主版本.次版本.修订号”，2.2.0 就是开发时的 XLAB 22；XLAB 21 没有发布。以前的标签和 Release 不改名，对照：20 → 2.0.0，19 → 1.9.0，17 → 1.7.0，16 → 1.6.0，14 → 1.4.0，13 → 1.3.0，12 → 1.2.0。

## 八页的内容

2.3.0 的顺序。左右键换页，绕圈走。

| 页 | 行 |
|---|---|
| 胶片模拟 | 胶片风格、单色、颗粒效果、日期水印 |
| 色彩设置 | 饱和度、反差、锐度、AWB 矫正、白平衡偏移、色彩空间 |
| 画质设置 | 动态范围优化、曝光矫正、高 ISO 降噪、高质量 JPG、DNG 压缩 |
| 曝光设置 | 自动 ISO、曝光补偿方式、包围曝光设置、闪光同步、慢速闪光同步 |
| 拍摄设置 | 自拍定时、快门过片、镜头检测、保存当前预设 |
| 相机设置 | 自动关机、提示音、日期、时间、语言 |
| 系统维护 | 传感器清洁、坏点屏蔽、恢复出厂、固件（打开关于页） |
| 存储显示 | 格式化 SD 卡、文件夹管理、USB 连接、自动回放、直方图、屏幕亮度 |

2.2.0 及以前从色彩设置开始，第六页是“显示存储”。

白平衡列表（SET 菜单第一行，XLAB 19）：日光、白炽灯、色温设定、自动、荧光灯 1、荧光灯 2、闪光灯、阴天、阴影、手动，共十项，都是原厂的项，只调换了先后。色温（2000–13100 K）在“色温设定”里调。XLAB 17 列表里的“3100 K”在 XLAB 19 取消了。

<p align="center"><img src="xlab/emu_lab/shots/v19_info_wb.png" alt="每一种白平衡在 INFO 页上的图标" width="100%"></p>

截图都来自上游自带的模拟器，它跑的是真固件。

## 版本

| 版本 | 基础 | 相对上一版 | 状态 |
|---|---|---|---|
| **XLAB 2.3.0**：混合款 / Kodok 版 / Fujifolm 版 / 黑白版 / 褐色版 | Pro Max v1.4 | 只改菜单：八页换了先后，格式化 SD 卡更近，两个名字改过 | 混合款已刷进一台 M9，机主报告正常（2026-12-28）；四个胶片版本没有实机报告 · Release [混合款](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.3.0) · [Kodok](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.3.0-kodok) · [Fujifolm](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.3.0-fujifolm) · [黑白](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.3.0-mono) · [褐色](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.3.0-sepia) |
| **XLAB 2.2.0**：混合款 / Kodok 版 / Fujifolm 版 / 黑白版 / 褐色版 | Pro Max v1.4 | INFO 页上直接改五项设置；上游 v1.4 的画质功能；胶片色彩重调；新编号 | 混合款已刷进一台 M9，机主报告正常（2026-12-28）；四个胶片版本没有实机报告 · Release [混合款](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.2.0) · [Kodok](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.2.0-kodok) · [Fujifolm](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.2.0-fujifolm) · [黑白](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.2.0-mono) · [褐色](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.2.0-sepia) |
| **XLAB 20 混合款** | Pro Max v1.3 | 5207、5219、800T、Pro 400H、X-TRA 400 五款 | 这个包没有刷机报告 · [Release](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-20) |
| **XLAB 20 Kodok 版 / Fujifolm 版 / 黑白版 / 褐色版** | Pro Max v1.3 | 胶片模拟页加说明和标志，黑白单列一行；每个版本四款胶片风格加 800T | 门禁和模拟器通过，没有实机报告（2026-12-25）· Release [20k](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-20k) · [20f](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-20f) · [20m](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-20m) · [20s](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-20s) |
| **XLAB 19** | Pro Max v1.3 | 关于页加二维码，扫码打开支持页；白平衡列表改成日光、白炽灯在前，去掉 3100 K | 已刷进一台 M9（2026-12-22）· [Release](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-19) |
| **XLAB 17** | Pro Max v1.3 | 页名四个字加图标；新关于页；白平衡列表重排，加 3100 K；INFO 页显示白平衡和胶片设置 | 已刷进一台 M9，功能正常（2026-12-20）· [Release](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-17) |
| **XLAB 16** | Pro Max v1.3 | 分类菜单；XLAB FILM 关于页 | 模拟器全部通过，没有实机报告 |
| **XLAB 15** | Pro Max v1.3 | 收进上游 v1.3 的动态范围优化、胶片模拟 | 已刷进一台 M9，功能正常（2026-12-20） |
| **XLAB 14** | Pro Max v1.2 | 基础换成上游 v1.2；主菜单排成五组 | 已刷，功能正常（2026-12-14）· [Release](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-14) |
| XLAB 12 | Pro Max v1.0 | 曝光指示 ▶ ● ◀ | 已刷，功能正常 |

“状态”是机主在一台 Leica M9 上的报告。更早的版本、每一版的 SHA-256 和细节在 [xlab/README.md](xlab/README.md)。

## 下载与安装

最新一版是 **XLAB 2.3.0**，五个 Release，附件都叫 `M9-1_216.UPD`，按 SHA-256 区分：

| 版本 | 直接下载 | SHA-256 |
|---|---|---|
| 混合款（已刷进一台 M9） | [M9-1_216.UPD](https://github.com/tonyxiahua/leica-m9/releases/download/xlab-v2.3.0/M9-1_216.UPD) | `abb51441…3e24` |
| Kodok 版 | [M9-1_216.UPD](https://github.com/tonyxiahua/leica-m9/releases/download/xlab-v2.3.0-kodok/M9-1_216.UPD) | `5478d34c…6d00` |
| Fujifolm 版 | [M9-1_216.UPD](https://github.com/tonyxiahua/leica-m9/releases/download/xlab-v2.3.0-fujifolm/M9-1_216.UPD) | `9a4e9bc7…eedd` |
| 黑白版 | [M9-1_216.UPD](https://github.com/tonyxiahua/leica-m9/releases/download/xlab-v2.3.0-mono/M9-1_216.UPD) | `e76d54d3…465f` |
| 褐色版 | [M9-1_216.UPD](https://github.com/tonyxiahua/leica-m9/releases/download/xlab-v2.3.0-sepia/M9-1_216.UPD) | `ad86acf1…054e` |

完整的 SHA-256 在各自的发布说明里。旧版都还在 [Releases](https://github.com/tonyxiahua/leica-m9/releases)：[XLAB 2.2.0](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-v2.2.0)（五份，菜单是原来的顺序，混合款已刷进一台 M9）、XLAB 20（五份）、[XLAB 19](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-19)（基于 Pro Max v1.3，已刷进一台 M9）、XLAB 17、XLAB 14。XLAB 15 / 16 / 18 没有发 Release，可以用自己下载的官方 1.216 [在本机生成](xlab/README.md#自己生成)。安装步骤和功能说明也在[支持页](https://xlabfilm.com/support/leica-m9)。

1. MENU →「固件」先确认是 1.216（或 Pro Max / 更早的 XLAB），不是就先刷一次徕卡官方 1.216。
2. `M9-1_216.UPD` 放到 SD 卡（FAT32）根目录，**文件名不要改**，卡上只放这一个 `.UPD`。
3. 电池充满，插卡开机，提示更新时选「是」，等约 3 分钟。**更新时不要关机、不要拔电池、不要取卡。**
4. 关机再开，删掉卡上的文件；MENU →「固件」显示 `v2.3.0`（胶片版本显示 `v2.3.0K` / `F` / `M` / `S`）。刷回原厂：同样的步骤，换成官方 1.216。

只在 Leica M9 上用过。M9-P、M-E、M9 Monochrom 没有测试；M Monochrom、M（Typ 240）等后来的机型**不能刷**。

## 沿用上游的

动态范围优化（含高光重建）、曝光矫正、AWB 增强、白平衡偏移、高 ISO 降噪、高质量 JPG、坏点屏蔽、胶片模拟（800T、颗粒、日期水印）、镜头型号写进 EXIF、回放快速预览、新镜头表、平滑字体和对话框样式，都是上游 Pro Max v1.4 的，用法和截图见[上游的 README](https://github.com/LiJianle/leica-m9#readme)。上游的“INFO 页布局”、DELETE 快调面板、C 档和自拍档个人设定在 XLAB 里没有入口。

## 怎么做的

- **主控程序补丁**是手写的 Blackfin 汇编，每条指令再用反汇编器核对；新代码只放进已经证明没有任何入口的旧例程里。
- **刷前门禁**把升级包和登记过的基础包逐段比：地址、原字节、新字节都对上才放行；图像 DSP、FPGA、机身控制器、引导程序、出厂标定一律不许动。写卡只有一个入口，当场重跑门禁，写完回读校验。
- **模拟器**里每一版都走一遍：装机、核对写进闪存的每个分区、每一页每一行打开一次、九种语言各截一套图、刷回官方 1.216。

脚本、数据、安全策略、测试和验证记录都在 **[xlab/](xlab/README.md)**；仓库其余部分是上游原样（模拟器多了十几行，用来试曝光指示）。

## 许可与致谢

- 基础是 [LiJianle/leica-m9](https://github.com/LiJianle/leica-m9)（Leica M9 Pro Max），代码和文档采用 MIT 许可，见 [LICENSE](LICENSE)；XLAB 的部分同样是 MIT。
- 升级文件包含修改过的徕卡固件，版权归 Leica Camera AG 所有，只供 M9 机主自用。git 仓库里不放升级文件和原厂文件。
- 胶片风格的数据（黑白版、褐色版除外）由 [spektrafilm](https://github.com/andreavolpato/spektrafilm)（Andrea Volpato）的胶片数据推导，按 **CC BY-SA 4.0** 署名并以相同许可发布，见 [xlab/film_looks/LICENSE.md](xlab/film_looks/LICENSE.md)。胶片名称是各自厂商的商标，本项目和这些厂商没有关系。
- 界面字体：思源黑体（Source Han Sans）和 Liberation Sans，SIL OFL 1.1。
- Leica 和 M9 是 Leica Camera AG 的商标。本项目和徕卡公司没有任何关系。
