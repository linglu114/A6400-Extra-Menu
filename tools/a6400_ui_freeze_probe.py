#!/usr/bin/env python3
"""Collect a bounded read-only freeze snapshot through the Sony service shell."""

import argparse
from datetime import datetime
import re
from pathlib import Path
import shlex
import sys
import time


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pmca-dir", default="/opt/pmca-re")
    parser.add_argument("--deployer-dir", default="/opt/a6400")
    parser.add_argument("--out", required=True)
    parser.add_argument("--run-local", default="",
                        help="upload and run one ARM diagnostic ELF, then stop")
    parser.add_argument("--run-local-background", action="store_true",
                        help="start --run-local in the background")
    parser.add_argument("--local-timeout", type=float, default=30.0,
                        help="seconds allowed for a foreground --run-local probe")
    parser.add_argument("--no-run-retry", action="store_true",
                        help="do not repeat a foreground --run-local command on timeout")
    parser.add_argument("--run-local-arg", action="append", default=[],
                        help="argument passed to --run-local (repeatable)")
    parser.add_argument("--background-log",
                        default="/tmp_bt/a6400-mtf2-runtime-probe.log",
                        help="camera log path for --run-local-background")
    parser.add_argument("--command", default="",
                        help="run one read-only shell command and stop")
    parser.add_argument("--command-timeout", type=float, default=30.0,
                        help="seconds allowed for --command")
    args = parser.parse_args()
    if not 1.0 <= args.command_timeout <= 1200.0:
        parser.error("--command-timeout must be between 1 and 1200 seconds")

    sys.path.insert(0, args.deployer_dir)
    sys.path.insert(0, args.pmca_dir)
    import pmca_deploy_v3_clite as deployer
    from pmca.commands.usb import senserShellCommand

    sections = []
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    def run(cam, label, command, timeout=20.0):
        output, rc = deployer.run_cmd(
            cam, command, timeout=timeout,
            retry_on_none=not args.no_run_retry, safe_serial=True)
        sections.append(f"=== {label} (rc={rc}) ===\n{output.strip()}\n")
        return output

    def collect(cam):
        cam.setTerminalEnable(True)
        time.sleep(0.6)
        try:
            cam.dev.readTerminal()
        except Exception:
            pass
        try:
            if args.command:
                run(cam, "COMMAND", args.command,
                    timeout=args.command_timeout)
                return
            if args.run_local:
                local = Path(args.run_local).read_bytes()
                remote = "/tmp/a6400-mtf2-runtime-probe.elf"
                remote_command = " ".join(
                    [remote] + [shlex.quote(value) for value in args.run_local_arg]
                )
                cam.writeFile(remote, local)
                if args.run_local_background:
                    run(
                        cam,
                        "RUN_LOCAL_BACKGROUND",
                        f"/bin/busybox chmod 755 {remote} && "
                        f"{remote_command} </dev/null >{args.background_log} 2>&1 & "
                        "echo PID=$!",
                        timeout=20.0,
                    )
                else:
                    run(
                        cam,
                        "RUN_LOCAL",
                        f"/bin/busybox chmod 755 {remote} && {remote_command}; "
                        f"probe_rc=$?; /bin/busybox rm -f {remote}; "
                        "echo PROBE_RC=$probe_rc; test $probe_rc = 0",
                        timeout=args.local_timeout,
                    )
                return
            pid_output = run(
                cam,
                "IM_PID",
                "grep -l '^im.elf$' /proc/[0-9]*/comm 2>/dev/null | head -1",
            )
            match = re.search(r"/proc/(\d+)/comm", pid_output)
            pid = match.group(1) if match else "152"

            maps = run(
                cam,
                "MAPS",
                f"grep -E 'a6400-film-ui|libObj|viewUnified2|CautionConfig' "
                f"/proc/{pid}/maps 2>&1 || true",
            )
            run(cam, "STATUS", f"cat /proc/{pid}/status 2>&1 || true")
            run(
                cam,
                "THREAD_SUMMARY",
                f"for t in /proc/{pid}/task/*; do "
                "i=${t##*/}; "
                "c=$(cat $t/comm 2>/dev/null); "
                "w=$(cat $t/wchan 2>/dev/null); "
                "s=$(cat $t/syscall 2>/dev/null); "
                "echo \"$i|$c|$w|$s\"; "
                "done",
                timeout=30.0,
            )
            run(
                cam,
                "THREAD_STACKS",
                f"for t in /proc/{pid}/task/*; do "
                "i=${t##*/}; "
                "echo \"STACK_TID=$i\"; "
                "cat $t/stack 2>/dev/null || echo unavailable; "
                "done",
                timeout=30.0,
            )
            run(cam, "BOOT_LOG", "cat /tmp_bt/a6400-film-boot.log 2>&1 || true")
            run(
                cam,
                "RUNTIME_LOG",
                "tail -n 120 /tmp_bt/a6400-film-capture.runtime.log 2>&1 || true",
            )
            run(
                cam,
                "RUNTIME_CHECK",
                "cat /tmp_bt/a6400-film-runtime.check.log "
                "/tmp_bt/a6400-film-runtime.install.log 2>&1 || true",
            )
            run(
                cam,
                "UI_LS",
                "ls -la /tmp_bt/a6400-film-ui-v3-persist.so "
                "/tmp_bt/a6400-ui-load.req /tmp_bt/a6400-ui-load-guard.elf "
                "2>&1 || true",
            )
            run(cam, "DMESG", "dmesg 2>/dev/null | tail -n 160 || true")
            run(
                cam,
                "TASK_STATE",
                f"for t in /proc/{pid}/task/*; do "
                "i=${t##*/}; s=$(cat $t/stat 2>/dev/null); "
                "case \"$s\" in *' D '*) echo \"D_TID=$i $s\";; esac; "
                "done",
                timeout=20.0,
            )

            ui_rw = None
            for line in maps.splitlines():
                if "a6400-film-ui-v3-persist.so" in line and " rw-p " in line:
                    start, end = line.split()[0].split("-")
                    ui_rw = (int(start, 16), int(end, 16))
                    break
            if ui_rw:
                size = min(ui_rw[1] - ui_rw[0], 65536)
                run(
                    cam,
                    "UI_RW_B64",
                    f"dd if=/proc/{pid}/mem bs=1 skip={ui_rw[0]} count={size} "
                    "2>/dev/null | /usr/bin/openssl enc -base64 -A; echo",
                    timeout=30.0,
                )
        finally:
            out.write_text("\n".join(sections), encoding="utf-8")
            try:
                cam.setTerminalEnable(False)
            except Exception:
                pass

    last_error = None
    for attempt in range(3):
        sections.clear()
        try:
            senserShellCommand(driverName="libusb", complete=collect)
        except Exception as exc:
            last_error = exc
        if sections:
            break
        if attempt < 2:
            print(
                f"A6400_UI_PROBE_RETRY attempt={attempt + 1} "
                "reason=service_mode_switch",
                file=sys.stderr,
            )
            time.sleep(3)

    if not sections:
        detail = f" {last_error}" if last_error else ""
        print(f"A6400_UI_PROBE_USB_FAIL no_completed_session{detail}",
              file=sys.stderr)
        return 1

    out.write_text("\n".join(sections), encoding="utf-8")
    print(f"A6400_UI_PROBE_OK saved={out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
