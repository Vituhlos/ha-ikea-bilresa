"""Seeded fuzzing of the production integration through the Agent Lab.

``generate(seed)`` builds a valid recording from a seed (devices, targets, production
bindings, user gestures, optionally lab-model faults). ``fuzz`` runs a range of seeds,
keeps every run that violates an invariant, and returns them as *findings*. A finding
is only a lead: ``minimize`` shrinks it, ``classify`` says whether it needs a lab fault
model, and nothing here says anything about physical devices.

A finding made WITHOUT faults (``faults=False``) depends only on the firmware models
(emulated original code) and the production code. A finding that needs a fault depends
on the lab's delivery model too and is labelled so.
"""

from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Any

from tests.lab.firmware.contracts import FirmwareProfileError

from .invariants import EXTENDED_INVARIANTS
from .recording import Assumptions, InvalidRecording
from .session import BudgetExceeded, LabSession, run

SCHEMA = "bilresa-lab-finding/1"
WHEEL, PAIR = 14, 9001
GAPS = (0, 1, 3, 20, 60, 200, 480, 500, 506, 520, 1000, 1010, 1500, 2600)
BRIGHT_STEPS = (1, 3, 5, 10)
RESPONSES = ("multi_press", "fast")  # "instant" is disabled by the integration itself


@dataclass(frozen=True)
class Options:
    faults: bool = False  # lab delivery faults (drop, duplicate, outage)
    max_gestures: int = 7
    wheel: bool = True
    pair: bool = True


def _faults(rng: random.Random) -> tuple[list[dict[str, Any]], bool]:
    faults: list[dict[str, Any]] = []
    outage = False
    for _ in range(rng.randint(1, 2)):
        kind = rng.choice(("duplicate", "drop", "outage"))
        if kind == "outage":
            start = rng.choice((100, 600, 1200, 2000))
            faults.append(
                {
                    "kind": kind,
                    "from": start,
                    "to": start + rng.choice((400, 1500, 3000)),
                }
            )
            outage = True
        else:
            faults.append(
                {
                    "kind": kind,
                    "event": rng.choice(
                        (
                            "initial_press",
                            "multi_press_ongoing",
                            "multi_press_complete",
                            "short_release",
                        )
                    ),
                    "nth": rng.randint(1, 3),
                }
            )
    return faults, outage


def generate(seed: int, options: Options | None = None) -> dict[str, Any]:
    """A valid recording that is a pure function of ``seed`` and ``options``."""
    options = options or Options()
    rng = random.Random(seed)
    faults, outage = _faults(rng) if options.faults else ([], False)
    session = LabSession(
        id=f"fuzz-{seed}", seed=seed, assumptions=Assumptions(faults=faults)
    )
    wheel = pair = None
    light_kwargs = {
        "on": rng.random() < 0.8,
        "brightness": rng.choice((1, 30, 128, 254, 255)),
    }
    session.add_target("light", "light.a", **light_kwargs)
    if rng.random() < 0.5:
        session.add_target("light", "light.b", on=True, brightness=100)
    targets = ["light.a"] + (["light.b"] if len(session._targets) > 1 else [])
    if options.wheel:
        wheel = session.add_e2490("wheel", WHEEL)
        for channel in rng.sample((1, 2, 3), rng.randint(1, 3)):
            binding = {
                "node_id": WHEEL,
                "channel": channel,
                "target": rng.choice(targets),
                "mode": "brightness",
                "step": rng.choice(BRIGHT_STEPS),
                "step_curve": rng.choice(("linear", "perceptual")),
                "transition": rng.choice((0.0, 0.0, 0.5)),
            }
            if rng.random() < 0.6:
                binding["click_action"] = rng.choice(("toggle", "none"))
            session.add_binding(binding)
    if options.pair:
        pair = session.add_e2489("pair", PAIR)
        for endpoint in rng.sample((1, 2), rng.randint(1, 2)):
            session.add_binding(
                {
                    "node_id": PAIR,
                    "endpoint": endpoint,
                    "target": rng.choice(targets),
                    "click_action": "toggle",
                    "button_response": rng.choice(RESPONSES),
                }
            )
    handles = [h for h in (wheel, pair) if h is not None]
    for _ in range(rng.randint(2, options.max_gestures)):
        handle = rng.choice(handles)
        at = max(handle.cursor, 3) + rng.choice(GAPS)
        if handle is wheel:
            kind = rng.choices(("rotate", "center", "group"), (6, 2, 2))[0]
            if kind == "rotate":
                handle.rotate(
                    rng.randint(0, 1),
                    rng.randint(1, 9),
                    at=at,
                    step=rng.choice((2, 2, 3)),
                )
            else:
                handle.click(
                    kind,
                    at=at,
                    count=rng.randint(1, 4),
                    hold=rng.choice((60, 60, 300, 800)),
                )
        else:
            handle.click(
                rng.choice(("ep1", "ep2")),
                at=at,
                count=rng.randint(1, 5),
                hold=rng.choice((60, 60, 120, 760)),
                gap=rng.choice((40, 80, 400, 500)),
            )
    if outage:
        for fault in faults:
            if fault["kind"] == "outage":
                session.transport("disconnected", at=fault["from"])
                session.transport("connected", at=fault["to"])
                session.transport("nodes", at=fault["to"])
    recording = session.recording()
    recording.pop("end_tick", None)  # nothing ran yet: let the replay settle
    recording["fuzz"] = {"seed": seed, "faults": options.faults}
    return recording


def evaluate(recording: dict[str, Any]) -> dict[str, Any] | None:
    """Run a recording; return ``{violated, digest}`` or None if nothing is wrong.

    A recording the lab or a firmware model refuses, or one that does not settle, is
    *not* a finding of the integration: it is returned with ``kind`` set so a caller
    can count it.
    """
    try:
        report = run(recording, invariants=EXTENDED_INVARIANTS)
    except (InvalidRecording, FirmwareProfileError) as err:
        return {"kind": "refused", "detail": str(err)}
    except BudgetExceeded as err:
        return {"kind": "budget", "detail": str(err)}
    if report.verdict == "unsettled":
        return {"kind": "unsettled"}
    violated = sorted(e["name"] for e in report.expectations if not e["held"])
    if not violated:
        return None
    return {"kind": "violated", "violated": violated, "digest": report.digest}


def fuzz(first_seed: int, count: int, options: Options | None = None) -> dict[str, Any]:
    """Run ``count`` seeds from ``first_seed``; findings are keyed by violated set."""
    options = options or Options()
    findings: dict[str, list[int]] = {}
    other = {"refused": 0, "budget": 0, "unsettled": 0}
    for seed in range(first_seed, first_seed + count):
        result = evaluate(generate(seed, options))
        if result is None:
            continue
        if result["kind"] != "violated":
            other[result["kind"]] += 1
            continue
        findings.setdefault("+".join(result["violated"]), []).append(seed)
    return {
        "schema": SCHEMA,
        "hardware_claim": "none",
        "first_seed": first_seed,
        "count": count,
        "options": options.__dict__,
        "findings": {
            k: {"seeds": v, "count": len(v)} for k, v in sorted(findings.items())
        },
        "not_a_finding": other,
    }
