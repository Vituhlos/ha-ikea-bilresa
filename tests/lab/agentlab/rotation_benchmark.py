"""Deterministic rotation comparison at the decoded binding input.

Run: python -m tests.lab.agentlab.rotation_benchmark --out report.json
"""

from __future__ import annotations

import argparse
from bisect import bisect_right
import json
from pathlib import Path
from statistics import mean
from typing import Any

from pytest import MonkeyPatch

from tests.lab.fake_matter import e2490_node
from tests.lab.harness import LabHarness
from tests.lab.targets import TemporalLightTarget

from .guards import ProcessGuards

_NODE = 14
_SAMPLE = 0.01
_STEP = 5
_STRATEGIES = ("rc8_0.4", "rc8_1.0", "community", "batch", "cadence", "combined")
_PROFILES: dict[str, list[dict[str, Any]]] = {
    "single": [{"command_delay": 0.03, "echo_delay": 0.08}],
    "uneven_lights": [
        {"command_delay": 0.02, "echo_delay": 0.07, "transition_scale": 0.8},
        {
            "command_delay": 0.12,
            "echo_delay": 0.13,
            "transition_scale": 1.15,
            "report_quantum": 4,
            "report_samples": [[0.35, 0.18], [0.65, 0.02]],
        },
    ],
}

# (seconds, signed decoded notches). Initial brightness is in 0..255.
_SCENARIOS = {
    "single": (76, [(0.2, 1)]),
    "off": (0, [(0.2, 1), (0.25, 1), (0.52, 2)]),
    "long": (40, [(round(0.2 + i * 0.3, 3), 1) for i in range(14)]),
    "reversal": (76, [(0.2, 3), (0.55, 4), (0.63, -3), (0.7, -2), (1.14, 1)]),
    "burst": (140, [(0.2, -8), (0.25, -2), (0.29, 16), (0.51, 2), (0.58, -5)]),
}


def _limit(value: float, ceiling: float) -> float:
    return min(ceiling, max(0, value))


def _recorded_input() -> tuple[int, list[tuple[float, int]], list[dict[str, Any]]]:
    capture_path = (
        Path(__file__).parents[2] / "fixtures/captures/issue70-rc8-smoothing.json"
    )
    rows = json.loads(capture_path.read_text(encoding="utf-8"))["rows"]
    rows = [r for r in rows if r.get("binding") == "1:channel:1"]
    rotations = [
        (r["t"], r["notches"] * (1 if r["direction"] == "up" else -1))
        for r in rows
        if r["kind"] == "rotate"
    ]
    return 76, rotations, [r for r in rows if r["kind"] == "raw"]


class _Community:
    """The supplied YAML's brightness policy, with immediate helper writes."""

    def __init__(self) -> None:
        self.memory: dict[str, tuple[int, float]] = {}

    def rotate(
        self, lab: LabHarness, lights: list[TemporalLightTarget], notches: int
    ) -> None:
        now = round(lab.clock.elapsed(), 1)
        for light in lights:
            state, attrs = light.reported_state()
            was_off = state == "off"
            remembered = self.memory.get(light.entity_id)
            if was_off:
                base = 0
            elif remembered and now - remembered[1] < 2:
                base = remembered[0]
            else:
                base = round((attrs["brightness"] or 0) / 2.55)
                remembered = None
            goal = int(_limit(base + _STEP * notches, 100))
            self.memory[light.entity_id] = goal, now
            if not was_off and remembered and goal == base:
                continue
            task = lab.spy.async_call(
                "light",
                "turn_on",
                {
                    "entity_id": light.entity_id,
                    "brightness": round(goal * 255 / 100),
                    "transition": 0
                    if was_off
                    else min(0.4 + 0.2 * (abs(notches) - 1), 1.0),
                },
            )
            lab.tasks.run_now(task)


