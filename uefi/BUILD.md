# Building the firmware where the network is fast

`.github/workflows/build-uefi.yml` compiles the firmware volume on a GitHub runner
instead of on this
workstation. This file says why, exactly what the workflow runs, where each command
came from, and what it still cannot tell you.

**It has never been run.** Nobody has clicked it. Treat the first run as a debugging
session. Nothing in this directory claims a firmware image exists — `opd2511Pkg` is
not written yet, so today the workflow stops at its first job and says so.

## 1. Why not here

Both halves of a firmware build fail on this workstation for unrelated reasons, and
each was measured (details and verbatim errors in [probe.md](probe.md)):

| Half | This host | Verdict |
| --- | --- | --- |
| Getting the source | 66.0 MiB in 82.7 s through `ghfast.top` = **818 KB/s**, archive verified (3,269 entries, SHA-256 recorded) | **works** |
| Building the toolchain | `apt-get update` inside a container never completes: `update_rc=124` after 200 s, then `install_rc=100` with `E: Unable to locate package python3` — with the network otherwise idle | **blocked** |
| Compiling | needs the toolchain, plus ~5 GB with submodules (Mu-Silicium/Building.md) | **not attempted** |

So the source is no longer the problem here — the package index is. A runner inverts
both: it clones at datacentre speed and its `apt` works.

## 2. What the workflow does

Two jobs. The first is cheap and runs today; the second only runs once the package
exists.

### `check-package` (runs now)

1. Checks out `Project-Silicium/Mu-Silicium` at
   `08427148f2f344615b0106922aefdfaea6f1269c` (the pin used everywhere in this
   directory).
2. Tests for `Platforms/Oppo/opd2511Pkg/opd2511.dsc`.
3. Emits a warning and sets `present=false` when it is absent — which is the case
   today: that commit has no `Platforms/Oppo` at all (verified from the downloaded
   archive, not from the API alone).
4. Prints the vendor list and the checked-out SHA, so the log itself records what
   was built.

### `build-firmware` (skipped until `present=true`)

1. `UniXNU/UniXNU`, submodules recursive — the build driver.
2. `zhang1240/UniXNU-opd2511` at its default branch (`main`) — `board.toml`, the
   defconfig, the board facts the driver reads. **Deliberately not pinned to a
   device SHA:** the commit current when this workflow was written is being rewritten
   out of that repo's history, and a public workflow must not be the place a purged
   SHA survives. The pinned revision belongs in the upstream device record, not here.
3. `Mu-Silicium` at the same pinned SHA, **submodules recursive** (the tarball route
   used on the workstation cannot bring submodules; a git checkout can).
4. Installs `build-essential uuid-dev nasm python3 python3-venv python3-pip clang
   llvm lld git curl ca-certificates`, then runs Mu-Silicium's own
   `./setup_env.sh -p apt`.
5. Builds:
   ```sh
   ./unixnu defconfig opd2511_defconfig -D ../UniXNU-opd2511
   ./unixnu build firmware --uefi ../Mu-Silicium
   ```
6. Finds `*opd2511Pkg*/SILICIUM_UEFI.fd`, prints `sha256sum`, uploads it as
   `SILICIUM_UEFI-opd2511-<mu-silicium-sha>`.

## 3. Where each command comes from

Nothing in `.github/workflows/build-uefi.yml` is invented. Provenance, so a
maintainer can check it:

| Command / setting | Source |
| --- | --- |
| `./unixnu defconfig … -D …` and `./unixnu build firmware --uefi …` | `UniXNU/UniXNU` → `docs/porting/uefi-firmware.md`, "Build" |
| `./setup_env.sh -p apt`, `python3 build_uefi.py -d <codename>` | `Mu-Silicium/Building.md` |
| `runs-on: ubuntu-24.04`, apt-then-`setup_env.sh` bootstrap | `Mu-Silicium/.github/workflows/active_devices.yml` |
| `PACKAGES_PATH` needs `{uefi}`, `{tree}/package`, `{tree}/drivers/DarwinBoot`, `{edk2}` | `docs/porting/uefi-firmware.md`, "DSC and FDF"; already encoded in `board.toml [firmware].packages` |
| Artifact name carrying the source SHA | this directory's convention (`probe.md` records every SHA it quotes) |

Two deliberate deviations, both written down rather than hidden:

- **`actions/checkout@v4` / `upload-artifact@v4`**, while Mu-Silicium's own CI uses
  `@v7`. v4 is the version this workflow was written against; bump both if the org
  standard is newer.
