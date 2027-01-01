#!/usr/bin/env python3
"""Package a boot-only update to the working XT2437-1 build. Never flash.

Use the two extracted build artifacts, the two Manager/reference artifacts
and the comparison from CI. The historical Magisk migration remains separate.
"""
import argparse
import gzip
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

from package_boot import EXPECTED, ROOT, inspect_build
from validate import check_module_trust, compare, read_json, sha256, validate_inputs
from verify_device_modules import verify

BOOT = 'boot-g75-v3.5.0.img'
MANAGER = 'KernelSU_Next_v3.5.0_33808-release.apk'
RECOVERY = 'KernelSU_Next_v3.4.2_33355-release.apk'
HEADER_SHA = '639cf724fad173ec8bd25384f52370b0e85e10fe40c2f51ba95d670af4bc55b4'
G75_CONFIG = 'ccc51db1e9dc8b6ba11185c79e6da72ca204e90d0362445afc9ea94b013f6dd9'
HEADER_SIZE = 4096
PARTITION = 96 * 1024 * 1024
CHECKS = ['01-CONFERIR.cmd', '02-BOOTLOADER.cmd', 'conferir-pacote.cmd']
CONTENTS = ['LEIA-ME.txt', *CHECKS, 'VALIDACAO.json', BOOT, MANAGER, RECOVERY]
MANIFEST = 'SHA256SUMS.txt'


def require(condition, error):
    if not condition:
        raise ValueError(error)


def verify_manager(folder, name, digest, info):
    apk = folder / name
    require(sha256(apk) == digest, f'Unexpected APK bytes: {name}')
    log = (folder / 'verification.txt').read_text()
    cert = info['certificate_sha256']
    require(re.search(r'^Verified using v2 scheme .*: true$', log, re.M)
            and 'Number of signers: 1' in log.splitlines()
            and re.search(r'^(V2 Signer:|Signer #1) certificate SHA-256 digest: '
                          + re.escape(cert) + '$', log, re.M), 'APK verification missing')
    # apksigner in CI verified the signature. Independently match the exact DER
    # certificate length and digest consumed by the built-in Manager check.
    data = apk.read_bytes()
    length = info['certificate_size']
    marker = b'\x30\x82' + struct.pack('>H', length - 4)
    require(any(hashlib.sha256(data[m.start():m.start()+length]).hexdigest() == cert
                for m in re.finditer(re.escape(marker), data)), 'Certificate length/hash mismatch')
    return dict(file=name, sha256=digest, signer_sha256=cert,
                signer_bytes=length, apk_v2_verified_by_actions=True, variant='standard')


def load_reference(folder, lock, inspection):
    ref = lock['upstream_reference']
    report = read_json(folder / 'reference-report.json')
    desc, = inspection['outer_hash_descriptors']
    require(report['reference_archive_sha256'] == ref['archive_sha256']
            and report['kernel_sha256'] == ref['kernel_sha256'] == inspection['kernel_sha256']
            and report['matches_inspected_boot_body'] is True
            and report['salted_body_sha256'] == desc['digest'] == report['recorded_body_sha256']
            and report['body_size'] == desc['image_size']
            and report['reference_header_sha256'] == HEADER_SHA, 'Reference report differs')
    header_file = folder / 'verified-header.bin'
    require(sha256(header_file) == HEADER_SHA, 'Unverified v4 template')
    header = header_file.read_bytes()
    require(len(header) == HEADER_SIZE and header[:8] == b'ANDROID!'
            and struct.unpack_from('<9I', header, 8) == (inspection['kernel_size'], 0, 0, 1584,
                                                       0, 0, 0, 0, 4)
            and not any(header[44:]), 'Unexpected header fields')
    material = {}
    for name in ('certificate', 'unprotected', 'protected_exports'):
        spec = ref['module_trust'][name]
        path = folder / (name + '.bin')
        require(path.stat().st_size == spec['size'] and sha256(path) == spec['sha256'],
                'Bad public reference material: ' + name)
        material[name] = path.read_bytes()
    return header, material, report


