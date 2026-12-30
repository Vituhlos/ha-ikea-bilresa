"""Regression controls for the local Stage 6 research and packet evidence."""

from ipaddress import IPv6Address
from itertools import islice
import struct
import zipfile

import pytest
from tests.lab.agentlab import arm_bridge
from tools.virtual_matter.campaign_catalog import entry, export
from tools.virtual_matter.engine import ExperimentRequest, dump, validate_request
from tools.virtual_matter.firmware_sweep import (
    PRESET,
    SCHEMA,
    batch_recording,
    generate,
)
from tools.virtual_matter.thread_matter import correlate, forwarding_control


def test_batch_preserves_per_device_electrical_plan():
    cases = [generate(seed)[1] for seed in range(16)]
    batch = batch_recording(cases)
    converted = arm_bridge.to_harness(batch)
    for original in cases:
        solo = arm_bridge.to_harness(original)["device"]["scenario"]
        runner = converted[original["id"]]["scenario"]
        if "id" in solo:
            solo = {**solo, "id": original["id"]}
        assert runner == solo


def test_reproduction_bundle_contains_only_requested_recording(tmp_path):
    run_id = "1234567890abcdef"
    directory = tmp_path / run_id
    directory.mkdir()
    recording = generate(0)[1]
    dump(directory / "recording.json", recording)
    dump(
        directory / "sweep.json",
        {
            "schema": SCHEMA,
            "run_id": run_id,
            "generator": PRESET,
            "model_code": {},
            "registered_profiles": [],
            "cases": [{"seed": 0, "recording": "recording.json", "status": "match"}],
        },
    )
    destination = tmp_path / "reproduction.zip"
    export(entry(tmp_path, run_id), 0, destination)
    with zipfile.ZipFile(destination) as bundle:
        assert set(bundle.namelist()) == {"evidence.json", "recording.json"}
    with pytest.raises(FileExistsError):
        export(directory, 0, destination)
    with pytest.raises(ValueError):
        entry(tmp_path, "../elsewhere")


def test_sweep_generation_is_deterministic_and_has_distinct_inputs():
    first = tuple(generate(seed) for seed in range(100))
    assert tuple(generate(seed) for seed in range(100)) == first
    assert len({str(recording["ops"]) for _, recording in first}) >= 95
    for _, recording in islice(first, 0, 100, 8):
        validate_request(ExperimentRequest(("fast",), recording))


def pcap(path, frames, ethernet=False):
    data = struct.pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 1536, 1 if ethernet else 101)
    for stamp, src, dst, sport, dport, payload in frames:
        word = struct.pack(
            "!IHBB", 6 << 28, len(payload) + 8, 17, 64 if ethernet else 63
        )
        udp = struct.pack("!4H", sport, dport, len(payload) + 8, 0) + payload
        frame = word + IPv6Address(src).packed + IPv6Address(dst).packed + udp
        if ethernet:
            frame = bytes(12) + b"\x86\xdd" + frame
        data += struct.pack("<4I", 10, stamp, len(frame), len(frame)) + frame
    path.write_bytes(data)


def test_packet_proof_requires_payload_and_direction_match(tmp_path):
    peer, endpoint = "fd00::1", "fd01::2"
    outgoing = (1000, peer, endpoint, 42100, 5540, b"request")
    incoming = (3000, endpoint, peer, 5540, 42100, b"response")
    pcap(tmp_path / "eth0.pcap", [outgoing, incoming], ethernet=True)
    pcap(
        tmp_path / "wpan0.pcap",
        [
            (1100, *outgoing[1:]),
            (3100, *incoming[1:-1], b"unrelated"),
        ],
    )
    row = correlate(tmp_path, {"pair": endpoint})["pair"]
    assert row["to_device"] == 1
    assert row["from_device"] == 0
    assert row["infrastructure_peers"] == [peer]


def test_route_control_always_removes_blackhole(monkeypatch):
    from tools.virtual_matter import thread_matter

    calls = []
    results = iter(
        [
            {"status": "read", "event_numbers": ["1"]},
            {"status": "timeout"},
            {"status": "read", "event_numbers": ["1"]},
        ]
    )
    monkeypatch.setattr(thread_matter, "docker", lambda *args: calls.append(args))
    monkeypatch.setattr(thread_matter, "endpoint_read", lambda *_args: next(results))
    result = forwarding_control("router", "ha", "fd01::2", 1)
    assert result["passed"]
    assert [row[-3:] for row in calls] == [
        ("add", "blackhole", "fd01::2/128"),
        ("del", "blackhole", "fd01::2/128"),
    ]
