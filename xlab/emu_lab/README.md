# 模拟器（先在这里刷、再上相机）

状态（2026-12-12）：已搭好并跑通。模拟器来自 Pro Max 项目（`third_party/leica-m9-lijianle/emu/`，MIT），
用 GDB 16.3 自带的 Blackfin 模拟器运行固件里的 BF547 主控程序。屏幕内容是固件自己画的，升级也是固件自己的升级程序写闪存。

**它能验证的**：开机、菜单 / SET / INFO 的文字和排版（逐像素）、各语言、SD 卡升级全流程、升级后闪存内容、刷回官方。
**它验证不了的**：拍照、回放、色彩和胶片风格的画面效果（传感器、FPGA、图像处理器 BF561 都没有模拟）；真实闪存芯片、电源和按键硬件。
所以模拟器通过 ≠ 实机通过，但能在上相机前拦住“文字排版错”“菜单逻辑错”“升级流程走不通”这几类问题。

## 搭建（只需一次，已完成）

1. 下载 `gdb-16.3.tar.xz`（24.4 MB，来自 ftp.gnu.org/gnu/gdb/，SHA-256 `bcfcd095528a987917acf9fff3f1672181694926cc18d609c99d0042c00224c5`；本机没有 gpg，没验签名，只核对了大小与服务器一致）放到 `third_party/leica-m9-lijianle/emu/dl/`，解压到 `emu/src/`。
2. `sh emu/patch-sim.sh`，再按该项目 `docs/DEVELOPMENT.md` 的 configure / `make -j8 all-sim` 编译（约 3 分钟，产物 `emu/build-sim/sim/bfin/run`）。
3. 该项目的 `emu/run.sh` 需要带 Blackfin 目标的 objcopy，本机没有；用本工程的 `scripts/m9_emu_objcopy.py` 代替（环境变量 `OBJCOPY`），它只做一件事：把主程序包成最小的 ELF。

模拟器只在本机 127.0.0.1 监听，只读写 `emu/work/` 下的文件（都在该仓库的 .gitignore 里）。

## 用法

```
# 1. 用某个固件包生成闪存，建一张空 SD 卡镜像
cd third_party/leica-m9-lijianle
python3 -I emu/mkflash.py <基础固件.upd> --out emu/work/x1
python3 -I emu/mksd.py emu/work/x1/sd.img

# 2. 启动（浏览器打开 http://127.0.0.1:8771/ 可以手动点按键）
OBJCOPY=<工程>/scripts/m9_emu_objcopy.py M9_FLASH=emu/work/x1/flash.bin \
  python3 -I emu/live.py --port 8771 --state emu/work/x1 --sd emu/work/x1/sd.img --speed 8

# 3. 在模拟器里走一遍真正的升级，并核对写进闪存的内容（相机要处于关机）
python3 scripts/m9_emu_update.py --port 8771 --state x1 output/<候选包>.upd

# 4. 逐语言截图：菜单各页、反差 / 饱和度弹窗、坏点屏蔽提示页、INFO、SET
python3 scripts/m9_emu_drive.py --port 8771 on menu
python3 scripts/m9_emu_langs.py --port 8771 --out emu_lab/shots/<版本> --lang <当前语言> en de fr it es jp zh zh_s ru   # 全部九种约 27 分钟
python3 scripts/m9_emu_v22.py --port 8774 --out emu_lab/shots/v22 --lang <当前语言> en de fr it es jp zh zh_s ru   # XLAB 22（v1.4 基础包）：八页、胶片页、关于页、坏点提示、INFO 页和它的光标五格，每种语言 27 张；DELETE 在三处都不改变画面由脚本断言
```

| 脚本 | 作用 |
| --- | --- |
| `scripts/m9_emu_objcopy.py` | 代替 objcopy |
| `scripts/m9_emu_drive.py` | 通过模拟器的本机接口开关机、按键、截图；按键后等屏幕变化，没变就重按（固件的按键扫描会漏掉过快的按键） |
| `scripts/m9_emu_update.py` | 把固件包放进卡镜像 → 开机 → 选 Yes → 等升级程序跑完 → 关机 → `mkflash.py --check` |
| `scripts/m9_emu_langs.py` | 逐语言走菜单并截图 |
| `scripts/m9_emu_sheet.py` | 把截图拼成一张 |
| `scripts/m9_bfdis.c` → `emu_lab/bin/m9_bfdis` | Blackfin 反汇编器（2026-12-13）。用模拟器编译时生成的 libopcodes，和 objdump 是同一个解码器。`m9_bfdis 文件 装载地址 起 止`（十六进制）。编译命令见文件开头和下面 |

`scripts/m9_m16dis.c` 是顶盖控制器（M16C）的反汇编器（2026-12-13），用模拟器源码里 gdb-16.3 的 m32c 解码器，编译命令写在文件开头；输入是从 0xc0000 起的平铺镜像（把 `extracted/unpacked/03_BODY.srec` 的 S2 记录铺开）。只用来读程序，控制器固件不改。

**假控制器的测光回答（2026-12-14，本项目对模拟器的一处改动）**：`third_party/leica-m9-lijianle/emu/m9hle.c` 里假控制器对命令 33（读机身状态）原来一律回答 27 个 0。现在环境变量 `M9_MCU_INFO` 指向一个文本文件时，回答的 27 个数据字节取自该文件（十六进制，每次收到命令都重新读，所以运行中可以改“测到的亮度”）；没设这个变量时和原来完全一样。改动保存在 [m9hle_mcu_info.patch](m9hle_mcu_info.patch)（12 行；重新拉取第三方仓库后用 `git apply` 打上，再 `make -C emu/build-sim all-sim`）。字节位置（文件里第 0 字节 = 回答的第 2 字节）：2–3 亮度值 Bv，13 曝光模式，14–15 快门值 Tv，都是小端、单位 1/256 档。例：ISO 160、1/125 秒曝光正确时 Bv = 1280 + 1792 − 1450 = 1622。启动 `emu/live.py` 时在前面加 `M9_MCU_INFO=文件路径`（加 `M9_MCU_LOG=1` 可在 `sim.log` 里看到每次询问和回答）。

编译反汇编器（模拟器编译过之后才有这些库）：

```
E=third_party/leica-m9-lijianle/emu
cc -O1 -o emu_lab/bin/m9_bfdis scripts/m9_bfdis.c -I$E/build-sim/bfd -I$E/src/gdb-16.3/include \
   $E/build-sim/opcodes/libopcodes.a $E/build-sim/bfd/.libs/libbfd.a $E/build-sim/libiberty/libiberty.a \
   $E/build-sim/libsframe/.libs/libsframe.a -lz
```

ISO 键在模拟器里叫 `key_t`：按住它再按方向键选 ISO，松开后回到原来的画面。

## 已有结果（2026-12-12，`output/m9_v1216_promax_xlab_v7.upd`）

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 相机自己的升级程序刷入 v7 | 六个组件都返回 0，升级文件被删除，闪存各分区与包一致 | `shots/update/` |
| 九种语言逐页截图 | 无截断、无溢出；固件行显示 XLAB v7；INFO 标题随语言变化 | `shots/v7_<语言>.png`（每种 12 张拼图），原图在 `shots/v7/` |
| 从 v7 刷回官方 1.216 | 出现升级提问、升级完成、各分区与官方包一致、能开机进原厂菜单 | `shots/rollback.png` |

## v8 的结果（2026-12-13，`output/m9_v1216_promax_xlab_v8.upd`）

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 从 v7 的闪存升级到 v8 | 相机自己的升级程序完成，闪存各分区与包一致 | `shots/v8/m9_v1216_promax_xlab_v8_*.png` |
| INFO 页左下卡片 | 标题 ISO；按住 ISO 键改设置后，回到 INFO 页依次显示 160、200、80、自动 | `shots/v8/01_info_first.png`、`06_info_iso200.png`、`07_info_pull80.png`、`08_info_auto.png` |
| 九种语言 | INFO 页“自动”各语言显示正常，无截断；固件行显示 XLAB v8 | `shots/v8_info_all.png`、`shots/v8_firmware_all.png`，原图在 `shots/v8/` |
| 其余页面 | 与 v7 的截图逐像素比较：除日期时间、固件行的数字、INFO 页、SET 菜单的光标位置外完全相同 | `shots/v7/` 对 `shots/v8/` |
| 从 v8 刷回官方 1.216 | 升级完成，各分区与官方包一致，能开机进原厂菜单和原厂 INFO 页 | `shots/v8_rollback.png` |
| 无压缩 DNG 与 JPG 同时选 | 菜单“DNG 设置”选无压缩、SET 菜单“压缩”选 DNG & JPG fine 可以同时成立；此时 INFO 页剩余张数从 463 变成 91（3.9 GB 的卡，约 43 MB 一张 = 37.3 MB 的无压缩 DNG + JPG） | `shots/v8/12_dng_uncompressed.png`、`15_set_after.png`、`19_info_dng_jpg.png` |

模拟器不能拍照，所以“无压缩 DNG + JPG”只验证到菜单和张数估算，没有真的写出文件。

## 支持页的操作演示（2026-12-21，XLAB 17）

网站支持页 `/support/leica-m9` 上的演示是在模拟器里录的：`scripts/m9_emu_demo.py` 按键并留下每一步之后的屏幕（每一步都读屏核对，对不上就停），`scripts/m9_demo_video.py` 把它们合成视频、首帧图和时间表（哪一秒按下哪颗键、每一章从哪一秒开始）。

```
# 模拟器用另一份状态，不动 x1：emu/work/demo17/ = flash_v17.bin + fis_v17.bin + nvram_after_v17_tests.bin + 一张新的空卡
OBJCOPY=<工程>/scripts/m9_emu_objcopy.py M9_FLASH=emu/work/demo17/flash.bin M9_MCU_INFO=<文件> \
  python3 -I emu/live.py --port 8771 --state emu/work/demo17 --sd emu/work/demo17/sd.img --speed 8
python3 scripts/m9_emu_drive.py --port 8771 on
python3 scripts/m9_emu_demo.py --mcu-info <文件> --lang zh_s --out emu_lab/demo/xlab17/zh
python3 scripts/m9_emu_drive.py --port 8771 off on          # 见下面“自动关机”
python3 scripts/m9_emu_demo.py --mcu-info <文件> --lang zh_s --to en --out emu_lab/demo/xlab17/en
python3 scripts/m9_demo_video.py emu_lab/demo/xlab17/zh --name xlab17-demo-zh --out output/web_support/media --langs emu_lab/shots/v17 --langs-page p1
```

