#!/usr/bin/env python3
"""Rewrite references to migrated legacy artifact paths.

Only documentation is changed. Source paths in tests/build scripts must be
updated deliberately because they affect execution.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def replacements() -> list[tuple[re.Pattern[str], str]]:
    result: list[tuple[re.Pattern[str], str]] = []
    build_root = ROOT / "artifacts" / "legacy" / "builds"
    if build_root.is_dir():
        for path in sorted(build_root.iterdir(), key=lambda item: len(item.name), reverse=True):
            if not path.is_dir():
                continue
            name = re.escape(path.name)
            pattern = re.compile(
                rf"(?<!artifacts/legacy/builds/)(?<!artifacts\\legacy\\builds\\){name}"
            )
            result.append((pattern, f"artifacts/legacy/builds/{path.name}"))
    log_root = ROOT / "artifacts" / "legacy" / "logs"
    if log_root.is_dir():
        for path in sorted(log_root.iterdir(), key=lambda item: len(item.name), reverse=True):
            if not path.is_file():
                continue
            name = re.escape(path.name)
            pattern = re.compile(
                rf"(?<!artifacts/legacy/logs/)(?<!artifacts\\legacy\\logs\\){name}"
            )
            result.append((pattern, f"artifacts/legacy/logs/{path.name}"))
    result.extend([
        (
            re.compile(r"(?<!artifacts/legacy/)analysis-artifacts/"),
            "artifacts/legacy/analysis-artifacts/",
        ),
        (
            re.compile(r"(?<!artifacts/legacy/)recovery-markers\b"),
            "artifacts/legacy/recovery-markers",
        ),
    ])
    return result


def rewrite(path: Path, patterns: list[tuple[re.Pattern[str], str]]) -> tuple[str, int]:
    original = path.read_text(encoding="utf-8")
    changed = original
    count = 0
    for pattern, replacement in patterns:
        changed, n = pattern.subn(replacement, changed)
        count += n
    return changed, count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path,
                        default=[ROOT / "HANDOFF-A6400-MTF2.md", ROOT / "docs"])
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    patterns = replacements()
    files: list[Path] = []
    for item in args.paths:
        item = item.resolve()
        if item.is_dir():
            files.extend(sorted(item.rglob("*.md")))
        elif item.is_file():
            files.append(item)
    total = 0
    for path in files:
        changed, count = rewrite(path, patterns)
        if count:
            total += count
            print(f"{'write' if args.apply else 'plan'} {path.relative_to(ROOT)} ({count})")
            if args.apply:
                path.write_text(changed, encoding="utf-8")
    print(f"total replacements: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
