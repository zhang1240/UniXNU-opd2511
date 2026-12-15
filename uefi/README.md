# opd2511 UEFI firmware

What the firmware package is in UniXNU terms, what a `opd2511Pkg` has to contain,
and what this machine was actually able to verify. Environment findings —
Docker, registry, mirrors, verbatim errors — are in [probe.md](probe.md); this
file is the map, that file is the measurements.

Status: **nothing has been built.** No `opd2511Pkg` exists, in this repo or
upstream. Read every value below as "must be", not "is".

Target OS: **macOS** (`macos-27.3-26C5035r`, the only macOS profile in upstream's
`profiles/os/` as of 2026-12-15). The UEFI package itself is OS-agnostic — it
supplies GOP, block I/O and the device tree; which kernel loads afterwards is a
payload decision, not a firmware one.

## 1. Where the firmware sits in the boot chain

Per upstream `docs/concepts/boot-chain.md`, the chain has four handoffs:

```
Android bootloader
  └─ BootShim            assembled per board: -DFD_BASE/-DFD_SIZE, optional ARM64 header
      └─ Mu-Silicium UEFI FD      DXE environment, dispatches the drivers below
          └─ UniXNUDxe            registers UniXNU.efi as a Boot#### option (`unixnu:firmware`)
              └─ UniXNU app       reads \EFI\UniXNU\unixnu.toml from the payload FAT volume
                  └─ DarwinBoot   loads the XNU kernel, hands over the framebuffer
                      └─ XNU
```

Two consequences that matter for this board:

- **The kernel field of the boot image is BootShim + the firmware volume**, gzipped,
  with the device tree appended. `unixnu bootimg` assembles it; the firmware base
  and size are compiled into BootShim *and* checked again at pack time.
- **The screen comes up before XNU does.** `EFI_GRAPHICS_OUTPUT_PROTOCOL` is what
  the menu and the DarwinBoot handoff use. On this board that service does not
  exist yet — there is no display DXE driver, so there is no GOP, so there is no
  first frame. The DSI/panel work in `docs/panel.md` feeds this, it is not an
  alternative to it.

## 2. Mu-Silicium, and where opd2511 goes

Upstream Mu-Silicium is `Project-Silicium/Mu-Silicium` (BSD-2-Clause). Pinned for
this port at commit `08427148f2f344615b0106922aefdfaea6f1269c`
(2026-12-11, `main`).

Layout, as it exists in that tree:

```
Mu-Silicium/
  BootShim/BootShim.S                     first stage, assembled per board
  Resources/
    Configs/<device>.toml                 90 configs at that commit, none for opd2511
    Scripts/mkbootimg.py
  Platforms/<Vendor>/<device>Pkg/
  Silicon/
  Common/
```

`Platforms/` at that commit holds: Asus, LG, Lenovo, Motorola, Nintendo, Nothing,
OnePlus, Qualcomm, Realme, Samsung, Xiaomi, ZTE. **There is no `Platforms/Oppo`.**
`opd2511Pkg` is a new vendor directory, not a copy of anything — the closest
starting point is another recent Qualcomm board (Xiaomi/Realme), which shares
`Silicon/Qualcomm` but not board values.

A real platform package is small; measured from `Platforms/Realme/senna_aPkg`:

```
DeviceBuild.py        board-specific build hooks
Include/
Library/
<device>.dec
<device>.dsc          packages, libraries, [Components]
<device>.fdf          places the components into the firmware volume
```

plus `Resources/Configs/senna_a.toml` next to it.

## 3. Required integration (not optional)

From `docs/porting/uefi-firmware.md`, these modules must be in the DSC
`[Components]` **and** the FDF volume:

