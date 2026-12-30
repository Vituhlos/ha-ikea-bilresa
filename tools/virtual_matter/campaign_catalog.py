"""Inspect and export local firmware campaign results without executing artifacts."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from .engine import compare_sequences, document, read_result
from .firmware_sweep import SCHEMA


def entry(catalog, run_id):
    root = catalog.resolve()
    if len(run_id) != 16 or any(c not in "0123456789abcdef" for c in run_id):
        raise ValueError("Invalid run ID")
    directory = (root / run_id).resolve()
    if directory.parent != root or directory.name != run_id or not directory.is_dir():
        raise ValueError("Unknown catalog entry")
    return directory


def safe_file(directory, name):
    path = (directory / name).resolve()
    if not path.is_relative_to(directory) or path.suffix != ".json":
        raise ValueError("Invalid catalog artifact")
    if not path.is_file() or path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Catalog artifact exceeds size limit or is missing")
    return path


def load_sweep(directory):
    report = document(safe_file(directory, "sweep.json"))
    if report.get("schema") != SCHEMA or report.get("run_id") != directory.name:
        raise ValueError("Unsupported sweep report")
    return report


def export(directory, seed, destination):
    report = load_sweep(directory)
    case = next((row for row in report.get("cases", []) if row["seed"] == seed), None)
    if case is None:
        raise ValueError("Seed absent from selected run")
    recording = document(safe_file(directory, case["recording"]))
    with ZipFile(destination, "x", ZIP_DEFLATED) as archive:
        archive.writestr("recording.json", json.dumps(recording, indent=2))
        archive.writestr(
            "evidence.json",
            json.dumps(
                {
                    "schema": "bilresa-firmware-repro/1",
                    "source_run": report["run_id"],
                    "generator": report["generator"],
                    "model_code": report["model_code"],
                    "registered_profiles": report["registered_profiles"],
                    "case": case,
                    "hardware_claim": "none",
                },
                indent=2,
            ),
        )


def compare_runs(catalog, left, right, backend):
    a, b = read_result(catalog, left), read_result(catalog, right)
    if a["scenario"].get("recording_sha256") != b["scenario"].get("recording_sha256"):
        raise ValueError("Run recordings differ")
    try:
        rows = {left: a["backends"][backend], right: b["backends"][backend]}
    except KeyError as error:
        raise ValueError("Backend absent from either run") from error
    return {
        "schema": "bilresa-run-comparison/1",
        "backend": backend,
        "hardware_claim": "none",
        "comparisons": compare_sequences(rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "cancel", "findings", "export"):
        command = commands.add_parser(name)
        command.add_argument("run_id")
        if name == "export":
            command.add_argument("seed", type=int)
            command.add_argument("destination", type=Path)
    comparison = commands.add_parser("compare")
    comparison.add_argument("left")
    comparison.add_argument("right")
    comparison.add_argument("backend")
    args = parser.parse_args()
    try:
        if args.command == "compare":
            result = compare_runs(args.catalog, args.left, args.right, args.backend)
        else:
            directory = entry(args.catalog, args.run_id)
            report = load_sweep(directory)
            if args.command == "export":
                export(directory, args.seed, args.destination)
                result = {"bundle": str(args.destination)}
            elif args.command == "cancel":
                if not report.get("finished", report.get("completed", False)):
                    try:
                        with (directory / "cancel").open("x", encoding="utf-8"):
                            pass
                    except FileExistsError:
                        pass
                result = {
                    "cancel_requested": not report.get(
                        "finished", report.get("completed", False)
                    ),
                    "run_id": args.run_id,
                }
            elif args.command == "findings":
                result = report["findings"]
            else:
                result = {
                    "schema": "bilresa-campaign-status/1",
                    "run_id": args.run_id,
                    "finished": report.get("finished", report.get("completed", False)),
                    "cancel_requested": (directory / "cancel").exists(),
                    "counts": dict(Counter(row["status"] for row in report["cases"])),
                }
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
