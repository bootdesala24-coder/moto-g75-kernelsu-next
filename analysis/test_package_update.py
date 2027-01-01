"""Offline regression tests for the boot-only update on sorap."""
import hashlib
import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

from package_update import (BOOT, CONTENTS, HEADER_SHA, MANIFEST, ROOT, load_reference,
                            make_boot, read_json, sha256, validate_inputs, verify_manager,
                            write_zip)


class UpdateTests(unittest.TestCase):
    def setUp(self):
        ctx = tempfile.TemporaryDirectory()
        self.addCleanup(ctx.cleanup)
        self.folder = Path(ctx.name)
        self.lock, _ = validate_inputs()
        self.inspection = read_json(ROOT / 'docs/boot-image-inspection.json')

    def test_verified_header_and_material_are_mandatory(self):
        header = bytearray(4096)
        struct.pack_into('<8s9I', header, 0, b'ANDROID!', 36456960, 0, 0, 1584, 0, 0, 0, 0, 4)
        self.assertEqual(hashlib.sha256(header).hexdigest(), HEADER_SHA)
        ref = self.lock['upstream_reference']
        desc = self.inspection['outer_hash_descriptors'][0]
        report = dict(reference_archive_sha256=ref['archive_sha256'], kernel_sha256=ref['kernel_sha256'],
                      matches_inspected_boot_body=True, salted_body_sha256=desc['digest'],
                      recorded_body_sha256=desc['digest'], body_size=desc['image_size'],
                      reference_header_sha256=HEADER_SHA)
        for name, spec in ref['module_trust'].items():
            data = name.encode()
            spec.update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
            (self.folder / (name+'.bin')).write_bytes(data)
        hf = self.folder / 'verified-header.bin'
        hf.write_bytes(header)
        rf = self.folder / 'reference-report.json'
        rf.write_text(json.dumps(report))
        self.assertEqual(load_reference(self.folder, self.lock, self.inspection)[0], header)
        (self.folder / 'certificate.bin').write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError, 'reference material'):
            load_reference(self.folder, self.lock, self.inspection)
        header[12] = 1
        hf.write_bytes(header)
        with self.assertRaisesRegex(ValueError, 'template'):
            load_reference(self.folder, self.lock, self.inspection)
        report['matches_inspected_boot_body'] = False
        rf.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, 'report'):
            load_reference(self.folder, self.lock, self.inspection)

    def test_wrong_tool_is_never_run(self):
        invalid = self.folder / 'not-avbtool'
        invalid.write_text('raise RuntimeError("must not execute")')
        with self.assertRaisesRegex(ValueError, 'avbtool'):
            make_boot(b'', b'', self.inspection, invalid, self.folder / BOOT)
        self.assertFalse((self.folder / BOOT).exists())

    def test_manager_rejects_different_signature_or_apk(self):
        apk = self.folder / 'APK'
        apk.write_bytes(b'unsigned')
        manager = self.lock['kernelsu']['manager']
        with self.assertRaisesRegex(ValueError, 'APK bytes'):
            verify_manager(self.folder, apk.name, manager['sha256'], manager)
        (self.folder / 'verification.txt').write_text(
            'Verified using v2 scheme (APK Signature Scheme v2): true\nNumber of signers: 1\n'
            'Signer #1 certificate SHA-256 digest: wrong\n')
        with self.assertRaisesRegex(ValueError, 'verification missing'):
            verify_manager(self.folder, apk.name, sha256(apk), manager)

    def test_zip_uses_an_explicit_allowlist_and_never_overwrites(self):
        for name in CONTENTS + ['boot-v3.4.2-a.img','init_boot.img','preparar-migracao.sh','private.pem']:
            (self.folder / name).write_text(name)
        output = self.folder / 'package.zip'
        report = write_zip(self.folder,output)
        self.assertEqual(report['sha256'], sha256(output))
        with zipfile.ZipFile(output) as z:
            self.assertEqual(set(z.namelist()), set(CONTENTS+[MANIFEST]))
            self.assertEqual([p for p in z.namelist() if p.endswith('.img')], [BOOT])
            self.assertEqual(len(z.read(MANIFEST).splitlines()), len(CONTENTS))
        with self.assertRaises(FileExistsError):
            write_zip(self.folder, output)


if __name__ == '__main__':
    unittest.main()
