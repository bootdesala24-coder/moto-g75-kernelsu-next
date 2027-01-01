#!/usr/bin/env python3
"""Exercise the prospective test helper against mocked Android commands."""
import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "scripts/g75-susfs-lkm.sh.in"


class HelperTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "calls"
        self.fake_ksud = self.root / "ksud"
        self.fake_ksud.write_text('''#!/bin/sh
echo "$*" >> "$TEST_DIR/calls"
case "$1 $2" in
  "debug info") printf 'version: 33808\\nuapi_version: 7\\nlkm: false\\n';;
  "susfs version")
    if [ -f "$TEST_DIR/loaded" ]; then echo v2.3.0
    elif [ "$FAKE_STATE" = active ]; then echo v2.4.0
    elif [ "$FAKE_STATE" = error ]; then echo 'unexpected error' >&2; exit 1
    else echo 'SUSFS operation not supported' >&2; exit 1; fi;;
  "susfs variant") echo GKI-LKM;;
  "insmod "*) touch "$TEST_DIR/loaded"; echo 'loaded';;
  *) exit 1;;
esac
''')
        self.fake_ksud.chmod(0o755)
        for name, body in {
            "id": "echo 0",
            "getprop": 'case "$1" in ro.product.device) echo "${FAKE_DEVICE:-sorap}";; ro.build.fingerprint) echo W1UQ36H.73-38;; esac',
            "uname": "echo 6.6.87-android15-8-lab-4k",
        }.items():
            path = self.bin / name
            path.write_text("#!/bin/sh\n" + body + "\n")
            path.chmod(0o755)
        payload = b"dummy-module-for-tests"
        import base64
        template = TEMPLATE.read_text()
        template = template.replace('KSUD="/data/adb/ksud"', f'KSUD="{self.fake_ksud}"')
        template = template.replace('/data/local/tmp/g75-susfs-lkm.XXXXXX', f'{self.root}/module.XXXXXX')
        template = template.replace('@MODULE_SHA256@', hashlib.sha256(payload).hexdigest())
        template = template.replace('6d2c496bb44e5b2f871b7513e940ac6d209002c898a8155b6b3cec9b937ad3a1', hashlib.sha256(self.fake_ksud.read_bytes()).hexdigest())
        self.helper = self.root / "helper.sh"
        self.helper.write_text(template + "\n__G75_SUSFS_LKM_PAYLOAD__\n" + base64.b64encode(payload).decode() + "\n")
        self.env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ["PATH"], TEST_DIR=str(self.root))

    def run_helper(self, *args, **env):
        return subprocess.run(["sh", str(self.helper), *args], env=dict(self.env, **env), text=True, capture_output=True)

    def calls(self):
        return self.log.read_text() if self.log.exists() else ""

    def test_status_does_not_load(self):
        result = self.run_helper()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("insmod", self.calls())

    def test_wrong_device_does_not_load(self):
        result = self.run_helper("testar", FAKE_DEVICE="another")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("insmod", self.calls())

    def test_existing_susfs_does_not_load_again(self):
        result = self.run_helper("testar", FAKE_STATE="active")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("insmod", self.calls())

    def test_unknown_probe_failure_does_not_load(self):
        result = self.run_helper("testar", FAKE_STATE="error")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("insmod", self.calls())

    def test_explicit_load_uses_verified_payload_and_cleans_up(self):
        result = self.run_helper("testar")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("insmod", self.calls())
        self.assertIn("v2.3.0 GKI-LKM", result.stdout)
        self.assertEqual(list(self.root.glob("module.*")), [])


if __name__ == "__main__":
    unittest.main()
