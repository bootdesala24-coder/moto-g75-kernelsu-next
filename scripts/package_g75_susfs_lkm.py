#!/usr/bin/env python3
"""Package only a successful, statically checked G75 SUSFS LKM build."""
import argparse
import base64
import hashlib
import json
import subprocess
from pathlib import Path

EXPECTED_RELEASE = "6.6.87-android15-8-lab-4k"
EXPECTED_KERNEL_COMMIT = "88d70c0b44bff103947b599e40bb36bd5af92891"
EXPECTED_KSU_COMMIT = "11c5ff88ed5da6dde1ffef055335352a37c36ae6"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--template", type=Path, default=Path("scripts/g75-susfs-lkm.sh.in"))
    args = parser.parse_args()
    lkm = args.input / "lkm"
    module_path = lkm / "susfs_guard_lkm-g75-6.6.87.ko"
    report_path = lkm / "inspection.json"
    report = json.loads(report_path.read_text())
    payload = module_path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    require(payload.startswith(b"\x7fELF"), "Module is not ELF")
    require(report["module_sha256"] == digest and report["module_size"] == len(payload),
            "Module hash or length differs from the inspection")
    require(report["new_kernel_run"] == args.run_id, "Wrong Actions run")
    require(report["kernel_release"] == EXPECTED_RELEASE
            and report["kernel_source_commit"] == EXPECTED_KERNEL_COMMIT
            and report["ksu_source_commit"] == EXPECTED_KSU_COMMIT
            and report["ksu_version"] == 33808 and report["ksu_uapi"] == 7,
            "Unexpected build inputs")
    require(report["susfs_version"] == "v2.3.0"
            and report["same_kernel_config_as_reference"]
            and report["matching_exported_symbols"] == 9110,
            "Unexpected version or reference comparison")
    require(report["versioned_imports"] > 0 and report["matched_core_crcs"] > 0
            and not report["core_crc_mismatches"]
            and not report["undefined_absent_from_reference_map_and_exports"],
            "Incomplete symbol or CRC verification")
    require(report["hardware_tested"] is False and report["runtime_load_verified"] is False,
            "Unexpected runtime verification claim")
    template = args.template.read_text()
    require(template.count("@MODULE_SHA256@") == 1, "Invalid helper template")
    encoded = base64.encodebytes(payload).decode("ascii")
    contents = template.replace("@MODULE_SHA256@", digest).rstrip() + "\n\n__G75_SUSFS_LKM_PAYLOAD__\n" + encoded
    args.output.mkdir(parents=True, exist_ok=True)
    output = args.output / "G75-SUSFS-GKI-LKM-v2.3.0-experimental.sh"
    output.write_text(contents)
    subprocess.run(["sh", "-n", str(output)], check=True)
    marker = "\n__G75_SUSFS_LKM_PAYLOAD__\n"
    require(contents.count(marker) == 1 and base64.b64decode(contents.split(marker)[1], validate=False) == payload,
            "The embedded module did not round-trip")
    (args.output / "inspecao.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    (args.output / "LEIA-ME.txt").write_text(
        "Moto G75 sorap - SUSFS v2.3.0 GKI-LKM experimental\n"
        "Criado para kernel 6.6.87-android15-8-lab-4k e KernelSU Next 33808/UAPI 7.\n"
        "Somente testes estaticos; nao carregado no aparelho.\n"
        "Este arquivo nao e uma imagem boot e nao grava particoes.\n"
        "Sem argumentos, mostra diagnostico. 'testar' tenta carregar apenas nesta sessao.\n"
        "O script nao configura carregamento automatico.\n"
        "Se um modulo experimental causar instabilidade, reinicie o aparelho.\n"
        f"SHA-256 do modulo incorporado: {digest}\n"
        f"Compilacao GitHub Actions: {args.run_id}\n")
    entries = sorted(p for p in args.output.iterdir() if p.is_file())
    (args.output / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in entries))
    print(f"Packaged {output.name}; embedded module sha256 {digest}")


if __name__ == "__main__":
    main()
