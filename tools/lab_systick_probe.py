"""Verify a synthetic Cortex-M4 SysTick exception in Renode."""

import argparse
import json
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

IMAGE = (
    "antmicro/renode@sha256:"
    "7905c3295be5b35a934ddb353e43e47e64c073b97da248d378b13c664b9fb061"
)
PLATFORM = """flash: Memory.MappedMemory @ sysbus 0x00000000
    size: 0x10000

ram: Memory.MappedMemory @ sysbus 0x20000000
    size: 0x10000

nvic: IRQControllers.NVIC @ sysbus 0xE000E000
    systickFrequency: 1000000
    IRQ -> cpu@0

cpu: CPU.CortexM @ sysbus
    cpuType: "cortex-m4"
    nvic: nvic
"""
MONITOR = """mach create
machine LoadPlatformDescription @/probe/systick.repl
sysbus LoadBinary @/probe/systick.bin 0x0
sysbus ReadDoubleWord 0x20000000
emulation RunFor "0.002"
sysbus ReadDoubleWord 0x20000000
q
"""


def synthetic_image():
    image = bytearray(0xB0)
    struct.pack_into("<II", image, 0, 0x20001000, 0x81)
    struct.pack_into("<I", image, 15 * 4, 0xA1)
    # Reset enables SysTick and its exception, then spins.
    struct.pack_into(
        "<8H",
        image,
        0x80,
        0x4804,
        0x2132,
        0x6041,
        0x2100,
        0x6081,
        0x2107,
        0x6001,
        0xE7FE,
    )
    struct.pack_into("<I", image, 0x94, 0xE000E010)
    # The SysTick ISR alone can write the sentinel to SRAM.
    struct.pack_into("<4H", image, 0xA0, 0x4802, 0x215A, 0x6001, 0xE7FE)
    struct.pack_into("<I", image, 0xAC, 0x20000000)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    name = f"bilresa-systick-{uuid4().hex[:12]}"
    with TemporaryDirectory(prefix="bilresa-systick-") as directory:
        path = Path(directory)
        (path / "systick.bin").write_bytes(synthetic_image())
        (path / "systick.repl").write_text(PLATFORM, encoding="utf-8")
        (path / "systick.resc").write_text(MONITOR, encoding="utf-8")
        command = [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--network",
            "none",
            "--mount",
            f"type=bind,source={path},target=/probe,readonly",
            "--entrypoint",
            "timeout",
            IMAGE,
            "30",
            "renode",
            "--disable-xwt",
            "--plain",
            "--console",
            "/probe/systick.resc",
        ]
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=40, check=False
            )
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["docker", "rm", "-f", name],
                capture_output=True,
                check=False,
                timeout=15,
            )
            raise
    values = re.findall(r"^0x[0-9A-Fa-f]{8}$", result.stdout, re.M)
    passed = result.returncode == 0 and [int(value, 16) for value in values] == [
        0,
        0x5A,
    ]
    args.out.write_text(
        json.dumps(
            {
                "schema": "bilresa-cortex-m-systick/1",
                "run_id": name,
                "backend": "renode",
                "hardware_claim": "none",
                "image": "synthetic",
                "status": "passed" if passed else "failed",
                "systick_vector": 15,
                "sram_observations": values,
                "emulated_seconds": 0.002,
                "stdout": result.stdout,
                "stderr": result.stderr,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
