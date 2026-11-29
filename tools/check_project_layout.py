#!/usr/bin/env python3
"""Read-only project layout check.

This tool intentionally does not move or delete files. Legacy build and log
directories are counted and listed separately so cleanup can be planned
without destroying evidence.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ALLOWED_DIRS = {
    ".agents",
    ".git",
    ".github",
    "_research",
    "artifacts",
    "camera",
    "docs",
    "host-tests",
    "licenses",
    "tools",
    "vendor",
    "__pycache__",
}
ALLOWED_FILES = {
    ".gitattributes",
    ".gitignore",
    "ACKNOWLEDGEMENTS.md",
    "AGENTS.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "HANDOFF-A6400-MTF2.md",
    "LICENSE",
    "NOTICE",
    "README.md",
    "THIRD_PARTY.md",
}
LEGACY_FILES = {
    "A6400-recovery-markers.zip",
    "fwtool_log.txt",
    "manifest.json",
    "manifest.partial.json",
    "mtf2-cn-patch-report.json",
    "pull.log",
}


def classify(path: Path) -> str:
    if path.name in LEGACY_FILES:
        return "unexpected"
    if path.name.startswith(("build-", "a6400-")):
        return "unexpected"
    if path.is_dir() and path.name in ALLOWED_DIRS:
        return "source-directory"
    if path.is_file() and path.name in ALLOWED_FILES:
        return "source-file"
    if path.is_file() and (path.name.startswith("test_") or path.name == "synthetic_native_frames.py"):
        return "source-file"
    return "unexpected"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    rows = []
    for path in sorted(root.iterdir(), key=lambda item: item.name.casefold()):
        if path.name in (".", ".."):
            continue
        rows.append({"name": path.name, "kind": "dir" if path.is_dir() else "file",
                     "class": classify(path)})
    unexpected = [row for row in rows if row["class"] == "unexpected"]
    legacy = [row for row in rows if row["class"].startswith("legacy")]
    result = {
        "root": str(root),
        "source_entries": sum(row["class"].startswith("source") for row in rows),
        "legacy_entries": len(legacy),
        "unexpected_entries": unexpected,
        "legacy_sample": legacy[:30],
        "strict": args.strict,
    }
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"root: {root}")
        print(f"source entries: {result['source_entries']}")
        print(f"legacy entries: {result['legacy_entries']}")
        print(f"unexpected entries: {len(unexpected)}")
        for row in unexpected:
            print(f"  {row['kind']}: {row['name']}")
        if legacy:
            print("legacy sample:")
            for row in result["legacy_sample"]:
                print(f"  {row['kind']}: {row['name']} [{row['class']}]")
    return 1 if args.strict and unexpected else 0


if __name__ == "__main__":
    raise SystemExit(main())

