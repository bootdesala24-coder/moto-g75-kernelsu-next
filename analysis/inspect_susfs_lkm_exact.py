#!/usr/bin/env python3
"""Inspect an exact-source G75 SUSFS LKM; this does not load it."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "analysis"))
import inspect_modules
from validate import check_config, sha256, symbols

REFERENCE_RUN = "53065539032"
REFERENCE_COMMIT = "b21914bba59f7d43e121ea597ff2f83cc8329ceb"
KERNEL_COMMIT = "88d70c0b44bff103947b599e40bb36bd5af92891"
KSU_COMMIT = "11c5ff88ed5da6dde1ffef055335352a37c36ae6"
EXPECTED_RELEASE = "6.6.87-android15-8-lab-4k"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified_build(path):
    for line in (path / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        require(Path(name).name == name and sha256(path / name) == digest,
                f"Bad manifest entry: {name}")
    result = json.loads((path / "provenance.json").read_text())
    require(result.get("build_succeeded") and result.get("variant") == "kernelsu-next",
            "Not a completed built-in KernelSU build")
    require(result.get("kernel_release") == EXPECTED_RELEASE
            and result.get("ksu_version") == 33808
            and result.get("ksu_uapi") == 7
            and result["sources"]["kernel"]["commit"] == KERNEL_COMMIT
            and result["sources"]["kernelsu"]["commit"] == KSU_COMMIT,
            "Unexpected source or device version")
    cfg = check_config(path / "kernel.config", "kernelsu-next")
    require(cfg.get("CONFIG_KSU_SUSFS", "n") == "n",
            "Reference kernel already contains built-in SUSFS")
    return result, cfg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--built", type=Path, required=True)
    parser.add_argument("--module", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    reference, built, module = (x.resolve() for x in (args.reference, args.built, args.module))
    old, old_cfg = verified_build(reference)
    new, new_cfg = verified_build(built)
    require(str(old.get("run_id")) == REFERENCE_RUN
            and old.get("workflow_commit") == REFERENCE_COMMIT, "Wrong tested reference")
    require(old["sources"] == new["sources"], "Source locks differ")
    require(old_cfg == new_cfg, "Built configuration differs from reference")
    old_symbols = symbols(reference / "Module.symvers")
    new_symbols = symbols(built / "Module.symvers")
    require(old_symbols == new_symbols, "Full exported CRC/class/namespace set differs")
    require(len(old_symbols) == 9110, "Unexpected reference symbol count")
    inspect_modules.BASE = module.parent
    inspect_modules.CERTIFICATE = reference / "upstream-gki.pem"
    record = inspect_modules.inspect(module)
    info = record["modinfo"]
    require("susfs_guard_lkm" in info.get("name", []), "Unexpected module name")
    require("GPL" in info.get("license", []), "Unexpected module license")
    require(any("v2.3.0" in x for x in info.get("description", [])),
            "Unexpected SUSFS version")
    vermagic = info.get("vermagic", [])
    require(len(vermagic) == 1 and vermagic[0].split()[0] == EXPECTED_RELEASE,
            "Module vermagic was not built for the G75 kernel release")
    system_symbols = set()
    for line in (reference / "System.map").read_text().splitlines():
        fields = line.split()
        if len(fields) == 3:
            system_symbols.add(fields[2])
    mismatched = {}
    matched = 0
    for name, crc in record["versions"].items():
        actual = old_symbols.get(name)
        if actual:
            matched += 1
            if actual["crc"].lower() != crc.lower():
                mismatched[name] = {"module": crc, "kernel": actual["crc"]}
    unresolved = sorted(name for name in record["undefined"]
                        if name not in old_symbols and name not in system_symbols)
    report = {
        "target": "Moto G75 XT2437-1 / sorap / W1UQ36H.73-38",
        "kernel_release": EXPECTED_RELEASE,
        "kernel_source_commit": KERNEL_COMMIT,
        "ksu_source_commit": KSU_COMMIT,
        "reference_run": REFERENCE_RUN,
        "new_kernel_run": str(new.get("run_id")),
        "new_kernel_workflow_commit": new.get("workflow_commit"),
        "ksu_version": 33808,
        "ksu_uapi": 7,
        "susfs_variant": "GKI-LKM (official source identity; runtime untested)",
        "susfs_version": "v2.3.0",
        "module_sha256": record["sha256"],
        "module_size": record["size"],
        "module_info": info,
        "module_signature": record["signature"],
        "versioned_imports": len(record["versions"]),
        "matched_core_crcs": matched,
        "core_crc_mismatches": mismatched,
        "undefined_symbols": len(record["undefined"]),
        "undefined_absent_from_reference_map_and_exports": unresolved,
        "same_kernel_config_as_reference": old_cfg == new_cfg,
        "matching_exported_symbols": len(old_symbols),
        "kernel_module_protections": {
            key: new_cfg.get(key, "n") for key in (
                "CONFIG_MODULE_SIG", "CONFIG_MODULE_SIG_FORCE",
                "CONFIG_MODULE_SIG_PROTECT", "CONFIG_MODVERSIONS",
                "CONFIG_CFI_CLANG", "CONFIG_SECURITY_SELINUX")},
        "modpost_mode": "KBUILD_MODPOST_WARN=1: unresolved imports are reported; official ksud resolves symbols at load time",
        "hardware_tested": False,
        "runtime_load_verified": False,
        "scope": "Static checks only. Runtime module loading, kallsyms visibility and all functionality remain unverified.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    require(not mismatched, "Kernel module CRC mismatch")
    require(not unresolved, "Required symbols missing from reference System.map")


if __name__ == "__main__":
    main()