- **`./unixnu build firmware` rather than Mu-Silicium's `build_uefi.py -d`.** Both
  exist. UniXNU's driver is the one that knows about `board.toml`, the UniXNU and
  DarwinBoot INFs, the board patches and `[firmware].fd`; `build_uefi.py` is
  Mu-Silicium's own entry point and would not include the UniXNU drivers. If a
  maintainer disagrees, the alternative one-liner is in the table above.

## 4. What a green run would and would not mean

Would mean: EDK II produced a firmware volume for `opd2511Pkg` at that pinned
commit, and its size can be compared with `[uefi_fd] size`.

**A run where `check-package` reports `NOT PRESENT` is a negative result, not a
passing build.** That is written into the run summary in words, because a skipped
job and a green job look identical in the checks list.

Would not mean:

- that it boots — no board was involved;
- that it is the right size for the loader: `uefi_fd.base` / `.size` in
  `Resources/Configs/opd2511.toml` are still unmeasured (see README §6), so the
  "volume size" check the driver performs has nothing trustworthy to compare
  against;
- that the display, storage or input DXE drivers work — none exist yet.

The first hardware step after a green build is still `fastboot boot`, RAM only, and
it needs the payload embedded in the kernel field (boot header v4, `ramdisk_size`
0 — `docs/boot-image.md` in the device repo).

## 5. Running it

The workflow is dispatched by hand or on a push touching `uefi/**`:

```sh
# after pushing this repo, or from the Actions tab:
gh workflow run build-uefi.yml
```

I cannot run it for you: it executes on GitHub, on an account that owns the fork,
and this environment has no push access (nothing in this session was pushed).
When `opd2511Pkg` lands, the same dispatch produces the FD with no further edits
here — that is the point of writing it now, before the package exists.

## 6. Where this stands (measured, 2026-12-15)

- Run `49510049278` at device-repo `357420a` — **`build-firmware` succeeded**: EDK II built
  `opd2511Pkg`, the FD was located and uploaded as artifact
  `SILICIUM_UEFI-opd2511-0842714…`. `SILICIUM_UEFI.fd` is exactly 3,145,728 bytes
  (`0x300000`, matching `uefi_fd.size`), sha256 `be49ea8080b8c417049ed0bd00989e986969d0e3ab9782bfd654079d1ec804d1`.
  That is a build result, not a boot: nothing has run on the board.
- The same workflow now also packs `boot.img` (DTB fetched from release asset
  `dtb-base-v1`, sha256 checked, then `unixnu bootimg --fd … --dtb … --ramdisk none`
  and a size/sha256 sanity check) and uploads it as `boot-opd2511-<mu sha>`. **Those
  four steps have not run yet** — written after the FD build, awaiting the next dispatch.
- The earlier error `schema_version = 2 requires [board] soc_source and os_profile` is
  why `board.toml` went back to schema 1: schema 2 needs a shared SoC repo that does
  not exist publicly yet. macOS remains the target OS (`macos-27.3-26C5035r`), chosen
  at payload time.
- Hardware attempt after that build (reported by the coordinator): boot.img from
  run 49514669829 was flashed to `boot_a`; ABL showed the OPPO logo, then black,
  then the unit fell into EDL, and long-press power booted slot B (stock Android).
  So ABL accepts our boot.img, and BootShim+UEFI died — consistent with the FD
  being a Pakala (SM8750) build (GIC 0x16000000/0x16080000) on an SM8850P board.
- **SM8850 SoC shim added**: `uefi/CanoePkg/` (derived from PakalaPkg: measured
  GIC 0x17000000/0x17080000, 8 cores / 2 clusters, SM8850P part number), overlaid
  as `Silicon/Qualcomm/CanoePkg` and `!include`d by `opd2511.dsc`. Not yet built or
  run; SIDs, ACPI OEM id and SMBIOS model string remain TODO(verify).

## 7. If the runner also fails

The two most likely causes, in order:

1. **`./setup_env.sh -p apt` runs `sudo apt full-upgrade -y` when `CI_BUILD=true`.**
   That flag is not set in this workflow (upstream's CI sets it). If the bootstrap
   fights the runner image, drop that step — the explicit `apt-get install` list
   above already covers it.
2. **The submodule checkout is the expensive part** (~5 GB per Building.md). A
   failure here is a `git` error in the log, not an EDK II error: read the step name
   before assuming the build is broken.
