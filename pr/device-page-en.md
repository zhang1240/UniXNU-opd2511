# OPPO Pad 5 Pro \(opd2511\)

[zhang1240/UniXNU-opd2511](https://github.com/zhang1240/UniXNU-opd2511)

Bring-up. Every value below was read over `adb` from the stock Android system.
UEFI is not built, XNU has never been compiled or booted here, and there is no
GPU, UFS, touch or userland support, so there is no subsystem record to publish
yet.

| | |
| --- | --- |
| Model | `OPD2511` |
| Market name | OPPO Pad 5 Pro |
| Board | `OP6546L1` |
| Platform | `canoe` |
| SoC | `SM8850P` |
| GPU | Adreno 840 |
| RAM | 16 GB (MemTotal 15792500 kB) |
| Display | 2400 × 3392, 420 dpi |
| Shipped system | Android 16 / ColorOS 16, `OPD2511_16.0.9.401(CN01)` |
| Bootloader | unlocked (`ro.boot.verifiedbootstate=orange`) |
| UFS controller | `1d84000.ufshc` |

Each row above has a command behind it in the device repository's
`docs/device.md`, with the raw output in `evidence/`. Nothing on this page is a
result of UniXNU running on the device, because it has not run.

## Not working yet

- UEFI firmware — not built, no `opd2511Pkg` exists.
- ADT — input manifest only; no ADT emitted.
- XNU — not compiled, never booted on this board.
- Display — no framebuffer, no first frame.
- Touch, UFS, GPU — no drivers, nothing tested.
- Userland and installer — none.

The device does not run macOS, and nothing here can boot it yet.

## Not measured yet

The payload memory window is measured as a layout but not proven on hardware, and
its mapping to the DT's dynamically placed `reserved-memory` nodes is still being
pinned down. GIC and timebase are measured on this board. Panel timing is partly
measured; DSC geometry is not. Details, with the open questions written next to
the numbers, are in the device repository (`board.toml`, `docs/device.md`,
`docs/panel.md`).

This device is `OPD2511`, not the `OPD2413` that other public OPPO tablet ports
target: different board, different panel and touch hardware. Platform-level
practice transfers; board values do not.

Complete and validate [porting.toml](/porting/records) in the device repository to
publish its subsystem record.
