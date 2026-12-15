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
  overlays it and greps for the `_StackSize` line.
- `uefi/opd2511.toml`: `requires_kernel_header = true`,
  `kernel_compression = "none"`, `[uefi_fd] base = 0xC7B01000`.
- `MemoryMapLib.c`: the whole relocated UEFI block shifted by `+0x201000` so
  `UEFI_FD = 0xC7B01000` (non-overlapping source range as long as the shim stays
  ≤ 4 KiB); `opd2511.dsc` stack PCD moved to `0xC800E000` to match `UEFI_Stack`.
- Still to confirm after the next build: the compiled shim's actual size (printed
  in the bootimg log), header magic at +56, and that the kernel field is no longer
  gzip.
