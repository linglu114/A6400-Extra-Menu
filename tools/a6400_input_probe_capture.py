#!/usr/bin/env python3
"""Keep one A6400 service session open and stream input-probe evidence to host.

The monitor runs on the camera, but this script copies its append-only log to
the host after every sample. If the camera resets or USB disappears, evidence
collected before the reset remains on the host.
"""

import argparse
from datetime import datetime
import hashlib
from pathlib import Path
import re
import sys
import time


REMOTE_MONITOR = "/tmp/a6400-mtf2-input-monitor-r10.elf"
REMOTE_LAUNCHER = "/tmp/a6400-mtf2-input-launch-r10.sh"
REMOTE_RUN_LOG = "/tmp_bt/a6400-mtf2-input-monitor-r10.run.log"
REMOTE_WATCH_LOG = "/tmp_bt/a6400-mtf2-watch.log"
REMOTE_LOCK = "/tmp_bt/a6400-mtf2-input-monitor.r10.lock.d"
EXPECTED_MONITOR_SHA256 = (
    "4ca4f5d5c807d2e4e881a5a3edc535011eb0ef1ee1896f94f97ad2cf68f5d5bb"
)


def parse_log_baseline(output, rc):
    if rc != 0:
        return None
    matches = re.findall(r"(?m)^\s*(\d+)\s*$", output)
    if not matches:
        return None
    value = int(matches[-1])
    return value if value >= 0 else None


