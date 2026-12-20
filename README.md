<!-- XLAB:START -->
# Leica M9 · XLAB 版

基于 [LiJianle/leica-m9](https://github.com/LiJianle/leica-m9)（Leica M9 Pro Max）的分支固件。最新版 **XLAB 14** 建在上游 Pro Max v1.2 之上，**已经刷进一台 M9，开机显示 XLAB 14，功能正常**（2026-12-14，机主报告）。

> [!WARNING]
> 非官方固件，和徕卡公司没有关系，刷机风险自负。它和 Pro Max 一样改了主控程序（BF547），改坏到开不了机时，SD 卡刷回原厂的入口也可能失效。

## 下载与安装

**[⬇ 下载 XLAB 14](https://github.com/tonyxiahua/leica-m9/releases/download/xlab-14/M9-1_216.UPD)**（`M9-1_216.UPD`，9.4 MB；说明见 [Release](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-14)）
SHA-256 `d449c3803137930d4647a7800dd537210fcc5c5c407260538d9b8298c49e012a`

0. 先看 MENU →「固件」是不是 1.216（或 Pro Max / 更早的 XLAB 版）。不是的话先刷一次徕卡官方 1.216。
1. 把 `M9-1_216.UPD` 放到 SD 卡（FAT32）根目录，**文件名不要改**，卡上只放这一个 `.UPD`。
2. 电池充满（至少 60%），插卡开机，提示更新时选「是」。
3. 等大约 3 分钟，完成后关机再开。**更新时不要关机、不要拔电池、不要取卡。**
4. 刷完删掉卡上的 `M9-1_216.UPD`，MENU →「固件」应显示 `XLAB 14`。

- 只在 Leica M9 上验证过。M9-P、M-E、M9 Monochrom 没有测试；M Monochrom、M（Typ 240）等后来的机型**不能刷**。
- **刷回原厂**：同样的步骤，换成徕卡官方 1.216。
- 升级文件包含修改过的徕卡固件，版权归 Leica Camera AG 所有，只供 M9 机主自用。

## 演示

<table>
<tr>
<td width="50%"><img src="xlab/emu_lab/shots/demo_info.gif" alt="INFO 页：光圈先决、手动曝光正确、欠曝、过曝" width="100%"></td>
<td width="50%"><img src="xlab/emu_lab/shots/demo_menu.gif" alt="主菜单五组和暗部高光细节的开启 2x" width="100%"></td>
</tr>
<tr>
<td><sub><b>INFO 页</b>：点阵数字，快门、ISO、镜头、电池、剩余张数四行。光圈先决时快门前是 A；手动曝光时左侧是曝光指示，● 正确、▶ 欠曝、◀ 过曝，和取景器里的三个灯同一套算法，光线变了会自己跟着变</sub></td>
<td><sub><b>主菜单</b>：34 行按 画质 / 拍摄 / 镜头、文件与显示 / 存储卡与维护 / 相机设置 排成五组；暗部高光细节有上游的“开启 2x”，JPEG 高画质在 DNG 压缩后面；固件一行显示 XLAB 14</sub></td>
</tr>
</table>

<p align="center"><img src="xlab/emu_lab/shots/v12_info_all.png" alt="九种界面语言的 INFO 页" width="100%"></p>
<p align="center"><sub>九种界面语言的 INFO 页，标题跟着语言走（上游在任何语言下都显示中文）</sub></p>

<p align="center"><img src="xlab/emu_lab/shots/v14_tone_all.png" alt="九种语言的暗部高光细节" width="100%"></p>
<p align="center"><sub>九种语言的“暗部高光细节”：关闭 / 开启 / 开启 2x</sub></p>

以上都是模拟器截图（上游自带的模拟器跑的是真固件，见下面“怎么验证”）。

## XLAB 14 相对上游 Pro Max v1.2

| 改动 | 说明 |
|---|---|
| **INFO 页重排** | 快门最大、ISO 其次、镜头一行，底部是电池和剩余张数；数字和 `Bulb`、`Auto` 用点阵字，黑 / 红 / 灰三色 |
| **INFO 页显示 ISO** | 左下原来是 SD 卡容量，改成当前 ISO；自动 ISO 显示点阵 `Auto` |
| **曝光指示 ▶ ● ◀** | 只在手动曝光时显示。±1/4 档以内只亮 ●，超过 3/4 档只亮箭头；页面开着时每秒读约 6 次测光值。光圈先决、B 门、自动 ISO 时不显示 |
| **主菜单分组** | 只调换菜单表里各项的先后，功能一项不改 |
| **界面文字** | 简繁中文改进用词、修原厂错字；德、法、意、西、日、俄补上 Pro Max 新功能的译文；INFO 页标题跟随语言 |
| **版本显示** | 菜单“固件”一行显示 `XLAB 14`（EXIF 和 USB 里仍是 1.216） |
| 不要的 | 上游 v1.2 的“INFO 页自定义”关掉（和点阵版式改的是同一页）；色彩数据一个字节不改，图像处理全用上游的（JPEG 高画质、开启 2x、白平衡细调、坏点检测等） |

## 开发记录

每一版都走同一条路：改动先过刷前门禁，再在模拟器里用相机自己的升级程序装上、逐项检查、刷回官方，最后才写卡上机。

| 版本 | 日期 | 做了什么 | 实机 | tag |
|---|---|---|---|---|
| 胶片风格 v1 | 2026-12-12 | 在 Pro Max v1.0 上加三套 JPG 胶片风格（只改色彩表） | 已刷，正常 | — |
| v2 | 2026-12-12 | 胶片名写进反差菜单，八种语言词库 | 作废：模拟器里发现六种语言的白平衡偏移面板显示出错 | — |
| v7 | 2026-12-12 | 修掉 v2 的问题；INFO 页标题跟随语言；菜单显示版本名 | 已刷，正常 | — |
| v8 | 2026-12-13 | INFO 页左下卡片由 SD 卡改成 ISO | 已刷，正常 | — |
| v9 – 11 | 2026-12-13 | INFO 页格子版式 → 四行点阵版式 → 自动 ISO 显示点阵 `Auto` | 没单独刷 | — |
| **XLAB 12** | 2026-12-14 | 手动曝光时的曝光指示 ▶ ● ◀ | 已刷，正常 | [`xlab-12`](https://github.com/tonyxiahua/leica-m9/tree/xlab-12) |
| **XLAB 13** | 2026-12-14 | 主菜单分成五组 | 没刷，被 14 取代 | [`xlab-13`](https://github.com/tonyxiahua/leica-m9/tree/xlab-13) |
| **XLAB 14** | 2026-12-14 | 基础换成上游 v1.2，图像处理改动全收；取消胶片风格，用上游的“开启 2x”；关掉上游的 INFO 页自定义 | **已刷，正常** | [`xlab-14`](https://github.com/tonyxiahua/leica-m9/tree/xlab-14) |

XLAB 12 之前的版本没有单独的提交，每一版的细节记在 [xlab/l10n/README.md](xlab/l10n/README.md)。三个 tag 各自能生成对应的版本，SHA-256 写在 [xlab/README.md](xlab/README.md)。

## 怎么做的

- **基础包**：上游 Pro Max 用它自己的工具在本机从官方 1.216 重新生成，SHA-256 和上游发布的一致，不下载别人的升级文件。
- **主控程序补丁**：INFO 页和曝光指示是手写的 Blackfin 汇编，用上游的小汇编器生成，每条指令再用反汇编器核对。代码放在上游不再调用的例程里（v1.2 是“方案 24”那段），放之前先证明整个程序里没有别处跳进去。
- **界面文字**：只改词库，新增的译文必须是原厂已有的英文词条，宽度按每种语言的字体逐个量，不能超出控件。
- **刷前门禁**：把每个升级包和登记过的基础包逐段比，只放行安全策略里逐字节登记过的补丁（地址、原字节、新字节都要对上，整套应用或整套不应用）；图像 DSP、FPGA、机身控制器、引导程序、出厂标定一律不许动。写卡只能走 `m9_card_prep.py`：当场重跑门禁，写完回读校验。
- **怎么验证**：上游带一个能跑真固件的模拟器。每一版都用相机自己的升级程序装进去，核对写进闪存的每个分区；菜单逐行打开、九种语言各截一套图和上一版逐张比、只拍 DNG / 拔卡等状态各试一遍，最后刷回官方 1.216 确认能回去。模拟器里没法测光，所以给它加了 12 行，让顶盖控制器回答可调的“测到的亮度”，专门试曝光指示。
- **上机**：模拟器全过才写卡；机主刷机后报告结果，记进版本表。

## 自己生成

不想用 Release 里的文件，也可以用自己下载的官方 1.216 在本机生成，结果的 SHA-256 应当和上面相同。步骤、目录说明、门禁和模拟器的细节都在 **[xlab/README.md](xlab/README.md)**。

---

以下是上游 Pro Max 的原始说明，已经同步到上游最新的 **v1.3**（2026-12-19）。**XLAB 14 仍然基于 v1.2**：v1.3 新加的动态范围优化（含高光重建）、胶片模拟（5207 / 800T、颗粒、日期水印）、画质设置子菜单、新字体和界面整理，XLAB 14 里都没有；XLAB 14 有的是 v1.2 的功能（“INFO 页自定义”除外）。其中的下载链接是上游的 Pro Max，不是 XLAB 版。

<!-- XLAB:END -->
# Leica M9 Pro Max

<p align="center"><img src="docs/readme/hero.png" alt="Pro Max 的 INFO 页、画质设置和胶片模拟" width="100%"></p>

基于徕卡官方 M9 固件 **1.216** 的非官方增强版：

- **图像**：动态范围优化（含高光重建）、AWB 增强、白平衡偏移、高 ISO 降噪、高质量 JPG、坏点屏蔽。
- **胶片模拟**：5207、800T（高光红晕）、颗粒效果、日期水印。
- **界面**：新的菜单、INFO 页、对话框和回放界面；INFO 页下面三格可以自选，能直接改值。
- **其他**：回放快速预览；镜头表加了新镜头。

> [!WARNING]
> 这是非官方固件，和徕卡公司没有任何关系，刷机风险自负。动手之前请先读一遍 [风险与恢复](#风险与恢复)。

## 下载与安装

**[⬇ 下载最新版](https://github.com/LiJianle/leica-m9/releases/latest/download/M9-2_013.UPD)**（点击直接下载 `M9-2_013.UPD`，v1.3；历史版本见 [Releases](https://github.com/LiJianle/leica-m9/releases)）

0. 先看 MENU →「固件」是不是 1.216，不是的话先刷一次[原厂 1.216](#风险与恢复)。
1. 把 `M9-2_013.UPD` 放到 SD 卡根目录，**文件名不要改**，卡上只放这一个 `.UPD`。
2. 电池充满，插卡开机，提示更新到 2.013 时选「是」。
3. 等大约 3 分钟，完成后关机再开。**更新时不要关机、不要取卡。**
4. 刷完删掉卡上的 `M9-2_013.UPD`。

- 作者只在 M9 上验证过；有用户在 M9-P 和 M-E 上刷成功过。M9 Monochrom 没测试过，不建议刷。M Monochrom、M（Typ 240）等后来的机型**不能刷**。
- 文件名里的 2.013 只是 Pro Max 的版本号（2.0xx = Pro Max 1.x），刷完 MENU →「固件」仍显示 1.216。
- **刷回原厂**：同样的步骤，换成[原厂 1.216](#风险与恢复)。

## 功能

### 图像

开关在 MENU 最下面的「画质设置」和「胶片模拟」里，关机后会记住，关掉就和原厂一样。除了坏点屏蔽，都跟着**用户个人设定**走。

| 功能 | 作用 | 生效条件 |
|---|---|---|
| **动态范围优化** | 标准 / 增强两档，按画面自动调：大光比画面暗部多提，低反差画面几乎不动；高光重建多保留约 0.5 EV | 反差 = 标准；只影响 JPG |
| **AWB 增强** | 在原厂自动白平衡的基础上，再用画面里的中性灰修正一次 | 白平衡 = 自动 |
| **白平衡偏移** | 冷 / 暖、绿 / 品红各 ±9 格 | 所有白平衡模式 |
| **高 ISO 降噪** | ISO 400 起去掉彩色噪点，保留亮度颗粒 | 锐度 = 标准；只影响 JPG |
| **高质量 JPG** | 精细 JPG 质量 97 → 99，文件约大 1.5 倍，可拍张数相应变少 | JPG 精细；只影响 JPG |
| **坏点屏蔽** | 在相机里检测坏点，之后拍的照片（DNG 和 JPG）自动修掉。见[怎么用](#坏点屏蔽怎么用) | 开启，并且卡上有坏点表 |

### 胶片模拟

只影响 JPG，DNG 不变。

| 功能 | 选项 |
|---|---|
| **胶片风格** | 关闭 / 5207（日光型电影卷，干净通透）/ 800T（灯光型，亮光周围带红晕） |
| **颗粒效果** | 关闭 / 弱 / 中 / 强 |
| **日期水印** | 关闭 / 年月日 / 年月 / 月日 / 月日时 |

### INFO 页布局

下面三格默认是 SD 卡 / 快门速度 / 镜头，可以从 13 项里选：ISO、白平衡、曝光补偿、压缩格式、分辨率、镜头、快门速度、SD 卡、胶片风格、颗粒效果、日期水印、动态范围优化、AWB 增强。

- **选内容**：MENU →「INFO 页布局」。左右选格，上下换项目，SET 保存。
- **直接改值**：在 INFO 页按方向键选中一格，上下键或拨轮改值，SET 退出。快门速度和 SD 卡只能看。

<p align="center"><img src="docs/readme/infocells.png" alt="在 INFO 页上直接改胶片风格和白平衡" width="100%"></p>
<p align="center"><sub>左：改胶片风格　右：改白平衡</sub></p>
<p align="center"><img src="docs/readme/infocells2.png" alt="选择三格内容的设置页和自选后的 INFO 页" width="100%"></p>
<p align="center"><sub>左：选三格内容　右：换成胶片风格 / 白平衡 / 曝光补偿后的 INFO 页</sub></p>

### 其他

- **回放快速预览**：回放 DNG 时先显示内嵌的预览图，不用等整张 RAW 读完。
- **SET 页曝光补偿**：光标移到这一行就显示标尺，左右键直接调，自动保存。
- **右键进入**：MENU 和 SET 页里按 → 和 SET 一样，能进子页、打开选项。
- **镜头表**：加了 5 支 M9 之后推出的镜头。

  | 镜头 | 识别方式 | 镜头校正 |
  |---|---|---|
  | Noctilux-M 50 f/1.2 ASPH. 11686（2021 复刻） | 6-bit 编码自动识别 | 和 11820 相同 |
  | Summilux-M 35 f/1.4 钢圈 11301（2022 复刻） | 6-bit 编码自动识别 | 和 11870 相同 |
  | APO-Summicron-M 35 f/2 ASPH. 11699 | 6-bit 编码自动识别 | 无 |
  | Noctilux-M 35 f/1.2 ASPH. 11635 | 只能在手动列表里选 | 无 |
  | Summicron-M 66 f/2 11099 | 只能在手动列表里选 | 无 |

## 原厂 vs Pro Max

**每组左边是原厂 1.216，右边是 Pro Max。** 截图来自模拟器，和相机屏幕一致，放大了 2 倍。

<p align="center"><img src="docs/readme/vs_info.png" alt="INFO 页：原厂和 Pro Max" width="100%"></p>
<p align="center"><sub>INFO 页</sub></p>
<p align="center"><img src="docs/readme/vs_menu.png" alt="菜单：原厂和 Pro Max" width="100%"></p>
<p align="center"><sub>菜单</sub></p>
<p align="center"><img src="docs/readme/vs_pop.png" alt="选项弹窗：原厂和 Pro Max" width="100%"></p>
<p align="center"><sub>只有三个选项的设置：原厂弹出一个框，Pro Max 在行内左右切换</sub></p>
<p align="center"><img src="docs/readme/vs_set.png" alt="SET 菜单白平衡：原厂和 Pro Max" width="100%"></p>
<p align="center"><sub>SET 菜单里的白平衡</sub></p>
<p align="center"><img src="docs/readme/vs_iso.png" alt="ISO：原厂和 Pro Max" width="100%"></p>
<p align="center"><sub>ISO</sub></p>
<p align="center"><img src="docs/readme/vs_confirm.png" alt="确认框：原厂和 Pro Max" width="100%"></p>
<p align="center"><sub>确认框</sub></p>

<br>
<br>

---

<br>

## Pro Max 界面

**下面都是 Pro Max 的页面，不是对比。**

### 菜单

<p align="center"><img src="docs/readme/menu.png" alt="菜单最下面的新设置和关于页" width="100%"></p>
<p align="center"><sub>左：菜单最下面是新加的设置　右：在「固件」上按 → 打开关于页</sub></p>
<p align="center"><img src="docs/readme/inline.png" alt="行内切换和选项面板" width="100%"></p>
<p align="center"><sub>左：选项少的设置在行内左右切换　右：选项多的设置在面板里选</sub></p>
<p align="center"><img src="docs/readme/more.png" alt="SET 页曝光补偿标尺和个人设定改名页" width="100%"></p>
<p align="center"><sub>左：SET 页曝光补偿，左右直接调　右：保存个人设定时改名</sub></p>

### 白平衡偏移

<p align="center"><img src="docs/readme/wb.png" alt="白平衡偏移面板" width="49%"></p>
<p align="center"><sub>红点是正在选的位置，白框是已保存的位置。冷 / 暖、绿 / 品红各 ±9 格</sub></p>

### 坏点屏蔽

<p align="center"><img src="docs/readme/pixmap.png" alt="坏点屏蔽选项和提示页" width="100%"></p>

### 回放 · 镜头

<p align="center"><img src="docs/readme/playinfo.png" alt="回放信息页" width="49%"></p>
<p align="center"><sub>回放信息页：直方图、曝光和文件信息、拍摄信息</sub></p>
<p align="center"><img src="docs/readme/playmenu.png" alt="回放时的保护和删除菜单" width="100%"></p>
<p align="center"><sub>左：回放时按 SET 保护　右：按删除键</sub></p>
<p align="center"><img src="docs/readme/lens.png" alt="手动镜头列表" width="49%"></p>
<p align="center"><sub>手动列表最后是新加的 5 支镜头</sub></p>

## 坏点屏蔽怎么用

<img src="docs/readme/pixmap.png" alt="" width="60%">

1. **盖上镜头盖**，ISO **400**，快门拨到 **1/30**（不要用 A 档），拍 **3 张 DNG**。
2. MENU →「坏点屏蔽」→「检测坏点」→「拍好了」。
3. 十几秒后显示找到多少个点，菜单里显示「开启 N点」。

- 坏点表存在卡上（`PIXMAP.BIN`）。换卡要把它一起拷过去；格式化卡或删掉它之后要重新检测。
- 照片不达标会提示重拍，原来的表不变。
- 相机出厂的坏点表不会被改动。

## 安全原则

- 不碰快门、传感器读出和电源相关的代码。
- 不改出厂校准数据（出厂坏点表、白平衡、ISO 增益等）。
- 每个图像功能都能关掉，关掉就和原厂一样。
- 每一版都先在模拟器里测过开机、菜单、刷机和刷回原厂。

## 风险与恢复

**只要相机还能开机，就能用 SD 卡刷回原厂。**

原厂固件（徕卡官网）：[m9-1_216.upd](https://leica-camera.com/sites/default/files/m9-1_216.upd)，sha256 `c3d30d7124abe6a3674cf2095719c178454b8773b1454cb70cf54ae468024da4`

风险在于这个固件改了主控程序的代码。万一相机开不了机，就进不了 SD 卡升级，只能送修。每一版都在模拟器里测过，作者自己的 M9 也一直在用，但没法保证百分之百安全。

## 常见问题

**DNG 会被改吗？**
RAW 数据不变，只有坏点屏蔽修掉的点，以及 AWB 增强 / 白平衡偏移改了 DNG 里记录的白平衡（软件里随时能改）。其他功能只影响 JPG。

**拍照会变慢吗？**
高 ISO 降噪、高质量 JPG 和胶片模拟会让 JPG 慢一点，只拍 DNG 没有区别。

## 开发

仓库里有自制的 M9 模拟器、固件打包工具、每一步改动的源码和逆向笔记，见 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) 和 [docs/m9-plus.md](docs/m9-plus.md)。

原厂固件不放在仓库里。自己生成：把徕卡的 1.216 放到 `firmware/stock/m9-1_216.upd`，然后运行：

```bash
python3 tools/mkdata.py      # 从原厂固件生成改过的数据表（色调表、镜头表、空坏点表）
python3 tools/m9fw.py build mods/m9-plus/mod-menu87.json -o build/M9-2_013.UPD
```

## 许可

- 本仓库的代码和文档采用 MIT 许可，见 [LICENSE](LICENSE)。
- Releases 里的升级文件包含修改过的徕卡固件。徕卡固件的版权归 Leica Camera AG 所有，这些文件只供 M9 机主自用。
- 界面字体：思源黑体（Source Han Sans）和 Liberation Sans，都采用 SIL OFL 1.1 许可。
- Leica 和 M9 是 Leica Camera AG 的商标。本项目和徕卡公司没有任何关系。
