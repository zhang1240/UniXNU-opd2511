# SPDX-License-Identifier: BSD-2-Clause-Patent
"""主线用：把整份 devices.toml 过一遍组件校验。

放在 `UniXNU/tests/` 里跑，就能在 CI 阶段挡住
`components without an area: ['ShengPlatformPower']` 这类记录错误
（上游 devices.toml 里确实出现过 `record_state = "invalid"` 的条目）。

    DEVICES_TOML=devices.toml DEVICES_COMPONENTS=components.toml python tests/run_tests.py tests/upstream/test_devices_toml.py

不带环境变量时，用 tests/fixtures 下的迷你样例自测，保证校验器本身没坏。
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FIXTURES = ROOT / "tests" / "fixtures"

import importlib.util

_spec = importlib.util.spec_from_file_location("record_validator", ROOT / "tests" / "test_devices_record.py")
assert _spec and _spec.loader
_validator = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_validator)

validate_record = _validator.validate_record


def _paths() -> tuple[Path, Path]:
    devices = Path(os.environ.get("DEVICES_TOML", FIXTURES / "devices-mini.toml"))
    components = Path(os.environ.get("DEVICES_COMPONENTS", FIXTURES / "components-mini.toml"))
    return devices, components


def _load_records(path: Path) -> list[dict]:
    with path.open("rb") as fh:
        data = tomllib.load(fh)
    return data.get("device", [])


def _load_component_names(path: Path) -> set[str]:
    with path.open("rb") as fh:
        data = tomllib.load(fh)
    names: set[str] = set()

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in {"name", "id"} and isinstance(value, str):
                    names.add(value)
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return names


def test_every_record_is_structurally_valid():
    devices_path, components_path = _paths()
    if not devices_path.exists():
        return
    components = _load_component_names(components_path) if components_path.exists() else None
    problems: list[str] = []
    for record in _load_records(devices_path):
        for error in validate_record(record, components=components):
            problems.append(f"{record.get('name', '<unnamed>')}: {error}")
    assert not problems, "devices.toml has invalid records:\n  " + "\n  ".join(problems)


def test_no_device_is_stuck_in_invalid_state():
    devices_path, _ = _paths()
    if not devices_path.exists():
        return
    invalid = [r.get("name") for r in _load_records(devices_path) if r.get("record_state") == "invalid"]
    assert not invalid, f"records still marked invalid: {sorted(invalid)}"
