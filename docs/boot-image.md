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
  且 `header_size=1584`），否则 bootloader 直接拒绝。
- `ramdisk_size = 0`，因为 ramdisk 已经被 Android 拆到 `init_boot`（8 MiB 分区）。
  这也是为什么 ABL 覆盖 ramdisk 字段对本机**不会丢东西**：那个字段本来就是空的。
- 因此 payload **放在 kernel 字段是安全的**（与 `board.toml` 的 `embed_payload = true` 一致）。
  反过来，如果按 v3 或按 ramdisk 放，OPPO ABL 会把它盖掉。

### payload 卷的上限由分区卡住，不是由内存卡住

boot 分区 96 MiB，卷要内嵌到 kernel 字段，所以分母是分区而不是内存窗口：

```
100 663 296 B   分区
     −     4 096 B   v4 头（0x630 = 1584，向上取整到一页）
     −     4 096 B   v4 签名（实测 signature_size = 0；先按“将来会签”留）
     −     4 096 B   安全页（页对齐 / 尾部填充）
=   100 651 008 B   = 95.988 MiB
```

取整到 MiB ⇒ **`payload.size_mib = 95`**（99 614 720 B），装完还剩 1 036 288 B（≈1.0 MiB）。
两种读法结论一样：不算签名页是 100 655 104 B（95.992 MiB），算上是 100 651 008 B（95.988 MiB），
**两种都只能取 95**，所以不用为了“要不要签名”再改一次数。
内存侧同样成立：110 MiB 窗口 − 95 MiB 卷 = 15 MiB 给 XNU。

选“缩小卷”而不是“压缩卷”：压缩会引入一个本机无法验证的构建依赖，而这块板连 XNU 都还没跑起来。
真正的 `kernel.macho` / ADT / `unixnu.toml` 尺寸要等 UEFI 构建出来才能测，
在那之前 95 MiB 是**上限**，不是“已经放得下”的证明。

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
