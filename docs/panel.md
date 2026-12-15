# 面板与触控：opd2511 实测记录

采集时间：2026-12-15 16:07–16:16（Asia/Shanghai），设备为在跑的 OPD2511（`OP6546L1` / `canoe`），序列号按 `docs/device.md` 的约定隐去。

**原始输出**：本文每个表格背后的命令输出都在 `evidence/panel/` 下（同一天，8 个文件：`2026-12-15-panel-identity.txt`、`-drm-dsi-modes.txt`、`-dsi-clocks.txt`、`-panel-timings.txt`、`-panel-dmesg.txt`、`-touch-binding.txt`、`-touch-proc.txt`、`-panelchaplin-list.txt`），可以直接 diff。

**采集纪律**：本文件里每一个数字都来自一次**只读**命令。`su -c` 只用于提权读节点（`/proc/touchpanel/*`、`/proc/device-tree/*`、debugfs），没有写过任何一个 `/proc` 节点；`getevent`、`report_rate_test` 这类需要交互或需要先写入参数的接口一律没碰，因此也没有任何"打点测得的帧率"。

---

## 1. 点亮路径：先 GOP，再 GPU 合成，DSI/IRIS 不在 bring-up 关键路径上

| 阶段 | 屏幕上出现的东西 | 需要什么 | 本机证据 |
| --- | --- | --- | --- |
| A | UEFI 阶段第一帧（文字/色块） | UEFI 直接往 GOP framebuffer 写，不需要 DSI 驱动、不需要面板时序 | **继承**：同平台 SM8850 移植（`ky554640/UniXNU-lafa`、`ShueiTsuki/data-a-live` pandora）都是先在 GOP 上出图。本机**未验证**（XNU/自定义 UEFI 尚未在本板跑过） |
| B | 可滚动的文字界面 | 上面的 framebuffer 线性写给合成器；面板参数仍然是固件里那套，不归我们管 | 继承同上，本机未验证 |
| C（可选，后做） | 原生 DSI 自主驱动 | 面板时序 + DSC + PHY + TE，全部要自己写 | 本机只测到"面板正在以某套参数工作"，那套参数**不在**可读的 `/proc/device-tree` 里（见 §7） |

结论写清楚：**bring-up 不需要先做 DSI/IRIS**。§3–§6 的面板数据在阶段 A/B 里只是"知道屏是谁、有多大、亮着的时候链路是什么样"，用来将来写原生驱动，而不是点屏的前提。凡是"GOP 能点屏"这类跨设备经验，本文件一律标 **继承**，不冒充本机实测。

---

## 2. 实测事实：面板身份

| 项目 | 值 | 命令 | 状态 |
| --- | --- | --- | --- |
| 面板 DT 节点名 | `qcom,mdss_dsi_panel_XN251_P_D_A0024_vid`（Model 段 `XN251_P_D_A0024`，后缀 `vid` = video mode） | `adb shell "su -c 'cat /proc/device-tree/chosen/bootargs'" \| tr '\0' '\n' \| grep msm_drm.dsi_display0` | 实测 |
| PanelID / PcbVersion / PanelSN | `PanelID-0x00AC8000` / `PcbVersion-0x28` / `PanelSN-0x0000000000000000` | 同上（同一条 bootargs） | 实测 |
| 驱动侧面板名 | `XN251 p d dsc video mode panel` | `adb shell "su -c 'dmesg \| grep -i oplus_tp_panel_power_off_cs_off'"` | 实测 |
| 逻辑分辨率 | 2400 x 3392（竖屏），`Physical size: 2400x3392`，`Physical density: 420` | `adb shell wm size; adb shell wm density` | 实测 |
| 物理尺寸 | 27 cm x 19 cm（EDID 基本显示参数段），对角线 ≈ 33 cm ≈ 13.0 in；与框架 dpi 315.85 x 314.44 自洽 | `adb shell "su -c 'od -An -tx1 -v /sys/class/drm/card0-DSI-1/edid'"`（字节 21/22） | 实测（EDID 为平台合成块，见 §7） |
| 圆角 | 四角 radius 79 px，圆心 (79,79) / (2321,79) / (2321,3313) / (79,3313) | `adb shell dumpsys display` → `roundedCorners` | 实测 |
| 峰值亮度 | `mMaxLuminance=500.0`（框架 HDR 能力，不是面板 datasheet） | `adb shell dumpsys display` → `HdrCapabilities` | 实测（框架上报值） |

