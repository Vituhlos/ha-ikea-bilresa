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
from typing import Any

SCHEMA = "bilresa-lab-run/1"

# The delay of one firmware tick in seconds is UNKNOWN. 1/1024 s is a common RTOS
# tick rate and fits both hardware observations we have (700 ticks: 716-722 ms for a
# long press; 500 ticks: 0.488 s at the 25th percentile of the first received event),
# but it is an assumption, and every finding is checked against others.
DEFAULT_SECONDS_PER_TICK = "1/1024"
TICK_SWEEP = ("1/1024", "1/1000", "1/950")
TIE_ORDERS = ("input-first", "timer-first")

DEVICE_OPS = {"ab", "button"}
WORLD_OPS = {"transport"}
TRANSPORT_KINDS = {"connected", "disconnected", "nodes", "shutdown"}
FAULT_KINDS = {"duplicate", "drop", "delay", "outage"}
MODELS = {"E2489", "E2490"}
E2489_LINES = {"ep1", "ep2"}
E2490_LINES = {"center", "group"}


class InvalidRecording(ValueError):
    """The recording is malformed; nothing was run."""


@dataclass(slots=True)
class Assumptions:
    """What a run takes for granted. Part of the recording and of every report."""

    seconds_per_tick: str = DEFAULT_SECONDS_PER_TICK
    tick_basis: str = "assumed"  # "assumed" | "measured"
    tie_order: str = "input-first"
    latency_ticks: int = 0
    faults: list[dict[str, Any]] = field(default_factory=list)

    def tau(self) -> Fraction:
        return parse_fraction(self.seconds_per_tick)

    def validate(self) -> None:
        if self.tau() <= 0:
            raise InvalidRecording("seconds_per_tick must be positive")
        if self.tick_basis not in {"assumed", "measured"}:
            raise InvalidRecording(f"unknown tick_basis {self.tick_basis!r}")
        if self.tie_order not in TIE_ORDERS:
            raise InvalidRecording(f"unknown tie_order {self.tie_order!r}")
        if type(self.latency_ticks) is not int or self.latency_ticks < 0:
            raise InvalidRecording("latency_ticks is a non-negative integer")
        for fault in self.faults:
            if fault.get("kind") not in FAULT_KINDS:
                raise InvalidRecording(f"unknown fault {fault!r}")
            if fault["kind"] == "outage":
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


def validate(recording: dict[str, Any]) -> dict[str, Any]:
    """Check a recording; return it unchanged. Raises ``InvalidRecording``."""
    if not isinstance(recording, dict) or recording.get("schema") != SCHEMA:
        raise InvalidRecording(f"not a {SCHEMA} recording")
    for key in ("id", "seed", "assumptions", "devices", "ops"):
        if key not in recording:
            raise InvalidRecording(f"missing {key!r}")
    Assumptions.from_dict(recording["assumptions"])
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
        names.add(name)
        nodes.add(node)
    previous = 0
    for op in recording["ops"]:
        at = op.get("at")
        if type(at) is not int or at < 0:
            raise InvalidRecording(f"an op needs an integer tick 'at' >= 0: {op!r}")
        if at < previous:
            raise InvalidRecording(f"ops must be in time order: {op!r}")
        previous = at
        kind = op.get("op")
        if kind in DEVICE_OPS:
            _check_device_op(op, recording["devices"], names)
        elif kind in WORLD_OPS:
            if op.get("kind") not in TRANSPORT_KINDS:
                raise InvalidRecording(f"unknown transport kind: {op!r}")
        else:
            raise InvalidRecording(f"unknown op: {op!r}")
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
