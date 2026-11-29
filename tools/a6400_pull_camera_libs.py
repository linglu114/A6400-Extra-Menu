#!/usr/bin/env python3
"""Pull the exact camera glibc libraries used to build the UI module."""

import argparse
import hashlib
from pathlib import Path
import sys


CAMERA_FILES = (
    "/lib/libc-2.11.2.so",
    "/lib/libdl-2.11.2.so",
    "/lib/ld-linux.so.3",
    "/usr/bin/mpr_monio.elf",
    "/usr/bin/mwf_monio.elf",
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pmca-dir", default="/opt/pmca-re")
    parser.add_argument("--deployer-dir", default="/opt/a6400")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    sys.path.insert(0, args.deployer_dir)
    sys.path.insert(0, args.pmca_dir)
    from pmca.commands.usb import senserShellCommand

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    completed = False

    def collect(cam):
        nonlocal completed
        for remote in CAMERA_FILES:
            data = bytes(cam.readFile(remote))
            if not data:
                raise RuntimeError(f"camera returned no bytes for {remote}")
            local = out / Path(remote).name
            local.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
            print(f"A6400_CAMERA_LIB {remote} bytes={len(data)} sha256={digest}")
        completed = True

    senserShellCommand(driverName="libusb", complete=collect)
    if not completed:
        raise RuntimeError("camera service session did not execute the read callback")
    print(f"A6400_CAMERA_LIBS_OK out={out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
