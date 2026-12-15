_Head:
  adr   x1, _Payload    /* Set _Entry address */
  b     _Start          /* Jump to the real code */

#if REQUIRES_KERNEL_HEADER == 1
_StackBase:
  .quad FD_BASE         /* Text Offset */

_StackSize:
  .quad FD_SIZE + (_Payload - _Head)  /* Complete shim and firmware volume */
  .quad 0               /* Flags */
  .quad 0               /* Reserved */
  .quad 0               /* Reserved */
  .quad 0               /* Reserved */
  .ascii "ARM\x64"      /* ARM64 Magic */
  .long 0               /* Reserved */
#endif

_Start:
  /* PROBE: hang after BootShim — timing tells whether BootShim ran.
     This build never enters the firmware volume. Everything above the final
     branch is the v5 path, unchanged: copy, cache clean, splash fill. Only the
     last instruction differs — `b .` instead of `br x5` — so a difference in
     fallback time can only be attributed to BootShim having executed to here.
     Interpretation table: docs/uefi-boot-path.md §8. Remove this file's probe
     branch (restore `br x5`) before any build that is meant to boot. */
  mov   x4, x1
  ldr   x5, =FD_BASE
  cmp   x4, x5
  beq   _Entry
  ldr   x6,  =FD_SIZE

_CopyLoop:
  ldp   x2, x3, [x4], #16
  stp   x2, x3, [x5], #16
  subs  x6, x6, #16
  b.ne  _CopyLoop
  ldr   x5, =FD_BASE

_Entry:
  /* Publish the copied instructions before executing them.
     Upstream 0842714 branches straight to x5, which is unsafe after the copy
     loop above (D-cache writes are not visible to instruction fetch and the
     I-cache may hold stale lines at FD_BASE). Clean the copied range to PoU,
     then invalidate the I-cache. The two hunks compared to upstream BootShim.S:
       1. _StackSize is FD_SIZE + (_Payload - _Head) - unixnu bootimg's
          compile_shim asserts image_size == len(shim) + FD size, while stock
          Mu-Silicium wrote FD_SIZE only;
       2. this cache maintenance block.
     Everything else is upstream BootShim.S at Mu-Silicium 0842714. */
  dsb   sy
  mov   x4, x5          /* FD_BASE (x5 is set on both paths above) */
  ldr   x6, =FD_SIZE
  add   x6, x6, x4      /* end = FD_BASE + FD_SIZE */
_CleanLoop:
  dc    cvau, x4
  add   x4, x4, #64
  cmp   x4, x6
  b.lo  _CleanLoop
  dsb   ish
  ic    iallu
  dsb   sy
  isb
  /* Progress signal (visible half): paint the first 1 MiB of the reserved
     splash_region white. Address/size from the live DT
     (reserved-memory/splash_region reg = 0xFC800000, 0x2B00000). If the
     bootloader still scans out that buffer after handing over, a failed boot
     shows WHITE after the logo instead of black, proving BootShim reached
     this line (post-copy, post-cache-clean). If the screen is unchanged, the
     panel is not scanning out splash_region any more (or BootShim never ran),
     which is not proof by itself — see docs/uefi-boot-path.md §8. */
  ldr   x7, =0xFC800000
  movz  x8, #0xFFFF
  movk  x8, #0xFFFF, lsl #16
  movk  x8, #0xFFFF, lsl #32
  movk  x8, #0xFFFF, lsl #48
  add   x9, x7, #0x100000
_SplashLoop:
  str   x8, [x7], #8
  cmp   x7, x9
  b.lo  _SplashLoop
  /* PROBE: spin instead of jumping into the firmware volume. Each ABL attempt
     then ends on the 60 s watchdog instead of a ~24 s crash, so a longer
     fallback time proves BootShim executed to here.
     NOT A BOOTABLE IMAGE: restore 'br x5' before any build meant to boot. */
_ProbeHang:
  b     _ProbeHang

_Dead:
  b     _Dead

.text
.align 4
/* All literal pools must be dumped BEFORE _Payload: (clang otherwise places a pool
   after it). _Payload must be the LAST label in .text: unixnu bootimg requires
   nm's _Payload offset == len(shim), and _StackSize is FD_SIZE + (_Payload - _Head).
   Do not add a new `ldr x?, =sym` after this .ltorg. */
.ltorg

_Payload:
