# 胶片数据的来源和许可

这个目录里的胶片风格数据和仓库里的代码不是同一种许可。

## vision3.json、fuji.json、kodak.json、looks.json、lab.json：CC BY-SA 4.0

这五个文件由 **spektrafilm** 的胶片数据推导出来，是它的直接衍生作品，沿用同一许可：

- 原作：spektrafilm profiles，作者 Andrea Volpato，<https://github.com/andreavolpato/spektrafilm>（`src/spektrafilm/data/profiles`）。这些 profile 是从柯达、富士公开的数据表数字化得到的。
- 许可：Creative Commons Attribution-ShareAlike 4.0 International（CC BY-SA 4.0），<https://creativecommons.org/licenses/by-sa/4.0/>。原作者的许可说明全文在 [../film_reference/SPEKTRAFILM_LICENSE.txt](../film_reference/SPEKTRAFILM_LICENSE.txt)。
- 做了什么改动：`scripts/m9_film_looks.py` 按 spektrafilm 的处理顺序（胶片曝光、显影、印片或直接观看）用纯 Python 重新实现了一条简化的链，简化之处列在该脚本和各 JSON 的 `simplifications` 里；`scripts/m9_vision3.py`、`m9_fuji.py`、`m9_kodak.py` 再把结果拟合成 Leica M9 固件能存的形式（两个 3×3 矩阵、一张 2048 点的影调表、一张 9×13×13 的颜色修正表）。这不是 spektrafilm 本身，结果和它的输出不相同。
- `lab.json`（XLAB 21）是 `vision3.json`、`fuji.json`、`kodak.json` 的再衍生：`scripts/m9_lab_variants.py` 在每款上加了一层冲扫店的调子（对比、黑位、色调、饱和度；参数是本项目定的，不来自 spektrafilm），并把颜色收在 RGB 范围内。
- 再分发：可以复制、修改、再发布这五个文件和由它们得到的数据，条件是署名原作者、注明改动、并以 CC BY-SA 4.0 发布。
- XLAB 20、XLAB 21 各版本的升级文件里，四款胶片风格的色彩数据由这些文件写入，同样适用以上署名和许可。

## bw.json

黑白版和褐色版的数据直接从厂商数据表读出（Kodak F-4017 TRI-X 400 / 400TX 的特性曲线、光谱灵敏度和冲洗时间表；Ilford MULTIGRADE RC 相纸的技术资料），没有用第三方的 profile。推导在 `scripts/m9_bw.py`，按仓库的 MIT 许可。

## 800T

五个风格位里的 800T 不在这个目录里：它是上游 Pro Max v1.3 自带的数据，XLAB 没有改动。上游文档写的来源是“CineStill 800T 印在 Vision 2383 上”，没有注明数据出处和许可；以上游仓库的说明为准。

## 名称

胶片名称（Portra、Ektar、Gold、Vision3、Tri-X、Pro 400H、Superia X-TRA、Velvia、C200、CineStill 等）是各自厂商的商标，这里只用来说明数据对应哪一款胶片。本项目和这些厂商没有关系；相机界面里的标志用的是自造的名字。