录的内容（中、英各 44 步，步骤完全相同）：MENU 翻八页再绕回第一页；胶片模拟页选 5207、颗粒选弱；SET 菜单里白平衡从自动上移三格到日光；INFO 页（A 档，带日光、5207、颗粒三个图标），拨到手动后平衡、欠曝、过曝、平衡；MENU 回到上次的页和行，左三下到系统维护，开关于页。最后一章“九种语言”用的是 `shots/v17/<语言>_p1.png`，没有按键。每个视频 65.1 秒，640×480，约 0.8 MB。时间是合成时定的（按键亮 0.3 秒后换屏，每屏停 0.7 秒或脚本里写的秒数），不是模拟器的快慢。

- 录完后设置恢复原样（白平衡自动、胶片和颗粒关闭、MENU 在第一页）；第二遍结束时界面语言是英文。
- **自动关机**：模拟器 8 倍速，“自动关机 2 分钟”只有 15 秒。两遍之间隔久了相机会自己关掉，下一遍第一下 MENU 没反应、脚本停在“the MENU is not on screen”（第一次录英文时就是这样）。关机再开，紧接着跑。
- 从 SET 菜单按 MENU，出来的是主菜单（停在上次的页），再按一次才全关。演示里照实录了这两下。
- 换版本时：用那一版的闪存另建一份状态，输出目录和 `--name` 换成新版本号（文件名带版本，网站缓存按文件名存几个小时）；XLAB 18 起白平衡列表没有“3100 K”，日光仍在自动上面三格。
- 2026-12-22 按 XLAB 19 重录：状态 `emu/work/demo19/`（`flash_v19.bin` + `fis_v19.bin` + `nvram_after_v19_tests.bin` + 一张新的空卡），输出 `emu_lab/demo/xlab19/{zh,en}`，视频 `xlab19-demo-<语言>.mp4`，最后一章用 `shots/v19/<语言>_p1.png`。两遍各 44 步，`steps.json` 与 XLAB 17 那次逐字相同；画面不同的是白平衡列表（日光、白炽灯、色温设定在前）和关于页（二维码）。对比图和界面墙按新录像重做，文件名里的版本号升到 2（`m9-compare-2-…`、`m9-wall-2-…`；`scripts/m9_web_compare.py`、`m9_web_wall.py` 里的目录和 `VERSION` 已改）。

## XLAB 2.3.0 的结果（2026-12-28；只换菜单顺序，说明见 [l10n/README.md](../l10n/README.md)）

五个包都由相机自己的升级程序装入，`mkflash.py --check` 分区一致。混合款：英文整套（含 INFO 页光标、各键直接生效、按住方向键）加其余八种语言的短走查，228 张；Kodok、Fujifolm、黑白、褐色各走英文和简中。没有黑屏、超宽或缺字。混合款另走了：关机再开后 MENU 落在第 1 页，按 ◀ 到“存储显示”第一行，SET 的弹窗停在“否”。命令：`python3 scripts/m9_emu_v22.py --menu 2.3 --port 8775 --out emu_lab/shots/v2.3.0/mix --lang en --full 1 en de fr it es jp zh zh_s ru`。状态目录：`emu/work/x23`（现在装的是黑白版）。快照模式只在上午的试验包上走过（菜单代码相同）。

## XLAB 22 的结果（2026-12-26 夜，`output/m9_v1216_promax14_xlab_v22.upd`，基于上游 Pro Max v1.4；说明见 [l10n/README.md](../l10n/README.md)）

**2026-12-28：现行的五个包（对外 XLAB 2.2.0）**：混合款 f9d2328d…6a4e、Kodok 1d93a008…fe63、Fujifolm 80d873fb…486e、黑白 8ee1ec92…3cfe、褐色 be90c441…0a99。门禁五个都是 PASS · L3（参照 promax_v1.4）；全套测试 110 项全过（3184.7 秒，2026-12-28 01:58–02:52）；模拟器：混合款英文整套加其余八种语言的短走查共 228 张，Kodok 216、Fujifolm 216、黑白 216、褐色 216 张（九种语言短走查：八页、胶片页列表、五款逐一选中后的说明、黑白 / 颗粒 / 日期三行、关于页、INFO 页平时），断言全过、没有黑屏；2026-12-28 凌晨电脑自己重启过一次，重启后机器负载到 25–45 时混合款的按键检查两次没过（按键连跳一页、光标没出来，是模拟器跟不上，包没有变），负载降下来以后五个包各一次走完；走完后模拟器里留的是褐色版，语言英文，相机已关。走查脚本加了两样：`d1…d5`——胶片页上把五款逐一选中，拍下这一行的标志、名字和两行说明，最后改回“关”并核对页面与原来逐字节相同；`--full N`——只有前 N 种语言走整套，其余走短的（八页、胶片页、关于页、INFO 页平时），各版本用 `--full 0`。按键检查在机器负载高时会把画面拍在不同的时刻（2026-12-28 负载约 30 时 PLAY 那一项失败过一次），现在三个画面不一致时重量一遍，最多三遍，重量时日志里写明。截图在 `shots/v22_mix/`、`v22_kodak/`、`v22_fuji/`、`v22_mono/`、`v22_sepia/`；一览 `shots/v22_editions_en.png`（五个包的英文胶片页、关于页、固件行）、`shots/v22_desc_zh_s.png`（十款的简体说明）。看到的：固件行 `v2.2.0` / `v2.2.0K` / `F` / `M` / `S`，关于页 `XLAB Version` 或各版本的标注加点阵 `2.2`，胶片风格一行的 `v2.2.0K: …`，各款选中后的新第二行。模拟器只看得到界面；成像没有任何运行证据。`shots/v22/` 里九种语言 279 张的整套走查是上一份混合款 `c5667ff8…66b5` 的，它和现行混合款的差别只有四款的第二行说明、固件行文字和关于页的数字。

包 SHA-256 `c5667ff87cd7da5b3829ab3fa58d931b1919a598d72251e13a59476dd54b66b5`（已作废，见上一段；2026-12-27 晚：INFO 页上按 MENU、SET、PLAY 直接生效之后重装、九种语言重走的一份，279 张，没有黑屏；之前六份是 `056f0ccf…c2d3`（光标在时其他键直接生效、修了按住方向键卡死；INFO 页上 MENU 还是只关页，那一份的 9 张 `k_menu` 是黑屏）、`034f68cf…6d77`（尺子带数字）、`c4f1bb02…4c7b`（尺子没有数字）、`76866bd7…0e62`（曝光补偿还是数字）、`1edfebb8…df90`、`d332786a…ee56`，下面表里凡是讲 DELETE 面板的都是那两份的事，已经不在包里）。模拟器状态 `emu/work/x14`（为 v1.4 新建；先装过上游 v1.4 的发布包，再装过几份没过门禁的试验包，最后是这一份），端口 8774。上游的模拟器用 `python3 -I` 跑；上游的出包工具没有运行。走查脚本 `scripts/m9_emu_v22.py`，每种语言 31 张（2026-12-27 傍晚加了四张 `k_menu`、`k_set`、`k_play`、`k_iso`，并加了“按住方向键 1.3 秒后相机仍响应”的断言：黑屏、INFO 页、光标在各一次），截图在 `shots/v22/`。

**模拟器只看得到界面。**上游第 113–141 步没有真机证据，本项目也没有任何基于 v1.4 的包上过相机；成像、测光、白平衡、降噪、JPG 编码、EXIF、检测坏点的拍摄过程，模拟器都不跑。

| 检查 | 结果 |
|---|---|
| 用相机自己的升级程序装入（`m9_emu_update.py --port 8774 --state x14`） | all updated partitions match（最终这份和前一份文字未改的各一次） |
| 九种语言整套（`m9_emu_v22.py --lang en en de fr it es jp zh zh_s ru`，243 张；英文一览 `shots/v22_en.png`） | 带数字的这份（`--lang en en de fr it es jp zh zh_s ru`）一遍走完，243 张，没有黑屏，没有停过；上一份（尺子没有数字，`--lang zh_s zh_s zh jp es it fr de ru en`）也是一遍走完，243 张，没有黑屏；脚本每一步都从屏幕读回页号和光标行，对不上就停，没有停过（第一次启动时相机正好自己关机，菜单没开出来，重新启动后走完）。状态里现在的语言是英文。上一份（数字版）那一遍在日文停过一次：脚本自己连按了两下、把 ISO 减成了自动，改了脚本后从日文接着走完 |
| 八页（`<语言>_p1…p8`；`shots/v22_p2_all.png`、`v22_p5_all.png`） | 画质设置五行（动态范围优化、高感光降噪、高质量 JPG、曝光矫正、DNG 设置）；拍摄页四行（没有“DELETE 面板”一行，`shots/v22_p5_all.png`）；其余各页和 XLAB 21 一样；固件一行 XLAB 22 |
| 与 XLAB 21 混合款的英文截图（`shots/v21/`）逐像素比 | 色彩页、曝光页、显示与存储页、SET 菜单、白平衡列表相同；不同的是该不同的：画质设置和拍摄页各多一行、胶片页（选中的那一款不同）、日期时间页的时钟、固件一行、关于页的数字、INFO 页上的风格名 |
| 胶片页（`f0…f5`、`g1…g3`） | 六项（关闭、5207、5219、800T、Pro 400H、X-TRA 400），每款的标志和两行说明；黑白、颗粒、日期三行各自的标志和说明；MENU 关掉弹窗后光标回到第一行 |
| 关于页（`q3_about`） | 二维码、XLAB Version、点阵 22；MENU 返回到固件一行 |
| 检测坏点的提示（`q4_pixmap`，`shots/v22_q4_pixmap_all.png`） | 上游的新文字和“取消 / 准备好了”两个按钮，九种语言都在框内；用 MENU 退出回到原来那一行。**没有选“准备好了”**，后面自动拍三张的流程没有走 |
| INFO 页平时（`r_info`，`shots/v22_r_info_all.png`） | 四行点阵版式；第三行三格：镜头（各语言的“未编码”都放得下）、白平衡图标、曝光补偿的尺子（上方 -3、0、+3，红色标记在 0 上） |
| INFO 页上的光标（`c_look`、`c_iso`、`c_lens`、`c_wb`、`c_ev`；`shots/v22_c_look_all.png`、`v22_c_lens_all.png`、`v22_c_wb_all.png`、`v22_c_ev_all.png`，英文 `shots/v22_info_cells.png`） | 按 ▲ 出光标（第一下只出光标），▼ 五下走遍五格（格子由红条的位置读出，五格各出现一次）；ISO 上 ▶ 一档画面变、◀ 一档回到原样；约 3.5 秒后页面和平时逐字节相同；INFO 关页 |
| DELETE 键 | INFO 页平时按、光标在时按、黑屏时按，画面都逐字节不变；黑屏时按 ▲、▼ 也不亮屏（脚本断言，九种语言） |
| 改值后的样子（手动，英文，`shots/v22_info_cells_values.png`） | 色温设定显示 `10700 K`；曝光补偿的尺子：◀▶ 一下红色标记走一个刻度，从 −3 到 +3 十九个位置都在格内（`shots/v22_ev_ruler.png`，中文），值是 −3 时标记和光标的红条相邻、隔 3 像素；镜头 `28 f/2.8 11809`、`24 f/2.8 ASPH.` 平时都不截；镜头在手上时整行显示全名（最长的 `16-18-21 ASPH. f/4 @ 16mm 11626` 一行放下），平时截成 `28-35-50`、`24 f/2.8 ASPH.`；拨轮也能改；光标在时按住 DELETE 画面不变、照常 2 秒后退出；在一项的尽头连按，光标不提前退出。试完把镜头、白平衡、曝光补偿、ISO、胶片风格都调回了原值（镜头检测一行仍是“自动”） |
| SET 菜单、白平衡列表（`s_setmenu`、`t_wb_list`） | 和以前一样；白平衡列表 10 项，日光、白炽灯在前 |
| 关机再开（`pc_film / pc_quality / pc_shooting _before / _after`） | 三页逐像素相同；开机后菜单从第一页开始 |
| FONT2 缩短 32768 字节以后 | 九种语言的文字照常显示（词库在内存里往前挪了 32768 字节，相机按名字和大小找到它） |