原始输出：`evidence/panel/2026-12-15-panel-identity.txt`（bootargs、MDSS 节点名、TE/demura 字节、lane-config）。

## 3. 实测事实：模式与刷新率

| 项目 | 值 | 命令 | 状态 |
| --- | --- | --- | --- |
| DRM 模式列表 | `3392x2400x{30,48,50,60,90,120,144}vid`，共 7 档，全部 video mode（后缀 `vid`） | `adb shell "su -c 'cat /sys/class/drm/card0-DSI-1/modes'"` | 实测 |
| 连接器状态 | `connected` / `enabled` / `dpms: Off`（采集时屏幕为灭屏状态） | `cat /sys/class/drm/card0-DSI-1/{status,enabled,dpms}` | 实测 |
| 框架模式表 | 7 个 `DisplayMode`，全部 2400 x 3392，fps = 30/48/50/60/90/120/144；`defaultModeId 1`（120 Hz） | `adb shell dumpsys display` → `supportedModes` / `mSupportedRefreshRates` | 实测 |
| HWC 当前模式 | `activeMode={id=0, resolution=3392x2400, vsyncRate=120.00 Hz, dpi=314.44x315.85}`；`mDisplayModePtr` 曾为 `id=4 … 60.00 Hz`（采集瞬间在 60 Hz） | `adb shell dumpsys SurfaceFlinger` → `Pacesetter Display` | 实测 |
| 合成器旋转 | 图层 `bounds={0,0,2400,3392}`，`toDisplayTransform={ROT_270}`；`installOrientation ROTATION_270` | 同上 + `dumpsys display` | 实测 |
| 色彩模式 | 支持 `NATIVE(0)` / `SRGB(7)` / `DISPLAY_P3(9)`，当前 `SRGB(7)` | `adb shell dumpsys SurfaceFlinger` → `color modes` | 实测 |
| HDR 类型 | `supportedHdrTypes=[1,2,3,4]`（框架枚举：HDR10 / HDR10+ / HLG / Dolby Vision） | `adb shell dumpsys display` | 实测 |

原始输出：`evidence/panel/2026-12-15-drm-dsi-modes.txt`（`modes`/`status`/`enabled`/`dpms`/`connector_id=70`/`ls -la`/EDID 十六进制）。

> 注意方向：DRM/DSI 原生扫描是 **3392 宽 x 2400 高**（`modes` 文件与 HWC `activeMode` 都是这个顺序），`wm size` 的 2400x3392 是 Android 侧旋转 270° 后的逻辑值。写驱动时按 3392x2400 理解 timing，按 2400x3392 理解 UI。

## 4. 实测事实：DSI 链路、时钟与 DSC

