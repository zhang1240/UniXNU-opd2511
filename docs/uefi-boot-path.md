# UEFI boot path: why boot.img v1/v2 go logo → black → EDL

Written 2026-12-15 after two failed `fastboot boot`/`fastbootd flash boot_a` attempts
(v1 = Pakala-built FD, v2 = CanoePkg FD). Both showed the OPPO logo, then black, then
EDL within ~25 s; both times long-press power fell back to slot B. **Nothing here is
a boot success.** Two things are proven from local files; the rest is ranked
candidates.

## 1. What is actually inside our boot.img (measured locally)

From `boot-out/boot-v1.img` and `boot-out/boot.img` (both 1,150,976 B):

| Field | Value |
| --- | --- |
| magic / header_version | `ANDROID!`, v4 |
| kernel_size | 1,141,919 B (1.089 MiB) |
| ramdisk_size | 0 |
| header_size / signature_size | 0 / 4096 |
| kernel field at offset 4096 | starts with `1f 8b 08` — **gzip**, no ARM64 header |
| gzip stream | consumes 566,340 of the 1,141,919 B |
| decompressed | 3,145,792 B = **64-byte BootShim + 3,145,728-byte FD** |
| tail after gzip | 575,579 B — exactly the `opd2511-base.dtb` release asset |

The 64-byte shim decodes as: `adr x1, _Payload` (`x1 = load_base + 0x40`), branch to
`_Start`, `movz x5, #0xC790 lsl 16` (**FD_BASE = 0xC7900000**), compare, copy
`FD_SIZE = 0x300000` bytes 16 at a time from x4 to x5, `br x5`. No DSB, no IC
invalidate, no `nop` padding beyond two trailing `nop`s.

For comparison, the stock backup (`stock-boot/boot_b_stock.img`, 100,663,296 B):
kernel_size 41,236,992, ramdisk 0, and the kernel field at 4096 starts
`4d 5a 40 fa 19 84 84 14 …` with **`ARMd` at offset 56** — an uncompressed ARM64
Image with the standard header, and `signature_size = 0`.

## 2. Ranked candidate causes

### C1 (most likely): the kernel field is not an ARM64 Image — gzip + no header
Stock boots an uncompressed Image with the `ARMd` magic at +56. Our field is gzip
and `requires_kernel_header = false` deliberately omitted the header. Unless this
ABL's kernel loader decompresses gzip **and** tolerates a missing ARM64 header,
it executes `1f 8b …` as instructions (or refuses the image) and the unit falls to
EDL. No firmware code would run at all in that case — which matches the observed
instant black after the vendor logo.

This is the one thing that also explains the "contract mismatch" that made us set
`requires_kernel_header = false`: upstream Mu-Silicium's `BootShim.S` writes
`_StackSize = FD_SIZE`, while `unixnu bootimg`'s `compile_shim` requires
`image_size == len(shim) + FD_SIZE`. lafa's SM8850 fork solved exactly this by
patching BootShim.S (`_StackSize: .quad FD_SIZE + (_Payload - _Head) [+ payload]`,
`_StackBase: .quad LOAD_BASE`), then using the header path.

What C1 implies for the fix:
- `kernel_compression = "none"` in the overlay toml (so the header is at offset 0),
- `requires_kernel_header = true`,
- a BootShim patch (in `uefi/` as an overlay, not by editing Mu-Silicium) that makes
  `_StackSize = FD_SIZE + (_Payload - _Head)` and `_StackBase = LOAD_BASE` so
  `compile_shim`'s check passes, mirroring lafa's `embed-payload.patch` hunks.

### C2 (certain bug if C1 is fixed and BootShim runs): FD_BASE overlap corrupts the FD
The shim loads from `load_base = 0xC7800000`. After the 64-byte shim, the FD
occupies `0xC7800040 … 0xC7B00040`. `FD_BASE = 0xC7900000` is only 0xFFFC0
(1,048,512 B) above the source, while the copy is FD_SIZE = 3,145,728 B, forwarded
16 bytes at a time (`ldp [x4],#16; stp [x5],#16`). When `x4` reaches `0xC7900000`
it reads bytes already overwritten by the first ~1 MiB written to `0xC7900000` —
a self-overlapping forward copy. The copied FD is corrupted before `br x5`.

