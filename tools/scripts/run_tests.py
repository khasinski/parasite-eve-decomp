#!/usr/bin/env python3
"""Run the unit tests, one process per module, several at a time.

``tools/tests/stale_fixtures.txt`` lists the modules whose host fixtures still
describe a unit as it was before it was merged or retyped. They run too, but
only their *passing* is an error: the list may shrink, never grow, like the
other ratchets. Any other failing module fails the run.

Usage: run_tests.py [--jobs N] [module ...]
"""
from __future__ import annotations

import argparse
import concurrent.futures
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
TESTS = ROOT / "tools/tests"
STALE = TESTS / "stale_fixtures.txt"
TIMEOUT = 300


def stale_modules(text: str) -> set[str]:
    lines = (line.split("#", 1)[0].strip() for line in text.splitlines())
    return {line for line in lines if line}


def verdict(failed: set[str], stale: set[str], ran: set[str]) -> tuple[list[str], list[str]]:
    """(unexpected failures, listed modules that pass or no longer exist)."""
    return sorted(failed - stale), sorted((stale & ran) - failed)


def run(module: str) -> tuple[str, int, str]:
    try:
        result = subprocess.run(
            [sys.executable, "-m", "unittest", f"tools.tests.{module}"],
            cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=TIMEOUT)
        return module, result.returncode, result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        return module, 1, f"timed out after {TIMEOUT} s\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument("modules", nargs="*")
    args = parser.parse_args()

    known = {path.stem for path in TESTS.glob("test_*.py")}
    stale = stale_modules(STALE.read_text()) if STALE.is_file() else set()
    missing = sorted(stale - known)
    modules = args.modules or sorted(known)
    failed, skipped, count = set(), 0, 0
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for module, code, output in pool.map(run, modules):
            count += sum(map(int, re.findall(r"^Ran (\d+) test", output, re.M)))
            skipped += sum(map(int, re.findall(r"skipped=(\d+)", output)))
            if code:
                failed.add(module)
                if module not in stale:
                    print(f"=== {module}\n{output}")
    unexpected, fixed = verdict(failed, stale, set(modules))
    print(f"{len(modules)} modules, {count} tests, {skipped} skipped, "
          f"{len(failed & stale)} known stale fixtures.")
    if unexpected:
        print("FAILED: " + ", ".join(unexpected))
    if fixed or missing:
        print(f"Remove from {STALE.relative_to(ROOT)}: " + ", ".join(fixed + missing))
    return 1 if unexpected or fixed or missing else 0


if __name__ == "__main__":
    sys.exit(main())
