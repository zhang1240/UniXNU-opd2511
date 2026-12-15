# 引导镜像实测（OPPO Pad 5 Pro / opd2511）

采集时间：2026-12-15 16:30–16:38（Asia/Shanghai）。全部**只读**：用 `adb shell "su -c 'dd …'"` 读块设备，
没有写入任何分区，也没有把任何厂商二进制放进仓库（只留命令、偏移和解析出的字段）。
原始输出在 `evidence/boot/`，板级值见 `docs/device.md`。

## 1. 槽位与分区

| 分区 | 设备节点 | 大小 | 备注 |
| --- | --- | --- | --- |
| boot_a / boot_b | `sde12` / `sde56` | 100663296 B = **96 MiB** ×2 | 双槽都在 |
| vendor_boot_a / vendor_boot_b | `sde23` / `sde67` | 100663296 B = **96 MiB** ×2 | 双槽都在 |
| dtbo_a / dtbo_b | `sde16` / `sde60` | 25165824 B = **24 MiB** ×2 | 双槽都在 |
| init_boot_a / init_boot_b | `sde30` / `sde73` | 8388608 B = **8 MiB** ×2 | Android 13+ 的 ramdisk 在这里 |

当前系统跑在 **slot B**：`getprop ro.boot.slot_suffix` → `_b`。下文所有 dump 都取 `*_b`。

## 2. boot 镜像头（实测）

`boot_b` 前 64 字节解出来：

| 字段 | 偏移 | 值 | 含义 |
| --- | --- | --- | --- |
| magic | 0 | `ANDROID!` | 对 |
| kernel_size | 8 | `0x02753A00` = **41 236 992 B = 39.327 MiB** | boot_b 的 kernel 字段（boot_a 是 `0x02826A00` = 42 101 248，两槽不同） |
| ramdisk_size | 12 | `0` | 本机 boot 里没有 ramdisk |
| os_version | 16 | `0` | 未编码版本号 |
| header_size | 20 | `0x630` = 1584 | **v4 头** |
| header_version | 40 | `4` | **header v4**，不是 v3 |
| signature_size | 1580 | `0` | v4 把签名长度放在 cmdline[1536] 之后（44 + 1536），不是紧接 header_version |

结论：

- 本板是 **header v4 / 1584 字节头**，不是 v3。打包脚本必须按 v4 写（`header_version=4`，
  且 `header_size=1584`），否则 bootloader 直接拒绝。顺带一个**预期差异**：Mu-Silicium 的
  `mkbootimg.py` 在 `header_version >= 4` 时会写 `signature_size = 4096`，而本厂镜像实测是 0；
  这不是 bug，而是我们的镜像与官方镜像的不同之处，OPPO ABL 在不在意只能靠第一次
  `fastboot boot` 去试（`bootimg.py` 的校验只看 kernel/ramdisk 字节，不会提醒这件事）。
- **kernel 字段的压缩**：官方 `boot_b` 的 kernel 字段（offset 4096 起）是**未压缩的 ARM64 Image**
  （`4d 5a 40 fa` 开头，+56 是 `ARMd`，实测），而 `unixnu` 默认 `kernel_compression = gzip`。
  两次上机（v1/v2）都是 logo 后黑屏→EDL，分析（`docs/uefi-boot-path.md`）认为
  ABL 拿到的就是一个 gzip 流、没有它要的 ARM64 头，所以 `board.toml` 里
  `[bootimg.image] kernel_compression = "none"`。
- `ramdisk_size = 0`，因为 ramdisk 已经被 Android 拆到 `init_boot`（8 MiB 分区）。
- 但“payload 放 kernel 字段”这句话**说错了一半**，得拆开讲（已在上游源码上核过，见 §7）：
  `unixnu` 的 kernel 字段装的是 `gzip(BootShim + UEFI FD) + DTB`，而 **payload 是 ramdisk**。
  `board.toml` 的 `embed_payload` / `load_base` 工具根本不读——它们只是本仓库的板级记录。
  所以首个 RAM 启动的正确姿势是 `--ramdisk none`：UEFI 菜单在 FD 里，不需要 payload；
  而 payload 走 ramdisk 这条路在本机**确实走不通**（ABL 会覆盖 ramdisk 字段）。

### payload 卷的上限：先把分区扣完，再扣掉 kernel 字段