def verify_build(folder, variant, material, lock, commit, run):
    files = {p.name for p in folder.iterdir() if p.is_file() and p.name != 'SHA256SUMS'}
    manifest = (folder / 'SHA256SUMS').read_text().splitlines()
    require(len(manifest) == len(files) and {line[66:] for line in manifest} == files,
            'Build manifest incomplete')
    p = inspect_build(folder, variant)
    require(p['workflow_commit'] == commit and p['run_id'] == str(run)
            and p['sources'] == lock == read_json(folder / 'sources.lock.json')
            and p['compiler_tree_verified'] == lock['clang']['directory_tree']
            and p['kernel_release'] == '6.6.87-android15-8-lab-4k'
            and p['builtin_kernelsu_symbol_present'] == (variant == 'kernelsu-next'),
            'Provenance does not match the intended build')
    require(sha256(folder / 'upstream-reference.config') == lock['upstream_reference']['config_sha256'],
            'Baseline config changed')
    sizes = {}
    for line in (folder / 'module-trust-symbols.txt').read_text().splitlines():
        _, size, _, symbol = line.split()
        require(symbol not in sizes, 'Duplicate linked table')
        sizes[symbol] = int(size, 16)
    trust = check_module_trust(folder / 'Image', folder / 'System.map', material, sizes)
    require(p['module_trust_checks'] == trust, 'Conflicting trust evidence')
    image = (folder / 'Image').read_bytes()
    require(gzip.decompress((folder / 'Image.gz').read_bytes()) == image,
            'Compressed kernel differs from raw payload')
    at = image.index(b'IKCFG_ST')
    require(zlib.decompress(image[at+8:], wbits=31) == (folder / 'kernel.config').read_bytes(),
            'Embedded kernel configuration differs')
    if variant == 'kernelsu-next':
        require(sha256(folder / 'kernel.config') == G75_CONFIG, 'G75 configuration changed')
        info = lock['kernelsu']
        require(p['ksu_version'] == info['version_code'] == 33808
                and p['ksu_uapi'] == info['uapi'] == 7
                and int(p['ksu_commit_count']) + 30000 == 33808
                and p['ksu_manager_certificate_sha256'] == info['manager']['certificate_sha256'],
                'KernelSU Next identity differs from Manager')
        offsets = {}
        for line in (folder / 'System.map').read_text().splitlines():
            t = line.split()
            if len(t) == 3 and t[-1] in ('_text', '__start_notes', '__stop_notes',
                                             'ksu_preinit_runner_start', 'ksu_preinit_runner_end'):
                require(t[-1] not in offsets, 'Duplicate offset')
                offsets[t[-1]] = int(t[0], 16)
        b = offsets['ksu_preinit_runner_start'] - offsets['_text']
        e = offsets['ksu_preinit_runner_end'] - offsets['_text']
        begin = offsets['__start_notes'] - offsets['_text']
        end = offsets['__stop_notes'] - offsets['_text']
        require(0 <= begin < end <= len(image) and b'GNU\0' in image[begin:end],
                'Missing kernel build notes')
        p['kernel_notes_sha256'] = hashlib.sha256(image[begin:end]).hexdigest()
        require(info['tag'].encode()+b'\0' in image
                and b'KernelSU: welcome to KernelSU version 33808' in image
                and info['manager']['certificate_sha256'].encode() in image,
                'Missing compiled identity in kernel')
        require(0 <= b < e <= len(image) and image[b:b+4] == b'\x7fELF'
                and image[b+18:b+20] == b'\xb7\x00'
                and hashlib.sha256(image[b:e]).hexdigest() == p['ksu_preinit_arm64_sha256'],
                'Preinit bytes differ from arm64 runner')
    return trust, p