- **2026-12-27 傍晚（包 `056f0ccf…c2d3`）：光标在时其他键直接生效**（用户“改成直接生效”）：光标在时按 MENU、SET、PLAY、ISO，光标收起，这个键照徕卡 INFO 页平时那样起作用：ISO 打开 ISO 列表，MENU 在包 `056f0ccf…c2d3` 里是关掉 INFO 页（徕卡原样），**从 `c5667ff8…66b5` 起 MENU、SET、PLAY 都和黑屏时按一样直接生效**（用户 2026-12-27 晚：“改成进菜单”“SET 和 PLAY 也改成直接生效”；INFO 页平时按也一样），SET、PLAY 回到 INFO 页平时的样子（徕卡 1.216 在模拟器里：INFO 页上 MENU 关页，SET、PLAY 不做事）。对法：同一个键从 INFO 页平时按一次、光标在时按一次，按住时和松开后的画面逐字节相同（脚本断言，九种语言）；▲▼ ◀▶ 和拨轮照旧，DELETE 光标在时按画面不变。
- **2026-12-27 晚（包 `c5667ff8…66b5`）：INFO 页上按 MENU、SET、PLAY 直接生效**（用户“改成进菜单”“SET 和 PLAY 也改成直接生效”）：INFO 页上按 MENU、SET、PLAY（平时和光标在时都一样）和黑屏时按一样直接生效：MENU 进菜单，SET 进拍摄设置菜单，PLAY 进回放，画面与黑屏时按同一个键逐字节相同（模拟器的卡上没有照片，PLAY 两边看到的都是徕卡“没有可回放的照片”的提示，回放本身没看到）；之后按 MENU 回黑屏，再按 INFO 回到 INFO 页平时的样子。做法：MENU——INFO 页回答 -12（没有按键处理的页面给的数），徕卡主界面自己的 MENU 入口见到小于 -1 的回答就走它“打开菜单”的例程（0x48af4），那里本来就有 INFO 页的一支（模式 6），主界面一个字节没改；SET、PLAY——徕卡主界面在 INFO 页显示时按状态字把这两个键屏蔽，现在 INFO 页回答 -0x7f00，主界面查按键表之前的那条指令（0x498de，4 个字节）改成跳到新例程 rmenu，见到这个回答就先调主界面自己的“回到主状态”（0x4829c），再照黑屏时那样查表；INFO 页上不归光标管的键都先过新例程 ikey，其余键照旧交给徕卡的 0x4f028。徕卡 1.216 的 INFO 页上 MENU 只关页、SET 和 PLAY 不做事（模拟器里核对过）。中间做过一份只改 MENU 的包 `1f4bed07…4bab`（过了门禁，凭证还在）：那一份对主界面的走法理解错了——它加在主界面里的那处跳转其实走不到，MENU 能进菜单靠的就是上面说的徕卡自己的那一支；已被这一份替换，不要用。同一晚还有一份 `80e7356c…46fc`（过了门禁，凭证还在）：按键行为与这一份相同，只是没有下面说的数字改动，九种语言只走完英、德，全套测试没跑完，也已被这一份替换。**曝光尺上的数字**：-3、0、+3 换成尺子自己的小点阵数字（3×5 个点、每点 1 像素、点距 2 像素、灰色，逐点画出，不再用菜单字体；用户“曝光的字体还需要打磨，现在突兀”，看了六种字样后“我觉得 D不错”），位置照旧：-3 齐左端刻度、0 在中间刻度上方、+3 齐右端刻度。九种语言的走查是在与这一份逐字节相同的试验包上走的。脚本断言（九种语言）：MENU、SET、PLAY、ISO 四个键各从黑屏、INFO 页平时、光标在时按一次，三个画面相同；`k_menu`、`k_set`、`k_play` 现在是菜单、拍摄设置菜单、回放的提示。没试的：卡上有照片时 PLAY 进的回放；INFO 页以外的页面（回放、ISO 列表、各菜单）里这些键没有逐个对过，依据是只有 INFO 页会回答 -0x7f00（读代码）加走查里各菜单页照常。
- **2026-12-27 傍晚：按住方向键卡死（上游 v1.4 的毛病，已在 XLAB 22 里修）**：上游 Pro Max v1.4 自带的一处毛病：它把自拍档的一段说明文字写在徕卡“按键重复”的默认处理（0x57714）上，表里还有 26 处指着它；模拟器里在黑屏或 INFO 页上按住任一方向键约 1 秒以上就停在 0x5771c 的非法指令上（模拟器日志 `EXCEPTION 0x21`），此后不响应，要关机再开。同样的按法：徕卡 1.216 不会、XLAB 20（Pro Max v1.3）不会、上游 v1.4 原包会、修之前的 XLAB 22 会。顺着查到同类的第二处：USB 存储的一个“返回 0”小例程（0x9bbdc，1 处表项）被上游自己的代码盖住（只照代码读出，模拟器里没走到）。XLAB 22 把这 27 个表项改指到内容相同、没被动过的例程（0x57704、0xd747c），上游写的东西原样留着。修后在黑屏、INFO 页、光标在、菜单里各按住 1.6 秒，相机都还响应。审法：把徕卡原厂、v1.3、v1.4 三份里“表项没变、指着的例程在第一个出口之前被改了”的全列出来逐个看（v1.4 十处，其余八处是有意的原位改动或原来的空白处）；这不等于证明没有第三处——经算出来的地址走到的例程不在这个审法里。只有模拟器证据。
- **2026-12-27 下午在模拟器里补看的（英文，上一份包 `034f68cf…6d77`）**：光标在时按 MENU、SET、PLAY、ISO 都没有反应，光标留着，约 2 秒后照常回到平时（和上游面板开着时一样；**傍晚已改，见上两条**）；光标在时半按快门，INFO 页马上关；光标停在白平衡一格、关机再开，再按 ▲ 光标还在白平衡一格；白平衡一格一共走 9 项（日光、白炽灯、色温、自动、荧光灯 1、荧光灯 2、闪光灯、阴天、阴影），到头停住，没有“手动（灰卡）”；用着“速写”个人设定时光标照样出来，ISO、镜头、白平衡、曝光补偿仍能改（试完各改回一档，并把模拟器的设置文件整份换回试之前的）——徕卡的速写本意是锁住设置，这一点要不要拦还没定。没试的：正用着手动白平衡（灰卡）时那一格显示什么。
- **2026-12-27 上午（快调并进 INFO 页）当时没看过的（其中关机再开、MENU / SET / PLAY 下午已看，见上一条）**：关机再开后光标是否记得上次那一格；光标在时按 MENU、SET、PLAY（按上游的写法它们不起作用，没有逐个试）；其他语言里改值后的样子（只在英文里试了）；长镜头名在其他语言（镜头名本身不翻译）。旧的面板截图 `shots/v22_d_setup_all.png`、`v22_x0_all.png`…`v22_x3_all.png` 和样图 `v22_panel_designs.png`、`v22_panel_in_info.png` 留作经过，说的是之前两份包。
- 试验包阶段（文字未定、没过门禁，只在模拟器里）另外看过：面板叠在 INFO 页上也能开；“色温设定”在 SET 菜单里改成 10700 K 后面板显示 10700 K（测试后白平衡改回自动）；设置页里开关各格。那时把“个人设定”一项打开了，现在状态里是 4/5。
- 第一遍九种语言走完后改了三处文字（两处折行、几处格子里被截），重新出包重装重走；上表是最终这份的结果。两遍之间不同的截图只有：八种语言的设置页、时钟、面板四张（起始项不同）。
- 版面（详见 l10n/README.md）：设置页格子和面板两侧小字里“日期水印”“胶片风格”的截断，2026-12-27 凌晨给面板加短词后没有了（`shots/v22_d_setup_all.png`）；面板版式用户要重排，样图 `shots/v22_panel_designs.png`、`shots/v22_panel_in_info.png`（拼的样图，不是模拟器截图），等用户定；俄文面板的“Автоматический”贴着右侧小字。
- 没做：面板其余八项（ISO、动态范围、AWB 矫正、格式、曝光矫正、颗粒、日期、镜头）；INFO 页带每一款风格；“每行按 SET”；C 档相关的任何东西（XLAB 22 里没有入口）。
- 走完后模拟器已停（界面语言留在英文）。

