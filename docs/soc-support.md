# SM8850（canoe）UEFI SoC 支持层尺寸评估

采集时间：2026-12-15 18:45–18:55（Asia/Shanghai）。
数据来源：本机 `uefi/.cache/mu-silicium-main.tar.gz` 解出的 Mu-Silicium 树（统计用）+
真机 `/proc/device-tree`（地址，见 `evidence/soc/2026-12-15-soc-addresses.txt`）。
本文是**尺寸评估**，不是实现，也没有编造任何硬件地址。

## 1. PakalaPkg（SM8750）的结构与板无关部分

`Silicon/Qualcomm/PakalaPkg` 只有 4 个文件、123 行；SM8750 的"SoC 包"实质上只有一层
PCD/头文件和 3 个 PlatformSecLib 文件：

| 文件 | 内容 |
| --- | --- |
| `PakalaPkg/PakalaPkg.dsc.inc` | 79 行：`SOC_TYPE`、GIC PCD（`PcdGicDistributorBase 0x16000000`、`PcdGicRedistributorsBase 0x16080000`）、`PcdCoreCount`（8）、`PcdClusterCount`（2）、SMBIOS 字符串、`!include QcomPkg/QcomPkg.dsc.inc` |
| `Library/PlatformSecLib/PlatformSec.c` | 只调一次 `ArmSmmuDetach(MdpStreams{0x800,0x801,0x804})` |
| `Library/PlatformSecLib/PlatformSecLib.inf` | 库声明 |
| `Library/PlatformSecLib/AArch64/PlatformHelper.S` | 空的 `PlatformAssemblyInitialize`（直接 `ret`） |

真正的通用主体在 `Silicon/Qualcomm/QcomPkg`（83 文件、19,782 行）与
`Silicon/Silicium/SiliciumPkg`（108 文件、12,557 行）：

- `QcomPkg`：2 个驱动（`IortDtDxe` 101 行、`DisplayReEnablerDxe` 65 行）+ 8 个库
  （`ErrataPatchesLib` 1721、`PlatformPeiLib` 801、`ArmSmmuDetachLib` 568、`SmBiosTableLib` 471、
  `RfsProtectionLib` 185、`PlatformBootManagerLib` 154、`RamManagerLib` 109、`ConfigurationMapHelperLib` 87）
  + `QcomPkg.dsc.inc` / `QcomPkg.dec` / `Extra.fdf.inc`。
  在这些文件里搜 `Pakala|8750|SM8750|SOC_TYPE|0x1600xxxx` **没有命中** —— QcomPkg 是 SoC 无关的。
- `SiliciumPkg`：SEC/PrePi、内存初始化库、DEBUG 控制台（`FrameBufferSerialPortLib`）/RELEASE（Null）、
  `ArmGicDxe`/`TimerDxe` 的库接线等。
- `Binaries/` 在 tarball 里**是空的**（submodule 未拉）：厂商 DXE（display/UFS/input/TzDxe 等）
  一个都没有；OPPO 的更是从来不存在。

所以"新增一个 SoC 包"的板无关部分 = PakalaPkg 那 123 行同构的壳，
不需要（也没理由）重写 QcomPkg。

## 2. 早启动到 DXE/BDS 的最小集合

| 组件 | 在树里哪里 | 到 BDS 是否需要 | opd2511 的取值/状态 |
| --- | --- | --- | --- |
| SEC / PrePi + 内存描述符 | `SiliciumPkg/Sec` + 平台 `MemoryMapLib` | **必需** | 已有（`uefi/opd2511Pkg/Library/MemoryMapLib` 10 KB，从 DT 解出） |
| GIC（dist + redist） | `ArmGicDxe` + PCD | **必需** | PCD 必须改成 canoe 的 0x17000000 / 0x17080000（Pakala 写死 0x16000000 / 0x16080000） |
| 架构定时器 | `ArmArchTimerLib` + `TimerDxe` | **必需** | DT timer PPIs = 13/14/11/10，`clock-frequency` = 19.2 MHz（`0x0124F800`）；PCD 要写 19.2 MHz |
| PSCI | `ArmPkg` 的 SMC 路径 | **必需** | DT `arm,psci-1.0`，`method = "smc"`，不用额外驱动 |
| 控制台输出 | DEBUG 目标用 `FrameBufferSerialPortLib` | 非必需但排错必需 | **树里没有 UART 版 SerialPortLib**；要用串口得新写（见下） |
| UART（GENI） | 无（需新写） | 可选 | DT 调试串口 `qcom,qup_uart@a9c000`（`qcom,geni-debug-uart`，115200n8），所在 QUPv3_1 SE 基址 0xAC0000 |
| TLMM / GCC / UFS / PMIC | 无 | **早启动不需要** | 内存图是静态表，进 BDS 不需要块设备；时钟/引脚 XBL 已经配好并保持运行 |
| 显示 / 输入 / ACPI / SMBIOS | 无 / 可选 | 不需要（可 stub） | 无厂商 DXE；ACPI 在 pagani 里本来就是关掉的 |

结论：**要看到第一条控制台消息，最小集合 = SEC/PrePi + 内存图 + GIC PCD + 定时器 PCD**
（这些都在通用代码里，只差 PCD 取值）。如果想让控制台不依赖 framebuffer，就得写一个
QUP UART 版 `SerialPortLib`（估 150–250 行 + 引脚/时钟 PCD）——这是可选项，不是阻塞项。

