#!/usr/bin/env python3
"""Build an explicitly non-installable G75 KernelSU Next + SUSFS experiment."""
import argparse
import json
import os
import re
import shutil
import ssl
import subprocess
import tarfile
from pathlib import Path

from validate import (ROOT, check_config, check_image, check_module_trust,
                      config as read_config, reference_config, reference_kernel,
                      reference_module_material, sha256, validate_inputs)


def run(*args, cwd=None, env=None, capture=False):
    print("+", " ".join(map(str, args)), flush=True)
    result = subprocess.run(list(map(str, args)), cwd=cwd, env=env, check=True,
                            text=True, stdout=subprocess.PIPE if capture else None)
    return result.stdout.strip() if capture else ""


def checkout(url, commit, destination, full=False):
    if destination.exists():
        raise ValueError(f"Refusing to reuse existing source directory: {destination}")
    if full:
        run("git", "clone", "--no-checkout", url, destination)
    else:
        run("git", "init", destination)
        run("git", "remote", "add", "origin", url, cwd=destination)
        run("git", "fetch", "--depth=1", "origin", commit, cwd=destination)
    run("git", "checkout", "--detach", commit, cwd=destination)
    if run("git", "rev-parse", "HEAD", cwd=destination, capture=True) != commit:
        raise ValueError("Checked-out source commit mismatch")


