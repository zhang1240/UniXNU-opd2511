# 双系统（Android + 第二个 OS）设计与实测 — OPPO Pad 5 Pro（opd2511）

**先说清楚现状：这台 OPD2511 上没有任何非 Android 系统启动过。** XNU 没有启动过，UniXNU 的 UEFI 还没有构建出来，
第二个 OS 的根卷不存在，本文描述的每一次分区操作**都还没有执行**。下面每个数字都是 2026-12-15 16:33–16:40 在这台机器上
只读测出来的（`adb shell "su -c '…'"`，没有写入任何分区、没有动 vbmeta、没有重分区），命令逐条附在表里和附录 A。
凡是推断的地方都标了「推断」，凡是没有验证的地方都进 §8。

## 0. 结论摘要

**下一步不是双系统，而是从 RAM 启动（§1）。** 它零风险、不写分区，但装不下任何一个真实 OS 的用户态，
所以它是 bring-up 工具，不是日常系统。

1. **空间只有一处**：`userdata`（`sda15`，457.76 GiB）是磁盘上最后一个分区，它结束的位置就是 GPT 备份头前面；
   全机除 `super` 之外没有任何一个分区大到能装系统（最大的非 `super`、非 `userdata` 分区是 `hybridswap`，1.00 GiB，
   而且它是内存交换用的；其次 `rawdump` 256 MiB）。所以第二个 OS 的根卷**只能从 `userdata` 尾部切**。
2. **`super` 完全不能碰**：15.48 GiB 的 `virtual_ab_device` 容器里已有 17 个非快照逻辑卷 + 5 个 `*-cow` 快照（快照合计 4.03 GiB），
   当前只剩 544.2 MiB 未分配——它连一个 4 GiB 的逻辑卷都放不下，更不用说系统盘。
3. **切换方式选 UEFI 菜单**（§4 给了理由和代价），不用 Android 侧的 KernelSU 选择器。切换必须能在 Android 起不来的时候进行，
   而 Android 侧的选择器恰好在那时不存在。
4. **动的是 `userdata` 和 `boot_a`；不动 `super`、`vbmeta*`、`boot_b`/`vendor_boot_b`/`dtbo_b`/`init_boot_b`、`misc`、`persist`/`frp`/`keystore`/`metadata`。**
   代价写在 §6：Android 只剩 B 槽，失去 A/B 回退。

## 1. 基线：不切分区，直接 `fastboot boot`（从 RAM 起）

用户问的那个问题应该排在分区方案前面：**能不能不双系统，直接把系统从 RAM 跑起来。**
答案是能，但它换不来一个日常系统——理由和数字如下。

### 1.1 它到底做了什么，能带多东西

`fastboot boot <image>` 把镜像下载进 RAM 并跳进去执行，**不写任何分区**；断电重启就回到 Android（因为存储上什么都没变）。
本机能装多少受三件事约束，三件都有实测值：

| 约束 | 实测值 | 出处 |
| --- | --- | --- |
| boot 镜像头格式 | **v4**，`header_size=0x630`、`ramdisk_size=0`、`signature_size=0` | `docs/boot-image.md`（`boot_b` 前 64 字节） |
| payload 只能进 kernel 字段 | 因为 `ramdisk_size=0`（ramdisk 已经搬到 `init_boot`，8 MiB），而 OPPO ABL 会覆盖 ramdisk 字段 | 同上 |
| 能带的体积 | boot 分区 100,663,296 B = 96 MiB → 扣除 v4 头页 + 签名页 + 安全页后 **卷上限 95 MiB**（`payload.size_mib = 95`） | `docs/boot-image.md`、`board.toml` |

所以 RAM 启动能带的就是「kernel + 一个 ≤ 95 MiB 的 payload 卷」。这是算术，不是估计。

### 1.2 因此它不能干什么

- **不能带一个持久的根文件系统。** macOS / Ubuntu 的用户态是几十 GB 量级，95 MiB 装不下——
  这不是优化空间，是三个数量级的差距。
- **所以 RAM 启动不是一个能日常用的 OS。** 它是一次性的 bring-up 工具，不是第二个系统。

### 1.3 它真正值钱的地方

- **零风险迭代**：不重分区、不丢数据、不动 `vbmeta`、不留痕迹；失败就断电重启。
- 它能把「内核能不能进来、串口有没有字、S1–S6 走到哪一步、显示/GPU 探不探得到」这些**现在还没有答案的问题**变成实测。
- 这一族移植（`UniXNU-lafa` / `pandora` / `pma120`）基本都是从这里起步再谈落盘——
  **这是继承经验，不是本机实测**。
- 结论：**它是唯一合理的下一个里程碑**，双系统（§3）是它之后的事。

### 1.4 依赖：UEFI 包得先有

- 这条路要一个能跑的 UEFI 包（BootShim + Mu-Silicium + UniXNUDxe + DarwinBoot）。本仓库把它记为**还没构建**：
  `board.toml` 的 `[firmware]` 段只有配置与路径占位符（`{target}`），没有产物。
- 卡的是构建环境（拉不到源码树），不是技术选型；`docs/PORTING.md` 的 P0 与 `docs/device.md` 都没把 UEFI 列为已完成。
- 所以此刻的顺序是：**先有 UEFI 包 → 才有 `fastboot boot` 这件事**。在 UEFI 包存在之前，它不是待做项，而是待解锁项。

## 2. 实测：分区现实

### 2.1 磁盘与「空间会计」

