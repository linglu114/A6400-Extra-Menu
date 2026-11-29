#!/usr/bin/env python3
"""Host-side checks for the A6400 read-only InputService probe."""

from __future__ import annotations

import hashlib
import json
import struct
import tarfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PROBE = ROOT / "camera" / "mtf2_input_probe.c"
TOUCH = ROOT / "camera" / "mtf2_native_touch.h"
HOOK = ROOT / "camera" / "mtf2_hook_module.c"
MONITOR = ROOT / "tools" / "a6400_mtf2_status_monitor.c"
BUILD = ROOT / "host-tests" / "build_mtf2_input_probe.sh"
FIRMWARE = Path(
    r"D:\Data\Firmware\Sony\ILCE-6400\v2.00\unpacked-fwtool"
    r"\extracted-fs\lib\libObj.so"
)
HOOK_OUTPUT = (
    ROOT
    / "artifacts"
    / "build"
    / "20261127-v55-input-probe"
    / "hook-build-r9"
    / "a6400-mtf2-hook.so"
)
MONITOR_OUTPUT = (
    ROOT
    / "artifacts"
    / "build"
    / "20261127-v55-input-probe"
    / "hook-build-r10"
    / "a6400-mtf2-status-monitor.elf"
)
PACKAGE = (
    ROOT
    / "artifacts"
    / "build"
    / "20261127-v55-input-probe"
    / "candidate-r4"
)
BASELINE = (
    ROOT
    / "artifacts"
    / "build"
    / "20261127-v50-derived-setting-node"
    / "candidate-r1"
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Mtf2InputProbeTests(unittest.TestCase):
    def test_probe_is_observation_only(self) -> None:
        source = PROBE.read_text(encoding="utf-8")
        for needle in (
            "a6400_mtf2_input_probe_install",
            "record_input_event",
            "call_original_callback_panel(arg0, event)",
            "call_original_create_event(instance, event_id,",
            "call_original_push_filter_event(instance, event)",
            "CALLBACK_GUARD_LITERAL_OFFSET 0xb8u",
            "build_callback_trampoline",
            "memcpy(code + 6u, load_r6_literal, sizeof(load_r6_literal))",
            "memcpy(code + 16u, &r6_literal, sizeof(r6_literal))",
            "INPUT_CALLBACK_PANEL_RVA 0x003d2aa0u",
            "INPUT_CREATE_EVENT_RVA   0x003cf94au",
            "INPUT_PUSH_FILTER_RVA    0x003d1678u",
        ):
            self.assertIn(needle, source)
        self.assertNotIn("EventManager", source)
        self.assertNotIn("mtf2_push_async_event", source)
        self.assertNotIn("confirm_popup", source)
        self.assertNotIn("setItemSelected", source)

    def test_observation_build_blocks_third_layer_mutation(self) -> None:
        touch = TOUCH.read_text(encoding="utf-8")
        marker = touch.index("#ifdef A6400_MTF2_INPUT_PROBE_ONLY")
        observation = touch[marker:touch.index("#else", marker)]
        self.assertIn("return MTF2_ACT_POPUP_SELECT", observation)
        for forbidden in (
            "set_item_selected_by_index",
            "set_popup_row",
            "apply_popup",
            "mtf2_push_async_event",
            "confirm_popup",
            "cancel_popup",
        ):
            self.assertNotIn(forbidden, observation)
        hook = HOOK.read_text(encoding="utf-8")
        self.assertIn("#ifdef A6400_MTF2_INPUT_PROBE_ONLY", hook)
        self.assertIn("a6400_mtf2_input_probe_install(hook_ctx.obj_base)",
                      hook)

    def test_official_firmware_prologues_match(self) -> None:
        if not FIRMWARE.is_file():
            self.skipTest("official A6400 v2.00 libObj.so is not present")
        data = FIRMWARE.read_bytes()
        rows = (
            (0x003D2AA0, "2de9f0470d462c4e00af2c4c"),
            (0x003CF94A, "f8b5102000af0e4615462ef5"),
            (0x003D1678, "f0b583b000af064619487960"),
        )
        for address, expected_hex in rows:
            self.assertEqual(
                data[address:address + 12],
                bytes.fromhex(expected_hex),
                f"prologue mismatch at 0x{address:08x}",
            )

    def test_callback_trampoline_relocates_guard_literal(self) -> None:
        source = PROBE.read_text(encoding="utf-8")
        self.assertIn("CALLBACK_GUARD_LITERAL_OFFSET 0xb8u", source)
        self.assertIn("0x02,0x4e", source)
        self.assertIn("memcpy(code + 6u, load_r6_literal",
                      source)
        self.assertIn("memcpy(code + 16u, &r6_literal",
                      source)
        patch = source[source.index("static int patch_entry"):]
        patch = patch[:patch.index("static void restore_entry")]
        restore_tail = patch[patch.index(
            "if (protect_code(target, size, PROT_READ | PROT_EXEC)) {"
        ):]
        self.assertIn("memcpy(target, saved, size);", restore_tail)
        self.assertIn("return 4;", restore_tail)
        # Thumb LDR r6,[pc,#8] at code+6 reads (align(code+10,4)+8),
        # which is code+16 where the copied firmware literal is written.
        instruction_offset = 6
        pc = (instruction_offset + 4) & ~3
        literal_offset = pc + 8
        self.assertEqual(literal_offset, 16)

    def test_create_event_detour_literal_is_word_aligned(self) -> None:
        source = PROBE.read_text(encoding="utf-8")
        self.assertIn(
            "0xdf,0xf8,0x04,0xf0, 0x00,0xbf, 0,0,0,0",
            source,
        )
        self.assertNotIn("0xdf,0xf8,0x02,0xf0", source)

    def test_freeze_probe_creates_output_parent(self) -> None:
        tool = (ROOT / "tools" / "a6400_ui_freeze_probe.py").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "out.parent.mkdir(parents=True, exist_ok=True)",
            tool,
        )
        self.assertIn('"--command-timeout"', tool)
        self.assertIn("timeout=args.command_timeout", tool)
    def test_diagnostic_abi_and_monitor_layout_match(self) -> None:
        source = PROBE.read_text(encoding="utf-8")
        monitor = MONITOR.read_text(encoding="utf-8")
        self.assertIn("sizeof(struct input_probe_event) == 40u", source)
        self.assertIn("sizeof(struct input_probe_diag) == 2600u", source)
        self.assertIn("#define INPUT_RING_OFFSET   40u", monitor)
        self.assertIn("#define INPUT_EVENT_BYTES   40u", monitor)
        self.assertIn("MTF2_INPUT_EVENT ordinal=", monitor)

    def test_build_links_probe_and_monitor_against_old_libc(self) -> None:
        script = BUILD.read_text(encoding="utf-8")
        for needle in (
            "-DA6400_MTF2_INPUT_PROBE_ONLY=1",
            '"$OUT/mtf2_input_probe.o"',
            '"$OUT/status_monitor.o" "$OUT/libc_compat_old.o"',
            "-Wl,--dynamic-linker,/lib/ld-linux.so.3",
            '"$LIBS/libc-2.11.2.so"',
        ):
            self.assertIn(needle, script)
        self.assertNotIn("libc.so.6\"", script)
        legacy = (ROOT / "host-tests" / "build_mtf2_hook_only.sh").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("A6400_MTF2_INPUT_PROBE_ONLY", legacy)
        self.assertNotIn("mtf2_input_probe", legacy)

    def test_monitor_does_not_overwrite_prior_failure_logs(self) -> None:
        monitor = MONITOR.read_text(encoding="utf-8")
        self.assertIn('fopen(LOG_PATH, "a")', monitor)
        self.assertNotIn('fopen(LOG_PATH, "w")', monitor)

    def test_built_hook_exports_probe_symbols(self) -> None:
        if not HOOK_OUTPUT.is_file():
            self.skipTest("v55 hook build r9 is not present")
        data = HOOK_OUTPUT.read_bytes()
        self.assertTrue(data.startswith(b"\x7fELF"))
        self.assertIn(b"a6400_mtf2_input_probe_install\0", data)
        self.assertIn(b"a6400_mtf2_input_diag_v1\0", data)
        for rva in (0x003D2AA0, 0x003CF94A, 0x003D1678):
            self.assertIn(struct.pack("<I", rva), data)
        self.assertEqual(
            digest(HOOK_OUTPUT),
            "dda8460d5ee720a5622c656942bdda7ed2f4f1d6747fd9a6a9f8bc59ad5e7cd0",
        )

    def test_monitor_uses_camera_dynamic_linker(self) -> None:
        if not MONITOR_OUTPUT.is_file():
            self.skipTest("v55 monitor build r10 is not present")
        data = MONITOR_OUTPUT.read_bytes()
        self.assertIn(b"/lib/ld-linux.so.3\0", data)
        self.assertNotIn(b"/lib/ld-linux-armhf.so.3\0", data)
        self.assertEqual(
            digest(MONITOR_OUTPUT),
            "4ca4f5d5c807d2e4e881a5a3edc535011eb0ef1ee1896f94f97ad2cf68f5d5bb",
        )

    def test_candidate_repack_changes_only_hook_and_pins(self) -> None:
        if not PACKAGE.is_dir() or not BASELINE.is_dir():
            self.skipTest("v55 candidate-r4 or v50 baseline is missing")
        manifest = json.loads((PACKAGE / "manifest.json").read_text(
            encoding="utf-8"
        ))
        record = json.loads((PACKAGE / "BUILD-RECORD.json").read_text(
            encoding="utf-8"
        ))
        self.assertEqual(manifest["package_id"], "e50c2ecd4b600556")
        self.assertEqual(record["package_id"], manifest["package_id"])
        self.assertIn(
            record["deployment_status"],
            {"NOT_DEPLOYED", "INSTALLED_PENDING_MANUAL_COLD_BOOT"},
        )
        audit = record["host_verification"]["independent_audit"]
        self.assertIn(
            audit["status"],
            {"PASS_WITH_LIMITATIONS", "pending_fresh_monitor_r10_audit"},
        )
        report = audit.get("report") or audit.get("previous_report")
        self.assertTrue(
            (ROOT / report).is_file(),
            report,
        )
        for row in manifest["files"]:
            path = PACKAGE / row["path"]
            self.assertTrue(path.is_file(), path)
            self.assertEqual(path.stat().st_size, row["bytes"])
            self.assertEqual(digest(path), row["sha256"])

        tar_name = "a6400-film-boot-v15.tar"
        with tarfile.open(BASELINE / "persistent" / tar_name, "r:*") as before:
            before_files = {
                member.name: before.extractfile(member).read()
                for member in before.getmembers()
                if member.isfile()
            }
        with tarfile.open(PACKAGE / "persistent" / tar_name, "r:*") as after:
            after_files = {
                member.name: after.extractfile(member).read()
                for member in after.getmembers()
                if member.isfile()
            }
        self.assertEqual(set(before_files), set(after_files))
        self.assertEqual(
            {
                name
                for name, data in before_files.items()
                if after_files[name] != data
            },
            {"a6400-mtf2-hook.so", "prepare.sh", "runtime-start.sh"},
        )
        self.assertEqual(
            hashlib.sha256(
                after_files["a6400-film-ui-v3-persist.so"]
            ).hexdigest(),
            "b2035a07b61177375c319e8e80a9710557618d6f9ce8f96e4b7248839b4be1de",
        )
        hook = after_files["a6400-mtf2-hook.so"]
        self.assertEqual(hashlib.sha256(hook).hexdigest(), digest(HOOK_OUTPUT))
        self.assertIn(b"a6400_mtf2_input_diag_v1\0", hook)
        self.assertNotIn("a6400-mtf2-status-monitor.elf", after_files)


if __name__ == "__main__":
    unittest.main(verbosity=2)
