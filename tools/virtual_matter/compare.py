"""Compare full HA phases with matching firmware reporting and scope."""

import argparse
import json
from pathlib import Path
from statistics import median

SWITCH_IDS = {
    "InitialPress": 1,
    "LongPress": 2,
    "ShortRelease": 3,
    "LongRelease": 4,
    "MultiPressOngoing": 5,
    "MultiPressComplete": 6,
}


def read(path, schema):
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("schema") != schema:
        raise ValueError(f"{path.name} uses an unsupported schema")
    return raw


def compare(firmware, reports):
    digest = firmware["recording_sha256"]
    intended = {
        name: [
            (row["endpoint"], SWITCH_IDS[row["event"]])
            for row in actor["protocol_template"]["events"]
        ]
        for name, actor in firmware["devices"].items()
        if actor.get("protocol_template") and actor["status"] in {"ready", "match"}
    }
    compared = []
    for report in reports:
        if report["status"] != "passed":
            raise ValueError("HA report did not complete successfully")
        phases = []
        for phase in report["runs"]:
            if "devices" not in phase:
                phases.append(
                    {
                        "phase": phase["scenario"],
                        "status": "unsupported",
                        "reason": "partial playback or outage-only phase",
                    }
                )
                continue
            if phase["recording_sha256"] != digest or set(phase["devices"]) != set(
                intended
            ):
                raise ValueError(
                    "input digest or actor set does not match the firmware observation"
                )
            actors = {}
            for name, observed in phase["devices"].items():
                events = observed["matter_events"]
                actual = [(row["endpoint_id"], row["event_id"]) for row in events]
                counts = [int(row["event_number"]) for row in events]
                target = observed["target"]
                actors[name] = {
                    "status": "match" if actual == intended[name] else "mismatch",
                    "events": len(events),
                    "duplicate_event_numbers": len(counts) - len(set(counts)),
                    "target": {
                        key: value
                        for key, value in target.items()
                        if key != "verified_elapsed_ms"
                    },
                    "target_observed_elapsed_ms": target["verified_elapsed_ms"],
                }
            phases.append(
                {
                    "phase": phase["scenario"],
                    "event_source": phase["event_source"],
                    "status": "match"
                    if all(row["status"] == "match" for row in actors.values())
                    else "mismatch",
                    "actors": actors,
                }
            )
        complete = [phase for phase in phases if "actors" in phase]
        compared.append(
            {
                "run_id": report.get("run_id"),
                "phases": phases,
                "median_target_observed_ms": median(
                    max(
                        actor["target_observed_elapsed_ms"]
                        for actor in phase["actors"].values()
                    )
                    for phase in complete
                ),
            }
        )
    if len(compared) == 2:
        groups = [
            {phase["phase"]: phase for phase in report["phases"] if "actors" in phase}
            for report in compared
        ]
        common = sorted(groups[0].keys() & groups[1].keys())
        parity = {
            label: {
                actor: groups[0][label]["actors"][actor]["target"]
                == groups[1][label]["actors"][actor]["target"]
                for actor in intended
            }
            for label in common
        }
    else:
        parity = {}
    return {
        "schema": "bilresa-experiment-comparison/1",
        "hardware_claim": "none",
        "recording_sha256": digest,
        "matched_backends": compared,
        "target_parity": parity,
        "original_firmware_status": {
            name: actor["status"] for name, actor in firmware["devices"].items()
        },
        "time_domain": "ha_poll_elapsed_from_per_phase_playback_start",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    comparison = compare(
        read(args.firmware, "bilresa-firmware-observation/1"),
        [read(path, "bilresa-virtual-lab-report/1") for path in args.reports],
    )
    args.out.write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
    mismatch = any(
        phase["status"] == "mismatch"
        for report in comparison["matched_backends"]
        for phase in report["phases"]
    )
    return int(
        mismatch
        or any(not all(row.values()) for row in comparison["target_parity"].values())
    )


if __name__ == "__main__":
    raise SystemExit(main())
