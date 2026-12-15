##
#  Copyright (c) 2011 - 2022, ARM Limited. All rights reserved.
#  Copyright (c) 2014, Linaro Limited. All rights reserved.
#  Copyright (c) 2015 - 2020, Intel Corporation. All rights reserved.
#  Copyright (c) 2018, Bingxing Wang. All rights reserved.
#  Copyright (c) Microsoft Corporation.
#
#  SPDX-License-Identifier: BSD-2-Clause-Patent
##
#
# CanoePkg — SM8850 / SM8850P SoC include for the opd2511 port.
#
# DERIVED FROM `Silicon/Qualcomm/PakalaPkg/PakalaPkg.dsc.inc` at Mu-Silicium
# 0842714 (SM8750). Upstream has no SM8850/canoe package (the string does not
# occur in the tree); QcomPkg and SiliciumPkg are SoC-agnostic (no mention of
# Pakala/8750/SOC_TYPE in QcomPkg), so only this file's PCDs differ.
#
# Every value below is either measured on this unit or marked TODO. Do not copy a
# Pakala number into a TODO without measuring it.
#
# Overlaid into a Mu-Silicium checkout by `.github/workflows/build-uefi.yml` as
# Silicon/Qualcomm/CanoePkg/ — upstream Mu-Silicium is not modified.

[Defines]
  #
  # Timer
  #
  USE_PHYSICAL_TIMER                         = 0

  #
  # KEP
  #
  HAS_ACTLR_EL1_UNIMPLEMENTED_ERRATA         = 0
  HAS_AMCNTENSET0_EL0_UNIMPLEMENTED_ERRATA   = 0
  HAS_GIC_V3_WITHOUT_IRM_FLAG_SUPPORT_ERRATA = 0
  HAS_PSCI_MEMPROTECT_FAILING_ERRATA         = 0

!include QcomPkg/QcomPkg.dsc.inc

[BuildOptions]
  # Kept verbatim from PakalaPkg. SM8850P is also ARMv8.7-A+ with crypto+rcpc;
  # whether any new extension is required here is TODO(verify).
  *_*_AARCH64_CC_FLAGS = -march=armv8-a+crypto+rcpc -DSOC_TYPE=$(SOC_TYPE)

[PcdsFixedAtBuild]
  #
  # ACPI
  #
  # CHOSEN, NOT MEASURED: PakalaPkg uses 0x2020414C414B4150 ("PALAKA  " LE) and
  # revision 0x8750. Here the codename spells "CANOE   " little-endian and the
  # revision is the 8850 family number; neither is a DT/device value and whether
  # XNU/DarwinBoot or ACPI consumers care about the OEM id is TODO(verify).
  gEfiMdeModulePkgTokenSpaceGuid.PcdAcpiDefaultOemTableId|0x202020454F4E4143
  gEfiMdeModulePkgTokenSpaceGuid.PcdAcpiDefaultOemRevision|0x8850

  #
  # CPU
  #
  # MEASURED: 8 CPUs (nproc / DT cpu nodes, docs/device.md, ADT input emits 8).
  # MEASURED from DT cpu-map: 2 clusters of 6+2 (docs/soc-support.md §3: MPIDR
  # 0x0-0x500 x6 + 0x10000/0x10100 x2). PakalaPkg's SOC_TYPE==1 (7-core) branch
  # has no SM8850P equivalent and is dropped.
  #
  gArmPlatformTokenSpaceGuid.PcdCoreCount|8
  gArmPlatformTokenSpaceGuid.PcdClusterCount|2

  #
  # GIC
  #
  # MEASURED on this unit (board.toml + /proc/iomem GICD/GICR + DT
  # interrupt-controller node reg): 0x17000000 / 0x17080000.
  # PakalaPkg's SM8750 values were 0x16000000 / 0x16080000 — that difference is
  # the most likely reason the Pakala-built FD crashed after BootShim.
  #
  gArmTokenSpaceGuid.PcdGicDistributorBase|0x17000000
  gArmTokenSpaceGuid.PcdGicRedistributorsBase|0x17080000

  #
  # SMBIOS
  #
  # Part number: MEASURED (ro.soc.model = SM8850P).
  # Model string: TODO(verify). "Snapdragon 8 Elite Gen 5" is the marketing name
  # from README/device docs, not a DT or ro.* value; the only measured SoC string
  # on the device is SM8850P. PakalaPkg's "Snapdragon (TM) 8 Elite @ 4.32 GHz"
  # style includes a clock we have not read. Left as the marketing string with
  # this note rather than inventing a clock; correct it when measured.
  #
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosProcessorModel|"Snapdragon 8 Elite Gen 5"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosProcessorPartNumber|"SM8850P"

[LibraryClasses]
  #
  # SEC Libraries
  #
  PlatformSecLib|CanoePkg/Library/PlatformSecLib/PlatformSecLib.inf

[Components]
  #
  # Custom Drivers
  #
  QcomPkg/Drivers/IortDtDxe/IortDtDxe.inf