| Module | Purpose |
| --- | --- |
| `UniXNUPkg/Application/UniXNU/UniXNU.inf` | boot menu and configuration reader |
| `UniXNUPkg/Driver/UniXNUDxe/UniXNUDxe.inf` | registers the boot option |
| `DarwinBootPkg/Driver/DarwinBoot.inf` | XNU loader |
| `UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.inf` | publishes the FDT initrd as a read-only block device |
| `MdeModulePkg/Universal/Disk/DiskIoDxe/DiskIoDxe.inf` | disk access for the filesystem driver |
| `FatPkg/EnhancedFatDxe/Fat.inf` | exposes the payload FAT |
| `PartitionDxe` | only if the payload uses a partition table |

Library mappings in DSC `[LibraryClasses]`:

```ini
HobLib|MdePkg/Library/DxeHobLib/DxeHobLib.inf
FdtLib|MdePkg/Library/BaseFdtLib/BaseFdtLib.inf
```

Without `UniXNURamDiskDxe`, `DiskIoDxe` and the FAT driver burned into the
firmware, the payload is invisible and the menu comes up empty even though the
firmware booted fine — that is the failure mode to expect first.

## 4. Services the firmware must provide

| Service | Consumed by | opd2511 today |
| --- | --- | --- |
| `EFI_GRAPHICS_OUTPUT_PROTOCOL` | menu, DarwinBoot framebuffer, XNU console | missing (no display DXE) |
| `EFI_SIMPLE_TEXT_IN_PROTOCOL` | menu input | missing |
| `EFI_SIMPLE_FILE_SYSTEM_PROTOCOL` | config, payload, kernel files | comes from FatPkg once wired |
| `EFI_BLOCK_IO_PROTOCOL` | userdata, block slices | missing (no UFS DXE) |
| `EFI_SERIAL_IO_PROTOCOL` | logs on boards with a UART | unknown — this board has no confirmed UART |
| `EFI_ACPI_TABLE_PROTOCOL` | optional ACPI injection | not planned yet |
| `EFI_FIRMWARE_VOLUME2_PROTOCOL` | UniXNUDxe boot option registration | provided by DXE core |

An absent service does not break the build; it limits how far the boot gets. The
honest reading of that column: this board can reach DXE, and not much past it.

## 5. What `opd2511Pkg` must contain

Something like this, under `Platforms/Oppo/opd2511Pkg/`:

```
opd2511.dsc            # matches board.toml [firmware].dsc exactly
opd2511.fdf            # places every module from §3
opd2511.dec
Include/               # board headers; MemoryMapLib inputs
Library/               # MemoryMapLib aligned to this board's reserved-memory
Drivers/               # board DXE: display, storage, input, power
DeviceBuild.py         # if the board needs build hooks
```

and next to it `Resources/Configs/opd2511.toml`.

Board defines already fixed in `board.toml` `[firmware.defines]`:

| Define | Value | Consequence |
| --- | --- | --- |
| `DEVICE_MODEL` | `opd2511` | |
| `ENABLE_SECUREBOOT` | `0` | no signature requirement |
| `MEMORY_PROTECTION` | `TRUE` | |
| `SHIP_MODE` | `FALSE` | |
| `BUILDID_STRING` | `opd2511-unixnu-20261215` | |

`[firmware].fd` says the output lands at
`Build/opd2511Pkg/{target}_CLANGPDB/FV/SILICIUM_UEFI.fd`; the driver checks that
path and the volume size after the build.

**Memory map first.** `Library/MemoryMapLib` has to be aligned block-by-block
with this board's `reserved-memory` (see `docs/device.md` and the DT dump). A
firmware that maps memory the way another SM8850 board does will hand out pages
inside a reserved region and hang in ways that look like a driver bug. This is
the single most board-specific file in the package.

## 6. `Resources/Configs/opd2511.toml`

Fields, per upstream (§"Device configuration"):

```toml
[boot_shim]
requires_kernel_header = true   # unmeasured for this board's ABL

[uefi_fd]
base = 0x00000000               # UNMEASURED — see below
size = 0x000000                 # UNMEASURED

[boot_image_kernel]
kernel_compression = "gzip"
append_dtb = true

[boot_image]
header_version = 0
base = 0x00000000
kernel_offset = 0x8000
tags_offset = 0x1e00000
pagesize = 4096
```