| 项目 | 值 | 命令 |
| --- | --- | --- |
| 逻辑块大小 | **4096 B**（本文所有 LBA 都是 4 KiB 扇区） | `cat /sys/class/block/sda/queue/logical_block_size` |
| 磁盘（`sda`，LUN0 用户数据盘） | 124,444,672 LBA × 4096 B = 509,725,376,512 B = **474.72 GiB** | `cat /sys/class/block/sda/size`（**注意：sysfs 的 size/start 是 512 B 单位**，要换算） |
| GPT | header LBA 1、entry array LBA 2、`first_usable=6`、`last_usable=124,444,666`、`backup_lba=124,444,671`、32 个条目 × 128 B、header CRC32 `0x7f25e0e2`；备份侧 header LBA 124,444,671（`entry_lba=124,444,667`、CRC32 `0x99b4ff1d`） | `dd if=/dev/block/sda bs=4096 skip=1 count=1 \| od -An -tx1` |
| `userdata` | LBA **4,444,908–124,444,666**（119,999,759 LBA）= 491,519,012,864 B = **457.76 GiB** | `cat /sys/class/block/sda15/start` /`/size`（512 B 单位：35,559,264 / 959,998,072） |
| 槽位 | `_b`（Android 跑在 B 槽） | `getprop ro.boot.slot_suffix` |
| 引导状态 | `orange` / `flash.locked=0` / `dynamic_partitions=true` | `getprop ro.boot.verifiedbootstate` 等 |

> [!IMPORTANT]
> `userdata` 的最后一个 LBA 是 **124,444,666**，而 GPT 头自己写着 `last_usable=124,444,666`——两者一模一样。
> 所以「从 `userdata` 尾部切一块」**不需要移动磁盘尾部的备份 GPT**：备份 entry array 在 LBA **124,444,667**、header 在
> LBA **124,444,671**（668–670 是零填充），两者都在 `last_usable` 之后；新分区的结束 LBA 就用 124,444,666，GPT 结构一个字节不动。
> 另外这张表有 32 个条目、`sda` 上只用了 15 个（`sgdisk --print` 自己写着 `Partition table holds up to 32 entries`），
> 加一个分区不需要重排条目；`Total free space is 0 sectors` 也证实尾部没有空档可以白拿。
>
> 布局是对称的，所以这几个数字看上去奇怪：主侧 entries 在 LBA 2、`first_usable=6`（中间 3、4、5 是填充）；
> 备份侧 entries 在 124,444,667、header 在 124,444,671（中间 668–670 是填充）。同一条规则从两头看，不是两个巧合；
> 也正因为如此，一个结束在 `last_usable=124,444,666` 的分区恰好贴着备份数组，一点空档都不剩。
> 两侧 entry array 的 CRC32 都是 **`0x8b343166`**（4,096 B 全量算，两个扇区字节级相同）——重建后要能复现这个值。

### 2.2 `sda` 上的分区（`blockdev --getsize64`，单位 B）

| 分区 | 节点 | 大小 | 人能读的 | 备注 |
| --- | --- | --- | --- | --- |
| `super` | `sda14` | 16,626,221,056 | **15.48 GiB** | 动态分区容器，`virtual_ab_device` |
| `userdata` | `sda15` | 491,519,012,864 | **457.76 GiB** | f2fs + FBE，唯一有空间可让的 |
| `hybridswap` | `sda13` | 1,073,741,824 | 1.00 GiB | 内存交换 |
| `rawdump` | `sda11` | 268,435,456 | 256 MiB | 调试用；除 `hybridswap` 外最大的一块 |
| `persist` | `sda2` | 134,217,728 | 128 MiB | 校准数据，不能动 |
| `metadata` | `sda10` | 67,108,864 | 64 MiB | FBE 密钥/OTA 元数据（f2fs，已用 43M） |
| `splash_odm` | `sda12` | 34,226,176 | 32.6 MiB | 开机图 |
| `misc` | `sda3` | 1,048,576 | 1 MiB | bootloader 命令（`bootonce-*`） |
| `keystore` / `frp` | `sda4` / `sda5` | 524,288 / 524,288 | 512 KiB / 512 KiB | TEE / 恢复出厂保护 |
| `vbmeta_system_a/b` | `sda6` / `sda7` | 65,536 ×2 | 64 KiB ×2 | 校验元数据 |
| `vbmeta_vendor_a/b` | `sda8` / `sda9` | 65,536 ×2 | 64 KiB ×2 | 校验元数据 |
| `ssd` | `sda1` | 8,192 | 8 KiB | 小元数据 |

### 2.3 引导相关分区（`blockdev --getsize64`，另见 `docs/boot-image.md`）

| 分区 | 大小 | 说明 |
| --- | --- | --- |
| `boot_a` / `boot_b` | 100,663,296 B = **96 MiB** ×2 | 现役 `boot_b` 的 kernel 字段已占 39.26 MiB（见 `docs/boot-image.md`） |
| `vendor_boot_a` / `vendor_boot_b` | 96 MiB ×2 | 14 个 FDT 在这里 |
| `dtbo_a` / `dtbo_b` | 25,165,824 B = 24 MiB ×2 | 10 个 overlay 条目 |
| `init_boot_a` / `init_boot_b` | 8,388,608 B = 8 MiB ×2 | Android 13+ 的 ramdisk |
| `recovery_a` / `recovery_b` | 104,857,600 B = **100 MiB** ×2 | 里面是一张真的 `ANDROID!` 镜像（实测 `recovery_a` 前 16 字节：`A N D R O I D !`），不是空位 |
| `uefi_a` / `uefi_b` | 5,242,880 B = **5 MiB** ×2 | 见 §2.4 |
| `uefivarstore` | 524,288 B = 512 KiB | UEFI 变量存储 |
| `vbmeta_a` / `vbmeta_b` | 65,536 B ×2 | 在 `sde15` / `sde59`（不是 `sda`） |

### 2.4 一个对切换方式很关键的事实：每个槽都带一份 5 MiB 的 UEFI 固件卷

```
$ adb shell "su -c 'dd if=/dev/block/by-name/uefi_a bs=512 count=1 | od -An -tx1 -N64'"
 7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00     ELF64
 02 00 28 00 01 00 00 00 00 00 80 c6 00 00 00 00     e_type=EXEC, e_machine=0x28 (AArch64)
$ adb shell "su -c 'strings /dev/block/by-name/uefi_a | head -5'"
_FVH                                                 UEFI 固件卷标记
```