boot 分区 96 MiB，而 kernel 字段自己也要占地方（`gzip(BootShim+FD)+DTB`，UEFI 未构建、
尺寸未知），所以下面这个减法给出的是**上限里的上限**——假定卷独占分区：

```
100 663 296 B   分区
     −     4 096 B   v4 头（0x630 = 1584，向上取整到一页）
     −     4 096 B   v4 签名（实测 signature_size = 0；先按“将来会签”留）
     −     4 096 B   安全页（页对齐 / 尾部填充）
=   100 651 008 B   = 95.988 MiB
```

取整到 MiB ⇒ 卷的理论上限 **95 MiB**（`payload.size_mib = 95`，99 614 720 B）。
**真实上限 = 95 MiB − kernel 字段实际大小**，而那个值要等 UEFI 构建出来才能测；
所以 95 是“绝对不会超过”，不是“已经放得下”。首批 RAM 启动干脆不用卷（`--ramdisk none`）。
内存侧同理：110 MiB 窗口 − 卷 = 留给 XNU 的余量。

## 3. vendor_boot 与 DTB 数量

`vendor_boot_b` 头（v4）实测字段：

| 字段 | 值 | 备注 |
| --- | --- | --- |
| magic | `VNDRBOOT` | 对 |
| header_version | `4` | 与 boot 同代 |
| page_size | `4096` | 后续偏移都按 4 KiB 对齐 |
| kernel_addr | `0x00008000` | v4 里已废弃，见第 4 节 |
| ramdisk_addr | `0x01000000` | |
| vendor_ramdisk_size | `0x011EEDF5` = **18 804 213 = 17.933 MiB** | |
| header_size | `0x850` = 2128 | AOSP v4 结构是 2124，出厂头多了 4 字节，按 header_size 取 |
| dtb_size | `0x743CC8` = **7617736** | 下面用扫描证明 |
| dtb_addr | `0x01F00000` | |
| vendor ramdisk table | 1 entry × 108 B | |
| bootconfig_size | `270` | |

DTB 区起始偏移 = `4096 + ceil(18804213 / 4096) × 4096` = **18808832**。从那里扫 `d0 0d fe ed`：

**14 个 FDT，首尾相接，长度合计 7617736 字节 —— 与头里的 `dtb_size` 一字节不差。**

| # | 偏移 | 大小 (B) |
| --- | --- | --- |
| 0 | 0x000000 | 476566 |
| 1 | 0x074596 | 467205 |
| 2 | 0x0E669B | 548384 |
| 3 | 0x16C4BB | 531030 |
| 4 | 0x1EDF11 | 534924 |
| 5 | 0x27089D | 530211 |
| 6 | 0x2F1FC0 | 580463 |
| 7 | 0x37FB2F | 574948 |
| 8 | 0x40C113 | 580413 |
| 9 | 0x499C50 | 574928 |
| 10 | 0x526220 | 536369 |
| 11 | 0x5A9151 | 536622 |
| 12 | 0x62C17F | 575579 |
| 13 | 0x6B89DA | 570094 |

`dtbo_b` 头：magic `0xd7b7ab1e`，total_size `0x00B8616A` = 12083562，header_size 32，
entry_size 32，**entry_count = 10**，entry 表从偏移 32 开始、第一条 overlay 在偏移 `0x160`，
10 条 entry 大小不均：**8 条约 1.38–1.45 MiB，另 2 条（第 6、第 8）只有约 0.24 MiB**（244 783 B / 248 225 B，看着像板级专属 overlay），
平均 1.152 MiB。10 条 size 合计 12 083 210 B，加上 352 B 头 = 12 083 562 = 头里的 `total_size`，首尾相接。

所以之前争的「14 个 DT」和「26 号设备树」是两个不同来源的数字：

- **14** = `vendor_boot` 里拼接的 DTB 个数（本文件实测，见上表）；
- **10** = `dtbo` 里的 overlay 条数；
- 「26 号设备树」没有任何依据，不再使用。

## 4. 与 `load_base = 0xC7800000` 的关系（两者不冲突，也不互证）

`vendor_boot` 头里确实有个 `kernel_addr`，值是 `0x00008000`。它**不是** `load_base`：