| 项目 | 值 | 命令 | 状态 |
| --- | --- | --- | --- |
| DSI 控制器 / PHY / MDP 地址 | `qcom,mdss_dsi_ctrl0@9ac0000`、`qcom,mdss_dsi_phy0@9ac1500`、`qcom,mdss_mdp@9800000`（另有 `ctrl1@9ac3000` / `phy1@9ac4500` 存在但无屏） | `adb shell "su -c 'ls /proc/device-tree/soc \| grep -iE \"mdss\|dsi\|disp\"'"` | 实测 |
| data lane 数 | 4（`qcom,platform-lane-config` 有 4 组 lane 配置：`0a0a0000` x4 + `8a8a0000`） | `adb shell "su -c 'od -An -tx4 /proc/device-tree/soc/qcom,mdss_dsi_phy0@9ac1500/qcom,platform-lane-config'"` | 实测 |
| PHY SSC 模式 | `down-spread`（同目录 `qcom,dsi-pll-ssc-mode` 字符串） | 同上目录 `strings`/`od` | 实测 |
| byte clock（120 Hz 时） | `dsi0_phy_pll_out_byteclk = 170,504,946 Hz` | `adb shell "su -c 'grep dsi0_phy_pll /dev/scene/debug/clk/clk_summary'"`（debugfs 挂载在 `/dev/scene/debug`，不是 `/sys/kernel/debug`） | 实测 |
| dsi clock | `dsi0_phy_pll_out_dsiclk = 227,339,928 Hz`（= byteclk × 4/3，算术关系） | 同上 | 实测 |
| 每 lane 比特时钟（**不是**像素时钟） | 1,364,039,568 bit/s ≈ 1.364 Gbps/lane = byteclk × 8（bit clock = 8 × byte clock，**定义关系**，不是我的推算）；链路合计 4 × 1.364 = 5.456 Gbit/s。它是链路速率，隐含的 bpp 见 §4.1 | 由上两行按定义换算 | 实测（byteclk）+ 定义关系 |
| 交叉验证 | `dmesg` 里 `dsi_display_set_mode … :0 d40 960 78 514d9792` → 模式 0、0xd40=3392、0x960=2400、0x78=120 fps、0x514d9792=1,364,039,570 Hz，与 byteclk×8 只差 2 Hz | `adb shell "su -c 'dmesg \| grep -iE \"dsi\|dsc\|panel\""'` | 实测（日志原文）+ 推导 |
| DSC | 日志里 `_dce_dsc_setup` 与 4 次 `_dce_dsc_setup_single`（末位 0/1/2/3）→ DSC 使能且至少 4 片；与 `/odm` 里 `…_dsc_video_mode_panel` 的命名一致 | 同上 | 实测（"≥4 片"是观察，slice 几何未知） |
| TE 引脚 | `qcom,platform-te-gpio = <0x30 0x56 0x00>` → TLMM GPIO 86，flags 0 | `adb shell "su -c 'od -An -tx1 /proc/device-tree/soc/qcom,dsi-display-primary0/qcom,platform-te-gpio'"` | 实测 |
| Demura | `qcom,demura-panel-id = 01 22 e7 00 00 00 04 71`（属性存在且非空 → 面板走 demura 补偿） | 同目录 `qcom,demura-panel-id` | 实测（含义未解） |
| 供电轨节点 | `vdd-supply` / `vddio-supply` / `vci-supply` / `tvdd-supply`，以及 `dsi_panel_pwr_supply`、`oplus_dsi_panel_custom_pwr_supply`、`display_gpio_regulator@1/@2` 节点存在 | `adb shell "su -c 'ls /proc/device-tree/soc/qcom,dsi-display-primary0/'"` | 实测（只有节点名，**没有**电压/时序值） |
| 屏幕侧 EDID | 128 字节，无扩展块；厂商 ID 解为 `QCM`（与 `dumpsys` 的 `manufacturerPnpId=QCM` 一致），名字描述符为 `XN251 p d dsc` | `adb shell "su -c 'od -An -tx1 -v /sys/class/drm/card0-DSI-1/edid'"` | 实测 |

原始输出：`evidence/panel/2026-12-15-panel-identity.txt`、`-dsi-clocks.txt`、`-panel-timings.txt`。

### 4.1 面板时序（实测：内核应用模式时自己打印的，**不是**从 dtbo 猜的）

`adb shell "su -c 'dmesg | grep \"dsi_display_set_mode \[msm_drm\]\"'"` 会打出应用每一档模式时的七个字段。已抓到两档（已滚出 ring buffer 的那几行已落盘在 evidence 里）：

| 字段 | 120 Hz | 60 Hz |
| --- | --- | --- |
| hactive / vactive | 3392 / 2400 | 3392 / 2400 |
| h_sync_width | 64 | 64 |
| h_front_porch / h_back_porch | 100 / 104 | 100 / 104 |
| v_sync_width | 2 | 2 |
| v_back_porch | 272 | 272 |
| v_front_porch | 26 | **2726** |
| `clk_rate`（日志字段） | 1,364,039,570 | 1,364,039,570 |

推导（算术，非读数）：**htotal = 3392+64+100+104 = 3660**；**vtotal = 2700 @120 Hz / 5400 @60 Hz**；两档的 `htotal × vtotal × fps` **完全相同 = 1,185,840,000 Hz** —— 60 Hz 靠 VFP 从 26 展开到 2726 来保持同一 pclk，这是“这七个字段是真时序”的最强内证。