So `[uefi_fd].base = 0xC7900000` is wrong for a 64-byte shim. Consistent values:
- `FD_BASE = load_base + shim_size` (`0xC7800040` with C1 header this grows) — the
  shim then takes `beq _Entry` and never copies; the FD must already be at that
  address (i.e. ABL decompresses in place), **and** FD_BASE must be 4 KiB aligned for
  EDK2 (0xC7800040 is not), so this is not ideal; or
- `FD_BASE = page-align-up(load_base + shim_size + FD_SIZE)` = `0xC7B01000` for a
  64-byte shim — forward copy is then non-overlapping, page-aligned, and inside the
  measured window (0xC7B01000 + 0x300000 = 0xC7E01000).

Whichever is chosen, `MemoryMapLib.c`'s whole `UEFI_FD`/`UEFI_FD_Reserved`/stack/heap
block (currently shifted to start at 0xC7900000) must move with it in the same
commit, or the firmware relocates the volume on top of a region it is still reading.

### C3: no cache maintenance before `br x5`
The 64-byte shim copies instructions with `stp` and branches without `dsb sy` /
`ic ivau` / `isb`. lafa's fork's BootShim has a `_CleanLoop` and the comment
"Publish the copied instructions before executing them" — i.e. the same class of
hardware (SM8850 ABL, caches left on) needed it. Not provable locally, but cheap to
include in the BootShim overlay together with C1/C2.

### C4: BootShim writes FD_SIZE as the image-size header field
Already covered under C1 (why `requires_kernel_header = true` fails with stock
BootShim.S at 0842714: `unixnu` expects `len(shim)+FD_SIZE`). lafa's patch changes
it to `FD_SIZE + (_Payload - _Head)`.

### C5 (lower confidence, unverified): `signature_size = 4096` vs stock `0`
`unixnu bootimg` via Mu-Silicium's `mkbootimg.py` writes 4096 for v4; the stock
unit's `boot_b` measured 0. Whether this ABL cares is unknown; it is a cheap check
once C1–C4 are fixed (and in any case it should not cause a 25 s EDL by itself).

### C6 (later, not first-order): CanoePkg values / PlatformSec
Even after BootShim and the FD run, PlatformSec calls `ArmSmmuDetach` with Pakala's
MDP SIDs (0x800/0x801/0x804, unverified on SM8850P), ACPI OEM id and SMBIOS model
strings are chosen, and QcomPkg/SiliciumPkg SoC-agnosticism is grep-only. These
would show up as a *different* failure (a running SEC, not an instant EDL), so they
are not the reason for the current symptom — but they are the next suspects.

## 3. What lafa's SM8850 patch actually changes (fetched, not remembered)

`ky554640/UniXNU-lafa/patches/mu-silicium/embed-payload.patch` (`api.github.com`
contents, 6,665 B) touches `BootShim.S`, `ModuleEntryPoint.S`, `Sec.c`, `Sec.inf`,
`SiliciumPkg.dec`:
- adds `LOAD_BASE` (default **0xC7800000**, same window we use) and documents:
  "FD_BASE is where the firmware actually runs; BootShim copies the FD from the load
  window to it";
- header fields become `_StackBase = LOAD_BASE`, `_StackSize = FD_SIZE +
  (_Payload - _Head) + EMBEDDED_PAYLOAD_SIZE` — this is what makes `compile_shim`
  pass and the header describe the image ABL is actually given;
- adds cache publish/clean (`dsb sy`, `ic iallu`, `isb`, `_CleanLoop`) before
  `br x5`, and passes the embedded payload address/size to SEC in x1/x2 via new
  `gSecPayloadBase/Size` and a HOB.

Only the first two are about being *bootable at all*; the payload handoff is
optional and specific to embedding a FAT payload after the FD.

## 4. What can be tested locally vs on hardware

Locally (no device):
- Re-pack with `kernel_compression = "none"` + `requires_kernel_header = true` +
  patched BootShim and confirm: kernel field begins with the ARM64 header (magic at
  56), `strict` size math matches `compile_shim`, FD starts at header-offset, FD_BASE
  ≥ load_base + shim + FD (page-aligned), and the DTB tail is still 575,579 B.
- Update MemoryMapLib to the new FD_BASE and re-run the repo suite + re-verify
  `unixnu bootimg` output bytes with a script like this one.

