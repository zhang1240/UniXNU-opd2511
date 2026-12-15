#include <Library/MemoryMapLib.h>

//
// Memory map for OPPO Pad 5 Pro (opd2511 / OP6546L1, SM8850P).
//
// THIS TABLE IS A SKELETON. It is assembled from three sources and nothing else:
//
//   1. The UEFI region block is pagani's (Mu-Silicium, OnePlus 13s / SM8750),
//      relocated by one constant into this board's measured payload window:
//      0xA7100000 -> 0xC7B01000 (delta 0x20A01000). The internal layout is upstream's,
//      not derived from this board; it has never run here.
//   2. The reserved-memory entries are generated from the live device tree dump
//      (67 reserved-memory nodes, 50 with a fixed reg). Names are the DT node
//      names with '@<address>' stripped; addresses and sizes are the DT cells.
//   3. The payload window (board.toml: 110 MiB at 0xC7800000) is where that UEFI
//      block sits; the remaining ~95 MiB is deliberately left unmapped so the
//      payload can be placed there without the firmware claiming it first.
//
// Missing on purpose, because no measured value exists for them yet:
//   - SoC register regions (UFS, QUPv3, TLMM, GIC, ...). pagani's list carries
//     SM8750 addresses; copying those onto SM8850P would be inventing values.
//   - Any vendor DXE region (display, SMEM, AOP): the Binaries submodule has no
//     OPPO set.
//
// Regenerate rather than hand-edit; README.md in this package lists the inputs.
//

