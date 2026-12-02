# V2 与 Dock 的嘉立创 EDA 修复及验证

## 交付状态

- **V2 原在线 PCB1**已应用同网实心铜皮和 J2 四个底面钢网窗口。完整 DRC 检查 141 项，0 错误、0 警告。Ctrl+S 显示保存成功。工程保持打开。
- **V2 本地制造校核版**另修正圆角、钢网、阻焊和丝印。实际成铜采用 KiCad 已验证的填充几何。按交付路径重新打开，严格 DRC 为 0 错误、0 警告。
- **Dock** 已保存并复开用户指定路径的文件夹工程。两个原生 GND 铜区重铺后，严格 DRC 为 0 错误、0 警告。
- KiCad 10.0.8 对两块原板复跑均为 **0 违规、0 未连接**。30 个 KiCad 源文件的 SHA-256 前后一致。

## V2 的 12 个对象

| 对象 | KiCad 中的连接路径 | EDA 旧重铺差异和复核 |
|---|---|---|
| U10.2 | 底层约 2.9914 mm² 的 GND 局部铜皮经 e75 连入地层 | 焊盘 GND 和直连属性正确，旧底层 GND 最近约 4.01 mm |
| U10.3 | 同一块底层 GND 经 e75 | 旧底层 GND 最近约 4.80 mm |
| U10.4 | 同一块底层 GND 经 e75 | 旧底层 GND 最近约 5.59 mm |
| U10.6 | 同一块底层 GND 经 e75 | 旧底层 GND 最近约 6.31 mm |
| U10.12 | 同一块底层 GND 经 e75 | 旧底层 GND 最近约 3.11 mm |
| e75 | 通过孔把 U10 底层局部 GND 接至顶层和内层 1 GND | EDA 顶层和内层 1 仍接触过孔，底层铜皮缺失，关闭制造优化后仍复现 |
| J1.31 | 顶层局部 GND 联到同网走线和主网 | 旧铜皮仍与焊盘有局部相交。关闭制造优化后连接性错误消失 |
| C37.2 | 底层直连约 0.5522 mm² 的 GND，同时接同网走线 | 旧底层 GND 最近约 1.13 mm，走线还在。关闭制造优化后恢复 |
| U3.14 | 顶层走线通过孔进入内层 2 的 3.3 V 覆铜 | 顶层同网走线原样存在，旧 EDA 局部铜区与主网分裂。关闭制造优化后恢复 |
| e149 | 顶、底走线经此过孔连内层 2 /DCDC1_3V3 | 旧内层 2 铜皮仍接触孔环。DRC 将它列为分裂网络的对象。关闭制造优化后恢复 |
| C22.1 | 顶层 /VSYS 支路经孔连内层 2 /VSYS | 顶层走线仍在，旧内层 2 让同网分成两个连通分量 |
| e410 | 0.32 mm 内层 2 /VSYS 走线接入连续平面 | 旧 EDA 只接局部铜皮。关闭制造优化后与 C22.1 一并恢复 |

