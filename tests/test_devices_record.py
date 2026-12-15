# SPDX-License-Identifier: BSD-2-Clause-Patent
"""devices.toml 记录校验器——这部分是给主线用的。

上游 `devices.toml` 出现过 `record_state = "invalid"` 的记录，原因是
`components without an area: ['ShengPlatformPower']`：组件名写错 / 没注册。
这类错误不该等到有人点开设备页才发现。

用法（设备仓库里）：

    DEVICES_COMPONENTS=/path/to/UniXNU/components.toml python tests/run_tests.py

给上游的 PR 里，把 `validate_record` 搬进 `UniXNU/tests/` 即可，它不依赖本仓库的板级数据。
"""

from __future__ import annotations

import os
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOARD = ROOT / "board.toml"

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*$")
SOC_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+_-]*$")

STATES = {"available", "invalid", "missing"}
FORMATS = {1, 2}

FIXTURE = {
    "name": "opd2511",
    "repository": "your-account/UniXNU-opd2511",
    "title": "OPPO Pad 5 Pro (OPD2511)",
    "title_zh": "OPPO Pad 5 Pro（OPD2511）",
    "format": 2,
    "soc": "SM8850P",
    "board": "opd2511",
    "os_profile": "ipados-17.7.11-21H461",
    "components": ["ArmDTPlatform", "ArmCpu", "XnuPrelink", "DarwinBoot"],
    "record_state": "missing",
}


def load_components() -> set[str] | None:
    path = os.environ.get("DEVICES_COMPONENTS")
    if not path:
        return None
    with Path(path).open("rb") as fh:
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


def validate_record(record: dict, components: set[str] | None = None) -> list[str]:
    errors: list[str] = []

    for key in ("name", "repository", "title", "format", "soc", "board"):
        if not record.get(key):
            errors.append(f"missing {key}")

    name = record.get("name", "")
    if name and not NAME_RE.match(name):
        errors.append(f"name {name!r} is not a slug")

    repo = record.get("repository", "")
    if repo and not REPO_RE.match(repo):
        errors.append(f"repository {repo!r} is not owner/repo")

    fmt = record.get("format")
    if fmt not in FORMATS:
        errors.append(f"format {fmt!r} not in {sorted(FORMATS)}")

    soc = record.get("soc", "")
    if soc and not SOC_RE.match(soc):
        errors.append(f"soc {soc!r} looks wrong")

    state = record.get("record_state")
    if state is not None and state not in STATES:
        errors.append(f"record_state {state!r} not in {sorted(STATES)}")

    if fmt == 2 and not record.get("os_profile"):
        errors.append("format 2 records need an os_profile")

    listed = record.get("components") or []
    if not isinstance(listed, list):
        errors.append("components must be a list")
        listed = []
    for item in listed:
        if not isinstance(item, str) or not item:
            errors.append(f"bad component entry {item!r}")
    if components is not None:
        unknown = [c for c in listed if c not in components]
        if unknown:
            errors.append(f"components without an area: {sorted(unknown)}")

    return errors


def test_fixture_record_is_valid():
    errors = validate_record(FIXTURE)
    assert not errors, f"fixture should be valid, got {errors}"


def test_validator_rejects_unknown_component():
    bad = dict(FIXTURE, components=[*FIXTURE["components"], "ShengPlatformPower"])
    errors = validate_record(bad, components=set(FIXTURE["components"]))
    assert any("without an area" in e for e in errors), errors


def test_validator_rejects_missing_os_profile_for_format_2():
    bad = {k: v for k, v in FIXTURE.items() if k != "os_profile"}
    assert any("os_profile" in e for e in validate_record(bad))


def test_validator_rejects_bad_slug():
    bad = dict(FIXTURE, name="OPD 2511")
    assert any("slug" in e for e in validate_record(bad))


def test_record_matches_board_toml():
    with BOARD.open("rb") as fh:
        board = tomllib.load(fh)["board"]
    assert FIXTURE["name"] == board["name"], "fixture name drifted from board.toml"
    assert FIXTURE["board"] == board["kit"], "fixture board drifted from board.toml kit"
    assert FIXTURE["soc"] == board["soc"], "fixture soc drifted from board.toml"


def test_repository_field_is_a_reminder_not_a_guess():
    """仓库地址必须由维护者替换；占位符留在提交里会被下游设备页带出去。"""
    owner = FIXTURE["repository"].split("/")[0]
    assert owner != "UniXNU", "device repos must not live under the UniXNU org"