- 它是 v3 时代 bootloader 装载 vendor ramdisk/kernel 的目标地址，v4 起已废弃，本机填的是 0x8000；
- `load_base` 是 Linux 内核在 DRAM 里的实际落点（`/proc/iomem` 的 `Kernel code` 起点）。

两者相差一个数量级，但属于两个不同的地址空间概念，所以**这里既不能拿 `kernel_addr` 去否定
`load_base`，也不能拿它去印证**。payload 的真实落点由 `boot.img` 的 kernel 字段 +
bootloader 装载逻辑决定，只有 `fastboot boot` 到真机才能确认（这正是 `docs/device.md`
把它标成「实测窗口，硬件未验证」的原因）。

## 5. 还没测 / 测不了的

- boot v4 的签名段（本机 `signature_size = 0`，没有）；AVB footer 与 vbmeta 链；
- `vendor_boot` 的 vendor ramdisk 内容（1 条 108 字节的 table entry 只给了偏移/大小）；
- dtbo 的 10 个 overlay 分别对应哪块屏/哪个 board（需要逐个解 FDT，本次没做）；
- GKI 版本与 kernel 命令行在 v4 头里的落位（本机 `os_version = 0`，没有可用版本号）。

## 6. 把 14 个 DTB 拆出来（可复现）

上文的 dtb 区就在 `vendor_boot_b` 里，不需要解包工具，按 FDT 头的 `totalsize` 递进就能切开：

```sh
# 1) 取 DTB 区：从 18808832 起抓 1860 页 = 7618560 B
adb exec-out "su -c 'dd if=/dev/block/by-name/vendor_boot_b bs=4096 skip=4592 count=1860 2>/dev/null'" > .cache/fdt-region.bin
# 区域 sha256 = 692b62272643eb6a2f537df4da3b40e38fbd597198f7bcb83684b65751a85bf8
# 区域内 FDT 合计 7617736 B，尾部 824 B 填充

# 2) 按 magic d00dfeed + be32(offset+4) 的 totalsize 逐块切，写 .cache/fdt/NN.dtb 并算 sha256
```

14 块首尾相接，逐块的 `offset / size / sha256` 与解析出的根属性见
`evidence/boot/2026-12-15-fdt-extract.txt`（那里是完整清单，本节只留结论）。
**`.dtb` 二进制只落在 `.cache/fdt/`（gitignored），仓库里只有清单和 sha256。**

### 哪一个 DTB 属于本机

| 分组 | 编号 | `qcom,msm-id` | 说明 |
| --- | --- | --- | --- |
| alor / alorp | #00–#05 | 0x2c0 / 0x2ad / 0x2d7 | 别的 SoC 族，本机用不上 |
| canoe | #06–#09 | 0x294 / 0x1000294 | SM8850 的兄弟平台 |
| **canoep** | **#10–#13** | **0x295 / 0x1010295** | 本机一族 |

本机 `soc_id` = 661 = **0x295**、`/sys/devices/soc0/revision` = **2.0**，所以候选是
`(0x295, 0x20000)` = **#12 「CanoeP v2 SoC」**（#13 是同一 SoC 的 v1 变体，
#10/#11 是带 “Alt. Thermal Profile” 的变体）。

两条限制必须一起记住，否则会挑错：

- **14 个 FDT 的 `qcom,board-id` 全是 `(0x0,0x0)`**，而运行中的树是 `(0x8,0x0)`。
  board-id 是 dtbo 里的 overlay 打上去的，**不能拿 board-id 挑基础 DTB**，只有 msm-id(+rev) 能挑。
- 运行中的 `/proc/device-tree` 是「基础 DTB + 10 个 dtbo overlay」合并后的树：
  它有 5 项 compatible、8 对 msm-id、board-id 0x8，而 #12 只有 1 项 / 1 对 / `(0x0,0x0)`。
  所以 **#12 只是底座，不等于运行时的树**。

残留不确定性：`0x20000 ↔ "2.0"` 是 Qualcomm 的惯例，不是在这台机器上证过的映射。
一锤定音要靠 RAM 启动之后打印 DT 的 `model`，而这一步还没做。

## 7. `unixnu bootimg` 的输入（已核源码，尚未运行）

下面的上游事实不是转述，是我自己拉 `api.github.com` 读到的
（`scripts/unixnu/bootimg.py`、`scripts/unixnu/devicetree.py`，
commit `46e733132a52b16fb92f12802cfbe244814e6f2b`）：