def json_write(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def pin_ksu_upstream_base(repository, base_commit):
    """Use the verified upstream ancestor for the fork's version calculation."""
    run("git", "cat-file", "-e", base_commit + "^{commit}", cwd=repository)
    run("git", "merge-base", "--is-ancestor", base_commit, "HEAD", cwd=repository)
    # Kbuild explicitly reads this fully-qualified remote tracking ref. Pin it
    # locally; a same-named tag or a moved remote branch cannot change the build.
    remote_ref = "refs/remotes/origin/dev"
    run("git", "update-ref", remote_ref, base_commit, cwd=repository)
    actual = run("git", "merge-base", "HEAD", remote_ref, cwd=repository, capture=True)
    if actual != base_commit:
        raise ValueError("Unexpected KernelSU fork upstream base")


def main(variant):
    lock, device = validate_inputs()
    work = ROOT / "work" / variant
    work.mkdir(parents=True, exist_ok=False)
    artifacts = ROOT / "artifacts" / variant
    artifacts.mkdir(parents=True, exist_ok=True)
    source, ksu = work / "linux", work / "KernelSU-Next"
    output, compiler = work / "out", work / "clang"
    report = {"variant": variant, "build_succeeded": False, "installable": False,
              "device_tested": False, "vendor_abi_verified": False,
              "source_tag": lock["kernel"]["tag"],
              "observed_kernel_identifiers_match_upstream": True,
              "target_firmware": device["firmware"],
              "exact_source_match_verified": False, "sources": lock,
              "installed_kernel_matches_google_reference": device["device_kernel_binary_verified"],
              "workflow_commit": os.environ.get("GITHUB_SHA"),
              "run_id": os.environ.get("GITHUB_RUN_ID")}
    json_write(artifacts / "provenance.json", report)
    (artifacts / "DO-NOT-FLASH.txt").write_text(
        "EXPERIMENTAL BUILD — NOT AN INSTALLATION PACKAGE\n"
        "Source: android15-6.6-2025-05_r19; target firmware: W1UQ36H.73-38.\n"
        "Source commit and upstream build ID match the photographed kernel release.\n"
        "The installed kernel matches the pinned Google reference; existing modules remain unvalidated.\n"
        "No boot.img, init_boot.img, AnyKernel ZIP or flashing command is supplied.\n"
        "A successful build does not establish device compatibility or security.\n")
    shutil.copy2(ROOT / "device.json", artifacts)
    shutil.copy2(ROOT / "sources.lock.json", artifacts)
    checkout(lock["kernel"]["url"], lock["kernel"]["commit"], source)
    if variant == "kernelsu-next":
        # Fixed SUSFS source and patches. Any failed operation aborts the build.
        susfs = work / "susfs4ksu"
        checkout("https://gitlab.com/simonpunk/susfs4ksu.git",
                 "51df29b77b40581f823d322bb3948260049b9060", susfs)
        run("git", "config", "user.name", "G75 build", cwd=susfs)
        run("git", "config", "user.email", "g75-build@users.noreply.github.com", cwd=susfs)
        fixes = ["e1732acb2de9a6e464d42194b68312c0dc1532b1",
                 "a6da103257abefa0b6826ee67905a1c98542d9a4",
                 "62d097e1495f73306d5d0e029cafca4a5c0a36b7"]
        run("git", "fetch", "https://gitlab.com/pershoot/susfs4ksu.git", *fixes, cwd=susfs)
        for fix in fixes:
            run("git", "cherry-pick", fix, cwd=susfs)
        for sub in ("fs", "include/linux"):
            for entry in (susfs / "kernel_patches" / sub).iterdir():
                if entry.is_file():
                    shutil.copy2(entry, source / sub / entry.name)
        base = source / "fs/proc/base.c"
        data = base.read_text()
        needle = "#include <linux/cpufreq_times.h>\n"
        if data.count(needle) != 1:
            raise ValueError("Unexpected fs/proc/base.c include context")
        base.write_text(data.replace(needle, needle + "#include <linux/dma-buf.h>\n"))
        patch = susfs / "kernel_patches/50_add_susfs_in_gki-android15-6.6.patch"
        report["susfs_source_commit"] = "51df29b77b40581f823d322bb3948260049b9060"
        report["susfs_fix_commits"] = fixes
        report["susfs_patch_sha256"] = sha256(patch)
        with patch.open("rb") as stream:
            subprocess.run(["patch", "--batch", "-p1"], cwd=source, stdin=stream, check=True)
        version_header = (source / "include/linux/susfs.h").read_text()
        match = re.search(r'^#define\s+SUSFS_VERSION\s+"([^"]+)"', version_header, re.M)
        if not match:
            raise ValueError("Could not establish SUSFS version")
        report["susfs_version"] = match[1]
        json_write(artifacts / "provenance.json", report)

    makefile = (source / "Makefile").read_text()
    version = ".".join(re.search(rf"^{part}\s*=\s*(\d+)$", makefile, re.M)[1]
                       for part in ("VERSION", "PATCHLEVEL", "SUBLEVEL"))
    common = (source / "build.config.common").read_text()
    constants = (source / "build.config.constants").read_text()
    if version != lock["kernel"]["version"]:
        raise ValueError("Unexpected kernel source version")
    if not re.search(r"^KMI_GENERATION=8$", common, re.M):
        raise ValueError("Unexpected KMI generation")
    if not re.search(r"^BRANCH=android15-6.6$", common, re.M):
        raise ValueError("Unexpected KMI branch")
    if f"CLANG_VERSION={lock['clang']['version']}\n" not in constants:
        raise ValueError("Toolchain does not match source build configuration")

    if variant == "kernelsu-next":
        fork_commit = "cf82e4a3c4f5080588c4a50efc6b23b7d33e3ec1"
        checkout("https://github.com/pershoot/KernelSU-Next.git", fork_commit, ksu, full=True)
        run("git", "checkout", "-b", "dev-susfs-experiment", cwd=ksu)
        base_commit = "12a1fd1bb671198942e698df17183809c83e2b2b"
        pin_ksu_upstream_base(ksu, base_commit)
        report["ksu_fork_commit"] = fork_commit
        report["ksu_upstream_base"] = base_commit
        (source / "drivers/kernelsu").symlink_to("../../KernelSU-Next/kernel")
        with (source / "drivers/Makefile").open("a") as stream:
            stream.write("\nobj-$(CONFIG_KSU) += kernelsu/\n")
        with (source / "drivers/Kconfig").open("a") as stream:
            stream.write('\nsource "drivers/kernelsu/Kconfig"\n')
        report["ksu_commit_count"] = run("git", "rev-list", "--count", "HEAD",
                                          cwd=ksu, capture=True)

        version = int(run("git", "rev-list", "--count", base_commit,
                          cwd=ksu, capture=True)) + 30000
        report["ksu_expected_version"] = version
        uapi = lock["kernelsu"]["uapi"]
        if f"KERNEL_SU_UAPI_VERSION = {uapi};" not in (ksu / "uapi/supercall.h").read_text():
            raise ValueError("Unexpected KernelSU UAPI")
        report.update(ksu_version=version, ksu_uapi=uapi)

    archive = work / "clang.tar.gz"
    run("curl", "--fail", "--location", "--retry", "3", "--retry-delay", "5",
        "--connect-timeout", "30", "--max-time", "1200", "--output", archive,
        lock["clang"]["archive"])
    report["compiler_archive_sha256"] = sha256(archive)
    compiler.mkdir()
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(compiler, filter="data")
    # Verify all compiler files against the upstream Git tree BEFORE execution.
    run("git", "init", compiler)
    run("git", "config", "core.autocrlf", "false", cwd=compiler)
    run("git", "config", "core.filemode", "true", cwd=compiler)
    run("git", "add", "--all", "--force", cwd=compiler)
    compiler_tree = run("git", "write-tree", cwd=compiler, capture=True)
    if compiler_tree != lock["clang"]["directory_tree"]:
        raise ValueError(f"Compiler Git tree mismatch: {compiler_tree}")
    report["compiler_tree_verified"] = compiler_tree
    archive.unlink()
    env = dict(os.environ)
    env["PATH"] = str(compiler / "bin") + os.pathsep + env["PATH"]
    epoch = run("git", "show", "-s", "--format=%ct", "HEAD", cwd=source, capture=True)
    env.update(SOURCE_DATE_EPOCH=epoch, KBUILD_BUILD_TIMESTAMP="@" + epoch,
               KBUILD_BUILD_USER="kernel-lab", KBUILD_BUILD_HOST="github-actions",
               KBUILD_BUILD_VERSION="1", KCONFIG_NOTIMESTAMP="1")
    report["clang_version"] = run("clang", "--version", env=env, capture=True)
    report["host_packages"] = run("dpkg-query", "-W", "-f=${Package}=${Version}\n",
                                  capture=True).splitlines()
    json_write(artifacts / "provenance.json", report)

    make = ["make", "-C", source, f"O={output}", "ARCH=arm64", "LLVM=1",
            "LLVM_IAS=1", "CROSS_COMPILE=aarch64-linux-gnu-", "LOCALVERSION=",
            "KCFLAGS=-D__ANDROID_COMMON_KERNEL__"]
    refzip = work / "upstream-reference.zip"
    run("curl", "--fail", "--location", "--retry", "3", "--connect-timeout", "30",
        "--max-time", "600", "--output", refzip, lock["upstream_reference"]["url"])
    original_config = reference_config(refzip, lock["upstream_reference"])
    module_material = reference_module_material(
        reference_kernel(refzip, lock["upstream_reference"]), lock["upstream_reference"])
    output.mkdir()
    # Trust the original public module key as well as the lab signing key.
    # No original private key is needed, stored or published.
    certificate_pem = ssl.DER_cert_to_PEM_cert(module_material["certificate"])
    for directory in (source / "certs", output / "certs"):
        directory.mkdir(exist_ok=True)
        (directory / "upstream-gki.pem").write_text(certificate_pem)
    (artifacts / "upstream-gki.pem").write_text(certificate_pem)
    config = output / ".config"
    config.write_text(original_config)
    upstream_config = artifacts / "upstream-reference.config"
    upstream_config.write_text(original_config)
    # Kleaf generates this union from the pinned AOSP symbol lists.
    # Retain trimming and provide a concrete whitelist in the output directory.
    keep = set()
    for path in sorted((source / "android").glob("abi_gki_aarch64*")):
        if path.is_file() and "." not in path.name:
            for line in path.read_text().splitlines():
                name = line.strip()
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                    keep.add(name)
    if len(keep) < 1000:
        raise ValueError("Incomplete AOSP exported symbol whitelist")
    whitelist = output / "abi_symbollist.raw"
    whitelist.write_text("\n".join(sorted(keep)) + "\n")
    shutil.copy2(whitelist, source / "abi_symbollist.raw")
    shutil.copy2(whitelist, artifacts)
    report["whitelist_symbols"] = len(keep)
    report["whitelist_sha256"] = sha256(whitelist)
    cfgargs = [source / "scripts/config", "--file", config,
               "--set-str", "LOCALVERSION", "-android15-8-lab-4k",
               "--set-str", "SYSTEM_TRUSTED_KEYS", "certs/upstream-gki.pem",
               "--disable", "LOCALVERSION_AUTO"]
    if variant == "kernelsu-next":
        cfgargs += ["--enable", "KSU", "--enable", "KSU_SUSFS",
                    "--disable", "KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS",
                    "--disable", "KSU_DEBUG", "--disable", "KSU_DISABLE_MANAGER",
                    "--disable", "KSU_DISABLE_POLICY"]
    run(*cfgargs, env=env)
    run(*make, "olddefconfig", env=env)
    check_config(config, variant)
    if variant == "kernelsu-next" and read_config(config).get("CONFIG_KSU_SUSFS") != "y":
        raise ValueError("SUSFS is not enabled in the final kernel configuration")
    shutil.copy2(config, artifacts / "kernel.config")
    before, after = read_config(upstream_config), read_config(config)
    report["changes_from_upstream_config"] = {
        key: [before.get(key, "n"), after.get(key, "n")]
        for key in before.keys() | after.keys()
        if before.get(key, "n") != after.get(key, "n")}
    json_write(artifacts / "provenance.json", report)
    (artifacts / "source-integration.diff").write_text(
        run("git", "diff", "--no-ext-diff", cwd=source, capture=True) + "\n")
    jobs = min(os.cpu_count() or 2, 4)
    if variant == "kernelsu-next":
        # v3.5.0 decides whether to build its preinit runner at Kbuild parse time.
        run(*make, f"-j{jobs}", "headers", env=env)
        if not (output / "usr/include/linux/unistd.h").is_file():
            raise ValueError("Missing exported UAPI headers for KernelSU preinit")
    run(*make, f"-j{jobs}", "Image", "Image.gz", "Image.lz4", "modules", env=env)
    if variant == "kernelsu-next":
        obj = output / "drivers/kernelsu"
        init_cmd = (obj / "core/.init.o.cmd").read_text()
        manager_cmd = (obj / "manager/.apk_sign.o.cmd").read_text()
        manager = lock["kernelsu"]["manager"]
        if (f"-DKSU_VERSION={version} " not in init_cmd
                or manager["certificate_sha256"] not in manager_cmd):
            raise ValueError("Compiled KernelSU identity or Manager mismatch")
        runner = obj / "preinit/runner.elf"
        if not runner.is_file() or runner.read_bytes()[18:20] != bytes([183, 0]):
            raise ValueError("Missing arm64 preinit runner")
        report["ksu_preinit_arm64_sha256"] = sha256(runner)
        report["ksu_manager_certificate_sha256"] = manager["certificate_sha256"]
        print(f"KernelSU Next fork {version}, UAPI {uapi}, preinit arm64 and Manager certificate verified")
    image = output / "arch/arm64/boot/Image"
    report["image_checks"] = check_image(image)
    check_config(config, variant)
    linked_sizes = run("llvm-nm", "--print-size", "--defined-only", output / "vmlinux",
                       env=env, capture=True)
    tables = {"gki_unprotected_symbols", "gki_protected_exports_symbols"}
    table_sizes = {}
    table_lines = []
    for line in linked_sizes.splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[3] in tables:
            if fields[3] in table_sizes:
                raise ValueError("Ambiguous module protection table size")
            table_sizes[fields[3]] = int(fields[1], 16)
            table_lines.append(line)
    (artifacts / "module-trust-symbols.txt").write_text("\n".join(table_lines) + "\n")
    report["module_trust_checks"] = check_module_trust(
        image, output / "System.map", module_material, table_sizes)
    for name in ("unprotected", "protected_exports"):
        shutil.copy2(output / "include/generated" / f"gki_module_{name}.h", artifacts)
    release = (output / "include/config/kernel.release").read_text().strip()
    if release != "6.6.87-android15-8-lab-4k":
        raise ValueError(f"Unexpected kernel release: {release}")
    report["kernel_release"] = release
    symbol_map = (output / "System.map").read_text()
    has_ksu = bool(re.search(r"\bkernelsu_init(?:\.|$)", symbol_map, re.M))
    if has_ksu != (variant == "kernelsu-next"):
        raise ValueError("KernelSU built-in symbol presence does not match variant")
    for name in ("Image", "Image.gz", "Image.lz4"):
        shutil.copy2(output / "arch/arm64/boot" / name, artifacts / name)
    for name in ("Module.symvers", "System.map"):
        shutil.copy2(output / name, artifacts / name)
    shutil.copy2(config, artifacts / "kernel.config")
    report["build_succeeded"] = True
    report["builtin_kernelsu_symbol_present"] = has_ksu
    json_write(artifacts / "provenance.json", report)
    (artifacts / "SHA256SUMS").write_text("".join(
        f"{sha256(path)}  {path.name}\n"
        for path in sorted(artifacts.iterdir()) if path.is_file() and path.name != "SHA256SUMS"))
    print("Build verified as an EXPERIMENT. Device compatibility is NOT established.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("variant", choices=("reference", "kernelsu-next"))
    main(parser.parse_args().variant)
