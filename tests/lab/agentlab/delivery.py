"""From a firmware request to a delivered Matter event, with modelled faults.

Everything past the firmware request is a MODEL: how long a tick is, how much
latency the transport adds, whether an event is dropped, repeated or late. None of
it is measured on a device. The faults are deterministic rules named in the
recording; ``nth`` counts the events a rule matches, from 1.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from tests.lab.firmware.contracts import FirmwareEventIntent

from .devices import SNAKE, VirtualDevice
from .recording import Assumptions


@dataclass(slots=True)
class Planned:
    """One delivery of one message at a tick, with what happened to it."""

    tick: int
    message: dict[str, Any]
    device: str
    notes: list[str]


class Delivery:
    """Turns firmware requests into timed deliveries under the run's assumptions.

    An ``outage`` fault loses every delivery whose tick lies in ``from``..``to``: the
    link was down, so nothing was queued for later. It is global: a selector
    (``device``, ``event``, ``endpoint``) on an outage is refused by validation."""

    def __init__(self, assumptions: Assumptions) -> None:
        self._latency = assumptions.latency_ticks
        self._faults = assumptions.faults
        self._matched = [0] * len(self._faults)

    def plan(self, device: VirtualDevice, intent: FirmwareEventIntent) -> list[Planned]:
        message = device.message(intent)
        plans = [Planned(intent.fw_tick + self._latency, message, device.name, [])]
        for index, fault in enumerate(self._faults):
            if fault["kind"] == "outage" or not _matches(fault, device, intent):
                continue
            self._matched[index] += 1
            if self._matched[index] != fault.get("nth", 1):
                continue
            plans = _apply(fault, plans)
        # last: a delayed event can still fall into the outage
        for fault in self._faults:
            if fault["kind"] == "outage":
                plans = [p for p in plans if not fault["from"] <= p.tick <= fault["to"]]
        return plans


def _matches(
    fault: dict[str, Any], device: VirtualDevice, intent: FirmwareEventIntent
) -> bool:
    if "device" in fault and fault["device"] != device.name:
        return False
    if "event" in fault and fault["event"] != SNAKE[intent.event_name]:
        return False
    return not ("endpoint" in fault and fault["endpoint"] != intent.endpoint)


def _apply(fault: dict[str, Any], plans: list[Planned]) -> list[Planned]:
    kind, ticks = fault["kind"], fault.get("ticks", 0)
    if kind == "drop":
        return []
    if kind == "malformed":  # a lab model: no device is known to send this
        for plan in plans:
            data = plan.message["data"]
            key = (
                "currentNumberOfPressesCounted"
                if "newPosition" in data
                else "totalNumberOfPressesCounted"
            )
            data.pop(key, None)
            if fault["count"] is not None:
                data[key] = fault["count"]
            plan.notes.append(f"malformed count {fault['count']}")
        return plans
    if kind == "delay":
        for plan in plans:
            plan.tick += ticks
            plan.notes.append(f"delayed {ticks}")
        return plans
    # duplicate: the same message, with the same event number, delivered again
    again = [
        Planned(
            p.tick + ticks, copy.deepcopy(p.message), p.device, [*p.notes, "duplicate"]
        )
        for p in plans
    ]
    return [*plans, *again]