源板的 7 个区均用实心直连，去除无电气连接的孤岛。源板最小铜颈为 0.15–0.20 mm，区域让位为 0.17–0.30 mm，板内最小异网间距 0.15 mm。旧转换使用 8 mil（0.2032 mm）制造优化和模板的 0.254 mm 铺铜类别间距。未套用低于源板间距的 0.12 mm 通用档位。单独关闭 8 mil 制造优化的试验消除了其中 6 条。 [嘉立创 EDA 铺铜属性](https://prodocs.lceda.cn/cn/pcb/place-copper-region/) · [官方图元格式](https://prodocs.lceda.cn/en/format/pcb/shape/)

U10 一组的 6 条与重叠铺铜的实现有关。KiCad 底层高优先级 /DCDC1_3V3 实际成铜后，低优先级 /GND 能在该轮廓内的空位形成接 e75 的局部同网铜。EDA 在这块空位没有生成底层 GND。试验关闭制造优化后，KiCad 局部 GND 与该版 EDA 3.3 V 底层铜仍相距约 0.376 mm。加上这块源板同网铜后，7 个原生区重铺得 70 个填充多边形，外加 1 个底层 GND 实心区，严格 DRC 清零。旧在线原生铺铜与恢复的源板铜皮之间，异网铺铜区无交集。

最终校核版采用 KiCad 的 7 区、100 个锁定同网实心多边形。把相同轮廓导入原生 POURED 曾在 EDA Gerber 中产生额外 0.2032 mm 宽边线。实心 FILL 路径避开了这一出图行为。最终本地仍保留 7 个覆铜轮廓，实际成铜使用锁定实心区。直接全板重铺会把引擎新算的铜叠加在这组实心区上。

| 层与网络 | V2 源板及最终实心铜多边形 | 关闭优化并补 U10 铜后的原生重铺数 |
|---|---:|---:|
| 顶层 GND | 34 | 24 |
| 内层 1 GND | 10 | 9 |
| 内层 2 GND | 1 | 1 |
| 内层 2 VSYS | 5 | 4 |
| 内层 2 DCDC1_3V3 | 6 | 6 |
| 底层 DCDC1_3V3 | 4 | 4 |
| 底层 GND | 40 | 22 |
| 合计 | 100 | 70 |

最终本地 V2 的 85 个器件、384 条有效焊盘网络绑定、1,473 条走线记录和 302 个过孔均复核。原在线项目应用源码后出现 3 条额外的显式空网焊盘记录。网络核对工具还把 U6 的 0.9 mm 非金属声孔计为额外空编号焊盘，源板和 EDA 的对应 NPTH 钻孔一致。

## V2 的制造图层

- J2 四个 SH 长槽拥有 KiCad 底面锡膏属性，EDA 的常规通孔焊盘 Gerber 导出忽略该属性。补四个底面独立窗口。校核版取消 13 个在 KiCad 无锡膏层的铜焊盘自动开窗。
- 圆角率字段的标尺不同。以 C22 的 1.00 mm 宽焊盘为例，KiCad 圆角半径 0.25 mm，旧 EDA 出图半径 0.125 mm。校核版修正了圆角换算。
- U1.41 的 12 个热孔在 KiCad 顶面盖油，校核版修正底面封装镜像后的开窗属性。U6.3 保留带中央空腔的自定义铜焊盘，以 KiCad 原阻焊轮廓重建底面开窗。顶底阻焊和钢网超出 10 μm 容差的图形面积都是 0。
- 65 个板级丝印文字使用 KiCad 字形。可编辑原文保存在文档层。两面丝印包围盒接近参考，仍有局部笔画或裁剪差异。U6 附近仍有少量铜轮廓差别。
- 四铜层外廓与参考相符。三个 NPTH 孔内的额外闪绘约占 1.2987 mm²，实际由钻孔去除。板框中心线最大差约 0.205 μm。PTH 322 项含四槽、NPTH 3 项。部分 PTH 坐标有约 1 μm 文件末位精度差异。

原在线归档保存了 100 个新同网实心区和四个 J2 窗口。在线归档仍保留 7 条历史缓存，已与新的 7 个等几何、等网络覆铜轮廓解除关联。复开最终归档后，客户端中没有载入旧填充，DRC 仍为 0。在线快照 Gerber 由复开状态导出后单独统计。制造校核使用 fixed 版本，其中还有本地完成的圆角、掩膜和丝印修正。

## Dock

- J1 是带底面钢网的 USB-C 金属化长槽。KiCad 在 (145.680, −102.600)、(154.320, −102.600)、(145.680, −106.780)、(154.320, −106.780) mm 开窗。上方为 1.00 × 1.80 mm，下方为 1.00 × 2.10 mm。EDA 通孔焊盘导出忽略锡膏扩展，旧转换器的独立钢网分支也只处理无铜焊盘。增加四个底层长圆形 FILL 后，底面钢网几何与 KiCad 一致。
- 旧丝印包围盒把 KiCad 的 LPC 开窗扣除图元当成可见油墨。排除负片后，顶面标题的 X 最大值实际从 KiCad 的约 141.481 mm 缩到约 137.460 mm，底面位号字体也有差别。12 条标题、引脚标注和位号文字恢复为 KiCad 笔画。保留文档层可编辑文本。最终丝印包围盒最大差约 0.0031 mm，仍有少量局部笔画和裁剪差异。
- 修正同类圆角换算后，顶、底阻焊和底层锡膏一致。按源板 0.20 mm 区域间距和 0.50 mm 板边距重新铺铜，顶层 1 块、底层 2 块。铜外廓约相差 0.0020 mm，区域内仍有引擎生成铜形差别。板框重合，24 项 PTH（含四槽）和 4 项 NPTH 尺寸和坐标一致。
- 修复文件夹工程的 PCB 索引，Dock PCB1 得到新的文档 UUID。11 个器件、42 条焊盘网络绑定、69 条走线记录、16 个过孔均复核。

## 验证文件

Gerber 叠合解析了正负片极性及实际孔径。JSON 同时列出原始面积差和超出 10 μm 容差的面积差。板框按中心线比较，钻孔按直径、坐标和槽端点比较。两块 fixed 归档和 Gerber 均通过 ZIP CRC 校验。

- [V2 本地工程](build/esp32-monitor-v2-fixed_eprj3/esp32-monitor-v2.eprj3) · [归档](esp32-monitor-v2-fixed.epro2) · [Gerber](esp32-monitor-v2-fixed-gerber.zip) · [逐层几何](eda-gerber-geometry-fixed.json) · [严格 DRC](eda-drc-fixed.json)
- [V2 在线归档](esp32-monitor-v2-online-saved.epro2) · [在线快照 Gerber](esp32-monitor-v2-online-saved-gerber.zip) · [在线 DRC](eda-drc-online-saved.json) · [在线逐层几何](eda-gerber-geometry-online-saved.json)
- [12 个对象的几何接触](eda-connectivity-baseline.json) · [网络连通分量](eda-connectivity-clusters.json) · [原生重铺试验](eda-drc-native-repour-test.json) · [焊盘网络](eda-pad-nets-fixed.txt)
- [KiCad 源文件前后 SHA-256](kicad-source-sha256.json)

| 原始 KiCad PCB | 前后相同的 SHA-256 |
|---|---|
| esp32-monitor-v2.kicad_pcb | ABD10FFF353E79DCE120A49268900737AD1ADCF9089C5A9BCB3E39556BBD5BA4 |
| esp32-monitor-dock.kicad_pcb | 76753EC164E84FAF42B3D66C6A24B0F2C4A603344D4DB2121728D38C0719FF29 |


Dock 交付文件

- [原路径本地工程](../../../esp32-monitor-dock/out/esp32-monitor-dock/build/esp32-monitor-dock_eprj3/esp32-monitor-dock.eprj3) · [归档](../../../esp32-monitor-dock/out/esp32-monitor-dock/esp32-monitor-dock-fixed.epro2) · [Gerber](../../../esp32-monitor-dock/out/esp32-monitor-dock/esp32-monitor-dock-fixed-gerber.zip) · [逐层几何](../../../esp32-monitor-dock/out/esp32-monitor-dock/eda-gerber-geometry-fixed.json) · [DRC](../../../esp32-monitor-dock/out/esp32-monitor-dock/eda-drc-fixed.json)
