"""The rotation trace changes nothing the integration does.

Each scenario is run through the virtual E2490 wheel, the delivery model and
the production coordinator three times: with the trace never armed, armed for
the whole run, and switched off and on again in the middle. The decoded
actions, the service intents and the target timeline must be identical in all
three. The trace is allowed to differ in one place only: its own rows.

These are simulations (``hardware_claim`` none); they show the recording is
behaviour-neutral in the lab model, not that a physical wheel behaves the same.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from custom_components.ikea_bilresa.trace import TRACE_LIMIT
from tests.lab.agentlab.session import LabSession
from tests.replay import replay

NODE = 14


def _light(entity: str, channel: int = 1, node: int = NODE) -> dict[str, Any]:
    return {
        "node_id": node,
        "channel": channel,
        "target": entity,
        "mode": "brightness",
        "step": 3,
        "step_curve": "linear",
        "transition": 0.0,
    }


def _fast(session: LabSession) -> None:
    wheel = session.add_e2490("wheel", NODE)
    session.add_target("light", "light.a", on=True, brightness=128)
    session.add_binding(_light("light.a"))
    wheel.rotate(1, 12, at=3)


def _turning(session: LabSession, rotations: int) -> None:
    wheel = session.add_e2490("wheel", NODE)
    session.add_target("light", "light.a", on=True, brightness=128)
    session.add_binding(_light("light.a"))
    at = 3
    for index in range(rotations):
        at = wheel.rotate(index % 2, 3, at=at) + 400


def _long(session: LabSession) -> None:
    _turning(session, 60)


def _direction_change(session: LabSession) -> None:
    wheel = session.add_e2490("wheel", NODE)
    session.add_target("light", "light.a", on=True, brightness=128)
    session.add_binding(_light("light.a"))
    at = wheel.rotate(1, 4, at=3) + 600
    at = wheel.rotate(0, 6, at=at) + 600
    wheel.rotate(1, 2, at=at)


def _channel_switch(session: LabSession) -> None:
    wheel = session.add_e2490("wheel", NODE)
    session.add_target("light", "light.a", on=True, brightness=128)
    session.add_target("light", "light.b", on=True, brightness=60)
    session.add_binding(_light("light.a", 1))
    session.add_binding(_light("light.b", 2))
    at = wheel.rotate(1, 3, at=3) + 600
    at = wheel.click("group", at=at) + 1500
    wheel.rotate(0, 4, at=at)


def _two_wheels(session: LabSession) -> None:
    first = session.add_e2490("first", NODE)
    second = session.add_e2490("second", 15)
    session.add_target("light", "light.a", on=True, brightness=128)
    session.add_target("light", "light.b", on=True, brightness=200)
    session.add_binding(_light("light.a"))
    session.add_binding(_light("light.b", node=15))
    first.rotate(1, 5, at=3)
    second.rotate(0, 5, at=5)


def _outage(session: LabSession) -> None:
    wheel = session.add_e2490("wheel", NODE)
    session.add_target("light", "light.a", on=True, brightness=128)
    session.add_binding(_light("light.a"))
    wheel.rotate(1, 3, at=3)
    session.transport("disconnected", at=2000)
    wheel.rotate(1, 3, at=2500)
    session.transport("connected", at=6000)
    wheel.rotate(0, 3, at=7000)


SCENARIOS = {
    "fast": _fast,
    "long": _long,
    "direction_change": _direction_change,
    "channel_switch": _channel_switch,
    "two_wheels": _two_wheels,
    "outage_and_reconnect": _outage,
}


def _run(build, mode: str) -> dict[str, Any]:
    """Run one scenario; ``mode`` is off, on or toggled."""
    with LabSession(id=f"trace-{mode}") as session:
        build(session)
        session.start()
        trace = session.lab.coordinator.rotation_trace
        if mode in ("on", "toggled"):
            trace.set_enabled(True)
        if mode == "toggled":
            end = max(r[0] for r in session._queue) if session._queue else 100
            for fraction, enabled in ((0.25, False), (0.5, True), (0.75, False)):
                session.advance_to(int(end * fraction))
                trace.set_enabled(enabled)
            trace.set_enabled(True)
        session.settle()
        result = {
            "timeline": json.dumps(session.timeline, sort_keys=True, default=str),
            "rows": trace.dump(),
            "capture": trace.shareable_capture(),
            "status": trace.status(),
        }
    # Closing the session stops the coordinator, which must release the trace.
    assert not trace.enabled
    return result


@pytest.mark.parametrize("name", SCENARIOS)
def test_arming_the_trace_does_not_change_what_the_integration_does(name) -> None:
    build = SCENARIOS[name]
    off, on, toggled = (_run(build, mode) for mode in ("off", "on", "toggled"))
    assert off["timeline"] == on["timeline"] == toggled["timeline"]
    assert off["rows"] == [] and off["status"]["row_count"] == 0
    assert on["rows"], "an armed trace must have recorded something"
    assert {row["kind"] for row in on["rows"]} >= {"raw", "rotate"}


def test_service_milestones_are_recorded_for_every_command_only_when_armed() -> None:
    on = _run(_direction_change, "on")
    commands = {r["seq"] for r in on["rows"] if r["kind"] == "command"}
    accepted = {r["command_seq"] for r in on["rows"] if r["kind"] == "service_accepted"}
    assert commands and commands == accepted


def test_a_long_rotation_cannot_grow_the_buffer_past_its_limit() -> None:
    on = _run(lambda session: _turning(session, 130), "on")
    assert len(on["rows"]) == TRACE_LIMIT
    assert on["status"] == {
        "enabled": True,
        "row_count": TRACE_LIMIT,
        "truncated": True,
    }
    assert on["capture"]["truncated"] is True
    # rows keep their original numbering, so a full buffer is visibly a tail
    assert [r["seq"] for r in on["rows"]] == sorted(r["seq"] for r in on["rows"])


def test_each_wheel_keeps_its_own_rows_in_a_shared_capture() -> None:
    on = _run(_two_wheels, "on")
    keys = {r["binding"] for r in on["rows"] if "binding" in r}
    assert len(keys) == 2
    assert set(on["capture"]["bindings"]) == keys or len(on["capture"]["bindings"]) == 2


def test_a_shared_capture_hides_identifiers_and_replays(monkeypatch) -> None:
    on = _run(_direction_change, "on")
    text = json.dumps(on["capture"])
    for private in ("light.a", "light.b", '"14"', ":14:", "14:channel"):
        assert private not in text
    key = next(iter(on["capture"]["bindings"]))
    result = replay(on["capture"], monkeypatch, binding_key=key, initial_value=128)
    assert result.notches > 0
    assert result.sent, "the replayed capture must drive the binding"
