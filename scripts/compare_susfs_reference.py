#!/usr/bin/env python3
"""Compare a built-in SUSFS experiment to the same GKI reference source."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate import compare, sha256


def checked_build(path, variant, expected_run, expected_commit):
    for line in (path / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        if Path(name).name != name or sha256(path / name) != digest:
            raise ValueError(f"Artifact digest mismatch: {name}")
    data = json.loads((path / "provenance.json").read_text())
    if (data.get("variant") != variant or not data.get("build_succeeded")
            or str(data.get("run_id")) != expected_run
            or data.get("workflow_commit") != expected_commit):
        raise ValueError(f"Unexpected build provenance: {variant}")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--susfs", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    ref = checked_build(args.reference, "reference", "53065539032",
                        "b21914bba59f7d43e121ea597ff2f83cc8329ceb")
    mod = checked_build(args.susfs, "kernelsu-next", "53165119411",
                        "f8af9f8a74708064b33624969e79a7d485e2904d")
    for key in ("kernel", "clang", "upstream_reference"):
        if ref["sources"][key] != mod["sources"][key]:
            raise ValueError(f"Reference source pin differs: {key}")
    if mod.get("susfs_source_commit") != "51df29b77b40581f823d322bb3948260049b9060":
        raise ValueError("Unexpected SUSFS source")
    if mod.get("ksu_fork_commit") != "cf82e4a3c4f5080588c4a50efc6b23b7d33e3ec1":
        raise ValueError("Unexpected KernelSU fork")
    diff = compare(args.reference, args.susfs)
    changes = diff["config_changes"]
    unexpected = {key: value for key, value in changes.items()
                  if key != "CONFIG_KSU" and not key.startswith("CONFIG_KSU_")}
    passed = not (diff["removed"] or diff["changed"] or diff["added"] or unexpected)
    result = {
        "passed": passed,
        "scope": "Static comparison of all exported symbol CRCs, export classes and namespaces and final kernel configuration; not a hardware test",
        "reference_run": "53065539032",
        "susfs_run": "53165119411",
        "reference_symbols": diff["reference_symbols"],
        "susfs_symbols": diff["modified_symbols"],
        "removed": diff["removed"],
        "changed": diff["changed"],
        "added": diff["added"],
        "config_changes": changes,
        "unexpected_non_ksu_config_changes": unexpected,
        "hardware_tested": False,
        "installable": False,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
