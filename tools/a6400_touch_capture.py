#!/usr/bin/env python3
"""Capture A6400 UI/MTF2 state to the host while the user touches the screen.

This intentionally keeps the sample loop on the host.  Each sample is pulled
from the live service shell with the reviewed deployer's bounded command
runner, then appended to the local capture file immediately.  That keeps
already-collected evidence if the camera resets or the USB session drops.
"""

import argparse
import base64
from datetime import datetime
from pathlib import Path
import re
import struct
import sys
import time


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pmca-dir", default="/opt/pmca-re")
    parser.add_argument("--deployer-dir", default="/opt/a6400")
    parser.add_argument("--out", required=True)
    parser.add_argument("--seconds", type=int, default=120)
    parser.add_argument("--interval", type=float, default=1.0)
    args = parser.parse_args()

    if not 5 <= args.seconds <= 600:
        parser.error("--seconds must be between 5 and 600")
    if not 0.25 <= args.interval <= 10.0:
        parser.error("--interval must be between 0.25 and 10")

    sys.path.insert(0, args.deployer_dir)
    sys.path.insert(0, args.pmca_dir)
    import pmca_deploy_v3_clite as deployer
    from pmca.commands.usb import senserShellCommand

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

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
            retry_on_none=True,
            safe_serial=True,
        )
        append(
            f"=== {label} rc={rc} host={datetime.now().isoformat(timespec='seconds')} ===\n"
            f"{output.strip()}\n"
        )
        return output, rc

    def collect(cam):
        cam.setTerminalEnable(True)
        time.sleep(0.6)
        try:
            cam.dev.readTerminal()
        except Exception:
            pass

        out.write_text("", encoding="utf-8")
        append(f"A6400_TOUCH_CAPTURE_BEGIN {datetime.now().isoformat(timespec='seconds')}\n")

        pid_cmd = "grep -l '^im.elf$' /proc/[0-9]*/comm 2>/dev/null"
        pid_output, _ = command(cam, "IM_PID", pid_cmd)
        pid = "152"
        match = re.search(r"/proc/(\d+)/comm", pid_output)
        if match:
            pid = match.group(1)

        print(
            f"A6400_TOUCH_CAPTURE_ARMED pid={pid} out={out} "
            f"seconds={args.seconds}",
            flush=True,
        )
        append(f"A6400_TOUCH_CAPTURE_ARMED pid={pid}\n")

        sample_cmd = (
            "echo __CAP__; cat /proc/uptime 2>/dev/null; "
            "grep -E 'a6400-film-ui|libObj|viewUnified2|CautionConfig' "
            f"/proc/{pid}/maps 2>&1; "
            "grep -E '^(Name|State|Threads|SigPnd|ShdPnd|SigBlk|SigIgn|SigCgt):' "
            f"/proc/{pid}/status 2>&1; "
            f"for t in /proc/{pid}/task/[0-9]*; do "
            "test \"$(cat \"$t/comm\" 2>/dev/null)\" = Appframework || continue; "
            "echo APP_TID=${t##*/}; cat \"$t/stat\" 2>&1; "
            "echo APP_WCHAN; cat \"$t/wchan\" 2>&1; "
            "echo APP_SYSCALL; cat \"$t/syscall\" 2>&1; break; done; "
            "echo DMESG; dmesg 2>/dev/null | /bin/busybox tail -n 40; "
            "echo __END__"
        )

        deadline = time.monotonic() + args.seconds
        index = 0
        try:
            while time.monotonic() < deadline:
                sample, sample_rc = command(
                    cam, f"SAMPLE_{index:03d}", sample_cmd, timeout=20.0)
                ui_rw = None
                if sample_rc == 0:
                    match = re.search(
                        r"^([0-9a-f]+)-[0-9a-f]+ rw-p .*"
                        r"/a6400-film-ui-[^/]+$",
                        sample,
                        re.MULTILINE,
                    )
                    if match:
                        ui_rw = int(match.group(1), 16)
                if ui_rw is not None:
                    # a6400_ui_v4_v1 is at vaddr 0x180fc. The RW mapping
                    # starts at vaddr 0x18000, so its native_touch_en/ok/hits
                    # words are at RW-base + 0x11c and fit in 12 bytes.
                    ui_state = ui_rw + 0x11C
                    ui_mem_cmd = (
                        f"/bin/busybox dd if=/proc/{pid}/mem bs=1 "
                        f"skip={ui_state} count=12 2>/dev/null | "
                        "/usr/bin/openssl enc -base64 -A; echo"
                    )
                    state_output, state_rc = command(
                        cam, f"UI_MEM_{index:03d}", ui_mem_cmd, timeout=20.0)
                    if state_rc == 0:
                        for line in reversed(state_output.splitlines()):
                            token = line.strip()
                            if not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", token):
                                continue
                            try:
                                state = base64.b64decode(token, validate=True)
                            except ValueError:
                                continue
                            if len(state) != 12:
                                continue
                            touch_en, touch_ok, touch_hits = struct.unpack(
                                "<III", state)
                            append(
                                f"A6400_UI_STATE sample={index} "
                                f"native_touch_en={touch_en} "
                                f"native_touch_ok={touch_ok} "
                                f"native_touch_hits={touch_hits}\n")
                            break
                    # ui_v4 begins at vaddr 0x18e8c. Read its MTF2 context
                    # and the following wait-release/last-probe fields.
                    ui_ctx = ui_rw + 0xE8C
                    ui_ctx_cmd = (
                        f"/bin/busybox dd if=/proc/{pid}/mem bs=1 "
                        f"skip={ui_ctx} count=256 2>/dev/null | "
                        "/usr/bin/openssl enc -base64 -A; echo"
                    )
                    ctx_output, ctx_rc = command(
                        cam, f"UI_CTX_{index:03d}", ui_ctx_cmd, timeout=20.0)
                    if ctx_rc == 0:
                        for line in reversed(ctx_output.splitlines()):
                            token = line.strip()
                            if not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", token):
                                continue
                            try:
                                ctx = base64.b64decode(token, validate=True)
                            except ValueError:
                                continue
                            if len(ctx) != 256:
                                continue
                            words = struct.unpack_from("<64I", ctx)
                            append(
                                f"A6400_MTF2_CTX sample={index} "
                                f"supported={words[0]} "
                                f"was_pressed={words[1]} "
                                f"press_valid={words[2]} "
                                f"last_action={words[5]} "
                                f"hits={words[6]} "
                                f"lookup=0x{words[7]:08x} "
                                f"is_hit=0x{words[8]:08x} "
                                f"obj_base=0x{words[9]:08x} "
                                f"vu2_base=0x{words[10]:08x} "
                                f"cc_base=0x{words[11]:08x} "
                                f"prof=0x{words[12]:08x} "
                                f"wait_release={words[59]} "
                                f"last_probe_ms={words[61]}\n")
                            break
                print(f"A6400_TOUCH_SAMPLE {index}", flush=True)
                index += 1
                time.sleep(args.interval)
        except Exception as exc:
            append(f"A6400_TOUCH_CAPTURE_FAIL sample={index} error={exc!r}\n")
            raise

    try:
        senserShellCommand(driverName="libusb", complete=collect)
    except Exception as exc:
        append(f"A6400_TOUCH_CAPTURE_USB_FAIL error={exc!r}\n")
        print(f"A6400_TOUCH_CAPTURE_USB_FAIL {exc}", file=sys.stderr)
        return 1
    finally:
        append(f"A6400_TOUCH_CAPTURE_END {datetime.now().isoformat(timespec='seconds')}\n")

    print(f"A6400_TOUCH_CAPTURE_OK saved={out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
