#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""opd2511 ADT 输入生成器。

这个脚本**不**直接产出 Apple Device Tree 二进制。ADT 的编码由上游 `unixnu` 工具链负责，
设备仓库只负责声明板级事实。脚本做两件事：

1. 从 ``board.toml`` 读取平台与板级事实，生成 ``adt-input.json``（上游 ADT 步骤的输入）。
2. 校验这些事实自洽（十六进制格式、时基、GIC 窗口、面板/触控键存在），不一致直接退出非零。

面板、触控、msm-id/board-id 这些板级值**只从 board.toml 读**，脚本里不留副本：
一份值两个维护者，必然有一天对不上（真机上表现为黑屏或面板点不亮）。

用法::

    python scripts/make-opd2511-adt.py                 # 写 adt-input.json
    python scripts/make-opd2511-adt.py --check         # 只校验，不写文件
    python scripts/make-opd2511-adt.py -o out/adt.json
    python scripts/make-opd2511-adt.py --board other/board.toml   # 换一份板级描述（测试用）

上游接线方式见 docs/PORTING.md 的 P1 段。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BOARD_TOML = REPO_ROOT / "board.toml"

HEX_RE = re.compile(r"^0x[0-9A-Fa-f]{1,16}$")
RESOLUTION_RE = re.compile(r"^[1-9][0-9]{2,4}x[1-9][0-9]{2,4}$")

# 与 board.toml [platform] 同源的镜像常量；tests/test_addresses.py 会校验两边一致。
# 这五个值是平台层常量，脚本自己要用，所以留一份给校验当参照。
PLATFORM = {
    "gic_dist": "0x17000000",
    "gic_redist": "0x17080000",
    "timebase_hz": 19200000,
    "ufs_ctrl": "0x1d84000",
    "qup_spi": "0x1a80000",
}

# ADT 步骤直接消费的板级键：(section, key)。缺一个就不生成输入——
# 缺 [panel].pcb 时上游只会写出一棵"看起来成功"但点不亮屏幕的树。
REQUIRED_BOARD_KEYS = (
    ("panel", "model"),
    ("panel", "mode"),
    ("panel", "resolution"),
    ("panel", "panel_id"),
    ("panel", "pcb"),
    ("touch", "compatible"),
    ("platform", "msm_id"),
    ("platform", "board_id"),
    ("platform", "compatible"),
)

# 面板输出模式：video 模式（QCOM 的 vid）或 command 模式。
PANEL_MODES = {"vid", "cmd"}

# SM8850P：8 核（2 prime + 6 performance）。ADT 只需要每核一条记录，index 0 是引导核。
CPU_COUNT = 8
BOOT_CPU_INDEX = 0

TODO_MARK = "TODO(measure)"


def load_board(path: Path = BOARD_TOML) -> dict:
    with path.open("rb") as fh:
        return tomllib.load(fh)


def _section(board: dict, name: str) -> dict:
    node = board.get(name)
    return node if isinstance(node, dict) else {}


def missing_board_keys(board: dict) -> list[str]:
    """REQUIRED_BOARD_KEYS 里 board.toml 没给的键，按 ``section.key`` 返回。"""
    missing: list[str] = []
    for section, key in REQUIRED_BOARD_KEYS:
        value = _section(board, section).get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(f"{section}.{key}")
    return missing


def _board_hex_fields(board: dict) -> list[tuple[str, object]]:
    """board.toml 里必须是十六进制地址的板级字段（缺键由 missing_board_keys 负责）。"""
    fields: list[tuple[str, object]] = []
    for key in ("msm_id", "board_id"):
        if key in _section(board, "platform"):
            fields.append((f"platform.{key}", _section(board, "platform")[key]))
    for key in ("panel_id", "pcb"):
        if key in _section(board, "panel"):
            fields.append((f"panel.{key}", _section(board, "panel")[key]))
    return fields


