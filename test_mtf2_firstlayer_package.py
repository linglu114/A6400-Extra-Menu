#!/usr/bin/env python3
"""Regression checks for the v42 first-layer ViewGlobalMenu dispatch package."""

import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tarfile
import unittest


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "camera" / "mtf2_native_touch.h"
DEFAULT_PACKAGE = (
    ROOT
    / "artifacts"
    / "build"
    / "20261127-v46-global-instance-hit"
    / "candidate-r2"
)
PACKAGE = Path(os.environ.get("A6400_MTF2_PACKAGE", str(DEFAULT_PACKAGE)))
BASELINE = ROOT / "artifacts" / "build" / "20261126-v41-v36-live-root-vtbl-ab9400"
FIRMWARE_DEFAULT = (
    r"D:\Data\Firmware\Sony\ILCE-6400\v2.00\unpacked-fwtool"
    r"\extracted-fs\lib\viewUnified2.so"
)


def default_firmware():
    configured = os.environ.get("A6400_VIEWUNIFIED2")
    if configured:
        return Path(configured)
    if os.name != "nt" and FIRMWARE_DEFAULT[1] == ":":
        drive = FIRMWARE_DEFAULT[0].lower()
        return Path("/mnt") / drive / FIRMWARE_DEFAULT[3:].replace("\\", "/")
    return Path(FIRMWARE_DEFAULT)


FIRMWARE = default_firmware()

