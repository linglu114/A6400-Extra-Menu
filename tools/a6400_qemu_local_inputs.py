"""Prepare sony-a6400 QEMU boot inputs from this project's raw camera capture.

The capture contains the individual read-only nflasha partitions, but it does not
contain the 64 KiB SDM user-area prefix.  This adapter reconstructs only that
declared partition table from the matching stock partinf.conf, lays the captured
partitions into the upstream QEMU backing layout, and verifies every source hash
from manifest.json before writing an output.

The generated eMMC image is emulator input, not a whole-disk camera dump.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tarfile

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESEARCH_ROOT = PROJECT_ROOT / "_research" / "sony-a6400-research"
if not RESEARCH_ROOT.is_dir():
    raise SystemExit(f"research checkout is missing: {RESEARCH_ROOT}")
sys.path.insert(0, str(RESEARCH_ROOT))

from tools.research.qemu_boot_inputs import (  # noqa: E402
    EMMC_BOOT_PARTITION_BYTES,
    EMMC_USER_AREA_OFFSET,
    OUTPUTS,
    _fat_members,
    _write_json,
    boot_contract,
    verify,
)
from tools.research.qemu_packaged_inputs import (  # noqa: E402
    encode_sdm_header,
    parse_partinf,
    submicro_frames_from_wbi,
)
from tools.research.inventory import digest  # noqa: E402


def _sha256(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(16 * 1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def _captured_capacity(proc_partitions: Path) -> int:
    text = proc_partitions.read_text(encoding="utf-8", errors="replace")
    values = re.findall(r"^\s*\d+\s+0\s+(\d+)\s+nflasha\s*$", text, re.MULTILINE)
    if len(values) != 1:
        raise ValueError("captured /proc/partitions must declare exactly one nflasha device")
    capacity = int(values[0]) * 1024
    if not 0 < capacity <= 4 * 1024**3:
        raise ValueError("captured eMMC capacity is outside the supported bound")
    return capacity


def _manifest_entries(path: Path) -> tuple[dict, dict[str, dict], dict[str, dict]]:
    manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    complete = {
        row["name"]: row
        for row in manifest.get("partitions", [])
        if row.get("status") == "complete"
    }
    inventory = {row["name"]: row for row in manifest.get("inventory", [])}
    if not complete:
        raise ValueError("capture manifest contains no complete partitions")
    return manifest, complete, inventory


def _verify_source(dump: Path, row: dict) -> Path:
    name = row["name"]
    path = dump / f"{name}.raw"
    if not path.is_file():
        raise ValueError(f"captured partition is absent: {path}")
    size = path.stat().st_size
    expected_size = row.get("expected_bytes")
    if size != expected_size or row.get("actual_bytes") != expected_size:
        raise ValueError(f"captured partition size disagrees with manifest: {name}")
    expected = row.get("sha256")
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError(f"capture manifest has no valid SHA-256 for {name}")
    if row.get("camera_sha256") != expected:
        raise ValueError(f"camera and host hashes disagree for {name}")
    actual = _sha256(path)
    if actual != expected:
        raise ValueError(f"captured partition SHA-256 mismatch: {name}")
    return path


def _write_partition(disk, source: Path, offset: int, expected: int, name: str) -> dict:
    copied = hashlib.sha256()
    total = 0
    disk.seek(offset)
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(16 * 1024 * 1024), b""):
            if total + len(chunk) > expected:
                raise ValueError(f"captured partition grew while copying: {name}")
            disk.write(chunk)
            copied.update(chunk)
            total += len(chunk)
    if total != expected:
        raise ValueError(f"captured partition changed size while copying: {name}")
    return {"path": str(source), "bytes": total, "sha256": copied.hexdigest()}


def prepare(
    dump: Path,
    manifest_path: Path,
    partinf_path: Path,
    proc_partitions: Path,
    output: Path,
    *,
    target_id: str = "ilce_6400",
    expected_manifest_sha256: str | None = None,
    expected_partinf_sha256: str | None = None,
    allow_unacquired: tuple[str, ...] = ("nflasha23",),
) -> dict:
    dump, manifest_path, partinf_path, proc_partitions, output = (
        path.resolve() for path in (dump, manifest_path, partinf_path, proc_partitions, output)
    )
    artifacts = (PROJECT_ROOT / "artifacts").resolve()
    if output != artifacts and not output.is_relative_to(artifacts):
        raise ValueError("boot output must remain under the project's artifacts directory")
    if output.exists():
        raise FileExistsError(f"boot output already exists: {output}")
    if dump == output or dump.is_relative_to(output) or output.is_relative_to(dump):
        raise ValueError("boot output must not overlap the captured source directory")

    manifest_sha256 = _sha256(manifest_path)
    partinf_sha256 = _sha256(partinf_path)
    if expected_manifest_sha256 and manifest_sha256 != expected_manifest_sha256.lower():
        raise ValueError("capture manifest does not match the pinned SHA-256")
    if expected_partinf_sha256 and partinf_sha256 != expected_partinf_sha256.lower():
        raise ValueError("partinf.conf does not match the pinned SHA-256")

    manifest, complete, inventory = _manifest_entries(manifest_path)
    rows = parse_partinf(partinf_path.read_text(encoding="utf-8-sig", errors="replace"))
    row_by_name = {row["device"]: row for row in rows}
    allowed_missing = set(allow_unacquired)
    for name in allowed_missing:
        excluded = inventory.get(name, {})
        if excluded.get("status") != "excluded":
            raise ValueError(f"allowed-missing partition was not marked excluded: {name}")

    for name, row in complete.items():
        if name in ("nflashaB0", "nflashaB1"):
            continue
        if name not in row_by_name:
            raise ValueError(f"captured partition is absent from partinf.conf: {name}")
        if row["expected_bytes"] != row_by_name[name]["bytes"]:
            raise ValueError(f"captured partition size disagrees with partinf.conf: {name}")
    missing = {
        row["device"]
        for row in rows
        if row["bytes"] and row["device"] not in complete and row["device"] not in allowed_missing
    }
    if missing:
        raise ValueError(f"captured set is missing required partitions: {sorted(missing)}")
    for required_boot in ("nflashaB0", "nflashaB1"):
        if required_boot not in complete:
            raise ValueError(f"captured set is missing boot partition: {required_boot}")
        if complete[required_boot]["expected_bytes"] != EMMC_BOOT_PARTITION_BYTES:
            raise ValueError(f"boot partition size differs from the QEMU contract: {required_boot}")

    capacity = _captured_capacity(proc_partitions)
    disk_size = 1 << (EMMC_USER_AREA_OFFSET + capacity - 1).bit_length()
    header = encode_sdm_header(rows)
    first_start = min(row["start"] for row in rows if row["bytes"])
    if len(header) > first_start:
        raise ValueError("reconstructed SDM table overlaps the first user partition")
    last_partition_end = max(row["start"] + row["bytes"] for row in rows if row["bytes"])
    if last_partition_end > capacity:
        raise ValueError("stock partition table exceeds the captured eMMC capacity")

    output.mkdir(parents=True)
    report = {
        "schema_version": 2,
        "status": "running",
        "target_id": target_id,
        "inputs": [
            {"path": str(manifest_path), "bytes": manifest_path.stat().st_size,
             "sha256": manifest_sha256},
            {"path": str(partinf_path), "bytes": partinf_path.stat().st_size,
             "sha256": partinf_sha256},
            {"path": str(proc_partitions), "bytes": proc_partitions.stat().st_size,
             "sha256": _sha256(proc_partitions)},
        ],
    }
    try:
        selected: dict[str, Path] = {}
        with (output / "emmc.img").open("xb") as disk:
            disk.truncate(disk_size)
            for index in range(2):
                name = f"nflashaB{index}"
                source = _verify_source(dump, complete[name])
                identity = _write_partition(
                    disk, source, index * EMMC_BOOT_PARTITION_BYTES,
                    EMMC_BOOT_PARTITION_BYTES, name,
                )
                report["inputs"].append(identity)
                selected[name] = source
            disk.seek(EMMC_USER_AREA_OFFSET)
            disk.write(header)
            for row in rows:
                name = row["device"]
                if not row["bytes"] or name not in complete:
                    continue
                source = _verify_source(dump, complete[name])
                identity = _write_partition(
                    disk, source, EMMC_USER_AREA_OFFSET + row["start"], row["bytes"], name,
                )
                report["inputs"].append(identity)
                selected[name] = source

        main_data = _fat_members(
            selected["nflasha3"].read_bytes(), ("vmlinux.bin", "initrd.img", "av-cam.bin")
        )
        files = {
            "nflasha3-Image": main_data["vmlinux.bin"],
            "nflasha3-initrd": main_data["initrd.img"],
            "av-cam.bin": main_data["av-cam.bin"],
        }
        files.update(_fat_members(
            selected["nflasha2"].read_bytes(), ("Backup.bin", "kemco.txt")
        ))
        contract = boot_contract(files)
        files["serial-cmdline.txt"] = (contract["cmdline"] + "\n").encode("ascii")
        for name, data in files.items():
            with (output / name).open("xb") as stream:
                stream.write(data)
        with tarfile.open(output / "setting.tar", mode="x", format=tarfile.USTAR_FORMAT) as archive:
            for name in ("Backup.bin", "kemco.txt"):
                entry = tarfile.TarInfo("./" + name)
                entry.size, entry.mode, entry.mtime = len(files[name]), 0o644, 0
                archive.addfile(entry, io.BytesIO(files[name]))

        packaged, powered = submicro_frames_from_wbi(selected["nflasha5"].read_bytes())
        (output / "submicro-frames-packaged.bin").write_bytes(packaged)
        (output / "submicro-frames-powered.bin").write_bytes(powered)

        occupied = sorted(
            (row for row in rows if row["bytes"] and row["device"] in complete),
            key=lambda row: row["start"],
        )
        gaps = []
        cursor = EMMC_USER_AREA_OFFSET
        for row in occupied:
            start = EMMC_USER_AREA_OFFSET + row["start"]
            if start > cursor:
                gaps.append({"start": cursor, "bytes": start - cursor})
            cursor = start + row["bytes"]
        if cursor < disk_size:
            gaps.append({"start": cursor, "bytes": disk_size - cursor})

        outputs = {
            name: {"bytes": (output / name).stat().st_size, "sha256": digest(output / name)}
            for name in OUTPUTS
        }
        extra_outputs = {
            name: {"bytes": (output / name).stat().st_size, "sha256": digest(output / name)}
            for name in ("submicro-frames-packaged.bin", "submicro-frames-powered.bin")
        }
        report.update(
            status="completed",
            source_kind="local camera read-only raw partitions; SDM prefix reconstructed from stock partinf.conf",
            source_notes=[
                "The camera capture did not include nflasha-head-1m.bin.",
                "Only the 512-byte SDM table is reconstructed from matching stock partinf.conf; "
                "the remaining 64 KiB user-area prefix is zero-filled emulator space.",
                "nflasha23 is excluded by the declared read-only acquisition policy.",
            ],
            partitions=[
                {**row, "backing_offset": EMMC_USER_AREA_OFFSET + row["start"]}
                for row in rows
            ],
            boot_contract=contract,
            captured_user_area_bytes=capacity,
            hardware_boot_partition_bytes=EMMC_BOOT_PARTITION_BYTES,
            user_area_offset=EMMC_USER_AREA_OFFSET,
            emulated_disk_bytes=disk_size,
            reconstructed_sdm_header_bytes=len(header),
            reconstructed_sdm_header_sha256=hashlib.sha256(header).hexdigest(),
            unacquired_ranges=gaps,
            unacquired_policy="near-zero-filled emulator backing space; not observed camera content",
            outputs=outputs,
            extra_outputs=extra_outputs,
            tool_sources={
                str(path.relative_to(PROJECT_ROOT)).replace("\\", "/"): digest(path)
                for path in (
                    PROJECT_ROOT / "tools/a6400_qemu_local_inputs.py",
                    RESEARCH_ROOT / "tools/research/qemu_boot_inputs.py",
                    RESEARCH_ROOT / "tools/research/qemu_packaged_inputs.py",
                    RESEARCH_ROOT / "src/a6400/execution/guest_vfat.py",
                    RESEARCH_ROOT / "src/a6400/execution/nflasha_boot_set.py",
                )
            },
            limitations=[
                "The SDM header was reconstructed from stock partinf.conf, not acquired from the camera.",
                "The capture was not atomic across mounted writable filesystems.",
                "QEMU boot and touch evidence do not establish physical camera timing or hardware behavior.",
                "Only the listed source partitions are verified; unrelated camera data is not certified.",
            ],
        )
        _write_json(output / "boot-manifest.json", report)
        verify(output)
        return report
    except Exception as error:
        report.update(status="failed", error=f"{type(error).__name__}: {error}")
        _write_json(output / "boot-manifest.json", report)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dump", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--partinf", type=Path, required=True)
    parser.add_argument("--proc-partitions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-id", default="ilce_6400")
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--partinf-sha256")
    parser.add_argument("--allow-missing", action="append", default=None)
    args = parser.parse_args(argv)
    allowed = tuple(args.allow_missing) if args.allow_missing is not None else ("nflasha23",)
    report = prepare(
        args.dump,
        args.manifest,
        args.partinf,
        args.proc_partitions,
        args.output,
        target_id=args.target_id,
        expected_manifest_sha256=args.manifest_sha256,
        expected_partinf_sha256=args.partinf_sha256,
        allow_unacquired=allowed,
    )
    print(json.dumps({
        "status": report["status"],
        "output": str(args.output.resolve()),
        "emmc_sha256": report["outputs"]["emmc.img"]["sha256"],
        "submicro_frames_powered_sha256": report["extra_outputs"]["submicro-frames-powered.bin"]["sha256"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