`uefi_fd.base` / `.size` are **not** in `board.toml` and are **not** measured. They
are not the same thing as `bootimg.load_base` (`0xC7800000`, measured, where the
whole boot image is placed): the FD base/size describe the firmware volume inside
that space and must satisfy the ABL's own constraints. Do not copy another
board's numbers here.

## 7. Build environment

EDK II is invoked as `AARCH64` / `CLANGPDB`. `CLANG_BIN` must contain executables
named exactly `clang`, `lld-link`, `llvm-lib`, `llvm-rc`, and Clang and LLD must
be matching releases. The driver builds BaseTools when `GenFw` is absent, runs
preflight scripts, initialises the listed submodules, applies the board patches
(`git apply --check` first), builds, reverts the patches, then checks the FD.

Upstream invocation, from the UniXNU checkout:

```sh
./unixnu defconfig opd2511_defconfig -D ../UniXNU-opd2511
./unixnu build firmware --uefi ../uefi-opd2511
```

`Dockerfile` in this directory pins that toolchain. Whether it builds *here* is a
measured question, answered in [probe.md](probe.md) — not assumed.

## 8. Pinned sources

| Tree | Pin | Note |
| --- | --- | --- |
| Mu-Silicium | `08427148f2f344615b0106922aefdfaea6f1269c` | `main`, 2026-12-11 |
| `Common/Mu` | `microsoft/mu_plus` | submodule |
| `Common/Mu_OEM_Sample` | `microsoft/mu_oem_sample` | submodule |
| `Mu_Basecore` | `microsoft/mu_basecore` | submodule — this is `{edk2}` in `PACKAGES_PATH` |
| `Binaries` | `Project-Silicium/Device-Binaries` | vendor DXE binaries |
| `Silicium-ACPI` | `Project-Silicium/Silicium-ACPI` | |
| OpenSSL | `openssl/openssl` | under `Silicon/Silicium/OpensslPkg/Library/OpensslLib` |

Submodule commits are pinned by Mu-Silicium itself; do not float them.

> One discrepancy worth knowing before a build: `board.toml` `[firmware].submodules`
> lists four trees (`Binaries`, `Common/Mu`, `Common/Mu_OEM_Sample`, the OpenSSL
> path). Mu-Silicium's `.gitmodules` has six — `Mu_Basecore` and `Silicium-ACPI`
> are absent from that list even though `board.toml` uses `{edk2}` (which is
> `Mu_Basecore`) in `[firmware].packages`. Either the list is incomplete or the
> build stage pulls those two by another route; resolve it before trusting a
> green build. Not fixed here: `board.toml` is not this document's to edit.

## 9. What is missing, in order

1. `Platforms/Oppo/opd2511Pkg/` — does not exist anywhere yet.
2. `Resources/Configs/opd2511.toml` — FD base/size unmeasured.
3. `Library/MemoryMapLib` — needs the DT `reserved-memory` map.
4. Display DXE → GOP. Until this exists, boot stops at the menu with no screen.
5. Storage DXE → UFS block I/O; without it, no userdata, no partition access.
6. Input DXE → `touchpanel` / `touchpanel_pen` (SPI `1a80000`).
7. Power/PMIC DXE, button/PON mapping.
8. Vendor inputs (display, storage, input firmware) and a preflight script that
   validates them by hash — **paths and hashes only, no binaries in the repo**
   (see `proprietary-files.txt`).

## 10. Related

- `board.toml` — `[firmware]` block: dsc, fd, submodules, packages, defines
- `docs/device.md` — measured board facts
- `docs/panel.md` — panel/touch measurements, DSC, SPI binding
- `docs/PORTING.md` — P0/P1 gates before any of this is worth doing
- `pr/PR.md` — the upstream record; it claims no firmware result, and this
  document does not change that
