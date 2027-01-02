"""Invariants a run can be checked against.

An invariant states something that must hold between what the firmware model
requested and what the production integration did, whatever the delivery. Each
returns ``{"held": bool, "detail": ...}``. A few read the production objects
directly (``white_box``); the report says which.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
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
        # Every button gesture ends in a release or a completion that clears its
        # start; the engine has no timeout, so a leftover start is stale for good.
        # (A binding's fast-press flag is not judged: it expires after 2 s by
        # design, and every run ends with a longer quiet tail.)
        "press_started": sorted(f"{n}:{e}" for n, e in engine._press_started),
    }
    return {"held": not any(stale.values()), "detail": stale}


def _no_leak(session: LabSession) -> dict[str, Any]:
    kinds = session.lab.safety.kinds()
    return {"held": not kinds, "detail": {"blocked": kinds}}


def _all_idle(session: LabSession) -> dict[str, Any]:
    busy = [name for name, device in session.devices.items() if not device.idle]
    return {"held": not busy, "detail": {"busy_devices": busy}}


def _firmware_presses(session: LabSession) -> dict[str, list[int]]:
    """Per (node, endpoint): the counts of every MultiPressComplete(n >= 1) of a button
    (E2489 buttons, E2490 centre) the firmware requested."""
    out: dict[str, list[int]] = {}
    for device in session.devices.values():
        for intent in device.profile.intents:
            scroll = (
                isinstance(device.profile, E2490Profile)
                and (intent.endpoint - 1) % 3 != 2
            )
            if scroll or intent.event_name != "MultiPressComplete" or not intent.count:
                continue
            out.setdefault(f"{device.node_id}:{intent.endpoint}", []).append(
                intent.count
            )
    return {k: sorted(v) for k, v in out.items()}


def _decoded(
    session: LabSession, kind: str, field: str | None = None
) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for row in session.timeline:
        data = row["data"]
        if row["layer"] == "decoded" and data["type"] == kind and data["endpoint_id"]:
            out.setdefault(f"{data['node_id']}:{data['endpoint_id']}", []).append(
                data[field] if field else 1
            )
    return {k: sorted(v) for k, v in out.items()}


def _completion_conservation(session: LabSession) -> dict[str, Any]:
    firmware, production = (
        _firmware_presses(session),
        _decoded(session, "press", "presses"),
    )
    return {
        "held": firmware == production,
        "detail": {"firmware": firmware, "production": production},
    }


def _hold_pairing(session: LabSession) -> dict[str, Any]:
    holds = {}
    for device in session.devices.values():
        for intent in device.profile.intents:
            scroll = (
                isinstance(device.profile, E2490Profile)
                and (intent.endpoint - 1) % 3 != 2
            )
            if not scroll and intent.event_name in ("LongPress", "LongRelease"):
                key = f"{device.node_id}:{intent.endpoint}"
                holds.setdefault(key, {"LongPress": 0, "LongRelease": 0})[
                    intent.event_name
                ] += 1
    production = {
        "holds": {k: len(v) for k, v in _decoded(session, "hold").items()},
        "releases": {k: len(v) for k, v in _decoded(session, "release").items()},
    }
    want = {
        "holds": {k: v["LongPress"] for k, v in holds.items() if v["LongPress"]},
        "releases": {k: v["LongRelease"] for k, v in holds.items() if v["LongRelease"]},
    }
    return {
        "held": want == production,
        "detail": {"firmware": want, "production": production},
    }


def _no_rejected_intent(session: LabSession) -> dict[str, Any]:
    rejected = [
        i["status"] for i in session.lab.spy.intents if i["status"] != "accepted"
    ]
    return {"held": not rejected, "detail": {"rejected": rejected}}


def notches_first_told(
    reports: Iterable[tuple[str, int, int | None]],
) -> list[tuple[int, int]]:
    """``(endpoint, notches)`` per batch, from one wheel's ``(event, endpoint, count)``
    scroll reports. The firmware counts a batch per direction, so a notch belongs to
    the endpoint of the report that first told of it: a group change can move the rest
    of the batch to another endpoint."""
    out: list[tuple[int, int]] = []
    batches: dict[int, dict[int, int]] = {}  # direction -> endpoint -> notches
    for event, endpoint, count in reports:
        role = (endpoint - 1) % 3
        if role not in ROLE_NAME:
            continue
        batch = batches.setdefault(role, {})
        told = sum(batch.values())
        if event == "InitialPress":
            now = told + 1
        elif event in ("MultiPressOngoing", "MultiPressComplete"):
            now = max(told, count or 0)
        else:
            continue
        if now > told:
            batch[endpoint] = batch.get(endpoint, 0) + now - told
        if event == "MultiPressComplete":
            out.extend(batches.pop(role).items())
    return out


def _notches_by_channel(session: LabSession) -> dict[str, Any]:
    """Firmware notches per (node, channel, direction), by the report that first told
    of them, against what the production engine attributed to each channel."""
    want: dict[str, int] = {}
    for device in session.devices.values():
        if not isinstance(device.profile, E2490Profile):
            continue
        reports = ((i.event_name, i.endpoint, i.count) for i in device.profile.intents)
        for endpoint, notches in notches_first_told(reports):
            role, channel = (endpoint - 1) % 3, (endpoint - 1) // 3 + 1
            key = f"{device.node_id}:{channel}:{ROLE_NAME[role]}"
            want[key] = want.get(key, 0) + notches
    got: dict[str, int] = {}
    for action in session.lab.actions():
        if action["type"] == "rotate":
            key = f"{action['node_id']}:{action['channel']}:{action['direction']}"
            got[key] = got.get(key, 0) + action["notches"]
    return {"held": want == got, "detail": {"firmware": want, "production": got}}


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
            "after the run the gesture engine keeps no preview credit, count or "
            "press start",
            _no_stale_engine_state,
            white_box=True,
        ),
        Invariant(
            "no_leak",
            "nothing was blocked: no real service, script, registry or network access",
            _no_leak,
        ),
        Invariant("all_idle", "every virtual device ended idle", _all_idle),
        Invariant(
            "notch_conservation_by_channel",
            "notches per channel and direction: what the firmware first reported on "
            "each endpoint triple equals what the integration attributed to that "
            "channel",
            _notches_by_channel,
        ),
        Invariant(
            "completion_conservation",
            "every completed click gesture of a button (E2489, E2490 centre) that "
            "the firmware requested reaches the integration once, with the same "
            "press count",
            _completion_conservation,
        ),
        Invariant(
            "hold_pairing",
            "long presses and long releases the firmware requested are decoded "
            "one for one",
            _hold_pairing,
        ),
        Invariant(
            "no_rejected_intent",
            "the integration made no service call that was refused (valid configs)",
            _no_rejected_intent,
        ),
    )
}

DEFAULT_INVARIANTS = (
    "notch_conservation",
    "no_stale_engine_state",
    "no_leak",
    "all_idle",
)
EXTENDED_INVARIANTS = (
    *DEFAULT_INVARIANTS,
    "notch_conservation_by_channel",
    "completion_conservation",
    "hold_pairing",
    "no_rejected_intent",
)
# The effect oracles (``oracles.py``) register themselves in INVARIANTS when
# imported; ``session`` imports them, so every report can name them.
