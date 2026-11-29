#!/usr/bin/env python3
"""Repack a verified MTF2 bundle with a newly built hook module.

The source package is treated as immutable. Only a6400-mtf2-hook.so and the
scripts/manifest pins that reference it are changed; the compiled UI remains
byte-identical even though unrelated UI sources may be dirty in the worktree.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import tarfile


RECIPE = b"firstlayer-global-ctor-cache-v3"
BUNDLE_NAME = "a6400-film-boot-v15.tar"
HOOK_NAME = "a6400-mtf2-hook.so"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def replace_strings(value, replacements: dict[str, str]):
    if isinstance(value, dict):
        return {key: replace_strings(item, replacements) for key, item in value.items()}
    if isinstance(value, list):
        return [replace_strings(item, replacements) for item in value]
    if isinstance(value, str):
        return replacements.get(value, value)
    return value


def rebuild_tar(source: Path, replacements: dict[str, bytes], allowed: set[str]):
    members: list[tuple[tarfile.TarInfo, bytes | None]] = []
    contents: dict[str, bytes] = {}
    seen: set[str] = set()
    with tarfile.open(source, "r:*") as archive:
        archive_format = archive.format
        for info in archive.getmembers():
            data = archive.extractfile(info).read() if info.isfile() else None
            if info.name in replacements:
                require(data is not None, f"missing tar member data: {info.name}")
                data = replacements[info.name]
                info.size = len(data)
                seen.add(info.name)
            if data is not None:
                contents[info.name] = data
            members.append((info, data))
    require(seen == allowed, f"tar replacement mismatch: seen={sorted(seen)}")

    raw = io.BytesIO()
    with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w", format=archive_format) as archive:
            for info, data in members:
                archive.addfile(info, io.BytesIO(data) if data is not None else None)
    return raw.getvalue(), contents


def artifact_rows(text: str, name: str):
    blocks = 0
    rows: list[tuple[str, str, str, str]] = []
    in_block = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line == "done <<'FILM_ARTIFACTS'":
            require(not in_block, f"{name}: nested FILM_ARTIFACTS block")
            blocks += 1
            in_block = True
            continue
        if not in_block:
            continue
        if line == "FILM_ARTIFACTS":
            in_block = False
            continue
        fields = line.split()
        require(len(fields) == 4, f"{name}: malformed artifact row: {line}")
        rows.append((fields[0], fields[1], fields[2], fields[3]))
    require(not in_block, f"{name}: unterminated FILM_ARTIFACTS block")
    return blocks, rows


def verify_artifact_rows(contents: dict[str, bytes]) -> None:
    for script_name, expected_blocks in (("prepare.sh", 2), ("runtime-start.sh", 1)):
        blocks, rows = artifact_rows(contents[script_name].decode("utf-8"), script_name)
        require(blocks == expected_blocks, f"{script_name}: unexpected artifact block count")
        for source_name, _dest_name, expected, _mode in rows:
            require(source_name in contents, f"{script_name}: missing artifact {source_name}")
            actual = digest(contents[source_name])
            require(actual == expected, f"{script_name}: stale pin for {source_name}")


def patch_script(data: bytes, name: str, replacements: dict[str, str]) -> bytes:
    text = data.decode("utf-8")
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text.encode()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_package", type=Path)
    parser.add_argument("new_hook", type=Path)
    parser.add_argument("output_package", type=Path)
    parser.add_argument(
        "--recipe",
        default=RECIPE.decode(),
        help="build recipe label recorded in the package manifest and BUILD-RECORD",
    )
    args = parser.parse_args()

    source = args.source_package.resolve()
    new_hook_path = args.new_hook.resolve()
    output = args.output_package.resolve()
    require(source.is_dir(), f"source package missing: {source}")
    require(new_hook_path.is_file(), f"new hook missing: {new_hook_path}")
    require(not output.exists(), f"output already exists: {output}")

    tar_path = source / "persistent" / BUNDLE_NAME
    bootstrap_path = source / "bootstrap-local.sh"
    manifest_path = source / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    old_package_id = manifest["package_id"]
    old_bundle_sha = digest(tar_path.read_bytes())
    with tarfile.open(tar_path, "r:*") as archive:
        old_ui = archive.extractfile("a6400-film-ui-v3-persist.so").read()
        old_hook = archive.extractfile(HOOK_NAME).read()
        prepare = archive.extractfile("prepare.sh").read()
        runtime = archive.extractfile("runtime-start.sh").read()
    old_ui_sha = digest(old_ui)
    old_hook_sha = digest(old_hook)
    old_prepare_sha = digest(prepare)
    old_runtime_sha = digest(runtime)
    new_hook = new_hook_path.read_bytes()
    new_hook_sha = digest(new_hook)
    require(new_hook.startswith(b"\x7fELF"), "new hook is not an ELF")
    require(old_ui_sha in json.dumps(manifest), "source manifest does not pin the UI")
    require(old_hook_sha in json.dumps(manifest), "source manifest does not pin the hook")

    new_package_id = digest(
        b"\0".join(
            (
                old_package_id.encode(),
                old_bundle_sha.encode(),
                old_prepare_sha.encode(),
                old_runtime_sha.encode(),
                old_ui_sha.encode(),
                new_hook_sha.encode(),
                args.recipe.encode(),
            )
        )
    )[:16]
    require(new_package_id != old_package_id, "package id did not change")
    replacements = {old_package_id: new_package_id, old_hook_sha: new_hook_sha}
    runtime_new = patch_script(runtime, "runtime-start.sh", replacements)
    runtime_sha = digest(runtime_new)
    prepare_replacements = {**replacements, old_runtime_sha: runtime_sha}
    prepare_new = patch_script(prepare, "prepare.sh", prepare_replacements)
    prepare_sha = digest(prepare_new)
    new_tar, contents = rebuild_tar(
        tar_path,
        {
            HOOK_NAME: new_hook,
            "prepare.sh": prepare_new,
            "runtime-start.sh": runtime_new,
        },
        {HOOK_NAME, "prepare.sh", "runtime-start.sh"},
    )
    verify_artifact_rows(contents)
    new_bundle_sha = digest(new_tar)

    bootstrap = bootstrap_path.read_text(encoding="utf-8")
    bundle_bytes_anchor = f"BUNDLE_BYTES={tar_path.stat().st_size}"
    bootstrap_replacements = {
        old_package_id: new_package_id,
        old_bundle_sha: new_bundle_sha,
        old_prepare_sha: prepare_sha,
        old_runtime_sha: runtime_sha,
        bundle_bytes_anchor: f"BUNDLE_BYTES={len(new_tar)}",
    }
    for old, new in bootstrap_replacements.items():
        require(old in bootstrap, f"bootstrap missing: {old}")
        bootstrap = bootstrap.replace(old, new)
    new_bootstrap = bootstrap.encode()

    manifest = replace_strings(manifest, replacements)
    manifest["package_id"] = new_package_id
    manifest["build_provenance"] = {
        "builder": "tools/build_mtf2_hook_package.py",
        "baseline_package_dir": source.as_posix(),
        "baseline_package_id": old_package_id,
        "baseline_bundle": tar_path.as_posix(),
        "baseline_bundle_sha256": old_bundle_sha,
        "ui_source_policy": "reuse verified compiled UI byte-for-byte",
        "hook_replacement": True,
        "recipe": args.recipe,
    }
    for row in manifest["artifacts"]:
        member = row["dest"]
        if member == HOOK_NAME:
            row["sha256"] = new_hook_sha
            row["source"] = new_hook_path.as_posix()
        else:
            row["source"] = f"{tar_path.as_posix()}#{member}"
    for row in manifest["files"]:
        if row["path"] == "bootstrap-local.sh":
            row["bytes"] = len(new_bootstrap)
            row["sha256"] = digest(new_bootstrap)
        elif row["path"] == f"persistent/{BUNDLE_NAME}":
            row["bytes"] = len(new_tar)
            row["sha256"] = new_bundle_sha
    for row in manifest["bundle_entries"]:
        if row["path"] in contents:
            row["bytes"] = len(contents[row["path"]])
            row["sha256"] = digest(contents[row["path"]])

    output.mkdir(parents=True)
    persistent_out = output / "persistent"
    persistent_out.mkdir()
    for item in (source / "persistent").iterdir():
        if item.name != BUNDLE_NAME:
            shutil.copy2(item, persistent_out / item.name)
    (persistent_out / BUNDLE_NAME).write_bytes(new_tar)
    (output / "bootstrap-local.sh").write_bytes(new_bootstrap)
    (output / "bootstrap-local.sh").chmod(0o755)
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    record = {
        "schema": 1,
        "created_at": datetime.now(timezone(timedelta(hours=8))).isoformat(
            timespec="seconds"
        ),
        "package_id": new_package_id,
        "deployment_status": "NOT_DEPLOYED",
        "baseline": {
            "package_dir": source.as_posix(),
            "package_id": old_package_id,
            "bundle_bytes": tar_path.stat().st_size,
            "bundle_sha256": old_bundle_sha,
            "prepare_sha256": old_prepare_sha,
            "runtime_sha256": old_runtime_sha,
            "ui_sha256": old_ui_sha,
            "hook_sha256": old_hook_sha,
        },
        "output": {
            "package_dir": output.as_posix(),
            "bundle_bytes": len(new_tar),
            "bundle_sha256": new_bundle_sha,
            "prepare_sha256": prepare_sha,
            "runtime_sha256": runtime_sha,
            "ui_sha256": old_ui_sha,
            "hook_sha256": new_hook_sha,
            "manifest_sha256": digest((output / "manifest.json").read_bytes()),
            "bootstrap_sha256": digest(new_bootstrap),
        },
        "builder": {
            "path": "tools/build_mtf2_hook_package.py",
            "recipe": args.recipe,
            "ui_source_policy": "reuse verified compiled UI byte-for-byte",
        },
        "first_layer_evidence": {
            "focused_scan": "artifacts/logs/a6400-v41-firstlayer-focused-20261126-05.txt",
            "view_vptr_rva": "0x008e1458",
            "view_alt_vptr_rva": "0x008e15bc",
            "controller_offset": "0x14c",
            "category_count": 6,
            "id_got_slot_rva": "0x000949790",
            "id_array_rva": "0x00669970",
        },
        "host_verification": {
            "status": "pending",
            "independent_audit": "pending",
        },
        "limitations": [
            "Static and host checks cannot prove the first-layer hit-test or openSelected call succeeds.",
            "A post-flash cold boot and physical first-layer category test remain required.",
        ],
    }
    (output / "BUILD-RECORD.json").write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    written = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    for row in written["files"]:
        path = output / row["path"]
        require(path.is_file(), f"missing output file: {path}")
        require(digest(path.read_bytes()) == row["sha256"], f"output pin mismatch: {path}")
    print(
        f"MTF2_HOOK_PACKAGE_BUILT package={new_package_id} "
        f"tar={len(new_tar)} prepare={prepare_sha} runtime={runtime_sha} "
        f"ui={old_ui_sha} hook={new_hook_sha} out={output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
