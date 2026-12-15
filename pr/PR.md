# PR: add OPD2511 (opd2511) bring-up record and device page

## Title

```
docs(devices): add OPPO Pad 5 Pro (opd2511) bring-up record
```

One commit is enough for this change. If the maintainer prefers device
registration and prose separate, split as
`feat(devices): register opd2511` + `docs(devices): add opd2511 page`.

Base: `UniXNU/UniXNU` @ `main`. No push and no PR has been opened from this side;
this directory is the patch proposal.

---

## Summary

Adds a device record and a bilingual device page for the **OPPO Pad 5 Pro
(OPD2511 / OP6546L1, `canoe`, SM8850P)**.

The port is at **bring-up**: UEFI is not built, XNU is not compiled, and nothing
has booted on this board. The record is submitted so the board facts are
registered and traceable, not because the device works. `record_state` is
`missing`.

What exists today in the device repo (`zhang1240/UniXNU-opd2511`):

- `board.toml` — board data; anything measured as a layout but not yet proven on
  hardware is registered under `[provenance]` as `实测窗口，硬件未验证`
- `docs/device.md` — one row per measured value, each with the `adb` command
- `docs/PORTING.md` — dependency-ordered checklist P0–P3
- `evidence/` — raw `adb` output (`2026-12-15-adb-props.txt`, `2026-12-15-adb-dt-values.txt`)
- `scripts/make-opd2511-adt.py` — ADT *input* generator (validates platform
  constants; it does not emit an ADT)
- `proprietary-files.txt` — vendor file paths only, no binaries
- offline test suite (`python tests/run_tests.py`)

## What this PR does not claim

- No hardware result of any kind. Not a first frame, not an S-checkpoint, not a
  booting XNU.
- No UFS, GPU, panel, touch, PMIC or userland support. `components` lists only
  what the device repo actually wires (`ArmDTPlatform`, `ArmCpu`, `XnuPrelink`,
  `DarwinBoot`).
- Not macOS, and no statement that the device "can run" anything.

## Files this PR touches upstream

| File | Change |
| --- | --- |
| `devices.toml` | append one `[[device]]` block (from `pr/devices-entry.toml`); no other edit in that file |
| `docs/devices/opd2511.md` | new (from `pr/device-page-en.md`) |
| `docs/zh/devices/opd2511.md` | new (from `pr/device-page-zh.md`) |

Three files, all additive apart from the one appended record. If the maintainer
prefers to generate the pages with `scripts/sync-devices.py`, the diff reduces to
`devices.toml` alone — see below.

### The sidebar and the pages are generated

`docs/.vitepress/config.mts` does not list devices. `deviceSidebar()` maps over
`docs/.vitepress/device-catalog.json`, which carries `name`, `title` and
`title_zh` — three fields this record already supplies.

`scripts/sync-devices.py` describes itself as "Discover public UniXNU device
repositories and refresh the documentation catalog", and it also renders device
pages from the record (`render_catalog`, and the page title taken from
`entry['title']` / `entry['title_zh']`). Consequences, in order of preference for
the maintainer:

1. **Accept the record only**, run `scripts/sync-devices.py`, and let it write
   `device-catalog.json` and both pages. This is the smallest, most consistent
   diff and it is the form this submission would take if the tooling is run at
   merge time.
2. **Accept the record plus these two pages** if the generator's output for a
   `record_state = "missing"` device is judged too thin: the pages here carry the
   measured board facts, which the stub form drops.

Either way, `device-catalog.json` is committed output. A hand-written catalog
entry is not included here: inventing generator output is worse than shipping a
catalog the maintainer has to refresh.

One deliberate omission: the pages quote no GIC addresses at all, only the phrase
"GIC and timebase are measured on this board" plus a pointer to the device repo.
That keeps one source of truth for those addresses and means the page cannot go
stale if a value is corrected there.

---

## What a maintainer must verify before merging

