"""Run deterministic electrical boundary cases in serial, isolated ARM batches."""

from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path
import random
import subprocess
from time import perf_counter
from uuid import uuid4

from tests.lab.agentlab import arm_bridge
from tests.lab.agentlab.identity import code_identity, device_identities
from tests.lab.agentlab.recording import sha256_of

from .engine import Session, bounded_recording, document, dump, normalize
from .firmware_research import campaign, signatures

SCHEMA = "bilresa-firmware-sweep/1"
PRESET = "electrical-boundaries/1"
FAMILIES = (
    "dual_contact",
    "release_boundary",
    "direction_changes",
    "channel_during_rotation",
    "channel_during_hold",
    "irregular_long_rotation",
    "batch_boundary",
    "overlapping_timers",
)


def generate(seed):
    rng = random.Random(seed)
    kind = FAMILIES[seed % len(FAMILIES)]
    model = "E2489" if kind in {"dual_contact", "release_boundary"} else "E2490"
    ops = []

    def press(line, tick, duration, group):
        ops.extend(
            {
                "device": "device",
                "op": "button",
                "at": when,
                "line": line,
                "pressed": pressed,
                "group": group,
            }
            for when, pressed in ((tick, True), (tick + duration, False))
        )

    def rotate(tick, steps, group, irregular=False):
        for index in range(abs(steps)):
            levels = (2, 0, 1, 3) if steps > 0 else (1, 0, 2, 3)
            for level in levels:
                ops.append(
                    {
                        "device": "device",
                        "op": "ab",
                        "at": tick,
                        "level": level,
                        "group": group,
                    }
                )
                tick += rng.choice((2, 3, 5, 9)) if irregular else 2
            if irregular and index % 4 == 1:
                tick += rng.choice((19, 20, 120, 600))
        return tick

    onset = 200 + rng.randrange(20)
    if kind == "dual_contact":
        press("ep1", onset, rng.choice((19, 20, 21, 60, 619, 640)), "ep1")
        press(
            "ep2",
            onset + rng.choice((-20, -1, 0, 1, 20)),
            rng.choice((20, 61, 639, 660)),
            "ep2",
        )
    elif kind == "release_boundary":
        press(
            "ep1",
            onset,
            rng.choice((19, 20, 21, 599, 600, 619, 620, 639, 640, 641)),
            "ep1",
        )
        press(
            "ep1", onset + rng.randrange(680, 760), rng.choice((20, 40, 60)), "repeat"
        )
    elif kind == "direction_changes":
        tick = rotate(onset, rng.randint(1, 7), "clockwise")
        tick = rotate(
            tick + rng.choice((0, 1, 2, 19, 20)), -rng.randint(1, 7), "reverse"
        )
        rotate(tick + rng.randint(0, 10), rng.randint(1, 5), "clockwise-again")
    elif kind == "channel_during_rotation":
        rotate(onset, rng.randint(8, 15), "rotation", irregular=True)
        press("group", onset + rng.randint(10, 160), rng.choice((40, 60, 100)), "group")
    elif kind == "channel_during_hold":
        press("center", onset, rng.choice((700, 1000, 2040)), "center")
        press(
            "group",
            onset + rng.choice((0, 20, 600, 620)),
            rng.choice((40, 60, 120)),
            "group",
        )
    elif kind == "irregular_long_rotation":
        tick = rotate(onset, rng.randint(10, 24), "long", irregular=True)
        rotate(
            tick + rng.randint(0, 40), -rng.randint(3, 10), "reverse", irregular=True
        )
    elif kind == "batch_boundary":
        tick = rotate(onset, rng.choice((5, 8, 10, 17, 18, 19)), "first")
        rotate(
            tick + rng.choice((490, 499, 500, 501, 506, 512)),
            rng.randint(1, 8),
            "second",
        )
    else:
        tick = rotate(onset, rng.randint(2, 12), "rotation")
        press(
            "center",
            onset + rng.choice((0, 19, 20, 21)),
            rng.choice((40, 600, 620, 639, 640)),
            "center",
        )
        rotate(tick + rng.choice((399, 499, 500, 501, 600)), -rng.randint(1, 6), "tail")
    ops.sort(key=lambda op: op["at"])
    return kind, {
        "schema": "bilresa-lab-run/1",
        "id": f"stage6-{seed}",
        "seed": seed,
        "assumptions": {"seconds_per_tick": "1/1000", "tie_order": "input-first"},
        "devices": [
            {
                "name": "device",
                "model": model,
                "node_id": 1 if model == "E2490" else 2,
                "active_groups": [True, True, True],
            }
        ],
        "targets": [],
        "bindings": [],
        "ops": ops,
    }


def batch_recording(recordings):
    """The trusted ARM orchestrator runs each device as an independent case."""
    combined = deepcopy(recordings[0])
    combined.update(id="firmware-sweep-batch", devices=[], ops=[])
    for recording in recordings:
        alias = recording["id"]
        combined["devices"].append(
            {
                **recording["devices"][0],
                "name": alias,
                "node_id": 100 + len(combined["devices"]),
            }
        )
        combined["ops"].extend({**op, "device": alias} for op in recording["ops"])
    combined["ops"].sort(key=lambda op: op["at"])
    return combined


def publish(directory, report):
    temporary = directory / "sweep.pending"
    path = directory / "sweep.json"
    dump(temporary, report)
    temporary.replace(path)


