# ESP32 Hardware Monitor

Windows 采集程序通过 USB 串口向 ESP32-C3 发送硬件指标。三块 128×64 OLED 默认分别显示 CPU、GPU 和 RAM 的使用趋势。管理页可切换到硬件总览、分屏温度或 AI 助手模式。

[三屏 AI 监控与设备配对](AI-MONITOR.md)介绍了可选的数据采集、亮度计划、断流待机和测试方法。

## 下载安装

在 [GitHub Releases](https://github.com/ptsfdtz/esp32-Hardware-Monitor/releases/latest) 下载同一版本的两个压缩包。每个包都附有单独的 `.sha256` 校验文件，可用 PowerShell 的 `Get-FileHash` 核对。

- **Windows x64 上位机**　解压 `windows-x64.zip` 结尾的包，双击 `ESP32HardwareMonitor.exe`。硬件监控默认启用。需要 AI 额度时，按 [配对说明](AI-MONITOR.md) 使用包内的脚本。
- **ESP32-C3 固件**　解压 `esp32c3.zip` 结尾的包，按下方说明选用升级文件或空板镜像。升级时先退出占用设备串口的上位机和串口工具，完成后再启动上位机。

### 从发布包烧录

适用于 4 MB Flash、Arduino ESP32 默认分区的 ESP32-C3。以下命令使用 esptool 4.11，在固件包解压目录执行。按实际串口替换 `COM4`。请先备份需要保留的数据。

**升级已有设备**　确认当前启动分区是 `app0`（`0x10000`），SPIFFS 位于 `0x290000`。同时更新应用和管理网页，保留 NVS 中的 Wi-Fi 设置。分区不符或不确定时请勿直接套用这些地址。

```powershell
py -3 -m esptool --chip esp32c3 --port COM4 write_flash 0x10000 firmware.bin 0x290000 spiffs.bin
```

**仅供空板首次烧录**　`factory.bin` 包含引导程序、分区表、启动信息、应用和网页。**它会覆盖原有分区和 Wi-Fi 设置。** 只需执行这一条烧录命令。

```powershell
py -3 -m esptool --chip esp32c3 --port COM4 write_flash 0x0 factory.bin
```

首次启动没有 Wi-Fi 配置时，连接设备的开放热点 `ESP32-Monitor`，访问 [192.168.4.1](http://192.168.4.1/) 设置网络。请在可信环境中完成配网。

## 串口协议

硬件帧每秒一行，波特率为 115200。UTC 为 Unix 时间戳，温度缺失时对应字段为 `NA`。

```text
CPU=35;GPU=42;RAM=68;CPU_TEMP=56;GPU_TEMP=61;UTC=1780272000
```

ESP32 固件位于 `hardwareMonitor/hardwareMonitor.ino`。

## OLED 接线

固件使用 PCA9848A I2C 多路复用器，默认地址 `0x70`：

- ESP32-C3 `GPIO4` -> PCA9848A `SDA`
- ESP32-C3 `GPIO5` -> PCA9848A `SCL`
- OLED1 接 PCA9848A 通道 0，默认显示 CPU 趋势
- OLED2 接 PCA9848A 通道 1，默认显示 GPU 趋势
- OLED3 接 PCA9848A 通道 2，默认显示 RAM 趋势

三块 OLED 的 I2C 地址都使用 `0x3C`。

## 从源码构建固件

命令行编译固件：

```powershell
.\scripts\build-firmware.ps1
```

烧录固件，按实际串口替换 `COM4`：

```powershell
.\scripts\flash-firmware.ps1 -Port COM4
```

脚本默认使用以下 ESP32-C3 参数，保留已保存的网络配置。

```text
UploadSpeed=115200
CDCOnBoot=cdc
FlashFreq=40
FlashMode=dio
EraseFlash=none
```

网页配置页位于：

```text
hardwareMonitor\data\index.html
```

上传网页到 SPIFFS：

```powershell
.\scripts\upload-data.ps1 -Port COM4
```

同一固件版本内只改网页时，可单独执行 `upload-data.ps1`。跨版本升级请同步更新固件和网页。

## Web 配置

连接 Wi-Fi 后，通过串口输出的设备 IP 打开管理页。设备进入配置热点模式时，连接热点后访问 [192.168.4.1](http://192.168.4.1/)。

Wi-Fi 配置保存在设备上。切换显示模式仅在本次开机期间生效，重启后回到三屏趋势。若修改了 PCA9848A 地址，请同步更新 `hardwareMonitor/Config.h` 的 `PCA9848A_ADDR`。

## 构建 Windows 程序

需要 Rust 工具链。运行：

```powershell
.\scripts\build-monitor-setup.ps1
```

生成文件：

```text
dist\ESP32HardwareMonitor.exe
```

## 使用

双击 `ESP32HardwareMonitor.exe` 后会静默完成安装并启动后台监控，不显示成功确认窗口：

- 复制自身到 `%LOCALAPPDATA%\ESP32HardwareMonitor\ESP32HardwareMonitorAgent.exe`
- 写入当前用户的开机自启动
- 启动后台监控进程
- 自动扫描 ESP32-C3 / Espressif / 常见 USB 串口并发送数据

登录 Windows 后，主程序会通过当前用户的开机启动项在后台运行，不显示控制台或确认窗口。

日志文件：

```text
%LOCALAPPDATA%\ESP32HardwareMonitor\monitor.log
```

普通权限的温度读取依赖会在构建时下载 LibreHardwareMonitor，并打包进 `ESP32HardwareMonitor.exe`。后台启动后会自动释放到：

```text
%LOCALAPPDATA%\ESP32HardwareMonitor\LibreHardwareMonitor\
```

如果想使用自己下载的 LibreHardwareMonitor，可以设置环境变量 `LIBRE_HARDWARE_MONITOR_DIR` 指向它。日志中出现 `libre_missing` 表示依赖目录不存在；日志中出现 `CPU_TEMP=NA;GPU_TEMP=NA` 表示程序路径已经打通，但当前权限/硬件/驱动没有暴露温度传感器。Intel UHD / Iris 核显常见情况是能读取频率、功耗、占用率，但没有单独的 GPU 温度传感器，此时对应的温度字段会显示为空。

部分 AMD Ryzen CPU（包括本机的 5700X3D）需要 LibreHardwareMonitor 使用的 PawnIO 驱动。首次需要时，以普通方式运行下面命令，并在 Windows 权限提示中确认；程序不会在后台静默安装驱动：

```powershell
& "$env:LOCALAPPDATA\ESP32HardwareMonitor\ESP32HardwareMonitorAgent.exe" --install-pawnio
```

安装完成后，后台监控会在下一次采样时自动重试 CPU 温度。

PawnIO 为保护 CPU 寄存器，只允许高权限进程读取 Ryzen 温度。因此驱动安装完成后还需要执行一次下面的设置；它会显示一次 Windows 权限确认，用于把仅负责温度的助手安装到受保护的 `Program Files` 目录，并注册一个受保护的“登录时最高可用权限”任务：

```powershell
& "$env:LOCALAPPDATA\ESP32HardwareMonitor\ESP32HardwareMonitorAgent.exe" --enable-elevated-temperature
```

这一次设置完成后，后续每次登录不会再出现 UAC、控制台或确认窗口：普通主程序仍以普通权限静默运行并发送串口数据；受保护的温度助手在后台读取 CPU/GPU 温度，并通过 `%PROGRAMDATA%\ESP32HardwareMonitor\temperature.txt` 提供给主程序。助手及其 DLL 位于 `C:\Program Files\ESP32HardwareMonitor\`，普通用户无权修改。

如需移除这个高权限温度任务（同样只会出现一次权限确认）：

```powershell
& "$env:LOCALAPPDATA\ESP32HardwareMonitor\ESP32HardwareMonitorAgent.exe" --disable-elevated-temperature
```

卸载开机自启动：

```powershell
& "$env:LOCALAPPDATA\ESP32HardwareMonitor\ESP32HardwareMonitorAgent.exe" --uninstall
```

如果已启用高权限温度任务，请先执行 `--disable-elevated-temperature`，再执行 `--uninstall`。