1. **`record_state = "missing"`.** Follows upstream precedent rather than guesswork:
   `amethyst` is a bring-up port with the same state (`summary` = "Kernel/payload
   preparation; target UEFI integration pending", `record_state = "missing"`), and
   20 records carry `missing`. If a maintainer reads `missing` as "no record at
   all", say so and change it — that is the one call this record cannot make for
   itself.
2. **`os_profile = "ipados-17.7.11-21H461"`.** The string names 126 of the 410
   records in `devices.toml`, so the profile is real and current; it has never
   been exercised on this board, because nothing has booted here.
3. **`components`.** All four names — `ArmDTPlatform`, `ArmCpu`, `XnuPrelink`,
   `DarwinBoot` — are registered in upstream `components.toml`. They were also run
   through the device repo's validator against a four-entry mini components file.
   The remaining risk is semantic, not spelling: do not add UFS/GPU/panel
   components until those drivers exist here.
4. **`repository_id` and `revision`.** Read from the public API on 2026-12-15
   (`1497445388`, `17daa98ec187944b65d0eaebc5bd7e352e59083a`), not typed from
   memory — but the device repo moves, so re-pin `revision` at merge time or the
   site will render a stale tree.
5. **`legacy_page = "link"`.** Most records use `link` (320) over `preserve` (90).
   For a device whose page is being added in the same PR, confirm `link` is the
   intended value.
4. **Paths.** Confirm `docs/devices/opd2511.md` and `docs/zh/devices/opd2511.md`
   match the current tree, and whether `docs/.vitepress/device-catalog.json` needs
   regenerating (see above).
5. **Page content.** The pages follow the `record_state = "missing"` pattern:
   `docs/devices/amethyst.md` is a three-line stub that ends by pointing at
   `porting.toml`, because long device pages are *generated* from the record
   (`docs/devices/sheng.md` says so in as many words). This PR keeps that shape
   and adds only what a reader needs before the record exists: the measured board
   facts and an explicit list of what does not work. If the intent is a stub and
   nothing more, delete the middle sections; the closing line already matches.
6. **Naming.** `title` uses the `"<market name> (<model>)"` form used by
   `sheng` and `amethyst`, and `summary` carries the state line as those records
   do. Check the wording against current convention.
7. **`repository`.** `zhang1240/UniXNU-opd2511` — submitter-owned, deliberately
   not under the `UniXNU` org.
8. **No binaries.** The PR adds text only. The device repo's
   `proprietary-files.txt` lists paths and purposes, with filenames still to be
   confirmed on hardware; nothing is committed there either.
9. **Number audit.** Every value in the pages should be reproducible from the
   command recorded in the device repo's `docs/device.md`. If any single value
   cannot be reproduced, drop that value rather than the row.

## Unverified / unknown, stated plainly

| Item | State |
| --- | --- |
| XNU on this board | never run |
| UEFI firmware | not built |
| ADT | not emitted (input manifest only) |
| Panel IC, touch IC | known from `/proc/device-tree/chosen/bootargs`; timings, DSC, SPI instance and both drivers are not measured |
| GPU / UFS / userland | not started — no driver, no test |
| `dram_size`, `owned_memory_size`, `load_base` | the window is measured as a memory layout and bounded by a runtime reservation; **nothing has been loaded there**. The DT also places `reserved-memory` nodes dynamically and their mapping to the `/proc/iomem` runs is still being pinned down — details in the device repo |
| `qcom,msm-id`, `qcom,board-id` | readable only as `su` (`Permission denied` to uid `shell`); 8 (id, revision) pairs covering both the `0x294` and `0x295` variant words, board-id `(0x8, 0x0)` — a single `0x295` would not be the whole story |
| GICv3 distributor/redistributor, 19.2 MHz timebase | measured on this board (`/proc/iomem`, `arm,gic-v3` node, timer `clock-frequency`); values are in the device repo's `docs/device.md` |
| `os_profile` behaviour | profile never exercised here |

## This is OPD2511, not OPD2413

Stated here because it will otherwise be assumed: the other public OPPO tablet
ports target **OPD2413**. The submitter's hardware is **OPD2511** — different
board (`OP6546L1`), different panel and touch parts. Nothing board-level in this
record was copied from an OPD2413 port, and no number in it was. Only
platform-level practice was reused: OPPO/OnePlus ABL and vbmeta behaviour,
boot.img packaging, UEFI board-package layout. The board values — UFS and QUPv3
addresses included — were read on this unit.

## Checklist

- [x] `devices.toml` record parses (`tomllib`) and validates with the record
      validator from the device repo
- [x] Device page written in both English and Simplified Chinese
- [x] No `config.mts` edit: the device sidebar is generated from the device catalog
- [x] No proprietary binaries — paths only, in the device repo
- [x] No value presented as measured without a command behind it
- [x] Unmeasured values named as unmeasured, never estimated
- [x] `record_state = "missing"`; nothing claims a working port
- [x] Commit subject follows `docs(<area>): …`
- [x] Upstream repo not pushed to; no PR opened from this side
- [ ] Maintainer to confirm `record_state` semantics (item 1 above)
- [ ] Maintainer to confirm `os_profile` exists upstream (item 2 above)
- [ ] Maintainer to run the component check against real `components.toml`
      (item 3 above)

## Evidence that the record is well-formed

Record parsing and structure, from the device repo:

```
$ python -c "import tomllib; d=tomllib.load(open('pr/devices-entry.toml','rb')); print(list(d['device'][0]))"
['name', 'repository', 'title', 'title_zh', 'format', 'soc', 'board', 'os_profile', 'components', 'record_state']
```

The device repo ships a validator for exactly the `components without an area`
class of bug (`tests/test_devices_record.py`, reusable as-is upstream). Run
against this record with a four-entry mini components file (PowerShell on
Windows; the two env vars are the only setup):

```
$ $env:DEVICES_TOML="pr/devices-entry.toml"; $env:DEVICES_COMPONENTS="tests/fixtures/components-mini.toml"
$ python tests/run_tests.py tests/upstream/test_devices_toml.py
ok   test_devices_toml.py::test_every_record_is_structurally_valid
ok   test_devices_toml.py::test_no_device_is_stuck_in_invalid_state

2 passed, 0 failed
```

On the device repo's own suite: not quoted here, deliberately. The device repo
was green at baseline (`28 passed, 0 failed`) and is being edited in the same
round this record was written — `board.toml`, `docs/device.md` and the evidence
files were still moving between runs (`43 passed, 4 failed` at one point, all
four in board/docs assertions belonging to that other work, none of them about
`pr/`). A number that changes under me is not evidence. The claim this PR
actually depends on — the record parses and validates — is the `2 passed` run
above, which touches `pr/` only and does not read `board.toml`.

**Separate follow-up, not part of this PR:** `validate_record` could be moved
into `UniXNU/tests/` so CI rejects records whose component names are not
registered. Offered as its own PR — this one stays a docs/record change.

## Device repo

`https://github.com/zhang1240/UniXNU-opd2511` — board data, evidence, porting
checklist. Nothing in it is a claim of hardware success.
