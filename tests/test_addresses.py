# SPDX-License-Identifier: BSD-2-Clause-Patent
"""同一组板级事实必须 board.toml、ADT 脚本、文档、证据四处一致。

这类"文档里写 0x17000000、脚本里写 0x17010000"的错误，真机上表现为黑屏，
很难反查，所以在这里拦住。第二类错误更隐蔽：脚本自己抄了一份面板/触控值，
board.toml 改了它不知道。所以这里既比对值，也比对"脚本不许留副本"。
"""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOARD = ROOT / "board.toml"
ADT_SCRIPT = ROOT / "scripts" / "make-opd2511-adt.py"
DOC = ROOT / "docs" / "device.md"
DOCS_DIR = ROOT / "docs"
EVIDENCE = ROOT / "evidence" / "2026-12-15-adb-props.txt"
EVIDENCE_DIR = ROOT / "evidence"

# 板级事实：这些值只允许出现在 board.toml（和引用它的文档）里，不许在脚本里写死。
BOARD_FACT_PATHS = (
    ("panel", "model"),
    ("panel", "resolution"),
    ("panel", "panel_id"),
    ("panel", "pcb"),
    ("touch", "compatible"),
    ("platform", "msm_id"),
    ("platform", "board_id"),
    ("platform", "compatible"),
)


def load_board() -> dict:
    with BOARD.open("rb") as fh:
        return tomllib.load(fh)


def board_platform() -> dict:
    return load_board()["platform"]


def adt_module():
    spec = importlib.util.spec_from_file_location("make_opd2511_adt", ADT_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def adt_platform() -> dict:
    return adt_module().PLATFORM


def normalise(text: str) -> str:
    """文档里写 2400×3392、board.toml 里写 2400x3392，比之前先统一。"""
    return text.replace("\u00d7", "x").lower()


def mentions(text: str, value: str) -> bool:
    """按词边界匹配。纯子串匹配下 msm_id="0x8" 会命中 0x80000000，测试等于白写。"""
    pattern = r"(?<![0-9a-z])" + re.escape(normalise(value)) + r"(?![0-9a-z])"
    return re.search(pattern, normalise(text)) is not None


def docs_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(DOCS_DIR.glob("*.md")))


def board_hex_values() -> set[str]:
    """board.toml 里所有十六进制值的集合，全部小写、带 0x。"""
    values: set[str] = set()
    for section in ("platform", "panel"):
        for value in load_board().get(section, {}).values():
            if isinstance(value, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,16}", value):
                values.add(value.lower())
    load_base = load_board().get("bootimg", {}).get("load_base")
    if isinstance(load_base, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,16}", load_base):
        values.add(load_base.lower())
    return values


def test_board_and_adt_scripts_agree():
    board = board_platform()
    adt = adt_platform()
    for key, value in adt.items():
        assert key in board, f"[platform] missing {key}"
        assert board[key] == value, f"{key}: board.toml={board[key]!r} vs adt script={value!r}"


def test_docs_quote_the_same_addresses():
    text = DOC.read_text(encoding="utf-8")
    for key, value in board_platform().items():
        if isinstance(value, str) and value.startswith("0x"):
            assert mentions(text, value), f"docs/device.md never mentions {key}={value}"


def test_platform_section_has_no_unmirrored_keys():
    """[platform] 里每个地址都得有人消费：镜像进 PLATFORM，或进板级事实清单。"""
    hexed = {
        key: value
        for key, value in board_platform().items()
        if isinstance(value, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,16}", value)
    }
    assert hexed, "[platform] has no hex addresses at all — did board.toml get emptied?"
    consumed = set(adt_platform()) | {key for section, key in BOARD_FACT_PATHS if section == "platform"}
    unknown = set(hexed) - consumed
    assert not unknown, (
        f"board.toml [platform] has address(es) no one consumes: {sorted(unknown)}; "
        "mirror them in PLATFORM or add them to BOARD_FACT_PATHS so they reach adt-input.json"
    )

    # 双向：不只"脚本知道的键存在"，还要确认每个地址真的进了生成的输入。
    emitted = json.dumps(adt_module().build_payload(load_board()))
    for key, value in hexed.items():
        assert mentions(emitted, value), f"platform.{key}={value} never reaches adt-input.json"


