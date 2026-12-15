##
# opd2511Pkg platform description - OPPO Pad 5 Pro (OPD2511 / OP6546L1, SM8850P).
#
# THIS IS A SKELETON. It has never been compiled. It follows the structure of
# Platforms/OnePlus/paganiPkg/pagani.dsc at Mu-Silicium 0842714 (SM8750), adapted
# with this board's measured values, and every adaptation that is NOT measured is
# marked TODO with the reason.
#
# THE BIG ONE: upstream has no SM8850 SoC package. Silicon/Qualcomm/ carries
# Pakala (SM8750), Waipio, Kaanapali, Lahaina and others; the string "canoe" does
# not appear anywhere in the tree. The include below therefore pulls SM8750's SoC
# layer into an SM8850P board. That is a placeholder, not an equivalence, and it is
# the first thing to replace with a real Silicon/Qualcomm/CanoePkg.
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
  # TODO(soc): PakalaPkg is SM8750. SM8850P is not represented upstream at all.
  #
  !include PakalaPkg/PakalaPkg.dsc.inc

[PcdsFixedAtBuild]
  #
  # DDR Memory
  #
  # TODO(verify): Qualcomm DRAM base, inherited from the SM8750 platforms. The DT
  # on this unit must confirm it before this is trusted (see docs/device.md).
  gArmTokenSpaceGuid.PcdSystemMemoryBase|0x80000000

  #
  # UEFI Stack - placed inside the measured payload window (board.toml:
  # 0xC7800000 + 110 MiB) and matching the UEFI_Stack entry in
  # Library/MemoryMapLib/MemoryMapLib.c. If either moves, both must move.
  #
  gArmPlatformTokenSpaceGuid.PcdCPUCoresStackBase|0xC7E0D000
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
