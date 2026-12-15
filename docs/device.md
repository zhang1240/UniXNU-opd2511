# OPPO Pad 5 Pro（opd2511）板级数据

采集时间：2026-12-15 15:36–15:40 与 16:12–16:20（Asia/Shanghai），设备序列号已隐去。原始输出：

- `evidence/2026-12-15-adb-props.txt` —— 型号 / 系统 / 内存 / UFS / QUP / 输入设备等 `getprop` 级事实；
- `evidence/2026-12-15-adb-dt-values.txt` —— DT 的 `qcom,msm-id`、`qcom,board-id`、`compatible`、GIC 与 timer 节点、bootargs 里的面板与触控参数、`/proc/iomem` 的内存窗口，每条都带产生它的命令。

## 已实测

| 项目 | 值 | 来源 | 状态 |
| --- | --- | --- | --- |
| 型号 | OPD2511 | `adb shell getprop ro.product.model` | 实测 |
| 市场名 | OPPO Pad 5 Pro | `adb shell getprop ro.vendor.oplus.market.name` | 实测 |
| 板级代号 | OP6546L1 | `adb shell getprop ro.product.device` | 实测 |
| 平台代号 | canoe | `adb shell getprop ro.board.platform` | 实测 |
| SoC | SM8850P（`soc_id` 661 = 0x295，`machine` CANOEP） | `adb shell getprop ro.soc.model` | 实测 |
| GPU | Adreno 840 (`Adreno840v2`) | `adb shell dumpsys SurfaceFlinger` | 实测 |
| 内存 | 15792500 kB | `adb shell cat /proc/meminfo` | 实测 |
| 屏幕分辨率 | 2400×3392 | `adb shell wm size` | 实测 |
| 屏幕密度 | 420 | `adb shell wm density` | 实测 |
| 系统 | Android 16 / ColorOS 16，`OPD2511_16.0.9.401(CN01)` | `ro.build.display.id` | 实测 |
| 引导状态 | orange（已解锁） | `ro.boot.verifiedbootstate` | 实测 |
| UFS 控制器 | 0x1d84000（`1d84000.ufshc`） | `ro.boot.boot_devices` | 实测 |
| QUPv3 SPI | 0x1a80000（`1a80000.spi`） | `ls /sys/bus/platform/devices` | 实测 |
| 输入设备 | touchpanel、touchpanel_pen | `dumpsys input` | 实测 |
| GIC 分发器/重分发器 | 0x17000000 / 0x17080000 | `/proc/iomem` 的 `GICD` / `GICR` 两段 | 实测 |
| 架构时基 | 19.2 MHz | `clock-frequency` = 0x0124F800（DT `soc/timer`） | 实测 |
| msm-id | 0x295 | `/proc/device-tree/qcom,msm-id`（root） | 实测 |
| board-id | 0x8（subtype 0x0） | `/proc/device-tree/qcom,board-id`（root） | 实测 |
| 根 compatible | qcom,canoep-mtp（5 项里的第 3 项） | `/proc/device-tree/compatible`（root） | 实测 |
| 内核落点（load_base） | 0xC7800000 | `/proc/iomem`：`c7800000-c988ffff : Kernel code` | 实测 |
| 面板型号 | XN251_P_D_A0024 | `msm_drm.dsi_display0`（bootargs） | 实测 |
| 面板模式 | vid | `msm_drm.dsi_display0`（bootargs，名字带 `_vid` 后缀） | 实测 |
| 面板 PanelID | 0x00AC8000 | `msm_drm.dsi_display0`（bootargs） | 实测 |
| 面板 PcbVersion | 0x28 | `msm_drm.dsi_display0`（bootargs） | 实测 |
| 触控 IC | novatek,nf_nt36536 | `touch_panel0=0:novatek,nf_nt36536:`（bootargs） | 实测 |

`qcom,msm-id` 在 DT 里是 8 对 (id, 变体)，不是单个数字：
`(0x295,0x20000) (0x294,0x10000) (0x294,0x20000) (0x1000294,0x10000) (0x295,0x10000)
(0x1000295,0x10000) (0x1000294,0x20000) (0x1000295,0x20000)` —— 一张合并 DT 同时容纳
0x294/0x295 两族。`board.toml` 的 `platform.msm_id` 按 ADT 接口约定只存 SoC id `0x295`
（真机 `soc_id` = 661 独立印证）；变体字没有丢，完整 16 单元在 evidence 里。