def test_docs_quote_the_same_timebase():
    text = DOC.read_text(encoding="utf-8")
    hz = board_platform()["timebase_hz"]
    assert f"{hz / 1_000_000:g} MHz" in text or f"{hz} Hz" in text, "docs/device.md lacks the timebase"


def test_measured_addresses_have_evidence():
    """证据按目录找，不钉死某一个文件——新的日期文件不该让旧检查失明。"""
    evidence = "\n".join(
        p.read_text(encoding="utf-8", errors="replace") for p in EVIDENCE_DIR.glob("*") if p.is_file()
    )
    for value in ("1d84000", "1a80000"):
        assert value in evidence, f"evidence/ does not back the measured address {value}"


def test_kernel_window_has_evidence():
    """load_base 若是实测值，evidence/ 里必须能找到这串地址，否则它就是编的。"""
    load_base = load_board().get("bootimg", {}).get("load_base")
    assert isinstance(load_base, str) and load_base.startswith("0x"), (
        f"bootimg.load_base={load_base!r} is not a measured hex window; "
        "the ADT step needs the real one (see docs/device.md 待测表)"
    )
    needle = load_base[2:].lower()
    haystack = "\n".join(
        p.read_text(encoding="utf-8", errors="replace") for p in EVIDENCE_DIR.glob("*") if p.is_file()
    ).lower()
    assert needle in haystack, f"no evidence in evidence/ backs bootimg.load_base={load_base}"
    # /proc/iomem 里 "Kernel code" 那一段的终点决定窗口能不能装下 payload，别只抄起点。
    assert re.search(
        needle + r"-[0-9a-f]{8}[^\n]*kernel code", haystack
    ), f"evidence/ quotes {load_base} but never the /proc/iomem \"Kernel code\" range around it"


def test_panel_and_touch_facts_are_documented():
    """board.toml 里的板级值必须在 docs/ 里出现过，否则它只是某个人的记忆。"""
    text = docs_text()
    board = load_board()
    for section, key in BOARD_FACT_PATHS:
        value = board.get(section, {}).get(key)
        assert isinstance(value, str) and value, f"board.toml [{section}].{key} is missing"
        assert mentions(text, value), f"docs/ never mentions [{section}].{key}={value}"


def test_script_keeps_no_second_copy_of_board_facts():
    """脚本只许从 board.toml 读板级值；抄一份就等于埋一颗定时炸弹。"""
    source = normalise(ADT_SCRIPT.read_text(encoding="utf-8"))
    board = load_board()
    for section, key in BOARD_FACT_PATHS:
        value = normalise(str(board.get(section, {}).get(key, "")))
        if len(value) < 6:  # "0x8"、"vid" 这类短值天生是别的常量的子串，比了也没意义
            continue
        assert value not in source, f"{ADT_SCRIPT.name} hardcodes [{section}].{key}={value}"


def test_emitted_input_matches_board():
    module = adt_module()
    board = load_board()
    payload = module.build_payload(board)

    assert payload["schema"] >= 2
    assert payload["device"] == board["board"]["name"]
    assert payload["soc"] == board["board"]["soc"]

    for key, value in board["panel"].items():
        assert payload["panel"][key] == value, f"panel.{key} not taken from board.toml"
    assert payload["touch"]["compatible"] == board["touch"]["compatible"]
    for key in ("msm_id", "board_id", "compatible"):
        assert payload["platform_id"][key] == board["platform"][key], f"platform.{key} not taken from board.toml"

    assert payload["gic"]["distributor"] == module.PLATFORM["gic_dist"]
    assert payload["gic"]["redistributor"] == module.PLATFORM["gic_redist"]
    assert payload["timebase_hz"] == module.PLATFORM["timebase_hz"]
    assert payload["storage"]["ufs_controller"] == module.PLATFORM["ufs_ctrl"]
    assert payload["qup"]["spi"] == module.PLATFORM["qup_spi"]

    cpus = payload["cpus"]
    assert len(cpus) == module.CPU_COUNT == 8, f"expected 8 CPU records, got {len(cpus)}"
    assert [c["index"] for c in cpus] == list(range(8))
    assert [c["role"] for c in cpus].count("boot") == 1 and cpus[0]["role"] == "boot"

    assert payload["kernel_window"]["load_base"] == board["bootimg"]["load_base"]
    assert payload["kernel_window"]["measured"] is True


