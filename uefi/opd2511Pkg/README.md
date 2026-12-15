# opd2511Pkg — skeleton platform package

**Never compiled. Never run on hardware.** This directory is the minimum package
upstream needs in order to attempt a build for the OPPO Pad 5 Pro, with every value
that is not measured marked as such.

## How it is used

It is not committed to Mu-Silicium. The workflow
(`.github/workflows/build-uefi.yml`) overlays it into a Mu-Silicium checkout at the
pinned commit:

```
uefi/opd2511Pkg/            ->  Mu-Silicium/Platforms/Oppo/opd2511Pkg/
uefi/opd2511.toml           ->  Mu-Silicium/Resources/Configs/opd2511.toml
```

`build_uefi.py` finds a platform by globbing `Platforms/*/<device>Pkg` and
`Platforms/*/*/<device>Pkg`, so `Platforms/Oppo/opd2511Pkg` is discovered with no
registration list to edit. It also requires `Resources/Configs/<device>.toml`,
which is why that file is part of the overlay rather than of this directory.

## Where each file came from

| File | Origin |
| --- | --- |
| `opd2511.dsc` | structure of `Platforms/OnePlus/paganiPkg/pagani.dsc` (0842714); PCDs replaced with this board's measured values |
| `opd2511.fdf` | pagani's FDF, renamed; vendor `Binaries/opd2511/...` lines dropped (90+ of them exist in pagani's) |
| `opd2511.dec` | upstream ships these as 0-byte files; this one carries only a comment |
| `DeviceBuild.py` | pagani's settings class, renamed, `Platforms/Oppo` added to `PackagesPath` |
| `Include/APRIORI.inc`, `DXE.inc` | pagani's lists with every `Binaries/<device>/...` line removed |
| `Include/RAW.inc` | **rewritten as empty** — see the file; the vendor raw set does not exist for this board |
| `Library/MemoryMapLib/MemoryMapLib.c` | **generated**: pagani's UEFI block relocated into this board's measured window + 50 reserved-memory nodes read from the live DT dump |
| `Library/ConfigurationMapLib/ConfigurationMapLib.c` | pagani's map, each entry tagged `[generic]`, `[measured]` or `[TODO]` |

## The two things that decide whether this can ever work

1. **There is no SM8850 SoC package upstream**, so this repository ships one:
   `uefi/CanoePkg/` (4 files, derived from `PakalaPkg` at Mu-Silicium 0842714).
   `opd2511.dsc` now `!include`s `CanoePkg/CanoePkg.dsc.inc`, and the workflow
   overlays `uefi/CanoePkg -> Mu-Silicium/Silicon/Qualcomm/CanoePkg`.
   What changed from PakalaPkg: GIC distributor/redistributor PCDs to the measured
   **0x17000000 / 0x17080000** (Pakala's 0x16000000 / 0x16080000 was the SM8750
   value), `PcdCoreCount = 8` / `PcdClusterCount = 2` (measured), SMBIOS part
   number `SM8850P` (measured). What is still **unverified**: ACPI OEM id
   ("CANOE   ", revision 0x8850 — chosen), SMBIOS model string (marketing name),
   PlatformSec's MDP SIDs (0x800/0x801/0x804 are still Pakala's), and the
   assumption that QcomPkg/SiliciumPkg are SoC-agnostic on SM8850P (grep says so;
   no boot has confirmed it). The previous Pakala-built FD crashed after BootShim
   in the one hardware attempt; whether the GIC PCD alone was the cause is untested.
2. **No vendor DXE drivers.** Display, storage, input and power drivers for this
   board live in Qualcomm's BSP; Mu-Silicium gets them from the `Binaries`
   submodule, which has no OPPO set. With those lines removed, the firmware volume
   contains generic EDK II modules only: it can reach BDS, and it has no panel, no
   UFS and no input. That is the honest state, not an oversight.

## Not measured / TODO, in one list

- `[uefi_fd] base/size` in `uefi/opd2511.toml` — **chosen** at 0xC7B01000 / 3 MiB
  (= page_align_up(load_base + 0x300000 + shim)), with `MemoryMapLib.c`'s UEFI block
  shifted to match (`UEFI_FD = 0xC7B01000`, stack `0xC800E000` in the DSC). It is
  non-overlapping only while the compiled shim is ≤ 4 KiB; check the shim size that
  `unixnu bootimg` prints after the next build.
- `[boot_shim] requires_kernel_header` — **true** (stock boot_b has the ARM64
  header, docs/uefi-boot-path.md); pair it with `kernel_compression = "none"`.
  The stock Mu-Silicium `BootShim.S` cannot satisfy `compile_shim`'s header check,
  so `uefi/BootShim/BootShim.S` is overlaid (size field + cache maintenance).
- `PcdSystemMemoryBase` — Qualcomm DRAM base, inherited.
- SoC register regions (UFS, QUPv3, TLMM, GIC) — deliberately absent from the
  memory map rather than copied from SM8750.
- `SecParti.cfg` and the panel tuning files — exist on the device under
  `/odm/...`, are vendor firmware, and are not committed.
- ACPI tables — none, which is why this port is not complete even when it builds.

## Regenerating `MemoryMapLib.c`

The reserve entries were produced from the offline DT dump of this unit
(`reserved-memory/` subtree, 67 nodes, 50 with a fixed `reg`), decoding each `reg`
as big-endian `(address, size)` and taking the node name with `@<addr>` stripped.
The UEFI block is pagani's, shifted by `0xC7900000 - 0xA7100000`. If the DT dump is
regenerated, regenerate this file the same way — do not hand-edit addresses.