## 待测

下面两行的**值已经从实测数据算出来**，但它们描述的是“XNU 在真机上能用哪段内存”，
只有真启动过一次才算数，所以状态是 **实测窗口，硬件未验证**，不是 `实测`。
`board.toml` 的 `[provenance]` 表里挂着同样三个窗口键，两边必须逐字一致；
表里另有一条 `payload.size_mib` =「构建参数，非实测」——它不是待测项，而是由 boot 分区上限推出来的打包值。

| 键 | 值 | 依据 | 怎么验证 |
| --- | --- | --- | --- |
| bootimg.load_base | 0xC7800000 | `/proc/iomem` 的 `c7800000-c988ffff : Kernel code`，即内核实际落点 | 真机 `fastboot boot` 后看串口是否停止报错；`kaslr-seed` 为 8 字节全 0（无熵），落点确定、可复现，但上机前重启动一次拿第二个数据点仍需做 |
| payload.dram_size | 0x6E00000 | 从 `load_base` 起、到第一条不属于当前内核映像的保留段（`ce7fe000`）为止：`0xCE7FE000`−`0xC7800000` = `0x6FE0000`，向下取 2 MiB 对齐 = `0x6E00000`（110 MiB） | 确认 XNU 用到 `0xCE5FFFFF` 就停，不碰 `0xCE7FE000` 起那些池的落点段；若日后在真机上能证明这些池在 XNU 启动时并不存在，再单独提一次窗口，不靠改注释 |

`payload.adt.owned_memory_size` **不在这张表里**，因为它不是窗口：那个键存的是上游 ADT 的
**取值下限 256 MiB**（`0x10000000`，小于它的值会被 `devicetree.py` 直接拒），tag 是
「ADT 取值下限，非本机可给 XNU 的内存」。实测窗口（110 MiB）只在上面的 `dram_size` 一行。
`payload.dram_size` 也只是**窗口上限**，不是某个 hardware DTS 里的 memory 节点：
`devicetree.py` 要求它等于 DTS 唯一一段连续内存，而我们还没有 DTS，所以目前没有任何东西
应该把它当 DTS 内存节点消费（见 `docs/boot-image.md` §7）。

### 窗口是怎么算出来的

`/proc/iomem` 在 load_base 附近是这样切的（完整段落见 `evidence/2026-12-15-adb-dt-values.txt`）：

```
c4800000-d77fffff : System RAM
  c7800000-c988ffff : Kernel code      <- load_base
  c9890000-c9d0ffff : reserved
  c9d10000-ca00ffff : Kernel data
  ce7fe000-ce7fffff : reserved         <- 第一条“不属于当前内核映像”的保留段
  ce800000-d5ffffff : reserved
  ...
  d629c000-d77fffff : reserved
```

- 含 load_base 的连续 System RAM 段是 `c4800000..d77fffff`，共 304 MiB（DT `memory/reg` 第 5 段一致）。
- 可声明窗口 = 从 load_base 起、到下一个保留段起点为止，再向下取整：
  `0xCE7FE000` − `0xC7800000` = **0x6FE0000（111.875 MiB）**，2 MiB 对齐后
  **0x6E00000（110 MiB）**，即 `c7800000..ce5fffff`。
- 这里很容易算错：`0xC7800000 + 0x7000000 = 0xCE800000`，会把 `ce7fe000-ce7fffff` 包进去，
  所以 0x7000000 不是这个窗口的长度。本节的减法写法就是为了让这个错一眼能看出来。
- 允许被“减掉后不算”的只有当前 Linux 内核映像自己：`Kernel code`（c7800000-c988ffff）、
  夹在 code 与 data 之间的 `c9890000-c9d0ffff`、`Kernel data`（c9d10000-ca00ffff）。
  换成 XNU 后这些地址不再被 Linux 占用，所以它们不缩小窗口。
- `ce7fe000` 起的那几条 `reserved` 不属此列，一律当“不是自己的”，窗口到 `0xCE5FFFFF` 为止（对齐后让出来的 2 MiB 也不要）。

### 窗口里那几条 reserved 是谁的

