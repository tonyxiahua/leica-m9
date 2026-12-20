# XLAB 版：在 Pro Max 之上的改动

这个目录是 XLAB 在 [LiJianle/leica-m9](https://github.com/LiJianle/leica-m9)（Pro Max，基于徕卡官方 1.216）之上做的全部改动。XLAB 14 起基于上游 **v1.2**（上游的提交已经并进这个分支，2026-12-20 并到 v1.3 `4c8c998`；但 XLAB 14 的固件仍建在 v1.2 之上）；XLAB 13 和更早的版本基于 v1.0（`7587a37`），仍可以原样生成。下面是：生成脚本、界面文字数据、刷前门禁、测试和模拟器验证记录。仓库其余部分是上游原样，只有 `emu/m9hle.c` 多了 12 行（见 [模拟器的改动](#模拟器的改动)）。

> [!WARNING]
> 非官方固件，和徕卡公司没有关系，刷机风险自负。XLAB 版和 Pro Max 一样改了主控程序（BF547）：改坏到开不了机时，SD 卡刷回原厂的入口也会失效。先读上游 README 的“风险与恢复”。

XLAB 14 的升级文件在 [Release](https://github.com/tonyxiahua/leica-m9/releases/tag/xlab-14) 里（`M9-1_216.UPD`，安装步骤见首页 README）。git 仓库里不放升级文件；也可以用自己下载的官方 1.216 在本机生成，见 [自己生成](#自己生成)，结果应当逐字节相同。

## 现在的版本：XLAB 14

XLAB 14 把基础换成上游 Pro Max v1.2，上游的图像处理改动原样全收，同时**取消了 XLAB 的胶片风格**，改用上游暗部高光细节的“开启 2x”。模拟器里逐项验证后写卡，**已经刷进一台 M9：开机显示 XLAB 14，功能正常**（2026-12-14，机主报告）。

<table>
<tr>
<td width="50%"><img src="emu_lab/shots/demo_info.gif" alt="INFO 页：光圈先决、手动曝光正确、欠曝、过曝" width="100%"></td>
<td width="50%"><img src="emu_lab/shots/demo_menu.gif" alt="主菜单五组和暗部高光细节的开启 2x" width="100%"></td>
</tr>
<tr>
<td><sub>INFO 页（模拟器）：光圈先决，然后手动曝光的 正确 ● / 欠曝 ▶ / 过曝 ◀</sub></td>
<td><sub>主菜单（模拟器）：五组 34 行，暗部高光细节的“开启 2x”，JPEG 高画质，固件 XLAB 14</sub></td>
</tr>
</table>

<p align="center"><img src="emu_lab/shots/v14_tone_all.png" alt="XLAB 14：九种语言的暗部高光细节（关闭 / 开启 / 开启 2x）" width="100%"></p>
<p align="center"><sub>九种语言的“暗部高光细节”，多了上游的“开启 2x”</sub></p>

- 上游 v1.1 / v1.2 带来的：JPEG 高画质（精细 JPEG 质量 97 → 99）、暗部高光细节“开启 2x”、自动白平衡细调的第二种估计、坏点检测改成盖镜头盖拍 3 张、这些设置跟着用户预设走、提示框卡片样式。
- 胶片风格取消：色彩数据用上游 v1.2 的，XLAB 一个字节不改；反差菜单回到原来的 低 / 中低 / 标准 / 中高 / 高。上游的“开启 2x”占的正是原来 Portra 400 那一档（反差“低”的色调表），所以反差选“低”时出的也是 2x 曲线，这是上游自己的做法。
- XLAB 的 INFO 页（点阵四行、ISO、曝光指示）保留，和 XLAB 12 / 13 逐像素相同；上游 v1.2 的“INFO 页自定义”（下面三格自选、页上改值）关掉，菜单里那一行拿掉。
- 主菜单仍是五组，多了“JPEG 高画质”（在 DNG 压缩后面），“存储卡与维护”一组挪到“相机设置”前面，共 34 行（原因见 [l10n/README.md](l10n/README.md) 的“XLAB 14”）。
- 上游新加的文字补了德、法、意、西、日、俄六种语言。

<p align="center"><img src="emu_lab/shots/v12_states.png" alt="XLAB 12 的 INFO 页：五种曝光状态、1/4000、8 秒、B 门、光圈先决" width="100%"></p>
<p align="center"><sub>模拟器截图（俄文界面）。第一张是光圈先决，随后五张是手动曝光的五种状态（正确、欠曝、略欠、略过、过曝），再往后是 1/4000、8 秒、B 门</sub></p>

相对 Pro Max 多了这些（XLAB 14）：

| 改动 | 说明 |
|---|---|
| **INFO 页重排** | 四行：快门（最大）、ISO、镜头，底部是电池和剩余张数。数字和 `Bulb`、`Auto` 用点阵字，黑 / 红 / 灰配色 |
| **INFO 页显示 ISO** | 原来左下是 SD 卡容量，改成当前 ISO 设置；自动 ISO 显示点阵 `Auto`。卡容量仍由“剩余张数”下面的刻度条表示 |
| **曝光指示 ▶ ● ◀** | 手动曝光时显示在快门一行左侧，和取景器里的三个灯同一套算法：▶ 欠曝、● 正确、◀ 过曝，±1/4 档以内只亮 ●，超过 3/4 档只亮箭头。页面开着时每秒读约 6 次测光值，光线变了不用按键也会跟着变。光圈先决和 B 门不显示；自动 ISO 时三个都不亮 |
| **胶片风格**（XLAB 13 及以前） | Kodak Portra 400、Kodak Ektar 100、Fujifilm Velvia 100 三套 JPG 风格，见 [film_looks/README.md](film_looks/README.md)。XLAB 14 起取消，改用上游的“开启 2x” |
| **界面文字** | 简体、繁体中文改进用词并修正原厂错字；德、法、意、西、日、俄补上 Pro Max 新功能的文字（之前这些地方显示英文）和原厂漏译的词条；INFO 页标题跟随语言（Pro Max 在任何语言下都显示中文） |
| **主菜单分组** | 34 行排成五组：画质（饱和度、反差、锐度、白平衡偏移、自动白平衡细调、暗部高光细节、高感降噪）；拍摄（自动 ISO、曝光补偿方式、包围曝光设置、自拍定时、快门过片、闪光同步、慢速闪光同步）；镜头、文件与显示（镜头检测、DNG 压缩、JPEG 高画质、色彩空间、文件夹管理、自动回放、直方图、屏幕亮度）；存储卡与维护（格式化 SD 卡、传感器清洁、坏点屏蔽、恢复出厂、固件）；相机设置（保存当前预设、自动关机、提示音、日期、时间、语言、USB 连接）。只调换菜单表里各项的先后。菜单是一行一行滚的（每屏 7 行），所以一组就是连着的几行 |
| **版本显示** | 菜单“固件”一行显示 `XLAB 14`（照片 EXIF、USB 里的版本号没有动，仍是 1.216） |

<p align="center"><img src="emu_lab/shots/v12_info_all.png" alt="九种语言的 INFO 页" width="100%"></p>
<p align="center"><sub>九种界面语言的 INFO 页（手动曝光、曝光正确）</sub></p>

## 版本记录

| 版本 | 日期 | 相对上一版 | 实机 |
|---|---|---|---|
| 胶片风格 v1 | 2026-12-12 | 只改色彩表：三套胶片风格 | 已刷：能开机，菜单正常 |
| v2 | 2026-12-12 | 胶片名写进反差菜单，八种语言词库 | 作废：模拟器里发现它让六种语言的白平衡偏移面板显示出错 |
| XLAB v7 | 2026-12-12 | 修掉 v2 的问题；INFO 页标题跟随语言；菜单显示版本名 | 已刷：能开机，显示 XLAB v7 |
| XLAB v8 | 2026-12-13 | INFO 页左下卡片由 SD 卡改成 ISO | 已刷：能开机，显示 XLAB v8 |
| XLAB v9 | 2026-12-13 | INFO 页格子版式 | 没刷，被 v10 取代 |
| XLAB 10 | 2026-12-13 | INFO 页四行点阵版式 | 没有报告 |
| XLAB 11 | 2026-12-13 | 自动 ISO 显示点阵 `Auto` | 没有报告 |
| **XLAB 12**（tag `xlab-12`） | 2026-12-14 | 手动曝光时的曝光指示 | 已刷：能开机，显示 XLAB 12，功能正常 |
| **XLAB 13**（tag `xlab-13`） | 2026-12-14 | 主菜单分成五组（只调换先后） | 没刷，被 XLAB 14 取代；模拟器里逐行验证过 |
| **XLAB 14**（tag `xlab-14`） | 2026-12-14 | 改用上游 v1.2（图像处理改动全收），取消胶片风格，用“开启 2x” | 已刷：能开机，显示 XLAB 14，功能正常 |

“实机”一栏是机主在一台 M9 上的报告。每一版的细节在 [l10n/README.md](l10n/README.md)，模拟器里逐项检查的结果和截图在 [emu_lab/README.md](emu_lab/README.md)。

XLAB 14 的 SHA-256：`d449c3803137930d4647a7800dd537210fcc5c5c407260538d9b8298c49e012a`（按下面的步骤生成，结果应当相同）。

XLAB 13 的 SHA-256：`2370315e8a6436352fcc6c39cfeb9f21d50b7ebcd0bd8f10b439148b13135bfe`（用 `l10n/promax_l10n.json` 和 v1.0 基础包生成）。

XLAB 12 的 SHA-256：`32af32e5c1e75c6ef75a9876466829d0ab90cacde430a898cc051261ababe9b4`（把 `l10n/promax_l10n.json` 里的 `"_bf547_menu_order"` 改成 `false`、版本文字改回 `XLAB 12` 再生成）。

## 还没确认的事

- XLAB 14 实机只有“开机显示 XLAB 14、功能正常”这一句报告；“开启 2x”和 JPEG 高画质的画面没有实拍对比，回放信息页的新标题没有单独确认（模拟器里没有照片）。上游 v1.2 本身没在这台相机上刷过。
- 曝光指示和取景器箭头在五种状态下是否完全一致，没有逐项对过。取景器是渐变的，INFO 页是分档的，交界处可能差一点。
- 只在 Leica M9 上用过。M9-P 和 M9 Monochrom 没有测试。
- “开启 2x”和 JPEG 高画质的画面效果是上游的，这里没有做实拍对比。

## 目录

| 路径 | 内容 |
|---|---|
| `scripts/m9_promax_l10n.py` | 出包入口：把词库、胶片风格、主控程序补丁叠到 Pro Max 基础包上，过门禁才写出文件 |
| `l10n/promax12_l10n.json` | XLAB 14 的界面文字和补丁开关（基础包 v1.2，不放胶片风格） |
| `l10n/promax_l10n.json` | XLAB 13 及以前的数据（基础包 v1.0） |
| `scripts/m9_base12.py` | v1.2 上的地址：核对前提、关掉上游的 INFO 页自定义、把 XLAB 的代码放进上游不再调用的方案 24 例程 |
| `scripts/m9_menu_order.py` | 主菜单分组：只调换菜单表里各项的先后（XLAB 13） |
| `scripts/m9_info_i18n.py`、`m9_info_iso.py`、`m9_info_dots.py`、`m9_info_meter.py` | INFO 页的四组主控程序补丁（标题跟随语言、ISO、点阵版式、曝光指示），用上游的小汇编器 `tools/bfasm.py` 生成，每条指令都用反汇编器核对 |
| `scripts/m9_film_looks.py`、`film_looks/` | 胶片风格的推算和数据 |
| `scripts/m9_gate.py`、`safety/` | 刷前门禁：只放行安全策略里逐字节登记过的改动，见 [safety/README.md](safety/README.md) |
| `scripts/m9_card_prep.py` | 写 SD 卡的唯一入口：当场重跑门禁，写完回读校验 |
| `scripts/m9_emu_*.py`、`emu_lab/` | 驱动上游模拟器做升级、走菜单、截图比较；验证记录和截图 |
| `tests/` | 门禁和补丁的自动测试 |

## 自己生成

需要 Python 3.9 以上和 Pillow。以下命令都在 `xlab/` 目录里运行。

1. 从徕卡官网下载 1.216，放到 `firmware/m9-1_216.upd`，再复制一份到 `sd_ready/B_stock_rollback/M9-1_216.UPD`（回退卡用，门禁会核对它和官方包逐字节相同）。
2. 取出密钥：`python3 scripts/m9_unpack.py firmware/m9-1_216.upd extracted`
3. 按上游 README 的“开发”一节（`tools/mkdata.py`，再 `tools/m9fw.py build mods/m9-plus/mod-menu41.json`）生成 Pro Max v1.2，放到 `bases/promax_v1.2/M9-2_012.UPD`（SHA-256 应为 `f6e95ca9…1807`）。要生成 XLAB 13 及以前的版本，另外生成 v1.0（`git checkout 7587a37` 后同样做，mod-menu29），放到 `bases/promax_v1.0/M9-1_216.UPD`（`56db9704…5895`）。
4. 只有 XLAB 13 及以前的胶片风格要用 [spektrafilm](https://github.com/andreavolpato/spektrafilm) 的胶片数据：把它克隆到 `third_party/spektrafilm`。
5. 出包：

```bash
python3 scripts/m9_promax_l10n.py build output/m9_v1216_promax12_xlab_v14.upd l10n/promax12_l10n.json
python3 -m unittest discover -s tests
```

门禁通过才会写出文件。测试里有 5 项要用更早期试验的升级包，仓库里没有，会报找不到文件；其余应当通过。

写卡（卡要 FAT32、根目录没有别的升级文件）：

```bash
python3 scripts/m9_card_prep.py upd output/m9_v1216_promax12_xlab_v14.upd --volume /Volumes/卡名
```

## 刷前门禁

门禁把每个候选包和登记过的基础包逐段比较，只接受安全策略（`safety/m9_safety_policy.json`）里写明的差异：

- 色彩表和词库：只能动登记过的槽位，原厂风格的数据必须逐字节不变，文字宽度不能超出控件。
- 主控程序：只接受整套登记的补丁，每一处的地址、原字节、新字节都要对上；多一个字节、少一处、两套混用都拒绝。
- 图像 DSP、FPGA、机身控制器、引导程序、出厂标定：一律拒绝。
- 回退包必须就绪，并且和官方原包逐字节相同。

门禁只能证明“改动在登记的范围内”，不能证明功能正确；功能靠模拟器和实机检查。

## 模拟器的改动

上游模拟器里的顶盖控制器是模拟的，对“读机身状态”（命令 33）原来一律回答 0，没法试曝光指示。`emu/m9hle.c` 加了 12 行：环境变量 `M9_MCU_INFO` 指向一个文本文件时，回答取自该文件，运行中可以改“测到的亮度”；不设这个变量时和上游完全一样。用法见 [emu_lab/README.md](emu_lab/README.md)，补丁另存一份在 `emu_lab/m9hle_mcu_info.patch`。

## 许可

- 本目录的代码和文档采用和上游相同的 MIT 许可。
- `film_looks/looks.json` 由 spektrafilm 的胶片数据（CC BY-SA 4.0，Andrea Volpato；原始测量来自柯达、富士的技术数据表）推算而来，是改编内容，同样按 CC BY-SA 4.0 提供，见 [film_looks/README.md](film_looks/README.md) 和 `film_reference/SPEKTRAFILM_LICENSE.txt`。
- 徕卡固件的版权归 Leica Camera AG 所有，仓库里不放原厂文件和由它生成的升级文件。