| 事实 | 来源行 | 对本机的意义 |
| --- | --- | --- |
| kernel 字段 = `gzip(BootShim + UEFI FD) + DTB` | `bootimg.py` 模块 docstring、`build()` | FD 坐 kernel 字段，不是 payload |
| `[bootimg.image]` 只覆盖 `DEFAULTS` | `bootimg.py:69` | `header_version` 必须在这里写 4 |
| `header_version` 默认 **0** | `bootimg.py:21` | 不写就产出一个 v0 镜像，本机 ABL 直接拒 |
| `max_image_bytes` 在 `[bootimg]` | `bootimg.py:140` | 已经写成 100663296（分区实测值） |
| payload 是 **ramdisk** | `bootimg.py:120-122`（空 ramdisk → `ramdisk_size=0`） | 走 ramdisk，正好是本机 ABL 会覆盖的字段 |
| `owned_memory_size` 必须 256 MiB..16 GiB、2 MiB 步进 | `devicetree.py:319-322` | 键里存的是 256 MiB 下限，不是实测窗口（见下） |
| ADT 只接受恰好一段连续 DRAM | `devicetree.py:304-307` | 且 `payload.dram_size` 必须等于那段的 reg |

文件级输入（首批 RAM 启动）：

| 输入 | 值 | 备注 |
| --- | --- | --- |
| DTB | `.cache/fdt/12.dtb` | 基础 DTB；验证只查 FDT magic + totalsize |
| UEFI FD | 尚未构建（Mu-Silicium 还没有 `opd2511Pkg`） | kernel 字段的一半 |
| ramdisk | **`--ramdisk none`** | 菜单在 FD 里；不带 payload 是首个可启动状态 |
| 页大小 | 4096 | `[bootimg.image] pagesize`，与两个头一致 |
| 头版本 | 4（`header_size` 1584） | `[bootimg.image] header_version = 4` |
| 卷 | 不用 | 真要用，上限 = 95 MiB − kernel 字段实际大小 |

### 命令行旗标（参数名已核源码，未运行）

`unixnu bootimg` 完整的子命令参数就三个专属旗标（`cli.py:70-73`，同一 commit）：

```sh
./unixnu bootimg -D ../UniXNU-opd2511 --uefi ../Mu-Silicium \
  --fd ../Mu-Silicium/Build/opd2511Pkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd \
  --dtb .cache/fdt/12.dtb --ramdisk none
```

| 旗标 | 语义（出处） | 本机取值 |
| --- | --- | --- |
| `--uefi DIR` | Mu-Silicium 检出，BootShim 与 mkbootimg.py 都从这里取（`cli.py:28`、`bootimg.py:28-30`） | 必填，否则报 `the firmware needs a Mu-Silicium checkout` |
| `--fd FILE` | 固件卷；不给则用 `[firmware] fd` 的构建产物（`cli.py:211`） | 构建出来的 FD |
| `--dtb FILE` | 编译好的 FDT；只校验 magic `d0 0d fe ed` 与 totalsize（`bootimg.py:103-104`） | `.cache/fdt/12.dtb` |
| `--ramdisk none` | 显式空 ramdisk → `ramdisk_size = 0`；**不写 `none` 时会自动把 payload 产物当 ramdisk**（`cli.py:217-221`） | `none` |
| `-D DIR` | 设备仓库（`cli.py:20`） | `../UniXNU-opd2511` |

两个容易踩的细节：

- `--ramdisk none` 不只让 ramdisk 为空，`cli.py:221-222` 连 `payload.require_complete()` 都跳过——
  所以首个 RAM 启动**不需要先有 payload**，这与「payload 坐 ramdisk 字段、而本机 ABL 会覆盖它」正好自洽。
- `--fd` 给的文件必须与 Mu-Silicium `Resources/Configs/opd2511.toml` 的 `[uefi_fd] size` **字节数相等**
  （`bootimg.py:87-90`），否则报 `firmware volume is 0x… bytes, the device config says 0x…`。
  base/size 改成从 board.toml 读是不可能的：那两个值只在上游设备配置里。

