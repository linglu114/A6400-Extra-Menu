#!/usr/bin/env python3
"""Read-only live capture of the v36 MTF2 hook context.

The camera is entered through the existing PMCA service shell. This tool only
reads /proc and process memory; it never writes camera storage or changes UI
bytes.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime
import hashlib
from pathlib import Path
import re
import struct
import sys
import time


FIELDS_U32 = (
    (0x04, "was_pressed"),
    (0x08, "press_valid"),
    (0x14, "last_action"),
    (0x18, "hits"),
    (0x1C, "probe_stage"),
    (0x28, "ctx_obj_base"),
    (0x2C, "ctx_vu2_base"),
    (0x30, "ctx_cc_base"),
    (0x34, "ctx_profile"),
    (0x38, "diag_stage"),
    (0x3C, "diag_lookup_err"),
    (0x40, "diag_menu"),
    (0x44, "diag_menu_vtbl"),
    (0x48, "diag_expected_vtbl"),
    (0x4C, "diag_menu_self"),
    (0x50, "diag_main_state"),
    (0x54, "diag_press_err"),
    (0x58, "diag_press_menu"),
    (0x5C, "diag_pre_err"),
    (0x60, "diag_pre_menu"),
    (0x64, "diag_layouter"),
    (0x68, "diag_expected_bucket"),
    (0x6C, "diag_layout_count"),
    (0xF0, "diag_pairs_checked"),
    (0xF4, "diag_match_layout"),
    (0xF8, "diag_match_view"),
    (0xFC, "diag_match_err"),
    (0x100, "diag_match_menu"),
    (0x104, "diag_match_vtbl"),
    (0x108, "diag_match_self"),
    (0x10C, "diag_fixed_view_err"),
    (0x114, "diag_has_press_v36"),
)

DIAG_LAYOUT_IDS_OFFSET = 0x70
DIAG_LAYOUT_IDS_CAPACITY = 32
HOOK_CTX_SIZE = 0x118
PROFILE_SIZE = 24 * 4
PROFILE_VM_PTR_INDEX = 5
PROFILE_NODE_VTBL_INDEX = 22
VIEW_MANAGER_MAX_ENTRIES = 128
LAYOUT_NODE_SIZE = 0x80
LAYOUT_BUCKET_COUNT = 16
MENU_ROOT_RVA = 0x186AC
TAB_BASE_RVA = 0x0B9C
TAB_STRIDE = 0x220
MAX_TABS = 6


def parse_mapping(text: str, token: str, perms: str = "rw-p") -> tuple[int, str] | None:
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 6 and token in fields[-1] and fields[1] == perms:
            start = int(fields[0].split("-", 1)[0], 16)
            return start, line
    return None


def module_range(text: str, token: str) -> tuple[int, int] | None:
    found: tuple[int, int] | None = None
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 6 and token in fields[-1]:
            start_text, end_text = fields[0].split("-", 1)
            start, end = int(start_text, 16), int(end_text, 16)
            if found is None:
                found = (start, end)
            else:
                found = (min(found[0], start), max(found[1], end))
    return found


def read_mem(cam, deployer, pid: str, addr: int, count: int, label: str) -> bytes:
    command = (
        f"/bin/busybox dd if=/proc/{pid}/mem bs=1 skip={addr} count={count} "
        "2>/dev/null | /usr/bin/openssl enc -base64 -A; echo"
    )
    out, rc = deployer.run_cmd(
        cam, command, timeout=20.0, retry_on_none=True, safe_serial=True
    )
    if rc != 0:
        raise RuntimeError(f"{label} rc={rc}: {out[-200:]}")
    for line in reversed(out.splitlines()):
        token = line.strip()
        if not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", token):
            continue
        try:
            data = base64.b64decode(token, validate=True)
        except ValueError:
            continue
        if len(data) == count:
            return data
    raise RuntimeError(f"{label}: no {count}-byte base64 result")


def read_u32(cam, deployer, pid: str, addr: int, label: str) -> int:
    return struct.unpack("<I", read_mem(cam, deployer, pid, addr, 4, label))[0]


def read_runtime_name(
    cam,
    deployer,
    pid: str,
    vtbl: int,
    module_bases: tuple[tuple[str, int, int], ...],
    label: str,
) -> str:
    candidates = (vtbl - 8, vtbl)
    for candidate_index, vtable_va in enumerate(candidates):
        owner = next(
            (name for name, start, end in module_bases if start <= vtable_va < end),
            "",
        )
        if not owner:
            continue
        try:
            vtable = read_mem(
                cam,
                deployer,
                pid,
                vtable_va,
                8,
                f"{label}_{candidate_index}_VTB",
            )
            typeinfo = struct.unpack_from("<I", vtable, 4)[0]
            if not any(start <= typeinfo < end for _, start, end in module_bases):
                continue
            rtti = read_mem(
                cam,
                deployer,
                pid,
                typeinfo,
                8,
                f"{label}_{candidate_index}_RTTI",
            )
            name_ptr = struct.unpack_from("<I", rtti, 4)[0]
            if not any(start <= name_ptr < end for _, start, end in module_bases):
                continue
            raw_name = read_mem(
                cam,
                deployer,
                pid,
                name_ptr,
                192,
                f"{label}_{candidate_index}_NAME",
            )
            name = raw_name.split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and len(name) <= 160 and all(32 <= ord(ch) < 127 for ch in name):
                return f"{owner}:{name}"
        except Exception:
            continue
    raise ValueError(f"{label}: no valid RTTI name near 0x{vtbl:08x}")


def parse_ctx(data: bytes) -> dict[str, int]:
    if len(data) < HOOK_CTX_SIZE:
        raise ValueError(
            f"hook context is {len(data)} bytes, need at least {HOOK_CTX_SIZE}"
        )
    values: dict[str, int] = {}
    for offset, name in FIELDS_U32:
        values[name] = struct.unpack_from("<I", data, offset)[0]
    values["diag_x"] = struct.unpack_from("<h", data, 0x110)[0]
    values["diag_y"] = struct.unpack_from("<h", data, 0x112)[0]
    layout_count = min(values["diag_layout_count"], DIAG_LAYOUT_IDS_CAPACITY)
    for index in range(DIAG_LAYOUT_IDS_CAPACITY):
        values[f"diag_layout_id_{index:02d}"] = struct.unpack_from(
            "<I", data, DIAG_LAYOUT_IDS_OFFSET + index * 4
        )[0]
    values["diag_layout_ids_valid"] = layout_count
    return values


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pmca-dir", default="/opt/pmca-re")
    parser.add_argument("--deployer-dir", default="/opt/a6400")
    parser.add_argument("--seconds", type=int, default=45)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    if not 5 <= args.seconds <= 300:
        parser.error("--seconds must be between 5 and 300")
    if not 0.25 <= args.interval <= 10:
        parser.error("--interval must be between 0.25 and 10")

    sys.path.insert(0, args.deployer_dir)
    sys.path.insert(0, args.pmca_dir)
    import pmca_deploy_v3_clite as deployer  # noqa: E402
    from pmca.commands.usb import senserShellCommand  # noqa: E402

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_path = Path(args.out or f"artifacts/logs/a6400-v36-{stamp}.txt")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    capture_state = {"collect_called": False, "armed": False, "finished": False}

    def append(text: str) -> None:
        with out_path.open("a", encoding="utf-8", errors="replace") as stream:
            stream.write(text)
            if not text.endswith("\n"):
                stream.write("\n")
            stream.flush()

    def command(cam, label: str, shell_command: str, timeout: float = 20.0):
        output, rc = deployer.run_cmd(
            cam,
            shell_command,
            timeout=timeout,
            retry_on_none=True,
            safe_serial=True,
        )
        append(f"=== {label} rc={rc} ===\n{output.strip()}\n")
        return output, rc

    def collect(cam) -> None:
        capture_state["collect_called"] = True
        cam.setTerminalEnable(True)
        time.sleep(0.6)
        try:
            cam.dev.readTerminal()
        except Exception:
            pass
        try:
            out_path.write_text("", encoding="utf-8")
            append(f"A6400_V36_BEGIN {datetime.now().isoformat(timespec='seconds')}")
            pid_out, pid_rc = command(
                cam,
                "IM_PID",
                "grep -l '^im.elf$' /proc/[0-9]*/comm 2>/dev/null",
            )
            match = re.search(r"/proc/(\d+)/comm", pid_out)
            if pid_rc != 0 or not match:
                raise RuntimeError("im.elf PID not found")
            pid = match.group(1)
            print(f"A6400_V36_PROBE_ARMED pid={pid} out={out_path}", flush=True)
            capture_state["armed"] = True
            deadline = time.monotonic() + args.seconds
            sample = 0
            last_diag_signature: tuple[int, ...] | None = None
            while time.monotonic() < deadline:
                maps_out, maps_rc = command(
                    cam,
                    f"MAPS_{sample:03d}",
                    "grep -E 'a6400-film-ui|a6400-mtf2-hook|libObj|viewUnified2|CautionConfig' "
                    f"/proc/{pid}/maps 2>&1",
                )
                if maps_rc != 0:
                    append(f"SAMPLE_{sample} maps_rc={maps_rc}")
                    time.sleep(args.interval)
                    sample += 1
                    continue
                hook_map = parse_mapping(maps_out, "a6400-mtf2-hook")
                ui_map = parse_mapping(maps_out, "a6400-film-ui")
                if hook_map:
                    hook_base, hook_line = hook_map
                    try:
                        raw = read_mem(
                            cam,
                            deployer,
                            pid,
                            hook_base + 0x88,
                            HOOK_CTX_SIZE,
                            "HOOK_CTX",
                        )
                        values = parse_ctx(raw)
                        layout_count = values["diag_layout_ids_valid"]
                        layout_ids = " ".join(
                            f"0x{values[f'diag_layout_id_{index:02d}']:08x}"
                            for index in range(layout_count)
                        )
                        append(
                            f"SAMPLE_{sample} pid={pid} hook_base=0x{hook_base:08x} "
                            f"raw_sha256={hashlib.sha256(raw).hexdigest()}"
                        )
                        append(
                            " ".join(
                                f"{name}=0x{value:08x}"
                                if name
                                not in (
                                    "diag_x",
                                    "diag_y",
                                    "diag_layout_count",
                                    "diag_layout_ids_valid",
                                )
                                else f"{name}={value}"
                                for name, value in values.items()
                                if not name.startswith("diag_layout_id_")
                            )
                        )
                        append(
                            f"diag_layout_ids[{layout_count}]={layout_ids or '<empty>'}"
                        )
                        append(f"diag_raw_hex={raw.hex()}")
                        append(
                            "diag_raw_base64="
                            + base64.b64encode(raw).decode("ascii")
                        )
                        layout_signature = tuple(
                            values[f"diag_layout_id_{index:02d}"]
                            for index in range(layout_count)
                        )
                        menu_root_hint = 0
                        if values["diag_menu"]:
                            try:
                                menu_root_hint = read_u32(
                                    cam,
                                    deployer,
                                    pid,
                                    values["diag_menu"] + MENU_ROOT_RVA,
                                    "MENU_ROOT_HINT",
                                )
                            except Exception:
                                menu_root_hint = 0xFFFFFFFF
                        diag_signature = (
                            *layout_signature,
                            values["diag_stage"],
                            values["diag_menu"],
                            menu_root_hint,
                            values["diag_lookup_err"],
                            values["diag_press_err"],
                            values["diag_pre_err"],
                            values["diag_fixed_view_err"],
                            values["was_pressed"],
                            values["press_valid"],
                            values["diag_x"],
                            values["diag_y"],
                            values["last_action"],
                            values["hits"],
                        )
                        if diag_signature != last_diag_signature:
                            last_diag_signature = diag_signature
                            try:
                                module_bases = tuple(
                                    (name, *bounds)
                                    for name, token in (
                                        ("libObj", "/libObj.so"),
                                        ("viewUnified2", "/viewUnified2.so"),
                                        ("CautionConfig", "/CautionConfig.so"),
                                    )
                                    if (bounds := module_range(maps_out, token)) is not None
                                )
                                obj_base = values["ctx_obj_base"]
                                profile_raw = read_mem(
                                    cam,
                                    deployer,
                                    pid,
                                    values["ctx_profile"],
                                    PROFILE_SIZE,
                                    "MTF2_PROFILE",
                                )
                                profile_words = struct.unpack("<24I", profile_raw)
                                vm_ptr_rva = profile_words[PROFILE_VM_PTR_INDEX]
                                node_vtbl_rva = profile_words[PROFILE_NODE_VTBL_INDEX]
                                append(
                                    f"MTF2_PROFILE ptr=0x{values['ctx_profile']:08x} "
                                    f"vm_ptr_rva=0x{vm_ptr_rva:08x} "
                                    f"node_vtbl_rva=0x{node_vtbl_rva:08x}"
                                )
                                vm = read_u32(
                                    cam,
                                    deployer,
                                    pid,
                                    obj_base + vm_ptr_rva,
                                    "VIEW_MANAGER_PTR",
                                )
                                append(
                                    f"VIEW_MANAGER obj_base=0x{obj_base:08x} "
                                    f"ptr=0x{vm:08x}"
                                )
                                if vm:
                                    header = read_mem(
                                        cam,
                                        deployer,
                                        pid,
                                        vm,
                                        0x40,
                                        "VIEW_MANAGER_HEADER",
                                    )
                                    count = struct.unpack_from("<I", header, 0)[0]
                                    entries = struct.unpack_from("<I", header, 0x20)[0]
                                    if not 0 <= count <= VIEW_MANAGER_MAX_ENTRIES:
                                        raise ValueError(
                                            f"invalid ViewManager count {count}"
                                        )
                                    append(
                                        f"VIEW_MANAGER_ENTRIES count={count} "
                                        f"entries=0x{entries:08x}"
                                    )
                                    if entries and count:
                                        raw_entries = read_mem(
                                            cam,
                                            deployer,
                                            pid,
                                            entries,
                                            count * 16,
                                            "VIEW_MANAGER_ENTRIES_DATA",
                                        )
                                        for index in range(count):
                                            entry = raw_entries[index * 16 : (index + 1) * 16]
                                            view_id = struct.unpack_from("<I", entry, 8)[0]
                                            wrapper = struct.unpack_from("<I", entry, 4)[0]
                                            state = struct.unpack_from("<I", entry, 12)[0]
                                            append(
                                                f"VIEW[{index}] id=0x{view_id:08x} "
                                                f"wrapper=0x{wrapper:08x} "
                                                f"state=0x{state:08x}"
                                            )
                                            if not wrapper:
                                                continue
                                            wrapper_data = read_mem(
                                                cam,
                                                deployer,
                                                pid,
                                                wrapper,
                                                0x20,
                                                f"VIEW_{index}_WRAPPER",
                                            )
                                            wrapper_vtbl, inner = struct.unpack_from(
                                                "<I", wrapper_data, 0
                                            )[0], struct.unpack_from(
                                                "<I", wrapper_data, 0x18
                                            )[0]
                                            wrapper_name = read_runtime_name(
                                                cam,
                                                deployer,
                                                pid,
                                                wrapper_vtbl,
                                                module_bases,
                                                f"VIEW_{index}_WRAP",
                                            )
                                            append(
                                                f"VIEW[{index}] wrapper_vtbl="
                                                f"0x{wrapper_vtbl:08x} "
                                                f"class={wrapper_name} "
                                                f"inner=0x{inner:08x}"
                                            )
                                            if inner and inner != wrapper:
                                                inner_vtbl = read_u32(
                                                    cam,
                                                    deployer,
                                                    pid,
                                                    inner,
                                                    f"VIEW_{index}_INNER_VTB_PTR",
                                                )
                                                inner_name = read_runtime_name(
                                                    cam,
                                                    deployer,
                                                    pid,
                                                    inner_vtbl,
                                                    module_bases,
                                                    f"VIEW_{index}_INNER",
                                                )
                                                append(
                                                    f"VIEW[{index}] inner_vtbl="
                                                    f"0x{inner_vtbl:08x} "
                                                    f"class={inner_name}"
                                                )
                                if not vm and values["diag_layouter"]:
                                    layouter = values["diag_layouter"]
                                    buckets = read_mem(
                                        cam,
                                        deployer,
                                        pid,
                                        layouter,
                                        LAYOUT_BUCKET_COUNT * 4,
                                        "LAYOUT_BUCKETS",
                                    )
                                    seen_nodes: set[int] = set()
                                    for bucket, head in enumerate(
                                        struct.unpack("<16I", buckets)
                                    ):
                                        node = head
                                        for depth in range(8):
                                            if not node or node in seen_nodes:
                                                break
                                            seen_nodes.add(node)
                                            node_data = read_mem(
                                                cam,
                                                deployer,
                                                pid,
                                                node,
                                                LAYOUT_NODE_SIZE,
                                                f"LAYOUT_NODE_{bucket}_{depth}",
                                            )
                                            words = struct.unpack("<32I", node_data)
                                            append(
                                                f"LAYOUT_NODE bucket={bucket} "
                                                f"depth={depth} addr=0x{node:08x} "
                                                f"id=0x{words[2]:08x} "
                                                f"words="
                                                + " ".join(
                                                    f"0x{word:08x}" for word in words
                                                )
                                            )
                                            next_node = words[3]
                                            if next_node == node:
                                                break
                                            node = next_node
                                menu = values["diag_menu"]
                                if menu:
                                    menu_header = read_mem(
                                        cam,
                                        deployer,
                                        pid,
                                        menu,
                                        0x40,
                                        "MENU_HEADER",
                                    )
                                    menu_words = struct.unpack("<16I", menu_header)
                                    root_slot = menu + MENU_ROOT_RVA
                                    root_ptr = read_u32(
                                        cam,
                                        deployer,
                                        pid,
                                        root_slot,
                                        "MENU_ROOT_PTR",
                                    )
                                    view_id_raw = read_mem(
                                        cam,
                                        deployer,
                                        pid,
                                        menu + 0x14C,
                                        4,
                                        "MENU_VIEW_ID",
                                    )
                                    menu_view_id = struct.unpack("<I", view_id_raw)[0]
                                    append(
                                        f"MENU_DIAG addr=0x{menu:08x} "
                                        f"vtbl=0x{menu_words[0]:08x} "
                                        f"state=0x{menu_header[0x21]:02x} "
                                        f"view_id=0x{menu_view_id:08x} "
                                        f"root_slot=0x{root_slot:08x} "
                                        f"root=0x{root_ptr:08x} "
                                        f"expected_root_vtbl="
                                        f"0x{values['ctx_cc_base'] + node_vtbl_rva:08x}"
                                    )
                                    try:
                                        expected_name = read_runtime_name(
                                            cam,
                                            deployer,
                                            pid,
                                            values["ctx_cc_base"] + node_vtbl_rva,
                                            module_bases,
                                            "MENU_EXPECTED_ROOT",
                                        )
                                    except Exception as exc:
                                        expected_name = (
                                            f"<unresolved {type(exc).__name__}: {exc}>"
                                        )
                                    append(f"MENU_EXPECTED_ROOT_CLASS {expected_name}")
                                    if root_ptr:
                                        root_head = read_mem(
                                            cam,
                                            deployer,
                                            pid,
                                            root_ptr,
                                            0x20,
                                            "MENU_ROOT_HEADER",
                                        )
                                        root_words = struct.unpack("<8I", root_head)
                                        append(
                                            f"MENU_ROOT vtbl=0x{root_words[0]:08x} "
                                            f"words="
                                            + " ".join(
                                                f"0x{word:08x}" for word in root_words
                                            )
                                        )
                                        try:
                                            root_name = read_runtime_name(
                                                cam,
                                                deployer,
                                                pid,
                                                root_words[0],
                                                module_bases,
                                                "MENU_ACTUAL_ROOT",
                                            )
                                        except Exception as exc:
                                            root_name = (
                                                f"<unresolved {type(exc).__name__}: {exc}>"
                                            )
                                        append(f"MENU_ROOT_CLASS {root_name}")
                                    append(
                                        f"MENU_TAB_PROBE base_rva=0x{TAB_BASE_RVA:08x} "
                                        f"stride=0x{TAB_STRIDE:x} count={MAX_TABS}"
                                    )
                                    for tab_index in range(MAX_TABS):
                                        tab_address = (
                                            menu
                                            + TAB_BASE_RVA
                                            + tab_index * TAB_STRIDE
                                        )
                                        try:
                                            tab_head = read_mem(
                                                cam,
                                                deployer,
                                                pid,
                                                tab_address,
                                                0x40,
                                                f"MENU_TAB_{tab_index}_HEADER",
                                            )
                                            tab_words = struct.unpack("<16I", tab_head)
                                            tab_vtbl = tab_words[0]
                                            try:
                                                tab_name = read_runtime_name(
                                                    cam,
                                                    deployer,
                                                    pid,
                                                    tab_vtbl,
                                                    module_bases,
                                                    f"MENU_TAB_{tab_index}_CLASS",
                                                )
                                            except Exception as exc:
                                                tab_name = (
                                                    f"<unresolved {type(exc).__name__}: "
                                                    f"{exc}>"
                                                )
                                            append(
                                                f"MENU_TAB[{tab_index}] "
                                                f"addr=0x{tab_address:08x} "
                                                f"vtbl=0x{tab_vtbl:08x} "
                                                f"class={tab_name} words="
                                                + " ".join(
                                                    f"0x{word:08x}"
                                                    for word in tab_words
                                                )
                                            )
                                        except Exception as exc:
                                            append(
                                                f"MENU_TAB[{tab_index}] "
                                                f"addr=0x{tab_address:08x} "
                                                f"read_error={type(exc).__name__}: {exc}"
                                            )
                                    nearby = read_mem(
                                        cam,
                                        deployer,
                                        pid,
                                        root_slot - 0x80,
                                        0x100,
                                        "MENU_ROOT_NEARBY",
                                    )
                                    expected_root_vtbl = (
                                        values["ctx_cc_base"] + node_vtbl_rva
                                    )
                                    nearby_words = struct.unpack("<64I", nearby)
                                    nonzero = [
                                        f"+0x{MENU_ROOT_RVA - 0x80 + index * 4:05x}="
                                        f"0x{value:08x}"
                                        for index, value in enumerate(
                                            nearby_words
                                        )
                                        if value
                                    ]
                                    append(
                                        "MENU_ROOT_NEARBY "
                                        + (" ".join(nonzero) or "<empty>")
                                    )
                                    for index, candidate in enumerate(nearby_words):
                                        if (
                                            candidate < 0x10000
                                            or candidate & 3
                                            or candidate >= 0x30000000
                                            or any(
                                                start <= candidate < end
                                                for _, start, end in module_bases
                                            )
                                        ):
                                            continue
                                        try:
                                            candidate_vtbl = read_u32(
                                                cam,
                                                deployer,
                                                pid,
                                                candidate,
                                                f"ROOT_CAND_{index}",
                                            )
                                            marker = (
                                                " MATCH"
                                                if candidate_vtbl
                                                == expected_root_vtbl
                                                else ""
                                            )
                                            append(
                                                "MENU_ROOT_CANDIDATE "
                                                f"+0x{MENU_ROOT_RVA - 0x80 + index * 4:05x}"
                                                f"=0x{candidate:08x} "
                                                f"vtbl=0x{candidate_vtbl:08x}"
                                                f"{marker}"
                                            )
                                        except Exception:
                                            continue
                            except Exception as exc:
                                append(
                                    f"VIEW_MANAGER_ERROR sample={sample} "
                                    f"{type(exc).__name__}: {exc}"
                                )
                        append(f"HOOK_MAP {hook_line}")
                        if ui_map:
                            append(f"UI_MAP {ui_map[1]}")
                    except Exception as exc:
                        append(f"SAMPLE_{sample} hook_read_error={exc!r}")
                else:
                    append(f"SAMPLE_{sample} hook_mapping=absent ui_mapping={bool(ui_map)}")
                    if ui_map:
                        append(f"UI_MAP {ui_map[1]}")
                sample += 1
                time.sleep(args.interval)
        finally:
            append(f"A6400_V36_END {datetime.now().isoformat(timespec='seconds')}")
            capture_state["finished"] = True
            try:
                cam.setTerminalEnable(False)
            except Exception:
                pass

    try:
        senserShellCommand(driverName="libusb", complete=collect)
    except Exception as exc:
        append(f"A6400_V36_FAIL {type(exc).__name__}: {exc}")
        print(f"A6400_V36_FAIL {exc}", file=sys.stderr)
        return 1
    if not capture_state["armed"] or not capture_state["finished"]:
        message = (
            "camera shell callback did not arm the probe"
            if capture_state["collect_called"]
            else "camera shell did not enter service mode"
        )
        append(f"A6400_V36_FAIL {message}")
        print(f"A6400_V36_FAIL {message}", file=sys.stderr)
        return 1
    print(f"A6400_V36_OK out={out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
