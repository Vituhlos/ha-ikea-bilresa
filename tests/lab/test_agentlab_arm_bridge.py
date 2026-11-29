"""The ARM-comparison bridge (``agentlab/arm_bridge.py``), without the emulation.

The harness itself runs outside the repository; here the bridge's scenarios are
checked for the held-out set conventions, and played through the firmware model's
low-level interface (``oracle_e2490.run_plan`` / the E2489 oracle), which must give
the same observables as the lab's own dense run of the model.
"""

from __future__ import annotations

from functools import cache
import json
import random
from typing import Any

import pytest

from tests.lab.agentlab import arm_bridge
from tests.lab.agentlab.arm_bridge import (
    Unsupported,
    compare,
    model_prediction,
    to_harness,
)
from tests.lab.agentlab.experiments import EXPERIMENTS
from tests.lab.agentlab.recording import Assumptions
from tests.lab.agentlab.session import LabSession
from tests.lab.firmware import oracle, oracle_e2490

PHASES = ("11", "01", "00", "10")


def _check_plan(plan: dict[str, Any]) -> None:
    """The self-check of the set-2 E2490 generator."""
    assert set(plan) == {"flags", "buttons", "operations"}
    assert len(plan["flags"]) == 3 and all(f in (0, 1) for f in plan["flags"])
    ticks = [o[0] for o in plan["operations"]]
    assert ticks == sorted(ticks) and ticks[0] >= 0
    pending = 0
    for t, op, *args in plan["operations"]:
        assert type(t) is int
        assert op in ("ab", "sample", "read_queue", "buttons"), op
        if op == "ab":
            assert args[0] in PHASES
        elif op == "buttons":
            assert plan["buttons"] and t % 20 == 0
            assert len(args) == 2 and all(isinstance(a, bool) for a in args)
        else:
            assert not args
        pending = 0 if op == "read_queue" else pending + (op == "sample")
        assert pending < 256
    scans = [t for t, op, *_ in plan["operations"] if op == "buttons"]
    assert not scans or scans == list(range(0, scans[-1] + 1, 20))


def _check_case(case: dict[str, Any]) -> None:
    """The self-check of the set-2 E2489 generator."""
    assert set(case) == {"id", "edges", "end", "expected", "gate"}
    ticks = [e[0] for e in case["edges"]]
    assert ticks == sorted(ticks)
    assert all(
        type(t) is int and t >= 0 and ep in (1, 2) and v in (0, 1)
        for t, ep, v in case["edges"]
    )
    assert case["end"] % 20 == 0 and case["end"] >= ticks[-1]
    assert case["gate"] == 1 and case["expected"] is None


def _plan_observables(entry: dict[str, Any], groups: list[bool]) -> dict[str, Any]:
    """Play the scenario through the model's low-level interface (as the set-1/2
    comparison does) and return the observables ``model_prediction`` returns."""
    scenario = entry["scenario"]
    if entry["model"] == "E2490":
        host: list[int] = []
        profile = oracle_e2490.run_plan(
            {
                "active_groups": scenario["flags"],
                "operations": scenario["operations"],
            },
            host_selectors=host,
        )
        assert scenario["flags"] == [int(g) for g in groups]
        return {
            "events": [
                [i.fw_tick, i.endpoint, i.event_name, i.count] for i in profile.intents
            ],
            "indicator": [
                [r.fw_tick, r.kind, r.index, r.arg] for r in profile.driver_requests
            ],
            "button_packets": [list(p) for p in profile.button_packets],
            "host_selectors": host,
        }
    profile = oracle.run_case(
        {
            "edges": scenario["edges"],
            "through_tick": scenario["end"],
            "operating_gate": scenario["gate"],
        }
    )
    return {
        "events": [list(e) for e in oracle.observed(profile)],
        "internal": oracle.packets(profile),
    }


def _assert_equivalent(recording: dict[str, Any]) -> dict[str, dict[str, Any]]:
    converted = to_harness(recording)
    for spec in recording["devices"]:
        entry = converted[spec["name"]]
        if "scenario" not in entry:
            continue
        (_check_plan if entry["model"] == "E2490" else _check_case)(entry["scenario"])
        predicted = model_prediction(recording, spec["name"])
        assert predicted["status"] == "ok", predicted
        played = _plan_observables(entry, spec.get("active_groups", [True] * 3))
        assert {k: predicted[k] for k in played} == played, spec["name"]
    return converted


@cache
def _experiment(name: str) -> dict[str, Any]:
    return EXPERIMENTS[name].build()


@pytest.mark.parametrize("name", sorted(EXPERIMENTS))
def test_experiment_recordings_give_valid_equivalent_scenarios(name: str) -> None:
    converted = _assert_equivalent(_experiment(name))
    assert converted and all("scenario" in e for e in converted.values())


