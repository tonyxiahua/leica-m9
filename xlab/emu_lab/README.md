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
