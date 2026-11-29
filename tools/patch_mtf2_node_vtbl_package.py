#!/usr/bin/env python3
"""Build a minimal v36-based MTF2 node-vtable fix package.

The working v36 package is treated as the immutable baseline. This tool patches
only the compiled layout profile constants, then rebuilds every affected pin.
It never edits source UI code and never deploys to a camera.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import tarfile


OLD_PACKAGE_ID = "40912b5934ec657d"
OLD_BUNDLE_SHA = "a2dc88604fe955b879dfd2916449da18be43ce099c4b25a34568e1ebb65a34a4"
OLD_PREPARE_SHA = "d493b75659b92db6c40e085f3855e280d55b085371a427ef68f717916a0046ee"
OLD_RUNTIME_SHA = "c2151e8be8325afe98911148e3ce82c53a3f8c2dba83c7278fd994c10e3619d8"
OLD_UI_SHA = "a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6"
NEW_UI_SHA = "b2035a07b61177375c319e8e80a9710557618d6f9ce8f96e4b7248839b4be1de"
OLD_HOOK_SHA = "4a4b63da6f9971c683d14026cea86054ae1ef1091c0e7416bda190980498cffb"
NEW_HOOK_SHA = "e460f6b14035ee237dd2d0e99fbe068db26c8fc94a9368463718a5df2935e499"
REBUILD_RECIPE = b"live-root-vtable-ab9400-v3"

PATCHES = {
    "a6400-film-ui-v3-persist.so": ((0x7314,),),
    "a6400-mtf2-hook.so": ((0x1E5C, 0x1EBC),),
}
OLD_NODE_VTBL = bytes.fromhex("e8 93 ab 00")
NEW_NODE_VTBL = bytes.fromhex("00 94 ab 00")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def patch_profile(data: bytes, offsets: tuple[int, ...], name: str) -> bytes:
    patched = bytearray(data)
    for offset in offsets:
        require(
            patched[offset : offset + 4] == OLD_NODE_VTBL,
            f"{name}: unexpected bytes at 0x{offset:x}",
        )
        patched[offset : offset + 4] = NEW_NODE_VTBL
    return bytes(patched)


def rebuild_tar(source: Path, replacements: dict[str, bytes]) -> tuple[bytes, dict[str, bytes]]:
    members: list[tuple[tarfile.TarInfo, bytes | None]] = []
    contents: dict[str, bytes] = {}
    with tarfile.open(source, "r:*") as archive:
        archive_format = archive.format
        for info in archive.getmembers():
            data = archive.extractfile(info).read() if info.isfile() else None
            if info.name in replacements:
                require(data is not None, f"missing tar member data: {info.name}")
                data = replacements[info.name]
                info.size = len(data)
            if data is not None:
                contents[info.name] = data
            members.append((info, data))

    raw = io.BytesIO()
    with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w", format=archive_format) as archive:
            for info, data in members:
                archive.addfile(info, io.BytesIO(data) if data is not None else None)
    return raw.getvalue(), contents


def replace_strings(tree, replacements: dict[str, str]):
    if isinstance(tree, dict):
        return {key: replace_strings(value, replacements) for key, value in tree.items()}
    if isinstance(tree, list):
        return [replace_strings(value, replacements) for value in tree]
    if isinstance(tree, str):
        return replacements.get(tree, tree)
    return tree


def film_artifact_rows(text: str, name: str) -> tuple[int, list[tuple[str, str, str, str]]]:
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
        require(len(fields) == 4, f"{name}: malformed FILM_ARTIFACTS row: {line}")
        rows.append((fields[0], fields[1], fields[2], fields[3]))
    require(not in_block, f"{name}: unterminated FILM_ARTIFACTS block")
    require(blocks > 0, f"{name}: no FILM_ARTIFACTS block")
    return blocks, rows


def verify_artifact_rows(contents: dict[str, bytes]) -> None:
    expected_blocks = {
        "prepare.sh": 2,
        "runtime-start.sh": 1,
    }
    for script_name, block_count in expected_blocks.items():
        text = contents[script_name].decode("utf-8")
        blocks, rows = film_artifact_rows(text, script_name)
        require(blocks == block_count, f"{script_name}: unexpected artifact block count")
        for source_name, _dest_name, expected, _mode in rows:
            require(source_name in contents, f"{script_name}: missing artifact {source_name}")
            actual = digest(contents[source_name])
            require(
                actual == expected,
                f"{script_name}: stale artifact pin for {source_name}: "
                f"expected={expected} actual={actual}",
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_package", type=Path)
    parser.add_argument("output_package", type=Path)
    args = parser.parse_args()

    source = args.source_package.resolve()
    output = args.output_package.resolve()
    require(source.is_dir(), f"source package missing: {source}")
    require(not output.exists(), f"output already exists: {output}")

    source_tar = source / "persistent" / "a6400-film-boot-v15.tar"
    bootstrap_path = source / "bootstrap-local.sh"
    manifest_path = source / "manifest.json"
    source_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    baseline_artifact_sha = {
        row["dest"]: row["sha256"] for row in source_manifest["artifacts"]
    }
    require(source_manifest.get("package_id") == OLD_PACKAGE_ID, "unexpected baseline package")
    require(digest(source_tar.read_bytes()) == OLD_BUNDLE_SHA, "unexpected baseline tar")

    with tarfile.open(source_tar, "r:*") as archive:
        old_ui = archive.extractfile("a6400-film-ui-v3-persist.so").read()
        old_hook = archive.extractfile("a6400-mtf2-hook.so").read()
        prepare = archive.extractfile("prepare.sh").read()
        runtime = archive.extractfile("runtime-start.sh").read()
    require(digest(old_ui) == OLD_UI_SHA, "unexpected baseline UI")
    require(digest(old_hook) == OLD_HOOK_SHA, "unexpected baseline hook")
    require(digest(prepare) == OLD_PREPARE_SHA, "unexpected baseline prepare.sh")
    require(digest(runtime) == OLD_RUNTIME_SHA, "unexpected baseline runtime-start.sh")

    new_ui = patch_profile(old_ui, PATCHES["a6400-film-ui-v3-persist.so"][0], "UI")
    new_hook = patch_profile(old_hook, PATCHES["a6400-mtf2-hook.so"][0], "hook")
    require(digest(new_ui) == NEW_UI_SHA, "patched UI hash mismatch")
    require(digest(new_hook) == NEW_HOOK_SHA, "patched hook hash mismatch")

    new_package_id = digest(
        b"\0".join(
            (
                OLD_PACKAGE_ID.encode(),
                OLD_BUNDLE_SHA.encode(),
                OLD_PREPARE_SHA.encode(),
                OLD_RUNTIME_SHA.encode(),
                NEW_UI_SHA.encode(),
                NEW_HOOK_SHA.encode(),
                REBUILD_RECIPE,
            )
        )
    )[:16]
    require(new_package_id != "13e040f50095e455", "reused failed v39 package id")
    string_replacements = {
        OLD_PACKAGE_ID: new_package_id,
        OLD_UI_SHA: NEW_UI_SHA,
        OLD_HOOK_SHA: NEW_HOOK_SHA,
    }

    def patch_script(data: bytes, name: str, replacements: dict[str, str]) -> bytes:
        text = data.decode("utf-8")
        for old, new in replacements.items():
            text = text.replace(old, new)
        require(OLD_UI_SHA not in text and OLD_HOOK_SHA not in text, f"{name}: stale hash")
        require(OLD_PACKAGE_ID not in text, f"{name}: stale package id")
        return text.encode()

    new_runtime = patch_script(runtime, "runtime-start.sh", string_replacements)
    new_runtime_sha = digest(new_runtime)
    prepare_replacements = {
        **string_replacements,
        OLD_RUNTIME_SHA: new_runtime_sha,
    }
    new_prepare = patch_script(prepare, "prepare.sh", prepare_replacements)
    require(OLD_RUNTIME_SHA not in new_prepare.decode("utf-8"), "prepare.sh: stale runtime hash")
    new_tar, contents = rebuild_tar(
        source_tar,
        {
            "a6400-film-ui-v3-persist.so": new_ui,
            "a6400-mtf2-hook.so": new_hook,
            "prepare.sh": new_prepare,
            "runtime-start.sh": new_runtime,
        },
    )
    verify_artifact_rows(contents)
    new_bundle_sha = digest(new_tar)
    new_prepare_sha = digest(new_prepare)

    bootstrap = bootstrap_path.read_text(encoding="utf-8")
    bootstrap_replacements = {
        OLD_PACKAGE_ID: new_package_id,
        OLD_BUNDLE_SHA: new_bundle_sha,
        OLD_PREPARE_SHA: new_prepare_sha,
        OLD_RUNTIME_SHA: new_runtime_sha,
        "BUNDLE_BYTES=130795": f"BUNDLE_BYTES={len(new_tar)}",
    }
    for old, new in bootstrap_replacements.items():
        require(old in bootstrap, f"bootstrap missing: {old}")
        bootstrap = bootstrap.replace(old, new)
    new_bootstrap = bootstrap.encode()

    manifest = replace_strings(source_manifest, string_replacements)
    manifest["package_id"] = new_package_id
    manifest["build_provenance"] = {
        "builder": "tools/patch_mtf2_node_vtbl_package.py",
        "baseline_package_dir": source.as_posix(),
        "baseline_package_id": OLD_PACKAGE_ID,
        "baseline_bundle": source_tar.as_posix(),
        "baseline_bundle_sha256": OLD_BUNDLE_SHA,
        "ui_source_policy": "reuse v36 compiled UI; do not rebuild frozen UI sources",
        "prepare_runtime_pin_sync": True,
        "patches": [
            {
                "artifact": "a6400-film-ui-v3-persist.so",
                "offset": "0x7314",
                "before": OLD_NODE_VTBL.hex(),
                "after": NEW_NODE_VTBL.hex(),
            },
            {
                "artifact": "a6400-mtf2-hook.so",
                "offsets": ["0x1e5c", "0x1ebc"],
                "before": OLD_NODE_VTBL.hex(),
                "after": NEW_NODE_VTBL.hex(),
            },
        ],
    }
    for row in manifest["artifacts"]:
        member = row["dest"]
        require(member in baseline_artifact_sha, f"missing baseline artifact: {member}")
        row["source"] = f"{source_tar.as_posix()}#{member}"
        row["baseline_sha256"] = baseline_artifact_sha[member]
    for row in manifest["files"]:
        if row["path"] == "bootstrap-local.sh":
            row["bytes"] = len(new_bootstrap)
            row["sha256"] = digest(new_bootstrap)
        elif row["path"] == "persistent/a6400-film-boot-v15.tar":
            row["bytes"] = len(new_tar)
            row["sha256"] = new_bundle_sha
    for row in manifest["bundle_entries"]:
        path = row["path"]
        if path in contents:
            row["bytes"] = len(contents[path])
            row["sha256"] = digest(contents[path])

    output.mkdir(parents=True)
    persistent_out = output / "persistent"
    persistent_out.mkdir()
    for item in source.joinpath("persistent").iterdir():
        if item.name == source_tar.name:
            continue
        shutil.copy2(item, persistent_out / item.name)
    (persistent_out / source_tar.name).write_bytes(new_tar)
    (output / "bootstrap-local.sh").write_bytes(new_bootstrap)
    (output / "bootstrap-local.sh").chmod(0o755)
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    written = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    for row in written["files"]:
        path = output / row["path"]
        require(digest(path.read_bytes()) == row["sha256"], f"output pin mismatch: {path}")
    print(
        f"MTF2_NODE_VTBL_PACKAGE_BUILT package={new_package_id} "
        f"tar={len(new_tar)} prepare={new_prepare_sha} runtime={new_runtime_sha} "
        f"ui={NEW_UI_SHA} hook={NEW_HOOK_SHA} out={output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