On hardware (needs the user + privileged fastboot, one attempt at a time, RAM-only
`fastboot boot` where the bootloader fastboot is usable):
1. header + uncompressed + non-overlapping FD_BASE build → if BootShim/UEFI runs,
   expect either GOP/console activity (even without display DXE, the failure mode
   changes from silent EDL to a hang or a different reset timing); take note.
2. if still silent EDL with a header, fall back to measuring whether this ABL
   accepts a headerless image at all (compare with lafa's known-good SM8850
   boot.img if one can be obtained) — that would move C5/ABL acceptance to top.
3. only after SEC runs: PlatformSec SIDs / CanoePkg PCDs.

## 5. Verdict

- **Proven locally**: shim is 64 B, FD is 3 MiB, DTB tail exact; FD_BASE 0xC7900000
  is inconsistent with load_base 0xC7800000 + 64 (overlapping forward copy);
  stock kernel field is an uncompressed ARM64 Image with `ARMd`; our kernel field is
  gzip with no header.
- **Most probable root cause of the two silent EDLs**: C1 — ABL was handed a gzip
  stream without the ARM64 Image header and never reached our code (which would make
  the GIC/CanoePkg discussion moot for those attempts).
- **Must fix together before the next attempt**: C1 (header + compression none +
  BootShim size-field patch), C2 (FD_BASE + MemoryMapLib), C3 (cache maintenance).
- **Unverified**: whether ABL decompresses gzip at all; whether `signature_size`
  matters; everything below SEC (CanoePkg, SIDs, ACPI/SMBIOS).

## 6. Status of the fixes (applied in `uefi/`, not yet built or run)

- `uefi/BootShim/BootShim.S`: overlay of upstream 0842714 with the two hunks that
  matter for booting — `_StackSize = FD_SIZE + (_Payload - _Head)` and a
  D-cache-clean + `ic iallu` + `dsb`/`isb` sequence before `br x5`. Workflow
  overlays it and checks the `_StackSize` line, a `.ltorg` directive, and that
  `.ltorg` precedes `_Payload:`.
  Run 49527148705 showed why the ordering is load-bearing: clang placed a literal
  pool AFTER `_Payload`, and `compile_shim` rejected it with "a literal pool or
  padding separates the _Payload label from the appended firmware volume"
  (`nm(_Payload)` must equal `len(shim)`). The cache loop now reuses x5 (FD_BASE)
  and adds FD_SIZE instead of loading new literals, and `.ltorg` dumps all pools
  before `_Payload:`; no `ldr =sym` may follow it.
- `uefi/opd2511.toml`: `requires_kernel_header = true`,
  `kernel_compression = "none"`, `[uefi_fd] base = 0xC7B01000`.
- `MemoryMapLib.c`: the whole relocated UEFI block shifted by `+0x201000` so
  `UEFI_FD = 0xC7B01000` (non-overlapping source range as long as the shim stays
  ≤ 4 KiB); `opd2511.dsc` stack PCD moved to `0xC800E000` to match `UEFI_Stack`.
- Still to confirm after the next build: the compiled shim's actual size (printed
  in the bootimg log), header magic at +56, and that the kernel field is no longer
  gzip.

## 7. 从同平台移植借鉴（lafa / fairlady 事实摘录）

Source refs read 2026-12-15 (api.github.com): `ky554640/UniXNU-lafa` @ main (pushed
2026-11-10), `Osilvfe/UniXNU-fairlady` @ main. Older upstream branch of
`UniXNU-fairlady` etc. not compared.