## 自选版（XLAB 21C）一份包的结果（2026-12-26；说明见 [l10n/README.md](../l10n/README.md)）

包：`output/picks/xlab21c_portra160-velvia-5219-tx400.upd`（`scripts/m9_pick.py build`，四条版本线各取一款：Portra 160、Velvia 100、5219、Tri-X 400），SHA-256 `c6fc2c2e481488a191940bb41a32e52c6433f834212a2d6177e142d16ec58622`。模拟器状态 `emu/work/x21`，端口 8771，英文界面，截图在 `shots/v21c/`，一览 `shots/v21c_en.png`。

- 用相机自己的升级程序装入（`m9_emu_update.py --state x21`）：all updated partitions match。
- 菜单八页、饱和度和反差弹窗、关于页、像素映射提示、INFO、SET 菜单、白平衡列表（15 张）和胶片页（20 张）都走完。
- 看到的：固件一行 `XLAB21C`；关于页 `Custom Edition`、点阵 21；胶片风格关闭时的说明 `21C: P160, Velvia, 5219, TX400`；弹窗里依次是 Off、Portra 160、Velvia 100、5219、Tri-X 400、800T；四款各自的标志（Kodok Pro Portra 160、Fujifolm Pro Velvia 100、Kodok Cine 5219、Kodok Pro Tri-X 400）和两行说明都画对了，是各自版本线里的样子。
- 与 XLAB 21 混合款（`shots/v21/`）同名截图逐像素比：35 张里 19 张相同（其余菜单页、黑白、颗粒、日期、INFO、SET、白平衡列表）；不同的 16 张都是该不同的：胶片风格的选项和说明（12 张）、带胶片风格说明的菜单页、固件一行、关于页那一行字、日期时间页的时钟。
- 没做：其余八种语言、INFO 页带每款风格、关机再开、别的组合。成像模拟器不跑。

## 自选版里门禁不认的那一种（2026-12-26 傍晚；只在模拟器里）

包：`m9_pick.py make` 做的 `GOLD200-C200-5207-5219`（SHA-256 前 16 位 `859c2ec91eeaee94`；走查时门禁还不认它，只留在临时目录；当晚规则改后同一份字节带门禁出包 PASS · L3）。模拟器状态 `emu/work/x21`，端口 8771，英文界面，截图 `shots/v21c_held/`，一览 `shots/v21c_held_en.png`。

- 用相机自己的升级程序装入：all updated partitions match。
- 胶片页 20 张、INFO、菜单：说明 `21C: Gold, C200, 5207, 5219`；弹窗 Off、Gold 200、C200、5207、5219、800T；四款标志和两行说明、黑白、褐色、颗粒、日期的弹窗和说明都正常。
- 没做：其余菜单页、其余语言、关机再开、另一种（`C200-400H-5207-5219`）。

## XLAB 21 三个包的结果（2026-12-25 晚；柯达版、富士版、混合款；说明见 [l10n/README.md](../l10n/README.md)）

模拟器状态 `emu/work/x21`（`x20ed` 的副本，`x20ed` 没动），端口 8771。三个包依次用相机自己的升级程序装入（`scripts/m9_emu_update.py --state x21`），每次都是“all updated partitions match”。界面语言是英文。

| 检查 | 柯达版 `shots/v21k/` | 富士版 `shots/v21f/` | 混合款 `shots/v21/` |
|---|---|---|---|
| 菜单八页、饱和度和反差弹窗、关于页、像素映射提示、INFO、SET 菜单、白平衡列表（`m9_emu_tabs.py --wb-list langs en`，15 张） | 走完 | 走完 | 走完 |
| 胶片页：六个选项、标志和说明、黑白、颗粒、日期（`m9_emu_v20.py film en`，20 张） | 走完 | 走完 | 走完 |
| 固件一行 / 关于页 / 胶片页关闭时的标注（一览 `shots/v21k_en.png`、`v21f_en.png`、`v21_mix_en.png`） | XLAB21K / Kodok Edition、点阵 21 / `21K: Portra 160/400, Ektar, Gold` | XLAB21F / Fujifolm Edition、点阵 21 / `21F: C200, 400H, X-TRA, Velvia` | XLAB 21 / XLAB Version、点阵 21 / 没有标注 |
| 与对应的 XLAB 20 版本同名截图逐像素比（`shots/v20k/`、`v20f/`、`v20/`） | 30 张有对应：25 张相同，不同的 5 张是胶片页的标注（3 张，一个字符）、固件一行（一个字符）、日期时间页的时钟 | 34 张有对应：28 张相同，不同的 6 张是标注（3 张）、固件一行、关于页的数字、时钟 | 35 张都有对应：32 张相同，不同的 3 张是固件一行、关于页的数字、时钟 |

- 没做：其余八种语言、INFO 页带每款风格、关机再开、“每行按 SET”。这些指令和文字与对应的 XLAB 20 版本逐字节相同（主程序只差 19 个字节，都是数据：关于页的数字和固件一行的一个字符），在 XLAB 20 各版上通过过。
- 成像（JPG 的颜色）模拟器不跑：XLAB 21 换的正是色彩数据，这一部分只有电脑上的换算（`film_looks/README.md`），没有实机验证。

## XLAB 20 四条版本线的结果（2026-12-24 至 12-25 凌晨，柯达版、富士版、黑白版、褐色版；说明见 [l10n/README.md](../l10n/README.md)）

模拟器状态 `emu/work/x20ed`（`x20` 的副本，`x20` 没动），端口 8771；四个包各升级进去两到三次，每次升级后“all updated partitions match”。截图名里的 5207 / 5219 / 800t / 400h / xtra 是选项的位置（第 1–5 项），不是内容。四版界面一览：`shots/v20_editions_en.png`。

| 检查 | 柯达版 `shots/v20k/` | 富士版 `shots/v20f/` | 黑白版 `shots/v20m/` | 褐色版 `shots/v20s/` |
|---|---|---|---|---|
| 胶片页：六个选项、每款的标志和两行说明、关闭时那行内容标注（`<语言>_f01…f20`） | 九种语言走完（法文有一张“选第 1 项后”是灰屏，截图时机问题，同一屏在 `fr_w1` 里是好的） | 日、简中、俄、英走完 | 日、简中、英走完 | 英、简中、日走完；意、德、西只在丢键的一轮看到过（`shots/v20s_first_pass_it_de_es.png`） |
| INFO 页显示所选的名字（`en_i1…i6`） | 通过（英文；另有一套日文界面下的 `jp_i1…i6`） | 通过 | 通过 | 通过 |
| 关机再开机后选项不变（`pc0…pc5_before / _after`，六个选项逐个：选好、截图、关机、开机、再截图，逐像素比） | 六个都相同（另有法文界面下项目脚本的一轮 `fr_w1…w8`：四款、800T、黑白都“as before”） | 六个都相同 | 六个都相同 | 六个都相同 |
| 菜单八页、关于页（`en_p1…p8`、`en_q3_about`） | 简中、英：固件一行 XLAB20K，关于页 Kodok Edition | 英：XLAB20F，Fujifolm Edition | 英：XLAB20M，Mono Edition | 英：XLAB20S，Sepia Edition |
| 每行按 SET 再退回（`m9_emu_tabs.py rows`） | 走到第 2 页中断（丢键），没跑完 | 没跑 | 没跑 | 没跑 |

- 每张胶片页截图都用页标题和 XLAB 20 的同语言截图（`shots/v20/`）逐像素比过，文件名里的语言和画面一致（柯达版最初名字带 `en` 的一批其实是法文和日文界面，已改名或重拍）。
- 过程里的坑：12-24 下午电脑被别的程序占满（负载 30–180），项目的走查脚本会丢按键（开机后按 MENU 太早、弹出框里按键错位、切语言少按一下）；界面语言存在相机设置里，换固件不会变，不能假设升级后是英文。后来改成“先从屏幕读出语言、每步先恢复并核对干净状态、失败重来”的做法才跑通，那两个脚本在临时目录里，没进仓库。胶片风格的列表到底会回到第一项。
- “每行按 SET”没在这四版上跑完：这部分指令和 XLAB 20 相同（各版只换了名字、标志、说明和色彩数据），XLAB 20 上通过过。
- 成像（JPG 的颜色）模拟器不跑，四个版本的画面效果都没验证。

## XLAB 20 的结果（2026-12-23，`output/m9_v1216_promax13_xlab_v20.upd`，六款胶片风格 + 胶片页说明区 + 黑白单列一行）

包 SHA-256 `9f9c5329255e4b1950de67857000db9f5cc1b86cb98104d7de67223d6dcf3f92`（2026-12-23 晚把 5203、5213 换成 Pro 400H、X-TRA 400 之后的这一份；下面的核对是在这一份上重做的），门禁 PASS · L3，tests 97 项通过。在模拟器状态 `x20`（从 `demo19` 复制）里用相机自己的升级程序装入（`scripts/m9_emu_update.py --state x20`），“all updated partitions match”。截图 340 张在 `shots/v20/`，没有黑屏或整屏灰色的图。

