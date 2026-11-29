#!/usr/bin/env python3
"""Static checks for the single-session input-probe capture helper."""

from pathlib import Path
import importlib.util
import unittest


ROOT = Path(__file__).resolve().parent
TOOL = ROOT / "tools" / "a6400_input_probe_capture.py"
SPEC = importlib.util.spec_from_file_location("input_probe_capture", TOOL)
CAPTURE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CAPTURE)


class InputProbeCaptureTests(unittest.TestCase):
    def test_uses_one_authenticated_service_session(self):
        source = TOOL.read_text(encoding="utf-8")
        self.assertIn("senserShellCommand(", source)
        self.assertEqual(source.count("senserShellCommand("), 1)
        self.assertNotIn("subprocess", source)

    def test_streams_append_only_camera_log_to_host_each_sample(self):
        source = TOOL.read_text(encoding="utf-8")
        for needle in (
            'REMOTE_WATCH_LOG = "/tmp_bt/a6400-mtf2-watch.log"',
            "tail -n 160",
            'out.open("a"',
            "A6400_INPUT_CAPTURE_ARMED",
            "A6400_INPUT_CAPTURE_ARM_FAIL",
            "A6400_INPUT_CAPTURE_USB_FAIL",
            "out.parent.mkdir(parents=True, exist_ok=True)",
            "LOG_BASELINE",
            "tail -n +{baseline + 1}",
            "invalid_log_baseline",
            "REMOTE_LAUNCHER",
            "launcher_script()",
            "INPUT_STATE_{sample:04d}",
            "INPUT_RUN_LOG_{sample:04d}",
        ):
            self.assertIn(needle, source)

    def test_camera_execution_is_limited_to_monitor_and_log_reads(self):
        source = TOOL.read_text(encoding="utf-8")
        self.assertIn("cam.writeFile(REMOTE_MONITOR, monitor_bytes)", source)
        self.assertIn("EXPECTED_MONITOR_SHA256", source)
        self.assertIn("hashlib.sha256(monitor_bytes)", source)
        self.assertIn("MONITOR_LOCK_PRESENT", source)
        self.assertIn(
            'REMOTE_LOCK = "/tmp_bt/a6400-mtf2-input-monitor.r10.lock.d"',
            source,
        )
        self.assertIn(
            'REMOTE_LAUNCHER = "/tmp/a6400-mtf2-input-launch-r10.sh"',
            source,
        )
        self.assertNotIn("exit 17", source)
        self.assertIn("deployer.verify_camera_file(", source)
        self.assertIn("inputdiag=1", source)
        self.assertIn("iinstall=0", source)
        self.assertIn("if not capture_armed:", source)
        for forbidden in (
            "apply_popup",
            "confirm_popup",
            "setItemSelected",
            "EventManager",
            "reboot",
            "rm -rf",
        ):
            self.assertNotIn(forbidden, source)

    def test_bounds_are_enforced(self):
        source = TOOL.read_text(encoding="utf-8")
        self.assertIn("5 <= args.seconds <= 1800", source)
        self.assertIn("0.25 <= args.interval <= 10.0", source)

    def test_baseline_parser_rejects_stale_or_invalid_counts(self):
        self.assertEqual(CAPTURE.parse_log_baseline("120\n", 0), 120)
        self.assertEqual(
            CAPTURE.parse_log_baseline(
                "prompt\n120\n__PMCA_RC:0__\n",
                0,
            ),
            120,
        )
        self.assertIsNone(CAPTURE.parse_log_baseline("120\n", 1))
        self.assertIsNone(CAPTURE.parse_log_baseline("not-a-number\n", 0))
        self.assertIsNone(CAPTURE.parse_log_baseline("-1\n", 0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
