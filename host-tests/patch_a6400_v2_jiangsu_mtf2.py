#!/usr/bin/env python3
"""Build a minimal A6400 v2 Jiangsu MTF2 package from the stock 4.3 SC release.

The helper patches the embedded MTF2 profile values and the view-base probe in
the shipped UI, then propagates the resulting pins through the existing pinned
binaries. It never rebuilds a camera-side ELF and never uses Android NDK
headers.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tarfile


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import build_film_local_boot_package as local_package
import build_film_runtime_package as runtime_package


UI_NAME = "a6400-film-ui-v3-persist.so"
MENU_NAME = "a6400-film-menu-job.elf"
SCRIPT_NAME = "a6400-film-ram-job.sh"
STOP_NAME = "a6400-film-ui-stop.elf"
DAEMON_NAME = "a6400-film-capture-daemon.elf"
HOOK_NAME = "a6400-mtf2-hook.so"
CHECK_NAME = "a6400-check-persist.req"
INSTALL_NAME = "a6400-install-persist.req"
REMOVE_NAME = "a6400-remove-persist.req"

UI_OP_NEW_FINGERPRINT_OFFSET = 0x7224
UI_OP_NEW_IMM_OFFSET = UI_OP_NEW_FINGERPRINT_OFFSET + 4
UI_INH_MODE_RVA_OFFSET = 0x72C8
UI_PROBE_INH_MODE_RVA_OFFSET = 0x1450
UI_MTF2_WAIT_RELEASE_CLEAR_IT_OFFSET = 0x42D4
EXPECTED_INH_MODE_RVA = 0x0060688C
UI_SOUND_LABEL_OFFSET = 0x6AFB
OLD_SOUND_LABEL = "快门: 日文 Charo".encode("utf-8")
NEW_SOUND_LABEL = "快门: Ciallo~".encode("utf-8")
UI_SOUND_CYCLE_OFFSET = 0x43A4
UI_SOUND_MODE3_PREVIEW_OFFSET = 0x43E2
UI_SOUND_MODE3_LABEL_BRANCH_OFFSET = 0x2E14
UI_SOUND_MODE3_ACTIVE_OFFSET = 0x4456
UI_SOUND_IPHONE_LABEL_OFFSET = 0x6B33
UI_STAGE_DIAG_PATCHES = {
    0x460E: bytes.fromhex("40 f0 fe 81"),  # err -> action 1
    0x4614: bytes.fromhex("00 f0 99 82"),  # menu null -> action 2
    0x4620: bytes.fromhex("40 f0 ce 82"),  # menu vtable -> action 3
    0x4628: bytes.fromhex("40 f0 d3 82"),  # menu self-pointer -> action 4
    0x4642: bytes.fromhex("40 f0 5b 82"),  # mode byte 0x21 -> action 5
    0x464E: bytes.fromhex("00 f3 64 81"),  # inherited mode -> action 6
}
UI_STAGE_DIAG_ERR_PATCHES = {
    0x1364: bytes.fromhex("16 9b c6 f8 14 30 03 f0 16 b8"),
    0x460E: bytes.fromhex("7c f4 a9 ae"),
}
UI_PRESS_DISPATCH_PATCHES = {
    0x4380: bytes.fromhex("99 60 5a 60"),
    0x4398: bytes.fromhex("0f e1"),
}

# A6400 4.3 SC UI: MTF2 base-probe repair.
#
# The shipped integration resolves ViewSettingMenuToInstance through
# dlsym(RTLD_DEFAULT). That symbol is exported by viewUnified2.so, but the
# library is outside the custom UI's default lookup scope. Use the existing
# /proc/self/maps scanner for both viewUnified2.so and CautionConfig.so.
UI_FIND_BASE_SAVE_SUFFIX_OFFSET = 0x11E0
UI_FIND_BASE_CLEAR_MODE_OFFSET = 0x11E8
UI_FIND_BASE_FIXED_LDR_OFFSET = 0x11FC
UI_FIND_BASE_FIXED_ADD_OFFSET = 0x1202
UI_PROBE_REMOVE_VSM_DLSYM_OFFSET = 0x12F0
UI_PROBE_REMOVE_VSM_CHECK_OFFSET = 0x130E
UI_PROBE_VIEW_GATE_OFFSET = 0x133C
UI_PROBE_CHECK_AFTER_VIEW_OFFSET = 0x137A
UI_PROBE_RETURN_TAIL_OFFSET = 0x1448
UI_VSM_STRING_OFFSET = 0x6387
UI_FIND_BASE_SUFFIX_LENGTH_IMM_OFFSET = 0x1246
UI_LOOKUP_STRING_OFFSET = 0x631C
UI_ISHIT_STRING_OFFSET = 0x6358
UI_LOOKUP_SYMBOL_LITERAL_OFFSET = 0x146C
UI_LOOKUP_SYMBOL_PC_OFFSET = 0x12E2
UI_ISHIT_SYMBOL_LITERAL_OFFSET = 0x1470
UI_ISHIT_SYMBOL_PC_OFFSET = 0x12EE
UI_PROBE_VIEW_SUFFIX_LITERAL_OFFSET = 0x135C
UI_PROBE_VIEW_SUFFIX_PC_OFFSET = 0x1342
UI_PROBE_CAUTION_SUFFIX_LITERAL_OFFSET = 0x1360
UI_PROBE_CAUTION_SUFFIX_PC_OFFSET = 0x1350
UI_CAUTION_STRING_OFFSET = 0x630A
UI_PROBE_INH_MODE_RVA_OLD = struct.pack("<I", 0x00606814)

UI_FIND_BASE_SAVE_SUFFIX_OLD = bytes.fromhex("00 23")
UI_FIND_BASE_CLEAR_MODE_OLD = bytes.fromhex("1a 46")
UI_FIND_BASE_FIXED_LDR_OLD = bytes.fromhex("df f8 c4 90")
UI_FIND_BASE_FIXED_ADD_OLD = bytes.fromhex("f9 44")
UI_PROBE_REMOVE_VSM_DLSYM_OLD = bytes.fromhex(
    "60 49 80 46 00 20 79 44 ff f7 a0 eb 04 46"
)
# Preserve the second dlsym() result in r8 (Widget::isHit).  Only the third
# ViewSettingMenuToInstance lookup and its mov r4,r0 result are removed.
UI_PROBE_REMOVE_VSM_DLSYM_NEW = bytes.fromhex(
    "00 bf 80 46 00 bf 00 bf 00 bf 00 bf 00 bf"
)
UI_PROBE_REMOVE_VSM_CHECK_OLD = bytes.fromhex("00 28 f6 d0")
UI_PROBE_VIEW_GATE_OLD = bytes.fromhex(
    "39 46 20 46 ff f7 62 eb 00 28 db d0 05 9c 00 2c "
    "d8 d0 01 9f ff f7 44 ff 05 46 00 28 d2 d0 08 ab "
    "00 21 10 22 18 46 ff f7 40 eb 01 46 38 48 28 44 "
    "ff f7 4c eb 00 28 c5 d0 09 9b ab 42 c2 d1"
)
# Safer replacement for the original dladdr(VSM) gate.  It calls the
# existing mtf2_find_module_base() helper at 0x11dc for both modules, keeps
# i_obj.dli_fbase in r7, stores viewUnified2/CautionConfig bases in r4/r5,
# and then continues at the original profile loop (0x137a).  It does not
# branch into the middle of unrelated UI functions.
UI_PROBE_VIEW_GATE_NEW = bytes.fromhex(
    "07 48 78 44 ff f7 4c ff 04 46 00 2c da d0 "
    "05 48 78 44 ff f7 45 ff 05 46 00 2d d3 d0 "
    "01 9f 0e e0 45 50 00 00 ba 4f 00 00 00 00 "
    "00 00 00 00 00 00 00 00 00 00 00 00 00 00 "
    "00 00 00 00 00 00"
)
UI_PROBE_RETURN_TAIL_OLD = bytes.fromhex("5b e7 00 bf")
UI_VSM_STRING_OLD = b"ViewSettingMenuToInstance\x00"
UI_VSM_STRING_NEW = b"b/viewUnified2.so\x00"
UI_CAUTION_SUFFIX = b"/CautionConfig.so"
UI_SOUND_CYCLE_OLD = bytes.fromhex(
    "d2 f8 90 30 01 33 03 f0 03 03 c2 f8 90 30 0b b9 c2 e9 26 33"
)
UI_SOUND_CYCLE_NEW = bytes.fromhex(
    "d2 f8 90 30 01 33 03 2b 04 bf 00 23 c2 e9 26 33 c2 f8 90 30"
)
UI_SOUND_MODE3_PREVIEW_OLD = bytes.fromhex("03 2d 13 d1")
UI_SOUND_MODE3_PREVIEW_NEW = bytes.fromhex("00 bf 13 e0")
UI_SOUND_MODE3_LABEL_BRANCH_OLD = bytes.fromhex("03 2a 08 d1")
UI_SOUND_MODE3_LABEL_BRANCH_NEW = bytes.fromhex("00 bf 08 e0")
UI_SOUND_MODE3_ACTIVE_OLD = bytes.fromhex("03 2a 08 bf 35 21")
UI_SOUND_MODE3_ACTIVE_NEW = bytes.fromhex("00 bf 00 bf 00 bf")
UI_SOUND_IPHONE_LABEL_OLD = "快门: iPhone 快门".encode("utf-8")
UI_SOUND_IPHONE_LABEL_NEW = "快门: 静音".encode("utf-8")
EXPECTED_UI_CHANGED_BYTES = 158


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def fnv32(data):
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value


def make_req(payload, operation):
    padded = bytes(payload)
    while len(padded) % 4:
        padded += b"\0"
    header = struct.pack(
        "<8I", 0x4D544852, 1, operation, len(padded), 1,
        fnv32(padded), 1184, 0,
    )
    return header + padded


def require(condition, message):
    if not condition:
        raise ValueError(message)


def replace_exact(data, old, new, expected_count, label):
    count = data.count(old)
    require(count == expected_count,
            f"{label}: expected {expected_count} exact occurrence(s), found {count}")
    return data.replace(old, new)


def changed_bytes(before, after, expected_count, label):
    require(len(before) == len(after), f"{label}: size changed")
    count = sum(left != right for left, right in zip(before, after))
    require(count == expected_count,
            f"{label}: expected {expected_count} changed byte(s), found {count}")
    return count


def unequal_bytes(before, after):
    require(len(before) == len(after), "byte difference inputs have different sizes")
    return sum(left != right for left, right in zip(before, after))


def patch_ui(data):
    require(len(data) == 35072, f"unexpected UI size: {len(data)}")
    require(data[UI_OP_NEW_FINGERPRINT_OFFSET:UI_OP_NEW_FINGERPRINT_OFFSET + 8] ==
            bytes.fromhex("12 c6 8f e2 6d ca 8c e2"),
            "stock UI op_new fingerprint mismatch")
    require(data[UI_INH_MODE_RVA_OFFSET:UI_INH_MODE_RVA_OFFSET + 4] ==
            bytes.fromhex("14 68 60 00"),
            "stock UI inh_mode RVA mismatch")
    require(data[UI_PROBE_INH_MODE_RVA_OFFSET:
                 UI_PROBE_INH_MODE_RVA_OFFSET + 4] ==
            UI_PROBE_INH_MODE_RVA_OLD,
            "stock UI probe inh_mode RVA literal mismatch")
    require(len(NEW_SOUND_LABEL) <= len(OLD_SOUND_LABEL),
            "replacement sound label does not fit")
    old_label_region = OLD_SOUND_LABEL + b"\0"
    require(data[UI_SOUND_LABEL_OFFSET:UI_SOUND_LABEL_OFFSET + len(old_label_region)] ==
            old_label_region,
            "stock UI sound label mismatch")
    require(data[UI_FIND_BASE_SAVE_SUFFIX_OFFSET:
                 UI_FIND_BASE_SAVE_SUFFIX_OFFSET + len(UI_FIND_BASE_SAVE_SUFFIX_OLD)] ==
            UI_FIND_BASE_SAVE_SUFFIX_OLD,
            "stock UI find-base suffix save mismatch")
    require(data[UI_FIND_BASE_CLEAR_MODE_OFFSET:
                 UI_FIND_BASE_CLEAR_MODE_OFFSET + len(UI_FIND_BASE_CLEAR_MODE_OLD)] ==
            UI_FIND_BASE_CLEAR_MODE_OLD,
            "stock UI find-base open mode mismatch")
    require(data[UI_FIND_BASE_FIXED_LDR_OFFSET:
                 UI_FIND_BASE_FIXED_LDR_OFFSET + len(UI_FIND_BASE_FIXED_LDR_OLD)] ==
            UI_FIND_BASE_FIXED_LDR_OLD,
            "stock UI find-base fixed suffix load mismatch")
    require(data[UI_FIND_BASE_FIXED_ADD_OFFSET:
                 UI_FIND_BASE_FIXED_ADD_OFFSET + len(UI_FIND_BASE_FIXED_ADD_OLD)] ==
            UI_FIND_BASE_FIXED_ADD_OLD,
            "stock UI find-base fixed suffix add mismatch")
    require(data[UI_FIND_BASE_SUFFIX_LENGTH_IMM_OFFSET] == 0x11,
            "stock UI find-base fixed suffix length mismatch")
    require(data[UI_MTF2_WAIT_RELEASE_CLEAR_IT_OFFSET:
                 UI_MTF2_WAIT_RELEASE_CLEAR_IT_OFFSET + 2] ==
            bytes.fromhex("08 bf"),
            "stock UI MTF2 wait-release clear condition mismatch")
    require(data[UI_PROBE_REMOVE_VSM_DLSYM_OFFSET:
                 UI_PROBE_REMOVE_VSM_DLSYM_OFFSET +
                 len(UI_PROBE_REMOVE_VSM_DLSYM_OLD)] ==
            UI_PROBE_REMOVE_VSM_DLSYM_OLD,
            "stock UI VSM dlsym sequence mismatch")
    require(data[UI_PROBE_REMOVE_VSM_CHECK_OFFSET:
                 UI_PROBE_REMOVE_VSM_CHECK_OFFSET +
                 len(UI_PROBE_REMOVE_VSM_CHECK_OLD)] ==
            UI_PROBE_REMOVE_VSM_CHECK_OLD,
            "stock UI VSM null check mismatch")
    require(data[UI_PROBE_VIEW_GATE_OFFSET:
                 UI_PROBE_VIEW_GATE_OFFSET + len(UI_PROBE_VIEW_GATE_OLD)] ==
            UI_PROBE_VIEW_GATE_OLD,
            "stock UI VSM base gate mismatch")
    require(data[UI_PROBE_RETURN_TAIL_OFFSET:
                 UI_PROBE_RETURN_TAIL_OFFSET +
                 len(UI_PROBE_RETURN_TAIL_OLD)] ==
            UI_PROBE_RETURN_TAIL_OLD,
            "stock UI MTF2 return tail mismatch")
    require(data[UI_VSM_STRING_OFFSET:
                 UI_VSM_STRING_OFFSET + len(UI_VSM_STRING_OLD)] ==
            UI_VSM_STRING_OLD,
            "stock UI VSM string mismatch")
    require(data[UI_SOUND_CYCLE_OFFSET:
                 UI_SOUND_CYCLE_OFFSET + len(UI_SOUND_CYCLE_OLD)] ==
            UI_SOUND_CYCLE_OLD,
            "stock UI sound cycle mismatch")
    require(data[UI_SOUND_MODE3_PREVIEW_OFFSET:
                 UI_SOUND_MODE3_PREVIEW_OFFSET +
                 len(UI_SOUND_MODE3_PREVIEW_OLD)] ==
            UI_SOUND_MODE3_PREVIEW_OLD,
            "stock UI sound preview mode-3 branch mismatch")
    require(data[UI_SOUND_MODE3_LABEL_BRANCH_OFFSET:
                 UI_SOUND_MODE3_LABEL_BRANCH_OFFSET +
                 len(UI_SOUND_MODE3_LABEL_BRANCH_OLD)] ==
            UI_SOUND_MODE3_LABEL_BRANCH_OLD,
            "stock UI sound label mode-3 branch mismatch")
    require(data[UI_SOUND_MODE3_ACTIVE_OFFSET:
                 UI_SOUND_MODE3_ACTIVE_OFFSET +
                 len(UI_SOUND_MODE3_ACTIVE_OLD)] ==
            UI_SOUND_MODE3_ACTIVE_OLD,
            "stock UI active sound mode-3 branch mismatch")
    require(data[UI_SOUND_IPHONE_LABEL_OFFSET:
                 UI_SOUND_IPHONE_LABEL_OFFSET +
                 len(UI_SOUND_IPHONE_LABEL_OLD)] ==
            UI_SOUND_IPHONE_LABEL_OLD,
            "stock UI iPhone sound label mismatch")

    patched = bytearray(data)
    patched[UI_OP_NEW_IMM_OFFSET] = 0x6C
    patched[UI_INH_MODE_RVA_OFFSET:UI_INH_MODE_RVA_OFFSET + 4] = \
        struct.pack("<I", EXPECTED_INH_MODE_RVA)
    patched[UI_PROBE_INH_MODE_RVA_OFFSET:
            UI_PROBE_INH_MODE_RVA_OFFSET + 4] = \
        struct.pack("<I", EXPECTED_INH_MODE_RVA)
    new_label_region = NEW_SOUND_LABEL + b"\0" * (len(old_label_region) - len(NEW_SOUND_LABEL))
    patched[UI_SOUND_LABEL_OFFSET:UI_SOUND_LABEL_OFFSET + len(old_label_region)] = \
        new_label_region
    patched[UI_FIND_BASE_SAVE_SUFFIX_OFFSET:
            UI_FIND_BASE_SAVE_SUFFIX_OFFSET + 2] = bytes.fromhex("81 46")
    patched[UI_FIND_BASE_CLEAR_MODE_OFFSET:
            UI_FIND_BASE_CLEAR_MODE_OFFSET + 2] = bytes.fromhex("00 22")
    patched[UI_FIND_BASE_FIXED_LDR_OFFSET:
            UI_FIND_BASE_FIXED_LDR_OFFSET + 4] = bytes.fromhex("00 bf 00 bf")
    patched[UI_FIND_BASE_FIXED_ADD_OFFSET:
            UI_FIND_BASE_FIXED_ADD_OFFSET + 2] = bytes.fromhex("00 bf")
    patched[UI_FIND_BASE_SUFFIX_LENGTH_IMM_OFFSET] = 0x11
    patched[UI_MTF2_WAIT_RELEASE_CLEAR_IT_OFFSET:
            UI_MTF2_WAIT_RELEASE_CLEAR_IT_OFFSET + 2] = bytes.fromhex("00 bf")
    patched[UI_PROBE_REMOVE_VSM_DLSYM_OFFSET:
            UI_PROBE_REMOVE_VSM_DLSYM_OFFSET +
            len(UI_PROBE_REMOVE_VSM_DLSYM_OLD)] = \
        UI_PROBE_REMOVE_VSM_DLSYM_NEW
    patched[UI_PROBE_REMOVE_VSM_CHECK_OFFSET:
            UI_PROBE_REMOVE_VSM_CHECK_OFFSET +
            len(UI_PROBE_REMOVE_VSM_CHECK_OLD)] = bytes.fromhex("00 bf 00 bf")
    gate_bytes = (UI_PROBE_VIEW_GATE_NEW +
                  bytes.fromhex("00 bf") *
                  ((UI_PROBE_CHECK_AFTER_VIEW_OFFSET - UI_PROBE_VIEW_GATE_OFFSET -
                    len(UI_PROBE_VIEW_GATE_NEW)) // 2))
    require(len(gate_bytes) ==
            UI_PROBE_CHECK_AFTER_VIEW_OFFSET - UI_PROBE_VIEW_GATE_OFFSET,
            "MTF2 view gate replacement length mismatch")
    patched[UI_PROBE_VIEW_GATE_OFFSET:UI_PROBE_CHECK_AFTER_VIEW_OFFSET] = gate_bytes
    patched[UI_VSM_STRING_OFFSET:UI_VSM_STRING_OFFSET + len(UI_VSM_STRING_OLD)] = \
        UI_VSM_STRING_NEW + b"\x00" * (len(UI_VSM_STRING_OLD) - len(UI_VSM_STRING_NEW))
    patched[UI_SOUND_CYCLE_OFFSET:
            UI_SOUND_CYCLE_OFFSET + len(UI_SOUND_CYCLE_NEW)] = UI_SOUND_CYCLE_NEW
    patched[UI_SOUND_MODE3_PREVIEW_OFFSET:
            UI_SOUND_MODE3_PREVIEW_OFFSET +
            len(UI_SOUND_MODE3_PREVIEW_NEW)] = UI_SOUND_MODE3_PREVIEW_NEW
    patched[UI_SOUND_MODE3_LABEL_BRANCH_OFFSET:
            UI_SOUND_MODE3_LABEL_BRANCH_OFFSET +
            len(UI_SOUND_MODE3_LABEL_BRANCH_NEW)] = UI_SOUND_MODE3_LABEL_BRANCH_NEW
    patched[UI_SOUND_MODE3_ACTIVE_OFFSET:
            UI_SOUND_MODE3_ACTIVE_OFFSET +
            len(UI_SOUND_MODE3_ACTIVE_NEW)] = UI_SOUND_MODE3_ACTIVE_NEW
    patched[UI_SOUND_IPHONE_LABEL_OFFSET:
            UI_SOUND_IPHONE_LABEL_OFFSET + len(UI_SOUND_IPHONE_LABEL_OLD)] = \
        UI_SOUND_IPHONE_LABEL_NEW + b"\x00" * (
            len(UI_SOUND_IPHONE_LABEL_OLD) - len(UI_SOUND_IPHONE_LABEL_NEW))
    stage_diag = os.environ.get("A6400_MTF2_STAGE_DIAG", "0")
    if stage_diag == "1":
        for offset, replacement in UI_STAGE_DIAG_PATCHES.items():
            patched[offset:offset + len(replacement)] = replacement
    elif stage_diag == "err":
        for offset, replacement in UI_STAGE_DIAG_ERR_PATCHES.items():
            patched[offset:offset + len(replacement)] = replacement
    elif stage_diag == "press":
        for offset, replacement in UI_PRESS_DISPATCH_PATCHES.items():
            patched[offset:offset + len(replacement)] = replacement
    require(patched[UI_OP_NEW_FINGERPRINT_OFFSET:UI_OP_NEW_FINGERPRINT_OFFSET + 8] ==
            bytes.fromhex("12 c6 8f e2 6c ca 8c e2"),
            "patched UI op_new fingerprint mismatch")
    require(patched[UI_INH_MODE_RVA_OFFSET:UI_INH_MODE_RVA_OFFSET + 4] ==
            bytes.fromhex("8c 68 60 00"),
            "patched UI inh_mode RVA mismatch")
    require(patched[UI_PROBE_INH_MODE_RVA_OFFSET:
                    UI_PROBE_INH_MODE_RVA_OFFSET + 4] ==
            struct.pack("<I", EXPECTED_INH_MODE_RVA),
            "patched UI probe inh_mode RVA mismatch")
    require(struct.unpack_from("<I", patched, UI_INH_MODE_RVA_OFFSET)[0] ==
            struct.unpack_from("<I", patched,
                               UI_PROBE_INH_MODE_RVA_OFFSET)[0] ==
            EXPECTED_INH_MODE_RVA,
            "patched UI probe/profile inh_mode RVA disagree")
    require(patched[UI_SOUND_LABEL_OFFSET:UI_SOUND_LABEL_OFFSET + len(new_label_region)] ==
            new_label_region,
            "patched UI sound label mismatch")
    require(patched[UI_FIND_BASE_SAVE_SUFFIX_OFFSET:
                    UI_FIND_BASE_SAVE_SUFFIX_OFFSET + 2] ==
            bytes.fromhex("81 46"),
            "patched UI generic find-base suffix save mismatch")
    require(patched[UI_FIND_BASE_SUFFIX_LENGTH_IMM_OFFSET] == 0x11,
            "patched UI find-base fixed suffix length mismatch")
    require(patched[UI_MTF2_WAIT_RELEASE_CLEAR_IT_OFFSET:
                    UI_MTF2_WAIT_RELEASE_CLEAR_IT_OFFSET + 2] ==
            bytes.fromhex("00 bf"),
            "patched UI MTF2 wait-release clear condition mismatch")
    expected_gate = bytearray(gate_bytes)
    if stage_diag == "err":
        stub = UI_STAGE_DIAG_ERR_PATCHES[0x1364]
        stub_offset = 0x1364 - UI_PROBE_VIEW_GATE_OFFSET
        expected_gate[stub_offset:stub_offset + len(stub)] = stub
    require(patched[UI_PROBE_VIEW_GATE_OFFSET:
                    UI_PROBE_CHECK_AFTER_VIEW_OFFSET] ==
            bytes(expected_gate),
            "patched UI view-base gate mismatch")
    lookup_target = (
        struct.unpack_from("<I", patched,
                           UI_LOOKUP_SYMBOL_LITERAL_OFFSET)[0] +
        UI_LOOKUP_SYMBOL_PC_OFFSET
    )
    ishit_target = (
        struct.unpack_from("<I", patched,
                           UI_ISHIT_SYMBOL_LITERAL_OFFSET)[0] +
        UI_ISHIT_SYMBOL_PC_OFFSET
    )
    require(lookup_target == UI_LOOKUP_STRING_OFFSET,
            "patched UI getWidget PC target mismatch")
    require(ishit_target == UI_ISHIT_STRING_OFFSET,
            "patched UI isHit PC target mismatch")
    view_suffix_target = (
        struct.unpack_from("<I", patched,
                           UI_PROBE_VIEW_SUFFIX_LITERAL_OFFSET)[0] +
        UI_PROBE_VIEW_SUFFIX_PC_OFFSET
    )
    require(view_suffix_target == UI_VSM_STRING_OFFSET,
            "patched UI view suffix PC target mismatch")
    caution_suffix_target = (
        struct.unpack_from("<I", patched,
                           UI_PROBE_CAUTION_SUFFIX_LITERAL_OFFSET)[0] +
        UI_PROBE_CAUTION_SUFFIX_PC_OFFSET
    )
    require(caution_suffix_target == UI_CAUTION_STRING_OFFSET,
            "patched UI CautionConfig suffix PC target mismatch")
    require(bytes.fromhex("01 f0 80 b9") not in gate_bytes,
            "patched UI view-base gate contains the unsafe 0x265c branch")
    require(patched[UI_PROBE_REMOVE_VSM_DLSYM_OFFSET + 2:
                    UI_PROBE_REMOVE_VSM_DLSYM_OFFSET + 4] ==
            bytes.fromhex("80 46"),
            "patched UI Widget::isHit register save was removed")
    require(patched[UI_PROBE_RETURN_TAIL_OFFSET:
                    UI_PROBE_RETURN_TAIL_OFFSET +
                    len(UI_PROBE_RETURN_TAIL_OLD)] ==
            UI_PROBE_RETURN_TAIL_OLD,
            "patched UI MTF2 return tail changed")
    require(patched[UI_VSM_STRING_OFFSET:
                    UI_VSM_STRING_OFFSET + len(UI_VSM_STRING_NEW)] ==
            UI_VSM_STRING_NEW,
            "patched UI view suffix mismatch")
    require(UI_VSM_STRING_NEW == b"b/viewUnified2.so\x00" and
            UI_CAUTION_SUFFIX == b"/CautionConfig.so" and
            len(UI_VSM_STRING_NEW) - 1 == 17 and
            len(UI_CAUTION_SUFFIX) == 17,
            "patched UI module suffix lengths disagree")
    require(patched[UI_SOUND_CYCLE_OFFSET:
                    UI_SOUND_CYCLE_OFFSET + len(UI_SOUND_CYCLE_NEW)] ==
            UI_SOUND_CYCLE_NEW,
            "patched UI sound cycle mismatch")
    require(patched[UI_SOUND_MODE3_PREVIEW_OFFSET:
                    UI_SOUND_MODE3_PREVIEW_OFFSET +
                    len(UI_SOUND_MODE3_PREVIEW_NEW)] ==
            UI_SOUND_MODE3_PREVIEW_NEW,
            "patched UI sound preview mode-3 branch mismatch")
    require(patched[UI_SOUND_MODE3_LABEL_BRANCH_OFFSET:
                    UI_SOUND_MODE3_LABEL_BRANCH_OFFSET +
                    len(UI_SOUND_MODE3_LABEL_BRANCH_NEW)] ==
            UI_SOUND_MODE3_LABEL_BRANCH_NEW,
            "patched UI sound label mode-3 branch mismatch")
    require(patched[UI_SOUND_MODE3_ACTIVE_OFFSET:
                    UI_SOUND_MODE3_ACTIVE_OFFSET +
                    len(UI_SOUND_MODE3_ACTIVE_NEW)] ==
            UI_SOUND_MODE3_ACTIVE_NEW,
            "patched UI active sound mode-3 branch mismatch")
    require(UI_SOUND_IPHONE_LABEL_OLD not in patched,
            "patched UI still contains the iPhone sound label")
    return bytes(patched)


def read_stock_entries(tar_path, original_manifest):
    with tarfile.open(tar_path, "r:gz") as archive:
        members = {member.name: member for member in archive.getmembers()}
        require(len(members) == len(archive.getmembers()),
                "duplicate entry name in stock bundle")
        entries = {}
        for row in original_manifest["artifacts"]:
            dest = row["dest"]
            require(dest in members, f"missing stock bundle artifact: {dest}")
            member = members[dest]
            require(member.isfile() and "/" not in dest,
                    f"unsafe or non-regular stock artifact: {dest}")
            data = archive.extractfile(member).read()
            require(sha256(data) == row["sha256"],
                    f"stock artifact SHA-256 mismatch: {dest}")
            entries[dest] = data
    return entries


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def build(source_package, output):
    source_package = source_package.resolve()
    output = output.absolute()
    source_manifest_path = source_package / "manifest.json"
    source_tar_path = source_package / "persistent" / "a6400-film-boot-v15.tar"
    charo_override = os.environ.get("A6400_CHARO_INPUT_DIR", "").strip()
    charo_dir = (Path(charo_override).resolve() if charo_override
                 else source_package / "persistent")
    require(source_manifest_path.is_file(), "source manifest missing")
    require(source_tar_path.is_file(), "source bundle missing")
    require(charo_dir.is_dir(), "source persistent directory missing")
    require(not output.exists() and not output.is_symlink(),
            "output directory already exists")

    original_manifest = json.loads(source_manifest_path.read_text())
    require(original_manifest.get("package_id") == "161584cf85751f77",
            "source is not the reviewed 4.3 SC 3-sound package")
    require(original_manifest.get("module_pins", {}).get("ui_rva") == "0x18928",
            "unexpected UI ABI RVA")
    require(original_manifest.get("module_pins", {}).get("ui_bytes") == 1120,
            "unexpected UI ABI size")

    entries = read_stock_entries(source_tar_path, original_manifest)
    for required in (UI_NAME, MENU_NAME, SCRIPT_NAME, STOP_NAME, DAEMON_NAME):
        require(required in entries, f"missing required artifact: {required}")

    original_ui = entries[UI_NAME]
    original_ui_fnv = fnv32(original_ui)
    original_menu = entries[MENU_NAME]
    original_menu_fnv = fnv32(original_menu)
    original_script = entries[SCRIPT_NAME]
    original_script_fnv = fnv32(original_script)
    hook_mode = os.environ.get("A6400_MTF2_STAGE_DIAG", "0") == "hook"
    hook_module = None
    if hook_mode:
        hook_path = Path(os.environ.get("A6400_MTF2_HOOK_MODULE", ""))
        payload_path = Path(os.environ.get("A6400_MTF2_HOOK_PAYLOAD", ""))
        require(hook_path.is_file(), f"missing MTF2 hook module: {hook_path}")
        require(payload_path.is_file(), f"missing MTF2 hook payload: {payload_path}")
        hook_module = hook_path.read_bytes()
        hook_payload = payload_path.read_bytes()
        require(hook_module.startswith(b"\x7fELF"), "MTF2 hook module is not ELF")
        require(0 < len(hook_payload) <= 2296 and len(hook_payload) % 4 == 0,
                "MTF2 hook payload size is invalid")
        entries[HOOK_NAME] = hook_module
        entries[CHECK_NAME] = make_req(hook_payload, 0)
        entries[INSTALL_NAME] = make_req(hook_payload, 1)
        entries[REMOVE_NAME] = make_req(hook_payload, 2)

    require(original_ui_fnv == 0x400EA3B9, "unexpected stock UI FNV")
    require(original_menu_fnv == 0xAB2816A7, "unexpected stock menu FNV")
    require(original_script_fnv == 0xCEDEBD4C, "unexpected stock RAM script FNV")

    patched_ui = patch_ui(original_ui)
    patched_ui_fnv = fnv32(patched_ui)
    patched_ui_sha = sha256(patched_ui)

    patched_menu = replace_exact(
        original_menu,
        struct.pack("<I", original_ui_fnv),
        struct.pack("<I", patched_ui_fnv),
        1,
        "menu reader UI FNV",
    )
    patched_menu_sha = sha256(patched_menu)
    patched_menu_fnv = fnv32(patched_menu)

    patched_stop = replace_exact(
        entries[STOP_NAME],
        struct.pack("<I", original_ui_fnv),
        struct.pack("<I", patched_ui_fnv),
        2,
        "UI stop tool UI FNV",
    )

    patched_script = replace_exact(
        original_script,
        sha256(original_menu).encode("ascii"),
        patched_menu_sha.encode("ascii"),
        1,
        "RAM script settings SHA",
    )
    patched_script_sha = sha256(patched_script)
    patched_script_fnv = fnv32(patched_script)

    patched_daemon = replace_exact(
        entries[DAEMON_NAME],
        struct.pack("<I", original_menu_fnv),
        struct.pack("<I", patched_menu_fnv),
        2,
        "capture daemon settings FNV",
    )
    patched_daemon = replace_exact(
        patched_daemon,
        struct.pack("<I", original_script_fnv),
        struct.pack("<I", patched_script_fnv),
        1,
        "capture daemon script FNV",
    )
    patched_daemon_sha = sha256(patched_daemon)

    patched = dict(entries)
    patched.update({
        UI_NAME: patched_ui,
        MENU_NAME: patched_menu,
        SCRIPT_NAME: patched_script,
        STOP_NAME: patched_stop,
        DAEMON_NAME: patched_daemon,
    })

    stage_diag = os.environ.get("A6400_MTF2_STAGE_DIAG", "0")
    stage_patches = (UI_STAGE_DIAG_PATCHES if stage_diag == "1" else
                     UI_STAGE_DIAG_ERR_PATCHES if stage_diag == "err" else
                     UI_PRESS_DISPATCH_PATCHES if stage_diag == "press" else {})
    expected_ui_changes = EXPECTED_UI_CHANGED_BYTES + sum(
        len(value) for value in stage_patches.values())
    if stage_diag == "err":
        expected_ui_changes = 160
    elif stage_diag == "press":
        expected_ui_changes = 163
    changed = {
        "ui": changed_bytes(
            original_ui, patched_ui, expected_ui_changes, "UI"),
        "menu_job": changed_bytes(
            original_menu, patched_menu,
            unequal_bytes(struct.pack("<I", original_ui_fnv),
                          struct.pack("<I", patched_ui_fnv)),
            "menu reader"),
        "ui_stop": changed_bytes(
            entries[STOP_NAME], patched_stop,
            2 * unequal_bytes(struct.pack("<I", original_ui_fnv),
                              struct.pack("<I", patched_ui_fnv)),
            "UI stop tool"),
        "ram_script": changed_bytes(
            original_script, patched_script,
            unequal_bytes(sha256(original_menu).encode("ascii"),
                          patched_menu_sha.encode("ascii")),
            "RAM script"),
        "capture_daemon": changed_bytes(
            entries[DAEMON_NAME], patched_daemon,
            2 * unequal_bytes(struct.pack("<I", original_menu_fnv),
                              struct.pack("<I", patched_menu_fnv)) +
            unequal_bytes(struct.pack("<I", original_script_fnv),
                          struct.pack("<I", patched_script_fnv)),
            "capture daemon"),
    }

    stale_checks = [
        ("UI FNV", struct.pack("<I", original_ui_fnv), patched),
        ("menu FNV", struct.pack("<I", original_menu_fnv), patched),
        ("RAM script SHA", sha256(original_menu).encode("ascii"), patched),
        ("RAM script FNV", struct.pack("<I", original_script_fnv), patched),
    ]
    for label, token, items in stale_checks:
        stale = [name for name, data in items.items() if token in data]
        require(not stale, f"stale {label} remains in: {', '.join(sorted(stale))}")

    require(b"__NATIVE_SHA__" not in patched_script and
            b"__WORKER_SHA__" not in patched_script and
            b"__SETTINGS_SHA__" not in patched_script,
            "RAM script has unfilled placeholders")

    output.parent.mkdir(parents=True, exist_ok=True)
    staging = output.parent / (output.name + "-inputs")
    require(not staging.exists() and not staging.is_symlink(),
            "input staging directory already exists")
    staging.mkdir()
    for name, data in patched.items():
        (staging / name).write_bytes(data)

    pins = json.loads(json.dumps(original_manifest["module_pins"]))
    pins.update({
        "bytes": len(patched_ui),
        "fnv": f"{patched_ui_fnv:08x}",
        "sha256": patched_ui_sha,
    })
    capture_pins = json.loads(json.dumps(original_manifest["capture_pins"]))
    capture_pins.update({
        "daemon_bytes": len(patched_daemon),
        "daemon_sha256": patched_daemon_sha,
        "script": {
            **capture_pins["script"],
            "bytes": len(patched_script),
            "fnv": f"{patched_script_fnv:08x}",
            "sha256": patched_script_sha,
            "source": str((staging / SCRIPT_NAME).resolve()),
        },
        "settings": {
            **capture_pins["settings"],
            "bytes": len(patched_menu),
            "fnv": f"{patched_menu_fnv:08x}",
            "sha256": patched_menu_sha,
            "source": str((staging / MENU_NAME).resolve()),
        },
    })
    (staging / "pinned-ui.json").write_text(
        json.dumps(pins, indent=2, sort_keys=True) + "\n")
    (staging / "pinned-inputs.json").write_text(
        json.dumps(capture_pins, indent=2, sort_keys=True) + "\n")

    artifacts = []
    for row in original_manifest["artifacts"]:
        role = row["role"]
        dest = row["dest"]
        data = patched[dest]
        artifacts.append({
            "role": role,
            "file": str((staging / dest).resolve()),
            "dest": dest,
            "sha256": sha256(data),
        })
    if hook_mode:
        artifacts.append({
            "role": "mtf2_hook",
            "file": str((staging / HOOK_NAME).resolve()),
            "dest": HOOK_NAME,
            "sha256": sha256(hook_module),
        })
    spec = {
        "schema": 1,
        "default_enabled": False,
        "capture_persistent": True,
        "artifacts": artifacts,
        "menu_pins_file": str((staging / "pinned-ui.json").resolve()),
        "capture_pins_file": str((staging / "pinned-inputs.json").resolve()),
    }
    spec_path = staging / "artifacts.json"
    spec_path.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n")

    old_charo_dir = os.environ.get("A6400_CHARO_DIR")
    os.environ["A6400_CHARO_DIR"] = str(charo_dir.resolve())
    try:
        local_package.build(spec_path, output)
    finally:
        if old_charo_dir is None:
            os.environ.pop("A6400_CHARO_DIR", None)
        else:
            os.environ["A6400_CHARO_DIR"] = old_charo_dir

    built_manifest = json.loads((output / "manifest.json").read_text())
    require(built_manifest["module_pins"]["sha256"] == patched_ui_sha,
            "built package UI SHA mismatch")
    require(built_manifest["capture_pins"]["settings"]["sha256"] == patched_menu_sha,
            "built package menu SHA mismatch")
    require(built_manifest["capture_pins"]["script"]["sha256"] == patched_script_sha,
            "built package RAM script SHA mismatch")
    require(built_manifest["capture_pins"]["daemon_sha256"] == patched_daemon_sha,
            "built package daemon SHA mismatch")
    package_bytes = sum(path.stat().st_size for path in output.rglob("*") if path.is_file())
    require(package_bytes <= 262144,
            f"package exceeds the 256 KiB camera-side budget: {package_bytes}")

    with tarfile.open(output / "persistent" / "a6400-film-boot-v15.tar", "r:gz") as archive:
        built = {member.name: archive.extractfile(member).read()
                 for member in archive.getmembers() if member.isfile()}
    for row in artifacts:
        dest = row["dest"]
        require(built[dest] == patched[dest],
                f"built bundle artifact mismatch: {dest}")

    report = {
        "source_package": str(source_package),
        "source_package_id": original_manifest["package_id"],
        "output_package": str(output),
        "output_package_id": built_manifest["package_id"],
        "package_bytes": package_bytes,
        "package_limit_bytes": 262144,
        "method": "minimal existing-binary patch; no camera ELF rebuild",
        "ui": {
            "sha256": patched_ui_sha,
            "fnv": f"{patched_ui_fnv:08x}",
            "op_new_fingerprint_offset": f"0x{UI_OP_NEW_FINGERPRINT_OFFSET:x}",
            "op_new_immediate_offset": f"0x{UI_OP_NEW_IMM_OFFSET:x}",
            "op_new_byte": "6d -> 6c",
            "inh_mode_rva_offset": f"0x{UI_INH_MODE_RVA_OFFSET:x}",
            "probe_inh_mode_rva_offset": f"0x{UI_PROBE_INH_MODE_RVA_OFFSET:x}",
            "mtf2_wait_release_clear_it_offset":
                f"0x{UI_MTF2_WAIT_RELEASE_CLEAR_IT_OFFSET:x}",
            "inh_mode_rva": "0x606814 -> 0x60688c",
            "sound_label_offset": f"0x{UI_SOUND_LABEL_OFFSET:x}",
            "sound_label": "快门: 日文 Charo -> 快门: Ciallo~",
            "sound_modes": "silent / Ciallo~ / Bling Bling-or-SD custom",
            "removed_sound_mode": "legacy mode 3 is forced silent; iPhone label removed",
            "view_base_resolution": (
                "remove RTLD_DEFAULT ViewSettingMenuToInstance lookup; "
                "scan /proc/self/maps for viewUnified2.so"
            ),
            "find_base_suffix_save_offset": f"0x{UI_FIND_BASE_SAVE_SUFFIX_OFFSET:x}",
            "find_base_suffix_length_imm_offset":
                f"0x{UI_FIND_BASE_SUFFIX_LENGTH_IMM_OFFSET:x}",
            "view_gate_offset": f"0x{UI_PROBE_VIEW_GATE_OFFSET:x}",
            "view_gate_end_offset": f"0x{UI_PROBE_CHECK_AFTER_VIEW_OFFSET:x}",
            "module_suffix_length": 17,
            "stage_diagnostic": stage_diag,
            "hook_runtime_dispatch_shutdown": stage_diag == "hook",
            "view_base_resolution_helper": "0x11dc",
            "lookup_symbol_pc_target": f"0x{UI_LOOKUP_STRING_OFFSET:x}",
            "ishit_symbol_pc_target": f"0x{UI_ISHIT_STRING_OFFSET:x}",
            "view_suffix_pc_target": f"0x{UI_VSM_STRING_OFFSET:x}",
            "caution_suffix_pc_target": f"0x{UI_CAUTION_STRING_OFFSET:x}",
            "is_hit_register_save_offset": "0x12f2",
            "is_hit_instruction_preserved": "80 46 (mov r8,r0)",
            "return_tail_offset": f"0x{UI_PROBE_RETURN_TAIL_OFFSET:x}",
            "return_tail": "5b e7 00 bf (unchanged stock epilogue branch)",
        },
        "menu_job": {"sha256": patched_menu_sha, "fnv": f"{patched_menu_fnv:08x}"},
        "ram_script": {"sha256": patched_script_sha, "fnv": f"{patched_script_fnv:08x}"},
        "daemon": {"sha256": patched_daemon_sha},
        "changed_bytes": changed,
    }
    write_json(output.parent / "mtf2-cn-patch-report.json", report)
    print(json.dumps(report, indent=2, sort_keys=True))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source_package",
                        help="stock 4.3 SC local-boot-package directory")
    parser.add_argument("output",
                        help="new output package directory; must not exist")
    args = parser.parse_args()
    try:
        build(Path(args.source_package), Path(args.output))
    except (KeyError, OSError, tarfile.TarError, ValueError) as error:
        print("A6400_MTF2_CN_PATCH_FAIL " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