**为什么上表的 1.364 Gbps 与本节的 1.18584 GHz 不矛盾：比特时钟不是像素时钟。** `clk_rate` / byteclk×8 = 1,364,039,568 bit/s 是**每 lane 的链路比特时钟**，与面板像素时钟是两个量，中间隔着 DSC 的压缩比。把它换算成 bpp，两种口径都得算一遍（链路合计 4×1.364 = 5.456 Gbit/s）：

| 口径 | 像素率 | 隐含 bpp | 不压缩 24bpp 需 | 8bpp(DSC 3:1) 需 |
| --- | --- | --- | --- | --- |
| 只算有效像素 3392×2400×120 | 976.90 Mpx/s | **5.59 bit/px** | 每 lane 5.86 Gbps | 每 lane 1.95 Gbps |
| 算上消隐 3660×2700×120 | 1,185.84 Mpx/s | **4.60 bit/px** | 每 lane 7.115 Gbps | — |

两种口径都落在 6 bpp 以下，而 DSC 4:4:4 的常见下限是 8 bpp —— 所以“4 lane + 24bpp + 标准 DSC”这三个假设里至少有一个不成立（也可能是这两档并未满 4 lane 在跑，或 `clk_rate` 的口径与我的理解不同）。**因此本文的结论只有两句**：pclk 只从 htotal×vtotal×fps 取（1,185,840,000 Hz，两档一致，内证成立）；DSI 的 bpp/压缩比**不推导**，归 §7 第 2 项，等 dtbo 的 `qcom,mdss-dsc-bit-per-pixel` 或硬件测量来定。

原始输出：`evidence/panel/2026-12-15-panel-timings.txt`（原始行 + 上面的算术）。

## 5. 实测事实：触控与笔

| 项目 | 值 | 命令 | 状态 |
| --- | --- | --- | --- |
| compatible | `novatek,nf_nt36536`（bootargs：`oplus_bsp_tp_custom.dsi_display0=…:novatek,nf_nt36536`、`touch_panel0=0:novatek,nf_nt36536:`） | `adb shell "su -c 'cat /proc/device-tree/chosen/bootargs'" \| tr '\0' '\n' \| grep -i touch` | 实测 |
| 挂载的 SPI 控制器 | `spi19.0`，路径 `/sys/devices/platform/soc/1ac0000.qcom,qupv3_4_geni_se/1a80000.spi/spi_master/spi19/spi19.0` → **SPI 基址 0x1a80000**，属 QUPv3_4 GENI SE（`1ac0000`） | `adb shell "su -c 'readlink -f /sys/bus/spi/devices/spi19.0'"` | 实测 |
| 驱动绑定 | `/sys/bus/spi/devices/spi19.0/driver -> …/drivers/novatek,nf_nt36536`，`modalias = spi:nf_nt36536` | `adb shell "su -c 'ls -l /sys/bus/spi/devices/spi19.0/driver; cat /sys/bus/spi/devices/spi19.0/modalias'"` | 实测 |
| 中断 | `/proc/interrupts` 里 `touch-00` 挂在 **msmgpio 158, Edge**（另有 `spi_geni` 走 GICv3 SPI 888） | `adb shell "su -c 'grep -iE \"touch\|spi\|nv_\" /proc/interrupts'"` | 实测 |
| 原始坐标量程 | X 0..23999，Y 0..33919（即 24000 x 33920 计数 = 每像素 10 计数），`Slot 0..9` → 10 点，`TouchMajor 0..255` | `adb shell dumpsys input` → `Device 6: touchpanel` / `Raw Touch Axes` | 实测 |
| 笔节点 | `touchpanel_pen`，`phys=touchpanel_pen_phys_main`，同量程 X/Y，`Pressure 0..16383`、`Distance 0..1`、`TiltX/TiltY 均为 -60..60`，`Sources: KEYBOARD \| TOUCHSCREEN \| STYLUS` | `adb shell dumpsys input` → `Device 7`；`ls /sys/class/input/input6/phys` | 实测 |
| SPI 绑定的第二处佐证 | `dumpsys input` 里 `Device 6: touchpanel` 的 `SysfsRootPath` 就是 `…/1ac0000.qcom,qupv3_4_geni_se/1a80000.spi/spi_master/spi19/spi19.0` | `adb shell dumpsys input` → `SysfsRootPath` | 实测 |
| 输入设备清单 | `input4=touchpanel`、`input5=touchpanel_kpd`、`input6=touchpanel_pen`、`input41=OPPO Pencil 3`（`phys=<bt-addr>`、`uniq=<uniq>` → **蓝牙笔，与 digitizer 是两条链路**） | `adb shell "su -c 'grep -H . /sys/class/input/input*/name /sys/class/input/input*/phys /sys/class/input/input*/uniq'"` | 实测 |
| 驱动自报状态 | `/proc/touchpanel/probe_status = 0`、`incell_panel = 3`（OPPO 私有枚举，含义未解） | `adb shell "su -c 'cat /proc/touchpanel/probe_status /proc/touchpanel/incell_panel'"` | 实测（值原样记录） |
| 厂商可调接口 | `/proc/touchpanel/` 35 个节点，含 `debug_info/report_rate_test`、`sensitive_level`、`smooth_level`、`pencil_connected`；`debug_info/report_rate_test` 读出 0 字节，`dmesg` 说 `get_frame_num or report_rate_test_time is 0` → **要先写入参数才能读**（直接读会阻塞，本次用 `timeout 5` 保护），故未测 | `adb shell "su -c 'ls /proc/touchpanel /proc/touchpanel/debug_info'"` | 实测（接口存在，值未取） |

