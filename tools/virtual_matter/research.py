"""Generate, catalog and minimize bounded Virtual Lab research cases."""

from __future__ import annotations

import argparse
import copy
from pathlib import Path
import subprocess
from uuid import uuid4

from tests.lab.agentlab import fuzz, minimize
from tests.lab.agentlab.recording import sha256_of, validate

from .engine import Session, document, dump

SCHEMA = "bilresa-research-campaign/1"


def campaign(args):
    run_id = uuid4().hex[:16]
    directory = args.catalog.resolve() / run_id
    options = fuzz.Options(version=args.version, faults=args.faults)
    parent_recording = (
        document(args.recording, limit=2 * 1024 * 1024) if args.recording else None
    )
    if parent_recording is not None:
        if parent_recording.get("schema") == "bilresa-lab-corpus-entry/1":
            parent_recording = parent_recording["recording"]
        validate(parent_recording)
        if (
            len(parent_recording["ops"]) > 4096
            or max(
                [
                    parent_recording.get("end_tick", 0),
                    *(row["at"] for row in parent_recording["ops"]),
                ]
            )
            > 60_000
        ):
            raise ValueError("Recording exceeds the local research budget")
    directory.mkdir(parents=True, exist_ok=False)
    report = {
        "schema": SCHEMA,
        "run_id": run_id,
        "hardware_claim": "none",
        "seed_range": [args.seed, args.count] if parent_recording is None else None,
        "generator_version": args.version,
        "faults": args.faults,
        "arm_budget": args.arm_count,
        "cases": [],
    }
    try:
        seeds = (
            [None]
            if parent_recording is not None
            else range(args.seed, args.seed + args.count)
        )
        for index, seed in enumerate(seeds):
            case_dir = directory / ("input" if seed is None else str(seed))
            case_dir.mkdir()
            recording = (
                copy.deepcopy(parent_recording)
                if seed is None
                else fuzz.generate(seed, options)
            )
            path = case_dir / "recording.json"
            dump(path, recording)
            result, oracles = fuzz.judge(recording)
            row = {
                "seed": seed,
                "recording": path.relative_to(directory).as_posix(),
                "input_sha256": sha256_of(
                    {k: v for k, v in recording.items() if k != "code"}
                ),
                "fast": result or {"kind": "held"},
                "oracles": oracles,
            }
            report["cases"].append(row)
            if args.minimize_budget and result and result["kind"] == "violated":
                reduced = minimize.minimize(
                    recording, result["violated"], args.minimize_budget
                )
                reduced_result, _ = fuzz.judge(reduced)
                assert reduced_result is not None
                assert set(result["violated"]) <= set(
                    reduced_result.get("violated", [])
                )
                dump(case_dir / "minimum.json", reduced)
                row["minimized"] = {
                    "path": (case_dir / "minimum.json")
                    .relative_to(directory)
                    .as_posix(),
                    "original_ops": len(recording["ops"]),
                    "remaining_ops": len(reduced["ops"]),
                    "checks": reduced["minimized"]["runs"],
                    "preserved": result["violated"],
                }
            if index < args.arm_count:
                session = Session(
                    case_dir,
                    f"{run_id}-{seed}",
                    recording,
                    path,
                    1,
                    "dedicated_websocket",
                    args.arm_lab,
                )
                try:
                    artifact, _ = session.arm()
                    row["arm"] = document(case_dir / artifact)["verdicts"]
                except (
                    RuntimeError,
                    ValueError,
                    OSError,
                    subprocess.SubprocessError,
                ) as error:
                    row["arm"] = {"status": "failed", "reason": str(error)}
    finally:
        dump(directory / "research.json", report)
    return directory / "research.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--recording", type=Path, help="recheck a previously catalogued recording"
    )
    parser.add_argument("--count", type=int, default=4)
    parser.add_argument("--version", type=int, choices=(1, 2), default=1)
    parser.add_argument("--faults", action="store_true")
    parser.add_argument("--minimize-budget", type=int, default=0)
    parser.add_argument("--arm-count", type=int, default=0)
    parser.add_argument("--arm-lab", type=Path)
    args = parser.parse_args()
    if not (
        0 <= args.seed < 2**31
        and 1 <= args.count <= 24
        and 0 <= args.minimize_budget <= 100
        and 0 <= args.arm_count <= min(args.count, 4)
    ):
        parser.error(
            "Seed, case count or adapter budget outside the local campaign limits"
        )
    if args.recording and args.arm_count > 1:
        parser.error("A supplied recording allows one original-firmware check")
    if args.arm_count and args.arm_lab is None:
        parser.error("--arm-count requires --arm-lab")
    print(campaign(args))


if __name__ == "__main__":
    main()
