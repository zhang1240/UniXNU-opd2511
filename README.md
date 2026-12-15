# UniXNU-opd2511

**OPPO Pad 5 Pro（OPD2511 / OP6546L1，`canoe` / SM8850P）的 UniXNU 移植仓库——脚手架阶段。**

本仓库目前只包含**板级数据、迁移清单和可离线运行的测试**，不含任何"已在真机跑通"的声明。
所有实测值都标注来源；没测过的值一律写成 `TODO(measure)`，并由测试统计待测项数量。

## 设备（2026-12-15 通过 adb 实测）

| 项目 | 值 | 来源 |
| --- | --- | --- |
| 型号 | `OPD2511` | `ro.product.model` |
| 市场名 | OPPO Pad 5 Pro | `ro.vendor.oplus.market.name` |
| 板级代号 | `OP6546L1` | `ro.product.device` |
| 平台 | `canoe` | `ro.board.platform` |
| SoC | `SM8850P`（骁龙 8 Elite Gen 5） | `ro.soc.model` |
| GPU | Adreno 840（`Adreno840v2`） | `dumpsys SurfaceFlinger` |
| 内存 | 16 GiB（MemTotal 15792500 kB） | `/proc/meminfo` |
| 屏幕 | 2400×3392 @ 420dpi | `wm size` / `wm density` |
| 系统 | ColorOS 16 / Android 16，`OPD2511_16.0.9.401(CN01)` | `ro.build.display.id` |
| 引导状态 | `verifiedbootstate=orange`（已解锁 BL） | `ro.boot.verifiedbootstate` |
| 存储控制器 | `1d84000.ufshc` | `ro.boot.boot_devices` |
| QUPv3 SPI | `1a80000.spi` | `/sys/bus/platform/devices` |
| 输入设备 | `touchpanel`、`touchpanel_pen` | `dumpsys input` |

## 现状

| 环节 | 状态 |
| --- | --- |
| UEFI 固件（Mu-Silicium 板级包） | 未构建 |
| ADT / payload | 仅输入清单，未生成 |
| XNU 内核 | 未编译 |
| 上屏 / 触控 / UFS / GPU | 未验证 |

**不要在本仓库还没跑通 UEFI 之前谈"能装 macOS"。** 参考实现里只有小米 17 Pro（`pandora`）同款 Adreno 840 走到 GPU 合成 UI，
其余 SM8850 设备多为 bring-up 阶段。

## 构建（与上游一致）

```sh
git clone --recurse-submodules https://github.com/UniXNU/UniXNU
cd UniXNU && python unixnu --prepare
python unixnu defconfig opd2511_defconfig
python unixnu bootimg --dtb <device.dtb> --ramdisk <payload.img> -o boot.img
fastboot boot boot.img          # 只走 RAM，不写分区
```

## 测试

```sh
python tests/run_tests.py            # 全部
python tests/run_tests.py --verbose
```

测试不需要真机、不需要网络，只校验数据自洽性和来源标注：

- `test_board_toml.py` — `board.toml` 结构、必填项、SoC、占位符计数
- `test_addresses.py` — 平台地址在 `board.toml` / ADT 脚本 / 文档三处必须一致
- `test_provenance.py` — 文档里每个实测值必须有来源和状态，`TODO(measure)` 必须显式列出
- `test_devices_record.py` — 校验准备提交给上游 `devices.toml` 的 `[[device]]` 记录（组件名必须在 `components.toml` 里）

`tests/test_devices_record.py` 是给**主线**用的：它不依赖本仓库的板级数据，任何设备仓库都可以直接复用，
用来挡住 `record_state = "invalid"`（组件没挂到 area 上）这一类记录错误。

## 风险

- 只使用 `fastboot boot`（RAM 启动）。刷 `vbmeta`、双槽同刷会导致无限重启 → EDL(9008)。
- 闭源固件（`/odm/firmware`、`/vendor/firmware`）不入库，只记录提取方式与哈希。
- 未确认的实测值不要写成断言，宁可留 `TODO(measure)`。

## 许可

与上游一致：BSD-2-Clause-Patent。本仓库的脚本与文档按同一许可发布。