| 检查 | 结果 |
| --- | --- |
| 胶片模拟页，九种语言各 20 张（`scripts/m9_emu_v20.py film`；一览 `shots/v20_film_langs.png`、`shots/v20_film_en.png`） | 四行；“胶片风格”弹窗六项（关闭、5207、5219、800T、Pro 400H、X-TRA 400）；弹窗开着时说明区左边 160 像素只有标志和名字（两款富士的名字放不下，只有标志），移到哪一项就换成哪一项；按 SET 后是完整说明（标志、名字、JPG 小框、两行）；九种语言的两行都放得下、没有缺字；每种语言走完后画面与开始时逐像素相同（设置都恢复了） |
| 黑白一行 | 关闭 / 黑白 / 褐色；黑白的标志是 HP5 的样子（ILFORT PLUS、HP5、400），褐色是 SEPIA。简体和繁体中文这一行是原厂的横排选择（三个词放得下一行时固件自己这样画），其余语言是弹窗 |
| 颗粒、日期 | 弹窗开着时说明区不重画，关掉后恢复 |
| INFO 页带每款风格（`m9_emu_v20.py info`；`shots/v20_info_power_en.png`） | 胶片图标后面依次显示 5207、5219、800T、Pro 400H、X-TRA 400；关闭后那一格恢复原样 |
| 每款风格和黑白各自关机再开（`m9_emu_v20.py power`） | 六次都是开机后胶片页与关机前逐像素相同。Pro 400H、X-TRA 400、5219 存的是值 1、3、4，上游原来会在开机读设置时把它们改成 5、5、2，那三条指令现在是空操作 |
| 黑白和饱和度（`m9_emu_v20.py mono`；`shots/v20_mono_en.png`） | 饱和度设“高” → 黑白开 → 色彩页仍显示“高” → 黑白开着时改成“中高” → 黑白关 → 饱和度是“中高”；褐色能选上、能关掉。饱和度弹窗只列五档 |
| 九种语言整套页面（`scripts/m9_emu_tabs.py --wb-list`，135 张；英文一览 `shots/v20_pages_en.png`） | 与 XLAB 19 的同名截图（`shots/v19/`）逐像素比：90 张相同；不同的 45 张只有五类，每类九种语言各一张——胶片页（四行加说明区）、饱和度弹窗（五档）、关于页（点阵 20）、第 8 页“固件”一行（XLAB 20）、第 7 页的日期时间 |

没有核对、模拟器也核对不了的：

- 四款风格和 800T 在照片上的样子、小图用的矩阵、颜色修正表。模拟器不跑成像和 JPEG 流程。
- 新代码和数据占用的几段原厂例程，在拍照和 JPEG 流程里会不会被原厂用到（静态分析说不会）。

没有重做的：每一行按 SET 的走查、快照模式、控制器询问次数、刷回官方 1.216（这些代码与 XLAB 19 相同）。

备注：

- 换款之前的那一份（六款全是电影胶片，SHA-256 `1d4871fc…c342`）在模拟器里做过同样一套核对，结果相同；它 18:32 写到过一张 SD 卡上。
- 更早那一版（三个选项，SHA-256 `635fd8e1…6daf`）核对时截到过两张整屏灰色的图（一张在走俄文时、之后发现相机已自动关机；一张在英文 `m5`）。前一张符合下面“自动关机”那条；后一张没有重现。后来两份各 340 张里都没有出现。
- `m9_emu_v20.py` 的 `popup()`：按 SET 后画面没变就再按一次，最多四次（按键偶尔会丢）。走查之前先开机并打开 MENU（`m9_emu_drive.py … on wait:4 menu wait:3`），再马上起脚本；相机 15 秒没人按键会自动关机。
- `m9_emu_v20.py` 的模式：`film`（可以跟几种语言）、`info`、`power`、`mono`。

## XLAB 19 的结果（2026-12-21，`output/m9_v1216_promax13_xlab_v19.upd`，关于页加二维码）

正式包 SHA-256 `d7200f1b…c4fd`。相对 XLAB 18：关于页多一个二维码（`https://xlabfilm.com/support/leica-m9`），画点阵的例程换成通用的 `dots`，`ie_num` 和“曝光设置”页的图标挪了位置。

| 检查 | 结果 |
| --- | --- |
| 相机自己的升级程序在 XLAB 17 之上装入（`shots/v19_update/`） | 升级完成；写进闪存的各分区都与包一致 |
| 关于页，九种语言（`shots/v19_q3_about_all.png`） | 九张都一样：左边二维码，右边“XLAB Version”、点阵 19、红线 |
| 扫码（`swift scripts/m9_qr_read.swift`，macOS Vision） | 九种语言的关于页截图各自读出 `https://xlabfilm.com/support/leica-m9`；简体中文那张缩小一半、再加模糊也读得出 |
| 九种语言整套页面（`shots/v19/`，135 张；八页一览 `shots/v19_pages.png`） | 没有黑屏；和 XLAB 18 的同名截图逐像素比：只有三类不同——关于页、第 8 页“固件”一行（XLAB 19）、第 7 页的日期时间。“曝光设置”页的图标（数据挪了位置）照常 |
| 白平衡每一项、色温设定、INFO 页带胶片设置（`shots/v19_wb/`，一览 `shots/v19_info_wb.png`） | 29 张与 XLAB 18 的同名截图逐像素相同（INFO 页的色温数字由挪了位置的 `ie_num` 取出）。“手动”要拍白，模拟器没有传感器，没有走 |
| 刷回官方 1.216（`shots/v19_rollback.png`） | 升级成功；各分区与官方包一致；能进原厂菜单（固件 1.216）和原厂 INFO 页 |

没有重做的（这些代码与 XLAB 17 相同，XLAB 17 做过）：每一行按 SET 的 34 张、按键走查、快照模式、控制器询问次数。

模拟器验证不了的：手机对着相机的真实屏幕能不能扫出来（屏幕 320×240，每格 4 像素）。

过程：第一版用的是临时网址 `xlabfilm.com/m9`（25×25 格的码，包 SHA `18d46a89…`），装进模拟器的中途机主给了正式网址，那次安装停掉了；网址变长要 29×29 格，关于页重排、重新登记、重新出包，再从 XLAB 17 的闪存和设置（`flash_v17.bin`、`nvram_after_v17_tests.bin`）装一遍。上表全部是正式包的结果，`18d46a89…` 那个包作废，没有留在 `output/`。

状态：`emu/work/x1/flash.bin` 现在是刷回后的官方 1.216（另存 `flash_stock_after_v19_rollback.bin` + `fis_…` + `nvram_…`）；XLAB 19 的闪存是 `flash_v19.bin` + `fis_v19.bin`，设置 `nvram_after_v19_tests.bin`。模拟器已停。

## XLAB 18 的结果（2026-12-20，`output/m9_v1216_promax13_xlab_v18.upd`，白平衡列表：日光、白炽灯在前，去掉“3100 K”）

正式包 SHA-256 `2e53ea0c…74a7`。相对 XLAB 17 的主控程序只有 46 个字节不同，全是数据（白平衡列表、关于页的版本数字）。

| 检查 | 结果 |
| --- | --- |
| 相机自己的升级程序在 XLAB 17 之上装入（`shots/v18_update/`） | 升级完成；写进闪存的 app、fpga、gui.ar、luts.ar、body、bf.ar 都与包一致 |
| 白平衡列表（`shots/v18_wb_list.png`，九种语言 `shots/v18_t_wb_list_all.png`） | 10 项：日光、白炽灯、色温设定、自动、荧光灯 1、荧光灯 2、闪光灯、阴天、阴影、手动；没有“3100 K”；打开时光标在当前项上，上下到头绕回 |
| 每一项选一次（`shots/v18_wb_set_rows.png`、`shots/v18_info_wb.png`） | 日光、白炽灯、荧光灯 1 / 2、闪光灯、阴天、阴影、自动：SET 菜单那一行和 INFO 页都显示对应的名字和图标。色温设定进编辑页，改成 11900 K 后 SET 行和 INFO 页显示 11900。“手动”要拍白，模拟器没有传感器，没有走 |
| INFO 页带胶片设置（同上两张） | 色温 + 800T + 颗粒 + ISO 2500 不压到 ISO 点阵；自动 ISO、手动曝光（自动 ISO 时三个符号不亮）照常 |
| 九种语言整套页面（`shots/v18/`，135 张） | 没有黑屏；和 XLAB 17 的同名截图逐像素比：只有四类不同——白平衡列表、关于页（点阵 18）、第 8 页“固件”一行（XLAB 18）、第 7 页的时间 |
| 刷回官方 1.216（`shots/v18_rollback.png`） | 升级成功；各分区与官方包一致；能进原厂菜单（固件 1.216）和原厂 INFO 页 |

没有重做的（程序代码与 XLAB 17 逐字节相同，XLAB 17 做过）：每一行按 SET 的 34 张、按键走查、快照模式、控制器询问次数。

过程里出的一次错：第一遍跑 `m9_emu_v17.py --xlab 18` 是在开机后 2 秒就开始的，有一次 SET 键没被相机收到，脚本照旧数着按键往下按，结果改的是“照片格式”“包围曝光”几行，白平衡一直是自动。看截图发现的；那一遍的截图挪到 `shots/v18_wb_bad/`，设置恢复成测试前的（`nvram_after_v17_tests.bin`），脚本改成每一步都读屏（SET 菜单的光标在不在第一行、列表开没开、选完关没关），不对就停；上表是重跑的结果。

不是这一版带来的现象：西文“Fluorescente 2”、俄文“Автоматический”在弹窗里折成两行，法文“Réglage Kelvin”右边被切掉一点（原厂文字加上游的弹窗宽度，XLAB 16 / 17 里也是）。

状态：`emu/work/x1/flash.bin` 现在是刷回后的官方 1.216（另存 `flash_stock_after_v18_rollback.bin` + `fis_…` + `nvram_…`）；XLAB 18 的闪存是 `flash_v18.bin` + `fis_v18.bin`，设置 `nvram_after_v18_tests.bin`；出错那一遍留下的设置存为 `nvram_after_bad_walk_v18.bin`。模拟器已停。

## XLAB 17 的结果（2026-12-20，`output/m9_v1216_promax13_xlab_v17.upd`，页图标 + 新关于页 + 白平衡列表 + INFO 图标）

正式包 SHA-256 `0c19c56d…9306`。下面每一项都是在这个包的字节上做的（开发包最后一版与正式包逐字节相同；“存预设再调出”一项是在那一版开发包上做的）。