`ce7fe000-ce7fffff` 与 `ce800000-d5ffffff` 在 `/proc/iomem` 里名字就叫 `reserved`。
带 `reg` 的 reserved-memory 节点与窗口零重叠（逐个查过）；但 DT 里还有 **15 个没有 `reg`**
的子节点，它们是按 `size` + `alloc-ranges` 由内核在启动时现场摆放的池：
其中 14 个带这对属性，合计 `0x1e841000` = **488.3 MiB**，大的有 `non_secure_display_region`
200 MiB、`dump_mem_region` 94 MiB（限 4 GiB 以上）、`linux,cma` 36 MiB、`cnss_wlan_region`
与 `qseecom_ta_region` 各 32 MiB、`qseecom_region` 20 MiB。iomem 里那几条 `reserved`
**就是这些池被分配后的落点**，而不是固件永久保留区；具体哪一段对应哪个节点没有逐一对上。
旁证：本机 `CmaTotal: 643072 kB`（≈628 MiB），说明这些池确实很大。

这对窗口意味着两件事：一是**保守取到 `ce7fe000` 之前是对的**，因为池就摆在那里；
二是这些池存在是因为**厂商 DT 要**的，我们的 ADT 并不声明它们——XNU 启动时它们还在不在
（Gunyah/安全世界是否存活）只能在真机上确认，所以不自作主张把它们算进来。

### 为什么 payload 卷是 95 MiB（比同类机常用的 180 小）

这是**打包参数，不是测量值**，但它被两个上限卡死，取小的那个：

- 内存窗口：110 MiB（`dram_size = 0x6E00000`，见上）。
- boot 分区：**96 MiB** —— `100663296 B − 4096`（v4 头）`− 4096`（v4 签名）`− 4096`（安全页）
  `= 100651008 B = 95.988 MiB`（不计签名页是 `100655104 B = 95.992 MiB`，两种读法都只能取 95）。

分区更紧，所以卷取 **95 MiB**（99614720 B）：装进 boot 头之后还剩 1036288 B（≈1.0 MiB），
留给页对齐和 v4 签名段；内存那边 110 − 95 = 15 MiB 留给 XNU 自己。
不选“压缩卷”：压缩会引入一个本地无法验证的构建依赖，而本机连 XNU 都还没跑起来。
同类 SM8850 移植常用的 180 MiB 在本机两个上限都放不下，所以不能照抄。
以后若窗口/分区真的变大（或者能测出 kernel.macho + ADT + unixnu.toml 的真实尺寸），
卷可以跟着调；在那之前，卷大小服从实测上限，不反过来。

## 读取限制

- DT 不是全都能读：**uid shell** 下 `/proc/device-tree/soc`、`qcom,msm-id`、`qcom,board-id` 是
  **Permission denied**；本机有 KernelSU root，**uid 0**（`adb shell "su -c '...'"`）可以读。
  上面的 msm-id / board-id / compatible / GIC / timer 全都是 root 读出来的。
- 所以“必须从固件包 dtb 里取 msm-id”这个旧结论**不成立**：能读，只是要 root。
  读不到的是需要 SCM/固件解析才能拿到的时序、密钥类数据。
- 面板时序（DSI 初始化序列）不在 DT 里，在 panel 驱动里，本机没取，见 `docs/panel.md`。
- 这里不写“解出几个 DT”：数字要有日志支撑。现在有了：`vendor_boot` 里 14 个 FDT、`dtbo` 里 10 个 overlay，
  命令与偏移见 `docs/boot-image.md`。

## 与同类设备的关系

| 设备 | 仓库 | 可复用部分 |
| --- | --- | --- |
| realme GT8 Pro（lafa，SM8850） | `ky554640/UniXNU-lafa` | 平台层：UFS、QUPv3、SCM/PAS 地址、bootimg 打包流程 |
| Xiaomi 17 Pro（pandora，SM8850） | `ShueiTsuki/data-a-live` | Adreno 840 GPU 驱动（Level 1–15）、GPU 合成 UI |
| OPPO Find X9 Ultra（pma120，SM8850） | `Sunshineix/UniXNU-pma120` | 同厂 ABL/vbmeta 行为、OPPO 固件布局 |

本机与它们是**同平台不同板**：平台层可复用，板级（面板、触控、PMIC、按键、ECID）必须重测。