STATIC
EFI_MEMORY_REGION_DESCRIPTOR
gMemoryDescriptor[] = {
  // Name, Address, Length, HobOption, ResourceAttribute, ArmAttributes, ResourceType, MemoryType

  // UEFI regions: pagani layout relocated to 0xC7B00000-based (see header)
  {"FD_Reserved", 0xC7A01000, 0x00100000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK},
  {"UEFI_FD", 0xC7B01000, 0x00300000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK},
  {"UEFI_FD_Reserved", 0xC7E01000, 0x00200000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK},
  {"Info_Blk", 0xC8002000, 0x00001000, AddMem, SYS_MEM, SYS_MEM_CAP, RtData, WRITE_BACK_XN},
  {"MMU_PageTables", 0xC8003000, 0x00003000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK_XN},
  {"Log_Buffer", 0xC8006000, 0x00008000, AddMem, SYS_MEM, SYS_MEM_CAP, RtData, WRITE_BACK_XN},
  {"UEFI_Stack", 0xC800E000, 0x00040000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK_XN},
  {"SEC_Heap", 0xC804E000, 0x0008C000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK_XN},
  {"Sched_Heap", 0xC80DA000, 0x00400000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK_XN},
  {"FV_Region", 0xC84DA000, 0x00400000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK_XN},
  {"UEFI_RESV", 0xC88DA000, 0x00127000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK_XN},

  // Payload window (measured, hardware-unverified)

  // Reserved memory, generated from the DT dump (50 nodes with a fixed reg)
  {"gunyah_hyp_region", 0x80000000, 0x00E00000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // gunyah_hyp_region@80000000
  {"reserved_region", 0x80E00000, 0x00400000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // reserved_region@80e00000
  {"cpucp_pdp_region", 0x81200000, 0x00200000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // cpucp_pdp_region@81200000
  {"xbl_dtlog_region", 0x81A00000, 0x00060000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // xbl_dtlog_region@81a00000
  {"aop_image_region", 0x81C00000, 0x00060000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // aop_image_region@81c00000
  {"aop_cmd_db_region", 0x81C60000, 0x00020000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // aop_cmd_db_region@81c60000
  {"aop_tme_uefi_merged_reg", 0x81C80000, 0x00074000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // aop_tme_uefi_merged_region@81c80000
  {"botloader_mem", 0x81CE4000, 0x00010000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // botloader_mem@0x81CE4000
  {"smem_region", 0x81D00000, 0x00200000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // smem_region@81d00000
  {"pdp_ns_shared_region", 0x81F00000, 0x00100000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // pdp_ns_shared_region@81f00000
  {"cpucp_scandump_region", 0x82000000, 0x00380000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // cpucp_scandump_region@82000000
  {"adsp_mhi_region", 0x82380000, 0x00020000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // adsp_mhi_region@82380000
  {"soccp_sdi_region", 0x823A0000, 0x00040000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // soccp_sdi_region@823a0000
  {"pmic_minii_dump_region", 0x823E0000, 0x00080000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // pmic_minii_dump_region@823e0000
  {"qup_fw_region", 0x82460000, 0x00018000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // qup_fw_region@82460000
  {"pvm_fw_region", 0x824A0000, 0x00100000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // pvm_fw_region@824a0000
  {"tz_stat_region", 0x82700000, 0x00100000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // tz_stat_region@82700000
  {"qdss_apps_region", 0x82800000, 0x02000000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // qdss_apps_region@82800000
  {"dsm_partition_1_region", 0x84A00000, 0x05500000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // dsm_partition_1_region@84a00000
  {"dsm_partition_2_region", 0x89F00000, 0x00A80000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // dsm_partition_2_region@89f00000
  {"mpss_region", 0x8AA00000, 0x0EB00000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // mpss_region@8aa00000
  {"q6_mpss_dtb_region", 0x99500000, 0x00080000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // q6_mpss_dtb_region@99500000
  {"ipa_fw_region", 0x99580000, 0x00010000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // ipa_fw_region@99580000
  {"ipa_gsi_region", 0x99590000, 0x0000A000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // ipa_gsi_region@99590000
  {"gpu_microcode_region", 0x9959A000, 0x00002000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // gpu_microcode_region@9959a000
  {"camera_region", 0x99600000, 0x00800000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // camera_region@99600000
  {"camera_2_region", 0x99E00000, 0x00800000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // camera_2_region@99e00000
  {"video_region", 0x9A600000, 0x00800000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // video_region@9a600000
  {"cvp_region", 0x9AE00000, 0x00700000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // cvp_region@9ae00000
  {"cdsp_region", 0x9B500000, 0x01900000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // cdsp_region@9b500000
  {"q6_cdsp_dtb_region", 0x9CE00000, 0x00080000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // q6_cdsp_dtb_region@9ce00000
  {"spu_secure_shared_memor", 0x9FC80000, 0x00040000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // spu_secure_shared_memory_region@9fc80000
  {"spu_secure_shared_memor", 0x9FCC0000, 0x00040000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // spu_secure_shared_memory_region@9fcc0000
  {"spss_region_region", 0x9FD00000, 0x002E0000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // spss_region_region@9fd00000
  {"dcp_dtb_region", 0xA0050000, 0x00080000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // dcp_dtb_region@a0050000
  {"dcp_region", 0xA00D0000, 0x00300000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // dcp_region@a00d0000
  {"soccp_region", 0xA03D0000, 0x00500000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // soccp_region@a03d0000
  {"soccp_dtb_region", 0xA08D0000, 0x00040000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // soccp_dtb_region@a08d0000
  {"q6_adsp_dtb_region", 0xA1380000, 0x00080000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // q6_adsp_dtb_region@a1380000
  {"adspslpi_region", 0xA1400000, 0x05000000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // adspslpi_region@a1400000
  {"device_info_mem", 0xA7F00000, 0x00008000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // device_info_mem@0xA7F00000
  {"hypervisor_extended_hea", 0xC3DD0000, 0x00A30000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // hypervisor_extended_heap_region@0xc3dd0000
  {"xbl_ramdump_region", 0xD7800000, 0x001C0000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // xbl_ramdump_region@d7800000
  {"global_sync_region", 0xD7A00000, 0x00200000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // global_sync_region@d7a00000
  {"tz_merged_region", 0xD8000000, 0x00800000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // tz_merged_region@d8000000
  {"trust_ui_vm_region", 0xF3800000, 0x04000000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // trust_ui_vm_region@f3800000
  {"oem_vm_region", 0xF7C00000, 0x04C00000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // oem_vm_region@f7c00000
  {"splash_region", 0xFC800000, 0x02B00000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // splash_region
  {"llcc_lpi_region", 0xFF800000, 0x00800000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // llcc_lpi_region@ff800000
  {"lcp_dare_region", 0x880000000, 0x06000000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},  // lcp_dare_region
};

VOID
GetMemoryMap (
  OUT EFI_MEMORY_REGION_DESCRIPTOR **MemoryDescriptor,
  OUT UINT8                         *MemoryDescriptorCount
  )
{
  // Pass Data
  *MemoryDescriptor      = gMemoryDescriptor;
  *MemoryDescriptorCount = ARRAY_SIZE (gMemoryDescriptor);
}
