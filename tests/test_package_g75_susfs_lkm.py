#!/usr/bin/env python3
"""Check packaging refuses modules that lack the required static evidence."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGER = ROOT / "scripts/package_g75_susfs_lkm.py"


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.lkm = self.root / "input/lkm"
        self.lkm.mkdir(parents=True)
        payload = b"\x7fELF synthetic test data"
        (self.lkm / "susfs_guard_lkm-g75-6.6.87.ko").write_bytes(payload)
        self.report = {
            "module_sha256": hashlib.sha256(payload).hexdigest(), "module_size": len(payload),
            "new_kernel_run": "123", "kernel_release": "6.6.87-android15-8-lab-4k",
            "kernel_source_commit": "88d70c0b44bff103947b599e40bb36bd5af92891",
            "ksu_source_commit": "11c5ff88ed5da6dde1ffef055335352a37c36ae6",
            "ksu_version": 33808, "ksu_uapi": 7, "susfs_version": "v2.3.0",
            "same_kernel_config_as_reference": True, "matching_exported_symbols": 9110,
            "versioned_imports": 4, "matched_core_crcs": 4, "core_crc_mismatches": {},
            "undefined_absent_from_reference_map_and_exports": [],
            "hardware_tested": False, "runtime_load_verified": False,
        }

    def package(self):
        (self.lkm / "inspection.json").write_text(json.dumps(self.report))
        return subprocess.run([sys.executable, str(PACKAGER), "--input", str(self.root / "input"),
                               "--output", str(self.root / "output"), "--run-id", "123",
                               "--template", str(ROOT / "scripts/g75-susfs-lkm.sh.in")],
                              text=True, capture_output=True)

    def test_verified_input_round_trips(self):
        result = self.package()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.root / "output/G75-SUSFS-GKI-LKM-v2.3.0-experimental.sh").is_file())

    def test_mismatched_hash_rejected(self):
        self.report["module_sha256"] = "0" * 64
        self.assertNotEqual(self.package().returncode, 0)

    def test_no_versioned_imports_rejected(self):
        self.report["versioned_imports"] = 0
        self.assertNotEqual(self.package().returncode, 0)

    def test_unresolved_symbol_rejected(self):
        self.report["undefined_absent_from_reference_map_and_exports"] = ["unknown_symbol"]
        self.assertNotEqual(self.package().returncode, 0)


if __name__ == "__main__":
    unittest.main()
