#!/usr/bin/env python3
"""Regression checks for the A6400 MTF2 module-base suffix collision."""

from pathlib import Path
import struct
import unittest


ROOT = Path(__file__).resolve().parent
UI = ROOT / "artifacts" / "legacy" / "builds" / "build-v4.3-mtf2-cn-gatefix-v17-inputs" / "a6400-film-ui-v3-persist.so"

MAPS = (
    "0cab7000-0cab9000 r-xp 00000000 fc:0f 14225 /usr/lib/ModelCautionConfig.so",
    "15585000-15e31000 r-xp 00000000 fc:0f 14273 /usr/lib/viewUnified2.so",
    "160fe000-16b9d000 r-xp 00000000 fc:0f 14199 /usr/lib/CautionConfig.so",
)


def matches(line, suffix, length):
    return line.endswith(suffix) and len(suffix) == length


class Mtf2ModuleSuffixTests(unittest.TestCase):
    def test_old_caution_suffix_is_ambiguous(self):
        suffix = "CautionConfig.so"
        found = [line for line in MAPS if matches(line, suffix, 16)]
        self.assertEqual(len(found), 2)
        self.assertIn("ModelCautionConfig.so", found[0])

    def test_fixed_suffixes_select_exact_modules(self):
        view = [line for line in MAPS if matches(line, "b/viewUnified2.so", 17)]
        caution = [line for line in MAPS if matches(line, "/CautionConfig.so", 17)]
        self.assertEqual(len(view), 1)
        self.assertEqual(len(caution), 1)
        self.assertTrue(view[0].startswith("15585000-"))
        self.assertTrue(caution[0].startswith("160fe000-"))

    def test_v17_contains_only_the_suffix_fix(self):
        if not UI.is_file():
            self.skipTest("v17 UI build is not present")
        data = UI.read_bytes()
        self.assertEqual(data[0x1244:0x1248], bytes.fromhex("a4 f1 11 00"))
        self.assertEqual(struct.unpack_from("<I", data, 0x1360)[0], 0x4FBA)
        self.assertTrue(data.startswith(b"b/viewUnified2.so\0", 0x6387))
        self.assertTrue(data.startswith(b"/CautionConfig.so\0", 0x630A))
        self.assertEqual(data[0x12F2:0x12F4], bytes.fromhex("80 46"))
        self.assertEqual(data[0x1448:0x144A], bytes.fromhex("5b e7"))
        self.assertEqual(data[0x42D4:0x42D6], bytes.fromhex("00 bf"))


if __name__ == "__main__":
    unittest.main()