def _candidate(strategy: str, original: Any, clock: Any) -> Any:
    last: float | None = None

    def smoothing(notches: int) -> float:
        nonlocal last
        now = clock.elapsed()
        gap = now - last if last is not None else None
        last = now
        if gap is None or gap >= 1.0:
            return original(notches)
        batch = min(0.4 + 0.12 * (notches - 1), 1.0)
        cadence = min(1.0, max(0.2, gap))
        if strategy == "batch":
            return batch
        if strategy == "cadence":
            return cadence
        return (batch + cadence) / 2

    return smoothing


def _metrics(
    samples: list[dict[str, Any]],
    light: TemporalLightTarget,
    turns: list[tuple[float, int]],
    initial: int,
    ideal: list[float],
) -> dict[str, Any]:
    first, last = turns[0][0], turns[-1][0]
    path = [s["physical"] for s in samples]
    times = [s["t"] for s in samples]
    reaction = next(
        (
            t - first
            for t, value in zip(times, path, strict=True)
            if t >= first and abs(value - initial) >= 1
        ),
        None,
    )
    goal = ideal[-1]
    tolerance = max(1.0, light.report_quantum / 2)
    # The first sample after the last excursion, not a transient crossing.
    excursions = [
        i for i, t in enumerate(times) if t >= last and abs(path[i] - goal) > tolerance
    ]
    settled = excursions[-1] + 1 if excursions else bisect_right(times, last)
    jumps = [abs(p["goal"] - p["source"]) for p in light.phases if p["duration"] == 0]
    reversals = []
    for i, ((_, previous), (at, direction)) in enumerate(
        zip(turns, turns[1:], strict=False), 1
    ):
        if previous * direction > 0:
            continue
        until = turns[i + 1][0] if i + 1 < len(turns) else times[-1]
        reversals.append(
            next(
                (
                    round(times[j] - at, 4)
                    for j in range(1, len(path))
                    if at <= times[j] < until
                    and (path[j] - path[j - 1]) * direction > 0.01
                ),
                None,
            )
        )
    idle_streak = longest = 0
    for i in range(1, len(path)):
        waiting = first <= times[i] <= last and abs(ideal[i] - path[i]) > tolerance
        idle_streak = (
            idle_streak + 1 if waiting and abs(path[i] - path[i - 1]) < 0.01 else 0
        )
        longest = max(longest, idle_streak)
    return {
        "reaction_s": reaction,
        "settling_s": round(times[settled] - last, 4) if settled < len(path) else None,
        "mean_tracking_error": mean(
            abs(v - p) for v, p, t in zip(ideal, path, times, strict=True) if t >= first
        ),
        "final_error": abs(path[-1] - goal),
        "max_instant_jump": max(jumps, default=0),
        "longest_idle_while_tracking_s": round(longest * _SAMPLE, 4),
        "reversal_reaction_s": reversals,
        "interrupted_transitions": sum(bool(p["interrupted"]) for p in light.phases),
        "off_start_drop": initial == 0
        and turns[0][1] > 0
        and any(
            first <= times[i] < (turns[1][0] if len(turns) > 1 else times[-1])
            and path[i] < path[i - 1] - 1
            for i in range(1, len(path))
        ),
    }


