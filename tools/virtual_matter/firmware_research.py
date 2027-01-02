"""Bounded comparisons of electrical recordings against the trusted ARM sandbox."""

from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import subprocess
from uuid import uuid4

from tests.lab.agentlab import arm_bridge, minimize
from tests.lab.agentlab.identity import code_identity, device_identities
from tests.lab.agentlab.recording import sha256_of

from .engine import (
    Session,
    Unsupported,
    bounded_recording,
    document,
    dump,
    normalize,
)

SCHEMA = "bilresa-firmware-campaign/1"
PRESET = "center-group-scan/1"
FIXTURE = Path("tests/fixtures/virtual_lab/switch_channel.json")


def boundary_recordings():
    base = document(FIXTURE)
    for offset in (-20, 0, 20):
        recording = deepcopy(base)
        recording.update(
            id=f"center-group-{offset:+d}",
            devices=[row for row in base["devices"] if row["name"] == "wheel"],
            end_tick=2000,
            ops=[
                {
                    "op": "button",
                    "device": "wheel",
                    "line": line,
                    "at": tick,
                    "pressed": pressed,
                    "group": line,
                }
                for tick, line, pressed in (
                    (200, "group", True),
                    (340, "group", False),
                    (400 + offset, "center", True),
                    (420 + offset, "center", False),
                )
            ],
        )
        yield recording


def signatures(expected, observed):
    """Fingerprint each first divergent pair, excluding volatile run details."""
    differences = {}
    for actor in sorted(expected.keys() & observed.keys()):
        left, right = expected[actor], observed[actor]
        for index in range(max(len(left), len(right))):
            a = left[index] if index < len(left) else None
            b = right[index] if index < len(right) else None
            if a != b:
                evidence = {"actor": actor, "predicted": a, "observed": b}
                differences[sha256_of(evidence)] = {**evidence, "index": index}
                break
    return differences


def reduce_difference(recording, retain, budget):
    """Remove electrical groups only while the same mismatch remains observable."""
    best = deepcopy(recording)
    checks = 0
    while checks < budget:
        groups = minimize.units(best["ops"])
        if len(groups) < 2:
            break
        for group in groups:
            if checks >= budget:
                break
            removed = set(group)
            candidate = {
                **best,
                "ops": [row for i, row in enumerate(best["ops"]) if i not in removed],
            }
            checks += 1
            if retain(candidate):
                best = candidate
                break
        else:
            break
    return best, checks


def campaign(catalog, recordings, arm_lab, budget, known, source):
    directory = catalog.resolve() / uuid4().hex[:16]
    directory.mkdir(parents=True, exist_ok=False)
    report = {
        "schema": SCHEMA,
        "run_id": directory.name,
        "hardware_claim": "none",
        "source": source,
        "model_code": code_identity(),
        "registered_profiles": device_identities(),
        "projection": "actor_endpoint_switch_event_order",
        "evidence": ["simulated", "original_firmware_emulated"],
        "cases": [],
        "findings": {},
    }
    cache = {}

    def compare(recording):
        bounded_recording(recording)
        digest = sha256_of({k: v for k, v in recording.items() if k != "code"})
        if digest in cache:
            return cache[digest]
        scratch = directory / digest[:20]
        scratch.mkdir()
        path = scratch / "recording.json"
        dump(path, recording)
        result = {
            "input_sha256": digest,
            "recording": path.relative_to(directory).as_posix(),
        }
        try:
            plans = arm_bridge.to_harness(recording)
            predicted = {
                name: arm_bridge.model_prediction(recording, name) for name in plans
            }
            expected = {
                name: normalize((ep, event) for _, ep, event, _ in row["events"])
                for name, row in predicted.items()
                if row["status"] == "ok"
            }
            if not expected:
                raise Unsupported("No subject has a supported firmware prediction")
            session = Session(
                scratch,
                scratch.name + "-" + directory.name,
                recording,
                path,
                1,
                "dedicated_websocket",
                arm_lab,
            )
            artifact, observed = session.arm()
            result.update(
                status="compared" if expected.keys() == observed.keys() else "partial",
                arm_verdicts=document(scratch / artifact)["verdicts"],
                arm_artifact=(scratch / artifact).relative_to(directory).as_posix(),
                predicted=expected,
                observed=observed,
                differences=signatures(expected, observed),
            )
        except (Unsupported, arm_bridge.Unsupported):
            result.update(status="unsupported")
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            result.update(status="failed", failure=type(error).__name__)
        cache[digest] = result
        return result

    try:
        for recording in recordings:
            result = compare(recording)
            report["cases"].append(result)
            for key, evidence in result.get("differences", {}).items():
                finding = report["findings"].setdefault(
                    key, {**evidence, "known": key in known, "inputs": []}
                )
                finding["inputs"].append(result["recording"])
                if budget and "reproduction" not in finding:
                    reduced, checks = reduce_difference(
                        recording,
                        lambda candidate, fingerprint=key: (
                            fingerprint in compare(candidate).get("differences", {})
                        ),
                        budget,
                    )
                    budget -= checks
                    finding["reproduction"] = compare(reduced)["recording"]
                    finding["ops"] = [len(recording["ops"]), len(reduced["ops"])]
    finally:
        report["adapter_cases"] = len(cache)
        dump(directory / "firmware-research.json", report)
    return directory / "firmware-research.json", report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--boundary", choices=(PRESET,))
    source.add_argument("--recording", type=Path, action="append")
    parser.add_argument("--known", type=Path, action="append", default=[])
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--arm-lab", type=Path, required=True)
    parser.add_argument("--reduce-budget", type=int, default=0)
    args = parser.parse_args()
    if (
        not 0 <= args.reduce_budget <= 8
        or len(args.recording or []) > 4
        or len(args.known) > 8
    ):
        parser.error("Campaign exceeds local adapter or catalog budget")
    try:
        known = set()
        for path in args.known:
            report = document(path)
            if report.get("schema") != SCHEMA or not isinstance(
                report.get("findings"), dict
            ):
                raise ValueError("Invalid known finding catalog")
            known.update(report["findings"])
        recordings = (
            list(boundary_recordings())
            if args.boundary
            else [document(path, limit=2 * 1024 * 1024) for path in args.recording]
        )
        for recording in recordings:
            bounded_recording(recording)
        path, report = campaign(
            args.catalog,
            recordings,
            args.arm_lab,
            args.reduce_budget,
            known,
            args.boundary or "recordings",
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(path)
    return int(any(row["status"] != "compared" for row in report["cases"]))


if __name__ == "__main__":
    raise SystemExit(main())
