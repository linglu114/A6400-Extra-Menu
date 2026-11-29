#!/usr/bin/env python3
"""Move known generated project artifacts into artifacts/legacy.

The operation is opt-in (--apply), refuses collisions, and writes a migration
manifest. It never deletes files and never touches source directories, Git
metadata, the handoff document, or the research checkout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LEGACY_ROOT = ROOT / "artifacts" / "legacy"


def tree_stats(path: Path) -> tuple[int, int]:
    files = 0
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            files += 1
            total += item.stat().st_size
    return files, total


def digest_small_file(path: Path, limit: int = 64 * 1024 * 1024) -> str:
    if path.stat().st_size > limit:
        return ""
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def planned_moves() -> list[tuple[Path, Path]]:
    moves: list[tuple[Path, Path]] = []
    build_root = LEGACY_ROOT / "builds"
    log_root = LEGACY_ROOT / "logs"
    root_root = LEGACY_ROOT / "root-generated"
    for path in sorted(ROOT.glob("build-*")):
        if path.is_dir():
            moves.append((path, build_root / path.name))
    for path in sorted(ROOT.glob("a6400-*")):
        # Windows globbing is case-insensitive; keep the explicitly listed
        # uppercase recovery archive out of the lowercase log bucket.
        if path.is_file() and path.name not in {"A6400-recovery-markers.zip"}:
            moves.append((path, log_root / path.name))
    for name in (
        "A6400-recovery-markers.zip",
        "fwtool_log.txt",
        "manifest.json",
        "manifest.partial.json",
        "mtf2-cn-patch-report.json",
        "pull.log",
    ):
        path = ROOT / name
        if path.is_file():
            moves.append((path, root_root / name))
    for name in ("analysis-artifacts", "recovery-markers"):
        path = ROOT / name
        if path.is_dir():
            moves.append((path, LEGACY_ROOT / name))
    for path in sorted(ROOT.glob("A6400-*-Win-WSL-Lite")):
        if path.is_dir():
            moves.append((path, LEGACY_ROOT / "releases" / path.name))
    return moves


def move_one(source: Path, destination: Path, *, apply: bool) -> dict:
    if not source.exists():
        return {"source": str(source), "destination": str(destination), "status": "missing"}
    if destination.exists():
        return {
            "source": str(source),
            "destination": str(destination),
            "status": "collision",
        }
    if source.is_dir():
        files, total = tree_stats(source)
        identity = {"files": files, "bytes": total}
    else:
        identity = {"files": 1, "bytes": source.stat().st_size}
        identity["sha256"] = digest_small_file(source)
    row = {
        "source": str(source.relative_to(ROOT)),
        "destination": str(destination.relative_to(ROOT)),
        "status": "planned" if not apply else "moved",
        **identity,
    }
    if apply:
        destination.parent.mkdir(parents=True, exist_ok=True)
        source.rename(destination)
    return row


def write_manifest(rows: list[dict], *, complete: bool,
                   name: str = "migration-manifest.json") -> Path:
    LEGACY_ROOT.mkdir(parents=True, exist_ok=True)
    if complete:
        path = LEGACY_ROOT / name
    else:
        path = LEGACY_ROOT / (name.removesuffix(".json") + ".partial.json")
    path.write_text(
        json.dumps(
            {
                "schema": 1,
                "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "complete": complete,
                "moves": rows,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="perform moves; default is dry-run")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    rows = []
    failed = False
    for source, destination in planned_moves():
        row = move_one(source, destination, apply=args.apply)
        rows.append(row)
        if row["status"] == "collision":
            failed = True
        if args.apply and row["status"] == "moved":
            write_manifest(rows, complete=False, name=(
                "migration-manifest.json" if args.apply else "migration-plan.json"
            ))
    manifest = write_manifest(
        rows,
        complete=not failed and (not args.apply or not any(
            row["status"] == "collision" for row in rows
        )),
        name="migration-manifest.json" if args.apply else "migration-plan.json",
    )
    result = {
        "root": str(ROOT),
        "applied": args.apply,
        "moves": len(rows),
        "collisions": sum(row["status"] == "collision" for row in rows),
        "manifest": str(manifest),
    }
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"root: {ROOT}")
        print(f"mode: {'apply' if args.apply else 'dry-run'}")
        print(f"planned moves: {len(rows)}")
        print(f"collisions: {result['collisions']}")
        print(f"manifest: {manifest}")
        for row in rows:
            print(f"  {row['status']}: {row['source']} -> {row['destination']}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
