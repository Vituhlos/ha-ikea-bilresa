"""Metamorphic relations: transform a recording, run both, compare where the
targets end up.

A metamorphic relation needs no expected value: it states that two runs must end
in the same state (exactly, or within a stated grain). ``variants(recording)``
returns the transformed pairs; ``check(recording)`` runs them. A relation whose
preconditions the recording does not meet is ``not_applicable`` with a reason,
never a pass. Every result is a simulation (``hardware_claim`` none).

Relations (``GAP`` = 5000 ticks, about 4.9 s: past the binding's 3 s resync window,
the firmware's publish timer and every gesture timeout):

* ``rename``: new entity ids, node ids and device names change nothing but names;
* ``shift``: every op 3000 ticks later gives the same end state;
* ``split``: one rotation split at an impulse boundary into two halves ``GAP``
  apart ends where the unsplit one does (control: the same later ops shifted by
  ``GAP``), within 2 x grain; needs no acceleration, a linear curve, echoes that
  arrive, no other op inside the rotation, the same firmware notches both ways.
  Clamping does not break it (both halves turn the same way);
* ``mirror``: the last rotation followed, ``GAP`` later, by the same rotation the
  other way ends where the run before that rotation ended, within 2 x grain;
  needs what ``split`` needs, no value call at a limit and firmware notches that
  cancel;
* ``tick``: the run with every unit ``SPREAD`` ticks apart ends the same under
  1/1024 s and 1/950 s per tick (no faults, no transport ops).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
import math
from typing import Any

from tests.lab.firmware.contracts import FirmwareProfileError

from .invariants import _notches_by_channel
from .minimize import units
from .oracles import (
    EPS,
    MODE_BRIGHTNESS,
    World,
    _binding,
    device_value,
    grain,
    intent_mode,
    request_bounds,
    world_of,
)
from .recording import Assumptions, InvalidRecording
from .session import TARGETS, BudgetExceeded, run

GAP = 5000
SHIFT = 3000
SPREAD = 4500  # 4.4-4.7 s: the last call of a unit plus the 3 s resync, at any tick
TICKS = ("1/1024", "1/950")
SCHEMA = "bilresa-lab-metamorphic/1"
RELATIONS = ("rename", "shift", "split", "mirror", "tick")
_ENTITY_FIELDS = (
    "target",
    "click_target",
    "double_press_target",
    "triple_press_target",
    "hold_target",
)


@dataclass
class Variant:
    name: str
    variant: dict[str, Any] | None  # None: not applicable
    control: dict[str, Any] | None = None  # None: the original recording
    variant_tick: str | None = None
    control_tick: str | None = None
    tolerance: str = "exact"  # or "grain"
    reason: str | None = None
    names: dict[str, str] | None = None  # rename: original entity -> new


def _fresh(recording: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(recording)
    out.pop("end_tick", None)  # always run out, whatever was moved
    return out


def _static_world(recording: dict[str, Any]) -> World:
    """The recording's bindings and fresh targets, for preconditions and grains."""
    targets = {
        t["entity_id"]: TARGETS[t["type"]](
            t["entity_id"],
            **{k: v for k, v in t.items() if k not in ("type", "entity_id")},
        )
        for t in recording.get("targets", [])
    }
    return World(
        bindings=[_binding(b) for b in recording.get("bindings", [])],
        kinds={t["entity_id"]: t["type"] for t in recording.get("targets", [])},
        targets=targets,
        final={},
        timeline=[],
        nodes={},
    )


def _linear_reason(recording: dict[str, Any]) -> str | None:
    """Why splitting or reversing a rotation may change the end state by design."""
    world = _static_world(recording)
    for b in world.bindings:
        if b.wheel and b.acceleration > 0:
            return "acceleration"
        if b.wheel and b.mode == MODE_BRIGHTNESS and b.curve != "linear":
            return "perceptual curve"
    if any(t["type"] == "temporal_light" for t in recording.get("targets", [])):
        return "a temporal light can continue moving during a resync"
    if any(t.get("echo_delay", 0.0) is None for t in recording.get("targets", [])):
        return "a target never reports (echo_delay None): resync reads a stale state"
    if any(len(world.movers(e)) > 1 for e in world.targets):
        return "several bindings move one target (each tracks its own value)"
    if any(op["op"] == "availability" for op in recording["ops"]):
        return "a target drops out: what it misses depends on when"
    return None


