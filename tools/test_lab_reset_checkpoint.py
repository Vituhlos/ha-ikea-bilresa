"""Synthetic controls for the bounded reset debugger."""

import struct

import pytest

pytest.importorskip("unicorn")
pytest.importorskip("capstone")

from tools.lab_reset_checkpoint import (  # noqa: E402
    BASE,
    READY_TO_SLEEP,
    SRAM,
    ResetProbe,
    execute_plan,
)


def make_probe(*, model_sleep_flag=False):
    image = bytearray(0x400)
    struct.pack_into("<II", image, 0x200, SRAM + 0x1000, BASE + 0x241)
    # Load MMIO base, seed r2, clear RTGTS, attempt an unsupported read.
    image[0x240:0x250] = bytes.fromhex("024900235a22cb618a6900bf00000041")
    return ResetProbe(bytes(image), model_sleep_flag=model_sleep_flag)


def test_checkpoint_without_model_stops_at_the_sleep_flag():
    probe = make_probe()
    assert probe.resume()["status"] == "unmodeled_access"
    assert probe.describe_fault()["address"] == hex(READY_TO_SLEEP)
    assert probe.describe_fault()["value"] == "0x0"
    assert probe.instructions == 4


def test_headless_breakpoint_snapshot_watchpoint_and_unmodeled_read():
    probe = make_probe(model_sleep_flag=True)
    probe.breakpoint = BASE + 0x246
    assert probe.resume()["status"] == "breakpoint"
    assert probe.instructions == 3
    assert probe.registers()["r2"] == "0x5a"
    snapshot = probe.snapshot()

    probe.breakpoint = None
    probe.watchpoint = READY_TO_SLEEP
    assert probe.resume()["status"] == "mmio_watchpoint"
    assert probe.ready_to_sleep is False
    assert probe.timeline[-1]["instruction"] == 4

    assert probe.resume(1)["status"] == "unmodeled_access"
    assert probe.describe_fault()["reason"] == "unmodeled_read"
    assert probe.registers()["r2"] == "0x5a"

    probe.restore(snapshot)
    assert probe.instructions == 3
    assert probe.timeline == []
    assert probe.ready_to_sleep is None
    assert probe.breakpoint == BASE + 0x246
    probe.breakpoint = None
    assert probe.read_ram(SRAM, 4) == bytes(4)
    probe.watchpoint = None
    assert probe.resume()["status"] == "unmodeled_access"
    assert probe.instructions == 5
    assert probe.registers()["r2"] == "0x5a"


def test_debug_plan_restores_mailbox_config_and_stops_before_unknown_word():
    image = bytearray(0x400)
    struct.pack_into("<II", image, 0x200, SRAM + 0x1000, BASE + 0x241)
    # Read the modeled IRQ flags, set both, read back and hit an unknown word.
    image[0x240:0x250] = bytes.fromhex("0249886d032088658a6dcb6d00000050")
    probe = ResetProbe(bytes(image), model_sleep_flag=True, mailbox_irq=1)
    results = execute_plan(
        probe,
        [
            {"op": "step", "count": 2},
            {"op": "backup", "name": "mailbox"},
            {"op": "step", "count": 4},
            {"op": "diff", "name": "mailbox"},
            {"op": "restore", "name": "mailbox"},
            {"op": "step", "count": 4},
        ],
    )
    assert results[2] == results[5]
    assert results[2]["fault"]["address"] == "0x5000005c"
    assert results[3]["difference"]["peripheral_changes"] == {"mailbox_irq": [1, 3]}
    assert results[3]["difference"]["changed_ram_bytes"] == 0
    assert probe.registers()["r2"] == "0x3"
