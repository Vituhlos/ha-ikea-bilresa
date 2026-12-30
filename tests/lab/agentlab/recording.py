"""The recording: one declarative, replayable description of a lab run.

Times are absolute and in firmware ticks. A recording holds the setup (devices,
targets, production binding configs), the assumptions the run was made under, and
every operation with the tick at which it happens. Macro helpers of the session
(``rotate``, ``click``) are expanded into these primitive operations when they are
called, so removing one operation never shifts the others in time.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from fractions import Fraction
import hashlib
import json
import re
from typing import Any

SCHEMA = "bilresa-lab-run/1"
# v2 adds what v1 cannot say: cover and fan targets, the newer target options,
# the ``external_change`` and ``attribute`` ops. A recording is written as v1
# whenever it uses none of them, so every v1 recording stays byte for byte what
# it was; both are read.
SCHEMA_V2 = "bilresa-lab-run/2"
SCHEMAS = (SCHEMA, SCHEMA_V2)

# One firmware tick is 1 ms by static analysis: both shipped images program SysTick
# with a reload of 31,999, and the vendor SDK runs the core at 32 MHz with a 1000 Hz
# tick. No device clock was measured, and the two hardware observations we have do not
# settle it: 700 ticks from InitialPress to LongPress were seen as 716-722 ms (closer
# to 1 ms than to 1/1024 s, but longer than both), 500 ticks as 0.488 s at the 25th
# percentile of the first received event (which is 1/1024 s). So every finding is
# checked against other lengths too. 1/1024 s was the default until 2026-12-29.
DEFAULT_SECONDS_PER_TICK = "1/1000"
TICK_SWEEP = ("1/1000", "1/1024", "1/950")
TIE_ORDERS = ("input-first", "timer-first")

DEVICE_OPS = {"ab", "button"}
WORLD_OPS = {"transport"}
V2_OPS = {"external_change", "attribute", "availability"}
STALE_ECHOES = ("drop", "deliver")
TRANSPORT_KINDS = {"connected", "disconnected", "nodes", "shutdown"}
# "malformed" is a lab MODEL of a corrupt or out-of-spec event (a count of 0, a
# negative or oversized count, a missing count); no device is known to send one.
FAULT_KINDS = {"duplicate", "drop", "delay", "outage", "malformed"}
MODELS = {"E2489", "E2490"}
# A run is simulated tick by tick inside the firmware model, so a recording cannot
# ask for an unbounded time: ten minutes at 1/1000 s per tick.
MAX_TICK = 600_000
TARGET_KINDS = {"light", "number", "climate", "media_player", "group_light"}
# The target options a v1 recording could hold; anything else needs v2.
V1_TARGET_FIELDS = {
    "light": {"on", "brightness", "echo_delay"},
    "number": {"minimum", "maximum", "step", "value", "echo_delay"},
    "climate": {
        "min_temp",
        "max_temp",
        "temperature",
        "target_temp_step",
        "echo_delay",
    },
    "media_player": {"volume", "echo_delay"},
    "group_light": {
        "brightness",
        "stale_after",
        "bright_after",
        "bright_jump",
        "echo_delay",
    },
}
TARGET_KINDS_V2 = TARGET_KINDS | {"cover", "fan", "temporal_light"}
ATTRIBUTE_PATH = re.compile(r"^\d{1,3}/\d{1,5}/\d{1,5}$")
EVENT_NAMES = {
    "initial_press",
    "long_press",
    "short_release",
    "long_release",
    "multi_press_ongoing",
    "multi_press_complete",
}
FAULT_KEYS = {
    "kind",
    "device",
    "event",
    "endpoint",
    "nth",
    "ticks",
    "from",
    "to",
    "count",
}
COUNTED_EVENTS = {"multi_press_ongoing", "multi_press_complete"}
E2489_LINES = {"ep1", "ep2"}
E2490_LINES = {"center", "group"}


class InvalidRecording(ValueError):
    """The recording is malformed; nothing was run."""


@dataclass(slots=True)
class Assumptions:
    """What a run takes for granted. Part of the recording and of every report."""

    seconds_per_tick: str = DEFAULT_SECONDS_PER_TICK
    tick_basis: str = "assumed"  # only "assumed": nothing is calibrated
    tie_order: str = "input-first"
    latency_ticks: int = 0
    faults: list[dict[str, Any]] = field(default_factory=list)

    def tau(self) -> Fraction:
        return parse_fraction(self.seconds_per_tick)

    def validate(self) -> None:
        if self.tau() <= 0:
            raise InvalidRecording("seconds_per_tick must be positive")
        if self.tick_basis != "assumed":
            # no calibration against a device exists, so nothing may claim one
            raise InvalidRecording("tick_basis can only be 'assumed' for now")
        if self.tie_order not in TIE_ORDERS:
            raise InvalidRecording(f"unknown tie_order {self.tie_order!r}")
        if type(self.latency_ticks) is not int or self.latency_ticks < 0:
            raise InvalidRecording("latency_ticks is a non-negative integer")
        if not isinstance(self.faults, list):
            raise InvalidRecording("faults is a list")
        for fault in self.faults:
            if not isinstance(fault, dict) or fault.get("kind") not in FAULT_KINDS:
                raise InvalidRecording(f"unknown fault {fault!r}")
            extra = set(fault) - FAULT_KEYS
            if extra:
                raise InvalidRecording(f"unknown keys {sorted(extra)} in {fault!r}")
            if "event" in fault and fault["event"] not in EVENT_NAMES:
                raise InvalidRecording(f"unknown event in {fault!r}")
            if "endpoint" in fault and type(fault["endpoint"]) is not int:
                raise InvalidRecording(f"endpoint is an integer in {fault!r}")
            if fault["kind"] == "outage":
                if set(fault) - {"kind", "from", "to"}:
                    # an outage loses every delivery in its span: nothing selects
                    raise InvalidRecording(
                        f"an outage takes only from and to, no selector: {fault!r}"
                    )
                begin, end = fault.get("from"), fault.get("to")
                if (
                    type(begin) is not int
                    or type(end) is not int
                    or not 0 <= begin <= end
                ):
                    raise InvalidRecording(
                        f"an outage needs integer from <= to: {fault!r}"
                    )
                continue
            if fault["kind"] == "malformed" and (
                fault.get("event") not in COUNTED_EVENTS
                or "count" not in fault
                or not (fault["count"] is None or type(fault["count"]) is int)
            ):
                raise InvalidRecording(
                    "a malformed fault rewrites the count (an integer, or null to "
                    f"leave it out) of a multi_press_* event: {fault!r}"
                )
            if "count" in fault and fault["kind"] != "malformed":
                raise InvalidRecording(f"only a malformed fault has a count: {fault!r}")
            nth = fault.get("nth", 1)
            if type(nth) is not int or nth < 1:
                raise InvalidRecording(
                    f"a fault's nth is a positive integer: {fault!r}"
                )
            ticks = fault.get("ticks", 0)
            if type(ticks) is not int or ticks < 0:
                raise InvalidRecording(f"a fault's ticks is non-negative: {fault!r}")

    def as_dict(self) -> dict[str, Any]:
        return {
            "seconds_per_tick": self.seconds_per_tick,
            "tick_basis": self.tick_basis,
            "tie_order": self.tie_order,
            "latency_ticks": self.latency_ticks,
            "faults": copy.deepcopy(self.faults),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Assumptions:
        known = {
            "seconds_per_tick",
            "tick_basis",
            "tie_order",
            "latency_ticks",
            "faults",
        }
        extra = set(data) - known
        if extra:
            raise InvalidRecording(f"unknown assumptions {sorted(extra)}")
        built = cls(**copy.deepcopy(data))
        built.validate()
        return built


def parse_fraction(text: str) -> Fraction:
    try:
        return Fraction(text)
    except (ValueError, ZeroDivisionError, TypeError) as err:
        raise InvalidRecording(f"not a number: {text!r}") from err


def canonical(data: Any) -> str:
    """Stable JSON: sorted keys, no spaces."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)


