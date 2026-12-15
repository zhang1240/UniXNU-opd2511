# OPPO Pad 5 Pro（opd2511）

[zhang1240/UniXNU-opd2511](https://github.com/zhang1240/UniXNU-opd2511)

bring-up（移植初期）。下表每个值都是用 `adb` 从原厂 Android 系统上读出来的。UEFI
尚未构建，XNU 从未在本机编译或启动，GPU、UFS、触控与 userland 都还没有支持，所以
现在还没有可发布的子系统记录。

| | |
| --- | --- |
| 型号 | `OPD2511` |
| 市场名 | OPPO Pad 5 Pro |
| 板级代号 | `OP6546L1` |
| 平台 | `canoe` |
| SoC | `SM8850P` |
| GPU | Adreno 840 |
| 内存 | 16 GB（MemTotal 15792500 kB） |
| 屏幕 | 2400 × 3392，420 dpi |
| 出厂系统 | Android 16 / ColorOS 16，`OPD2511_16.0.9.401(CN01)` |
| 引导状态 | 已解锁（`ro.boot.verifiedbootstate=orange`） |
| UFS 控制器 | `1d84000.ufshc` |

上表每一行在设备仓库的 `docs/device.md` 里都带着产生它的命令，原始输出在
`evidence/`。本页没有一项是 UniXNU 在本机跑出来的结果——它还没在本机跑起来。

## 还不能工作的部分

- UEFI 固件：未构建，`opd2511Pkg` 不存在。
- ADT：只有输入清单，没生成 ADT。
- XNU：未编译，本机从未启动。
- 上屏：没有 framebuffer，没有第一帧。
- 触控、UFS、GPU：没有驱动，未验证。
- userland 与安装器：无。

本机跑不了 macOS，目前也没有任何东西能让它启动。

## 还没测准的部分

payload 的内存窗口是量出来的布局、尚未在硬件上验证，它和 DT 里动态摆放的
`reserved-memory` 节点如何对应也还在查。GIC 与时基已在本机实测。面板时序测到了一
部分，DSC 参数没有。具体数字与紧挨着数字写下的待查项都在设备仓库（`board.toml`、
`docs/device.md`、`docs/panel.md`）。

本机是 `OPD2511`，不是其他公开 OPPO 平板移植所针对的 `OPD2413`：板不同，面板与触控
硬件也不同。平台层的做法可以搬，板级的值不能搬。

在设备仓库补齐并校验 [porting.toml](/zh/porting/records)，随后生成各部分的适配记录。