def make_boot(template, kernel, inspection, avbtool, dest):
    require(sha256(avbtool) == EXPECTED['avbtool'], 'Unrecognized avbtool')
    require(hashlib.sha256(template).hexdigest() == HEADER_SHA, 'Incorrect template')
    require(inspection['file_size'] == PARTITION
            and inspection['outer_vbmeta_algorithm_name'] == 'NONE'
            and inspection['boot_header_version'] == 4
            and inspection['ramdisk_size'] == 0
            and inspection['kernel_compression'] == 'none', 'Unsupported layout')
    header = bytearray(template)
    struct.pack_into('<I', header, 8, len(kernel))
    body = header + kernel + bytes(-len(kernel) % HEADER_SIZE)
    require(kernel[56:60] == b'ARM\x64' and len(body) < PARTITION - 65536, 'Invalid kernel size or magic')
    original, = inspection['outer_hash_descriptors']
    require(original['partition'] == 'boot' and original['algorithm'] == 'sha256'
            and original['flags'] == 0, 'Unexpected hash descriptor')
    salt = original['salt']
    salted_digest = hashlib.sha256(bytes.fromhex(salt) + body).hexdigest()
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        image = Path(tmp) / 'boot.img'
        image.write_bytes(body)
        cmd = [sys.executable, str(avbtool), 'add_hash_footer', '--image', str(image),
               '--partition_name', 'boot', '--partition_size', str(PARTITION),
               '--algorithm', 'NONE', '--hash_algorithm', 'sha256', '--salt', salt]
        for name, value in inspection['outer_avb_properties'].items():
            cmd.extend(['--prop', name + ':' + value])
        subprocess.run(cmd, check=True)
        def avb(op):
            return subprocess.run([sys.executable, str(avbtool), op, '--image', str(image)],
                                  check=True, text=True, capture_output=True).stdout
        avb('verify_image')
        output = avb('info_image')
        data = image.read_bytes()
        magic, major, minor, orig, offset, length = struct.unpack_from('>4sIIQQQ', data, len(data)-64)
        require((magic, major, minor) == (b'AVBf', 1, 0) and len(data) == PARTITION
                and orig == offset == len(body) and 0 < length <= 4096
                and data[offset:offset+4] == b'AVB0' and data[:orig] == body
                and re.search(r'^Algorithm:\s+NONE$', output, re.M)
                and re.search(r'^\s+Digest:\s+'+salted_digest+r'$', output, re.M)
                and all(k in output and v in output for k,v in inspection['outer_avb_properties'].items()),
                'Boot or AVB verification failed')
        require(not dest.exists(), 'Output already exists')
        image.rename(dest)
    return dict(file=BOOT, sha256=sha256(dest), bytes=PARTITION, header_version=4,
                source_header_sha256=HEADER_SHA, header_change='kernel_size only',
                raw_kernel_sha256=hashlib.sha256(kernel).hexdigest(), raw_kernel_bytes=len(kernel),
                ramdisk_bytes=0, avbtool_sha256=EXPECTED['avbtool'], avb_hash_verified=True,
                avb_digest=salted_digest, avb_algorithm='NONE', oem_signed=False)