- **实测**：`uefi_a`/`uefi_b` 各 5 MiB，内容是 ELF64/AArch64 可执行体，内含 `_FVH`（UEFI Firmware Volume Header）。
- **实测**：`uefivarstore` 存在，512 KiB。
- **未验证**：ABL 如何选择 `uefi_a`/`uefi_b`、是否校验、能否被替换。这两个问题是 §5 的整个前提，必须在真机上试，不能推。

### 2.5 `super` 内部：为什么不能往里塞

`lpdump`（`adb shell "su -c 'lpdump'"`）读出的元数据：`Metadata version 10.2`、`slot count 3`、
`Header flags: virtual_ab_device`，组 `default` / `qti_dynamic_partitions_b` / `cow`。

| 项目 | 值 |
| --- | --- |
| `super` 容量 | 16,626,221,056 B = 15.484 GiB |
| 17 个非快照逻辑卷（`system_b`…`my_manifest_b`）合计 | 11,725,946,880 B = **10.921 GiB** |
| 5 个 `*-cow` 快照（`system_b-cow`、`system_ext_b-cow`、`vendor_b-cow`、`product_b-cow`、`my_product_b-cow`）合计 | 4,329,672,704 B = **4.032 GiB** |
| 两者相加（22 个逻辑卷，即 `lpdump` 的 `Name:` 共 25 行 = 22 个分区 + 3 个组名） | 16,055,619,584 B = **14.953 GiB** |
| 当前未分配 | **570,601,472 B = 544.2 MiB** |
| 若 `cow` 卷全部合并/释放后 | 4,900,274,176 B ≈ **4.56 GiB** |

两条结论，都是算出来的，不是猜的：

1. 现在 `super` 里剩 544.2 MiB，**放不下任何系统盘**；把第二个 OS 做成一个 dynamic partition 这条路是死的。
2. `*-cow` 卷 + `mapper/ovl_update_5393@1` 说明本机有一次虚拟 A/B 更新留下的快照状态。**动分区之前必须先让这次更新合并完**，
   否则你在搬一个正在写的东西。这一点我没有在真机上验证「合并是否已完成」，只报告看到的状态。

### 2.6 `userdata` 现在有多满

```
$ adb shell "su -c 'df -h /data /metadata'"
Filesystem       Size Used Avail Use% Mounted on
/dev/block/dm-78 458G 144G  314G  32% /mnt/pass_through/0/emulated
/dev/block/sda10  62M  43M   19M  70% /metadata
```

`/proc/mounts` 显示 `/dev/block/dm-78 /data f2fs …inlinecrypt…`——**FBE 开着**。这一行是 §6 里「第一次重分区必然丢数据」
那句判断的依据。

## 3. 方案：切多少、放什么、不动什么

### 3.1 建议的切分（尚未执行）

| 项 | 现在 | 建议 | 依据 |
| --- | --- | --- | --- |
| `userdata` | 457.76 GiB（LBA 4,444,908–124,444,666） | **393.76 GiB**（LBA 4,444,908–107,667,455） | 让出 64 GiB |
| 新分区（暂名 `secondos`） | — | **63.99998 GiB**（LBA 107,667,456–124,444,666，16,777,211 LBA；比 64 GiB 少 5 个 LBA = 20 KiB） | 起点 1 MiB 对齐（256 × 420,576），终点正好是 `last_usable` |
| Android 侧剩余可用 | 314 GiB | **约 250 GiB** | 458 − 144 − 64，按当前已用量算 |
| 上限 | — | 最多能让出 **314 GiB**（当前空闲量） | `df` 实测 |
| 下限 | — | Android 侧至少留 **16 GiB** | 引自同类项目（§7），不是本机实测 |

64 GiB 的理由：**继承经验，不是本机实测**——常见 macOS 移植里只读系统卷 + 数据卷在 32 GiB 上下，Linux 发行版 16–24 GiB 够用
（这两个数字本文没有来源，只能当经验参考）；留一倍余量方便升级时换镜像，
同时不至于把 Android 挤到「天天清理缓存」的程度。**这是设计选择，不是实测结论**，可以改。

**容量口径是个区间，不是单点。** 本机 `df` 给的是 458G / 144G / 314G（32%）；用户报的「约 175 GB 已用」
是同一个量级——十进制 GB 与 GiB 的差别，加上应用私有数据不在可见的文件树里。所以本文一律说
「**约三分之一满，已用 144–175 GB**」，需要一个确切数字时就用 `df` 的那个。

**备份口径：本文假设文件级备份，不假设镜像级。**

| 路线 | 需要的空余空间 | 结论 |
| --- | --- | --- |
| 文件级备份（`adb pull` / root-aware 备份工具） | **144–175 GB**，在 PC 或 NAS 上 | 本文采用这条 |
| raw 镜像（`dd` 整块 `userdata`） | **491,519,012,864 B = 457.76 GiB** | 不实际；只在专门做镜像研究时值得 |

**三种切分可选（都是设计值，未执行）：**

| 方案 | 第二个 OS | Android 剩 | 什么时候选 |
| --- | --- | --- | --- |
| **A（推荐首发）** | 64 GiB | 393.76 GiB（其中可用约 250 GiB） | 第二个 OS 还没验证过，先把风险预算压到最小 |
| B（宽松） | 150 GiB | 307.76 GiB（可用约 164 GiB） | macOS 的工具链/应用体积超预期，且已决定长期双系统 |
| C（极简） | 32 GiB | 425.76 GiB | 只装一个能启动的最小用户态做验证 |

**macOS 的最小安装体积：无法在这里给出可辩护的数字。** 本机没有任何 macOS 镜像、也没有 UEFI 产物，
能测的只有「分区能切多大」；「装得下多少」要等一个真实镜像出来。
所以 A/B/C 里的 32/64/150 GiB 是**规划值**，不是「够用」的结论——先按 A 切，长期不够了再扩
（扩分区比缩分区容易得多，代价依然是数据）。