def validate(board: dict, platform: dict = PLATFORM) -> list[str]:
    """阻塞性问题：有任何一条就不写输出、退出非零。"""
    errors: list[str] = []

    soc = _section(board, "board").get("soc")
    if soc not in {"SM8850", "SM8850P"}:
        errors.append(f"unexpected soc: {soc!r}")

    missing = missing_board_keys(board)
    if missing:
        errors.append(
            "board.toml is missing required key(s): "
            + ", ".join(missing)
            + " (panel/touch/msm-id facts come from board.toml only, never from this script)"
        )

    for key in ("gic_dist", "gic_redist", "ufs_ctrl", "qup_spi"):
        value = platform.get(key)
        if not isinstance(value, str) or not HEX_RE.match(value):
            errors.append(f"{key}: {value!r} is not a hex address")

    for name, value in _board_hex_fields(board):
        if not isinstance(value, str) or not HEX_RE.match(value):
            errors.append(f"{name}: {value!r} is not a hex address")

    timebase = platform.get("timebase_hz")
    if not isinstance(timebase, int) or not (1_000_000 <= timebase <= 100_000_000):
        errors.append(f"timebase_hz out of plausible range: {timebase!r}")

    # GIC 的 distributor 与 redistributor 不能落在同一段 64 KiB 上。
    dist_raw, redist_raw = str(platform.get("gic_dist", "")), str(platform.get("gic_redist", ""))
    if HEX_RE.match(dist_raw) and HEX_RE.match(redist_raw):
        dist, redist = int(dist_raw, 16), int(redist_raw, 16)
        if dist == redist:
            errors.append("gic_dist and gic_redist are identical")
        if abs(dist - redist) < 0x10000:
            errors.append("gic_dist and gic_redist closer than 64 KiB")

    resolution = _section(board, "panel").get("resolution")
    if resolution is not None and not RESOLUTION_RE.match(str(resolution)):
        errors.append(f"panel.resolution: {resolution!r} is not WIDTHxHEIGHT")

    mode = _section(board, "panel").get("mode")
    if mode is not None and str(mode).lower() not in PANEL_MODES:
        errors.append(f"panel.mode: {mode!r} is not one of {sorted(PANEL_MODES)}")

    touch = _section(board, "touch").get("compatible")
    if touch is not None:
        text = str(touch)
        if "," not in text or any(ch.isspace() for ch in text):
            errors.append(f"touch.compatible: {touch!r} is not a 'vendor,model' string")

    load_base = _section(board, "bootimg").get("load_base")
    if load_base is not None and load_base != TODO_MARK and not HEX_RE.match(str(load_base)):
        errors.append(f"bootimg.load_base: {load_base!r} is neither hex nor {TODO_MARK}")

    return errors


def soft_findings(board: dict) -> list[str]:
    """不阻塞输入生成、但会让 ADT 成品不成立的缺项（只 warn）。"""
    findings: list[str] = []

    # ADT 需要的板级窗口没测出来时，只能生成"输入"，不能生成"成品"。
    adt = _section(_section(board, "payload"), "adt")
    if adt.get("owned_memory_size") == TODO_MARK:
        findings.append(f"adt.owned_memory_size is still {TODO_MARK} (input can be generated, ADT cannot)")

    if _section(board, "bootimg").get("load_base") == TODO_MARK:
        findings.append(f"bootimg.load_base is still {TODO_MARK} (kernel_window.load_base emitted as null)")

    return findings


def kernel_window(board: dict) -> dict:
    """内核加载窗口。/proc/iomem 的 "Kernel code" 段起点即 load_base，实测值记在 board.toml。"""
    load_base = _section(board, "bootimg").get("load_base")
    measured = isinstance(load_base, str) and bool(HEX_RE.match(load_base))
    return {
        "load_base": load_base if measured else None,
        "measured": measured,
        "source": '/proc/iomem "Kernel code" (recorded in board.toml [bootimg].load_base)',
    }


def cpu_entries() -> list[dict]:
    return [
        {"index": index, "role": "boot" if index == BOOT_CPU_INDEX else "secondary"}
        for index in range(CPU_COUNT)
    ]


def build_payload(board: dict, platform: dict = PLATFORM) -> dict:
    board_cfg = _section(board, "board")
    adt_cfg = _section(_section(board, "payload"), "adt")
    platform_cfg = _section(board, "platform")
    panel_cfg = _section(board, "panel")
    return {
        "schema": 2,
        "device": board_cfg.get("name"),
        "soc": board_cfg.get("soc"),
        "board": board_cfg.get("kit"),
        "gic": {
            "distributor": platform["gic_dist"],
            "redistributor": platform["gic_redist"],
        },
        "timebase_hz": platform["timebase_hz"],
        "storage": {"ufs_controller": platform["ufs_ctrl"]},
        "qup": {"spi": platform["qup_spi"]},
        "platform_id": {
            "msm_id": platform_cfg.get("msm_id"),
            "board_id": platform_cfg.get("board_id"),
            "compatible": platform_cfg.get("compatible"),
        },
        "panel": {
            "model": panel_cfg.get("model"),
            "mode": panel_cfg.get("mode"),
            "resolution": panel_cfg.get("resolution"),
            "panel_id": panel_cfg.get("panel_id"),
            "pcb": panel_cfg.get("pcb"),
        },
        "touch": {"compatible": _section(board, "touch").get("compatible")},
        "cpus": cpu_entries(),
        "kernel_window": kernel_window(board),
        "owned_memory_size": adt_cfg.get("owned_memory_size"),
        "cpu_regs": adt_cfg.get("cpu_regs"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="generate opd2511 ADT input")
    parser.add_argument("-o", "--output", default="adt-input.json")
    parser.add_argument("--board", default=str(BOARD_TOML), help="path to board.toml")
    parser.add_argument("--check", action="store_true", help="validate only")
    args = parser.parse_args(argv)

    board_path = Path(args.board)
    try:
        board = load_board(board_path)
    except FileNotFoundError:
        print(f"error: no board description at {board_path}", file=sys.stderr)
        return 1

    for finding in soft_findings(board):
        print(f"warn: {finding}", file=sys.stderr)

    problems = validate(board)
    if problems:
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
        print(f"error: refusing to emit input from {board_path}", file=sys.stderr)
        return 1

    if args.check:
        print("check ok")
        return 0

    payload = build_payload(board)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
