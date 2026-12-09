"""Tests for the rotation trace: the buffer, and what a binding records in it."""

from __future__ import annotations

import json
from types import SimpleNamespace

from custom_components.ikea_bilresa.binding import (
    _ACTIVE_SCROLL_TIMEOUT,
    _SCROLL_AUTHORITY_GRACE,
)
from custom_components.ikea_bilresa.const import (
    ACTION_ROTATE,
    CONF_ACCELERATION,
    CONF_STEP,
    CONF_TRANSITION,
    DIRECTION_DOWN,
    ROLE_SCROLL_DOWN,
)
from custom_components.ikea_bilresa.engine import WheelAction
from custom_components.ikea_bilresa.trace import PANEL_TRACE_SECONDS, RotationTrace

from .test_binding import _binding


def test_recording_is_off_until_it_is_armed() -> None:
    """A diagnostic that runs unasked is a cost every user pays for nothing."""
    trace = RotationTrace()

    trace.record("rotate", notches=1)

    assert trace.dump() == []
    assert trace.enabled is False


def test_arming_starts_from_a_clean_buffer() -> None:
    """A capture must begin at a known point, not blend into older rows."""
    trace = RotationTrace()
    trace.set_enabled(True)
    trace.record("rotate", notches=1)
    trace.set_enabled(False)

    trace.set_enabled(True)

    assert trace.dump() == []


def test_rows_are_numbered_and_bounded() -> None:
    trace = RotationTrace(limit=3)
    trace.set_enabled(True)

    for index in range(5):
        trace.record("rotate", notches=index)

    rows = trace.dump()
    assert [row["seq"] for row in rows] == [3, 4, 5]
    assert [row["notches"] for row in rows] == [2, 3, 4]


def _traced(monkeypatch, **overrides):
    trace = RotationTrace()
    trace.set_enabled(True)
    binding, _interval, _watchdog = _binding(
        monkeypatch,
        **{CONF_TRANSITION: 0.0, CONF_STEP: 3, CONF_ACCELERATION: 0, **overrides},
    )
    binding._trace = trace
    del binding._rotate_by  # the shared helper mocks it; tracing wraps the real one
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )
    return binding, trace


def test_a_step_records_where_its_starting_value_came_from(monkeypatch) -> None:
    """`from_source` is the field that decides whether a scroll lost steps."""
    binding, trace = _traced(monkeypatch)
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )

    binding._rotate_by(1, False)
    now[0] = 0.2
    binding._rotate_by(2, False)

    rows = [row for row in trace.dump() if row["kind"] == "rotate"]
    assert [row["from_source"] for row in rows] == ["state", "tracked"]
    assert rows[0]["from_value"] == 255
    assert rows[0]["notches"] == 1
    assert rows[1]["from_value"] == rows[0]["target"]
    assert all(row["dispatched"] for row in rows)


def test_an_ignored_mid_scroll_report_records_what_caused_it(monkeypatch) -> None:
    """Off-path reports inside a scroll are dropped, so keep the evidence.

    A Zigbee2MQTT group republishes whichever member answered last; a report
    of 12 while the scroll is tracking 247 is that chatter, not a third-party
    change. The row proves it was seen, weighed and ignored.
    """
    binding, trace = _traced(monkeypatch)
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_by(1, False)

    now[0] = 0.3
    external = SimpleNamespace(state="on", attributes={"brightness": 12})
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": external}))

    ignored = [row for row in trace.dump() if row["kind"] == "scroll_report_ignored"]
    assert len(ignored) == 1
    assert ignored[0]["reported"] == 12
    assert ignored[0]["tracked"] == 247.35
    assert binding._tracked == 247.35


def test_discarding_the_target_records_why_and_what_caused_it(monkeypatch) -> None:
    """Steps go missing here, so the reason and the trigger must both be kept."""
    binding, trace = _traced(monkeypatch)
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_by(1, False)

    # Past the active-scroll timeout and grace the same value is authoritative.
    now[0] = _ACTIVE_SCROLL_TIMEOUT + _SCROLL_AUTHORITY_GRACE + 0.1
    external = SimpleNamespace(state="on", attributes={"brightness": 12})
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": external}))

    forget = [row for row in trace.dump() if row["kind"] == "forget"]
    assert len(forget) == 1
    assert forget[0]["reason"] == "outside_scroll_authority"
    assert forget[0]["reported"] == 12
    assert forget[0]["had_tracked"] == 247.35
    assert forget[0]["recent_commands"] == [247.35]


