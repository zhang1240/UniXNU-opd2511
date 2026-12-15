# 移植清单（opd2511）

按依赖顺序排列。每一项都必须能回答"实测到了什么、用什么命令测的"，否则不做。

## P0 — 让 UEFI 在真机点亮

- [ ] 提取本机 dtb/dtbo 集合（合订的 DT 数量以解包日志为准，本文不写第二套数字），确认 `qcom,msm-id` / `qcom,board-id`
- [ ] 在 `reserved-memory` 里找出 ≥128 MiB 连续窗口，填 `board.toml` 的 `load_base`
- [ ] 确认 `dram_size` / `owned_memory_size`
- [ ] Mu-Silicium 新增 `Platforms/Oppo/opd2511Pkg`，`MemoryMapLib` 按本机 `reserved-memory` 逐块对齐
- [ ] `fd` 产物路径与 `board.toml` 的 `[firmware].fd` 一致
- [ ] `fastboot boot boot.img` → GOP 上屏，记录第一帧

## P1 — XNU 入口

- [ ] `scripts/make-opd2511-adt.py` 生成 ADT，校验 GICv3 双地址与 19.2 MHz 时基
- [ ] prelink 去掉 AMFI（bring-up profile 做法同 erhai）
- [ ] Actions 里编 `kernel.macho`，payload 组装，重新打 `boot.img`
- [ ] 屏幕上读出 S1–S6 检查点（无串口机型只能靠屏）

## P2 — 板级外设

面板与触控的实测表、命令与未知项清单都在 **`docs/panel.md`**，本节的格子只写"还差什么"。

- [ ] 面板点屏路径：先 UEFI GOP framebuffer 上屏，再谈 GPU 合成；**bring-up 不需要 DSI/IRIS**（继承同平台 SM8850 移植 lafa/pandora，本机未验证，见 `docs/panel.md` §1）
- [x] 面板身份已实测（无需再做）：`qcom,mdss_dsi_panel_XN251_P_D_A0024_vid`（PanelID 0x00AC8000、PcbVersion 0x28），video mode，2400×3392 逻辑 / 3392×2400 DSI 原生，4 lane，DSC 使能（≥4 片），120 Hz 主模式，30/48/50/60/90/120/144 共 7 档刷新率，120 Hz 时 byteclk 170,504,946 Hz（≈1.364 Gbps/lane）。命令见 `docs/panel.md` §2–§4
- [x] 面板时序已实测两档（120 Hz / 60 Hz）：h_sync 64、hfp 100、hbp 104、vsync 2、vbp 272、vfp 26/2726 → htotal 3660、vtotal 2700/5400、pclk 1,185,840,000 Hz。原值与算术见 `docs/panel.md` §4.1（`clk_rate` 是 per-lane 比特率，**不是** pclk）
- [ ] 面板仍然缺的：30/48/50/90/144 五档时序、DSC 的 bpp/压缩比/slice 几何、init 序列、reset/backlight/bias 引脚与上电次序（`docs/panel.md` §7 第 1–5 项）
- [ ] 触控：IC 已实测为 `novatek,nf_nt36536`，挂在 **SPI 0x1a80000**（`spi19.0`，QUPv3_4 GENI SE `1ac0000`），IRQ 走 TLMM 158（`/proc/interrupts` 的 `touch-00`）；原始量程 24000×33920、10 点。仍缺 reset/int 引脚、供电轨、固件加载方式（`docs/panel.md` §5、§7 第 6–7 项）
- [ ] 笔：digitizer `touchpanel_pen`（Pressure 0..16383）与蓝牙 `OPPO Pencil 3` 是**两条**链路，协议未解（`docs/panel.md` §5、§7 第 8 项）
- [ ] UFS：`NativeUfs` probe，读出 userdata GPT magic
- [ ] GPU：Adreno 840，参数从 pandora 迁移（频点表、GMU 档位、chip id）
- [ ] PMIC / 按键 PON 映射

## P3 — 根文件系统与 userland

- [ ] `userdata-root.img` 与 `fastboot flash userdata`（**会清空该分区**）
- [ ] 账户种子与首次开机

## 纪律

1. 只 `fastboot boot`。刷分区只刷**当前槽**，并且只在确实需要长期使用时。
2. 不刷 `vbmeta`。OPPO/realme 的 vbmeta 是大端，`avbtool` 默认小端，写过一次就能进 EDL。
3. 闭源固件不入库，只记路径、大小、sha256。
4. 未实测的值留 `TODO(measure)`，不要用"看起来合理"的数字填。
