"""Reduce a reproducible sandbox refusal without treating it as device behaviour."""

from __future__ import annotations

import argparse
from pathlib import Path
from uuid import uuid4

from .engine import Session, bounded_recording, document, dump
from .firmware_research import reduce_difference


def run(recording, arm_lab, directory, budget):
    directory.mkdir(parents=True, exist_ok=False)
    results = []

    def observe(candidate):
        name = uuid4().hex[:16]
        path = directory / name
        path.mkdir()
        config = path / "recording.json"
        dump(config, candidate)
        adapter = Session(
            path, name, candidate, config, 1, "dedicated_websocket", arm_lab
        )
        filename, _ = adapter.arm(timeout=90)
        result = document(path / filename)
        reason = list(result.get("refusal_reasons", {}).values())
        results.append(
            {
                "path": f"{name}/recording.json",
                "verdicts": result["verdicts"],
                "refusals": reason,
            }
        )
        return reason

    original = observe(recording)
    reduced, checks = recording, 0
    if original:
        reduced, checks = reduce_difference(
            recording, lambda candidate: observe(candidate) == original, budget
        )
        dump(directory / "minimum.json", reduced)
    dump(
        directory / "report.json",
        {
            "schema": "bilresa-harness-refusal-reduction/1",
            "hardware_claim": "none",
            "classification": "harness_limit" if original else "not_reproduced",
            "reason": original,
            "attempts": results,
            "checks": checks,
            "original_ops": len(recording["ops"]),
            "remaining_ops": len(reduced["ops"]),
            "reproduction": "minimum.json" if original else None,
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recording", type=Path, required=True)
    parser.add_argument("--arm-lab", type=Path, required=True)
    parser.add_argument("--out-directory", type=Path, required=True)
    parser.add_argument("--budget", type=int, default=3, choices=range(5))
    args = parser.parse_args()
    recording = document(args.recording)
    bounded_recording(recording)
    if len(recording["devices"]) != 1:
        parser.error("Choose a single lab actor to minimize a refusal")
    run(recording, args.arm_lab, args.out_directory, args.budget)


if __name__ == "__main__":
    main()
