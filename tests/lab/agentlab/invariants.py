"""Invariants a run can be checked against.

An invariant states something that must hold between what the firmware model
requested and what the production integration did, whatever the delivery. Each
returns ``{"held": bool, "detail": ...}``. A few read the production objects
directly (``white_box``); the report says which.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from tests.lab.firmware.e2490 import E2490Profile

if TYPE_CHECKING:
    from .session import LabSession

ROLE_NAME = {0: "up", 1: "down"}  # (endpoint - 1) % 3 of a scroll endpoint


@dataclass(frozen=True, slots=True)
class Invariant:
    name: str
    description: str
    check: Callable[[LabSession], dict[str, Any]]
    white_box: bool = False


def firmware_completed(session: LabSession) -> dict[str, dict[str, int]]:
    """Per E2490: the notches the firmware itself completed, by direction."""
    totals: dict[str, dict[str, int]] = {}
    for device in session.devices.values():
        if not isinstance(device.profile, E2490Profile):
            continue
        sums = {"up": 0, "down": 0}
        for intent in device.profile.intents:
            role = (intent.endpoint - 1) % 3
            if intent.event_name == "MultiPressComplete" and role in ROLE_NAME:
                sums[ROLE_NAME[role]] += intent.count or 0
        totals[device.name] = sums
    return totals


def production_notches(session: LabSession) -> dict[str, dict[str, int]]:
    """Per E2490: the notches the production engine turned into rotate actions."""
    totals: dict[str, dict[str, int]] = {}
    for device in session.devices.values():
        if not isinstance(device.profile, E2490Profile):
            continue
        sums = {"up": 0, "down": 0}
        for action in session.lab.actions():
            if action["node_id"] == device.node_id and action["type"] == "rotate":
                sums[action["direction"]] += action["notches"]
        totals[device.name] = sums
    return totals


def _notch_conservation(session: LabSession) -> dict[str, Any]:
    firmware, production = firmware_completed(session), production_notches(session)
    return {
        "held": firmware == production,
        "detail": {"firmware": firmware, "production": production},
    }


def _no_stale_engine_state(session: LabSession) -> dict[str, Any]:
    engine = session.lab.coordinator._engine
    stale = {
        "previewed_notches": {
            f"{n}:{e}": v for (n, e), v in engine._previewed_notches.items()
        },
        "counts": {f"{n}:{e}": v for (n, e), v in engine._counts.items()},
    }
    return {"held": not any(stale.values()), "detail": stale}


def _no_leak(session: LabSession) -> dict[str, Any]:
    kinds = session.lab.safety.kinds()
    return {"held": not kinds, "detail": {"blocked": kinds}}


def _all_idle(session: LabSession) -> dict[str, Any]:
    busy = [name for name, device in session.devices.items() if not device.idle]
    return {"held": not busy, "detail": {"busy_devices": busy}}


INVARIANTS: dict[str, Invariant] = {
    inv.name: inv
    for inv in (
        Invariant(
            "notch_conservation",
            "the notches the integration turns into rotate actions equal the notches "
            "the firmware completed, per direction",
            _notch_conservation,
        ),
        Invariant(
            "no_stale_engine_state",
            "after the run the gesture engine keeps no preview credit or count",
            _no_stale_engine_state,
            white_box=True,
        ),
        Invariant(
            "no_leak",
            "nothing was blocked: no real service, script, registry or network access",
            _no_leak,
        ),
        Invariant("all_idle", "every virtual device ended idle", _all_idle),
    )
}
DEFAULT_INVARIANTS = (
    "notch_conservation",
    "no_stale_engine_state",
    "no_leak",
    "all_idle",
)