EXPECTED_CATEGORY_IDS = [
    0x57AD462E,
    0xCC48462E,
    0x40E3462E,
    0xB57E462E,
    0x2A19462E,
    0x9EB4462E,
]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FirstLayerPackageTests(unittest.TestCase):
    def test_source_keeps_second_layer_and_adds_guarded_global_path(self):
        source = SOURCE.read_text(encoding="utf-8")
        for needle in (
            "MTF2_ACT_GLOBAL_CATEGORY",
            "0x008e1458u, 0x008e15bcu, 0x008e0ff8u",
            "0x000949790u, 0x001f9d0au, 0x001f9930u, 0x001f98f4u",
            "0x005a2a1cu",
            "_ZN8ViewBase9getWidgetEj",
            "mtf2_find_registered_view(",
            "mtf2_scan_global_hit(",
            "mtf2_dispatch_global_menu(",
            "global_view_cache",
            "ctx->global_view_cache = 0u",
            "registered != first",
            "diag_global_candidates",
            "mtf2_handle_global_menu(",
            "mtf2_range_is_mapped(",
            "open_selected(view);",
            "ctx->lookup(0xaadca2c7u, 0xdfdc8dddu, 0xa056f604u",
        ):
            self.assertIn(needle, source)
        self.assertIn("0x00ab9400u", source)
        self.assertNotIn("0x01089790u", source)
        # The selected category is not a liveness signal. It can be stale
        # after service/normal-mode transitions and must not gate the view
        # before getWidget/isHit has identified an actual button.
        code_only = re.sub(
            r"/\*.*?\*/|//[^\n]*",
            "",
            source,
            flags=re.DOTALL,
        )
        self.assertNotRegex(
            code_only,
            r"\b(?:count\s*[<>]=?\s*current|current\s*[<>]=?\s*count)\b",
        )
        handler = source[
            source.index("static uint32_t mtf2_handle_global_menu"):
            source.index("static uint32_t mtf2_dispatch_global_menu")
        ]
        after_open = handler[handler.index("open_selected(view);"):]
        self.assertIn("ctx->global_view_cache = 0u", after_open)

    def test_official_firmware_got_table_has_six_category_ids(self):
        if not FIRMWARE.is_file():
            self.skipTest("official A6400 v2.00 viewUnified2.so is not present")
        data = FIRMWARE.read_bytes()
        # .got is mapped with a +0x8000 file/virtual delta in this image.
        addend = struct.unpack_from("<I", data, 0x949790 - 0x8000)[0]
        self.assertEqual(addend, 0x00669970)
        ids = list(struct.unpack_from("<6I", data, addend))
        self.assertEqual(ids, EXPECTED_CATEGORY_IDS)
        self.assertEqual(
            data[0x1F9930:0x1F9938],
            bytes.fromhex("2de9f04f83b00446"),
        )
        self.assertEqual(
            data[0x1F98F4:0x1F98FC],
            bytes.fromhex("b0b5044600afd0f8"),
        )
        self.assertEqual(
            data[0x1F9D0A:0x1F9D12],
            bytes.fromhex("80b500af416180bd"),
        )
        self.assertEqual(
            data[0x5A2A1C:0x5A2A24],
            bytes.fromhex("80b500afbde88040"),
        )

    def test_built_package_pins_and_preserves_verified_ui(self):
        if not PACKAGE.is_dir():
            self.skipTest("v42 candidate package is not present")
        manifest = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
        self.assertRegex(manifest["package_id"], r"^[0-9a-f]{16}$")
        for row in manifest["files"]:
            path = PACKAGE / row["path"]
            self.assertTrue(path.is_file(), path)
            self.assertEqual(path.stat().st_size, row["bytes"])
            self.assertEqual(digest(path.read_bytes()), row["sha256"])

        with tarfile.open(
            PACKAGE / "persistent" / "a6400-film-boot-v15.tar", "r:*"
        ) as archive:
            contents = {
                member.name: archive.extractfile(member).read()
                for member in archive.getmembers()
                if member.isfile()
            }
        rows = {row["dest"]: row for row in manifest["artifacts"]}
        for name, row in rows.items():
            self.assertIn(name, contents)
            self.assertEqual(digest(contents[name]), row["sha256"], name)

        ui_row = rows["a6400-film-ui-v3-persist.so"]
        self.assertEqual(
            ui_row["sha256"],
            "b2035a07b61177375c319e8e80a9710557618d6f9ce8f96e4b7248839b4be1de",
        )
        hook = contents["a6400-mtf2-hook.so"]
        self.assertIn(b"a6400_mtf2_hook_install_v1\0", hook)
        self.assertIn(b"_ZN8ViewBase9getWidgetEj\0", hook)
        self.assertIn(struct.pack("<I", 0x000949790), hook)
        if manifest["build_provenance"]["recipe"] == "firstlayer-global-ctor-cache-v3":
            self.assertIn(bytes.fromhex("b0b54ff4ac7000af0d46"), hook)

        for script in ("bootstrap-local.sh",):
            subprocess.run(
                ["sh", "-n", str(PACKAGE / script)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )

    def test_repack_changes_only_hook_and_its_pins(self):
        if not BASELINE.is_dir() or not PACKAGE.is_dir():
            self.skipTest("baseline or candidate package is missing")
        base_tar = BASELINE / "persistent" / "a6400-film-boot-v15.tar"
        out_tar = PACKAGE / "persistent" / "a6400-film-boot-v15.tar"
        with tarfile.open(base_tar, "r:*") as before, tarfile.open(
            out_tar, "r:*"
        ) as after:
            before_files = {
                member.name: before.extractfile(member).read()
                for member in before.getmembers()
                if member.isfile()
            }
            after_files = {
                member.name: after.extractfile(member).read()
                for member in after.getmembers()
                if member.isfile()
            }
        self.assertEqual(set(before_files), set(after_files))
        changed = {
            name
            for name in before_files
            if before_files[name] != after_files[name]
        }
        self.assertEqual(
            changed,
            {"a6400-mtf2-hook.so", "prepare.sh", "runtime-start.sh"},
        )
        self.assertEqual(
            before_files["a6400-film-ui-v3-persist.so"],
            after_files["a6400-film-ui-v3-persist.so"],
        )

    def test_build_record_status_and_evidence_are_consistent(self):
        if not PACKAGE.is_dir():
            self.skipTest("v42 candidate package is not present")
        record = json.loads((PACKAGE / "BUILD-RECORD.json").read_text(encoding="utf-8"))
        self.assertIn(
            record["deployment_status"],
            {
                "NOT_DEPLOYED",
                "INSTALLED_PENDING_MANUAL_COLD_BOOT",
                "INSTALLED_HARDWARE_VERIFIED",
            },
        )
        if record["deployment_status"] == "INSTALLED_HARDWARE_VERIFIED":
            self.assertEqual(record["hardware_verification"]["status"], "passed")
        self.assertEqual(record["first_layer_evidence"]["category_count"], 6)
        self.assertEqual(record["first_layer_evidence"]["id_got_slot_rva"], "0x000949790")
        self.assertEqual(record["first_layer_evidence"]["id_array_rva"], "0x00669970")


if __name__ == "__main__":
    unittest.main()