def test_a_recognized_echo_is_recorded_as_kept(monkeypatch) -> None:
    """Seeing which reports were accepted is as diagnostic as seeing rejects."""
    binding, trace = _traced(monkeypatch)
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_by(1, False)

    now[0] = 0.3
    echo = SimpleNamespace(state="on", attributes={"brightness": 247})
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": echo}))

    kept = [row for row in trace.dump() if row["kind"] == "echo_ignored"]
    assert len(kept) == 1
    assert kept[0]["reported"] == 247
    assert binding._tracked == 247.35


def test_an_arriving_action_is_recorded_before_any_filter(monkeypatch) -> None:
    """A notch dropped on the way in must still appear in the capture.

    Recording only applied steps hides exactly the losses worth finding: the
    capture would show a shorter gesture rather than a dropped action.
    """
    binding, trace = _traced(monkeypatch)
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: 0.0
    )
    # Arm the post-button suppression window the same way a real press does.
    binding._suppress_scroll_through = binding._scroll_gesture
    binding._suppress_scroll_until = 5.0

    binding._rotate(
        WheelAction(
            node_id=101,
            wheel_name="",
            channel=1,
            endpoint_id=2,
            type=ACTION_ROTATE,
            direction=DIRECTION_DOWN,
            notches=4,
        )
    )

    actions = [row for row in trace.dump() if row["kind"] == "action"]
    assert [(row["notches"], row["suppressed"]) for row in actions] == [(4, True)]
    assert not [row for row in trace.dump() if row["kind"] == "rotate"]


def test_a_binding_without_tracing_records_nothing(monkeypatch) -> None:
    """The default binding must not pay for a diagnostic nobody switched on."""
    binding, _interval, _watchdog = _binding(monkeypatch, **{CONF_STEP: 3})
    del binding._rotate_by
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )

    binding._rotate_by(3, False)

    assert binding._trace.dump() == []


def test_panel_recording_expires_without_a_browser_or_a_second_start() -> None:
    now = [0.0]
    trace = RotationTrace(clock=lambda: now[0])
    trace.set_enabled(True, duration=PANEL_TRACE_SECONDS)
    trace.record("rotate", notches=1)
    now[0] = 299.0
    trace.set_enabled(True, duration=PANEL_TRACE_SECONDS)
    trace.record("rotate", notches=2)
    now[0] = 300.0
    trace.record("rotate", notches=3)
    assert trace.status() == {"enabled": False, "row_count": 2, "truncated": False}
    trace.set_enabled(True, duration=PANEL_TRACE_SECONDS)
    assert trace.status()["row_count"] == 0
    assert trace.enabled


def test_legacy_recording_remains_unlimited_and_stop_preserves_rows() -> None:
    now = [0.0]
    trace = RotationTrace(clock=lambda: now[0])
    trace.set_enabled(True)
    now[0] = 1000.0
    trace.record("rotate", notches=3)
    trace.set_enabled(False)
    assert trace.status()["row_count"] == 1
    assert not trace.enabled
    trace.clear()
    assert trace.status()["row_count"] == 0


def test_shareable_trace_keeps_aliases_consistent_and_omits_private_data() -> None:
    trace = RotationTrace(limit=4)
    trace.set_enabled(True)
    key = "1234:channel:1"
    key2 = "1234:channel:2"
    trace.describe_binding(
        key,
        {
            "mode": "brightness",
            "target": "light.private_room",
            "targets": ["light.private_room", "light.private_other"],
            "step": 3,
            "secret": "secret-value",
        },
    )
    trace.describe_binding(
        key2,
        {
            "mode": "brightness",
            "target": "light.private_room",
        },
    )
    trace.record("rotate", binding=key, node_id=1234, target=50)
    trace.record("state", binding=key, state="private text", value=50)
    trace.record(
        "command",
        binding=key2,
        node_id=1234,
        transition=0.4,
        brightness=110,
        private_data="secret-value",
    )
    trace.record("state", binding=key, state="42.5", value=42.5)
    trace.record("rotate", binding=key2, node_id=1234, target=60)
    trace.set_enabled(False)
    shared = trace.shareable_capture()
    text = json.dumps(shared)
    assert "private" not in text and "secret-value" not in text
    assert "1234:" not in text
    assert shared["truncated"]
    assert trace.status()["truncated"]
    assert shared["bindings"]["1:channel:1"]["targets"] == [
        "light.trace_1",
        "light.trace_2",
    ]
    assert shared["bindings"]["1:channel:2"]["target"] == "light.trace_1"
    assert shared["rows"][0]["state"] == "unknown"
    assert shared["rows"][1]["node_id"] == 1
    assert shared["rows"][1]["transition"] == 0.4
    assert shared["rows"][1]["brightness"] == 110
    assert shared["rows"][2]["state"] == "42.5"
    assert trace.capture()["bindings"][key]["target"] == "light.private_room"


