"""ARM-comparison bridge: an Agent Lab recording as scenarios of the original-firmware
emulation harness, and the lab's firmware model compared with that harness's logs.

Pure: no emulation and no file or network access here. The host-side orchestrator
(outside the repository) writes the scenarios, runs the harness in its sandbox and
hands the logs back to ``compare``. See ``ARM.md``.

The conversion depends only on the device's own primitive operations (``ab``,
``button``), its ``active_groups`` and the firmware model's rules; never on
production code. It follows the conventions of the held-out sets (set 2 generators):

* E2490 plan ``{flags, buttons, operations}``: an encoder edge at tick t is an
  ``ab`` op at t, followed by ``sample`` + ``read_queue`` at t and t+1 (a level is
  stable on its second sample; the consumer pass takes the one impulse a sample can
  make), plus ticks 1 and 2 (the model samples from tick 1 and the first stable
  sample only records the phase). Between those ticks every sample of the model's
  dense grid is a no-op, so the plan and the dense model see the same thing. A
  ``buttons`` scan carries the contact levels on the 20-tick grid from 0 to 1600
  ticks after the device's last op. No ``expire``/``work``: the harness fires
  timers itself, after the inputs of a shared tick (``input-first``).
* E2489 case ``{id, edges, end, expected: None, gate}``: edges ``[tick, ep,
  pressed]``, ``end`` 33 scan passes after the last edge on the 20-tick grid,
  gate 1 (the lab's E2489 runs with the operating gate on).

What the harness cannot express is reported as UNSUPPORTED instead of guessed.
"""

from __future__ import annotations

import copy
import re
from typing import Any

from tests.lab.agentlab.recording import validate
from tests.lab.firmware.contracts import FirmwareInput, FirmwareProfileError
from tests.lab.firmware.e2489 import E2489Profile
from tests.lab.firmware.e2490 import E2490Profile, E2490Rules

SCAN = 20
E2490_TAIL = 1600  # buttons scans after the last op (set 2: last span + 1600)
E2489_TAIL_PASSES = 33  # set 2: end = last edge + 33 passes, on the scan grid
# The harness names the two indicator calls after code addresses.
NEUTRAL = {"led_ac50": "indicator_a", "led_abf0": "indicator_b"}


class Unsupported(ValueError):
    """The harness cannot reproduce this input; nothing is guessed."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"UNSUPPORTED: {reason}")
        self.reason = reason


def _check_ticks(recording: dict[str, Any]) -> None:
    ops = recording.get("ops") if isinstance(recording, dict) else None
    for op in ops if isinstance(ops, list) else []:  # validate refuses the rest
        at = op.get("at") if isinstance(op, dict) else None
        if type(at) is not int:
            raise Unsupported(f"the harness takes integer ticks only: {op!r}")


def _device_ops(recording: dict[str, Any], name: str) -> list[dict[str, Any]]:
    return [op for op in recording["ops"] if op.get("device") == name]


def _e2490_plan(
    spec: dict[str, Any], ops: list[dict[str, Any]], tie_order: str
) -> dict[str, Any]:
    if tie_order != "input-first":
        raise Unsupported(
            f"tie order {tie_order!r}: the harness fires a timer after the inputs "
            "of its tick (input-first) only"
        )
    edges: dict[int, list[int]] = {}
    for op in ops:
        if op["op"] == "ab":
            edges.setdefault(op["at"], []).append(op["level"])
    presses = [op for op in ops if op["op"] == "button"]
    samples: set[int] = set()
    if edges:
        samples = {1, 2} | {t + d for t in edges for d in (0, 1) if t + d >= 1}
    scans: list[int] = []
    if presses:
        scans = list(range(0, ops[-1]["at"] + E2490_TAIL + 1, SCAN))
    levels, pending = {"center": False, "group": False}, list(presses)
    operations: list[list[Any]] = []
    for t in sorted(set(edges) | samples | set(scans)):
        operations += [[t, "ab", format(level, "02b")] for level in edges.get(t, [])]
        if t in samples:
            operations += [[t, "sample"], [t, "read_queue"]]
        if scans and t % SCAN == 0 and t <= scans[-1]:
            while pending and pending[0]["at"] <= t:
                op = pending.pop(0)
                levels[op["line"]] = op["pressed"]
            operations.append([t, "buttons", levels["center"], levels["group"]])
    groups = spec.get("active_groups", [True, True, True])
    return {
        "flags": [int(g) for g in groups],
        "buttons": bool(presses),
        "operations": operations,
    }


def harness_id(name: str) -> str:
    """A device name as the harness's case/plan id (it names the log file)."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)


