/**
  Copyright (c) 2011-2012, ARM Limited. All rights reserved.
  SPDX-License-Identifier: BSD-2-Clause-Patent
**/

#include <Library/PlatformSecLib.h>
#include <Library/ArmSmmuDetachLib.h>

VOID
PlatformInitialize ()
{
  // Set MDP SIDs
  //
  // TODO(verify): 0x800 / 0x801 / 0x804 are PakalaPkg's (SM8750) MDP stream IDs,
  // carried over unchanged because the SM8850P stream IDs have not been measured
  // (docs/soc-support.md lists "MDP stream SIDs for SM8850" as TODO). The SMMU
  // portal discovery is DT-driven; the IDs are not.
  //
  // Choice: keep the ArmSmmuDetach call rather than no-op it. No display driver
  // exists for this board yet, so MDP is idle and detaching a wrong ID is a
  // low-risk misconfiguration; a no-op would leave MDP attached if any early
  // display path runs. Revisit as soon as the real SM8850P SIDs are read from the
  // vendor DT / downstream display driver.
  CONST UINT16 MdpStreams[] = { 0x800, 0x801, 0x804 };

  // Detach IOMMU Domains
  ArmSmmuDetach (MdpStreams, ARRAY_SIZE (MdpStreams));
}