| 检查 | 结果 |
| --- | --- |
| 相机自己的升级程序从官方 1.216 装入（`shots/v17_update/`） | 升级完成（153 秒）；写进闪存的 app、fpga、gui.ar、luts.ar、body、bf.ar 都与包一致 |
| 八页的标题和图标（`shots/v17_titles.png`，九种语言每页 `shots/v17_p1_all.png` … `v17_p8_all.png`） | 每页标题前有图标；简繁中文四个字；九种语言的标题都在页标左边放得下；各页的行与 XLAB 16 相同 |
| 每一行按 SET（`shots/v17_rows.png`，34 张）、按键（`shots/v17_keys.png`） | 都打开各自的编辑方式，MENU 回到原页原行；左右换页到头绕回、首行按上到末行、拨轮、关菜单再开回原页原行、弹窗开着时左右键归弹窗，都与 XLAB 16 相同（脚本逐次读屏核对） |
| 关于页（`shots/v17_q3_about_all.png`） | 字标、Leica M9、细线、XLAB Version、点阵 17、红线；九种语言相同（没有要翻译的字）；MENU 返回 |
| 白平衡列表（`shots/v17_wb_list.png`，九种语言 `shots/v17_t_wb_list_all.png`） | 11 项：日光、3100 K、色温设定、自动、白炽灯、荧光灯 1、荧光灯 2、闪光灯、阴天、阴影、手动；打开时光标在当前项上，上下到头绕回 |
| 每一项选一次（`shots/v17_wb_set_rows.png`、`shots/v17_info_wb.png`） | SET 菜单那一行和 INFO 页都显示对应的图标；“3100 K”：SET 行是 K 图标 + 3100 K，INFO 页是 K 3100，色温编辑里是 3100 K。“手动”会进原厂的“将相机对准白色表面拍摄”提示，模拟器没有传感器拍不了，只能断电；重开后白平衡是手动，INFO 页显示手动图标 |
| “3100 K”存的是什么 | INFO 页读设置得到的是“色温设定”+ 3100 K；关机重开后仍是。选完之后 SET 菜单没关时再开列表，红点在“3100 K”；关掉 SET 菜单再开，红点在“色温设定”。存进用户预设 1、改成日光、再调出预设 1：回到色温 3100 K |
| INFO 页带胶片设置（`shots/v17_info_film.png`） | 色温 12800 + 800T + 颗粒 + ISO 2500（最宽的一行）不压到 ISO 点阵；自动 ISO（点阵 Auto）也不压；胶片和颗粒关掉后图标消失 |
| INFO 页曝光指示（`shots/v17_info_states.png`） | A 档无符号；手动 平衡 ●、欠曝 ▶、过曝 ◀；3 秒询问控制器：手动 14 次，A 档 0 次，关页 0 次。手动 + 自动 ISO 时三个符号都不亮，这是 XLAB 12 起的设计 |
| 快照模式（`shots/v17_snap/`） | MENU 只剩三页（色彩设置、显示存储、相机设置），图标正确；INFO 页显示自动白平衡图标；退出后八页恢复 |
| 刷回官方 1.216（`shots/v17_rollback.png`） | 升级成功（163 秒）；各分区与官方包一致；能进原厂菜单（固件 1.216）和原厂 INFO 页 |

新脚本：`python3 scripts/m9_emu_v17.py --mcu-info 文件 --out 目录`（白平衡各项、色温编辑、胶片设置、ISO；起点：没有菜单开着、白平衡自动、胶片和颗粒关闭、ISO 160）。`m9_emu_tabs.py` 的 `langs` 加了 `--wb-list`（多拍一张白平衡列表）。

过程里发现并改掉的：
- 第一版开发包一开 MENU 就死机：32 位的表放在了不是 4 的倍数的地址上（旧关于页绘制例程空出来的那一段从 0xa5756 起），这颗处理器读这样的地址会异常（日志 `EXCEPTION 0x24 … 0xCA902`）。改成按绝对地址对齐，脚本和测试都加了断言。
- INFO 页第一版把“3100 K”连单位一起写，色温 + 胶片 + 颗粒 + 四位数 ISO 时颗粒图标碰到 ISO 点阵；改成只写数字（图标本身是 K），间距收紧。

不是这一版带来的现象（记录备查）：白平衡列表里法文 Réglage Kelvin 右边被弹窗边缘切掉一点、俄文 Автоматический 折成两行，XLAB 16 里也是（原厂文字加上游的弹窗宽度）。

状态：`emu/work/x1/flash.bin` 现在是刷回后的官方 1.216（另存 `flash_stock_after_v17_rollback.bin` + `fis_stock_after_v17_rollback.bin` + `nvram_stock_after_v17_rollback.bin`）；XLAB 17 的闪存是 `flash_v17.bin` + `fis_v17.bin`，设置 `nvram_after_v17_tests.bin`；测试前的是 `flash_stock_before_v17.bin` + `fis_stock_before_v17.bin`。XLAB 16 的旧白平衡列表截图挪到了 `shots/v16_wb_before/`。模拟器已停。

## XLAB 16 的结果（2026-12-20，`output/m9_v1216_promax13_xlab_v16.upd`，菜单分类页 + XLAB FILM 关于页）

正式包 SHA-256 `f197316e…6220`。下面每一项都是在这个包上做的（之前两版开发包的截图已删）。

| 检查 | 结果 |
| --- | --- |
| 相机自己的升级程序从官方 1.216 装入（`shots/v16_update/`） | 升级完成；写进闪存的 app、fpga、gui.ar、luts.ar、body、bf.ar 都与包一致 |
| 八页（`shots/v16_pages.png`，九种语言 `shots/v16_p1_all.png` … `v16_p8_all.png`） | 色彩 6 行、画质设置 4、胶片模拟 3（带“只影响 JPG”一行）、曝光 5、拍摄 4、显示与存储 6、相机 5、维护 4；标题栏左边页名、右边八格里当前页是红的；别的页的行不出现 |
| 按键（`shots/v16/zh_s_k*.png`） | 第 1 页按左到第 8 页、第 8 页按右回第 1 页；首行按上到末行；拨轮 +1 / −1 下移 / 上移一行；关菜单再开回到原页原行；断电重开回第 1 页；弹窗开着时按右只在弹窗里动，不换页 |
| 每一行按 SET（`shots/v16/zh_s_set_p*r*.png`，34 张） | 都打开各自的编辑方式（弹窗、行内两三项、白平衡偏移面板、确认页、关于页），按 MENU 回到原页原行（脚本逐次读屏核对） |
| 关于页（`shots/v16_about_all.png`） | XLAB FILM 字标、Leica M9 · XLAB Version、开源免费 · 非官方固件；作者 XLAB FILM；网站 xlabfilm.com；九种语言的小标题都译了；MENU 返回 |
| 快照模式（`shots/v16_snapshot.png`、`shots/v16_snap/`） | 只剩有可见行的三页：色彩（饱和度）、显示与存储（格式化 SD 卡）、相机（日期、时间、语言），左右键在这三页间绕；胶片页被隐藏（与上游一致）；退出快照模式后八页恢复 |
| 九种语言（`shots/v16/`，每种 14 张：八页、饱和度和反差弹窗、关于页、坏点提示、INFO 页、SET 菜单；汇总 `shots/v16_*_all.png`） | 换语言后停在“相机”页“语言”一行；页名都在页标左边放得下；法、意、西四条收短的行名不再折行 |
| INFO 页和曝光指示（`shots/v16_info_states.png`） | 点阵四行；A 档无符号；手动 平衡 ●、欠曝 ▶、过曝 ◀；3 秒询问控制器：手动 8 次，A 档 0 次，关页 0 次 |
| 刷回官方 1.216（`shots/v16_rollback.png`） | 升级成功；各分区与官方包一致；能进原厂菜单（固件 1.216）和原厂 INFO 页 |

走分类页用 `python3 scripts/m9_emu_tabs.py --lang 当前语言 --out 目录 langs en de … | rows | keys`（起点：MENU 开着）。它每按一次键都从屏幕读回“哪一格页标是红的、光标在第几行”，不对就停。头一次走到意大利文时停过一次：换页重画的中间帧被当成了结果，屏幕本身是对的；脚本改成遇到读不出页标的帧就再看几次。

过程里发现并改掉的两件事：第一版分类页在快照模式下仍能进胶片页（上游是进不去的），已让胶片页的三行跟随“固件”一行的显隐；法文 Nettoyage capteur、意文 Luminosità Monitor、西文 Detección objetivo、Control d. carpetas 在 v1.3 字体下折成两行（XLAB 15 里也是），已收短。

状态：`emu/work/x1/flash.bin` 现在是刷回后的官方 1.216（另存 `flash_stock_after_v16_rollback.bin`）；XLAB 16 的闪存是 `flash_v16.bin` + `fis_v16.bin`，测试前的是 `flash_stock_before_v16.bin` + `fis_stock_before_v16.bin`，设置是 `nvram_before_v16.bin` / `nvram_after_v16_tests.bin`。模拟器已停。

## XLAB 15 的结果（2026-12-20，`output/m9_v1216_promax13_xlab_v15.upd`，基于上游 Pro Max v1.3）

| 检查 | 结果 |
| --- | --- |
| 相机自己的升级程序从官方 1.216 装入 XLAB 15（`shots/v15_update/`、`v15_update3/`） | 六个组件都返回 0；写进闪存的 app、fpga、gui.ar、luts.ar（v1.3 的 4365920 字节）、body、bf.ar 都与包一致 |
| 主菜单（`shots/v15/menu_p*.png`） | 31 行五组，画质组 饱和度、反差、锐度、画质设置 ▶、胶片模拟 ▶；没有“INFO 页布局”；固件行显示 XLAB 15 ▶ |
| 两个子页（`shots/v15_langs/*_6a_subpage3.png`、`*_6b_subpage4.png`） | 九种语言都能进；左键退出后光标回到原来那一行（脚本逐次核对）；单独计时每次进出约 2.5 秒 |
| 九种语言（`shots/v15_langs/`，126 张） | 用的是改字前的一版；按截图改了德文 Datumsaufdruck、西文 Simul. película、日文 JPG のみ・DNG そのまま，这三处在正式包上重拍（`shots/v15_fix/final_*`、`de_*`、`es_*`）。固件说明页（上游的“关于”）正常 |
| INFO 页和曝光指示（`shots/v15_info_states.png`） | 点阵四行版式；A 档无符号；手动 平衡 ●、欠曝 ▶、过曝 ◀；3 秒询问控制器：手动 11 次，A 档 0 次，关页 0 次（曝光指示第二段换了地址，照常工作） |
| 刷回官方 1.216（`shots/v15_rollback.png`） | 升级完成；各分区与官方包一致；能进原厂菜单和原厂 INFO 页 |

