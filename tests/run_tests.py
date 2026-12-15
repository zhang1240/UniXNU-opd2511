#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""零依赖测试运行器：发现 tests/test_*.py，执行其中 test_* 函数。

    python tests/run_tests.py
    python tests/run_tests.py --verbose
    python tests/run_tests.py tests/test_addresses.py
"""

from __future__ import annotations

import importlib.util
import sys
import traceback
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent


def load_module(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def main(argv: list[str]) -> int:
    verbose = "--verbose" in argv or "-v" in argv
    targets = [Path(a) for a in argv if a.endswith(".py")]

    files = targets if targets else sorted(TESTS_DIR.rglob("test_*.py"))

    if not files:
        print("no tests found")
        return 1

    passed = failed = 0

    for path in files:
        module = load_module(path)
        names = [n for n in dir(module) if n.startswith("test_") and callable(getattr(module, n))]
        for name in sorted(names):
            func = getattr(module, name)
            try:
                func()
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print(f"FAIL {path.name}::{name}: {exc}")
                if verbose:
                    traceback.print_exc()
            else:
                passed += 1
                if verbose:
                    print(f"ok   {path.name}::{name}")

    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