对齐说明：本机 `sgdisk --print` 写的是 `Partitions will be aligned on 2-sector boundaries`（8 KiB），
所以方案里的 1 MiB（256 LBA）对齐**是我自己的选择**（flash 友好），不是设备要求。

### 3.2 为什么是真实分区，而不是 `userdata` 上的一个镜像文件

1. **它会被 Android 一起擦掉。** 文件在 f2fs 上，走 FBE 加密；Android 恢复出厂、`fastboot -w`、OTA 失败回滚、甚至
   `fsck` 判定需要重建，第二个 OS 就跟着没了。分区在 `userdata` 外面，Android 的格式化命令（`fastboot erase userdata` / `-w`）
   碰不到它。
2. **它会被 Android 的存储行为碾。** `discard`/`fstrim`/f2fs GC 都在后台动那块空间；一个 64 GiB 的稀疏文件被 trim 之后，
   第二个 OS 的下一次写入会在最坏的时刻触发大量分配。
3. **挂载链更长。** 文件方案在第二个 OS 里要 `loop` + 读 f2fs 才能拿到自己的根，即「为了启动先得读安卓文件系统」，
   而 XNU/Linux 侧未必有 f2fs 驱动；分区方案内核直接认块设备。
4. 性能也差（双重间接 + Android 的 I/O 调度）。

### 3.3 槽位：第二个 OS 的 boot 镜像进 `boot_a`，Android 留在 `boot_b`

- 现在 `ro.boot.slot_suffix = _b`，Android 在 B 槽。
- 本机只有 `boot_a`/`boot_b` 两个可引导槽。`recovery_a`/`recovery_b`（各 100 MiB）里装的是一张真的 `ANDROID!` 镜像，
  不是空位：占它等于拿掉原厂 recovery，而且「ABL 会按需引导 recovery」这件事本机没验证过，见 §8。
- 所以第二个 OS 的 kernel/payload 写 `boot_a`（96 MiB），Android 的 `boot_b` 原样不动。
- **代价（必须写在明面上）**：Android 从此没有 A/B 回退。一次坏 OTA 就直接失去 Android，因为没有第二个槽可退。
  同类项目也是这个取舍（"requires the A slot"，§7）。
- 附带的硬约束：`boot_a` 只有 96 MiB，而现役 `boot_b` 的 kernel 字段已经占 39.26 MiB、payload 卷上限是 95 MiB
  （见 `docs/boot-image.md` 与 `board.toml` 的 `payload.size_mib`）。**这个体积约束在双系统里更尖锐**：`boot_a` 要同时装
  第二个 OS 的 kernel + 它的 payload 卷。结论：payload 卷必须压缩，或换更小的载荷；这是构建期决定，本文不定值。

### 3.4 明确不动的东西

| 对象 | 为什么不动 |
| --- | --- |
| `super` 及其 17 + 5 个逻辑卷 | §2.5：只剩 544 MiB，且处在虚拟 A/B 快照状态 |
| `vbmeta_a/b`、`vbmeta_system_*`、`vbmeta_vendor_*` | 一改写就等于关掉校验链，且这是「一次性、不可回滚」的动作 |
| `boot_b`、`vendor_boot_b`、`dtbo_b`、`init_boot_b` | Android 唯一的可引导槽，动了就同时丢掉 Android 和回退能力 |
| `misc` | 只在「一次性引导」时才需要写 `bootonce-*`；日常切换不该依赖它 |
| `persist`、`frp`、`keystore`、`metadata`、`uefivarstore` | 校准 / 恢复出厂保护 / 密钥 / UEFI 变量，任何一个丢了都不是重刷能解决的 |

## 4. 切换机制：选 UEFI 菜单

两个候选，先把它们说清楚：

| | A：UEFI 菜单 | B：Android 侧选择器（KernelSU 模块 / app 写 `misc` 再 `reboot`） |
| --- | --- | --- |
| 依赖 Android 能启动 | **不依赖** | 依赖 |
| 依赖 root | 不依赖 | 依赖 |
| 失败时的可操作性 | 还能在菜单里选回 Android | 选择器本身停摆就什么都没有 |
| 工作量 | 要在 UEFI 里实现菜单 + 引导路径切换（UniXNU UEFI 还没构建） | 小，写 `misc`/直接 `reboot bootloader` 即可 |
| 已知先例 | 平台层本来就有 UEFI 固件卷（§2.4） | 同类项目用过，代价写在它的 README 里（§7） |

**选 A。** 三条理由，按重要性排：

1. **切换必须比 Android 活得久。** 双系统最常见的砖机形态是「第二个 OS 写坏了 `boot_a`，同时也把 Android 的引导环境搞乱」。
   这时候需要的是「在 Android 之外还能选一次 Android」。B 方案的选择器跑在 Android 里，恰好在最需要它的时候不存在；
   同类项目自己的 README 也承认写入失败会让 switcher 停摆且没有自动回滚。
2. **不依赖 root 和 `/data`。** 选择发生在 `/data` 挂载之前，不碰 FBE，不碰 KernelSU。
3. **平台的固件层本来就是 UEFI。** 每个槽都带一份 5 MiB 的 UEFI 固件卷（`_FVH`，§2.4），菜单是加在它本来就在的地方，
   而不是在 Android 上加一层。

**代价，也说清楚：**

- UniXNU 的 UEFI 还没有为这个板子构建过（`docs/PORTING.md` 的 P0），所以 **A 方案目前是一个设计，不是可执行的路径**。
  在它可用之前，唯一能换系统的办法是工程动作：`fastboot flash boot_a <另一个系统的 boot.img>` —— 不适合当日常切换。
- 我没有验证 ABL 怎么用 `uefi_a`/`uefi_b`（是否校验、是否可替换、是否有菜单入口）。**这是 A 方案唯一的前提，也是它最大的未知。**
  在动手做菜单之前，先用一次实验把它变成实测：把 UEFI 打得只剩一个打印 + 死循环，看 ABL 是否引导它、串口是否出字。
  这一步失败了，就该回头看 B，并把它当临时方案明确标注。