走语言用 `python3 scripts/m9_emu_langs.py --layout groups13 …`（31 行，带子页进出）；INFO 页测光用 `python3 scripts/m9_emu_info_states.py --mcu-info 文件 …`（模拟器要带 `M9_MCU_INFO`、`M9_MCU_LOG=1` 启动）。头一次走语言时有两段各 8–13 分钟的停顿，单独计时复现不出来，开了防睡眠后其余七种语言各约 3 分钟。

状态：`emu/work/x1/flash.bin` 现在是刷回后的官方 1.216（另存 `flash_stock_after_v15_rollback.bin`）；XLAB 15 的闪存是 `flash_v15.bin` + `fis_v15.bin`，测试前的是 `flash_stock_before_v15.bin` + `fis_stock_before_v15.bin`。

## XLAB 14 的结果（2026-12-14，`output/m9_v1216_promax12_xlab_v14.upd`，改用上游 Pro Max v1.2、取消胶片风格）

| 检查 | 结果 |
| --- | --- |
| 相机自己的升级程序从官方 1.216 装入 XLAB 14（`shots/v14_update/`） | 升级完成；写进闪存的 app、fpga、gui.ar、luts.ar、body、bf.ar 都与包一致（luts.ar 就是上游 v1.2 的色彩数据，XLAB 没改） |
| 34 行逐行打开（`shots/v14_items_opened_1..3.png`、`v14_items_rows_*.png`） | 顺序是五组（存储卡与维护在相机设置前面）；每一行弹出的都是它自己的选项或页面；反差只剩 低 / 中低 / 标准 / 中高 / 高；暗部高光细节是 关闭 / 开启 / 开启 2x；JPEG 高画质在 DNG 压缩后面；没有“INFO 页自定义”一行；固件行显示 XLAB 14 |
| 只拍 DNG（`shots/v14_dng_only.png`） | 饱和度、反差、锐度、色彩空间四行变灰且打不开，改回 JPG 后恢复（JPEG 高画质这一行是上游自己的，不变灰，和上游一样） |
| 拔卡 / 插卡（`shots/v14_card.png`） | 文件夹管理、格式化 SD 卡两行表现和 XLAB 13 一样（模拟器里拔卡不变灰，验证不了变灰本身） |
| INFO 页和曝光指示（`shots/v14_info_states.png`） | 点阵四行版式；A 档无符号；手动档平衡 ●、欠曝 ▶、过曝 ◀；3 秒内询问控制器：手动 10 次，A 档 0 次，关页 0 次 |
| 九种语言（`shots/v14/`、`v14_5_contrast_popup_all.png`、`v14_3_pixmap_prompt_all.png`、`v14_2_firmware_all.png`、`v14_8_page14_all.png`） | 108 张和 XLAB 13 逐张比：INFO 页、SET 菜单 18 张完全相同；其余的差别是菜单顺序、反差去掉胶片名、坏点检测的新提示（盖镜头盖、ISO 400、1/30）和滚动条。新提示九种语言都在框内 |
| 新行和新选项的九种语言（`shots/v14_jpeg_all.png`、`v14_tone_all.png`） | JPEG 高画质一行和暗部高光细节的“开启 2x”选项，九种语言都显示完整、没有截断 |
| 刷回官方 1.216（`shots/v14_rollback.png`） | 升级完成；各分区与官方包一致；能开机进官方菜单、官方 INFO 页和 SET 菜单 |

实机（用户报告 2026-12-14）：已刷进相机，固件显示 XLAB 14，功能正常。

走语言时用 `python3 scripts/m9_emu_langs.py --layout groups12 …`（XLAB 14 起，34 行）。模拟器里没有照片，回放信息页的三个新标题（直方图、曝光 · 文件、拍摄）看不到，只做了门禁的宽度检查。

## XLAB 13 的结果（2026-12-14，`output/m9_v1216_promax_xlab_v13.upd`，主菜单分成五组）

| 检查 | 结果 |
| --- | --- |
| 相机自己的升级程序装入 XLAB 13 | 写进闪存的各分区与包一致 |
| 33 行逐行打开（`shots/v13_items_opened_1..3.png`） | 顺序是五组；每一行弹出的选项或页面都是它自己的；“固件”一行显示 XLAB 13 |
| 只拍 DNG（`shots/v13_dng_only.png`） | 锐度、饱和度、反差、色彩空间四行变灰且打不开；改回 JPG 后恢复。这四行是原厂代码按设置编号在表的前 31 项里找的 |
| 拔卡 / 插卡（`shots/v13_card.png`，对照 `shots/v12ctl_card.png`） | 文件夹管理、格式化 SD 卡两行前后表现一致。模拟器里拔卡后这两行不变灰、仍能打开，旧顺序的 XLAB v8 也是这样，所以这一条模拟器只能说明“重排前后一样” |
| 九种语言（`shots/v13_menu_all.png`、`shots/v13/`） | 菜单顺序一致。108 张里像素映射提示页 9 张与 XLAB 12 逐像素相同；其余的差别只有菜单顺序、版本数字，以及模拟器当时的拨盘（A / 手动）和光标位置 |
| INFO 页和曝光指示（`shots/v13_info_states.png`） | A 档无符号；手动档平衡 ●、欠曝 ▶、过曝 ◀；3 秒内查询控制器：手动 13 次，A 档 0 次，关页 0 次 |
| 刷回官方 1.216（`shots/v13_rollback.png`） | 各分区与官方包一致；官方菜单、INFO、SET 可用 |

走语言时要告诉脚本菜单是哪种顺序：`python3 scripts/m9_emu_langs.py --layout groups …`（XLAB 13 起）；不写就是 Pro Max 原来的顺序。

状态文件的一个坑：`flash.bin` 要和同目录的 `fis.bin` 一起看。升级程序把新程序写进备用槽、再改分区目录，`app` / `app~` 的地址每升一次对调一次；单独留下的 `flash_vNN.bin` 配上别的时候的 `fis.bin` 启动，起来的可能是备用槽里更早的版本。

## XLAB 12 的结果（2026-12-14，`output/m9_v1216_promax_xlab_v12.upd`，手动曝光时的曝光指示）

假控制器的测光值由 `M9_MCU_INFO` 指向的文件给出（见上面“假控制器的测光回答”）。

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 从 XLAB 11 的闪存升级到 XLAB 12 | 相机自己的升级程序完成，闪存各分区与包一致 | `shots/v12/m9_v1216_promax_xlab_v12_*.png` |
| 五种状态（手动、ISO 160、1/125 秒；页面开着不按键，只改“测到的亮度”） | 依次 ●、▶、▶●、●◀、◀；门槛 ±1/4 档、±3/4 档 | `shots/v12_states.png` |
| 其他快门 | 1/4000 过曝 ◀（不和快门数相撞）、8 秒欠曝 ▶；B 门不画；A 模式不画，页面与 XLAB 11 逐像素相同 | `shots/v12_states.png`、`shots/v12/39_info_A_auto.png` |
| ISO | 同一亮度下 ISO 改成 1600 显示 ◀；自动 ISO 三个都不亮，3 秒内询问控制器 0 次；改回 160 恢复 | `shots/v12/35_*.png`、`38_*.png`、`41_*.png` |
| 询问控制器的时机 | 手动 + 页面开着：3 秒 13–14 次；A 模式、页面关闭：0 次。开发版上：按住 ISO 键、进菜单时 0 次，回到页面后恢复 | `sim.log` 里的 `mcu command 33`（要 `M9_MCU_LOG=1`） |
| 页面开着关机再开机 | 正常开机，INFO 页正常，指示恢复 | `shots/v12/51_info_after_power_cycle.png` |
| 页面开着按快门（开发版） | 发给控制器的命令序列与 XLAB 11 相同；之后模拟器屏幕变黑、INFO 不再打开，XLAB 11 也一样（模拟器的限制） | — |
| 九种语言（手动 + ISO 160） | INFO 页都有指示，固件行显示 XLAB 12 | `shots/v12_info_all.png`、`shots/v12_firmware_all.png`，原图在 `shots/v12/` |
| 其余页面 | 与 XLAB 11 的截图逐张比较：108 张里 63 张完全相同，不同的 45 张是固件行 / 语言页 / 菜单末页（版本数字）、日期时间页（时钟；简体中文那张 XLAB 11 截的位置差一行）、INFO 页（这次手动 + ISO 160，XLAB 11 那次 A + 自动 ISO） | `shots/v11/` 对 `shots/v12/` |
| 从 XLAB 12 刷回官方 1.216 | 升级完成，各分区与官方包一致，能进原厂菜单和原厂 INFO 页 | `shots/v12_rollback.png` |

模拟器做不到的：回放和消息框盖在 INFO 页上的情形（没有照片，出不来）；控制器是假的，实机上控制器在手动模式、不半按快门时是否一直更新测光值，只能上相机看。
模拟器状态：`emu/work/x1/flash.bin` 现在是刷回后的官方 1.216；XLAB 12 的闪存是 `flash_v12.bin`。

## XLAB 11 的结果（2026-12-13，`output/m9_v1216_promax_xlab_v11.upd`，自动 ISO 显示点阵 Auto）

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 从 v10 的闪存升级到 XLAB 11 | 相机自己的升级程序完成，闪存各分区与包一致 | `shots/v11/m9_v1216_promax_xlab_v11_*.png` |
| INFO 页随 ISO 键变化 | 依次显示 160、Auto（点阵）、80、2500、Auto；俄文界面，固件原本给的是“Авто” | `shots/v11_iso_sequence.png` |
| 九种语言（选着自动 ISO） | INFO 页都显示点阵 Auto，其余和 v10 一样；固件行显示 XLAB 11 | `shots/v11_info_all.png`、`shots/v11_firmware_all.png`，原图在 `shots/v11/` |
| 其余页面 | 其余页面与 v10 的截图逐像素比较：108 张里 63 张完全相同，不同的 45 张是固件行 / 语言页 / 菜单末页（版本文字的一个数字）、日期时间页（时钟）、INFO 页（只有 ISO 那一行）；俄文有一张截图第一遍没截到弹窗，重走后与 v10 相同 | `shots/v10/` 对 `shots/v11/` |
| 极端数值 | 测试值写成 Auto / 自动 / Авто 都显示点阵 Auto；低电量、没插卡、剩余大于总量、长镜头名照常 | `shots/v11_edge_cases.png` |
| 从 XLAB 11 刷回官方 1.216 | 升级完成，各分区与官方包一致，能开机进原厂菜单和原厂 INFO 页 | `shots/v11_rollback.png` |