## 3. 地址/事实清单：已有 vs 还缺

**已有（真机 DT 或板级文档，均可复现）**——完整命令在 `evidence/soc/2026-12-15-soc-addresses.txt`：

| 项 | 值 | 出处 |
| --- | --- | --- |
| GIC dist / redist | 0x17000000 / 0x17080000 | `docs/device.md`、`evidence/boot/...dt-values.txt` |
| 时基 | 19.2 MHz（`0x0124F800`），PPI 13/14/11/10 | DT `soc/timer` |
| CPU | 8 核 / 2 cluster（MPIDR 族：0x0–0x500 六核 + 0x10000/0x10100 二核） | DT `cpus` |
| PSCI | `arm,psci-1.0`，`method = smc` | DT `soc/psci` |
| UFS HC / ICE / MCQ / MCQ-VS | 0x1D84000(0x3000) / 0x1D88000(0x18000) / 0x1DA5000(0x2000) / 0x1DA4000(0x10) | DT `soc/ufshc@1d84000` |
| UFS PHY | 0x1D80000，0x2000（`qcom,ufs-phy-qmp-v4-canoe`） | DT `soc/ufsphy_mem@1d80000` |
| TLMM（pinctrl） | 0xF000000，0x202000（`qcom,canoe-tlmm`） | DT `soc/pinctrl@f000000` |
| GCC | 0x100000，0x1F4200（`qcom,canoe-gcc`） | DT `soc/clock-controller@100000` |
| PDC | 0xB220000，0x10000（`qcom,canoe-pdc`） | DT `soc/interrupt-controller@b220000` |
| RPMh RSC（apps） | 0x18900000 / 0x18910000 / 0x18920000，各 0x10000 | DT `soc/rsc@18900000` |
| GENI SE | 0xAC0000 / 0x8C0000 / 0x9C0000 / 0x19C0000 / 0x1AC0000（各 0x2000） | DT `soc/qcom,qupv3_*_geni_se` |
| 调试 UART | `qcom,qup_uart@a9c000`（`qcom,geni-debug-uart`），115200n8 | DT `chosen/stdout-path` |
| 内存窗口 / FD base | `load_base` 0xC7800000，窗口 110 MiB；FD base 0xC7900000（chosen） | `board.toml`、`docs/boot-image.md` |

**还缺（标 TODO(measure)，附测法）**：

| 项 | 为什么还没有 | 怎么测 |
| --- | --- | --- |
| MDP stream SIDs（`ArmSmmuDetachLib` 用；Pakala 是 0x800/0x801/0x804） | SM8850 的 SID 表在厂商 UEFI/内核驱动里，DT 不直接给 | 先沿用 Pakala 的三个值试（可能相同）；或解 `Binaries`/vendor dtbo 里的 `iommus` 属性 |
| UART 引脚 mux + SE 时钟 | 只有 DT 节点基址，未读 pinctrl/时钟配置 | `cat /proc/device-tree/soc/qcom,qupv3_1_geni_se@ac0000/qcom,qup_uart@a9c000/pinctrl-*` 与 TLMM 函数表 |
| GIC ITS 基址（若需要 MSI） | DT 的 gic 节点只用了两个 reg | 检查 DT `interrupt-controller@17000000` 下是否有 ITS 子节点（当前未见） |
| GIC 定时器 PCD 名/默认值 | 需要对照 ArmPkg 的 PCD 名再定 | 读 ArmPkg `ArmArchTimerLib` 的 PCD 名（本次未核，TODO） |
| 显示 / 存储 / 输入驱动 | 树里没有，OPPO Binaries 也不存在 | 不是早启动阻塞项；要上屏/读盘时再写或从别的 SM8850 移植 |
| TLMM/GCC/PDC 之外的控制器（LLCC、cpucp 等） | 有地址但早启动用不到 | 已在 evidence 里列出（`llcc-pmu@0x31095000`、`qcom,cpucp@0x18830000` 等），用时再接 |

## 4. 工作量估计与路线

- **SoC 包**：把 `PakalaPkg` 的 4 个文件（123 行）fork 成 `CanoePkg`（`Silicon/Qualcomm/CanoePkg`），
  改 4 个 PCD（GIC 两个基址、定时器频率、SMBIOS 串）并复核 `PlatformSec.c` 里的 MDP SID。
  这是**复制 + 改 10 行**的量级，半天以内；写一个全新包不会更干净，因为 QcomPkg 是共享的。
- **平台包**：`uefi/opd2511Pkg` 已有 12 个文件（dsc/fdf/dec/DeviceBuild/Include/MemoryMapLib/
  ConfigurationMapLib），MemoryMapLib 10 KB 已按 DT 生成。
- **可选新增**：QUP UART `SerialPortLib` ≈ 150–250 行 + 2 个 PCD（基址/波特率）——只在需要串口
  控制台时写；framebuffer 控制台已在通用代码里。
- **结论**：**复制 Pakala 并打补丁是合理的、也是最小的**；真正的工作量不在"SoC 包"而在
  （可选）串口控制台和（以后）UFS/显示驱动——两者都不是进 BDS 的阻塞项。