## 5. 切换后的引导链（设计，未验证）

```
ABL
 └─ uefi_<slot>                 ← §2.4 实测存在；ABL 如何选择未验证
     └─ UniXNU UEFI（BootShim + Mu-Silicium + UniXNUDxe + DarwinBoot）
         ├─ 菜单项 "Android (B)"  → 走 ABL 原本的 boot_b 路径（或直接 chainload 原厂 uefi_b）
         └─ 菜单项 "Second OS"    → boot_a 里的 kernel + payload 卷（ADT/XNU 或 Linux）
```

两个菜单项都必须在 UEFI 里实现。**"Android (B)" 这一项不能靠「让 UEFI 不管事、退回 ABL」实现**，因为一旦 ABL 已经被
UEFI 顶替，就回不去了；所以要么 UEFI 能 chainload 原厂固件，要么我们得自己实现「按 Android 的方式起 `boot_b`」。
这两件事都还没做，都写进 §8。

## 6. 风险与恢复

### 6.1 第一次重分区：数据必然清空

- `userdata` 是 **f2fs + FBE**（§2.6）。把 457.76 GiB 的加密 f2fs 缩到 393.76 GiB 需要离线 `resize.f2fs`，而这个文件系统里
  144 GiB 是散落的用户数据；加密 + 缩容的组合**没有验证过**，失败就没有第二份。
- 所以按「第一次重分区 = 擦除重建」做计划，别按「无损缩容」做计划。
- **备份清单**（文件级，不是镜像级）：
  1. `/data` 里你需要的东西（`adb pull`，或系统自带的云备份）；
  2. `boot_a`、`vendor_boot_a`、`dtbo_a`、`init_boot_a` 的原厂镜像（`adb shell "su -c 'dd if=/dev/block/by-name/boot_a …'"` 到 `/sdcard`，再 `adb pull`）；
  3. GPT 全表：`sgdisk` 本机就有（`/system/bin/sgdisk` **1.0.9.2，只认长选项**：`--print` / `--backup=…` 可用，`-p`/`-i`/`-v` 报 invalid option），
    备份文件写 `/sdcard` 再 `adb pull`；顺手存一份 `sgdisk --print /dev/block/sda` 的文本；
  4. `persist`、`frp`、`keystore`、`metadata` **不要**试图自己备份/恢复：它们和 TEE、恢复出厂保护绑定，
     从镜像恢复可能直接触发校验失败。它们保持原样，是本方案的一部分。
- **不要指望 raw `userdata` 镜像能恢复**：FBE 的密钥在 `metadata` + TEE 里，一次写入失败后密钥状态就可能对不上。

### 6.2 OTA

- ColorOS 的 OTA 会写 `super`（`*_b` 的 `*-cow` 快照就是它的产物，§2.5）和 B 槽的 `boot`/`vendor_boot`/`dtbo`，**不会**碰
  `userdata` 的边界，也不该碰 `boot_a`。（这一句是**推断**：没有抓到一次 OTA 的写入过程，只看到快照残留。）
- 但是三件事都没验证：
  1. 分区表被改过之后，OTA 是否接受（GUID/顺序/大小校验都可能出问题）；
  2. OTA 之后 `df` 出来的 `userdata` 容量是否会「涨回去」（有些厂商的 `fsck` / `resize` 会在启动时把分区撑到表上限）；
  3. 更新是否会把 `boot_a` 也算进它的目标（A 槽在 Android 眼里是「可写但当前不用」）。
- 结论：**每次 OTA 之后都要重新确认 `super`、`boot_a` 和两个 GPT 没被动过**，这一步要写进操作手册，而不是靠记忆。

### 6.3 第二个 OS 起不来

- Android 在 `boot_b`，`boot_b` 没被动过，所以最坏情况仍是「Android 照常启动」——**除非** UEFI 菜单已经成为唯一入口却坏了。
  这也是为什么 §5 里“Android (B)”项必须先能工作，再谈第二系统。
- 恢复动作，按可用手段排：

| 能做什么 | 怎么做 |
| --- | --- |
| 回 Android | 菜单里选，或 `fastboot set_active b` + `fastboot reboot`（本机 ABL 是否响应 `set_active` 未验证） |
| 重刷 `boot_a` 的原厂镜像 | `fastboot flash boot_a boot_a.img`（备份见 §6.1） |
| 清 `userdata` 重来 | `fastboot erase userdata`（会重新走一次首次开机加密初始化） |
| 重写分区表 | `sgdisk` 本机就有（`/system/bin/sgdisk`，实测，只认长选项：`--print`/`--new`/`--delete`/`--backup`）；但改表必须在 `userdata` **未挂载**时做，所以要么在 recovery / 另一个系统里跑，要么接电脑 |
| 解密/救回旧 `userdata` | **没有**。恢复出厂一次，数据就没了 |

- `fastboot` 能救的范围到此为止：它不能移 GPT（那要用 `sgdisk`）、不能解密、不能恢复 `persist`/`keystore`。
  所以 §6.1 的备份是在「还没坏」的时候做的唯一保险。

### 6.4 其它要接受的代价

- Android 失去 A/B 回退（§3.3）。
- 保修/售后：已解锁（`orange`），重分区之后即使刷回原厂也不一定恢复原状。
- 电池/散热：第二个 OS 没有本机的电源管理驱动（`docs/PORTING.md` P2/P3），续航与温度未测。

### 6.5 「我把 FBE 密钥备份出来，是不是就不用清空数据了」

**短答案：不是。密钥能解开数据，不能重建文件系统。** 下面把这句话拆成五段，能在这台机器上查的部分都查了。

**（1）材料各自住在哪里——已实测**