原始输出：`evidence/panel/2026-12-15-touch-binding.txt`（`spi19.0`/驱动/IRQ/输入设备名）+ `2026-12-15-touch-proc.txt`（节点清单、`probe_status`、量程、笔的 tilt）。

## 6. 厂商固件与配置（只记路径/大小/sha256，**不入库**）

`adb shell "su -c 'cd /odm/firmware/tp/25926 && ls -l && sha256sum *'"`：

| 文件 | 大小 (B) | sha256 |
| --- | --- | --- |
| `FW_NT36536_HUAXING.img` | 258256 | `768ffdf8731a3185b4bcca786422f748c235c97d762ca3f92be1d12e3876b20c` |
| `FW_NT36536_HUAXING_FAE.img` | 258048 | `088a37a8f935f80c050f00e71fa9589d60dce7fa5f06dfddb736242433c52eff` |
| `FW_NT36536_HUAXING_TEST.bin` | 258048 | `144c9d8d5d88fe4dec0d0c3a110464715fe600d2ad0eb62ba5a1996a8230acbe` |
| `LIMIT_NT36536_HUAXING.img` | 200280 | `4732c2494ed805537d203de744b24672d758753e8cac4b2459499861708d4eb9` |
| `sys_edge_touch_config.xml` | 21557 | `76352a334e31327652b8a9fe706484503793a8c5562faef8090201dd7b0ba0b7` |
| `sys_touch_scene_config.xml` | 5959 | `8f7864b8936d0d47b816eb46897d182361d5dc902953bc3ad5662fdabab4795e` |

其他相关路径（同样只记事实，不复制）：

| 路径 | 大小 | 说明 |
| --- | --- | --- |
| `/odm/etc/display/qdcm_calib_data_XN251_p_d_dsc_video_mode_panel.json` | 1043913 B，sha256 `19ae8aa4027cc6919f7d52e09b12f17c860cea3a0093729231d50f63d36bbc35` | QDCM 色彩标定 |
| `/odm/etc/PanelChaplin/` | 67 个文件 | 面板调校（**已逐个查过，无时序表**，见下） |
| `/odm/firmware/wireless_pen/25926/mt5806_firmware.bin` | — | 无线笔（MT5806）固件 |
| `/odm/firmware/tp/25926/sys_touch_scene_config.xml` | 5959 B | 只含 `pen_sensitive_level` / `touch_leave_jitter` / `set_package_type` 三个场景参数，version `2026031101`；**没有任何刷新率/报告率常量** |

> 缺项：任务说明里提到的 `ltm_config_*_panel.xml` 在本机 `/odm/firmware` 下**找不到**（`find /odm -iname "*ltm*"` 无结果）。面板侧的调校在 `/odm/etc/PanelChaplin`，已逐个看过（§6.1）：是色彩/标定，不含时序。

