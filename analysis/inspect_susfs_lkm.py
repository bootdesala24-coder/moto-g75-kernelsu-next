#!/usr/bin/env python3
"""Static inspection of the official SUSFS LKM against the known G75 build."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "analysis"))
import inspect_modules
from validate import check_config, sha256, symbols

MODULE_SHA256 = "282a85b62ef69b587fd19e11e0216bf5f3cf478dc82ecbda6a8ff6fbcbea51ae"
RUN_ID = "53065539032"
COMMIT = "b21914bba59f7d43e121ea597ff2f83cc8329ceb"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inspect(build, module):
    build = build.resolve()
    module = module.resolve()
    for line in (build / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        require(Path(name).name == name and sha256(build / name) == digest,
                f"Build manifest mismatch: {name}")
    provenance = json.loads((build / "provenance.json").read_text())
    require(provenance.get("variant") == "kernelsu-next"
            and provenance.get("build_succeeded")
            and str(provenance.get("run_id")) == RUN_ID
            and provenance.get("workflow_commit") == COMMIT
            and provenance.get("kernel_release") == "6.6.87-android15-8-lab-4k"
            and provenance.get("ksu_version") == 33808
            and provenance.get("ksu_uapi") == 7, "Unexpected G75 reference build")
    cfg = check_config(build / "kernel.config", "kernelsu-next")
    require(cfg.get("CONFIG_KSU_SUSFS", "n") == "n",
            "Built-in SUSFS must be absent from the LKM baseline")
    require(sha256(module) == MODULE_SHA256, "Unexpected official module SHA-256")
    inspect_modules.BASE = module.parent
    inspect_modules.CERTIFICATE = build / "upstream-gki.pem"
    record = inspect_modules.inspect(module)
    info = record["modinfo"]
    require("susfs_guard_lkm" in info.get("name", []), "Unexpected module name")
    require("GPL" in info.get("license", []), "Unexpected module license")
    require(any("v2.3.0" in x for x in info.get("description", [])),
            "Unexpected SUSFS module description")
    # Optimized code can construct this string without a contiguous ELF literal.
    # Mode is established from the official release/source, not a raw-byte search.
    variant_literal_present = b"GKI-LKM" in module.read_bytes()
    core = symbols(build / "Module.symvers")
    all_kernel_symbols = set()
    for line in (build / "System.map").read_text().splitlines():
        fields = line.split()
        if len(fields) == 3:
            all_kernel_symbols.add(fields[2])
    checked = {}
    missing_in_exports = {}
    mismatches = {}
    for name, expected in record["versions"].items():
        if name in core:
            checked[name] = {"module_crc": expected, "kernel_crc": core[name]["crc"]}
            if expected.lower() != core[name]["crc"].lower():
                mismatches[name] = checked[name]
        else:
            missing_in_exports[name] = expected
    undefined = set(record["undefined"])
    weak = set(record["weak_undefined"])
    unresolved = sorted(name for name in undefined
                        if name not in core and name not in all_kernel_symbols)
    report = {
        "target": "Moto G75 XT2437-1, sorap, W1UQ36H.73-38",
        "kernel_reference_run": RUN_ID,
        "kernel_reference_commit": COMMIT,
        "kernel_release": provenance["kernel_release"],
        "official_ksu_code": provenance["ksu_version"],
        "susfs_mode": "GKI-LKM",
        "gki_lkm_literal_present_in_module": variant_literal_present,
        "mode_evidence": "Official v3.5.0 source and versioned release asset; runtime report untested",
        "official_release": "v3.5.0",
        "module_sha256": record["sha256"],
        "module_size": record["size"],
        "module_info": info,
        "signature": record["signature"],
        "kernel_config": {k: cfg.get(k, "n") for k in (
            "CONFIG_MODULES", "CONFIG_MODVERSIONS", "CONFIG_MODULE_SIG",
            "CONFIG_MODULE_SIG_FORCE", "CONFIG_MODULE_SIG_PROTECT",
            "CONFIG_CFI_CLANG", "CONFIG_DEBUG_INFO_BTF", "CONFIG_KSU",
            "CONFIG_KSU_SUSFS")},
        "versioned_imports": len(record["versions"]),
        "versioned_core_exports_checked": len(checked),
        "core_crc_mismatches": mismatches,
        "versioned_imports_not_in_export_table": missing_in_exports,
        "undefined_symbol_count": len(undefined),
        "weak_undefined_count": len(weak),
        "undefined_absent_from_reference_system_map_and_exports": unresolved,
        "static_identity_checks_passed": True,
        "hardware_tested": False,
        "safe_to_load_established": False,
        "scope": ("Metadata and static comparison only. Official ksud binds some "
                  "symbols at load time; System.map is not a runtime loading test. "
                  "No signature, module policy or SELinux setting is altered."),
    }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--module", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = inspect(args.build, args.module)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
