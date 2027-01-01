"""Extract public reference material for a second, offline trust check.

Only export the boot header as a device template when the complete salted
body digest agrees with the inspected original. Never output a flash image.
"""
import argparse
import hashlib
import json
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate import reference_kernel, reference_module_material, sha256, validate_inputs


def main(archive, dest):
    lock, device = validate_inputs()
    ref = lock["upstream_reference"]
    lab = json.loads((ROOT / "docs/boot-image-inspection.json").read_text())
    kernel = reference_kernel(archive, ref)
    material = reference_module_material(kernel, ref)
    if (lab["file_sha256"] != device["original_boot_image_sha256"]
            or lab["kernel_sha256"] != ref["kernel_sha256"]
            or lab["kernel_size"] != len(kernel)):
        raise ValueError("Reference does not match original kernel records")
    dest.mkdir(parents=True, exist_ok=False)
    for name, data in material.items():
        (dest / (name + ".bin")).write_bytes(data)
    with zipfile.ZipFile(archive) as source:
        gki = source.read("boot-6.6.img")
    desc, = lab["outer_hash_descriptors"]
    n = desc["image_size"]
    if (desc["partition"] != "boot" or n != lab["footer"]["original_image_size"]
            or desc["algorithm"] != "sha256" or not desc["digest_matches"]):
        raise ValueError("Invalid recorded boot descriptor")
    # Match only the known v4 header layout and compare the whole body,
    # including the original GKI signature area, with the historical digest.
    body = bytearray(gki[:n])
    if len(body) != n:
        raise ValueError("Truncated public reference")
    struct.pack_into("<I", body, 1580, lab["boot_signature_size_field"])
    digest = hashlib.sha256(bytes.fromhex(desc["salt"]) + body).hexdigest()
    header = body[:4096]
    matched = digest == desc["digest"]
    if matched:
        (dest / "verified-header.bin").write_bytes(header)
    report = dict(reference_archive_sha256=sha256(archive), kernel_sha256=ref["kernel_sha256"],
                  salted_body_sha256=digest, recorded_body_sha256=desc["digest"],
                  body_size=n, matches_inspected_boot_body=matched,
                  reference_header_sha256=hashlib.sha256(header).hexdigest(),
                  layout=struct.unpack_from("<9I", header, 8),
                  empty_cmdline=not any(header[44:1580]),
                  oem_signature_authenticated=False, hardware_tested=False)
    (dest / "reference-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    main(args.archive, args.dest)
