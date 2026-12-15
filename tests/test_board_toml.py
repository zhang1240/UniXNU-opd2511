# SPDX-License-Identifier: BSD-2-Clause-Patent
"""board.toml 的结构、占位符与“值能被证据算术复现”的约束。

这里不检查“值对不对”（那要真机），只检查“写错会立刻炸”和“值凭空改会立刻发现”的东西：
必填键缺失、占位符残留、构建产物路径拼不上、内存窗口跑出实测 System RAM、
板级 id 与 DT 单元对不上、面板/触控值在 bootargs 里找不到。

证据来源：evidence/2026-12-15-adb-dt-values.txt（命令 + 原始输出）。
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOARD = ROOT / "board.toml"
EVIDENCE = ROOT / "evidence" / "2026-12-15-adb-dt-values.txt"
DOC = ROOT / "docs" / "device.md"
TODO_MARK = "TODO(measure)"
HEX_RE = re.compile(r"^0x[0-9A-Fa-f]{1,16}$")
WINDOW_TAG = "实测窗口，硬件未验证"
BUILD_TAG = "构建参数，非实测"
FLOOR_TAG = "ADT 取值下限，非本机可给 XNU 的内存"

REQUIRED = {
    "board": ["name", "soc", "description", "kit"],
    "platform": [
        "gic_dist",
        "gic_redist",
        "timebase_hz",
        "ufs_ctrl",
        "qup_spi",
        "msm_id",
        "board_id",
        "compatible",
    ],
    "panel": ["model", "mode", "resolution", "panel_id", "pcb"],
    "touch": ["compatible"],
    "kernel": ["defconfig", "source_only"],
    "payload": ["volume", "size_mib", "loader", "title", "timeout", "kernel_args"],
    "payload.adt": ["tool", "owned_memory_size", "cpu_regs"],
    "bootimg": ["embed_payload", "load_base"],
    "firmware": ["config", "dsc", "fd", "submodules", "packages"],
    "firmware.defines": ["DEVICE_MODEL", "ENABLE_SECUREBOOT", "MEMORY_PROTECTION", "SHIP_MODE"],
    "provenance": [],
}


def load() -> dict:
    with BOARD.open("rb") as fh:
        return tomllib.load(fh)


def dig(data: dict, dotted: str) -> dict:
    node = data
    for part in dotted.split("."):
        assert part in node, f"missing section [{dotted}]"
        node = node[part]
    return node


def get(dotted: str):
    """取 board.toml 里 a.b.c 形式的键值。"""
    return dig(load(), ".".join(dotted.split(".")[:-1]))[dotted.split(".")[-1]]


def hexval(dotted: str) -> int:
    value = get(dotted)
    assert isinstance(value, str) and HEX_RE.match(value), f"{dotted}={value!r} is not a hex literal"
    return int(value, 16)


def evidence_section(name: str) -> str:
    text = EVIDENCE.read_text(encoding="utf-8", errors="replace")
    try:
        body = text.split(f"# --- {name} ---", 1)[1]
    except IndexError:
        raise AssertionError(f"evidence file has no section {name!r}") from None
    return re.split(r"\n# --- ", body, maxsplit=1)[0]


def od_words(section: str) -> list[str]:
    """取 '$ <cmd>' 之后第一段 od 输出里的 8 位十六进制单元。"""
    words: list[str] = []
    after_command = False
    for line in section.splitlines():
        stripped = line.strip()
        if stripped.startswith("$"):
            after_command = True
            continue
        if not after_command:
            continue
        if re.fullmatch(r"(?:[0-9a-fA-F]{8}\s*)+", stripped):
            words.extend(stripped.split())
        elif words:
            break
    assert words, "no od output found after the command line"
    return words


def big_endian_cell(word: str) -> int:
    """od -tx4 按主机小端打印 DT 的大端单元，读回来要倒字节序。"""
    raw = int(word, 16)
    return int.from_bytes(raw.to_bytes(4, "little"), "big")


def iomem_ranges() -> list[tuple[int, int, str]]:
    out: list[tuple[int, int, str]] = []
    for line in evidence_section("iomem").splitlines():
        match = re.match(r"\s*([0-9a-f]{8})-([0-9a-f]{8})\s*:\s*(.+?)\s*$", line)
        if match:
            out.append((int(match.group(1), 16), int(match.group(2), 16), match.group(3)))
    assert out, "evidence iomem section has no ranges"
    return out


def containing_ram(base: int) -> tuple[int, int]:
    for start, end, label in iomem_ranges():
        if label == "System RAM" and start <= base <= end:
            return start, end
    raise AssertionError(f"load_base {base:#x} is not inside any measured System RAM range")


def kernel_image_extent() -> tuple[int, int]:
    """当前运行中的 Linux 内核映像跨度：code 起点到 data 终点（含中间那段 reserved）。"""
    code = [r for r in iomem_ranges() if r[2] == "Kernel code"]
    data = [r for r in iomem_ranges() if r[2] == "Kernel data"]
    assert code and data, "evidence must carry both the Kernel code and Kernel data ranges"
    return code[0][0], data[0][1]


def first_persistent_reservation(base: int) -> int:
    """load_base 之后第一条“不属于当前内核映像”的保留段起点。"""
    lo, hi = kernel_image_extent()
    _, seg_end = containing_ram(base)
    for start, end, label in sorted(iomem_ranges()):
        if label == "System RAM" or start <= base or start > seg_end:
            continue
        if lo <= start and end <= hi:  # 内核映像内部，换成 XNU 后不再占用
            continue
        return start
    raise AssertionError(f"no reservation found above {base:#x}; window arithmetic has no bound")


# --- 结构与形态 -------------------------------------------------------------


def test_required_keys_present():
    data = load()
    for section, keys in REQUIRED.items():
        node = dig(data, section)
        for key in keys:
            assert key in node, f"[{section}] missing key {key!r}"


def origin_slug() -> str | None:
    """从 .git/config 的 origin URL 取仓库名；没有 .git（归档/CI 工作副本）就返回 None。"""
    config = ROOT / ".git" / "config"
    if not config.is_file():
        return None
    match = re.search(
        r"^\s*url\s*=\s*(\S+)\s*$", config.read_text(encoding="utf-8", errors="replace"), re.MULTILINE
    )
    if not match:
        return None
    return match.group(1).rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")


def test_schema_version_is_one_with_reason():
    """显式 schema 1：schema 2 需要 soc_source/os_profile 与一个不存在的 SM8850 SoC 仓。"""
    data = load()
    assert data.get("schema_version") == 1, (
        f"board.toml schema_version must be 1 for the RAM-boot phase (got {data.get('schema_version')!r}): "
        "schema 2 makes `unixnu defconfig` fail before building (profiles.py:41-45 requires "
        "[board] soc_source + os_profile) and the SM8850 SoC repo soc_source would point at does not exist"
    )
    doc = (ROOT / "docs" / "boot-image.md").read_text(encoding="utf-8")
    assert "schema_version = 2 requires" in doc, (
        "docs/boot-image.md must quote the schema-2 error that forced the choice of schema 1"
    )


def test_board_name_matches_kit():
    """name 与 kit 是同一个东西的两个写法；改一个不改另一个就是改名漏改。"""
    data = load()
    assert data["board"]["name"] == data["board"]["kit"], (
        f'board.name={data["board"]["name"]!r} but board.kit={data["board"]["kit"]!r}'
    )


def test_board_name_matches_repo_identity():
    """仓库身份与 board.name 必须一致。

    不看当前目录名：fork、本地克隆目录、CI 工作目录都可以叫别的名字，
    真身份看 origin URL；没有 .git 时只用“UniXNU-”开头的目录名当佐证，
    其余情况交给 name↔kit / defconfig / dsc 三条继续守。
    """
    name = load()["board"]["name"]
    slug = origin_slug()
    if slug is not None:
        assert slug in {name, f"UniXNU-{name}"}, (
            f"origin repository is {slug!r} but board.name is {name!r} — a rename must touch both"
        )
        return
    if ROOT.name.startswith("UniXNU-"):
        assert ROOT.name == f"UniXNU-{name}", (
            f"checkout directory {ROOT.name!r} implies {ROOT.name.removeprefix('UniXNU-')!r}, "
            f"board.name is {name!r}"
        )


def test_soc_is_canoe():
    assert load()["board"]["soc"] in {"SM8850", "SM8850P"}


def test_volume_fits_fat_limit():
    volume = load()["payload"]["volume"]
    assert volume.isupper(), f"volume {volume!r} must be uppercase"
    assert len(volume) <= 11, f"volume {volume!r} longer than 11 chars"


def test_payload_embedded_for_oppo_abl():
    # OPPO ABL 在 fastboot boot 时会覆盖 ramdisk 字段，payload 必须内嵌进 kernel 字段。
    assert load()["bootimg"]["embed_payload"] is True


def test_adt_tool_exists_in_repo():
    tool = load()["payload"]["adt"]["tool"]
    assert (ROOT / tool).is_file(), f"payload.adt.tool points at missing file: {tool}"


def test_firmware_paths_use_placeholders():
    firmware = load()["firmware"]
    assert "{target}" in firmware["fd"], "firmware.fd must keep the {target} placeholder"
    assert firmware["dsc"].endswith(".dsc")
    assert "opd2511" in firmware["dsc"].lower()


def test_defconfig_name_matches_board():
    data = load()
    assert data["kernel"]["defconfig"].startswith(data["board"]["name"])


def test_no_placeholders_remain():
    """三个占位符都填完了；再冒出待测标记就是有人把没测的东西塞回来了。"""
    def walk(node):
        if isinstance(node, dict):
            for value in node.values():
                yield from walk(value)
        elif isinstance(node, list):
            for value in node:
                yield from walk(value)
        else:
            yield node

    left = [v for v in walk(load()) if v == TODO_MARK]
    assert not left, f"board.toml still carries {len(left)} {TODO_MARK} value(s)"
    for dotted in ("bootimg.load_base", "payload.dram_size", "payload.adt.owned_memory_size"):
        value = get(dotted)
        assert isinstance(value, str) and HEX_RE.match(value), f"{dotted}={value!r} is not hex anymore"


def test_window_keys_are_tagged_not_called_measured():
    """三个窗口值必须在 [provenance] 里标成“实测窗口，硬件未验证”，不能自称实测。"""
    provenance = load()["provenance"]
    windows = {"bootimg.load_base", "payload.dram_size"}
    missing = windows - set(provenance)
    assert not missing, f"[provenance] does not tag {sorted(missing)}"
    for key, value in provenance.items():
        assert value in {"实测", "待测", WINDOW_TAG, BUILD_TAG, FLOOR_TAG}, f"{key} has unknown provenance {value!r}"
        assert key.split(".")[-1] in dig(load(), ".".join(key.split(".")[:-1])), (
            f"[provenance] names {key}, which does not exist in board.toml"
        )
    for key in windows:
        assert provenance[key] == WINDOW_TAG, f"{key} must be tagged {WINDOW_TAG}, got {provenance[key]!r}"
    assert provenance["payload.adt.owned_memory_size"] == FLOOR_TAG, (
        "owned_memory_size is the ADT's floor, not a measured window: "
        f"got {provenance['payload.adt.owned_memory_size']!r}"
    )


def test_build_parameters_are_not_labelled_measured():
    """卷大小是推导出来的构建参数，不能和实测窗口混为一谈。"""
    provenance = load()["provenance"]
    assert provenance.get("payload.size_mib") == BUILD_TAG, (
        f"payload.size_mib must be tagged {BUILD_TAG}, got {provenance.get('payload.size_mib')!r}"
    )
    doc = DOC.read_text(encoding="utf-8")
    assert "打包参数" in doc, "docs/device.md must say the volume size is a build parameter"


# --- 值能被证据复现 ---------------------------------------------------------


def test_load_base_matches_measured_kernel_code():
    """load_base 必须等于 /proc/iomem 里 "Kernel code" 段的起点。"""
    code = [r for r in iomem_ranges() if r[2] == "Kernel code"]
    assert code, "evidence iomem section lost the Kernel code range"
    start, end, _ = code[0]
    actual = hexval("bootimg.load_base")
    assert actual == start, f"bootimg.load_base={actual:#x} but measured Kernel code starts at {start:#x}"
    assert actual <= end, f"bootimg.load_base={actual:#x} is above the measured Kernel code end {end:#x}"


def test_memory_windows_stay_inside_measured_system_ram():
    base = hexval("bootimg.load_base")
    dram = hexval("payload.dram_size")

    seg_start, seg_end = containing_ram(base)
    assert dram % 0x10000 == 0, f"payload.dram_size={dram:#x} is not 64 KiB aligned"
    assert base + dram - 1 <= seg_end, (
        f"window {base:#x}..{base + dram - 1:#x} runs past the measured System RAM "
        f"end {seg_end:#x} (segment {seg_start:#x}..{seg_end:#x})"
    )


def test_window_ends_exactly_at_the_first_persistent_reservation():
    """窗口 = load_base 到第一条持久保留段；改任何一个数字，这条就该红。"""
    base = hexval("bootimg.load_base")
    dram = hexval("payload.dram_size")
    boundary = first_persistent_reservation(base)

    assert dram % 0x200000 == 0, f"window {dram:#x} must be 2 MiB aligned"
    gap = boundary - (base + dram)
    assert 0 <= gap < 0x200000, (
        f"window {base:#x}..{base + dram - 1:#x} must stop before the reservation at "
        f"{boundary:#x} and waste less than 2 MiB on alignment, but the gap is {gap:#x}"
    )


def test_window_excludes_every_persistent_child_range():
    """把 System RAM 的所有子段减掉后，窗口里只允许剩当前内核映像自己的那几段。"""
    base = hexval("bootimg.load_base")
    dram = hexval("payload.dram_size")
    seg_start, _ = containing_ram(base)
    lo, hi = kernel_image_extent()

    inside = [
        (start, end, label)
        for start, end, label in iomem_ranges()
        if label != "System RAM" and seg_start <= start and base <= start < base + dram
    ]
    for start, end, label in inside:
        assert lo <= start and end <= hi, (
            f"{start:08x}-{end:08x} ({label}) sits inside the window "
            f"{base:#x}..{base + dram - 1:#x} but is not part of the transient kernel image"
        )


def boot_partition_bytes() -> int:
    text = (ROOT / "evidence" / "boot" / "2026-12-15-slots-partitions.txt").read_text(
        encoding="utf-8", errors="replace"
    )
    match = re.search(r"^boot_b\s+(\d+)", text, re.MULTILINE)
    assert match, "evidence/boot/2026-12-15-slots-partitions.txt lost boot_b's size"
    return int(match.group(1))


def test_payload_volume_fits_the_window_with_slack():
    """卷 + 内核/ADT 要有地方放：窗口至少比卷大 8 MiB。"""
    dram = hexval("payload.dram_size")
    volume = int(load()["payload"]["size_mib"]) * 1024 * 1024
    slack = 8 * 1024 * 1024
    assert dram >= volume + slack, (
        f"dram_size={dram // 1024 // 1024} MiB must hold payload.size_mib="
        f"{load()['payload']['size_mib']} MiB plus {slack // 1024 // 1024} MiB of slack"
    )


def test_payload_volume_fits_the_boot_partition():
    """卷内嵌在 kernel 字段，所以真正的上限是 boot 分区，比内存窗口更紧。"""
    partition = boot_partition_bytes()
    volume = int(load()["payload"]["size_mib"]) * 1024 * 1024
    overhead = 3 * 4096  # v4 头 + v4 签名 + 安全页
    assert volume + overhead <= partition, (
        f"payload.size_mib={load()['payload']['size_mib']} MiB ({volume} B) + {overhead} B framing "
        f"does not fit the measured boot partition ({partition} B)"
    )
    doc = (ROOT / "docs" / "boot-image.md").read_text(encoding="utf-8")
    assert "100 651 008" in doc and "95.988" in doc, (
        "docs/boot-image.md must keep the arithmetic that proves the ceiling"
    )


def test_image_settings_match_measured_header():
    """工具默认 header_version=0，本机 ABL 只收 v4；这两行必须与证据对得上。"""
    image = load()["bootimg"]["image"]
    assert image["header_version"] == 4, (
        f"[bootimg.image].header_version={image['header_version']!r}; bootimg.py defaults to 0 "
        "and this board's header is v4"
    )
    assert image["pagesize"] == 4096, f"[bootimg.image].pagesize={image['pagesize']!r}"
    assert image["kernel_compression"] == "none", (
        f"[bootimg.image].kernel_compression={image.get('kernel_compression')!r}; "
        "bootimg.py defaults to gzip, but stock boot_b's kernel field is an uncompressed ARM64 Image"
    )
    boot = (ROOT / "evidence" / "boot" / "2026-12-15-boot-header.txt").read_text(
        encoding="utf-8", errors="replace"
    )
    vendor = (ROOT / "evidence" / "boot" / "2026-12-15-vendor_boot-header.txt").read_text(
        encoding="utf-8", errors="replace"
    )
    assert re.search(r"header_version\s+4\b", boot), "evidence no longer shows header_version 4"
    assert re.search(r"page_size\s+0x1000 = 4096", vendor), "evidence no longer shows page_size 4096"
    assert "41 52 4d 64" in boot, "evidence no longer shows the ARMd magic at +56 of the stock kernel field"


def test_max_image_bytes_matches_boot_partition():
    """上限就该是分区实测值，不是拍脑袋的整数。"""
    assert load()["bootimg"]["max_image_bytes"] == boot_partition_bytes(), (
        "[bootimg].max_image_bytes must equal the measured boot partition size"
    )


def test_owned_memory_size_is_the_adt_floor_not_a_measurement():
    """owned_memory_size 现在装的是 ADT 下限（256 MiB），不是实测窗口；两者不能混淆。"""
    owned = hexval("payload.adt.owned_memory_size")
    dram = hexval("payload.dram_size")
    assert owned == 0x10000000, (
        f"payload.adt.owned_memory_size={owned:#x}; the ADT accepts 256 MiB..16 GiB in 2 MiB steps, "
        "so the stored value must be the 256 MiB floor (devicetree.py:319-322)"
    )
    assert owned >= 0x10000000 and owned % 0x200000 == 0
    assert owned > dram, (
        "the ADT floor being larger than the measured window is the whole point — if it is not, "
        "one of the two keys has the wrong value"
    )
    provenance = load()["provenance"]
    assert provenance["payload.adt.owned_memory_size"] == FLOOR_TAG, (
        "the ADT floor must be tagged as such, never as a measured window"
    )
    doc = (ROOT / "docs" / "boot-image.md").read_text(encoding="utf-8")
    assert "256 MiB" in doc and "110 MiB" in doc, (
        "docs/boot-image.md must contrast the ADT floor with the measured window"
    )
    assert "Owned memory must be 256 MiB" in doc, "the doc must quote the constraint it is obeying"


def test_volume_smaller_than_other_ports_is_explained():
    """本机卷比同类机的 180 MiB 小，docs 必须写清是窗口卡死的，不是随手写的。"""
    size_mib = int(load()["payload"]["size_mib"])
    if size_mib >= 180:
        return
    text = DOC.read_text(encoding="utf-8")
    assert f"{size_mib} MiB" in text, f"docs/device.md never explains the {size_mib} MiB volume"
    assert "180" in text, "docs/device.md must contrast with the 180 MiB other ports use"
    assert "打包参数" in text, "docs/device.md must say the volume size is a build parameter, not a measurement"


def test_window_boundary_and_unknown_owner_are_documented():
    """窗口为什么停在那儿、停的是谁，文档必须能查到。"""
    boundary = first_persistent_reservation(hexval("bootimg.load_base"))
    text = DOC.read_text(encoding="utf-8")
    assert f"{boundary:08x}" in text.lower(), (
        f"docs/device.md never names the reservation at {boundary:08x} that bounds the window"
    )
    assert "non_secure_display_region" in text, (
        "docs/device.md must name at least one of the dynamically placed reserved-memory pools "
        "that occupy the run bounding the window"
    )
    assert "来源未查明" not in text, (
        "the pools are in the DT (size + alloc-ranges), so calling their owner unknown is false"
    )


def test_platform_ids_match_dt_cells():
    """msm-id / board-id 必须等于 DT 首单元（按大端读回来），不是抄来的数字。"""
    msm = big_endian_cell(od_words(evidence_section("msm-id"))[0])
    board = big_endian_cell(od_words(evidence_section("board-id"))[0])
    assert hexval("platform.msm_id") == msm, f"platform.msm_id vs DT {msm:#x}"
    assert hexval("platform.board_id") == board, f"platform.board_id vs DT {board:#x}"


def od_c_strings(section: str) -> list[str]:
    """把 od -c 的字符矩阵拼回 NUL 分隔的字符串列表。"""
    entries: list[str] = []
    current = ""
    for line in section.splitlines():
        stripped = line.strip()
        match = re.match(r"^[0-7]{7}\s+(.*)$", stripped)
        if not match:
            continue
        for token in match.group(1).split():
            if token == "\\0":
                entries.append(current)
                current = ""
            else:
                current += token
    if current:
        entries.append(current)
    return entries


def test_platform_compatible_appears_in_root_compatible_list():
    listed = od_c_strings(evidence_section("compatible"))
    assert listed[:1] == ["qcom,canoe-mtp"], f"could not rebuild the DT compatible list: {listed}"
    compatible = load()["platform"]["compatible"]
    assert compatible in listed, f"platform.compatible={compatible!r} not in DT root list {listed}"


def test_panel_and_touch_facts_appear_in_bootargs():
    bootargs = evidence_section("bootargs")
    panel = load()["panel"]
    touch = load()["touch"]

    assert f"{panel['model']}_{panel['mode']}" in bootargs, (
        f"panel {panel['model']}/{panel['mode']} not in bootargs"
    )
    assert panel["panel_id"] in bootargs, f"panel_id {panel['panel_id']} not in bootargs"
    assert f"PcbVersion-{panel['pcb']}" in bootargs, f"pcb {panel['pcb']} not in bootargs"
    assert touch["compatible"] in bootargs, f"touch {touch['compatible']} not in bootargs"

    assert re.fullmatch(r"\d+x\d+", panel["resolution"]), (
        f"panel.resolution={panel['resolution']!r} is not WxH"
    )
    wm_size = re.search(r"Physical size: (\d+x\d+)", evidence_section("resolution"))
    assert wm_size, "evidence lost the wm size output"
    assert wm_size.group(1) == panel["resolution"], (
        f"panel.resolution={panel['resolution']} vs wm size {wm_size.group(1)}"
    )


def test_gic_and_timebase_backed_by_measured_ranges():
    """GIC 两段和 19.2 MHz 时基现在都算实测，就必须在 iomem / DT 输出里找得到。"""
    iomem = evidence_section("iomem") + evidence_section("gic")
    for dotted, label in (("platform.gic_dist", "GICD"), ("platform.gic_redist", "GICR")):
        value = hexval(dotted)
        assert f"{value:08x}-" in iomem, f"{dotted}={value:#x} not found in measured iomem"
        assert label in iomem, f"iomem excerpt lost the {label} line"
    timebase = load()["platform"]["timebase_hz"]
    dt_hz = big_endian_cell(od_words(evidence_section("timebase"))[0])
    assert timebase == dt_hz == 19_200_000, f"timebase {timebase} vs DT clock-frequency {dt_hz}"