def _press_follows(ops: list[dict[str, Any]], unit: list[int]) -> bool:
    """A button op of the same device starts within 2600 ticks after the rotation:
    the integration suppresses the trailing rotation of the gesture before a
    press, by design, so moving the rotation in time changes what is suppressed."""
    device, end = ops[unit[0]]["device"], ops[unit[-1]]["at"]
    return any(
        op.get("device") == device
        and op["op"] == "button"
        and end < op["at"] <= end + 2600
        for op in ops
    )


def _rotations(recording: dict[str, Any]) -> list[list[int]]:
    ops = recording["ops"]
    return [
        u
        for u in units(ops)
        if str(ops[u[0]].get("group", "")).startswith("rotate#")
        and len(u) >= 4
        and all(ops[i]["op"] == "ab" for i in u)  # a hand-made group may hold others
    ]


def _clear(ops: list[dict[str, Any]], unit: list[int], margin: int) -> bool:
    """No other op falls inside the unit's span (plus ``margin``)."""
    first, last = ops[unit[0]]["at"], ops[unit[-1]]["at"] + margin
    inside = set(unit)
    return not any(
        first <= op["at"] <= last for i, op in enumerate(ops) if i not in inside
    )


# -- the transformations --------------------------------------------------------


def renamed(recording: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    out = _fresh(recording)
    names = {t["entity_id"]: f"{t['entity_id']}_mm" for t in out["targets"]}
    devices = {d["name"]: f"{d['name']}_mm" for d in out["devices"]}
    nodes = {d["node_id"]: d["node_id"] + 100 for d in out["devices"]}
    for d in out["devices"]:
        d["name"], d["node_id"] = devices[d["name"]], nodes[d["node_id"]]
    for t in out["targets"]:
        t["entity_id"] = names[t["entity_id"]]
        if "members" in t:
            t["members"] = [names.get(m, m) for m in t["members"]]
    for b in out["bindings"]:
        node = int(b["node_id"]) + 100
        b["node_id"] = str(node) if isinstance(b["node_id"], str) else node
        for key in _ENTITY_FIELDS:
            value = b.get(key)
            if isinstance(value, str):
                b[key] = names.get(value, value)
            elif isinstance(value, list):
                b[key] = [names.get(v, v) for v in value]
        if b.get("scenes"):
            b["scenes"] = [names.get(v, v) for v in b["scenes"]]
    for op in out["ops"]:
        if "device" in op:
            op["device"] = devices[op["device"]]
        if op["op"] in ("external_change", "availability"):
            op["target"] = names[op["target"]]
    for fault in out["assumptions"].get("faults", []):
        if "device" in fault:
            fault["device"] = devices.get(fault["device"], fault["device"])
    return out, names


def shifted(recording: dict[str, Any], ticks: int = SHIFT) -> dict[str, Any]:
    out = _fresh(recording)
    for op in out["ops"]:
        op["at"] += ticks
    for fault in out["assumptions"].get("faults", []):
        for key in ("from", "to"):
            if key in fault:
                fault[key] += ticks
    return out


def _split(recording: dict[str, Any]) -> Variant:
    reason = _linear_reason(recording)
    if reason:
        return Variant("split", None, reason=reason)
    ops = recording["ops"]
    for unit in _rotations(recording):
        if not _clear(ops, unit, 600) or _press_follows(ops, unit):
            continue
        cut = unit[2 * (len(unit) // 4)]  # an impulse boundary near the middle
        end = ops[unit[-1]]["at"]
        control, variant = _fresh(recording), _fresh(recording)
        for i, op in enumerate(ops):
            if op["at"] > end:
                control["ops"][i]["at"] += GAP
                variant["ops"][i]["at"] += GAP
            elif i in unit and unit.index(i) >= unit.index(cut):
                variant["ops"][i]["at"] += GAP
        return Variant("split", variant, control=control, tolerance="grain")
    return Variant(
        "split", None, reason="no rotation of 2+ impulses clear of other ops"
    )


def _mirror(recording: dict[str, Any]) -> Variant:
    reason = _linear_reason(recording)
    if reason:
        return Variant("mirror", None, reason=reason)
    ops = recording["ops"]
    rotations = _rotations(recording)
    if not rotations:
        return Variant("mirror", None, reason="no rotation of 2+ impulses")
    unit = rotations[-1]
    start, end = ops[unit[0]]["at"], ops[unit[-1]]["at"]
    device = ops[unit[0]]["device"]
    if not _clear(ops, unit, 600):
        return Variant("mirror", None, reason="another op inside the rotation")
    if _press_follows(ops, unit):
        return Variant("mirror", None, reason="a press follows the rotation")
    before = [op for op in ops if op["at"] < start]
    previous = [
        op["level"] for op in before if op.get("device") == device and op["op"] == "ab"
    ]
    levels = [ops[i]["level"] for i in unit]
    back = [*reversed(levels[:-1]), previous[-1] if previous else 3]  # 3: rest level
    gaps = [ops[unit[k + 1]]["at"] - ops[unit[k]]["at"] for k in range(len(unit) - 1)]
    control, variant = _fresh(recording), _fresh(recording)
    control["ops"] = copy.deepcopy(before)
    at = end + GAP
    mirror = []
    for k, level in enumerate(back):
        mirror.append(
            {
                "at": at,
                "device": device,
                "op": "ab",
                "level": level,
                "group": "rotate#mirror",
            }
        )
        at += gaps[k] if k < len(gaps) else 0
    variant["ops"] = [
        *copy.deepcopy(before),
        *(copy.deepcopy(ops[i]) for i in unit),
        *mirror,
    ]
    return Variant("mirror", variant, control=control, tolerance="grain")


def spread(recording: dict[str, Any], gap: int = SPREAD) -> dict[str, Any]:
    """Every unit at least ``gap`` ticks after the previous one ended."""
    out = _fresh(recording)
    ops = out["ops"]
    groups = sorted(units(ops), key=lambda u: ops[u[0]]["at"])
    cursor = None
    for unit in groups:
        first = ops[unit[0]]["at"]
        target = first if cursor is None else max(first, cursor + gap)
        for i in unit:
            ops[i]["at"] += target - first
        cursor = max(ops[i]["at"] for i in unit)
    out["ops"] = sorted(ops, key=lambda op: op["at"])
    return out


def _tick(recording: dict[str, Any]) -> Variant:
    if recording["assumptions"].get("faults") or any(
        op["op"] == "transport" for op in recording["ops"]
    ):
        return Variant("tick", None, reason="faults or transport ops are tied to ticks")
    if any(t.get("travel_seconds") for t in recording.get("targets", [])):
        return Variant("tick", None, reason="a cover travels longer than the spread")
    wide = spread(recording)
    # grain: a delayed echo lands at another point of a 3 s resync window, and the
    # device grid (mireds, rgb bytes) can then round the next step differently
    return Variant(
        "tick",
        wide,
        control=wide,
        variant_tick=TICKS[1],
        control_tick=TICKS[0],
        tolerance="grain",
    )


def variants(recording: dict[str, Any]) -> list[Variant]:
    """The transformed recordings of every relation (or why one does not apply)."""
    renamed_recording, names = renamed(recording)
    return [
        Variant("rename", renamed_recording, names=names),
        Variant("shift", shifted(recording)),
        _split(recording),
        _mirror(recording),
        _tick(recording),
    ]


# -- running and comparing -------------------------------------------------------


def _snapshot(target: Any) -> dict[str, Any]:
    out = dict(target.requested())
    for key in ("power", "muted", "playing", "hvac_mode"):
        if hasattr(target, key):
            out[key] = getattr(target, key)
    return out


def end_state(recording: dict[str, Any], tick: str | None = None) -> dict[str, Any]:
    """Run a recording out and return where every target ended, with the facts a
    relation's preconditions need."""
    captured: dict[str, Any] = {}

    def capture(session: Any) -> dict[str, Any]:
        world = world_of(session)
        at_limit = []
        for _seq, intent in world.intents:
            call = intent_mode(intent)
            if call is None or not isinstance(call[1], int | float):
                continue
            for e in (
                [intent["entity_id"]]
                if isinstance(intent["entity_id"], str)
                else intent["entity_id"]
            ):
                low, high = request_bounds(world, e, call[0])
                if abs(call[1] - low) < EPS or abs(call[1] - high) < EPS:
                    at_limit.append(e)
        for e, target in world.final.items():  # ended at a limit: a turn may stop there
            for binding in world.movers(e):
                value = device_value(binding.mode, _snapshot(target))  # type: ignore[arg-type]
                low, high = request_bounds(world, e, binding.mode)  # type: ignore[arg-type]
                if value is None or value <= low + EPS or value >= high - EPS:
                    at_limit.append(e)
        captured.update(
            targets={e: _snapshot(t) for e, t in world.final.items()},
            intents=len(world.intents),
            firmware=_notches_by_channel(session)["detail"]["firmware"],
            at_limit=sorted(set(at_limit)),
        )
        return {"held": True, "detail": {}}

    assumptions = None
    if tick:
        assumptions = Assumptions.from_dict(
            {**recording["assumptions"], "seconds_per_tick": tick}
        )
    run(
        _fresh(recording),
        assumptions=assumptions,
        invariants=(),
        checks={"end": capture},
    )
    return captured


def _net(firmware: dict[str, int]) -> dict[str, int]:
    nets: dict[str, int] = {}
    for key, value in firmware.items():
        node, channel, direction = key.split(":")
        nets[f"{node}:{channel}"] = nets.get(f"{node}:{channel}", 0) + (
            value if direction == "up" else -value
        )
    return {k: v for k, v in nets.items() if v}


def _tolerances(recording: dict[str, Any]) -> dict[str, float]:
    """Per entity: 2 x the grain of every mode that moves it (one extra batch:
    one more rounding of a request, one more resync from the device grid)."""
    world = _static_world(recording)
    out: dict[str, float] = {}
    for b in world.bindings:
        for e in b.targets if b.mode else []:
            out[e] = max(out.get(e, 0.0), 2 * grain(world, e, b.mode))  # type: ignore[arg-type]
    return out


def _differences(
    a: dict[str, dict[str, Any]],
    b: dict[str, dict[str, Any]],
    tolerance: dict[str, float],
) -> list[dict[str, Any]]:
    diffs = []
    for entity, state in a.items():
        other = b.get(entity, {})
        tol = tolerance.get(entity, 0.0) + EPS
        for key in sorted(set(state) | set(other)):
            x, y = state.get(key), other.get(key)
            if _close(key, x, y, tol):
                continue
            diffs.append(
                {"entity": entity, "field": key, "a": x, "b": y, "tolerance": tol}
            )
    return diffs


def _close(key: str, x: Any, y: Any, tol: float) -> bool:
    if isinstance(x, list | tuple) and isinstance(y, list | tuple) and len(x) == len(y):
        if key == "hs_color" and x:
            hue = abs((x[0] - y[0] + 180) % 360 - 180) <= tol
            return hue and all(
                _close("", p, q, tol) for p, q in zip(x[1:], y[1:], strict=True)
            )
        return all(_close("", p, q, tol) for p, q in zip(x, y, strict=True))
    numbers = (int, float)
    if isinstance(x, numbers) and isinstance(y, numbers) and not isinstance(x, bool):
        return math.isclose(x, y, abs_tol=tol)
    return x == y


def judge(
    recording: dict[str, Any], variant: Variant, original: dict[str, Any]
) -> dict[str, Any]:
    """Run one relation and say ``held``, ``violated`` or ``not_applicable``."""
    if variant.variant is None:
        return {"status": "not_applicable", "detail": {"reason": variant.reason}}
    try:
        control = (
            original
            if variant.control is None
            else end_state(variant.control, variant.control_tick)
        )
        result = end_state(variant.variant, variant.variant_tick)
    except (InvalidRecording, FirmwareProfileError, BudgetExceeded) as err:
        # counted apart from a pass: the variant could not be run at all
        return {"status": "not_run", "detail": {"reason": repr(err)}}
    if variant.names:  # rename: compare under the new names
        control = {
            **control,
            "targets": {variant.names[e]: s for e, s in control["targets"].items()},
        }
    if variant.name in ("split", "mirror"):
        if _net(result["firmware"]) != _net(control["firmware"]):
            return {
                "status": "not_applicable",
                "detail": {
                    "reason": "the firmware completed other notches (cap, batching)"
                },
            }
        if variant.name == "mirror" and (result["at_limit"] or control["at_limit"]):
            return {
                "status": "not_applicable",
                "detail": {
                    "reason": "a value call or a target is at a limit (clamp)",
                    "at": sorted(set(result["at_limit"]) | set(control["at_limit"])),
                },
            }
    tolerance = _tolerances(recording) if variant.tolerance == "grain" else {}
    if variant.names:
        tolerance = {variant.names[e]: v for e, v in tolerance.items()}
    diffs = _differences(control["targets"], result["targets"], tolerance)
    if variant.name in ("rename", "shift") and control["intents"] != result["intents"]:
        diffs.append(
            {"field": "accepted calls", "a": control["intents"], "b": result["intents"]}
        )
    return {"status": "violated" if diffs else "held", "detail": {"differences": diffs}}


def check(recording: dict[str, Any]) -> dict[str, Any]:
    """Every relation on one recording."""
    original = end_state(recording)
    return {
        "schema": SCHEMA,
        "hardware_claim": "none",
        "relations": {
            v.name: judge(recording, v, original) for v in variants(recording)
        },
    }