还有一个**与本机测得的 stock 镜像不同**的点，先说在前面：Mu-Silicium 的 `mkbootimg.py:44/:127-129`
在 `header_version >= 4` 时无条件写 `signature_size = 4096`，而 `boot_b` 实测是 **0**（第 2 节）。
`header_size = 1584` 两边一致（`mkbootimg.py:43` vs 实测 `0x630`），所以差的只是签名区长度。
`unixnu` 自己的校验只比对 kernel/ramdisk 字节（`bootimg.py:191-199`），不会提醒这件事；
ABL 在不在意，只能靠第一次 `fastboot boot` 回答。这算“预期差异”，不算 bug。

### 已写入 `board.toml` 的两行（否则工具默认值是错的）

```toml
[bootimg.image]
header_version = 4
pagesize = 4096
```

以及 `[bootimg] max_image_bytes = 100663296`（分区实测值，让工具自己拦超限）。
`tests/test_board_toml.py` 会拿这两行去对证据（header v4 / page 4096 / 分区大小），改了数字会红。

### ADT 下限 vs 实测窗口：两个值分开存

实测可用窗口是 **110 MiB**（`0x6E00000`，`/proc/iomem` 算术见 `docs/device.md`），
而 ADT 的 `owned_memory_size` 要求 **≥256 MiB**。一个键装不下两个事实，所以拆开：

| 键 | 值 | tag | 是什么 |
| --- | --- | --- | --- |
| `payload.dram_size` | `0x6E00000`（110 MiB） | 实测窗口，硬件未验证 | 实测的可用窗口上限 |
| `payload.adt.owned_memory_size` | `0x10000000`（256 MiB） | ADT 取值下限，非本机可给 XNU 的内存 | 只是为了过 ADT 的取值校验 |

这不是“把 110 MiB 四舍五入成 256 MiB”：256 MiB 比实测多出 **146 MiB**，那 146 MiB
正是 `ce7fe000` 起那些池的落点。**真机验证前不能拿这个 256 MiB 当真**（XNU 写进去就是踩池子）；
它现在唯一的作用是让 ADT 步骤能跑完。上游对该键的取值检查原话是
`Owned memory must be 256 MiB to 16 GiB in 2 MiB steps`（`devicetree.py:319-322`）。真要收敛，只能先证明那些池在 XNU 启动时不存在，
再把窗口改大，两个值才会变成同一个。

时间线上也不冲突：**首批 RAM 启动根本不建 payload/ADT**（`--ramdisk none`，见上表），
所以这个下限现在是“写在仓库里、但还没人消费”的状态。

### schema 版本：显式 1，以及目标 OS 的位置

`board.toml` 顶层写的是 `schema_version = 1`，不是 2。原因来自第一次 runner 构建
（run 49508314773，`f2fe429`）：`unixnu defconfig` 在 schema 2 下第一步就停住——

```
unixnu: schema_version = 2 requires [board] soc_source and os_profile
```

对应源码 `profiles.py:41-45`（我核过原文）：schema 2 要求 `[board] soc_source` 和 `os_profile`，
而 `soc_source` 要经 `feeds.toml` 的 `kind = "soc"` 指向一个 **SM8850 的 SoC 仓库**，
那个仓库目前不存在（API 404）。schema 2 独有的两个能力（`[kernel] config_fragments`、
`patches.plan`）本仓库都没用到，内核配置由 `configs/opd2511_defconfig` 提供
（`cli.py:116-139`，schema 1 也照读），所以这批 RAM 启动先用 schema 1。

**目标 OS 是 macOS**：用户定的，不是我们猜的。候选 profile 名在上游
`profiles/os/` 里确认存在的是 `macos-27.3-26C5035r`（`ipados-17.7.11-21H461` 也还在）。
但 schema 1 的板子**没有 `os_profile` 这个键**，所以它现在不写进 `board.toml`：
profile 在 payload 阶段选定（`unixnu` 的 profiles 只在 schema 2 / payload 流程里被读）。
等 schema 2 可用（SM8850 SoC 仓发布）时，这里要补 `[board] soc_source` 与
`os_profile = "macos-27.3-26C5035r"`；在那之前不把 profile 塞进一个读不了它的 schema。

注意区分：上游记录 `devices.toml` 里的 `format = 2` 是**记录格式**，不是 `board.toml` 的
`schema_version`；两者可以不同，`tests/test_board_toml.py` 也不再拿它们互相比。