def run(args, *, seeds=None, generator=generate, preset=PRESET):
    seeds = tuple(range(args.seed, args.seed + args.count) if seeds is None else seeds)
    if not 1 <= len(seeds) <= 120 or len(seeds) != len(set(seeds)):
        raise ValueError("Original ARM sweeps accept 1–120 distinct seeds")
    run_id = uuid4().hex[:16]
    directory = args.catalog.resolve() / run_id
    directory.mkdir(parents=True, exist_ok=False)
    report = {
        "schema": SCHEMA,
        "run_id": run_id,
        "hardware_claim": "none",
        "generator": preset,
        "seed": args.seed,
        "count": len(seeds),
        "seed_order": list(seeds),
        "model_code": code_identity(),
        "registered_profiles": device_identities(),
        "cases": [],
        "batches": [],
        "findings": {},
        "completed": False,
    }
    started = perf_counter()
    pending = []
    for seed in seeds:
        family, recording = generator(seed)
        bounded_recording(recording)
        path = directory / f"{seed}.json"
        dump(path, recording)
        row = {
            "seed": seed,
            "family": family,
            "recording": path.name,
            "sha256": sha256_of(recording),
            "status": "pending",
            "model": recording["devices"][0]["model"],
        }
        report["cases"].append(row)
        pending.append((recording, row))
    publish(directory, report)
    try:
        for i in range(0, len(pending), args.batch_size):
            if (
                directory / "cancel"
            ).exists() or perf_counter() - started > args.wall_budget:
                break
            work = pending[i : i + args.batch_size]
            storage = directory / f"batch-{i // args.batch_size}"
            storage.mkdir()
            combined = batch_recording([recording for recording, _ in work])
            bounded_recording(combined)
            input_path = storage / "recording.json"
            dump(input_path, combined)
            phase = {"batch": storage.name, "size": len(work)}
            report["batches"].append(phase)
            batch_start = perf_counter()
            try:
                session = Session(
                    storage,
                    run_id + f"-{i}",
                    combined,
                    input_path,
                    1,
                    "dedicated_websocket",
                    args.arm_lab,
                )
                remaining = args.wall_budget - (perf_counter() - started)
                artifact, observations = session.arm(
                    timeout=min(180, max(1, remaining))
                )
                arm_report = document(storage / artifact)
                verdicts = arm_report["verdicts"]
                for recording, row in work:
                    alias = recording["id"]
                    status = verdicts.get(alias, "no_log")
                    row["status"] = status
                    if reason := arm_report.get("refusal_reasons", {}).get(alias):
                        row["harness_reason"] = reason
                    if alias not in observations:
                        continue
                    prediction = arm_bridge.model_prediction(recording, "device")
                    if prediction["status"] != "ok":
                        continue
                    expected = normalize(
                        (ep, event) for _, ep, event, _ in prediction["events"]
                    )
                    expected_key = {"device": expected}
                    observed_key = {"device": observations[alias]}
                    row["model_assumptions"] = prediction.get("assumptions", [])
                    row["projection_sha256"] = sha256_of(
                        [expected_key, observed_key, status]
                    )
                    for fingerprint, difference in signatures(
                        expected_key, observed_key
                    ).items():
                        key = sha256_of([row["model"], fingerprint])
                        finding = report["findings"].setdefault(
                            key,
                            {
                                **difference,
                                "model": row["model"],
                                "seeds": [],
                                "classification": "candidate_boundary_difference",
                            },
                        )
                        finding["seeds"].append(row["seed"])
            except (
                OSError,
                RuntimeError,
                ValueError,
                subprocess.SubprocessError,
            ) as error:
                phase["failure"] = type(error).__name__
                for _, row in work:
                    if row["status"] == "pending":
                        row["status"] = (
                            "batch_timeout"
                            if isinstance(error, subprocess.TimeoutExpired)
                            else "batch_failed"
                        )
            finally:
                phase["wall_s"] = round(perf_counter() - batch_start, 3)
                publish(directory, report)
        if (
            args.reduce_budget
            and report["findings"]
            and not (directory / "cancel").exists()
        ):
            seed = next(iter(report["findings"].values()))["seeds"][0]
            minimized_path, _ = campaign(
                directory,
                [generator(seed)[1]],
                args.arm_lab,
                args.reduce_budget,
                set(),
                f"{preset}:{seed}",
            )
            report["recheck"] = minimized_path.relative_to(directory).as_posix()
    finally:
        report["counts"] = dict(Counter(row["status"] for row in report["cases"]))
        report["cancelled"] = (directory / "cancel").exists()
        report["finished"] = True
        report["completed"] = "pending" not in report["counts"]
        report["wall_s"] = round(perf_counter() - started, 3)
        publish(directory, report)
    return directory / "sweep.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--wall-budget", type=int, default=600)
    parser.add_argument("--reduce-budget", type=int, default=0)
    parser.add_argument("--arm-lab", type=Path, required=True)
    parser.add_argument("--catalog", type=Path, required=True)
    args = parser.parse_args()
    if not (
        0 <= args.seed < 2**31
        and 1 <= args.count <= 120
        and 1 <= args.batch_size <= 20
        and 60 <= args.wall_budget <= 1200
        and 0 <= args.reduce_budget <= 4
    ):
        parser.error("Seed, batch, case count or time outside local limits")
    print(run(args))


if __name__ == "__main__":
    main()