def test_validate_rejects_a_board_without_panel_pcb():
    module = adt_module()
    board = load_board()
    assert module.validate(board) == [], f"current board.toml should validate clean: {module.validate(board)}"

    broken = copy.deepcopy(board)
    del broken["panel"]["pcb"]
    problems = module.validate(broken)
    assert any("panel.pcb" in p for p in problems), f"dropping panel.pcb went unnoticed: {problems}"

    # 确认校验不是"一有问题就全报"：删掉的那一个之外不该牵连别的键。
    assert not any("touch.compatible" in p for p in problems)


def _board_without(section: str, key: str) -> str:
    """把 board.toml 复制一份、删掉 ``[section]`` 里的一行 ``key = ...``，返回文本。"""
    lines = BOARD.read_text(encoding="utf-8").splitlines(keepends=True)
    in_section = False
    removed = False
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_section = stripped == f"[{section}]"
        if in_section and re.match(rf"^{re.escape(key)}\s*=", stripped):
            removed = True
            continue
        out.append(line)
    assert removed, f"cannot prove the failure path: board.toml has no [{section}].{key} to remove"
    return "".join(out)


def _run_script(board_path: Path, out_path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(ADT_SCRIPT), "--board", str(board_path), "-o", str(out_path)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )


def test_script_runs_clean_on_the_real_board():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "adt-input.json"
        result = _run_script(BOARD, out)
        assert result.returncode == 0, f"script failed on the real board: {result.stderr}"
        payload = json.loads(out.read_text(encoding="utf-8"))
        for key in ("panel", "touch", "platform_id", "cpus", "kernel_window"):
            assert key in payload, f"adt-input.json lost {key}"


def test_script_fails_loudly_when_a_required_board_key_is_missing():
    """缺键必须非零退出、指名道姓、且不产出半成品 JSON。"""
    for section, key in (("panel", "pcb"), ("touch", "compatible"), ("platform", "msm_id")):
        with tempfile.TemporaryDirectory() as tmp:
            board_path = Path(tmp) / "board.toml"
            board_path.write_text(_board_without(section, key), encoding="utf-8")
            out = Path(tmp) / "adt-input.json"
            result = _run_script(board_path, out)
            assert result.returncode != 0, f"missing [{section}].{key} still exited 0"
            assert f"{section}.{key}" in result.stderr, (
                f"stderr never names the missing key [{section}].{key}: {result.stderr!r}"
            )
            assert not out.exists(), "script wrote an ADT input from an incomplete board description"


def test_no_stale_address_literals_outside_known_files():
    """GIC 段地址允许被别的文档引用，但不许出现一个**和 board.toml 不一样**的副本。

    只禁"出现"会误伤引用板级事实的文档（docs/panel.md、pr/*.md），
    所以这里比的是值：允许的字面量 = board.toml 里真有的那些。
    """
    allowed_values = board_hex_values()
    allowed = {BOARD.resolve(), ADT_SCRIPT.resolve(), DOC.resolve(), EVIDENCE.resolve()}
    generated = {"adt-input.json"}          # 由脚本产出，不代表第二份真相
    generated_dirs = {"out", "build", "__pycache__"}
    pattern = re.compile(r"0x170[0-9A-Fa-f]{5}", re.IGNORECASE)
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if path.resolve() == Path(__file__).resolve():   # 本文件里存的是正则，不是地址
            continue
        if path.resolve() in allowed or ".git" in path.parts or EVIDENCE_DIR.resolve() in path.resolve().parents:
            continue
        if path.name in generated or generated_dirs & set(path.parts):
            continue
        if path.suffix not in {".py", ".md", ".toml", ".txt", ".yml", ".yaml"}:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        stale = {m.lower() for m in pattern.findall(text)} - allowed_values
        assert not stale, f"GIC address literal(s) {sorted(stale)} in {path.relative_to(ROOT)} match no board.toml value"