def _e2489_case(name: str, ops: list[dict[str, Any]]) -> dict[str, Any]:
    edges = [[op["at"], int(op["line"][2]), int(op["pressed"])] for op in ops]
    last = edges[-1][0]
    end = -(-(last + E2489_TAIL_PASSES * SCAN) // SCAN) * SCAN
    return {
        "id": harness_id(name),
        "edges": edges,
        "end": end,
        "expected": None,
        "gate": 1,
    }


def to_harness(recording: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """``{device: {"model", "scenario"}}``, or ``{"model", "status": "unsupported",
    "reason"}`` for a device the harness cannot reproduce. Raises ``Unsupported``
    for a recording with a non-integer tick and ``InvalidRecording`` for a
    malformed one. Transport ops, faults and latency act on the delivery, not on
    the firmware, and are not part of a scenario."""
    _check_ticks(recording)
    validate(recording)
    tie_order = recording["assumptions"].get("tie_order", "input-first")
    return {
        spec["name"]: _device_plan(
            spec, _device_ops(recording, spec["name"]), tie_order
        )
        for spec in recording["devices"]
    }


def _device_plan(spec, ops, tie_order):
    name, model = spec["name"], spec["model"]
    try:
        if not ops:
            raise Unsupported("the device has no operations")
        scenario = (
            _e2490_plan(spec, ops, tie_order)
            if model == "E2490"
            else _e2489_case(name, ops)
        )
    except Unsupported as err:
        return {"model": model, "status": "unsupported", "reason": err.reason}
    return {"model": model, "scenario": scenario}


def _input(op: dict[str, Any]) -> FirmwareInput:
    """The firmware input of one primitive op, as ``VirtualDevice`` builds it."""
    if op["op"] == "ab":
        return FirmwareInput("electrical_ab", op["at"], "ab", op["level"])
    return FirmwareInput("gpio_button", op["at"], op["line"], 0 if op["pressed"] else 1)


def model_prediction(recording: dict[str, Any], device: str) -> dict[str, Any]:
    """The lab model's observables for ``device`` over the harness scenario's horizon.

    The model runs its normal interface (electrical inputs, dense sampling, scans
    every 20 ticks), as in a lab session, up to the scenario's last op; then the
    batch timers still running fire, as the harness fires them after its last op.
    """
    _check_ticks(recording)
    validate(recording)
    spec = next((d for d in recording["devices"] if d["name"] == device), None)
    if spec is None:
        raise KeyError(device)
    ops = _device_ops(recording, device)
    tie_order = recording["assumptions"].get("tie_order", "input-first")
    entry = _device_plan(spec, ops, tie_order)
    model = entry["model"]
    if "scenario" not in entry:
        return {"model": model, "status": "unsupported", "reason": entry["reason"]}
    scenario = entry["scenario"]
    try:
        if model == "E2490":
            profile = E2490Profile(
                active_groups=tuple(spec.get("active_groups", [True, True, True])),  # type: ignore[arg-type]
                rules=E2490Rules(tie_order="input-first"),
            )
            for op in ops:
                profile.apply(_input(op))
            profile.advance_to(scenario["operations"][-1][0])
            while (timer := profile.next_timer()) is not None:
                profile.expire(timer[1], timer[0])
                profile.work(timer[0])
            return {
                "model": model,
                "status": "ok",
                "events": [
                    [i.fw_tick, i.endpoint, i.event_name, i.count]
                    for i in profile.intents
                ],
                "indicator": [
                    [r.fw_tick, r.kind, r.index, r.arg] for r in profile.driver_requests
                ],
                "button_packets": [list(p) for p in profile.button_packets],
                "host_selectors": [],  # the lab has no host group packet
                "assumptions": list(profile.assumptions),
            }
        e2489 = E2489Profile()
        for op in ops:
            e2489.apply(_input(op))
        e2489.advance_to(scenario["end"])
        return {
            "model": model,
            "status": "ok",
            "events": [
                [i.fw_tick, i.endpoint, i.event_name, i.count] for i in e2489.intents
            ],
            "internal": [
                [p.fw_tick, p.descriptor_id, p.packet_type, p.count]
                for p in e2489.internal_packets
            ],
            "assumptions": sorted(
                {"extrapolated"}
                if any(i.extrapolated for i in e2489.intents)
                else set()
            ),
        }
    except FirmwareProfileError as err:
        return {"model": model, "status": "model_refused", "reason": str(err)}


def _one_subscriber(packets: list[list[Any]]) -> list[list[Any]]:
    """The harness logs a button packet once per subscriber; keep the first's."""
    if not packets:
        return []
    first = packets[0][4]
    return [list(p[:4]) for p in packets if p[4] == first]


def compare(prediction: dict[str, Any], harness_log: dict[str, Any]) -> dict[str, Any]:
    """``{"status": match | mismatch | harness_refused | model_refused | unsupported,
    "detail"}``; the decision rule of the set-2 comparison (compare_set2.py): a
    match needs events and internal packets (E2489), or events, indicator calls,
    button packets and host selectors (E2490), all equal."""
    if prediction["status"] != "ok":
        return {"status": prediction["status"], "detail": prediction.get("reason")}
    if harness_log.get("failure"):
        return {"status": "harness_refused", "detail": harness_log["failure"]}
    if prediction["model"] == "E2490":
        want = {
            "events": [list(e[:4]) for e in harness_log["events"]],
            "indicator": [
                [x[0], NEUTRAL.get(x[1], x[1]), x[2], x[3]] for x in harness_log["led"]
            ],
            "button_packets": _one_subscriber(harness_log["button_packets"]),
            "host_selectors": list(harness_log["selectors"]),
        }
    else:
        want = {
            "events": [list(e[:4]) for e in harness_log["events"]],
            "internal": [list(p[:4]) for p in harness_log["internal"]],
        }
    bad = {
        key: {"harness": value, "model": prediction[key]}
        for key, value in want.items()
        if value != prediction[key]
    }
    detail = copy.deepcopy(bad)
    if bad and prediction.get("assumptions"):
        detail["model_assumptions"] = prediction["assumptions"]
    return {"status": "mismatch" if bad else "match", "detail": detail}
