#!/usr/bin/env python3
"""Read A6400 service-mode partitions through Sony's Senser file channel.

The service shell is used for small metadata reads and for the existing
``SonySenserCamera.readFile`` path.  Raw partition bytes are written directly
to host files, never staged as a full partition on the camera's small tmpfs.
An incomplete ``.part`` file is retained for inspection and is restarted from
offset zero on the next run; this is not a byte-level resume.

Safety boundary:
  * only read-only /dev/nflasha* partitions are selected;
  * /dev/nflasha23 and the whole-disk /dev/nflasha node are refused;
  * no camera file is created, changed, deleted, mounted, or fsynced;
  * private partitions (/setting, /cert and removable media) are labelled and
    can be skipped with --skip-private.

Run this from the PMCA/Deployer WSL distribution, for example:

  python3 /mnt/d/.../tools/a6400_full_flash_pull.py \
      --out-dir /mnt/d/.../camera-full-flash-... \
      --pmca-dir /opt/pmca-re --deployer-dir /opt/a6400

The camera must already be authenticated in service mode.  The script never
switches modes itself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


EXCLUDED = {"/dev/nflasha23", "/dev/nflasha"}
PARTITION_RE = re.compile(r"nflasha(?:B[01]|[0-9]+)")
SENSITIVE_NAMES = {
    "nflasha2": "/setting",
    "nflasha4": "MPR Flash Backup; may contain DCIM/user-data-like strings",
    "nflasha10": "live /tmp and /etc; persistent injected boot/runtime files",
    "nflasha11": "/log; logs may contain identifiers and user paths",
    "nflasha12": "/cert; credentials and certificates",
    "nflasha17": "Android(data)",
    "nflasha18": "LensData; device-specific calibration",
}
METADATA_COMMANDS = (
    ("proc-partitions", "cat /proc/partitions"),
    ("proc-mounts", "cat /proc/mounts"),
    ("proc-cmdline", "cat /proc/cmdline"),
    ("proc-version", "cat /proc/version"),
    ("proc-uptime", "cat /proc/uptime"),
    ("proc-cpuinfo", "cat /proc/cpuinfo"),
    ("proc-meminfo", "cat /proc/meminfo"),
    ("proc-devices", "cat /proc/devices"),
    ("proc-filesystems", "cat /proc/filesystems"),
    ("proc-iomem", "cat /proc/iomem"),
    ("proc-diskstats", "cat /proc/diskstats"),
    ("dmesg-tail", "dmesg 2>/dev/null | /bin/busybox tail -n 120"),
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def parse_partitions(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) != 4 or not fields[0].isdigit():
            continue
        major, minor, blocks, name = fields
        if PARTITION_RE.fullmatch(name) is None:
            continue
        blocks_i = int(blocks)
        rows.append(
            {
                "name": name,
                "path": f"/dev/{name}",
                "major": int(major),
                "minor": int(minor),
                "blocks": blocks_i,
                "expected_bytes": blocks_i * 1024,
            }
        )
    return rows


def parse_mounts(text: str) -> dict[str, list[str]]:
    mounts: dict[str, list[str]] = {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < 2 or not fields[0].startswith("/dev/"):
            continue
        name = fields[0].rsplit("/", 1)[-1]
        mounts.setdefault(name, []).append(fields[1])
    return mounts


def privacy_reason(name: str, mounts: dict[str, list[str]]) -> str:
    if name in SENSITIVE_NAMES:
        return SENSITIVE_NAMES[name]
    points = mounts.get(name, [])
    for point in points:
        if point == "/setting" or point.startswith("/setting/"):
            return "/setting"
        if point == "/cert" or point.startswith("/cert/"):
            return "/cert"
        if point.startswith("/media/"):
            return "removable media"
    return ""


def write_text_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", errors="replace")
    os.replace(tmp, path)


def write_json_atomic(path: Path, value: dict) -> None:
    write_text_atomic(path, json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def append_log(path: Path, message: str) -> None:
    with path.open("a", encoding="utf-8", errors="replace") as stream:
        stream.write(f"{utc_now()} {message}\n")
        stream.flush()


def run_command(deployer, cam, command: str, label: str, timeout: float = 20.0) -> str:
    output, rc = deployer.run_cmd(
        cam,
        command,
        timeout=timeout,
        retry_on_none=True,
        safe_serial=True,
    )
    if rc != 0:
        raise RuntimeError(f"{label} failed rc={rc}: {output[-500:]}")
    return output


def camera_sha256(deployer, cam, path: str, hash_algo: str, label: str) -> str:
    if hash_algo == "sha256":
        command = f"/bin/busybox sha256sum {path}"
    elif hash_algo == "openssl_sha256":
        command = f"/usr/bin/openssl dgst -sha256 {path} 2>/dev/null"
    else:
        raise RuntimeError(f"camera SHA-256 unavailable (detected {hash_algo})")
    out = run_command(deployer, cam, command, label, timeout=1800.0)
    match = re.search(r"\b[0-9a-fA-F]{64}\b", out)
    if not match:
        raise RuntimeError(f"{label}: camera SHA-256 not observed: {out[-300:]}")
    return match.group(0).lower()


def read_partition_size(deployer, cam, row: dict) -> int:
    """Cross-check /proc/partitions against the block device's sysfs size."""
    name = row["name"]
    out = run_command(
        deployer,
        cam,
        f"cat /sys/class/block/{name}/size",
        f"BLOCK_SIZE_{name}",
        timeout=15.0,
    )
    values = re.findall(r"(?<![0-9])([0-9]+)(?![0-9])", out)
    if not values:
        raise RuntimeError(f"{name}: sysfs block size not observed")
    # The service-shell wrapper echoes the command and appends an RC marker;
    # the block size is the largest numeric token in the response.
    sectors = max(int(value) for value in values)
    sysfs_bytes = sectors * 512
    if sysfs_bytes <= 0:
        raise RuntimeError(f"{name}: sysfs block size is zero")
    if sysfs_bytes != row["expected_bytes"]:
        raise RuntimeError(
            f"{name}: /proc/partitions implies {row['expected_bytes']} bytes, "
            f"sysfs implies {sysfs_bytes} bytes"
        )
    row["sysfs_sectors"] = sectors
    row["sysfs_bytes"] = sysfs_bytes
    return sysfs_bytes


