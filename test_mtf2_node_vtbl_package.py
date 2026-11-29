"""Regression tests for the v36-based MTF2 node-vtable package."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent
SOURCE = (
    ROOT
    / "artifacts"
    / "legacy"
    / "builds"
    / "build-v4.3-mtf2-cn-hook-v36-fixed-view-diag-dev"
)
BUILDER = ROOT / "tools" / "patch_mtf2_node_vtbl_package.py"
BOOT_TAR = "persistent/a6400-film-boot-v15.tar"

OLD_PACKAGE_ID = "40912b5934ec657d"
FAILED_V39_PACKAGE_ID = "13e040f50095e455"
OLD_RUNTIME_SHA = "c2151e8be8325afe98911148e3ce82c53a3f8c2dba83c7278fd994c10e3619d8"
NEW_UI_SHA = "b2035a07b61177375c319e8e80a9710557618d6f9ce8f96e4b7248839b4be1de"
NEW_HOOK_SHA = "e460f6b14035ee237dd2d0e99fbe068db26c8fc94a9368463718a5df2935e499"
OLD_NODE_VTBL = bytes.fromhex("e8 93 ab 00")
NEW_NODE_VTBL = bytes.fromhex("00 94 ab 00")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_tar(path: Path) -> tuple[dict[str, bytes], dict[str, tarfile.TarInfo]]:
    contents: dict[str, bytes] = {}
    metadata: dict[str, tarfile.TarInfo] = {}
    with tarfile.open(path, "r:*") as archive:
        for member in archive.getmembers():
            metadata[member.name] = member
            if member.isfile():
                contents[member.name] = archive.extractfile(member).read()
    return contents, metadata


def film_artifact_rows(text: str) -> tuple[int, list[tuple[str, str, str, str]]]:
    blocks = 0
    rows: list[tuple[str, str, str, str]] = []
    in_block = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line == "done <<'FILM_ARTIFACTS'":
            if in_block:
                raise AssertionError("nested FILM_ARTIFACTS block")
            blocks += 1
            in_block = True
            continue
        if not in_block:
            continue
        if line == "FILM_ARTIFACTS":
            in_block = False
            continue
        fields = line.split()
        if len(fields) != 4:
            raise AssertionError(f"malformed FILM_ARTIFACTS row: {line}")
        rows.append((fields[0], fields[1], fields[2], fields[3]))
    if in_block:
        raise AssertionError("unterminated FILM_ARTIFACTS block")
    return blocks, rows


class Mtf2NodeVtablePackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temp = tempfile.TemporaryDirectory()
        cls.output = Path(cls.temp.name) / "package"
        result = subprocess.run(
            [sys.executable, str(BUILDER), str(SOURCE), str(cls.output)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise AssertionError(
                f"package build failed\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
            )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp.cleanup()

    def test_only_expected_tar_members_changed(self) -> None:
        source_contents, _ = read_tar(SOURCE / BOOT_TAR)
        output_contents, _ = read_tar(self.output / BOOT_TAR)
        self.assertEqual(set(source_contents), set(output_contents))

        changed = {
            name
            for name, data in source_contents.items()
            if output_contents[name] != data
        }
        self.assertEqual(
            changed,
            {
                "a6400-film-ui-v3-persist.so",
                "a6400-mtf2-hook.so",
                "prepare.sh",
                "runtime-start.sh",
            },
        )

    def test_ui_and_hook_are_exact_minimal_patches(self) -> None:
        source_contents, _ = read_tar(SOURCE / BOOT_TAR)
        output_contents, _ = read_tar(self.output / BOOT_TAR)

        old_ui = source_contents["a6400-film-ui-v3-persist.so"]
        new_ui = output_contents["a6400-film-ui-v3-persist.so"]
        old_hook = source_contents["a6400-mtf2-hook.so"]
        new_hook = output_contents["a6400-mtf2-hook.so"]

        self.assertEqual(len(new_ui), len(old_ui))
        self.assertEqual(len(new_hook), len(old_hook))
        self.assertEqual(sha256(new_ui), NEW_UI_SHA)
        self.assertEqual(sha256(new_hook), NEW_HOOK_SHA)
        self.assertEqual(old_ui.count(OLD_NODE_VTBL), 1)
        self.assertEqual(new_ui, old_ui.replace(OLD_NODE_VTBL, NEW_NODE_VTBL))
        self.assertEqual(old_hook.count(OLD_NODE_VTBL), 2)
        self.assertEqual(new_hook, old_hook.replace(OLD_NODE_VTBL, NEW_NODE_VTBL))

    def test_manifest_and_runtime_scripts_keep_hook_pinned(self) -> None:
        manifest = json.loads((self.output / "manifest.json").read_text(encoding="utf-8"))
        self.assertNotEqual(manifest["package_id"], OLD_PACKAGE_ID)
        self.assertNotEqual(manifest["package_id"], FAILED_V39_PACKAGE_ID)
        self.assertEqual(manifest["module_pins"]["sha256"], NEW_UI_SHA)
        provenance = manifest["build_provenance"]
        self.assertEqual(provenance["baseline_package_id"], OLD_PACKAGE_ID)
        self.assertEqual(provenance["ui_source_policy"], "reuse v36 compiled UI; do not rebuild frozen UI sources")
        self.assertTrue(provenance["prepare_runtime_pin_sync"])

        hook_artifacts = [row for row in manifest["artifacts"] if row["role"] == "mtf2_hook"]
        self.assertEqual(len(hook_artifacts), 1)
        self.assertEqual(hook_artifacts[0]["dest"], "a6400-mtf2-hook.so")
        self.assertEqual(hook_artifacts[0]["sha256"], NEW_HOOK_SHA)
        self.assertIn("#a6400-mtf2-hook.so", hook_artifacts[0]["source"])
        self.assertEqual(
            hook_artifacts[0]["baseline_sha256"],
            "4a4b63da6f9971c683d14026cea86054ae1ef1091c0e7416bda190980498cffb",
        )

        bundle_entries = {row["path"]: row for row in manifest["bundle_entries"]}
        hook_entry = bundle_entries["a6400-mtf2-hook.so"]
        self.assertEqual(hook_entry["sha256"], NEW_HOOK_SHA)
        self.assertEqual(hook_entry["bytes"], 13592)
        self.assertEqual(bundle_entries["a6400-film-ui-v3-persist.so"]["sha256"], NEW_UI_SHA)

        contents, _ = read_tar(self.output / BOOT_TAR)
        for name in ("prepare.sh", "runtime-start.sh"):
            text = contents[name].decode("utf-8")
            self.assertIn(f"a6400-mtf2-hook.so a6400-mtf2-hook.so {NEW_HOOK_SHA} 755", text)
            self.assertIn(f"a6400-film-ui-v3-persist.so a6400-film-ui-v3-persist.so {NEW_UI_SHA} 755", text)
            self.assertIn(manifest["package_id"], text)

    def test_every_film_artifact_pin_matches_tar_member(self) -> None:
        contents, _ = read_tar(self.output / BOOT_TAR)
        expected_blocks = {
            "prepare.sh": 2,
            "runtime-start.sh": 1,
        }
        for script_name, block_count in expected_blocks.items():
            text = contents[script_name].decode("utf-8")
            blocks, rows = film_artifact_rows(text)
            self.assertEqual(blocks, block_count, script_name)
            self.assertGreater(len(rows), 0, script_name)
            for source_name, dest_name, expected, mode in rows:
                self.assertIn(source_name, contents, f"{script_name}: {dest_name}")
                self.assertEqual(
                    sha256(contents[source_name]),
                    expected,
                    f"{script_name}: stale pin for {source_name} -> {dest_name} ({mode})",
                )

        runtime_sha = sha256(contents["runtime-start.sh"])
        prepare_text = contents["prepare.sh"].decode("utf-8")
        self.assertNotIn(OLD_RUNTIME_SHA, prepare_text)
        self.assertEqual(
            prepare_text.count(f"runtime-start.sh a6400-film-runtime-start.sh {runtime_sha} 755"),
            2,
        )

    def test_loader_chain_contains_attach_then_hook_paths(self) -> None:
        contents, _ = read_tar(self.output / BOOT_TAR)
        for name in (
            "a6400-check-persist.req",
            "a6400-install-persist.req",
            "a6400-remove-persist.req",
        ):
            request = contents[name]
            self.assertIn(b"/tmp_bt/a6400-film-ui-v3-persist.so\0", request)
            self.assertIn(b"/tmp_bt/a6400-mtf2-hook.so\0", request)
            self.assertIn(b"a6400_ui_attach_v1\0", request)
            self.assertIn(b"a6400_mtf2_hook_install_v1\0", request)

    def test_all_manifest_pins_match_output(self) -> None:
        manifest = json.loads((self.output / "manifest.json").read_text(encoding="utf-8"))
        for row in manifest["files"]:
            path = self.output / row["path"]
            self.assertTrue(path.is_file(), path)
            data = path.read_bytes()
            self.assertEqual(len(data), row["bytes"], row["path"])
            self.assertEqual(sha256(data), row["sha256"], row["path"])

        contents, _ = read_tar(self.output / BOOT_TAR)
        for row in manifest["bundle_entries"]:
            data = contents[row["path"]]
            self.assertEqual(len(data), row["bytes"], row["path"])
            self.assertEqual(sha256(data), row["sha256"], row["path"])

    def test_bootstrap_pins_match_final_files(self) -> None:
        manifest = json.loads((self.output / "manifest.json").read_text(encoding="utf-8"))
        bootstrap = (self.output / "bootstrap-local.sh").read_text(encoding="utf-8")
        files = {row["path"]: row for row in manifest["files"]}
        tar_row = files[BOOT_TAR]
        contents, _ = read_tar(self.output / BOOT_TAR)
        prepare_sha = sha256(contents["prepare.sh"])
        runtime_sha = sha256(contents["runtime-start.sh"])

        self.assertIn(manifest["package_id"], bootstrap)
        self.assertIn(tar_row["sha256"], bootstrap)
        self.assertIn(str(tar_row["bytes"]), bootstrap)
        self.assertIn(prepare_sha, bootstrap)
        self.assertIn(runtime_sha, bootstrap)


if __name__ == "__main__":
    unittest.main(verbosity=2)