1. **lafa 的 boot.img 也是 gzip**, and its ABL accepted it: `docs/首次上机记录.md`
   says 镜像内容 = `gzip(BootShim + SILICIUM_UEFI.fd) + 原厂 vendor_boot 的 14 个 DT 集合`,
   Android header v4, no ramdisk, no cmdline; "OEM ABL 接受带 DT 集合的 header v4 镜像
   ✅", "BootShim 跳转 ✅ 成功把控制权交给 FD", firmware ran 5–10 s then the
   bootloader reset (not a kernel panic). So the realme SM8850 ABL — BBK-family,
   likely shared with OPPO — does accept a gzip kernel field. This weakens C1 above
   as *the* explanation for our silent EDL; the difference that remains is **C2**:
   lafa's `FD_BASE = 0xC6900000` (wsl_install/build-uefi.sh: `-D FD_BASE=0xC6900000
   -D FD_SIZE=0x300000 -D FD_BLOCKS=768`) sits **below** `load_base 0xC7800000`, so
   their copy is non-overlapping, whereas our old 0xC7900000 overlapped the source.
   It also confirms `0xC7800000` is the board's reserved "Kernel" window
   (lafa board.toml comment) — the same base we measured.

2. **Their header text_offset is LOAD_BASE, not FD_BASE.** `wsl_install/patch-bootimg-loadbase.py`
   patches `compile_shim` to take `load_base` and check
   `struct.unpack_from("<QQ", shim, 8) == (load_base, len(shim)+size+payload_size)`.
   Our overlay keeps upstream's `_StackBase = FD_BASE` (unpatched `unixnu` asserts
   `(base, len+size)` where base is `[uefi_fd].base`); pagani-type boards ship the
   same upstream form and boot, so this is probably ignored by ABL — but it is a
   known difference from the only SM8850 port that has booted.

3. **BootShim/header plumbing lafa needed for the payload** (patches/README.md):
   `LOAD_BASE`/`text_offset` distinct from `FD_BASE` "so the boot loader places the
   combined shim + firmware + payload image in the reserved Kernel window instead of
   clobbering the SEC/DXE heaps that sit right after the firmware run address"; the
   payload is left in place and handed to SEC via x1/x2 (`gSecPayloadBase/Size` HOB).
   Our build has no embedded payload (first boot uses `--ramdisk none`), so only the
   header-size and cache-clean hunks were taken.

4. **lafa's defconfig includes the three diagnostics we deliberately left out**:
   `CONFIG_XNU_NATIVE_ARCH_TIMER=y`, `CONFIG_XNU_DT_PANIC_REGION=y`,
   `CONFIG_XNU_BOOT_PROGRESS=y`, `CONFIG_XNU_EARLY_BOOT_PROGRESS=y` (and
   `CONFIG_XNU_NATIVE_UFS=y`, which we do not have). For a board with no UART, the
   progress/panic ones are how a silent crash becomes a readable failure on GOP
   (lafa README: BootProgress renders S1–S6 on the framebuffer) — worth turning on
   once SEC/DXE can reach a framebuffer, not before (no display DXE on ours).

5. **lafa board.toml values that are platform-shared, not board-specific**:
   `load_base = 0xC7800000`, `dram_size = 0x20000000` (512 MiB, their ADT window),
   `owned_memory_size = 0x10000000`, kernel args `-v serial=0 debug=0x14e cpus=1
   kt_fixed_zones=240`. Only `load_base` matches our measured value; their dram/owned
   numbers are theirs (and ours must stay the measured 110 MiB window — see
   board.toml notes about the 256 MiB ADT floor).

6. **fairlady** (`Osilvfe/UniXNU-fairlady`): board.toml pins
   `expected_fd_sha256` / `expected_shim_sha256` (`[bootimg]`), uses
   `payload.adt.chip_id = "0x8850"` (note: different key/name from our
   `[platform].msm_id = "0x295"` from the DT), `dram_size = 0x100000000`,
   `owned_memory_size = 0x100000000`, `kt_fixed_zones=240 native-ufs-root=1
   sheng-pmgr=2` and many `offline-legacy-*` args. `docs/current-boot.md` is a 105 KB
   GPU-probe run log; I found no mention of FD_BASE, BootShim size, gzip, load_base,
   signature_size or EDL — it is past the UEFI stage and not a source of boot-chain
   lessons. Its pinning of expected FD/shim sha256 is a practice we could adopt in
   CI once the build is stable.

## 8. 进度信号设计（“boot 到哪一步了”）

Goal: after a failed boot, tell BootShim → SEC → PEI → DXE → BDS → UniXNU apart.

Options weighed:

| Option | Idea | Cost / risk | Verdict |
| --- | --- | --- | --- |
| A. 内存标记后回读 | write magic per stage into a region surviving the reset (ramoops/pstore, smem, reserved) and read it back from Android | needs a readable channel after fallback. DT `ramoops-region` has **no fixed `reg`** (dynamic alloc), `/dev/mem` absent; depends on adt-input's channel probe. Zero flashing if it exists | best if a channel exists — not confirmed yet |
| B. 涂 splash_region | BootShim paints reserved `splash_region` (DT: 0xFC800000, 0x2B00000 = 43 MiB); if the panel still scans out that buffer, screen changes | one flash; visible only if panel keeps scanning out; no readback needed | **implemented now (BootShim stage only)** |
| C. 行为编码 distintas builds | per build, `b .` infinite loop at a chosen stage: stays black forever (no fallback) = reached that stage; falls back to Android = did not | one flash per binary answer; destructive only in time | fallback if B shows nothing |
| D. UniXNU BootProgress/Stage7Probe | existing UniXNU drivers render S1–S6 on GOP | needs display (GOP) — we have no display DXE, so unusable on this board now | later, after display |

What was implemented (B for BootShim): `uefi/BootShim/BootShim.S`, after copy +
cache clean and before `br x5`, writes 0xFFFFFFFFFFFFFFFF across the first 1 MiB
of 0xFC800000 (white). Interpretation of the next hardware round:

- **logo → white → (black/reboot/whatever)**: BootShim executed past the copy and
  jumped; the "no GOP" black is downstream (FD/SEC). If it still ends in EDL after
  white, the FD crashed, not the shim.
- **logo → black as before (no white)**: either the panel stops scanning out
  `splash_region` once ABL jumps (B is blind), or BootShim never executed this
  line. B cannot distinguish those two; that is why A/C remain.
- The write is to a reserved, no-map-in-Android region, 1 MiB of 43 MiB, and only
  runs when this boot.img is executed; stock boot is unaffected.

Next signal points once B works (or if it is blind): SEC entry (first instructions
of FD, via an overlay patch to `Silicon/Silicium/SiliciumPkg/Sec/Sec.c` DEBUG
write to the same splash buffer), PEI, DXE, BDS. Each is a small addition to the
overlay set; none is written yet. For option A, `adt-input`'s probe result decides
whether pstore/smem readback is possible at all.

Evidence caveat: splash format/pixel packing is unverified (we fill with all-ones,
which is white in ARGB/RGB565/RGB888 alike); whether the bootloader leaves
`splash_region` mapped to the panel after handoff is unverified — that is exactly
what the round tests.

### C 步骤 1（已实现）：BootShim 尾部死循环探针

`uefi/BootShim/BootShim.S` 现在在 splash 填充之后 `b _ProbeHang`（自旋），**不再 `br x5`**；其
余与 v5 完全相同（拷贝、cache clean、splash 填充、`.ltorg` 仍在 `_Payload:` 之前，
`compile_shim` 约束不变）。文件头与分支处各有一条 `PROBE:` 注释，写明此构建不会进入
FD，恢复 `br x5` 才能得到可启动镜像。

时间判读（前提：v5 行为来自协调者报告 + `/proc/bootloader_log` 第 873 行
`Phoenix:Set uefi watchdog time is 60`；下面两条基线是**假设**，由这次实验验证或推翻）：

| 观察到 | 结论 |
| --- | --- |
| 约 73 s（≈3 次 × 24 s）回落到 slot B，与 v5 相同 | BootShim **没有**执行到自旋点（要么 ABL 没把控制权交给它，要么在更早的指令处失败）；FD 与 SEC 的问题都不必再怀疑 |
| 明显更长（≈150–200 s，≈3 × 60 s 看门狗） | BootShim **执行到了**自旋点：拷贝 + cache clean + splash 填充都完成，v5 的黑屏是 FD 内部（SEC/PEI/DXE）的问题，B 方案的“面板已不再扫描 splash_region”或“未运行”二义性就此解开 |
| 介于两者之间且不稳定 | 看门狗超时不是 60 s 整或尝试次数不是 3；读 ring（`boot count` / `Get BootLun`）确认实际尝试次数，再重算 |

判读前需要的基线（本次未测，应在同一次尝试里一起记录）：v5 的 73 s = 3 次尝试 × ~24 s，
与看门狗 60 s 的关系未知；所以“>~150 s”不是硬阈值，而是“比 73 s 明显长且接近 3×60 s”。
若结果落在 73 s 附近但 ring 显示尝试次数变了，先按 ring 的次数重算每尝试耗时。

探针之后的下一步（未实现）：把同样的自旋换成 SEC 入口（overlay 补丁
`Silicon/Silicium/SiliciumPkg/Sec/Sec.c` 或 ModuleEntryPoint.S）→ 一次 flash 回答“FD 的
SEC 是否被执行”；再依次 PEI、DXE、BDS。顺序按二分法减少 flash 次数。