def sha256_of(data: Any) -> str:
    return hashlib.sha256(canonical(data).encode()).hexdigest()


def needs_v2(recording: dict[str, Any]) -> bool:
    """Whether the recording uses anything only ``bilresa-lab-run/2`` can hold."""
    faults = recording.get("assumptions", {}).get("faults", [])
    if any(f.get("kind") == "malformed" for f in faults if isinstance(f, dict)):
        return True
    for target in recording.get("targets", []):
        allowed = V1_TARGET_FIELDS.get(target.get("type"))
        if allowed is None or set(target) - {"type", "entity_id"} - allowed:
            return True
    return any(op.get("op") in V2_OPS for op in recording.get("ops", []))


def schema_for(recording: dict[str, Any]) -> str:
    return SCHEMA_V2 if needs_v2(recording) else SCHEMA


def validate(recording: dict[str, Any]) -> dict[str, Any]:
    """Check a recording; return it unchanged. Raises ``InvalidRecording``."""
    if not isinstance(recording, dict) or recording.get("schema") not in SCHEMAS:
        raise InvalidRecording(f"not a {' or '.join(SCHEMAS)} recording")
    for key in ("id", "seed", "assumptions", "devices", "ops"):
        if key not in recording:
            raise InvalidRecording(f"missing {key!r}")
    if type(recording["seed"]) is not int or not isinstance(recording["id"], str):
        raise InvalidRecording("id is a string and seed an integer")
    for key in ("devices", "ops", "targets", "bindings"):
        items = recording.get(key, [])
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            raise InvalidRecording(f"{key} is a list of objects")
    if not isinstance(recording["assumptions"], dict):
        raise InvalidRecording("assumptions is an object")
    if recording["schema"] == SCHEMA and needs_v2(recording):
        raise InvalidRecording(f"this recording needs {SCHEMA_V2}")
    assumptions = Assumptions.from_dict(recording["assumptions"])
    entities: set[str] = set()
    for target in recording.get("targets", []):
        if target.get("type") not in TARGET_KINDS_V2 or not isinstance(
            target.get("entity_id"), str
        ):
            raise InvalidRecording(
                f"a target needs a known type and an entity_id: {target!r}"
            )
        if target["entity_id"] in entities:
            raise InvalidRecording(f"duplicate target {target['entity_id']!r}")
        entities.add(target["entity_id"])
    names: set[str] = set()
    nodes: set[int] = set()
    for device in recording["devices"]:
        if device.get("model") not in MODELS:
            raise InvalidRecording(f"unknown model in {device!r}")
        name, node = device.get("name"), device.get("node_id")
        if not isinstance(name, str) or type(node) is not int:
            raise InvalidRecording(f"a device needs a name and a node_id: {device!r}")
        if name in names or node in nodes:
            raise InvalidRecording(f"duplicate device name or node_id: {device!r}")
        groups = device.get("active_groups", [True, True, True])
        if (
            not isinstance(groups, list)
            or len(groups) != 3
            or not all(type(g) is bool for g in groups)
        ):
            raise InvalidRecording(f"active_groups is three booleans: {device!r}")
        names.add(name)
        nodes.add(node)
    for fault in assumptions.faults:
        if "device" in fault and fault["device"] not in names:
            raise InvalidRecording(f"a fault names an unknown device: {fault!r}")
    end = recording.get("end_tick")
    if end is not None and (type(end) is not int or not 0 <= end <= MAX_TICK):
        raise InvalidRecording(f"end_tick is an integer in 0..{MAX_TICK}")
    previous = 0
    for op in recording["ops"]:
        at = op.get("at")
        if type(at) is not int or not 0 <= at <= MAX_TICK:
            raise InvalidRecording(
                f"an op needs an integer tick 'at' in 0..{MAX_TICK}: {op!r}"
            )
        if at < previous:
            raise InvalidRecording(f"ops must be in time order: {op!r}")
        previous = at
        kind = op.get("op")
        if kind in DEVICE_OPS:
            _check_device_op(op, recording["devices"], names)
        elif kind in WORLD_OPS:
            if op.get("kind") not in TRANSPORT_KINDS:
                raise InvalidRecording(f"unknown transport kind: {op!r}")
        elif kind == "external_change":
            if (
                op.get("target") not in entities
                or not isinstance(op.get("state"), dict)
                or not op["state"]
                or op.get("stale_echoes", "drop") not in STALE_ECHOES
                or set(op) - {"at", "op", "target", "state", "stale_echoes"}
            ):
                raise InvalidRecording(
                    "external_change needs a known target, a non-empty state "
                    f"and stale_echoes drop/deliver: {op!r}"
                )
        elif kind == "availability":
            if (
                op.get("target") not in entities
                or type(op.get("available")) is not bool
                or set(op) - {"at", "op", "target", "available"}
            ):
                raise InvalidRecording(
                    "availability needs a known target and available true/false: "
                    f"{op!r}"
                )
        elif kind == "attribute":
            value = op.get("value")
            if (
                op.get("device") not in names
                or not isinstance(op.get("path"), str)
                or not ATTRIBUTE_PATH.match(op["path"])
                or not (value is None or type(value) in (int, bool))
                or set(op) - {"at", "op", "device", "path", "value"}
            ):
                raise InvalidRecording(
                    "attribute needs a known device, a path endpoint/cluster/"
                    f"attribute and an integer, boolean or null value: {op!r}"
                )
        else:
            raise InvalidRecording(f"unknown op: {op!r}")
    if end is not None and previous > end:
        raise InvalidRecording("end_tick is before the last op")
    return recording


def _check_device_op(op: dict[str, Any], devices: list[dict], names: set[str]) -> None:
    if op.get("device") not in names:
        raise InvalidRecording(f"op for an unknown device: {op!r}")
    model = next(d["model"] for d in devices if d["name"] == op["device"])
    if op["op"] == "ab":
        if (
            model != "E2490"
            or type(op.get("level")) is not int
            or not 0 <= op["level"] <= 3
        ):
            raise InvalidRecording(f"ab needs an E2490 and a level 0..3: {op!r}")
    else:
        lines = E2489_LINES if model == "E2489" else E2490_LINES
        if op.get("line") not in lines or type(op.get("pressed")) is not bool:
            raise InvalidRecording(
                f"button needs a line of the model and pressed: {op!r}"
            )
