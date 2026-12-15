#include <Library/ConfigurationMapLib.h>

//
// Configuration map for opd2511 (OPPO Pad 5 Pro, SM8850P).
//
// This is pagani's map (Mu-Silicium 0842714, SM8750) with the entries this port
// can defend. Values are of two kinds and are marked as such:
//
//   [generic] - platform-neutral QcomPkg knobs; same value on every Qualcomm
//               platform in this tree.
//   [TODO]    - a board/SoC address copied from SM8750 that nobody has measured on
//               SM8850P. Kept because QcomPkg expects the key to exist, and flagged
//               because a wrong address here is a memory-corruption bug, not a
//               cosmetic one.
//
// Measured on this board: NumCpus/MaxCoreCount (8 cores, docs/device.md). Frame
// geometry is in the DSC, not here.
//

STATIC
EFI_CONFIGURATION_ENTRY_DESCRIPTOR
gConfigurationDescriptor[] = {
  // Configuration Map
  {"EnableShell", 0x1},                            // [generic]
  {"SecPagePoolCount", 0x1800},                    // [generic]
  {"EnableSecurityHoleForSplashPartition", 0x1},   // [generic]
  {"SharedIMEMBaseAddr", 0x14680000},              // [TODO] SM8750 value
  {"DloadCookieAddr", 0x1FD9000},                  // [TODO] SM8750 value
  {"DloadCookieValue", 0x10},                      // [TODO] SM8750 value
  {"SkipDBISetup", 0x0},                           // [generic]
  {"PilSubsysDbgCookieAddr", 0x146806DC},          // [TODO] SM8750 value
  {"PilSubsysDbgCookieVal", 0x53444247},           // [TODO] SM8750 value
  {"NumCpus", 0x8},                                // measured: 8 CPUs
  {"NumActiveCores", 0x8},                         // measured: 8 CPUs
  {"MaxCoreCount", 0x8},                           // measured: 8 CPUs
  {"MaxLogFileSize", 0x400000},                    // [generic]
  {"UefiMemUseThreshold", 0xE1},                   // [generic]
  {"USBHS1_Config", 0x0},                          // [TODO] no USB measurement
  {"UsbFnIoRevNum", 0x10001},                      // [TODO] no USB measurement
  {"PwrBtnShutdownFlag", 0x0},                     // [TODO] no PMIC measurement
  {"Sdc1GpioConfigOn", 0x1E92},                    // [TODO] SM8750 value
  {"Sdc2GpioConfigOn", 0x1E92},                    // [TODO] SM8750 value
  {"Sdc1GpioConfigOff", 0xA00},                    // [TODO] SM8750 value
  {"Sdc2GpioConfigOff", 0xA00},                    // [TODO] SM8750 value
  {"EnableSDHCSwitch", 0x1},                       // [generic]
  {"EnableUfsIOC", 0x1},                           // [generic]
  {"UfsSmmuConfigForOtherBootDev", 0x1},           // [generic]
  {"SecurityFlag", 0xc4},                          // [TODO] secure-boot posture
  {"EnableLogFsSyncInRetail", 0x0},                // [generic]
  {"DetectRetailUserAttentionHotkey", 0x0},        // [generic]
  {"DetectRetailUserAttentionHotkeyCode", 0x17},   // [generic]
  {"ShmBridgememSize", 0xA00000},                  // [TODO] SM8750 value
  {"EnableMultiThreading", 0x1},                   // [generic]
  {"EarlyInitCoreCnt", 0x2},                       // [generic]
  {"IsFunctionalCoreCountToOverrideFlag", 0x0},    // [generic]
  {"EnableUefiSecAppDebugLogDump", 0x0},           // [generic]
  {"AllowNonPersistentVarsInRetail", 0x1},         // [generic]
  {"EnableDisplayThread", 0x1},                    // [generic]
  {"EnableDisplayImageFv", 0x0},                   // [generic]
  {"DDRInfoNotifyFlag", 0x0},                      // [generic]
  {"EnableMultiCoreFvDecompression", 0x1},         // [generic]
  {"EnableVariablePolicyEngine", 0x0},             // [generic]
  {"EnableACPIFallback", 0x0},                     // [generic]
  {"DRAM_CLK_PERIOD_ADDR", 0x240BA050}             // [TODO] SM8750 value
};

VOID
GetConfigurationMap (
  OUT EFI_CONFIGURATION_ENTRY_DESCRIPTOR **ConfigurationDescriptor,
  OUT UINT8                               *ConfigurationDescriptorCount
  )
{
  // Pass Data
  *ConfigurationDescriptor      = gConfigurationDescriptor;
  *ConfigurationDescriptorCount = ARRAY_SIZE (gConfigurationDescriptor);
}