### 6.1 `/odm/etc/PanelChaplin` 里到底有什么（逐个看过了）

`adb shell "su -c 'ls -la /odm/etc/PanelChaplin'"` → 67 个条目，**全是平铺文件，没有子目录**（`AdjustValue`、`Lut3D_311/312`、`_HS` 都是文件）。完整清单与头部字节：`evidence/panel/2026-12-15-panelchaplin-list.txt`。

| 文件类 | 例子 | 大小 | 内容（看头部字节得出） | 是否含时序 |
| --- | --- | --- | --- | --- |
| 主配置 | `panelchaplin` | 16332 B | **纯文本 `key=value`**：`LogLevel=1`、`ParamVersion=5`、`FWVersion=2122720`、`PanelCalibration=1`、`DualInterpolation=1`、`GammaCorrection=1`、`ReplaceOdf=1`、`ReplaceIndex=6, 7`、`TargetOdf=5`；键名全形如 `XN251_p_d_dsc_video_mode_panel_<模式>_<nit>` / `…_readmode_srgb` / `…_GameEnhanceXY` | **否**（只有标定开关到文件的映射） |
| `.odf` | `XN251_p_d_dsc_video_mode_panel_1_max.odf` | 510 B | 不透明二进制，float 三元组（亮度/色度标定，每行 12 字节） | 否 |
| `_pGC` / `Dark_Eye_*` / `Game_*` | `…_Vivid_pGC.txt` | 4.5–145 KB | gamma / 护眼 / 游戏模式的数值表 | 否 |
| `_HS` | `…_panel_HS`、`…_game_color_enhance_HS` | 25926 / 25920 B | **纯文本偏移表**：`od -c` 看到几乎全是 `0`，偶有 `-2`（行数×3 字节） | 否 |
| `AdjustValue` | — | 1078 B | 全 `0` 的调节表 | 否 |
| `Lut3D_311/312` | — | ~153 KB | 3D LUT 二进制 | 否 |

**结论（对应 §7 第 1–2 项）**：PanelChaplin 是色彩/标定侧的东西，porch、vtotal、DSC slice 几何**一个都没有**；不透明二进制也不再往里猜。时序只能从 dtbo 的 `qcom,mdss-dsi-*` / `qcom,mdss-dsc-*` 属性取。

---

## 7. 未知 / 必须在硬件上测