def _run(
    strategy: str,
    initial: int,
    turns: list[tuple[float, int]],
    raw: list[dict[str, Any]],
    profile: list[dict[str, Any]],
) -> dict[str, Any]:
    with ProcessGuards(), MonkeyPatch.context() as patch:
        lab = LabHarness(patch)
        try:
            lights = [
                TemporalLightTarget(
                    f"light.bench_{i}", on=initial > 0, brightness=initial, **options
                )
                for i, options in enumerate(profile, 1)
            ]
            for light in lights:
                lab.add_target(light)
            lab.load(e2490_node(_NODE))
            ids = [light.entity_id for light in lights]
            lab.setup_bindings(
                {
                    "node_id": _NODE,
                    "channel": 1,
                    "mode": "brightness",
                    "target": ids if len(ids) > 1 else ids[0],
                    "step": _STEP,
                    "step_curve": "linear",
                    "acceleration": 0,
                    "transition": 1.0 if strategy == "rc8_1.0" else 0.4,
                    "first_notch_transition": 0.4,
                }
            )
            (binding,) = lab.coordinator._bindings.values()
            lab.coordinator.rotation_trace.set_enabled(True)
            if strategy in ("batch", "cadence", "combined"):
                patch.setattr(
                    binding,
                    "_smoothing_transition",
                    _candidate(strategy, binding._smoothing_transition, lab.clock),
                )
            community = _Community()
            schedule: list[tuple[float, int, Any]] = [(t, 1, n) for t, n in turns]
            schedule.extend((r["t"], 0, r) for r in raw)
            schedule.sort(key=lambda event: event[:2])
            offset = 0
            horizon = turns[-1][0] + 3.0
            ideal: list[float] = []
            goal = float(initial)
            timeline: dict[str, list[dict[str, Any]]] = {name: [] for name in ids}
            for i in range(round(horizon / _SAMPLE) + 1):
                t = round(i * _SAMPLE, 4)
                while offset < len(schedule) and schedule[offset][0] <= t:
                    at, kind, value = schedule[offset]
                    offset += 1
                    lab.at(at)
                    if not kind:
                        if strategy != "community":
                            binding._handle_raw_input(
                                value["role"], value["event_type"], value["endpoint"]
                            )
                        continue
                    goal = _limit(goal + value * 255 * _STEP / 100, 255)
                    if strategy == "community":
                        community.rotate(lab, lights, value)
                    else:
                        binding._rotate_by(abs(value), value > 0)
                    lab.settle()
                lab.at(t)
                ideal.append(goal)
                for light in lights:
                    timeline[light.entity_id].append(
                        {
                            "t": t,
                            "ideal": goal,
                            "physical": round(light.physical_brightness(), 5),
                            "reported": light.value(),
                            "requested": light.requested()["brightness"]
                            if light.requested()["state"] == "on"
                            else 0,
                        }
                    )
            intents = lab.spy.accepted()
            times = [intent["t"] for intent in intents]
            span = max(_SAMPLE, turns[-1][0] - turns[0][0])
            notch_input = sum(abs(n) for _, n in turns)
            notch_accounted = (
                notch_input
                if strategy == "community"
                else sum(
                    row["notches"]
                    for row in lab.coordinator.rotation_trace.dump()
                    if row["kind"] == "rotate"
                )
            )
            assert not lab.safety.kinds() and not lab.spy.refused()
            return {
                "metrics": {
                    light.entity_id: _metrics(
                        timeline[light.entity_id], light, turns, initial, ideal
                    )
                    for light in lights
                },
                "service_calls": len(intents),
                "service_calls_per_input_second": len(intents) / span
                if len(turns) > 1
                else None,
                "max_calls_in_one_second": max(
                    (bisect_right(times, t + 1) - i for i, t in enumerate(times)),
                    default=0,
                ),
                "notches_at_binding_input": notch_input,
                "input_notches_without_rotation_row": notch_input - notch_accounted,
                "service_intents": intents,
                "samples": timeline,
            }
        finally:
            lab.close()


def benchmark() -> dict[str, Any]:
    initial, turns, raw = _recorded_input()
    scenarios = {
        name: (start, events, []) for name, (start, events) in _SCENARIOS.items()
    }
    scenarios["issue70"] = initial, turns, raw
    return {
        "schema": "bilresa-rotation-benchmark/1",
        "hardware_claim": "none",
        "sample_s": _SAMPLE,
        "step_pct": _STEP,
        "acceleration": 0,
        "profiles": _PROFILES,
        "scenarios": {
            name: {
                "initial_brightness": start,
                "turns": events,
                "profiles": {
                    key: {
                        s: _run(s, start, events, raw_rows, profile)
                        for s in _STRATEGIES
                    }
                    for key, profile in _PROFILES.items()
                },
            }
            for name, (start, events, raw_rows) in scenarios.items()
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(
        json.dumps(benchmark(), separators=(",", ":")) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
