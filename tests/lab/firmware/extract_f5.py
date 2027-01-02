"""Copy the observable fields of the phase-5 scenarios into the lab fixture.

    python tests/lab/firmware/extract_f5.py <scenarios.json> <expectations.json> <logs>

The research archive stays outside the repository. This script only copies fields;
it runs no model and computes no expectation. The only change it makes to a value
is to give the two indicator-driver calls neutral names, because the archive names
them after code addresses of the original binary. From each log it copies only the
ticks of the Switch requests and of the indicator calls (``logged``), which the
stored expectations leave out for most cases, and the hash of the log file.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ARCHIVE_SHA256 = "46b866fb480968cfc1a9e8c7a9d331a1bee6fcbaaf7519457f1398ec405411e8"
IMAGE_SHA256 = "2f7171fd83b90858e1149a074c25485fd8ed7d354473c1a92310c6cfdb0c65ba"
OUT = Path(__file__).parent / "fixtures" / "e2490_f5.json"
# The archive names the two driver calls after the addresses of their functions.
NEUTRAL = {"led_ac50": "indicator_a", "led_abf0": "indicator_b"}
KEPT = (
    "directions",
    "events",
    "event_ticks",
    "queue_ticks",
    "slot_at_last_drain",
    "transient_19",
    "selectors",
    "led",
    "led_order",
)


def extract(scenarios_path: Path, expectations_path: Path, logs: Path) -> dict:
    scenarios_raw, expectations_raw = (
        scenarios_path.read_bytes(),
        expectations_path.read_bytes(),
    )
    scenarios, expectations = json.loads(scenarios_raw), json.loads(expectations_raw)
    cases = []
    for case_id, plan in scenarios.items():
        expected = {k: v for k, v in expectations[case_id].items() if k in KEPT}
        if "led_order" in expected:
            expected["led_order"] = [
                [NEUTRAL[name], index, arg]
                for name, index, arg in expected["led_order"]
            ]
        log_bytes = (logs / f"{case_id}.json").read_bytes()
        log = json.loads(log_bytes)
        cases.append(
            {
                "case_id": case_id,
                "active_groups": plan["flags"],
                "operations": plan["operations"],
                "expected": expected,
                "logged": {
                    "source_log_sha256": hashlib.sha256(log_bytes).hexdigest(),
                    # [tick, endpoint, name, count] of each request at the scheduler
                    "events": [[e[0], e[1], e[2], e[3]] for e in log["events"]],
                    # [tick, kind, index, arg] of each indicator-driver call
                    "indicator": [
                        [led[0], NEUTRAL[led[1]], led[2], led[3]] for led in log["led"]
                    ],
                },
            }
        )
    return {
        "format": "lab-firmware-vectors/0",
        "status": (
            "provisional: a LAB-02b precursor, not the public Capture v2 contract; "
            "see README.md for the mapping LAB-01 has to confirm"
        ),
        "clock_mode": "firmware_ticks",
        "provenance": {
            "capture_class_proposed": "synthetic_spec",
            "evidence_source": {
                "kind": "firmware_emulated",
                "not": "recorded_raw",
                "phase": "F5",
                "report": "BILRESA-firmware-faze-5.md",
                "archive": "BILRESA-firmware-faze-5-podklady.zip",
                "archive_sha256": ARCHIVE_SHA256,
                "scenarios_sha256": hashlib.sha256(scenarios_raw).hexdigest(),
                "expectations_sha256": hashlib.sha256(expectations_raw).hexdigest(),
            },
            "firmware": {
                "model": "E2490",
                "vid": "0x117C",
                "pid": "0x8000",
                "firmware_version": "1.9.15",
                "sw_version": 17367055,
                "image_sha256": IMAGE_SHA256,
            },
            "tick_semantics": (
                "integer firmware ticks of the emulation host; an electrical edge may "
                "fall between ticks (quarter ticks). The length of a tick in seconds "
                "is UNKNOWN"
            ),
            "operations": (
                "[tick, op, args...]: ab = set the encoder lines to 'AB' (two bits, A "
                "first), sample = one run of the sampling task, read_queue = one "
                "consumer pass, expire d = batch timer d fires, work = run the oldest "
                "queued timer work, buttons c g = one scan of the centre and group "
                "contacts (true = pressed), group_packet = a group-change packet put "
                "in by the host. A timer deadline with no explicit expire/work fires "
                "after the operations of its tick (input-first)."
            ),
            "expected": (
                "events=[endpoint, name, count]; event_ticks follow events; led and "
                "led_order are the indicator-driver calls [index, arg] and [kind, "
                "index, arg] (kind neutral; optics UNKNOWN); slot_at_last_drain and "
                "transient_19 are diagnostics"
            ),
        },
        "cases": cases,
    }


if __name__ == "__main__":
    data = extract(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
    OUT.parent.mkdir(exist_ok=True)
    # One case per line keeps the file small and a diff readable.
    head = {key: value for key, value in data.items() if key != "cases"}
    rows = ",\n".join(
        "  " + json.dumps(case, separators=(",", ":")) for case in data["cases"]
    )
    text = json.dumps(head, indent=1)[:-2] + ',\n "cases": [\n' + rows + "\n ]\n}\n"
    OUT.write_text(text, encoding="utf-8")
    print(f"{len(data['cases'])} cases -> {OUT}")