def test_round_trip_rotation_centre_and_group() -> None:
    session = LabSession(id="round-trip")
    wheel = session.add_e2490("wheel", 14)
    wheel.rotate(1, 1, at=3)  # 01 at 3, 00 at 5
    wheel.click("center", at=40, hold=20)
    wheel.click("group", at=200, hold=20)
    recording = session.recording()
    plan = to_harness(recording)["wheel"]["scenario"]
    head = [[1, "sample"], [1, "read_queue"], [2, "sample"], [2, "read_queue"]]
    head += [[3, "ab", "01"], [3, "sample"], [3, "read_queue"]]
    head += [[4, "sample"], [4, "read_queue"]]
    head += [[5, "ab", "00"], [5, "sample"], [5, "read_queue"]]
    head += [[6, "sample"], [6, "read_queue"]]
    scans = [[t, "buttons", t == 40, t == 200] for t in range(0, 220 + 1600 + 1, 20)]
    assert plan == {
        "flags": [1, 1, 1],
        "buttons": True,
        "operations": [scans[0], *head, *scans[1:]],
    }
    predicted = model_prediction(recording, "wheel")
    assert [e[2] for e in predicted["events"]][:2] == ["InitialPress", "ShortRelease"]
    assert [r[1] for r in predicted["indicator"]] == ["indicator_a"] * 2 + [
        "indicator_b"
    ]
    _assert_equivalent(recording)


def _random_recording(seed: int) -> dict[str, Any]:
    rng = random.Random(seed)
    session = LabSession(id=f"random-{seed}", seed=seed)
    handles = []
    if rng.random() < 0.8:
        groups = tuple(rng.random() < 0.7 for _ in range(3))
        handles.append(session.add_e2490("wheel", 14, active_groups=groups))
    if not handles or rng.random() < 0.5:
        handles.append(session.add_e2489("pair", 9001))
    t = rng.randint(3, 40)
    for _ in range(rng.randint(1, 6)):
        handle = rng.choice(handles)
        if handle.model == "E2490":
            kind = rng.choice(["rotate", "rotate", "center", "group", "hold"])
            if kind == "rotate":
                end = handle.rotate(rng.randint(0, 1), rng.randint(1, 8), at=t)
            elif kind == "hold":
                end = handle.press("center", at=t, hold=rng.randint(700, 2200))
            else:
                end = handle.click(
                    kind, at=t, count=rng.randint(1, 3), hold=rng.randint(1, 80)
                )
        else:
            line = rng.choice(["ep1", "ep2"])
            if rng.random() < 0.3:
                end = handle.press(line, at=t, hold=rng.randint(700, 3200))
            else:
                end = handle.click(
                    line, at=t, count=rng.randint(1, 4), hold=rng.randint(1, 80)
                )
        t = end + rng.choice(
            [1, rng.randint(1, 60), rng.randint(480, 540), rng.randint(500, 1500)]
        )
    return session.recording()


@pytest.mark.parametrize("seed", range(6))
def test_random_recordings_deterministic_and_serialisable(seed: int) -> None:
    recording = _random_recording(seed)
    first = to_harness(recording)
    assert to_harness(_random_recording(seed)) == first
    assert json.loads(json.dumps(first)) == first
    _assert_equivalent(recording)


def test_fractional_tick_is_unsupported() -> None:
    recording = _random_recording(1)
    recording["ops"][0]["at"] = 3.25
    with pytest.raises(Unsupported, match="UNSUPPORTED: .*integer ticks"):
        to_harness(recording)


def test_timer_first_and_idle_device_are_unsupported() -> None:
    session = LabSession(id="u", assumptions=Assumptions(tie_order="timer-first"))
    session.add_e2490("wheel", 14).rotate(1, 1, at=3)
    session.add_e2489("pair", 9001)
    recording = session.recording()
    converted = to_harness(recording)
    assert converted["wheel"]["status"] == "unsupported"
    assert "input-first" in converted["wheel"]["reason"]
    assert converted["pair"] == {
        "model": "E2489",
        "status": "unsupported",
        "reason": "the device has no operations",
    }
    predicted = model_prediction(recording, "wheel")
    assert compare(predicted, {})["status"] == "unsupported"


def test_compare_decision_rule() -> None:
    session = LabSession(id="c")
    session.add_e2489("pair", 9001).click("ep1", at=50)
    recording = session.recording()
    predicted = model_prediction(recording, "pair")
    log = {
        "failure": None,
        "events": [[*e, "extra"] for e in predicted["events"]],
        "internal": [[*p, 0] for p in predicted["internal"]],
    }
    assert compare(predicted, log) == {"status": "match", "detail": {}}
    log["internal"] = log["internal"][:-1]
    assert set(compare(predicted, log)["detail"]) == {"internal"}
    assert compare(predicted, {"failure": {"reason": "host-timeout"}})["status"] == (
        "harness_refused"
    )
    e2490 = LabSession(id="d")
    e2490.add_e2490("wheel", 14).click("group", at=40, hold=20)
    rec = e2490.recording()
    pred = model_prediction(rec, "wheel")
    names = {v: k for k, v in arm_bridge.NEUTRAL.items()}
    log = {
        "events": pred["events"],
        "led": [[t, names[k], i, a] for t, k, i, a in pred["indicator"]],
        "button_packets": [[*p, s] for p in pred["button_packets"] for s in (7, 9)],
        "selectors": [],
    }
    assert compare(pred, log)["status"] == "match"
