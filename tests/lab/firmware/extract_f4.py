"""Copy the observable fields of the phase-4 vectors into the lab fixture.

    python tests/lab/firmware/extract_f4.py <path>/vectors.json

The research archive stays outside the repository. This script only copies
fields; it runs no model and computes no expectation. It drops everything that
points into the original binary (instruction addresses, state dumps).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ARCHIVE_SHA256 = "dd07c0efb3c04daf310f356d3b4f8e4c06f5d721a0cd265c95029d5541144c9b"
IMAGE_SHA256 = "e3fba53993e0c19dd5860e1f0a34c5473094b72478e5ebe06803593c2339d421"
OUT = Path(__file__).parent / "fixtures" / "e2489_f4.json"


def extract(source: Path) -> dict:
    raw = source.read_bytes()
    vectors = json.loads(raw)
    cases = [
        {
            "case_id": vector["id"],
            "edges": vector["edges"],  # [tick, line, pressed 1/0]
            "through_tick": vector["through_tick"],
            "operating_gate": vector["gate"],
            "events": [event[:4] for event in vector["events"]],
            "internal": vector["internal"],  # [tick, descriptor id, type, count]
        }
        for vector in vectors
    ]
    return {
        "format": "lab-firmware-vectors/0",
        "status": (
            "provisional: a LAB-02a precursor, not the public Capture v2 contract; "
            "see README.md for the mapping LAB-01 has to confirm"
        ),
        "clock_mode": "firmware_ticks",
        "provenance": {
            # Proposed mapping onto the four Capture v2 classes: the stimulus is
            # chosen by the lab (synthetic_spec). LAB-01 decides the final value.
            "capture_class_proposed": "synthetic_spec",
            "evidence_source": {
                "kind": "firmware_emulated",
                "not": "recorded_raw",
                "phase": "F4",
                "report": "BILRESA-firmware-faze-4.md",
                "archive": "BILRESA-firmware-faze-4-podklady.zip",
                "archive_sha256": ARCHIVE_SHA256,
                "source_file": "vectors.json",
                "source_file_sha256": hashlib.sha256(raw).hexdigest(),
            },
            "firmware": {
                "model": "E2489",
                "vid": "0x117C",
                "pid": "0x8001",
                "pid_source": (
                    "research phase 1 report (REPORT.md, E2489 0x117C / 0x8001), not "
                    "stated in the F4 report; confirmed by the owner for LAB-02a"
                ),
                "firmware_version": "1.9.15",
                "sw_version": 17367055,
                "image_sha256": IMAGE_SHA256,
            },
            "tick_semantics": (
                "integer firmware ticks on the emulation's 20-tick scan grid; the "
                "length of a tick in seconds is UNKNOWN"
            ),
            "scan_conventions": [
                "first scan at tick 0 (emulation host convention)",
                "an input at a scan tick is applied before that scan (host convention)",
                "scans stay on the common grid while the timer is stopped (host "
                "convention)",
                "EP2 is scanned before EP1 in one tick: the order of the descriptor "
                "list in the emulation, not a delivery-time guarantee",
            ],
            "operating_gate": (
                "operating_gate is the operating-condition byte of the report; the "
                "second condition byte is assumed to be 0; static for a run"
            ),
            "fields": (
                "edges=[tick, line, pressed(1)/released(0)]; events=[tick, endpoint, "
                "name, count]; internal=[tick, descriptor id, packet type, count]"
            ),
        },
        "cases": cases,
    }


if __name__ == "__main__":
    data = extract(Path(sys.argv[1]))
    OUT.parent.mkdir(exist_ok=True)
    # One case per line keeps the file small and a diff readable.
    head = {key: value for key, value in data.items() if key != "cases"}
    rows = ",\n".join(
        "  " + json.dumps(case, separators=(",", ":")) for case in data["cases"]
    )
    text = json.dumps(head, indent=1)[:-2] + ',\n "cases": [\n' + rows + "\n ]\n}\n"
    OUT.write_text(text, encoding="utf-8")
    print(f"{len(data['cases'])} cases -> {OUT}")
