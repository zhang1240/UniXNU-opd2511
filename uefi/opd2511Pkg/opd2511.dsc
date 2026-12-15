##
# opd2511Pkg platform description - OPPO Pad 5 Pro (OPD2511 / OP6546L1, SM8850P).
#
# THIS IS A SKELETON. It has never been compiled. It follows the structure of
# Platforms/OnePlus/paganiPkg/pagani.dsc at Mu-Silicium 0842714 (SM8750), adapted
# with this board's measured values, and every adaptation that is NOT measured is
# marked TODO with the reason.
#
# THE SoC LAYER: upstream has no SM8850 SoC package. Silicon/Qualcomm/ carries
# Pakala (SM8750), Waipio, Kaanapali, Lahaina and others; the string "canoe" does
# not appear in the tree. This port therefore ships its own `uefi/CanoePkg`
# (derived from PakalaPkg; GIC PCDs moved to the measured 0x17000000/0x17080000,
# 8 cores / 2 clusters, SM8850P part number; see CanoePkg.dsc.inc for what is
# measured vs TODO) and the workflow overlays it into Silicon/Qualcomm/CanoePkg.
# Still unverified: PlatformSec MDP SIDs (Pakala's), ACPI OEM id/revision, SMBIOS
# model string, and whether the rest of QcomPkg/SiliciumPkg is truly SoC-agnostic
# on SM8850P — that is a claim from grep, not from a boot.
#
# SPDX-License-Identifier: BSD-2-Clause-Patent
##

[Defines]
  PLATFORM_NAME                  = opd2511
  PLATFORM_GUID                  = 3F0C7A54-9B21-4E8D-8F6A-2C51D9B4E7A3
  PLATFORM_VERSION               = 0.1
  DSC_SPECIFICATION              = 0x00010005
  OUTPUT_DIRECTORY               = Build/opd2511Pkg
  SUPPORTED_ARCHITECTURES        = AARCH64
  BUILD_TARGETS                  = RELEASE|DEBUG
  SKUID_IDENTIFIER               = DEFAULT
  FLASH_DEFINITION               = opd2511Pkg/opd2511.fdf
  USE_CUSTOM_DISPLAY_DRIVER      = 0

  #
  # CanoePkg is this repo's SM8850 SoC shim (overlaid into Silicon/Qualcomm/ by
  # the workflow), derived from PakalaPkg with SM8850P values.
  #
  !include CanoePkg/CanoePkg.dsc.inc

[PcdsFixedAtBuild]
  #
  # DDR Memory
  #
  # TODO(verify): Qualcomm DRAM base, inherited from the SM8750 platforms. The DT
  # on this unit must confirm it before this is trusted (see docs/device.md).
  gArmTokenSpaceGuid.PcdSystemMemoryBase|0x80000000

  #
  # UEFI Stack - inside the relocated UEFI block (MemoryMapLib.c UEFI_Stack =
  # 0xC800E000 after the 0x201000 shift that put UEFI_FD at FD_BASE 0xC7B01000).
  # If the block moves again, both must move together.
  #
  gArmPlatformTokenSpaceGuid.PcdCPUCoresStackBase|0xC800E000
  gArmPlatformTokenSpaceGuid.PcdCPUCorePrimaryStackSize|0x00040000

  #
  # SMBIOS - measured with getprop on this unit (docs/device.md)
  #
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemManufacturer|"OPPO"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemModel|"Pad 5 Pro"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemRetailModel|"opd2511"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemRetailSku|"OPD2511"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemBoardModel|"OP6546L1"

  #
  # Simple Frame Buffer - measured: wm size reports 2400x3392, wm density 420.
  #
  # This is the GOP console size, not the DSI mode: the panel is driven later (and
  # currently by nothing, since no display DXE driver exists for this board).
  #
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferWidth|2400
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferHeight|3392
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferColorDepth|32

  #
  # Platform PEI
  #
  # TODO(soc): "LA" is what every Qualcomm platform here sets; PakalaPkg expects it.
  #
  gQcomPkgTokenSpaceGuid.PcdPlatformType|"LA"

[LibraryClasses]
  #
  # Memory Libraries - board-specific, both generated/derived in this package
  #
  MemoryMapLib|opd2511Pkg/Library/MemoryMapLib/MemoryMapLib.inf

  #
  # QCOM Libraries
  #
  ConfigurationMapLib|opd2511Pkg/Library/ConfigurationMapLib/ConfigurationMapLib.inf

[Components]
  #
  # Deliberately empty.
  #
  # Upstream platforms put their ACPI tables here and pull everything else in
  # through the SoC .dsc.inc plus Include/*.inc. This board has no ACPI tables, no
  # vendor DXE driver and no DTB blob to declare, so adding entries would only
  # describe things that do not exist.
  #
  # ACPI is also why this port cannot be called complete: without tables, nothing
  # downstream (DarwinBoot included) gets a usable ACPI view of the machine.
  #
  # TODO(board): the UniXNU drivers (UniXNUDxe, UniXNURamDiskDxe, DarwinBoot) are
  # expected to come in through UniXNU's own build driver / board.toml
  # [firmware].packages, not from here. If the runner reports them missing, this
  # section is where they belong.
  #
