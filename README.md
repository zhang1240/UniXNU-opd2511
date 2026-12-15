# UniXNU-opd2511

**OPPO Pad 5 Pro（OPD2511 / OP6546L1，`canoe` / SM8850P）的 UniXNU 移植仓库——脚手架阶段。**

本仓库目前只包含**板级数据、迁移清单和可离线运行的测试**，不含任何"已在真机跑通"的声明。

目标 OS：**macOS**（用户选定；上游 profile 名 `macos-27.3-26C5035r`）。当前 `board.toml` 是
`schema_version = 1`，不带 `os_profile` 键——profile 在 payload 阶段选定，原因见 `docs/boot-image.md` §7。

值的溯源规则（`tests/test_provenance.py` 会强制）：

- 实测值 → 写进 `docs/device.md` 的「已实测」表，每行带产生它的命令，命令必须能在 `evidence/` 里找到；
- 有出处但真机未验证的窗口值 → 标成「实测窗口，硬件未验证」，并在 `board.toml` 的 `[provenance]` 表挂号；
- 构建参数（由实测上限推导）→ 同样在 `[provenance]` 里标成「构建参数，非实测」；
- 占位符 `TODO(measure)` 已被测试禁止：三个窗口都填完了，再出现就是回归。

## 设备（2026-12-15 通过 adb 实测）

| 项目 | 值 | 来源 |
| --- | --- | --- |
| 型号 | `OPD2511` | `ro.product.model` |
| 市场名 | OPPO Pad 5 Pro | `ro.vendor.oplus.market.name` |
| 板级代号 | `OP6546L1` | `ro.product.device` |
| 平台 | `canoe` | `ro.board.platform` |
| SoC | `SM8850P`（骁龙 8 Elite Gen 5，`soc_id` 661） | `ro.soc.model` |
| GPU | Adreno 840（`Adreno840v2`） | `dumpsys SurfaceFlinger` |
| 内存 | 16 GB 级（MemTotal 15,792,500 kB ≈ 15.1 GiB） | `/proc/meminfo` |
| 屏幕 | 2400×3392 @ 420dpi，面板 `XN251_P_D_A0024`（vid） | `wm size` / bootargs |
| 系统 | ColorOS 16 / Android 16，`OPD2511_16.0.9.401(CN01)` | `ro.build.display.id` |
| 引导状态 | `verifiedbootstate=orange`（已解锁 BL） | `ro.boot.verifiedbootstate` |
| 存储控制器 | `1d84000.ufshc` | `ro.boot.boot_devices` |
| QUPv3 SPI | `1a80000.spi` | `/sys/bus/platform/devices` |
| 输入设备 | `touchpanel`、`touchpanel_pen` | `dumpsys input` |

细节与出处：`docs/device.md`（板级值）、`docs/boot-image.md`（boot/vendor_boot/dtb 头）、
`docs/panel.md`（面板与触控）、`docs/dual-boot.md`（分区与双系统设计，仅设计 + 实测现状）。
原始输出都在 `evidence/`，小文件、命令在前。

## 现状

| 环节 | 状态 |
| --- | --- |
| UEFI 固件（Mu-Silicium 板级包） | 未构建（本机网络无法拉取源码，见 `uefi/probe.md`） |
| ADT / payload | 仅输入 JSON（`scripts/make-opd2511-adt.py`），未生成 ADT、未打包 |
| XNU 内核 | 未编译 |
| 上屏 / 触控 / UFS / GPU | 未验证 |

**不要在本仓库还没跑通 UEFI 之前谈"能装 macOS"。** 本仓库能证明的只有板级数据；
同平台其它设备走到哪一步，不在本仓库的可核实范围内，因此这里不引用、也不作为依据。

## 构建（本仓库内**没有**在真机上跑过）

下面是与上游仓库对接的顺序，命令本身来自上游仓库，**本机一条都没有执行成功**：

```sh
git clone --recurse-submodules https://github.com/UniXNU/UniXNU
cd UniXNU && python unixnu --prepare
python unixnu defconfig opd2511_defconfig
```

打包 `boot.img` 时有两条本机特有的硬约束（见 `docs/boot-image.md` §2、§7）：

- 本机 boot 头是 **v4**（`header_version=4`，`header_size=1584`）；而工具默认 `header_version = 0`，
  所以 `board.toml` 必须带 `[bootimg.image] header_version = 4`（已经写了），否则产出的镜像真机拒；
- 上游 `unixnu` 的 kernel 字段 = `gzip(BootShim + UEFI FD) + DTB`，**payload 是 ramdisk**（不是 kernel 字段）；
  而 OPPO ABL 在 `fastboot boot` 时会覆盖 ramdisk 字段——所以首批 RAM 启动用 **`--ramdisk none`**：
  UEFI 菜单在 FD 里，不带 payload 也能起来，这正是我们下一步要证的东西。

`board.toml` 里的 `embed_payload` / `load_base` 工具不读（已在 `bootimg.py` 源码上核过），它们只是板级记录。
boot 分区 96 MiB 仍是硬上限：`[bootimg] max_image_bytes = 100663296`，超了工具自己会拦。

`unixnu bootimg` 在这个仓库里**没有被运行过**，其参数名也没有在本机核对过，
所以这里不写一条看起来能跑的命令；打包参数以 `board.toml` + `docs/boot-image.md` 的约束为准。
真机验证方式只有一条，且尚未执行：

```sh
fastboot boot boot.img          # 只走 RAM，不写任何分区
```

## 测试

```sh
python tests/run_tests.py            # 全部
python tests/run_tests.py --verbose
```

测试不需要真机、不需要网络，只校验数据自洽性和来源标注：

- `test_board_toml.py` — `board.toml` 结构、必填键、窗口算术（落在实测 System RAM 内、停在第一条持久保留段前）、
  boot 分区容量上限、面板/触控/msm-id/board-id 能在 bootargs 与 DT 单元里复现
- `test_addresses.py` — 平台地址在 `board.toml` / ADT 脚本 / 文档 / evidence 四处一致，并冒烟跑一次生成器
- `test_provenance.py` — 每个「实测」行都必须有能在 `evidence/` 里找到的命令；「待测」表与 `[provenance]` 逐字一致
- `test_devices_record.py` — 校验准备提交给上游 `devices.toml` 的 `[[device]]` 记录（组件名必须在 `components.toml` 里）

`tests/test_devices_record.py` 是给**主线**用的：它不依赖本仓库的板级数据，任何设备仓库都可以直接复用，
用来挡住 `record_state = "invalid"`（组件没挂到 area 上）这一类记录错误。

## 风险

- 只使用 `fastboot boot`（RAM 启动）。刷 `vbmeta`、双槽同刷会导致无限重启 → EDL(9008)。
- 闭源固件（`/odm/firmware`、`/vendor/firmware`、`/odm/etc/PanelChaplin`）不入库，
  只在 `proprietary-files.txt` 里按实测路径记录用途。
- 未在真机验证的窗口值不要当成"能用"：它们标的是「实测窗口，硬件未验证」，
  第一次 `fastboot boot` 之后必须回来改状态。

## 许可

与上游一致：BSD-2-Clause-Patent（见 `LICENSE`）。脚本与文档按同一许可发布；
新增 Python 文件首行写 `# SPDX-License-Identifier: BSD-2-Clause-Patent`。
