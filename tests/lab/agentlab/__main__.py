"""Command line: ``python -m tests.lab.agentlab describe | run | sweep | experiment``.

Exit codes: 0 every expectation held, 1 an expectation was violated, 2 the recording
is invalid (a firmware model refusing the input too), 3 a safety guard fired, 4 an
internal error, 5 the tick budget ran out, 6 the run did not settle. The report is JSON.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from tests.lab.firmware.contracts import FirmwareProfileError
from tests.lab.service_spy import LabSafetyViolation

from . import arm_bridge
from . import corpus as corpus_module
from .capabilities import CAPABILITIES
from .experiments import EXPERIMENTS, run_experiment
from .firmware_observations import observe
from .fuzz import Options, fuzz, generate
from .identity import code_identity, device_identities
from .invariants import DEFAULT_INVARIANTS, INVARIANTS
from .metamorphic import RELATIONS
from .minimize import minimize
from .oracles import EFFECT_INVARIANTS, FUZZ_INVARIANTS
from .recording import (
    DEFAULT_SECONDS_PER_TICK,
    FAULT_KINDS,
    SCHEMA,
    TICK_SWEEP,
    TIE_ORDERS,
    Assumptions,
    InvalidRecording,
)
from .report import SCHEMA as REPORT_SCHEMA
from .session import BudgetExceeded, run
from .sweep import SCHEMA as SWEEP_SCHEMA
from .sweep import sweep

EXIT = {
    "held": 0,
    "violated": 1,
    "invalid": 2,
    "safety": 3,
    "internal": 4,
    "budget": 5,
    "unsettled": 6,
}


def describe() -> dict[str, Any]:
    return {
        "recording_schema": SCHEMA,
        "report_schema": REPORT_SCHEMA,
        "sweep_schema": SWEEP_SCHEMA,
        "hardware_claim": "none: every run is a simulation of the firmware models",
        "code": code_identity(),
        "devices": device_identities(),
        "assumptions": {
            "seconds_per_tick": {
                "default": DEFAULT_SECONDS_PER_TICK,
                "sweep": list(TICK_SWEEP),
            },
            "tie_order": list(TIE_ORDERS),
            "fault_kinds": sorted(FAULT_KINDS),
        },
        "invariants": [
            {"name": i.name, "description": i.description, "white_box": i.white_box}
            for i in INVARIANTS.values()
        ],
        "default_invariants": list(DEFAULT_INVARIANTS),
        # Effect oracles judge final target states; each says not_applicable
        # (with a reason) when its preconditions are not met, never a silent pass.
        "effect_invariants": list(EFFECT_INVARIANTS),
        "fuzz_invariants": list(FUZZ_INVARIANTS),
        "metamorphic_relations": list(RELATIONS),
        "capabilities": CAPABILITIES,
        "exit_codes": EXIT,
    }


def _fail(kind: str, detail: str) -> None:
    sys.stderr.write(json.dumps({"error": kind, "detail": detail}) + "\n")


def _emit(text: str, out: str | None) -> None:
    if out:
        Path(out).write_text(text + "\n", encoding="utf-8")
    else:
        sys.stdout.write(text + "\n")


def _firmware(args: argparse.Namespace) -> int:
    try:
        recording = json.loads(Path(args.recording).read_text(encoding="utf-8"))
        observations = None
        if args.observations:
            root = Path(args.observations).resolve(strict=True)
            if not root.is_dir():
                raise InvalidRecording("observations must be a directory")
            observations = {}
            for name in arm_bridge.to_harness(recording):
                path = (root / f"{arm_bridge.harness_id(name)}.json").resolve()
                if path.parent != root:
                    raise InvalidRecording("observation path escapes its directory")
                if not path.is_file():
                    continue
                if path.stat().st_size > 16 * 1024 * 1024:
                    raise InvalidRecording("observation exceeds 16 MiB")
                observations[name] = json.loads(path.read_text(encoding="utf-8"))
        result = observe(recording, observations=observations, include_plan=args.plan)
        _emit(json.dumps(result, indent=1), args.out)
    except (
        InvalidRecording,
        arm_bridge.Unsupported,
        OSError,
        UnicodeError,
        json.JSONDecodeError,
    ) as err:
        _fail("invalid", str(err))
        return EXIT["invalid"]
    success = "match" if observations is not None else "ready"
    return (
        EXIT["held"]
        if result["devices"]
        and all(row["status"] == success for row in result["devices"].values())
        else EXIT["violated"]
    )


def _experiment(args: argparse.Namespace) -> int:
    """``experiment list`` or ``run <id|all>``; exit 0 if every outcome is the
    recorded one (a refuted prediction with its note counts), with ``--strict``
    only if every prediction came true."""
    if args.action == "list":
        listing = [
            {
                "id": e.id,
                "title": e.title,
                "question": e.question,
                "prediction": e.prediction,
                "needs_hardware": e.needs_hardware,
            }
            for e in EXPERIMENTS.values()
        ]
        _emit(json.dumps(listing, indent=1), args.out)
        return 0
    chosen = list(EXPERIMENTS) if args.target == "all" else [args.target]
    if args.target is None or any(name not in EXPERIMENTS for name in chosen):
        _fail("invalid", f"unknown experiment {args.target!r}; try `experiment list`")
        return EXIT["invalid"]
    try:
        results = [run_experiment(EXPERIMENTS[name]) for name in chosen]
    except (InvalidRecording, FirmwareProfileError) as err:
        _fail("invalid", str(err))
        return EXIT["invalid"]
    except LabSafetyViolation as err:
        _fail("safety", str(err))
        return EXIT["safety"]
    except BudgetExceeded as err:
        _fail("budget", str(err))
        return EXIT["budget"]
    except Exception as err:  # noqa: BLE001
        _fail("internal", repr(err))
        return EXIT["internal"]
    try:
        _emit(json.dumps(results, indent=1, default=str), args.out)
    except OSError as err:
        _fail("invalid", str(err))
        return EXIT["invalid"]
    key = "all_predictions_met" if args.strict else "as_recorded"
    return EXIT["held" if all(r[key] for r in results) else "violated"]


def _tools(args: argparse.Namespace) -> int:
    """fuzz / minimize / corpus: exit 0 run equals its baseline (no finding at all with
    ``--strict``) or all stored findings same, 1 otherwise, 2 invalid input,
    3 safety, 4 internal, 5 budget."""
    try:
        if args.command == "fuzz":
            first, _, count = args.seeds.partition(":")
            if args.effects and not args.v2:
                raise ValueError("--effects needs --v2")
            options = Options(
                faults=args.faults, version=2 if args.v2 else 1, effects=args.effects
            )
            result = fuzz(
                int(first), int(count or 50), options, metamorphic=args.metamorphic
            )
            if args.update_baseline:
                corpus_module.update_baseline(result)
            corpus_module.compare(result)
            if args.add_to_corpus:
                result["stored"] = []
                for name, item in result["findings"].items():
                    entry = corpus_module.add(generate(item["seeds"][0], options))
                    result["stored"].append(
                        {
                            "violated": name,
                            "signature": entry["signature"],
                            "ops": entry["ops"],
                        }
                    )
            _emit(json.dumps(result, indent=1), args.out)
            # A violated relation is never part of a baseline: it always fails.
            broken = [
                name
                for name, row in result.get("metamorphic", {}).items()
                if row.get("violated")
            ]
            # Nor is a seed that was refused, ran out of budget or did not settle:
            # no verdict was drawn from it, so silence would be a false pass.
            unjudged = sum(result.get("not_a_finding", {}).values())
            failed = (
                broken
                or unjudged
                or (
                    result["findings"] if args.strict else result["baseline"]["differs"]
                )
            )
            return EXIT["violated"] if failed else EXIT["held"]
        if args.command == "minimize":
            small = minimize(
                json.loads(Path(args.recording).read_text(encoding="utf-8")),
                budget=args.budget,
            )
            _emit(json.dumps(small, indent=1), args.out)
            return EXIT["held"]
        if args.action == "list":
            rows = [
                {
                    k: e[k]
                    for k in (
                        "signature",
                        "violated",
                        "needs_lab_fault",
                        "ops",
                        "sweep",
                    )
                }
                for e in corpus_module.load()
            ]
            _emit(json.dumps(rows, indent=1), None)
            return EXIT["held"]
        rows = corpus_module.replay()
        _emit(json.dumps(rows, indent=1), None)
        return (
            EXIT["held"]
            if all(r["state"] == "same" for r in rows)
            else EXIT["violated"]
        )
    except (
        InvalidRecording,
        FirmwareProfileError,
        ValueError,
        OSError,
        json.JSONDecodeError,
    ) as err:
        _fail("invalid", str(err))
        return EXIT["invalid"]
    except LabSafetyViolation as err:
        _fail("safety", str(err))
        return EXIT["safety"]
    except BudgetExceeded as err:
        _fail("budget", str(err))
        return EXIT["budget"]
    except Exception as err:  # noqa: BLE001
        _fail("internal", repr(err))
        return EXIT["internal"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tests.lab.agentlab")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "describe", help="what the lab can do and under which assumptions"
    )
    firmware = commands.add_parser(
        "firmware", help="predict or compare firmware observations"
    )
    firmware.add_argument("recording")
    firmware.add_argument(
        "--plan", action="store_true", help="include the existing ARM input plans"
    )
    firmware.add_argument(
        "--observations", help="directory of externally produced ARM logs"
    )
    firmware.add_argument("--out", help="write the report here instead of stdout")
    runner = commands.add_parser("run", help="replay a recording and print its report")
    runner.add_argument("recording")
    runner.add_argument("--out", help="write the report here instead of stdout")
    runner.add_argument("--tick", help="seconds per tick as a fraction, e.g. 1/1000")
    runner.add_argument("--tie", choices=TIE_ORDERS)
    swept = commands.add_parser(
        "sweep", help="run under every tick length and tie order, classify each finding"
    )
    swept.add_argument("recording")
    swept.add_argument("--out", help="write the sweep here instead of stdout")
    lab = commands.add_parser("experiment", help="list or run the experiment pack")
    lab.add_argument("action", choices=("list", "run"))
    lab.add_argument("target", nargs="?", help="an experiment id, or 'all'")
    lab.add_argument("--out", help="write the result here instead of stdout")
    lab.add_argument(
        "--strict",
        action="store_true",
        help="exit 1 on every refuted prediction, not only on a change from the record",
    )
    fuzzer = commands.add_parser(
        "fuzz", help="run seeded random recordings, report findings"
    )
    fuzzer.add_argument("--seeds", default="0:50", help="first:count, e.g. 0:200")
    fuzzer.add_argument(
        "--faults", action="store_true", help="include lab delivery faults"
    )
    fuzzer.add_argument(
        "--v2",
        action="store_true",
        help="generator v2: every scroll mode and target kind (own seed namespace)",
    )
    fuzzer.add_argument(
        "--effects",
        action="store_true",
        help="v2 seeds without what the effect oracles cannot judge "
        "(acceleration, perceptual, fades, echo delays, outside changes)",
    )
    fuzzer.add_argument(
        "--metamorphic",
        action="store_true",
        help="also run every seed through the metamorphic relations",
    )
    fuzzer.add_argument(
        "--add-to-corpus",
        action="store_true",
        help="minimize and store one repro per signature",
    )
    fuzzer.add_argument(
        "--strict",
        action="store_true",
        help="exit 1 on every finding, not only on a difference from the baseline",
    )
    fuzzer.add_argument(
        "--update-baseline",
        action="store_true",
        help="accept this run as the campaign's baseline (review the diff first)",
    )
    fuzzer.add_argument("--out", help="write the result here instead of stdout")
    shrink = commands.add_parser("minimize", help="shrink a failing recording")
    shrink.add_argument("recording")
    shrink.add_argument("--out", help="write the minimal recording here")
    shrink.add_argument("--budget", type=int, default=400)
    store = commands.add_parser("corpus", help="list or replay the stored findings")
    store.add_argument("action", choices=("list", "replay"))
    args = parser.parse_args(argv)

    if args.command == "describe":
        _emit(json.dumps(describe(), indent=1), None)
        return 0
    if args.command == "firmware":
        return _firmware(args)
    if args.command == "experiment":
        return _experiment(args)
    if args.command in ("fuzz", "minimize", "corpus"):
        return _tools(args)
    try:
        recording = json.loads(Path(args.recording).read_text(encoding="utf-8"))
        if args.command == "sweep":
            result = sweep(recording)
            _emit(json.dumps(result, indent=1), args.out)
            return EXIT[result["verdict"]]
        assumptions = None
        if args.tick or args.tie:
            data = dict(recording.get("assumptions", {}))
            data.update(
                {
                    k: v
                    for k, v in (
                        ("seconds_per_tick", args.tick),
                        ("tie_order", args.tie),
                    )
                    if v
                }
            )
            assumptions = Assumptions.from_dict(data)
        report = run(recording, assumptions=assumptions)
    except (
        InvalidRecording,
        FirmwareProfileError,
        OSError,
        json.JSONDecodeError,
    ) as err:
        _fail("invalid", str(err))
        return EXIT["invalid"]
    except LabSafetyViolation as err:
        _fail("safety", str(err))
        return EXIT["safety"]
    except BudgetExceeded as err:
        _fail("budget", str(err))
        return EXIT["budget"]
    except Exception as err:  # noqa: BLE001
        _fail("internal", repr(err))
        return EXIT["internal"]
    try:
        _emit(report.to_json(), args.out)
    except OSError as err:
        _fail("invalid", str(err))
        return EXIT["invalid"]
    return EXIT[report.verdict]


if __name__ == "__main__":
    raise SystemExit(main())