## v10 的结果（2026-12-13，`output/m9_v1216_promax_xlab_v10.upd`，INFO 页四行点阵版式）

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 从 v8 的闪存升级到 v10 | 相机自己的升级程序完成，闪存各分区与包一致 | `shots/v10/m9_v1216_promax_xlab_v10_*.png` |
| 九种语言 | INFO 页版式一致、无截断；简体 / 繁体标题是“快门”“剩余张数”；固件行显示 XLAB 10 | `shots/v10_info_all.png`、`shots/v10_firmware_all.png`，原图在 `shots/v10/` |
| 其余页面 | 其余页面与 v8 的截图逐像素比较：108 张里 63 张完全相同，不同的 45 张是固件行 / 语言页 / 菜单末页（版本文字）、日期时间页（时钟）、INFO 页（繁体有两张菜单页第一遍走位差了一行，重走后与 v8 相同） | `shots/v8/` 对 `shots/v10/` |
| 极端数值 | 电量 15%（红）/ 0% / 100%；卡快满（红）、没插卡（`---`）、剩余大于总量（条画满）；1/4000、8s、1.5s、Bulb；ISO 80 / 2500 / 自动；长镜头名改用系统字体 | `shots/v10_edge_cases.png` |
| 从 v10 刷回官方 1.216 | 升级完成，各分区与官方包一致，能开机进原厂菜单和原厂 INFO 页 | `shots/v10_rollback.png` |

“极端数值”用的是模拟器专用的测试版本（`m9_info_dots.code("4", test=…)`，不经过升级，门禁拒绝）。设计过程的截图在 `shots/v10_dev/` 和
`shots/v10_designs*.png`（含曝光指示的示意图，那不是 v10 的功能）。模拟器给不了的：回放和回放时按 INFO、有编码的镜头名、电量和卡容量的真实变化。

## v9 的结果（2026-12-13，`output/m9_v1216_promax_xlab_v9.upd`，INFO 页格子版式）

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 从 v8 的闪存升级到 v9 | 相机自己的升级程序完成，闪存各分区与包一致 | `shots/v9/m9_v1216_promax_xlab_v9_*.png` |
| INFO 页随 ISO 键变化 | 按住 ISO 键改设置，松开后 INFO 页重画，依次显示 ISO 160、200、400、250、自动 | `shots/v9_iso_sequence.png` |
| 九种语言 | 版式一致、无截断；“自动”和没编码镜头的文字各语言有译文；德法意西俄只显示张数（单位词条本来是空白）；固件行显示 XLAB v9 | `shots/v9_info_all.png`、`shots/v9_firmware_all.png`，原图在 `shots/v9/` |
| 其余页面 | 与 v8 的截图逐像素比较：108 张里 63 张完全相同，不同的 45 张是固件行 / 语言页 / 菜单末页（版本数字）、日期时间页（时钟）、INFO 页 | `shots/v8/` 对 `shots/v9/` |
| 极端数值 | 电量 55% / 15%（红）/ 0%；卡半满、快满（红）、剩余大于总量（按总量显示）、没插卡（`---`）；47 字节的镜头名折成三行 | `shots/v9_edge_cases.png` |
| 从 v9 刷回官方 1.216 | 升级完成，各分区与官方包一致，能开机进原厂菜单和原厂 INFO 页 | `shots/v9_rollback.png` |

“极端数值”那一行用的是**模拟器专用的测试版本**：`scripts/m9_info_grid.py` 的 `code(test=…)` 把电量、卡容量、张数、镜头名换成固定值，用 `emu/mkflash.py` 直接生成闪存启动（不经过升级）。这种版本过不了门禁，也不会写卡；其中三张截图来自最后两处小改动（单位为空白时不追加、镜头文字经翻译函数）之前的代码，版式相同。正式的 v9 用的是真实数据。

模拟器给不了的：回放和回放时按 INFO、有编码的镜头名、电量和卡容量的真实变化。

看图时注意到、但不是 v7 引入的：繁体界面“白平衡偏移”的值是简体“关闭”；法 / 意 / 西 / 俄个别原厂长标签折成两行。

`shots/explore/`、`shots/exp/` 是搭建和试验阶段的截图（含已作废的 v2 和试验包），只作过程记录。
`third_party/leica-m9-lijianle/emu/work/x1/` 现在是官方 1.216 的闪存（2026-12-13 从 XLAB 11 刷回）；`flash_v7.bin` … `flash_v11.bin` 是各版本的闪存备份，`nvram_before_v11.bin` 是 XLAB 11 测试前的设置；`nvram_before_v10.bin` 是 v10 测试前的设置；`nvram_before_v8.bin` / `nvram_before_v9.bin` 是测试前的设置。`emu/work/g1/` 是 INFO 页测试版本用的另一份状态。

## 支持页的 3D 相机（2026-12-21）

支持页上的相机是用两张产品照（正面、背面）生成的模型，不是实物扫描。素材和中间结果在 `output/web_support/m9_3d/`，给网站用的文件在 `output/web_support/media3d/`。

1. 两张照片各放在同样留白的白底方图上（`m9_back_square.png`、`m9_front_square.png`），用 Tripo 的图片放大做成 4096×4096（`tripo/back_upscaled.jpg`、`tripo/front_upscaled.jpg`）。
2. Tripo HD v3.5 多视图（正面 + 背面）生成，几何 detailed、贴图 4K，导出 GLB（meshopt 压缩）：`tripo/m9_tripo35_mv_4k_meshopt.glb`，235,582 个三角面。试过 150 万面加 Texture 4.0（`tripo/m9_tripo35_mv_1500k_4k_meshopt.glb`，13 MB）：轮廓没有明显更好，贴图上的字反而更乱，没用。8K 贴图这个账号的套餐不含。
3. 生成的贴图会写错字（SET 成了 OET），表面也不如实物平。所以页面不用模型自己的背面和正面颜色，改用照片：`scripts/m9_web_model.py` 把背面照片按几条竖带挪到模型上各部件的位置（模型中段比照片窄 1–2%，对照表 `ALIGN` 是量出来的），正面照片本来就对得上（只低 3/901）。页面的着色器按表面朝向把两张“皮”贴上去，并把这两面的法线换成正对方向；其余面的法线里接近坐标轴的分量拉到轴上，平面就按平面受光。
4. 同一个脚本把 GLB 里的三张贴图缩小重新编码（几何一个字节不动），并从背面照片抠出静态版用的图。

```
python3 scripts/m9_web_model.py --glb output/web_support/m9_3d/tripo/m9_tripo35_mv_4k_meshopt.glb \
    --back output/web_support/m9_3d/tripo/back_upscaled.jpg --cut output/web_support/m9_3d/m9_back_cut_full.png \
    --front output/web_support/m9_3d/tripo/front_upscaled.jpg --front-cut output/web_support/m9_3d/m9_front_cut_full.png \
    --out output/web_support/media3d --version 1
```

出来的文件复制到网站的 `frontend/public/support-media/leica-m9/`。换模型或照片时把 `--version` 加一（文件名带版本号，站点缓存按文件名留几小时），并改 `frontend/src/support/m9Body.js` 的 `BODY_FILES`；换了模型还要重量屏幕和按键的位置（`MODEL`）以及 `ALIGN`，每次生成的位置都不一样。本机没有 Blender、gltfpack，Python 没有 numpy，脚本只用 PIL。

## 支持页的原厂对比图（2026-12-21）

支持页有一块“和原厂 1.216 对比”：同一块屏幕，左边官方 1.216，右边 XLAB 17，中间的分隔线可以拖。四组：菜单、INFO 页、白平衡列表、固件版本页，中英各一套。

- 官方 1.216 的屏幕在 `shots/stock_compare/`（`{zh,en}_{menu,info,wb,firmware,set}.png`），是在模拟器里跑官方 1.216 截的。截英文时把模拟器的语言切到英文再切回简体；截完后 `emu/work/x1/` 的 `flash.bin`、`nvram.bin` 和 `flash_stock_after_v19_rollback.bin`、`nvram_stock_after_v19_rollback.bin` 逐字节相同。
- XLAB 17 的屏幕用演示录像那一遍的画面：`demo/xlab17/<语言>/` 的 002（菜单）、029（INFO 页）、022（白平衡列表）、042（关于页）。
- `scripts/m9_web_compare.py` 把这 16 张做成 640×480 的调色板 PNG，放到 `output/web_support/media/`，文件名 `m9-compare-1-<语言>-<组>-<stock|xlab>.png`；再复制到网站的 `frontend/public/support-media/leica-m9/`。换图时把文件名里的版本号加一，并改网站 `M9Compare.jsx` 的 `COMPARE_VERSION`。
- 中文白平衡列表第一次没打开，要重开模拟器并用 `set wait:2 set`。

## 支持页的开场静帧和界面墙（2026-12-21）

- 开场静帧：支持页第一眼看到的相机是 3D 机身自己渲染的一张图，这样 3D 接手时位置和样子都不变。做法：网站开发服务器开着，浏览器打开支持页，在控制台运行 `await window.__m9Stage.still(4800)` 得到一张 4800 像素宽、透明底的 PNG（只在开发构建里有这个入口），存为 `emu_lab/web_still/m9-open-<版本>-4800.png`；`scripts/m9_web_still.py <那张图>` 缩成 2400 和 1400 宽的 WebP 放到 `output/web_support/media/`，再复制到网站的 `frontend/public/support-media/leica-m9/`。模型、贴图或开场姿态（网站 `m9Body.js` 的 `STILL`）变了就要重做，并把文件名里的版本号加一（`m9Body.js` 的 `BODY_FILES.still`、`stillLarge`）。
- 界面墙：`scripts/m9_web_wall.py` 把 `shots/v17/` 里九种语言的菜单第一页（`p1`）和 INFO 页（`r_info`）各拼成一条 320×2224 的长图 `m9-wall-1-{a,b}.png`，放到同一处。换固件版本时改脚本里的截图目录并把版本号加一（网站 `leicaM9Firmware.js` 的 `WALL`）。
