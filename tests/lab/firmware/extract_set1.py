"""Copy the observable fields of held-out set 1 and the confirmatory experiments.

    python tests/lab/firmware/extract_set1.py <research>/heldout-lab

Held-out set 1 was a blind test of the phase-4/5 models; after it was scored it
became training data, together with the experiments that explained its
mismatches. The logs of the emulation host are the ground truth here: this script
copies the scenario and the observable fields of its log (Switch requests,
indicator calls, button packets, selectors), drops everything that points into the
original binary (addresses, state dumps) and runs no model. A case whose log
records a failure of the host is left out and named in the provenance.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).parent / "fixtures"
OUT_E2489 = HERE / "e2489_set1.json"
OUT_E2490 = HERE / "e2490_set1.json"
# The archive names the two driver calls after the addresses of their functions.
NEUTRAL = {"led_ac50": "indicator_a", "led_abf0": "indicator_b"}
# (scenario file, log directory, case-id prefixes kept, evidence label)
E2489_SOURCES = (
    ("heldout/heldout_e2489.json", "out/full4", ("",), "heldout-set-1"),
    ("experiments/b_e2489.json", "out/expB1", ("B1-", "B2-", "B3-", "B4-"), "exp-B"),
)
E2490_SOURCES = (
    ("heldout/heldout_e2490.json", "out/full5", ("",), "heldout-set-1"),
    ("experiments/a_e2490.json", "out/expA1", ("",), "exp-A"),
    ("experiments/bd_e2490.json", "out/expB2", ("B5-",), "exp-B"),
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _one_subscriber(packets: list[list]) -> list[list[int]]:
    """Each button packet reaches two subscribers; keep the copies of the first."""
    if not packets:
        return []
    first = packets[0][4]
    kept = [p[:4] for p in packets if p[4] == first]
    others = [p[:4] for p in packets if p[4] != first]
    if others and others != kept:
        raise SystemExit("the subscribers saw different button packets")
    return kept


def _provenance(sources: dict, failed: list[str], model: str) -> dict:
    return {
        "capture_class_proposed": "synthetic_spec",
        "evidence_source": {
            "kind": "firmware_emulated",
            "not": "recorded_raw",
            "phase": "held-out set 1 and the confirmatory study (2026-11-24)",
            "role": (
                "training data: set 1 was a blind test of the F4/F5 models; it was "
                "scored, then used with the experiments to correct the models"
            ),
            "ground_truth": "the emulation host's log of each case",
            "sources_sha256": sources,
            "left_out_host_failures": failed,
        },
        "firmware": model,
        "tick_semantics": (
            "integer firmware ticks of the emulation host; the length of a tick in "
            "seconds is UNKNOWN"
        ),
    }


def extract_e2489(root: Path) -> dict:
    cases, sources, failed = [], {}, []
    for scenario_file, log_dir, prefixes, label in E2489_SOURCES:
        raw = (root / scenario_file).read_bytes()
        sources[scenario_file] = _sha(raw)
        for scenario in json.loads(raw):
            case_id = scenario["id"]
            if not case_id.startswith(prefixes):
                continue
            log_bytes = (root / log_dir / f"{case_id}.json").read_bytes()
            log = json.loads(log_bytes)
            if log.get("failure"):
                failed.append(f"{label}/{case_id}: {log['failure']['reason']}")
                continue
            cases.append(
                {
                    "case_id": case_id,
                    "evidence": label,
                    "edges": scenario["edges"],
                    "through_tick": scenario["end"],
                    "operating_gate": scenario["gate"],
                    "events": [e[:4] for e in log["events"]],
                    "internal": [p[:4] for p in log["internal"]],
                    "source_log_sha256": _sha(log_bytes),
                }
            )
    provenance = _provenance(sources, failed, "E2489 1.9.15 (PID 0x8001)")
    provenance["fields"] = (
        "edges=[tick, line, pressed(1)/released(0)]; through_tick = the host's end "
        "tick; events=[tick, endpoint, name, count]; internal=[tick, descriptor "
        "id, packet type, count]"
    )
    return {
        "format": "lab-firmware-vectors/0",
        "provenance": provenance,
        "cases": cases,
    }


def extract_e2490(root: Path) -> dict:
    cases, sources, failed = [], {}, []
    for scenario_file, log_dir, prefixes, label in E2490_SOURCES:
        raw = (root / scenario_file).read_bytes()
        sources[scenario_file] = _sha(raw)
        for case_id, plan in json.loads(raw).items():
            if not case_id.startswith(prefixes):
                continue
            log_bytes = (root / log_dir / f"{case_id}.json").read_bytes()
            log = json.loads(log_bytes)
            if log.get("failure"):
                failed.append(f"{label}/{case_id}: {log['failure']['reason']}")
                continue
            cases.append(
                {
                    "case_id": case_id,
                    "evidence": label,
                    "active_groups": plan["flags"],
                    "initial_selector": plan.get("selector", 1),
                    "operations": plan["operations"],
                    "logged": {
                        "source_log_sha256": _sha(log_bytes),
                        "events": [e[:4] for e in log["events"]],
                        "indicator": [
                            [led[0], NEUTRAL[led[1]], led[2], led[3]]
                            for led in log["led"]
                        ],
                        "button_packets": _one_subscriber(log["button_packets"]),
                        # the host records the selector after its own group packets
                        "host_selectors": log["selectors"],
                    },
                }
            )
    provenance = _provenance(sources, failed, "E2490 1.9.15 (PID 0x8000)")
    provenance["fields"] = (
        "operations as in e2490_f5.json; initial_selector = the selector byte the "
        "host wrote before the run (1 unless the experiment set it); logged.events="
        "[tick, endpoint, name, count]; logged.indicator=[tick, kind, index, arg] "
        "(kind neutral, optics UNKNOWN); logged.button_packets=[tick, descriptor id "
        "(2 centre, 0 group contact), type, count]; logged.host_selectors = the "
        "selector after each group_packet operation"
    )
    return {
        "format": "lab-firmware-vectors/0",
        "provenance": provenance,
        "cases": cases,
    }


def write(data: dict, out: Path) -> None:
    # One case per line keeps a diff readable.
    head = {key: value for key, value in data.items() if key != "cases"}
    rows = ",\n".join(
        "  " + json.dumps(case, separators=(",", ":")) for case in data["cases"]
    )
    text = json.dumps(head, indent=1)[:-2] + ',\n "cases": [\n' + rows + "\n ]\n}\n"
    out.write_text(text, encoding="utf-8")
    print(f"{len(data['cases'])} cases -> {out}")


if __name__ == "__main__":
    lab = Path(sys.argv[1])
    write(extract_e2489(lab), OUT_E2489)
    write(extract_e2490(lab), OUT_E2490)