def launcher_script():
    return (
        "#!/bin/sh\n"
        "set -u\n"
        f"if ! /bin/busybox chmod 755 {REMOTE_MONITOR}; then\n"
        "  echo MONITOR_CHMOD_FAIL\n"
        "  false\n"
        f"elif ! /bin/busybox mkdir {REMOTE_LOCK} 2>/dev/null; then\n"
        "  echo MONITOR_LOCK_PRESENT\n"
        "  false\n"
        "else\n"
        f"  ( {REMOTE_MONITOR} </dev/null >{REMOTE_RUN_LOG} 2>&1; "
        f"rc=$?; /bin/busybox rmdir {REMOTE_LOCK}; exit $rc ) &\n"
        "  echo PID=$!\n"
        "fi\n"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pmca-dir", default="/opt/pmca-re")
    parser.add_argument("--deployer-dir", default="/opt/a6400")
    parser.add_argument("--monitor", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--interval", type=float, default=1.0)
    args = parser.parse_args()

    if not 5 <= args.seconds <= 1800:
        parser.error("--seconds must be between 5 and 1800")
    if not 0.25 <= args.interval <= 10.0:
        parser.error("--interval must be between 0.25 and 10")

    sys.path.insert(0, args.deployer_dir)
    sys.path.insert(0, args.pmca_dir)
    import pmca_deploy_v3_clite as deployer
    from pmca.commands.usb import senserShellCommand

    monitor_path = Path(args.monitor)
    if not monitor_path.is_file():
        parser.error(f"monitor ELF is missing: {monitor_path}")
    monitor_bytes = monitor_path.read_bytes()
    launcher_bytes = launcher_script().encode("ascii")
    monitor_sha256 = hashlib.sha256(monitor_bytes).hexdigest()
    if monitor_sha256 != EXPECTED_MONITOR_SHA256:
        parser.error(
            "monitor SHA-256 mismatch: "
            f"got {monitor_sha256}, expected {EXPECTED_MONITOR_SHA256}"
        )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    capture_armed = False

    def append(text):
        with out.open("a", encoding="utf-8", errors="replace") as stream:
            stream.write(text)
            if not text.endswith("\n"):
                stream.write("\n")
            stream.flush()

    def command(cam, label, shell_command, timeout=15.0):
        output, rc = deployer.run_cmd(
            cam,
            shell_command,
            timeout=timeout,
            retry_on_none=False,
            safe_serial=True,
        )
        stamp = datetime.now().isoformat(timespec="seconds")
        append(
            f"=== {label} rc={rc} host={stamp} ===\n"
            f"{output.strip()}\n"
        )
        return output, rc

    def collect(cam):
        nonlocal capture_armed
        cam.setTerminalEnable(True)
        time.sleep(0.6)
        try:
            cam.dev.readTerminal()
        except Exception:
            pass

        append(
            "A6400_INPUT_CAPTURE_BEGIN "
            f"{datetime.now().isoformat(timespec='seconds')}\n"
        )
        baseline_output, baseline_rc = command(
            cam,
            "LOG_BASELINE",
            f"if [ -f {REMOTE_WATCH_LOG} ]; then "
            f"/bin/busybox wc -l < {REMOTE_WATCH_LOG}; "
            "else echo 0; fi",
            timeout=10.0,
        )
        baseline = parse_log_baseline(baseline_output, baseline_rc)
        if baseline is None:
            append("A6400_INPUT_CAPTURE_ARM_FAIL invalid_log_baseline\n")
            return
        cam.writeFile(REMOTE_MONITOR, monitor_bytes)
        cam.writeFile(REMOTE_LAUNCHER, launcher_bytes)
        try:
            hash_algo = deployer.detect_camera_hash_algo(cam)
            deployer.verify_camera_file(
                cam,
                REMOTE_MONITOR,
                monitor_bytes,
                "VERIFY_INPUT_MONITOR",
                hash_algo,
            )
            deployer.verify_camera_file(
                cam,
                REMOTE_LAUNCHER,
                launcher_bytes,
                "VERIFY_INPUT_LAUNCHER",
                hash_algo,
            )
        except Exception as exc:
            append(
                "A6400_INPUT_CAPTURE_ARM_FAIL "
                f"remote_monitor_verify={type(exc).__name__}: {exc}\n"
            )
            return
        start_output, start_rc = command(
            cam,
            "MONITOR_START",
            f"/bin/busybox chmod 755 {REMOTE_LAUNCHER} && "
            f"{REMOTE_LAUNCHER}",
            timeout=20.0,
        )
        if start_rc != 0:
            append(
                "A6400_INPUT_CAPTURE_ARM_FAIL "
                f"monitor_start_rc={start_rc}\n"
            )
            return
        ready = False
        ready_deadline = time.monotonic() + 20.0
        while time.monotonic() < ready_deadline:
            output, _ = command(
                cam,
                "MONITOR_READY",
                f"/bin/busybox tail -n +{baseline + 1} "
                f"{REMOTE_WATCH_LOG} 2>&1",
                timeout=10.0,
            )
            if (
                "MTF2_INPUT_STATE" in output
                and "inputdiag=1" in output
                and "iinstall=0" in output
            ):
                ready = True
                break
            time.sleep(min(args.interval, 1.0))
        if not ready:
            append("A6400_INPUT_CAPTURE_ARM_FAIL no inputdiag=1 iinstall=0\n")
            print("A6400_INPUT_CAPTURE_ARM_FAIL", file=sys.stderr)
            return
        capture_armed = True
        print(
            f"A6400_INPUT_CAPTURE_ARMED out={out} "
            f"seconds={args.seconds} interval={args.interval} "
            f"monitor_sha256={monitor_sha256} baseline={baseline}",
            flush=True,
        )
        append(
            f"A6400_INPUT_CAPTURE_ARMED seconds={args.seconds} "
            f"interval={args.interval} monitor_sha256={monitor_sha256} "
            f"baseline={baseline}\n"
        )

        deadline = time.monotonic() + args.seconds
        sample = 0
        while time.monotonic() < deadline:
            command(
                cam,
                f"INPUT_STATE_{sample:04d}",
                f"/bin/busybox tail -n 160 {REMOTE_WATCH_LOG} 2>&1",
                timeout=15.0,
            )
            command(
                cam,
                f"INPUT_RUN_LOG_{sample:04d}",
                f"/bin/busybox tail -n 40 {REMOTE_RUN_LOG} 2>&1",
                timeout=15.0,
            )
            print(f"A6400_INPUT_CAPTURE_SAMPLE {sample}", flush=True)
            sample += 1
            time.sleep(args.interval)

    try:
        senserShellCommand(driverName="libusb", complete=collect)
    except Exception as exc:
        append(
            "A6400_INPUT_CAPTURE_USB_FAIL "
            f"error={type(exc).__name__}: {exc}\n"
        )
        print(f"A6400_INPUT_CAPTURE_USB_FAIL {exc}", file=sys.stderr)
        return 1
    finally:
        append(
            "A6400_INPUT_CAPTURE_END "
            f"{datetime.now().isoformat(timespec='seconds')}\n"
        )

    if not capture_armed:
        print("A6400_INPUT_CAPTURE_ARM_FAIL", file=sys.stderr)
        return 1
    print(f"A6400_INPUT_CAPTURE_OK saved={out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