| # | 未知项 | 为什么现在测不到 | 怎么测（下一步） |
| --- | --- | --- | --- |
| 1 | 30 / 48 / 50 / 90 / 144 Hz 五档的时序 | 只拓到 120 与 60 两档（§4.1）；其余五档采集期间没被应用过，dmesg 里自然没有。面板节点 `qcom,mdss_dsi_panel_XN251_P_D_A0024_vid` 在 **dtbo** 里，`/proc/device-tree` 下 `find -iname "*mdss*"/"*panel*"/"*XN251*"` 全部无结果（只有 `qcom,dsi-display-primary0` 用 phandle 指向它）；`/odm/etc/PanelChaplin` 的 67 个文件也逐个排除（§6.1） | 逐档切刷新率再抓 dmesg，或解 `vendor_boot`/`dtbo` 的 overlay |
| 2 | DSC 的 bpp / 压缩比 / slice 几何 | §4.1 把链路比特时钟换算成 bpp，得 5.59（只算有效像素）或 4.60（算上消隐），都低于 DSC 4:4:4 常见下限 8 bpp；哪个假设（lane 数 / bpp / `clk_rate` 口径）不成立未定。`_dce_dsc_setup_single` 只给片索引（0..3），不打印 bpp 与 slice 尺寸 | 解 dtbo 的 `qcom,mdss-dsc-bit-per-pixel` / `-slice-height` / `-slice-width` |
| 3 | 30/48/50/90/144 Hz 五档的时钟 | 只拓到 120 与 60 两档的 `clk_rate`（且两者**相同** = 1,364,039,570，与 §4.1 的 pclk 守恒一致）；其余五档没被应用过 | 逐档 `dumpsys display`+`clk_summary` 快照，或用 DT 里的 per-mode 时序 |
| 4 | 面板 reset / backlight / bias 使能引脚与上电次序 | `/proc/device-tree` 里只有 `dsi_panel_pwr_supply` 之类节点名，属性值（gpio、电压、延时）读不到 | 从 DTBO 取；或示波器量上电时序 |
| 5 | ESD 检测方式、TE 有效极性/频率 | `qcom,panel-te-source` 读出是空属性；ESD 走私有 ioctl | DTBO + 实测 TE 波形 |
| 6 | 触控 reset / int GPIO 号、供电轨 | `/proc/touchpanel` 不暴露；DT 里触摸节点在 dtbo | DTBO（`novatek,nf_nt36536` 节点的 gpio/interrupt 属性） |
| 7 | 触控报告率（标称 120/240 Hz？） | 唯一入口 `debug_info/report_rate_test` 需要先写入 frame_num/时间窗，属写操作，本次按只读纪律未做（直接读会阻塞，用 `timeout 5` 确认读出 0 字节） | 另行授权后用厂商接口测，或用 `getevent -t` 采样时间戳 |
| 8 | 笔的完整协议（BLE MT5806 与 digitizer 的 `Pressure 0..16383` 关系） | `input41` 是蓝牙设备，`input6` 是面板 digitizer，两者如何配对只在驱动里 | DTBO + 厂商 HAL 反查 |
| 9 | DT 里 `qcom,dsi-display-secondary*` 一套节点是否有第二块屏 | 本机 `/sys/class/drm` 只有 `card0-DSI-1`，无第二个 DSI 连接器 | 已在 DT 里，但无硬件对应；移植时不要照抄 |
| 10 | 面板实际亮度曲线 / demura 数据来源 | `qcom,demura-panel-id` 只给出 ID，补偿表在厂商分区 | 无需 bring-up；记录备查 |
| 11 | EDID 里的 DTD 是否可信 | DTD 解出 `hactive=64`，pixel clock 45.36 MHz，与 EDID 自称的 3392×2400 以及实测 pclk 1,185,840,000 Hz 都对不上 → 是平台合成模板 | **不要拿 EDID 做时序来源**，只取名字与物理尺寸 |

这 11 项里没有一项能靠继续读 `/proc` 或 `/odm` 旧路径直接得到；要么解包 dtbo，要么在设备/硬件上再测（含切刷新率与示波器）。原始输出见 `evidence/panel/`。

## 8. 采集方法备注（踩过的坑，后来者省时间）

1. debugfs 不在 `/sys/kernel/debug`，而是挂在 **`/dev/scene/debug`**（`mount | grep debug`）。`clk_summary` 因此是 `/dev/scene/debug/clk/clk_summary`。
2. `/proc/device-tree/soc` 对 uid `shell` 是 Permission denied，对 `su` **可读**（`docs/device.md` 的读取限制一节说的是 shell 用户）。
3. 面板同名节点的 `qcom,dsi-default-panel` 是 4 字节 phandle（`<0x0000083b>`），不是字符串；真正认面板靠 bootargs 的 `msm_drm.dsi_display0=`。
4. PowerShell 里给 `adb shell` 传带 `$i` 的循环会被本地先展开，用 `grep -H . /sys/.../input*/name` 这类一条命令代替 shell 循环最省事。
5. dmesg 里那批 `[drm:oplus_sde_evtlog_dump_limited]` 是 OPPO 的事件环回放，字段是裸十六进制；`d40/960/78` 这类值靠"和框架已知的 3392/2400/120fps 对得上"才敢解读，其余字段不解读。
6. 读 `/proc/touchpanel/debug_info/report_rate_test` 会**阻塞**（它在等一个帧窗口，参数为 0 时永远等不到）。要么 `timeout N cat`，要么不要读 —— 否则 `adb shell` 挂在那里，看起来像设备无响应。
7. dmesg 的 ring buffer 会**滚**：本文件引用的 `dsi_display_set_mode` 时序行在 20 分钟后就已滚出（16:44 再 grep 已无输出）。要抓时序就当场落盘到 `evidence/`，不要事后重跑——否则事后只能从已落盘的文件里转引，不能声称“刚测的”。

