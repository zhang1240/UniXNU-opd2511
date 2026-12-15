# SPDX-License-Identifier: BSD-2-Clause-Patent
"""文档里每个数字要么有来源，要么明确标成待测/待验证。

这个测试针对一个很具体的失败模式：过几周回来看 "dram_size = 0x6E00000"，
没人记得这是实测的、从别的机型抄的、还是随手编的。

三条规矩：
1. 「已实测」每行都要有命令，且命令能在 evidence/ 里逐字找到；
2. 「待测」表必须与 board.toml 的 [provenance] 里挂号的键逐字一致（值也要一致）；
3. 文档不许再写第二个“解出几个 DT”这种没有日志支撑的数量。
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "device.md"
BOARD = ROOT / "board.toml"
EVIDENCE_DIR = ROOT / "evidence"

MEASURED_STATUS = {"实测", "继承待验"}
WINDOW_TAG = "实测窗口，硬件未验证"
BUILD_TAG = "构建参数，非实测"
# FLOOR_TAG 为什么存在：ADT 的 owned_memory_size 有硬下限（256 MiB，devicetree.py:319-322），
# 而本机实测窗口只有 110 MiB。两个事实必须能分开表达，不能让测试只认识“实测窗口”和“构建参数”，
# 否则要么把 110 MiB 写大（假），要么把键删了（没记录）。第三种标签就是为了不二选一。
FLOOR_TAG = "ADT 取值下限，非本机可给 XNU 的内存"
PROVENANCE_VALUES = {"实测", "待测", WINDOW_TAG, BUILD_TAG, FLOOR_TAG}


def rows(section_title: str) -> list[list[str]]:
    text = DOC.read_text(encoding="utf-8")
    try:
        start = text.index(section_title)
    except ValueError:
        raise AssertionError(f"docs/device.md has no section {section_title!r}") from None
    body = text[start:]
    end = body.find("\n## ", 1)
    if end != -1:
        body = body[:end]

    out: list[list[str]] = []
    for line in body.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 2:
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        if cells[0] in {"项目", "键"}:
            continue
        out.append(cells)
    return out


def board() -> dict:
    with BOARD.open("rb") as fh:
        return tomllib.load(fh)


def board_value(dotted: str):
    node = board()
    parts = dotted.split(".")
    for part in parts[:-1]:
        node = node[part]
    return node[parts[-1]]


def provenance() -> dict:
    return board()["provenance"]


def evidence_text() -> str:
    files = sorted(EVIDENCE_DIR.glob("*.txt"))
    assert files, "evidence/ is empty"
    return "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in files)


def test_every_measured_row_has_source_and_status():
    for cells in rows("## 已实测"):
        assert len(cells) == 4, f"row has {len(cells)} columns, expected 4: {cells}"
        item, value, source, status = cells
        assert item and value, f"empty cell in row: {cells}"
        assert source, f"{item!r} has no 来源"
        assert status in MEASURED_STATUS, f"{item!r} has unknown 状态 {status!r}"


def test_every_measured_row_is_backed_by_evidence():
    """「已实测」里每一条反引号包起来的命令/属性，都必须能在 evidence/ 里找到。"""
    evidence = evidence_text()
    for cells in rows("## 已实测"):
        item, _, source, status = cells
        if status != "实测":
            continue
        spans = re.findall(r"`([^`]+)`", source)
        assert spans, f"{item!r} 标了实测却没有可追溯的出处（反引号里的命令/属性名）"
        missing = [s for s in spans if s not in evidence]
        assert not missing, f"{item!r} 的出处 {missing} 在 evidence/ 里找不到"


def test_pending_rows_match_provenance_tags():
    documented = {cells[0]: cells[1] for cells in rows("## 待测")}
    tagged = {key for key, value in provenance().items() if value == WINDOW_TAG}
    assert set(documented) == tagged, (
        f"docs/device.md 待测={sorted(documented)} but [provenance] 标 {WINDOW_TAG} 的键={sorted(tagged)}"
    )
    for dotted, shown in documented.items():
        assert shown.lower() == str(board_value(dotted)).lower(), (
            f"docs/device.md 写 {dotted}={shown}，board.toml 是 {board_value(dotted)}"
        )


def test_pending_rows_explain_how_to_measure():
    for cells in rows("## 待测"):
        assert len(cells) >= 3, f"row too short: {cells}"
        assert cells[2].strip(), f"{cells[0]!r} 没说依据"
        assert cells[-1].strip(), f"{cells[0]!r} does not say how to measure it"


def test_provenance_tags_are_known_values():
    for key, value in provenance().items():
        assert value in PROVENANCE_VALUES, f"[provenance] {key} = {value!r} 不是合法等级"
    assert provenance(), "[provenance] 不能为空 —— 否则这份文档就没有机器可读的溯源了"
    assert any(v == BUILD_TAG for v in provenance().values()), (
        "payload.size_mib 这类推导出来的构建参数必须单独挂号，不能混进实测"
    )


def test_gic_and_timebase_are_measured_not_inherited():
    """GIC 与时基在本机已实测（verifier 独立复核过），别再退回“继承待验”。"""
    measured = {cells[0]: cells for cells in rows("## 已实测")}
    for item, needle in (
        ("GIC 分发器/重分发器", "GICD"),
        ("架构时基", "clock-frequency"),
    ):
        assert item in measured, f"docs/device.md 已实测表里没有 {item!r}"
        _, _, source, status = measured[item]
        assert status == "实测", f"{item!r} 应为实测，实际 {status!r}"
        assert needle in source, f"{item!r} 的来源没指向 {needle}"


def test_no_second_dt_count():
    """docs/PORTING.md 曾写「14 个 DT」而本文件写「26 号设备树」，两处矛盾且都无解包日志。"""
    text = DOC.read_text(encoding="utf-8")
    offenders = re.findall(r"\d+\s*(?:个\s*DT|号设备树)", text)
    assert not offenders, f"docs/device.md 又出现了没有日志支撑的 DT 数量：{offenders}"


def test_evidence_files_cover_device():
    evidence = evidence_text()
    assert "OPD2511" in evidence and "SM8850P" in evidence
    assert re.search(r"ro\.boot\.verifiedbootstate\s*\n?\s*orange", evidence), (
        "evidence lost the boot state"
    )