| 东西 | 在哪 | 本机实测 |
| --- | --- | --- |
| 加密模式 | — | `ro.crypto.state=encrypted`、`ro.crypto.type=file`（FBE）、`ro.crypto.metadata.enabled=true` |
| 每个用户的主密钥（被 TEE 包住的那层） | `userdata` 里的 `/data/misc/vold/` | 目录在，内容是 `user_keys`（只看了一眼目录名，没读密钥文件） |
| 启动早期用的未加密引用 | `userdata` 里的 `/data/unencrypted/` | 存在，含 `key` / `mode` / `per_boot_ref` / `ref` |
| 元数据加密的密钥 blob | `metadata` 分区（`sda10`，起始 4 KiB LBA **33,352**） | `/metadata/vold/metadata_encryption/` 存在，内容是 `key` |
| 真正解这几层的密钥 | TEE 里的 KeyMint | `service list` 有 `android.hardware.security.keymint.IKeyMintDevice/default`，另有 gatekeeper 与 IRemotelyProvisionedComponent |
| 设备绑定状态 | `persist` 等 | 没读（也不建议读） |

root 能用 `dd` 拿走的是**文件（blob）**。KeyMint 的密钥按接口设计不可导出：它只提供「拿它加/解密」的操作，
不提供「把它交给我」的操作。所以「我有密钥」最多是「我有被 TEE 密钥包住的那一层」，而那一层的使用绑在这台机器的 TEE 状态上。

**（2）密钥解内容，不重建文件系统。** `mkfs` 之后，f2fs 的 inode / 目录 / xattr 没了，同时没了的还有
「哪个文件用哪把 key、nonce 是多少」这本账。剩下的密钥解不开任何东西，它是「一个已经不存在的房间的钥匙」。
这句话就是「有密钥也免不了擦除」的全部理由。

**（3）密钥真正有用的场景：raw 镜像还原。** 把 `userdata`（491,519,012,864 B = 457.76 GiB）+ `metadata`（64 MiB）
+ 上面的 blob 原样 `dd` 回**同一个布局**，并且 TEE 密钥没被恢复出厂 / 改锁屏凭证搞失效，那么大概率能解密。两个现实问题：
① 需要 457.76 GiB 的同尺寸外部空间；②「同一个布局」是硬条件——分区起点/大小一变，镜像里的 f2fs 偏移就对不上，
所以 raw 还原与「缩容」互斥：**行得通的那条路一定不缩，缩了的那条路一定不能 raw 还原**。

**（4）不丢数据的正路只有一条：全程不 `mkfs`。** 顺序是「缩文件系统 → 缩分区 → 建新分区」。
注意：本机 `userdata` 是 **f2fs**，不是 ext4（`/proc/mounts` 实测），所以 `e2fsck`/`resize2fs` 在这里**不适用**；
对应工具是 `fsck.f2fs` / `resize.f2fs`，两者都在 `/system/bin` 里（实测），`resize.f2fs` 的 usage 有 `-t target sectors`
与 `-s`（无参运行打印的，实测）。它们必须在 `userdata` **未挂载**时跑，也就是要在 recovery 或另一个系统里跑——
而「另一个系统」正是我们还没装的东西，这是个循环。**本机没有试过，也不建议在没备份的前提下试。**

每一步之后该看的量（都是只读）：

| 时机 | 检查点 | 现在的基线（实测） |
| --- | --- | --- |
| 缩文件系统前 | `fsck.f2fs -d 1` 的块数 / 是否有错 | 未跑（需要未挂载环境） |
| 缩分区后 | `blockdev --getsize64 /dev/block/by-name/userdata` | 491,519,012,864 B（目标 422,799,556,608 B） |
| 改表后 | `metadata` 起始 LBA 不变 | 4 KiB LBA **33,352**（512 B 单位 266,816） |
| 改表后 | GPT 的 `last_usable` / `backup_lba` / 条目数不变 | 124,444,666 / 124,444,671 / 32 |
| 改表后 | GPT 主区、备区的 sha256（**必然变**，用来确认只变了该变的部分） | 主 `1c581bca…`（LBA 0–5）、备 `29781fc2…`（LBA 124,444,667–124,444,671 = entry array + 零填充 + header） |
| 改表后 | 两个 entry array 的 CRC32（两侧必须相等，这是重建要复现的值） | `0x8b343166`（4096 B 全量） |
| 启动后 | `ro.crypto.state` 仍是 `encrypted`；`df -h /data` 容量变小但仍能挂载；`/data/misc/vold` 与 `/metadata/vold/metadata_encryption` 仍在 | 现在：`encrypted`、458G / 144G / 314G |

**（5）失效面。** 本机 `ro.boot.verifiedbootstate=orange`、`ro.boot.flash.locked=0`（实测）：解锁状态下 KeyMint 处于
可被降级/可被替换的信任状态，所以上面整段推理只在这个状态下成立；锁定设备的行为未验证。两件事会让旧备份作废：
改锁屏 PIN/图案（会轮换密钥），以及恢复出厂（重置 TEE 密钥与 `metadata` 内容）。**这两件事一旦发生，之前的 raw 备份就再也解不开了。**
（这两条是通用 Android 行为，本机未验证——但按最坏情况计划不需要验证。）

**（6）文件级恢复救不回什么（§3.1 备份口径的直接后果）**

| 东西 | 为什么救不回 | 本机能查到的 |
| --- | --- | --- |
| 应用私有数据（`/data/data/*`、数据库、登录态） | 非 root 的 `adb backup` 已被弃用/阉割；要完整拿得靠 root-aware 工具，而 root 的完整性在重分区后本身不保证 | — |
| 应用的 keystore 别名（银行/支付类 app 的设备锁） | 别名存在 **`userdata` 里**且绑 TEE：擦除后别名没了， app 只能重新绑定/重新登录 | `/data/misc/keystore` 里只有 `persistent.sqlite` / `timestamp` / `vpnprofilestore.sqlite`；`user_0` 在本机**不存在**（`ls` → `No such file or directory`），即还没有用户 keystore 条目 |
| DRM / 认证状态 | Widevine 的 device-provisioned 凭据在 TEE，恢复出厂时重签，它不是文件 | DRM 服务在跑（`init.svc.mediadrm=running`）；`dumpsys media.drm` 服务不存在，等级**查不到** |
| 已下载的离线 DRM 内容 | 与上一条绑定（换机/重置就要重下） | — |

