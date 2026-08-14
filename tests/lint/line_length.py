#!/usr/bin/env python3
"""Line-length lint for PowerShell sources.

ruff enforces the 88-column limit (the default, matching [tool.ruff] in
pyproject.toml) on the Python code, but it does not lint PowerShell. This script
applies the same 88-column limit to every ``.ps1``/``.psm1`` file in the repo.

Run directly or via the tox `lint` env; exits nonzero on any offender.
"""

import sys
from pathlib import Path

LINE_LIMIT = 88

REPO_ROOT = Path(__file__).resolve().parents[2]


def discover_sources() -> list[Path]:
    """Every .ps1/.psm1 file in the repo, sorted for stable output."""
    return sorted(
        p
        for p in REPO_ROOT.rglob("*")
        if p.suffix.lower() in {".ps1", ".psm1"} and p.is_file()
    )


def main() -> int:
    offenders = []
    for path in discover_sources():
        for lineno, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if len(line) > LINE_LIMIT:
                offenders.append((path, lineno, len(line), line))

    if not offenders:
        return 0

    for path, lineno, width, line in offenders:
        print(f"{path.relative_to(REPO_ROOT)}:{lineno}: {width} cols")
        print(f"    {line}")
    print(f"\n{len(offenders)} line(s) exceed {LINE_LIMIT} columns", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