def pull_partition(cam, row: dict, output_dir: Path, log_path: Path) -> dict:
    name = row["name"]
    expected = row["expected_bytes"]
    final = output_dir / f"{name}.raw"
    partial = output_dir / f"{name}.raw.part"
    sidecar = output_dir / f"{name}.raw.json"

    if final.exists():
        actual = final.stat().st_size
        if actual == expected:
            digest = sha256_file(final)
            old_sidecar = (
                json.loads(sidecar.read_text(encoding="utf-8"))
                if sidecar.exists()
                else {}
            )
            if old_sidecar.get("sha256", "").lower() != digest:
                raise RuntimeError(
                    f"existing {final} has no matching sidecar SHA-256; refusing to reuse"
                )
            append_log(log_path, f"reuse {name}: {actual} bytes sha256={digest}")
            return {
                **row,
                "local_path": str(final),
                "actual_bytes": actual,
                "sha256": digest,
                "status": "reused",
            }
        raise RuntimeError(
            f"existing {final} has {actual} bytes, expected {expected}; refusing to overwrite"
        )

    append_log(log_path, f"begin {name}: {expected} bytes")
    partial.parent.mkdir(parents=True, exist_ok=True)
    # A .part is an owned unfinished output. Truncating it is safer than
    # appending bytes from a new, unrelated camera state.
    with partial.open("wb") as stream:
        cam.readFile(row["path"], stream)
        stream.flush()
        os.fsync(stream.fileno())

    actual = partial.stat().st_size
    if actual != expected:
        raise RuntimeError(
            f"{name} size mismatch: got {actual}, expected {expected}; "
            f"preserved {partial}"
        )
    digest = sha256_file(partial)
    os.replace(partial, final)
    result = {
        **row,
        "local_path": str(final),
        "actual_bytes": actual,
        "sha256": digest,
        "status": "complete",
    }
    write_json_atomic(sidecar, result)
    append_log(log_path, f"complete {name}: {actual} bytes sha256={digest}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--pmca-dir", default="/opt/pmca-re")
    parser.add_argument("--deployer-dir", default="/opt/a6400")
    parser.add_argument(
        "--skip-private",
        action="store_true",
        help="omit partitions mounted at /setting, /cert, or /media",
    )
    parser.add_argument(
        "--partition",
        action="append",
        default=[],
        help="only pull this /dev name (repeatable); name or /dev/name accepted",
    )
    parser.add_argument(
        "--keep-partial",
        action="store_true",
        help="accepted for compatibility; incomplete .part files are preserved and restarted",
    )
    args = parser.parse_args()

    sys.path.insert(0, args.deployer_dir)
    sys.path.insert(0, args.pmca_dir)
    import pmca_deploy_v3_clite as deployer  # noqa: E402
    from pmca.commands.usb import senserShellCommand  # noqa: E402

    output_dir = Path(args.out_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    log_path = output_dir / "pull.log"
    append_log(log_path, "A6400_FULL_FLASH_PULL_BEGIN")

    requested = {
        item if item.startswith("/dev/") else f"/dev/{item}"
        for item in args.partition
    }
    result: dict = {
        "generated_utc": utc_now(),
        "host": str(output_dir),
        "method": "SonySenserCamera.readFile",
        "excluded": sorted(EXCLUDED),
        "partitions": [],
        "metadata": {},
        "errors": [],
    }
    connected = {"claimed": False}

    def collect(cam) -> None:
        connected["claimed"] = True
        cam.setTerminalEnable(True)
        time.sleep(0.6)
        try:
            cam.dev.readTerminal()
        except Exception:
            pass
        captured_metadata: dict[str, str] = {}
        try:
            hash_algo = deployer.detect_camera_hash_algo(cam)
            result["camera_hash_algo"] = hash_algo
            if hash_algo not in ("sha256", "openssl_sha256"):
                raise RuntimeError(f"camera SHA-256 unavailable: {hash_algo}")
            for label, command in METADATA_COMMANDS:
                try:
                    text = run_command(deployer, cam, command, label)
                    captured_metadata[label] = text
                    write_text_atomic(output_dir / f"{label}.txt", text)
                    encoded = text.encode("utf-8", errors="replace")
                    result["metadata"][label] = {
                        "text_file": str(output_dir / f"{label}.txt"),
                        "bytes": len(encoded),
                        "sha256": hashlib.sha256(encoded).hexdigest(),
                    }
                except Exception as exc:
                    result.setdefault("warnings", []).append(f"{label}: {exc}")
                    append_log(log_path, f"metadata_error {label}: {exc}")

            partition_text = captured_metadata.get("proc-partitions", "")
            rows = parse_partitions(partition_text)
            mounts = parse_mounts(captured_metadata.get("proc-mounts", ""))
            if not rows:
                raise RuntimeError("no allowed nflasha partitions found in /proc/partitions")

            inventory = []
            for row in rows:
                if row["path"] in EXCLUDED:
                    row["status"] = "excluded"
                elif requested and row["path"] not in requested:
                    row["status"] = "not-requested"
                elif privacy_reason(row["name"], mounts):
                    row["private"] = True
                    row["privacy_reason"] = privacy_reason(row["name"], mounts)
                    row["status"] = (
                        "private-skipped" if args.skip_private else "selected"
                    )
                else:
                    row["private"] = False
                    row["status"] = "selected"
                inventory.append(row)
            result["inventory"] = inventory

            selected = []
            for row in inventory:
                if row["status"] == "excluded":
                    append_log(log_path, f"skip excluded {row['path']}")
                    continue
                if row["status"] == "not-requested":
                    continue
                if row["status"] == "private-skipped":
                    append_log(log_path, f"skip private {row['path']}")
                    continue
                selected.append(row)

            if requested:
                found = {row["path"] for row in selected}
                missing = sorted(requested - found)
                if missing:
                    raise RuntimeError(f"requested partitions not available: {missing}")
            if not selected:
                raise RuntimeError("no partitions selected")

            append_log(log_path, f"selected {len(selected)} partitions")
            for index, row in enumerate(selected, 1):
                try:
                    read_partition_size(deployer, cam, row)
                    item = pull_partition(cam, row, output_dir, log_path)
                    item["camera_sha256"] = camera_sha256(
                        deployer,
                        cam,
                        row["path"],
                        hash_algo,
                        f"CAMERA_SHA_{row['name']}",
                    )
                    if item["camera_sha256"] != item["sha256"]:
                        raise RuntimeError(
                            f"{row['path']} camera/host SHA-256 mismatch: "
                            f"camera={item['camera_sha256']} host={item['sha256']}"
                        )
                    write_json_atomic(output_dir / f"{row['name']}.raw.json", item)
                except Exception as exc:
                    result["errors"].append(f"{row['path']}: {exc}")
                    append_log(log_path, f"error {row['path']}: {exc}")
                    item = {**row, "status": "error", "error": str(exc)}
                row.clear()
                row.update(item)
                result["partitions"].append(item)
                write_json_atomic(output_dir / "manifest.partial.json", result)
                print(
                    f"PARTITION {index}/{len(selected)} {row['path']} "
                    f"{row['expected_bytes']} bytes status={item['status']}",
                    flush=True,
                )
        finally:
            try:
                cam.setTerminalEnable(False)
            except Exception:
                pass

    try:
        senserShellCommand(driverName="libusb", complete=collect)
        if not connected["claimed"]:
            raise RuntimeError("camera shell callback was never entered")
        if not result["partitions"]:
            raise RuntimeError("camera shell produced no partition results")
    except Exception as exc:
        result["errors"].append(f"senserShellCommand: {type(exc).__name__}: {exc}")
        append_log(log_path, f"usb_error {type(exc).__name__}: {exc}")
        write_json_atomic(output_dir / "manifest.partial.json", result)
        print(
            "A6400_FULL_FLASH_PULL_FAIL "
            "camera_not_reachable_or_service_mode_not_active "
            f"({type(exc).__name__}: {exc})",
            file=sys.stderr,
        )
        return 1
    finally:
        result["generated_utc"] = utc_now()
        result["complete"] = not result["errors"] and all(
            row.get("status") in {"complete", "reused"} for row in result["partitions"]
        )
        result["log_file"] = str(log_path)
        write_json_atomic(output_dir / "manifest.json", result)
        append_log(log_path, f"A6400_FULL_FLASH_PULL_END complete={result['complete']}")

    print(f"A6400_FULL_FLASH_PULL_OK out={output_dir} complete={result['complete']}")
    return 0 if result["complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