一句话：**文件级备份能救的是「你导出的文件」，救不回「app 认这台机器」的那部分。**
重分区之后，银行类 app 的设备绑定、微信的设备锁、DRM 离线片都要重新授权——这部分损失要在决策时先认下来，
而不是到时候再发现。

## 7. 与现有工作的关系（引用，不复制）

| 项目 | 它做了什么 | 我们能用的部分 | 不能照抄的部分 |
| --- | --- | --- | --- |
| `yzddmr6/onepluspad-2pro-mainline` | 在 **OPD2413** 上做 Android + Ubuntu 双系统：KernelSU 侧切换器、要求占用 **A 槽**、给 Android 留 **≥16 GiB**；README 自己写明写入失败会让 switcher 停摆且**没有自动回滚** | 「占 A 槽、留 ≥16 GiB」这两个取舍的量级；切换器失败模式的教训 | 机型不同（OPD2413 ≠ OPD2511）；它的切换器是 Android 侧方案，本文按 §4 选了 UEFI 菜单；它的具体分区布局本机没验证 |
| 本仓库 `docs/boot-image.md` | `boot_b` 是 v4 头、`ramdisk_size=0`、kernel 字段 39.26 MiB、14 个 FDT、dtbo 10 个 overlay | 打包第二个 OS 的 `boot_a` 时按 v4 写，payload 进 kernel 字段 | 96 MiB 的 `boot_a` 装不下「kernel + 96 MiB 未压缩载荷」，见 §3.3 |
| 本仓库 `docs/device.md` / `board.toml` | 板级事实与 ADT 输入（`0xC7800000` 内核窗口等） | 第二个 OS 侧要用的内存窗口 | 那些窗口是「实测布局、硬件未验证」，不是「能用的内存」 |

## 8. 未验证 / 待测（按优先级）

| # | 问题 | 怎么变成实测 | 为什么挡路 |
| --- | --- | --- | --- |
| 1 | ABL 是否引导 `uefi_a`/`uefi_b`、是否校验 | 打一个只打印的 UEFI 镜像进 `uefi_a`，串口看有没有字（**有砖风险，需先确认 ABL 的回退行为**） | §4/§5 的整个前提 |
| 2 | 加密 f2fs 能否无损缩容 | 在一台同型号机器上试；或直接按「擦除重建」计划（推荐） | 决定第一次重分区是否必然丢数据 |
| 3 | 改过 GPT 之后 OTA 是否接受 | 改完做一次整包 OTA，比对 `super`/`boot_a`/GPT | 决定这套方案能不能长期用 |
| 4 | `recovery_a`（100 MiB）能否被单独引导，值不值得拿它换 A 槽 | 写一个可识别的镜像进 `recovery_a`，试 `fastboot reboot recovery` 与 `misc` 的 `bootonce-*` | 若能，第二个 OS 可以不用占 A 槽、Android 保留 A/B 回退；代价是失去原厂 recovery |
| 5 | UEFI 里能否 chainload 原厂 `uefi_b`（"Android (B)" 菜单项） | 实现后真机验证 | 没有它，菜单就是单向门 |
| 6 | `*-cow` 快照是否已合并完 | 重启后重跑 `lpdump`，看 `cow` 组是否消失 | 合并期间不能搬 `super`/`userdata` |
| 7 | 第二个 OS 的电源管理/温度 | 真机跑起来之后才谈得上 | 影响可用性，不影响可行性 |

## 9. 我没做的事（明确边界）

- 没有重分区、没有 `dd` 写任何分区、没有动 `vbmeta`、没有 `fastboot` 操作、没有改 GPT。
- 没有把任何厂商二进制放进仓库：`uefi_a` 只读了前 64 字节和 `strings` 前 5 行，两样都贴在 §2.4。
- 没有把 `evidence/` 当自己的目录：本次抓到的原始输出贴在附录 A，需要落成文件的话交给管 `evidence/` 的同事。

## 附录 A：本次抓到的原始输出（可直接复现）