def test_trace_records_actual_dispatched_brightness_and_transition(monkeypatch) -> None:
    binding, trace = _traced(monkeypatch, **{CONF_TRANSITION: 0.4})
    binding._rotate_by(14, False)
    commands = [row for row in trace.dump() if row["kind"] == "command"]
    assert len(commands) == 1
    assert commands[0]["transition"] == 0.4
    payload = binding.hass.services.async_call.call_args.args[2]
    assert commands[0]["brightness"] == payload["brightness"]
    assert commands[0]["transition"] == payload["transition"]


def test_trace_correlates_service_dispatch_and_acceptance(monkeypatch) -> None:
    import asyncio
    from unittest.mock import AsyncMock

    binding, trace = _traced(monkeypatch)
    pending = []
    binding.hass.services.async_call = AsyncMock()
    binding.hass.async_create_task.side_effect = pending.append
    binding._rotate_by(1, False)
    command = next(row for row in trace.dump() if row["kind"] == "command")
    assert not any(row["kind"] == "service_dispatch" for row in trace.dump())
    asyncio.run(pending.pop())
    service_rows = [row for row in trace.dump() if row["kind"].startswith("service_")]
    assert [(row["kind"], row["command_seq"]) for row in service_rows] == [
        ("service_dispatch", command["seq"]),
        ("service_accepted", command["seq"]),
    ]
    assert [
        row["command_seq"]
        for row in trace.shareable_capture()["rows"]
        if row["kind"].startswith("service_")
    ] == [command["seq"]] * 2


def test_pending_command_cannot_write_into_a_restarted_capture(monkeypatch) -> None:
    import asyncio
    from unittest.mock import AsyncMock

    binding, trace = _traced(monkeypatch)
    pending = []
    binding.hass.services.async_call = AsyncMock()
    binding.hass.async_create_task.side_effect = pending.append
    binding._rotate_by(1, False)
    trace.set_enabled(False)
    trace.set_enabled(True)
    asyncio.run(pending.pop())
    assert trace.dump() == []


async def test_service_acceptance_precedes_device_report_in_isolated_ha(hass) -> None:
    import asyncio

    from custom_components.ikea_bilresa.binding import LightBinding
    from custom_components.ikea_bilresa.const import (
        CONF_CHANNEL,
        CONF_NODE_ID,
        CONF_TARGET,
    )

    target = "light.trace_test"
    trace = RotationTrace()
    trace.set_enabled(True)
    started = asyncio.Event()
    deliver = asyncio.Event()
    hass.states.async_set(target, "on", {"brightness": 128})

    async def turn_on(call):
        started.set()
        await deliver.wait()
        hass.states.async_set(target, "on", {"brightness": call.data["brightness"]})

    hass.services.async_register("light", "turn_on", turn_on)
    binding = LightBinding(
        hass, {CONF_NODE_ID: 14, CONF_CHANNEL: 1, CONF_TARGET: target}, trace=trace
    )
    detach = binding.async_attach()
    try:
        binding._rotate_by(1, True)
        await asyncio.wait_for(started.wait(), timeout=3)
        assert hass.states.get(target).attributes["brightness"] == 128
        assert any(row["kind"] == "service_accepted" for row in trace.dump())
    finally:
        deliver.set()
        await hass.async_block_till_done()
        detach()
    assert hass.states.get(target).attributes["brightness"] > 128
    kinds = [row["kind"] for row in trace.dump()]
    assert (
        kinds.index("command")
        < kinds.index("service_dispatch")
        < kinds.index("service_accepted")
        < kinds.index("state")
    )


def test_repeated_start_and_stop_never_leaks_rows_between_recordings() -> None:
    now = [0.0]
    trace = RotationTrace(clock=lambda: now[0])
    for cycle in range(5):
        trace.set_enabled(True, duration=300)
        trace.record("rotate", binding="1:channel:1", notches=cycle)
        trace.record("rotate", binding="1:channel:1", notches=cycle)
        assert [row["notches"] for row in trace.dump()] == [cycle, cycle]
        assert trace.dump()[0]["seq"] == 1 and trace.dump()[0]["t"] == 0
        trace.set_enabled(False)
        assert trace.record("rotate", binding="1:channel:1") is None
        assert len(trace.dump()) == 2
        now[0] += 1000
