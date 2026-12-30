"""Run a deterministic electrical campaign and an optional original ARM sample."""

from __future__ import annotations

import argparse
from collections import Counter
import heapq
from pathlib import Path
import random
from time import perf_counter, process_time
import tracemalloc

from tests.lab.agentlab import arm_bridge
from tests.lab.agentlab.identity import code_identity
from tests.lab.agentlab.recording import sha256_of

from . import firmware_sweep
from .engine import bounded_recording, dump

PRESET = "adaptive-electrical/1"


def generate(seed):
    family, recording = firmware_sweep.generate(seed)
    rng = random.Random(seed ^ 0x7B11)
    mode = (seed // 8) % 4
    ops = recording["ops"]
    model = recording["devices"][0]["model"]
    recording["id"] = f"stage7-{seed}"
    if mode == 0:
        # Keep equal-time ties stable while exercising irregular sampling.
        for op in ops:
            op["at"] += rng.randrange(0, 4)
    elif mode == 1:
        # Replicate a whole electrical gesture program after a variable gap.
        duration = ops[-1]["at"] + rng.choice((20, 200, 500, 1019, 3000))
        ops.extend(
            {**op, "at": op["at"] + duration, "group": f"second-{op['group']}"}
            for op in ops[:]
        )
    elif mode == 2:
        if model == "E2490":
            # Preserve edge order but cross the encoder's adjacent sample boundary.
            for op in ops:
                op["at"] = 100 + (op["at"] - 100) // 3
        else:
            for op in ops:
                if not op["pressed"] and op["line"] == "ep1":
                    op["at"] += rng.randrange(1, 1200)
    else:
        line = "center" if model == "E2490" else "ep2"
        if model == "E2490":
            recording["devices"][0]["active_groups"] = rng.choice(
                ([True, True, True], [True, False, True], [False, True, True])
            )
        start = ops[-1]["at"] + rng.choice((1, 19, 20, 250, 499, 620))
        hold = rng.choice((19, 20, 600, 621, 720, 1940, 7500))
        ops.extend(
            {
                "device": "device",
                "op": "button",
                "at": tick,
                "line": line,
                "pressed": pressed,
                "group": "last-contact",
            }
            for tick, pressed in ((start, True), (start + hold, False))
        )
    ops.sort(key=lambda op: op["at"])
    return f"{family}/{mode}", recording


def input_identity(recording):
    return sha256_of(
        {
            "devices": recording["devices"],
            "ops": [
                {key: value for key, value in row.items() if key != "group"}
                for row in recording["ops"]
            ],
        }
    )


def behavior_features(model, family, prediction):
    features = {("family", model, family)}
    events = prediction.get("events", [])
    for _tick, endpoint, kind, value in events:
        features.add(("event", model, endpoint, kind, value))
    for first, second in zip(events, events[1:], strict=False):
        gap = second[0] - first[0]
        features.add(
            (
                "transition",
                model,
                first[1],
                first[2],
                second[1],
                second[2],
                min(5, max(0, gap).bit_length() // 2),
            )
        )
    features.update(
        ("assumption", model, value) for value in prediction.get("assumptions", [])
    )
    return frozenset(features)


def select(ranked, budget):
    """Cover new observable behaviour, using inverse frequency for tie breaking."""
    seen = set()
    frequency = Counter(feature for _, features in ranked for feature in features)

    def gain(features):
        return sum(
            1 / frequency[feature] for feature in sorted(features - seen, key=repr)
        )

    queue = [(-gain(features), seed, features) for seed, features in ranked]
    heapq.heapify(queue)
    selected = []
    while queue and len(selected) < budget:
        prior, seed, features = heapq.heappop(queue)
        score = -gain(features)
        if score > prior:
            heapq.heappush(queue, (score, seed, features))
            continue
        selected.append(seed)
        seen.update(features)
    return selected, len(seen), len(frequency)


def campaign(args):
    started, cpu = perf_counter(), process_time()
    seen = set()
    cases, ranked = [], []
    if args.profile_memory:
        tracemalloc.start()
    try:
        for seed in range(args.seed, args.seed + args.count * 2):
            family, recording = generate(seed)
            bounded_recording(recording)
            digest = input_identity(recording)
            if digest in seen:
                continue
            seen.add(digest)
            model = recording["devices"][0]["model"]
            prediction = arm_bridge.model_prediction(recording, "device")
            row = {
                "seed": seed,
                "family": family,
                "model": model,
                "input_sha256": digest,
                "status": prediction["status"],
            }
            cases.append(row)
            if row["status"] == "ok":
                events = prediction["events"]
                row["model_properties"] = all(
                    1 <= event[1] <= (9 if model == "E2490" else 2) for event in events
                ) and all(
                    a[0] <= b[0] for a, b in zip(events, events[1:], strict=False)
                )
                row["prediction_sha256"] = sha256_of(prediction)
                ranked.append((seed, behavior_features(model, family, prediction)))
            if len(cases) == args.count:
                break
        selected, covered, offered = select(ranked, args.arm_count)
        peak = tracemalloc.get_traced_memory()[1] if args.profile_memory else None
    finally:
        if args.profile_memory:
            tracemalloc.stop()
    report = {
        "schema": "bilresa-adaptive-firmware/1",
        "hardware_claim": "none",
        "generator": PRESET,
        "model_code": code_identity(),
        "candidate_counts": dict(Counter(row["status"] for row in cases)),
        "model_property_failures": sum(
            row.get("model_properties") is False for row in cases
        ),
        "wall_s": round(perf_counter() - started, 3),
        "cpu_s": round(process_time() - cpu, 3),
        "peak_python_bytes": peak,
        "offline_features": offered,
        "selected_features": covered,
        "first_n_features": len(
            set().union(*(features for _, features in ranked[: args.arm_count]))
        ),
        "selected_seeds": selected,
        "cases": cases,
    }
    dump(args.out, report)
    if selected:
        report["arm_report"] = str(
            firmware_sweep.run(args, seeds=selected, generator=generate, preset=PRESET)
        )
        dump(args.out, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--arm-count", type=int, default=0)
    parser.add_argument("--arm-lab", type=Path)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--profile-memory", action="store_true")
    parser.add_argument("--wall-budget", type=int, default=600)
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--reduce-budget", type=int, default=2)
    args = parser.parse_args()
    if not (
        0 <= args.seed < 2**31
        and 1 <= args.count <= 2000
        and 0 <= args.arm_count <= min(args.count, 40)
        and (not args.arm_count or args.arm_lab and args.catalog)
        and 1 <= args.batch_size <= 20
        and 60 <= args.wall_budget <= 1200
        and 0 <= args.reduce_budget <= 4
    ):
        parser.error("Adaptive campaign exceeds its local budget")
    report = campaign(args)
    print(args.out)
    return int(report["model_property_failures"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