```
$ adb shell 'getprop ro.boot.slot_suffix'
_b
$ adb shell 'getprop ro.boot.verifiedbootstate'
orange
$ adb shell 'getprop ro.boot.flash.locked'
0
$ adb shell 'getprop ro.boot.dynamic_partitions'
true

$ adb shell "su -c 'readlink /dev/block/by-name/super'"
/dev/block/sda14
$ adb shell "su -c 'readlink /dev/block/by-name/userdata'"
/dev/block/sda15
$ adb shell "su -c 'readlink /dev/block/by-name/misc'"
/dev/block/sda3

$ adb shell "su -c 'cat /sys/class/block/sda/size'"
995557376
$ adb shell "su -c 'cat /sys/class/block/sda15/start'"
35559264
$ adb shell "su -c 'cat /sys/class/block/sda15/size'"
959998072

$ adb shell "su -c 'blockdev --getsize64 /dev/block/by-name/super'"
16626221056
$ adb shell "su -c 'blockdev --getsize64 /dev/block/by-name/userdata'"
491519012864
$ adb shell "su -c 'blockdev --getsize64 /dev/block/by-name/metadata'"
67108864

$ adb shell "su -c 'lpdump'" | head -6
Slot 1:
Metadata version: 10.2
Metadata size: 2472 bytes
Metadata max size: 65536 bytes
Metadata slot count: 3
Header flags: virtual_ab_device
# Name: 共 25 行 = 22 个逻辑卷（17 个 *_b + 5 个 *-cow）+ 3 个组名（default / qti_dynamic_partitions_b / cow）

$ adb shell "su -c 'df -h /data /metadata'"
Filesystem       Size Used Avail Use% Mounted on
/dev/block/dm-78 458G 144G  314G  32% /mnt/pass_through/0/emulated
/dev/block/sda10  62M  43M   19M  70% /metadata

$ adb shell "su -c 'cat /proc/mounts'" | grep ' /data '
/dev/block/dm-78 /data f2fs rw,lazytime,seclabel,nosuid,nodev,noatime,…inlinecrypt,… 0 0

$ adb shell "su -c 'cat /sys/class/block/sda/queue/logical_block_size'"
4096
$ adb shell "su -c 'dd if=/dev/block/sda bs=4096 skip=1 count=1 2>/dev/null | od -An -tx1 -N96'"
 45 46 49 20 50 41 52 54 …        # "EFI PART"
# 解出的字段（小端）：
#   current_lba   = 1            backup_lba  = 124444671
#   first_usable  = 6            last_usable = 124444666
#   entry_lba     = 2            num_entries = 32     entry_size = 128
#   header CRC32  = 0x7f25e0e2

$ adb shell "su -c 'dd if=/dev/block/sda bs=4096 count=6 2>/dev/null | sha256sum'"
1c581bca6fba36a69d7c7b68d0e05c4e9adb600a55ee6070aa3c28793b49201a  -   # 主 GPT：LBA 0–5
$ adb shell "su -c 'dd if=/dev/block/sda bs=4096 skip=124444667 count=5 2>/dev/null | sha256sum'"
29781fc22ade49c3c634a1fcda6a44266943ee81be944f610cb5ca536045192f  -   # 备 GPT：LBA 124,444,667–124,444,671

$ adb shell "su -c 'dd if=/dev/block/sda bs=4096 skip=124444671 count=1 2>/dev/null | od -An -tx1 -N96'"
 45 46 49 20 50 41 52 54 …        # "EFI PART"
# 备份 header 解出的字段（小端）：
#   current_lba   = 124444671    backup_lba  = 1
#   first_usable  = 6            last_usable = 124444666
#   entry_lba     = 124444667    num_entries = 32     entry_size = 128
#   header CRC32  = 0x99b4ff1d
# 注意 entry_lba 是 124444667，不是“backup_lba − 1”推出来的 124444670：后者实测全零。

$ adb shell "su -c 'dd if=/dev/block/sda bs=4096 skip=124444667 count=1 2>/dev/null | od -An -tx1 -N16'"
 42 e7 86 2c 5e 74 dd 4f bf d8 b6 a7 ac 63 87 72   # 备份 entry array 的第一个条目（= sda1 `ssd` 的 type GUID）

$ adb shell "su -c 'dd if=/dev/block/sda bs=4096 skip=2 count=1 2>/dev/null | base64'"        # 主 entries（LBA 2）
$ adb shell "su -c 'dd if=/dev/block/sda bs=4096 skip=124444667 count=1 2>/dev/null | base64'" # 备 entries（LBA 667）
# 两块各 4,096 B，字节级完全相同；CRC32（binascii.crc32）两侧都是 0x8b343166
# 小心：用 od 抓 4 KiB 很容易被行宽截断，截断后算出来是 0xe284027c 这种“看着像”的错值（我自己踩了一次），
#       要算 CRC 就整扇区抓够 4,096 B 再算。

$ adb shell "su -c 'sgdisk --print /dev/block/sda'" | head -7
Disk /dev/block/sda: 124444672 sectors, 474.7 GiB
Sector size (logical/physical): 4096/4096 bytes
Partition table holds up to 32 entries
First usable sector is 6, last usable sector is 124444666
Partitions will be aligned on 2-sector boundaries
Total free space is 0 sectors (0 bytes)
# 本机 sgdisk 是 1.0.9.2，**只认长选项**：`-p` / `-i` / `-v` 都报 invalid option，`--print` 可用。

$ adb shell "su -c 'cat /sys/class/block/sda10/start'"        # metadata 起点，512 B 单位
266816                                                        # = 4 KiB LBA 33,352
$ adb shell "su -c 'ls /data/misc/vold /metadata/vold/metadata_encryption /data/unencrypted'"
/data/misc/vold:
user_keys
/metadata/vold/metadata_encryption:
key
/data/unencrypted:
key
mode
per_boot_ref
ref

$ adb shell "su -c 'for t in fsck.f2fs resize.f2fs dump.f2fs sgdisk lpdump; do command -v $t; done'"
/system/bin/fsck.f2fs
/system/bin/resize.f2fs
/system/bin/dump.f2fs
/system/bin/sgdisk
/system/bin/lpdump
$ adb shell "su -c 'resize.f2fs'"        # 无参只打印 usage
Usage: resize.f2fs [options] device
  -s safe resize (Does not resize metadata)
  -t target sectors [default: device size]
```

推导（算术，可用上面的数字复算）：

- `userdata` 终点（4 KiB LBA）= (35,559,264 × 512 + 491,519,012,864) / 4096 − 1 = **124,444,666** = GPT 的 `last_usable`。
- 备份 GPT：header 在 LBA 124,444,671（`current_lba=124444671`、`backup_lba=1`、CRC32 `0x99b4ff1d`），它自己写着
  `partition_entry_lba=124,444,667`，所以 entry array 在 124,444,667，668–670 是零填充。
  不要套公式推成 124,444,670：那一个扇区实测是全零。`sgdisk --print` 也印证 `Total free space is 0 sectors`。
- `super` 已分配 = 16,055,619,584 B（22 个逻辑卷）；`super` 容量 = 16,626,221,056 B → 余 **570,601,472 B（544.2 MiB）**。
- `*-cow` 合计 = 4,329,672,704 B（4.032 GiB）；非快照 17 个卷合计 11,725,946,880 B（10.921 GiB）。
- 建议切分：新分区 = 124,444,666 − 107,667,456 + 1 = 16,777,211 LBA × 4096 = 68,719,456,256 B = **63.99998 GiB**
  （比 64 GiB 少 5 个 LBA = 20 KiB，因为起点取到 1 MiB 对齐）；
  `userdata` 新长度 = 107,667,455 − 4,444,908 + 1 = 103,222,548 LBA = 422,799,556,608 B = **393.76 GiB**。