def write_zip(folder, output):
    digests = {name: sha256(folder / name) for name in sorted(CONTENTS)}
    (folder / MANIFEST).write_text(''.join(f'{digest}  {name}\n' for name,digest in digests.items()))
    digests[MANIFEST] = sha256(folder / MANIFEST)
    with zipfile.ZipFile(output, 'x', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name in [*CONTENTS, MANIFEST]:
            z.write(folder / name, name)
    with zipfile.ZipFile(output) as z:
        require(z.namelist() == [*CONTENTS, MANIFEST] and not z.testzip(), 'ZIP mismatch')
        for name, digest in digests.items():
            with z.open(name) as f:
                require(hashlib.file_digest(f,'sha256').hexdigest() == digest, 'Bad ZIP entry: '+name)
    return dict(file=output.name, sha256=sha256(output), size_bytes=output.stat().st_size,
                files=digests)


def package(args):
    lock, device = validate_inputs()
    ksu = lock['kernelsu']
    require((device['hardware_sku'], device['firmware'], device['device'], ksu['tag']) ==
            ('XT2437-1','W1UQ36H.73-38','sorap','v3.5.0'), 'Wrong device or update version')
    history = read_json(ROOT / 'docs/user-confirmed-success.json')
    inspection = read_json(ROOT / 'docs/boot-image-inspection.json')
    require(inspection['file_sha256'] == EXPECTED['stock_boot'] == device['original_boot_image_sha256'],
            'Inspected base changed')
    header, material, reference = load_reference(args.public, lock, inspection)
    managers = [verify_manager(args.manager, MANAGER, ksu['manager']['sha256'], ksu['manager']),
                verify_manager(args.public, RECOVERY, EXPECTED['manager'], ksu['manager'])]
    trust, versions = {}, {}
    for variant, folder in [('reference', args.reference), ('kernelsu-next', args.ksu)]:
        trust[variant], versions[variant] = verify_build(folder, variant, material, lock, args.commit, args.run)
    diff = compare(args.reference, args.ksu)
    require(diff == read_json(args.comparison / 'comparison.json') and diff['passed']
            and diff['reference_symbols'] == diff['modified_symbols'] == 9110
            and diff['config_changes'] == {'CONFIG_KSU':['n','y']}
            and not (diff['removed'] or diff['added'] or diff['changed']), 'ABI or config mismatch')
    requirements = read_json(ROOT / 'docs/device-module-requirements.json')
    modules = verify(args.ksu, requirements)
    require(modules == read_json(args.comparison / 'device-checks.json')
            and modules['static_core_module_checks_passed']
            and modules['required_core_exports_checked'] == 3407, 'Module checks differ')
    args.output.mkdir(parents=True, exist_ok=False)
    boot = make_boot(header, (args.ksu / 'Image').read_bytes(), inspection,
                     args.avbtool, args.output / BOOT)
    report = dict(target='Moto G75 5G XT2437-1 / sorap / retbr / W1UQ36H.73-38 / Android 16',
                  run_id=args.run, commit=args.commit, sources=lock, kernel=versions['kernelsu-next']['kernel_release'],
                  kernel_ksu_version=ksu['version_code'], uapi=ksu['uapi'],
                  embedded_config_sha256=G75_CONFIG,
                  kernel_notes_sha256=versions['kernelsu-next']['kernel_notes_sha256'],
                  preinit_sha256=versions['kernelsu-next']['ksu_preinit_arm64_sha256'],
                  managers=managers, comparison=diff, verified_reference=reference,
                  module_trust=trust, module_checks=modules, boot=boot,
                  previous_boot_sha256=history['delivered_boot_sha256'],
                  expected_init_boot_sha256=history['delivered_init_boot_sha256'],
                  partition_to_update='boot on the verified active slot only',
                  physical_boot_tested=False, live_slot_verified=False,
                  previous_boot_included=False, backup_required_before_install=True)
    (args.output / 'VALIDACAO.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    shutil.copyfile(args.manager / MANAGER, args.output / MANAGER)
    shutil.copyfile(args.public / RECOVERY, args.output / RECOVERY)
    for name in [*CHECKS, 'LEIA-ME.txt']:
        src = name if name in CHECKS else name + '.in'
        content = (ROOT / 'update' / src).read_text()
        content = content.replace('@RUN_ID@',str(args.run)).replace('@BOOT_SHA256@',boot['sha256'])
        content = content.replace('@NOTES_SHA256@', report['kernel_notes_sha256'])
        (args.output / name).write_bytes(content.replace('\n','\r\n').encode('ascii' if name in CHECKS else 'utf-8-sig'))
    info = write_zip(args.output, args.archive)
    print(json.dumps(info, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('public','manager','reference','ksu','comparison','avbtool','output','archive'):
        parser.add_argument('--'+key, required=True, type=Path)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--run', required=True, type=int)
    package(parser.parse_args())
