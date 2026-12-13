# ESP32 Hardware Monitor

三块 128×64 的小 OLED，放在键盘旁边。打游戏时低头看一眼显卡温度，写代码时切过去看看 Codex 还剩多少额度。

[下载上位机和固件](https://github.com/ptsfdtz/esp32-Hardware-Monitor/releases/latest) · [怎么装](#怎么装) · [接入 AI 助手](AI-MONITOR.md) · [更新记录](CHANGELOG.md)

![三屏趋势，CPU 占用 42%、GPU 占用 87%、内存占用 63%，下方各有一条曲线](docs/screens/trend.png)

开机默认就是这套 **三屏趋势**。从左到右是 CPU、GPU 和内存，底下的曲线记录最近一分钟。前两块屏右上角是温度，最后一块的 `PK` 是这段时间的内存占用峰值。

*本页预览由 ESP32-C3 固件绘制，使用示例数据。*

## 想把温度看得更清楚？

**硬件总览**　把三条占用率放到左边，给 CPU 和 GPU 温度各留一整块屏。

![硬件总览，左屏显示三条占用率，中屏和右屏分别显示 CPU 57°C 和 GPU 72°C](docs/screens/dashboard.png)

**分屏温度**　坐远一点也能看清。左边 CPU 温度，中间 GPU 温度，右边内存占用。

![分屏温度，三块屏用大字显示 57°C、72°C 和 63%](docs/screens/split.png)

## 给三个 AI 各留一块屏

切到 **AI 助手**，从左到右是 Codex、Antigravity 里的 Gemini 和 Claude Code。

![AI 助手，Codex 正在工作，5 小时额度还剩 72%，Gemini 本周还剩 54%，Claude 暂无数据](docs/screens/ai.gif)

比如左边这块，Codex 正在干活（`WORK`），5 小时额度还剩 **72%**，7 天额度还剩 **38%**。底下的条越长，能用的额度越多。碰到 `WAIT`，记得回电脑上看一眼，有任务在等你确认。

**没读到额度时，它们也各有各的事干。**

![三套待机动画，Codex 小机器人打盹敲键盘、Gemini 小兔抱星星、Claude 小太阳翻书](docs/screens/ai-idle.gif)

Codex 的小机器人趴在键盘上打盹，Gemini 的小兔抱着星星飘，Claude 的小太阳慢慢翻书。哪一块先拿到额度，哪一块就先切回数字。额度用完了会老老实实显示 `0%`。

## 三块屏拼起来，刚好装下一场日落

![山景时钟，左侧显示北京时间，落日和水面倒影横跨三块屏幕，右侧显示断流来源](docs/screens/standby.gif)

只要屏幕还通着电，当前模式连续 8 秒收不到数据，就会切到这幅山景。左边看时间，右边看哪路数据断了。数据一回来，自动切回去。

夜里也不用摸黑调亮度。按北京时间，零点降到最低的 5%，早上六点恢复到 100%。

## 怎么装

一块 ESP32-C3 带三块 OLED。**USB 负责传数据，Wi-Fi 用来打开管理页**。只看硬件数据的话，跳过最后的 AI 配对就行。

1. 在 [Releases](https://github.com/ptsfdtz/esp32-Hardware-Monitor/releases/latest) 找到同一版本中以 `esp32c3.zip` 和 `windows-x64.zip` 结尾的两个包，下载后分别解压。想校验文件，可以用 PowerShell 的 `Get-FileHash` 对照旁边的 `.sha256`。
2. **板子还没刷固件，或要升级？** 先看[烧录步骤](#从发布包烧录)。已经刷好的可以跳过。
3. 用 USB 数据线连上电脑，双击 Windows 包里的 `ESP32HardwareMonitor.exe`。它会在后台安装、自动找串口，之后随当前用户登录启动。没有弹窗是正常的。
4. 想换画面就打开管理页。首次配网时，在可信环境中连上开放热点 `ESP32-Monitor`，打开 [192.168.4.1](http://192.168.4.1/) 填写 Wi-Fi。连上后，用路由器里查到的设备 IP 或串口打印的 IP 打开管理页。
5. 想看 AI 额度，按[配对说明](AI-MONITOR.md#电脑端)启用采集，再到管理页选「AI 助手」。

管理页点一下模式卡片，桌上的屏幕就会跟着换。想先看看动画，可以点「待机动画」或「数据中断预览」，这两项只在网页里播放。设备重启会记住 Wi-Fi，画面回到三屏趋势。

### 从发布包烧录

下面的命令适用于 **4 MB Flash、Arduino 默认分区的 ESP32-C3**，使用 esptool 4.11。先备份重要数据，退出占用串口的上位机和串口工具。在固件包解压目录打开 PowerShell，把 `COM4` 换成实际串口。**按板子的情况二选一。**

**已有设备升级**　先确认启动分区为 `app0`（`0x10000`），SPIFFS 在 `0x290000`。同时更新固件和网页，保留 Wi-Fi 配置。分区不符或不确定时，请勿直接使用这些地址。

```powershell
py -3 -m esptool --chip esp32c3 --port COM4 write_flash 0x10000 firmware.bin 0x290000 spiffs.bin
```

**空板第一次烧录**　`factory.bin` 已包含引导程序、分区表、启动信息、固件和网页。**这条命令会覆盖原有分区和 Wi-Fi 设置。**

```powershell
py -3 -m esptool --chip esp32c3 --port COM4 write_flash 0x0 factory.bin
```

烧好后启动上位机，等第一帧数据过来，三条曲线就会开始走。

## 折腾手册

<details>
<summary>三块 OLED 怎么接？</summary>

三块屏的 I²C 地址都是 `0x3C`，用一颗 PCA9848A 分到三个通道。多路复用器默认地址是 `0x70`，改地址后记得同步更新 [Config.h](hardwareMonitor/Config.h) 的 `PCA9848A_ADDR`。

| ESP32-C3 或屏幕 | PCA9848A |
| --- | --- |
| GPIO4 | SDA |
| GPIO5 | SCL |
| 左屏，默认 CPU | 通道 0 |
| 中屏，默认 GPU | 通道 1 |
| 右屏，默认内存 | 通道 2 |

</details>

<details>
<summary>温度显示 HOLD 或 --°C，去哪里查？</summary>

`HOLD` 表示这次没读到温度，先留着上次的值。连续 20 秒没有新读数就显示 `--°C`。CPU 和 GPU 分开计时。

先看日志 `%LOCALAPPDATA%\ESP32HardwareMonitor\monitor.log`。上位机会把自带的 LibreHardwareMonitor 释放到 `%LOCALAPPDATA%\ESP32HardwareMonitor\LibreHardwareMonitor\`。也可以用环境变量 `LIBRE_HARDWARE_MONITOR_DIR` 指定自己的目录。

- `libre_missing` 表示找不到依赖目录。
- `CPU_TEMP=NA` 或 `GPU_TEMP=NA` 表示没拿到这一路温度。部分 Intel UHD / Iris 核显可以读到占用率，却没有独立的温度读数。

部分 AMD Ryzen 需要 PawnIO 驱动和高权限温度助手。确有需要时，按顺序在普通 PowerShell 里运行下面两条命令，分别确认 Windows 权限提示。

```powershell
& "$env:LOCALAPPDATA\ESP32HardwareMonitor\ESP32HardwareMonitorAgent.exe" --install-pawnio
& "$env:LOCALAPPDATA\ESP32HardwareMonitor\ESP32HardwareMonitorAgent.exe" --enable-elevated-temperature
```

助手安装在 `C:\Program Files\ESP32HardwareMonitor\`，登录时通过计划任务启动，把读数写到 `%PROGRAMDATA%\ESP32HardwareMonitor\temperature.txt`。主程序仍以普通权限运行。

</details>

<details>
<summary>自己编译固件、网页和 Windows 上位机</summary>

在仓库根目录打开 PowerShell。固件入口是 [hardwareMonitor.ino](hardwareMonitor/hardwareMonitor.ino)，网页在 [index.html](hardwareMonitor/data/index.html)。准备好 Arduino CLI、ESP32 开发板支持包及 Adafruit SSD1306 和 GFX 库后，按实际串口修改 `COM4`。

```powershell
.\scripts\build-firmware.ps1
.\scripts\flash-firmware.ps1 -Port COM4
.\scripts\upload-data.ps1 -Port COM4
```

上传网页的脚本默认查找 Arduino15 目录里的 mkspiffs 0.2.3 和 esptool 5.3.0，版本不同时请调整 [upload-data.ps1](scripts/upload-data.ps1) 里的路径。

固件脚本默认使用 `UploadSpeed=115200`、`CDCOnBoot=cdc`、`FlashFreq=40`、`FlashMode=dio`、`EraseFlash=none`。同一版本只改了网页时，单独运行最后一条即可。跨版本升级记得同时更新固件和网页。

构建 Windows 上位机需要 Rust 工具链。脚本会准备温度采集依赖，生成 `dist\ESP32HardwareMonitor.exe` 和压缩包。

```powershell
.\scripts\build-monitor-setup.ps1
```

</details>

<details>
<summary>想自己发串口数据？</summary>

波特率 `115200`，每秒发一行。温度缺失就写 `NA`，`UTC` 用 Unix 秒级时间戳。

```text
CPU=35;GPU=42;RAM=68;CPU_TEMP=56;GPU_TEMP=61;UTC=1780272000
```

AI 另发一行，格式见 [AI 串口协议与诊断](AI-MONITOR.md#固件与诊断)。

</details>

<details>
<summary>怎么关掉开机自启？</summary>

启用了高权限温度助手的话，先运行下面这条移除计划任务。没启用的直接跳过。

```powershell
& "$env:LOCALAPPDATA\ESP32HardwareMonitor\ESP32HardwareMonitorAgent.exe" --disable-elevated-temperature
```

然后移除上位机的开机自启动项。

```powershell
& "$env:LOCALAPPDATA\ESP32HardwareMonitor\ESP32HardwareMonitorAgent.exe" --uninstall
```

</details>
