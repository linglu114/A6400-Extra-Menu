#!/usr/bin/env python3
"""Continuously stream read-only A6400 UI state through the service shell."""

import argparse
from pathlib import Path
import sys
import time


REMOTE_SCRIPT = r"""#!/bin/sh
PID=152

echo "LIVE_BEGIN pid=$PID interval=@@INTERVAL@@ samples=@@SAMPLES@@"
i=0
while [ "$i" -lt @@SAMPLES@@ ]; do
    now=$(cat /proc/uptime 2>/dev/null)
    ui_lo=$(/bin/busybox awk '$2 == "rw-p" && $6 ~ /a6400-film-ui/ {
        split($1, a, "-"); print a[1]; exit
    }' "/proc/$PID/maps" 2>/dev/null)
    app_tid=
    for t in /proc/$PID/task/[0-9]*; do
        if [ "$(cat "$t/comm" 2>/dev/null)" = "Appframework" ]; then
            app_tid=${t##*/}
            break
        fi
    done

    echo "LIVE_SAMPLE $i uptime=$now pid=$PID ui_rw=$ui_lo app_tid=$app_tid"
    {
        grep -E 'a6400-film-ui|libObj|viewUnified2|CautionConfig' \
            "/proc/$PID/maps" 2>&1
        echo "--- status ---"
        grep -E '^(Name|State|Threads|SigPnd|ShdPnd|SigBlk|SigIgn|SigCgt):' \
            "/proc/$PID/status" 2>&1
        echo "--- appframework ---"
        if [ -n "$app_tid" ]; then
            cat "/proc/$PID/task/$app_tid/stat" 2>&1
            cat "/proc/$PID/task/$app_tid/wchan" 2>&1
            cat "/proc/$PID/task/$app_tid/syscall" 2>&1
        fi
        if [ -n "$ui_lo" ]; then
            echo "LIVE_UI_B64"
            dd if="/proc/$PID/mem" bs=1 skip="$ui_lo" count=16384 \
                2>/dev/null | /usr/bin/openssl enc -base64 -A
            echo
        fi
    } 2>&1

    i=$((i + 1))
    sleep @@INTERVAL@@
done

{
    echo "--- final threads ---"
    for t in /proc/$PID/task/[0-9]*; do
        printf '%s|' "${t##*/}"
        cat "$t/comm" 2>/dev/null
        printf '|'
        cat "$t/wchan" 2>/dev/null
        printf '|'
        cat "$t/syscall" 2>/dev/null
    done
    echo "LIVE_END"
} 2>&1
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pmca-dir", default="/opt/pmca-re")
    parser.add_argument("--deployer-dir", default="/opt/a6400")
    parser.add_argument("--interval", type=int, default=1)
    parser.add_argument("--samples", type=int, default=90)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    sys.path.insert(0, args.deployer_dir)
    sys.path.insert(0, args.pmca_dir)
    import pmca_deploy_v3_clite as deployer
    from pmca.commands.usb import senserShellCommand

    script = (
        REMOTE_SCRIPT.replace("@@INTERVAL@@", str(args.interval))
        .replace("@@SAMPLES@@", str(args.samples))
        .encode("ascii")
    )
    out = Path(args.out)

    def collect(cam):
        cam.setTerminalEnable(True)
        time.sleep(0.6)
        try:
            cam.dev.readTerminal()
        except Exception:
            pass
        data = bytearray()
        ready = False
        output_line = bytearray()

        def emit(chunk):
            nonlocal ready
            if not chunk:
                return
            data.extend(chunk)
            output_line.extend(chunk)
            while b"\n" in output_line:
                line, _, rest = output_line.partition(b"\n")
                output_line[:] = rest
                text = line.decode("latin1", errors="replace").strip()
                if text.startswith(("LIVE_BEGIN", "LIVE_SAMPLE", "LIVE_END")):
                    print(text, flush=True)
                    if text.startswith("LIVE_BEGIN"):
                        ready = True

        try:
            cam.writeFile("/tmp_bt/a6400-live-ui.sh", script)
            command = (
                "/bin/busybox chmod 755 /tmp_bt/a6400-live-ui.sh && "
                "/tmp_bt/a6400-live-ui.sh; echo __LIVE_STREAM_DONE__\n"
            ).encode("ascii")
            for i in range(0, len(command), 48):
                cam.dev.writeTerminal(command[i:i + 48])
                time.sleep(0.02)
                try:
                    emit(cam.dev.readTerminal())
                except Exception:
                    pass

            deadline = time.monotonic() + args.samples * args.interval + 60
            read_errors = 0
            while time.monotonic() < deadline:
                try:
                    chunk = cam.dev.readTerminal()
                    read_errors = 0
                except Exception:
                    read_errors += 1
                    if read_errors >= 50:
                        break
                    time.sleep(0.2)
                    continue
                emit(chunk)
                if b"__LIVE_STREAM_DONE__" in data:
                    break
                time.sleep(0.01)
        finally:
            out.write_bytes(bytes(data))
            try:
                cam.setTerminalEnable(False)
            except Exception:
                pass

    try:
        senserShellCommand(driverName="libusb", complete=collect)
    except Exception as exc:
        print(f"A6400_LIVE_PROBE_FAIL {exc}", file=sys.stderr)
        return 1
    print(f"A6400_LIVE_PROBE_OK saved={out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
