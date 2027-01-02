"""Tests for binding timer safety and convenience behavior."""

from __future__ import annotations

import asyncio
import contextlib
from datetime import timedelta
import logging
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

from homeassistant.components.cover import CoverEntityFeature
from homeassistant.core import ServiceRegistry
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest

from custom_components.ikea_bilresa import binding as binding_module
from custom_components.ikea_bilresa.binding import (
    _ACTIVE_SCROLL_TIMEOUT,
    _SCROLL_AUTHORITY_GRACE,
    _SMOOTHING_FULL_BATCH,
    LightBinding,
)
from custom_components.ikea_bilresa.channel_controls import to_perceptual
from custom_components.ikea_bilresa.const import (
    ACTION_HOLD,
    ACTION_PRESS,
    ACTION_RELEASE,
    ACTION_ROTATE,
    BUTTON_RESPONSE_FAST,
    BUTTON_RESPONSE_INSTANT,
    BUTTON_RESPONSE_MULTI_PRESS,
    CONF_ACCELERATION,
    CONF_BUTTON_RESPONSE,
    CONF_CHANNEL,
    CONF_CLICK_TARGET,
    CONF_DOUBLE_TARGET,
    CONF_ENDPOINT,
    CONF_FIRST_NOTCH_TRANSITION,
    CONF_HOLD_ACTION,
    CONF_HOLD_TARGET,
    CONF_MAX_VOLUME,
    CONF_MIN_BRIGHTNESS,
    CONF_MODE,
    CONF_NODE_ID,
    CONF_RAMP_DIRECTION,
    CONF_RAMP_INTERVAL,
    CONF_RAMP_MODE,
    CONF_RAMP_NOTCHES,
    CONF_ROTATE_OFF_SWITCH,
    CONF_SATURATION,
    CONF_STEP,
    CONF_STEP_CURVE,
    CONF_TARGET,
    CONF_TRANSITION,
    CONF_TRIPLE_TARGET,
    DEFAULT_RAMP_NOTCHES,
    DIRECTION_DOWN,
    DIRECTION_UP,
    HOLD_NONE,
    HOLD_RAMP,
    HOLD_TOGGLE,
    MODE_BRIGHTNESS,
    MODE_COLOR,
    MODE_COLOR_TEMP,
    MODE_COVER,
    MODE_COVER_TILT,
    MODE_VOLUME,
    RAMP_DIRECTION_ALTERNATE,
    RAMP_DIRECTION_BOUNCE,
    RAMP_DIRECTION_DOWN,
    RAMP_DIRECTION_UP,
    ROLE_SCROLL_DOWN,
)
from custom_components.ikea_bilresa.engine import GestureEngine, WheelAction
from custom_components.ikea_bilresa.model import BilresaWheel, SwitchEndpoint
from tests.ha_common import async_fire_time_changed


def _monotonic_values(*values: float):
    """Return deterministic test time without failing during fixture cleanup."""
    iterator = iter(values)
    last = values[-1]
    return lambda: next(iterator, last)


class _Bus:
    """The part of Home Assistant's event bus a binding listens on."""

    def __init__(self) -> None:
        self.listeners: list[tuple[str, Any, Any]] = []

    def async_listen(self, event_type, listener, event_filter=None):
        entry = (event_type, listener, event_filter)
        self.listeners.append(entry)
        return lambda: self.listeners.remove(entry)

    def fire(self, event_type: str, data: dict) -> None:
        for kind, listener, event_filter in list(self.listeners):
            if kind == event_type and (event_filter is None or event_filter(data)):
                listener(SimpleNamespace(event_type=event_type, data=data))


def _binding(monkeypatch, **overrides) -> tuple[LightBinding, Mock, Mock]:
    state = SimpleNamespace(state="on", attributes={"brightness": 128})

    def _close_task(coro):
        coro.close()
        return Mock()

    hass = SimpleNamespace(
        states=SimpleNamespace(get=Mock(return_value=state)),
        services=SimpleNamespace(async_call=Mock(return_value=object())),
        async_create_task=Mock(side_effect=_close_task),
        bus=_Bus(),
    )
    interval_unsub = Mock()
    watchdog_unsub = Mock()
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_track_time_interval",
        lambda *_args: interval_unsub,
    )
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_call_later",
        lambda *_args: watchdog_unsub,
    )
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_track_state_change_event",
        lambda *_args: Mock(),
    )
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_dispatcher_send", Mock()
    )
    data = {
        CONF_NODE_ID: 101,
        CONF_CHANNEL: 1,
        CONF_TARGET: "light.test",
        CONF_HOLD_ACTION: HOLD_RAMP,
        **overrides,
    }
    binding = LightBinding(hass, data)
    binding._rotate_by = Mock()
    return binding, interval_unsub, watchdog_unsub


def _action(action_type: str, *, presses: int = 0) -> WheelAction:
    return WheelAction(
        node_id=101,
        wheel_name="Test wheel",
        channel=1,
        endpoint_id=3,
        type=action_type,
        presses=presses,
    )


def _button_binding(
    monkeypatch, *, node_id: int, endpoint_id: int, target: str, **overrides
) -> tuple[LightBinding, Mock, Mock]:
    binding, interval_unsub, watchdog_unsub = _binding(
        monkeypatch,
        **{
            CONF_NODE_ID: node_id,
            CONF_ENDPOINT: endpoint_id,
            CONF_CHANNEL: None,
            CONF_TARGET: None,
            CONF_HOLD_ACTION: HOLD_NONE,
            CONF_CLICK_TARGET: target,
            **overrides,
        },
    )
    return binding, interval_unsub, watchdog_unsub


def _button_action(
    node_id: int, endpoint_id: int, action_type: str, *, presses: int = 0
) -> WheelAction:
    return WheelAction(
        node_id=node_id,
        wheel_name="Test dual button",
        channel=None,
        endpoint_id=endpoint_id,
        type=action_type,
        presses=presses,
    )


def test_button_bindings_keep_endpoints_devices_and_targets_independent(
    monkeypatch,
) -> None:
    first, _interval, _watchdog = _button_binding(
        monkeypatch, node_id=101, endpoint_id=1, target="light.first"
    )
    second, _interval, _watchdog = _button_binding(
        monkeypatch, node_id=101, endpoint_id=2, target="light.second"
    )

    first._handle_dispatched_action(_button_action(101, 2, ACTION_PRESS, presses=1))
    first._handle_dispatched_action(_button_action(202, 1, ACTION_PRESS, presses=1))
    first.hass.services.async_call.assert_not_called()

    first._handle_dispatched_action(_button_action(101, 1, ACTION_PRESS, presses=1))
    second._handle_dispatched_action(_button_action(101, 2, ACTION_PRESS, presses=1))

    assert (
        first.hass.services.async_call.call_args.args[2]["entity_id"] == "light.first"
    )
    assert (
        second.hass.services.async_call.call_args.args[2]["entity_id"] == "light.second"
    )


def test_button_fast_response_filters_shared_raw_signal_by_endpoint(
    monkeypatch,
) -> None:
    binding, _interval, _watchdog = _button_binding(
        monkeypatch,
        node_id=101,
        endpoint_id=1,
        target="light.first",
        **{CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_FAST},
    )
    binding._single_press = Mock()

    binding._handle_raw_input("button", "short_release", 2)
    binding._handle_raw_input("button", "short_release", 1)

    binding._single_press.assert_called_once()


def test_button_fixed_down_ramp_reuses_release_and_watchdog_safety(
    monkeypatch,
) -> None:
    binding, interval_unsub, watchdog_unsub = _button_binding(
        monkeypatch,
        node_id=101,
        endpoint_id=2,
        target="light.second",
        **{
            CONF_HOLD_ACTION: HOLD_RAMP,
            CONF_HOLD_TARGET: "light.second",
            CONF_RAMP_DIRECTION: RAMP_DIRECTION_DOWN,
        },
    )

    binding._handle_dispatched_action(_button_action(101, 2, ACTION_HOLD))
    binding._rotate_by.assert_called_once_with(1, False)
    binding._handle_dispatched_action(_button_action(101, 2, ACTION_RELEASE))
    interval_unsub.assert_called_once()
    watchdog_unsub.assert_called_once()
    assert binding._ramp_up is False

    binding._handle_dispatched_action(_button_action(101, 2, ACTION_HOLD))
    binding._ramp_watchdog(None)
    assert interval_unsub.call_count == 2
    assert binding._ramp_up is False


def test_two_button_hold_pair_ramps_shared_light_in_opposite_directions(
    monkeypatch,
) -> None:
    up, _interval, _watchdog = _button_binding(
        monkeypatch,
        node_id=101,
        endpoint_id=1,
        target="light.shared",
        **{
            CONF_HOLD_ACTION: HOLD_RAMP,
            CONF_HOLD_TARGET: "light.shared",
            CONF_RAMP_DIRECTION: RAMP_DIRECTION_UP,
        },
    )
    down, _interval, _watchdog = _button_binding(
        monkeypatch,
        node_id=101,
        endpoint_id=2,
        target="light.shared",
        **{
            CONF_HOLD_ACTION: HOLD_RAMP,
            CONF_HOLD_TARGET: "light.shared",
            CONF_RAMP_DIRECTION: RAMP_DIRECTION_DOWN,
        },
    )

    up._handle_dispatched_action(_button_action(101, 1, ACTION_HOLD))
    down._handle_dispatched_action(_button_action(101, 2, ACTION_HOLD))

    up._rotate_by.assert_called_once_with(1, True)
    down._rotate_by.assert_called_once_with(1, False)


def _cover_button(
    monkeypatch, direction: str, *, position: int | None = 50, features: int = 15
) -> tuple[LightBinding, Mock, Mock]:
    binding, interval_unsub, watchdog_unsub = _button_binding(
        monkeypatch,
        node_id=101,
        endpoint_id=1,
        target="cover.blind",
        **{
            CONF_HOLD_ACTION: HOLD_RAMP,
            CONF_HOLD_TARGET: "cover.blind",
            CONF_RAMP_DIRECTION: direction,
        },
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="open",
        attributes={"current_position": position, "supported_features": features},
    )
    return binding, interval_unsub, watchdog_unsub


def _cover_calls(binding: LightBinding) -> list[str]:
    return [call.args[1] for call in binding.hass.services.async_call.call_args_list]


@pytest.mark.parametrize(
    ("direction", "service"),
    [(RAMP_DIRECTION_UP, "open_cover"), (RAMP_DIRECTION_DOWN, "close_cover")],
)
def test_hold_moves_a_cover_and_release_stops_it(
    monkeypatch, direction, service
) -> None:
    binding, interval_unsub, watchdog_unsub = _cover_button(monkeypatch, direction)

    binding._handle_dispatched_action(_button_action(101, 1, ACTION_HOLD))
    assert _cover_calls(binding) == [service]
    binding._handle_dispatched_action(_button_action(101, 1, ACTION_RELEASE))

    assert _cover_calls(binding) == [service, "stop_cover"]
    assert binding.hass.services.async_call.call_args.args[:3] == (
        "cover",
        "stop_cover",
        {"entity_id": "cover.blind"},
    )
    # nothing steps the position, and the watchdog is cancelled
    binding._rotate_by.assert_not_called()
    interval_unsub.assert_not_called()
    watchdog_unsub.assert_called_once()


@pytest.mark.parametrize(
    ("position", "expected"),
    [
        (50, ["open_cover", "close_cover"]),
        (0, ["open_cover", "open_cover"]),
        (100, ["close_cover", "close_cover"]),
        (None, ["open_cover", "close_cover"]),
    ],
)
def test_an_alternating_hold_turns_around_or_leaves_an_end(
    monkeypatch, position, expected
) -> None:
    binding, _, _ = _cover_button(
        monkeypatch, RAMP_DIRECTION_ALTERNATE, position=position
    )

    for _hold in range(2):
        binding._handle_dispatched_action(_button_action(101, 1, ACTION_HOLD))
        binding._handle_dispatched_action(_button_action(101, 1, ACTION_RELEASE))

    assert _cover_calls(binding)[::2] == expected


@pytest.mark.parametrize(
    ("direction", "position"), [(RAMP_DIRECTION_UP, 100), (RAMP_DIRECTION_DOWN, 0)]
)
def test_a_cover_already_at_its_end_gets_neither_move_nor_stop(
    monkeypatch, direction, position
) -> None:
    binding, _, _ = _cover_button(monkeypatch, direction, position=position)

    binding._handle_dispatched_action(_button_action(101, 1, ACTION_HOLD))
    binding._handle_dispatched_action(_button_action(101, 1, ACTION_RELEASE))

    assert _cover_calls(binding) == []


@pytest.mark.parametrize(
    ("settings", "seconds"),
    [
        ({}, 30),
        # 34 steps of 3 % at 2 s each
        ({CONF_RAMP_INTERVAL: 2.0}, 68),
        ({CONF_RAMP_INTERVAL: 2.0, CONF_STEP: 1}, 120),
    ],
)
def test_the_watchdog_leaves_a_slow_ramp_time_to_cross_the_range(
    monkeypatch, settings, seconds
) -> None:
    binding, _, _ = _binding(monkeypatch, **settings)
    later = Mock()
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_call_later", later
    )

    binding._handle_action(_action(ACTION_HOLD))

    assert later.call_args.args[1] == seconds


@pytest.mark.parametrize(("features", "moves"), [(255, True), (15, False)])
def test_the_wheel_turns_the_tilt_only_where_the_cover_has_one(
    monkeypatch, features, moves
) -> None:
    binding, _, _ = _binding(
        monkeypatch, **{CONF_TARGET: "cover.blind", CONF_MODE: MODE_COVER_TILT}
    )
    del binding._rotate_by
    binding.hass.states.get.return_value = SimpleNamespace(
        state="open",
        attributes={
            "current_position": 90,
            "current_tilt_position": 20,
            "supported_features": features,
        },
    )

    binding._rotate_by(2, True)

    calls = binding.hass.services.async_call.call_args_list
    assert [call.args[:3] for call in calls] == (
        [
            (
                "cover",
                "set_cover_tilt_position",
                {"entity_id": "cover.blind", "tilt_position": 26},
            )
        ]
        if moves
        else []
    )


@pytest.mark.parametrize(
    ("features", "expected"),
    [
        # open, close, stop tilt and set tilt position
        (16 | 32 | 64 | 128, ["open_cover_tilt", "stop_cover_tilt"]),
        # set tilt position only: stepped, nothing to stop
        (128, ["set_cover_tilt_position"]),
    ],
)
def test_a_wheel_hold_on_the_tilt_moves_and_stops_it_when_it_can(
    monkeypatch, features, expected
) -> None:
    binding, _, _ = _binding(
        monkeypatch,
        **{
            CONF_TARGET: "cover.blind",
            CONF_MODE: MODE_COVER_TILT,
            CONF_RAMP_DIRECTION: RAMP_DIRECTION_UP,
        },
    )
    del binding._rotate_by
    binding.hass.states.get.return_value = SimpleNamespace(
        state="open",
        attributes={"current_tilt_position": 40, "supported_features": features},
    )

    binding._handle_action(_action(ACTION_HOLD))
    binding._handle_action(_action(ACTION_RELEASE))

    assert _cover_calls(binding) == expected


@pytest.mark.parametrize(("later", "expected"), [(5, 1), (125, 0)])
def test_an_owed_tilt_stop_is_sent_on_return_while_the_slats_could_move(
    monkeypatch, later, expected
) -> None:
    binding, _, _ = _binding(
        monkeypatch,
        **{
            CONF_TARGET: "cover.blind",
            CONF_MODE: MODE_COVER_TILT,
            CONF_RAMP_DIRECTION: RAMP_DIRECTION_UP,
        },
    )
    del binding._rotate_by
    now = [1000.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )

    def report(state):
        new_state = SimpleNamespace(
            state=state,
            attributes={"current_tilt_position": 40, "supported_features": 255},
        )
        binding.hass.states.get.return_value = new_state
        binding._handle_target_state_change(
            SimpleNamespace(data={"entity_id": "cover.blind", "new_state": new_state})
        )

    report("open")
    binding._handle_action(_action(ACTION_HOLD))
    report("unavailable")
    binding._handle_action(_action(ACTION_RELEASE))
    now[0] += later
    report("open")

    assert _cover_calls(binding).count("stop_cover_tilt") == expected


def test_a_cover_without_stop_is_not_moved_by_a_hold(monkeypatch) -> None:
    binding, _, _ = _cover_button(monkeypatch, RAMP_DIRECTION_UP, features=3)

    binding._handle_dispatched_action(_button_action(101, 1, ACTION_HOLD))
    binding._handle_dispatched_action(_button_action(101, 1, ACTION_RELEASE))

    assert _cover_calls(binding) == []


@pytest.mark.parametrize(
    ("tilt", "direction", "features", "expected"),
    [
        (False, RAMP_DIRECTION_UP, CoverEntityFeature.STOP, []),
        (False, RAMP_DIRECTION_DOWN, CoverEntityFeature.STOP, []),
        (
            True,
            RAMP_DIRECTION_UP,
            CoverEntityFeature.STOP_TILT | CoverEntityFeature.CLOSE_TILT,
            [],
        ),
        (
            True,
            RAMP_DIRECTION_DOWN,
            CoverEntityFeature.STOP_TILT | CoverEntityFeature.OPEN_TILT,
            [],
        ),
        (
            True,
            RAMP_DIRECTION_UP,
            CoverEntityFeature.STOP_TILT | CoverEntityFeature.OPEN_TILT,
            ["open_cover_tilt", "stop_cover_tilt"],
        ),
        (
            True,
            RAMP_DIRECTION_DOWN,
            CoverEntityFeature.STOP_TILT | CoverEntityFeature.CLOSE_TILT,
            ["close_cover_tilt", "stop_cover_tilt"],
        ),
    ],
)
def test_a_hold_only_starts_supported_cover_movement(
    monkeypatch, tilt, direction, features, expected
) -> None:
    if tilt:
        binding, _, _ = _binding(
            monkeypatch,
            **{
                CONF_TARGET: "cover.blind",
                CONF_MODE: MODE_COVER_TILT,
                CONF_RAMP_DIRECTION: direction,
            },
        )
        del binding._rotate_by
        binding.hass.states.get.return_value = SimpleNamespace(
            state="open",
            attributes={
                "current_tilt_position": 50,
                "supported_features": features,
            },
        )

        binding._handle_action(_action(ACTION_HOLD))
        binding._handle_action(_action(ACTION_RELEASE))
    else:
        binding, _, _ = _cover_button(monkeypatch, direction, features=features)
        binding._handle_dispatched_action(_button_action(101, 1, ACTION_HOLD))
        binding._handle_dispatched_action(_button_action(101, 1, ACTION_RELEASE))

    assert _cover_calls(binding) == expected


def _cover_report(binding, state: str) -> None:
    new_state = SimpleNamespace(
        state=state,
        attributes={"current_position": 50, "supported_features": 15},
    )
    binding.hass.states.get.return_value = new_state
    binding._handle_target_state_change(
        SimpleNamespace(data={"entity_id": "cover.blind", "new_state": new_state})
    )


def test_a_cover_that_drops_off_mid_hold_is_still_stopped(monkeypatch) -> None:
    binding, _, _ = _cover_button(monkeypatch, RAMP_DIRECTION_UP)
    binding._handle_dispatched_action(_button_action(101, 1, ACTION_HOLD))

    _cover_report(binding, "unavailable")
    _cover_report(binding, "opening")
    binding._handle_dispatched_action(_button_action(101, 1, ACTION_RELEASE))

    assert _cover_calls(binding) == ["open_cover", "stop_cover"]


def test_a_stop_owed_to_an_unreachable_cover_is_sent_when_it_returns(
    monkeypatch,
) -> None:
    binding, _, _ = _cover_button(monkeypatch, RAMP_DIRECTION_UP)
    binding._handle_dispatched_action(_button_action(101, 1, ACTION_HOLD))
    _cover_report(binding, "unavailable")

    binding._handle_dispatched_action(_button_action(101, 1, ACTION_RELEASE))
    assert _cover_calls(binding) == ["open_cover"]

    _cover_report(binding, "opening")
    _cover_report(binding, "opening")
    assert _cover_calls(binding) == ["open_cover", "stop_cover"]


@pytest.mark.parametrize(
    ("returns", "other_command", "expected"),
    [
        # back still opening, nobody else touched it: the hold's movement
        ("opening", None, ["open_cover", "stop_cover"]),
        # back closing: someone sent it the other way
        ("closing", None, ["open_cover"]),
        # opening again, but because Home Assistant was told to open it
        ("opening", {"entity_id": ["cover.blind"]}, ["open_cover"]),
        ("opening", {"entity_id": "all"}, ["open_cover"]),
        # a command for another cover leaves the stop owed
        ("opening", {"entity_id": "cover.other"}, ["open_cover", "stop_cover"]),
    ],
)
def test_an_owed_stop_never_stops_a_newer_movement(
    monkeypatch, returns, other_command, expected
) -> None:
    # Named entities only; areas and the registries are the real-hass test below.
    monkeypatch.setattr(
        binding_module,
        "async_extract_referenced_entity_ids",
        lambda _hass, selection: SimpleNamespace(
            referenced=set(selection.entity_ids), indirectly_referenced=set()
        ),
    )
    binding, _, _ = _cover_button(monkeypatch, RAMP_DIRECTION_UP)
    binding._handle_dispatched_action(_button_action(101, 1, ACTION_HOLD))
    _cover_report(binding, "unavailable")
    binding._handle_dispatched_action(_button_action(101, 1, ACTION_RELEASE))
    if other_command:
        binding.hass.states.get.return_value = SimpleNamespace(
            state="opening",
            attributes={"current_position": 50, "supported_features": 15},
        )
        binding.hass.bus.fire(
            "call_service",
            {
                "domain": "cover",
                "service": "open_cover",
                "service_data": other_command,
            },
        )

    _cover_report(binding, returns)
    if binding._cover_stop_inflight:
        binding._cover_stop_succeeded(binding._cover_stop_attempt)

    assert _cover_calls(binding) == expected
    assert binding.hass.bus.listeners == []


async def test_a_cover_command_through_its_area_counts_as_newer(hass) -> None:
    area = ar.async_get(hass).async_create("Living room")
    er.async_get(hass).async_get_or_create(
        "cover", "demo", "blind", suggested_object_id="blind"
    )
    er.async_get(hass).async_update_entity("cover.blind", area_id=area.id)
    hass.states.async_set(
        "cover.blind",
        "opening",
        {"current_position": 50, "supported_features": 15},
    )
    binding = SimpleNamespace(hass=hass, _target="cover.blind")

    def newer(service_data: dict) -> bool:
        return LightBinding._for_cover(
            binding,
            {
                "domain": "cover",
                "service": "open_cover",
                "service_data": service_data,
            },
        )

    assert newer({"entity_id": "cover.blind"})
    assert newer({"area_id": area.id})
    assert newer({"area_id": [area.id]})
    assert not newer({"area_id": "kitchen"})
    assert not LightBinding._for_cover(
        binding,
        {
            "domain": "light",
            "service": "open_cover",
            "service_data": {"area_id": area.id},
        },
    )


@pytest.mark.parametrize(
    ("service", "feature"),
    [
        ("open_cover", CoverEntityFeature.OPEN),
        ("close_cover", CoverEntityFeature.CLOSE),
        ("set_cover_position", CoverEntityFeature.SET_POSITION),
        ("stop_cover", CoverEntityFeature.STOP),
        ("toggle", CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE),
        ("open_cover_tilt", CoverEntityFeature.OPEN_TILT),
        ("close_cover_tilt", CoverEntityFeature.CLOSE_TILT),
        ("stop_cover_tilt", CoverEntityFeature.STOP_TILT),
        ("set_cover_tilt_position", CoverEntityFeature.SET_TILT_POSITION),
        (
            "toggle_cover_tilt",
            CoverEntityFeature.OPEN_TILT | CoverEntityFeature.CLOSE_TILT,
        ),
    ],
)
async def test_cover_service_cancellation_uses_core_feature_requirements(
    hass, monkeypatch, service, feature
) -> None:
    hass.states.async_set(
        "cover.blind",
        "opening",
        {"supported_features": feature},
    )
    binding = SimpleNamespace(hass=hass, _target="cover.blind")
    monkeypatch.setattr(
        binding_module,
        "async_extract_referenced_entity_ids",
        lambda *_args: SimpleNamespace(
            referenced={"cover.blind"}, indirectly_referenced=set()
        ),
    )

    assert LightBinding._for_cover(
        binding,
        {
            "domain": "cover",
            "service": service,
            "service_data": {"entity_id": "cover.blind"},
        },
    )
    hass.states.async_set(
        "cover.blind",
        "opening",
        {"supported_features": 0},
    )
    assert not LightBinding._for_cover(
        binding,
        {
            "domain": "cover",
            "service": service,
            "service_data": {"entity_id": "cover.blind"},
        },
    )


async def test_an_unknown_state_with_supported_features_is_not_excluded(
    hass, monkeypatch
):
    hass.states.async_set(
        "cover.blind",
        "unknown",
        {"supported_features": CoverEntityFeature.OPEN},
    )
    binding = SimpleNamespace(hass=hass, _target="cover.blind")
    monkeypatch.setattr(
        binding_module,
        "async_extract_referenced_entity_ids",
        lambda *_args: SimpleNamespace(
            referenced={"cover.blind"}, indirectly_referenced=set()
        ),
    )

    assert LightBinding._for_cover(
        binding,
        {
            "domain": "cover",
            "service": "open_cover",
            "service_data": {"entity_id": "cover.blind"},
        },
    )


@pytest.mark.parametrize(
    ("excluded_entity", "expected_owed"),
    [("cover.blind", True), ("cover.other", False)],
)
async def test_an_actual_all_cover_service_event_honors_exclusions(
    hass, excluded_entity, expected_owed
) -> None:
    if not hasattr(binding_module.target_helpers, "async_extract_excluded_entity_ids"):
        pytest.skip("This Home Assistant version does not support target exclusions")

    connected = [False]
    binding = _live_cover_binding(hass, connected)
    er.async_get(hass).async_get_or_create(
        "cover", "demo", "blind", suggested_object_id="blind"
    )
    er.async_get(hass).async_get_or_create(
        "cover", "demo", "other", suggested_object_id="other"
    )
    hass.states.async_set(
        "cover.other",
        "open",
        {"current_position": 50, "supported_features": 15},
    )

    async def open_cover(_call) -> None:
        return None

    hass.services.async_register("cover", "open_cover", open_cover)
    available_state = binding._available_state
    binding._available_state = lambda _target: None
    binding._send_cover_stop()
    binding._available_state = available_state
    assert binding._cover_stop_owed

    await hass.services.async_call(
        "cover",
        "open_cover",
        {},
        target={
            "entity_id": "all",
            "exclude": {"entity_id": excluded_entity},
        },
        blocking=True,
    )

    assert binding._cover_stop_owed is expected_owed
    binding._clear_owed_stop()


async def test_an_unsupported_cover_service_does_not_cancel_an_owed_stop(hass) -> None:
    connected = [False]
    binding = _live_cover_binding(hass, connected)
    er.async_get(hass).async_get_or_create(
        "cover", "demo", "blind", suggested_object_id="blind"
    )
    hass.states.async_set(
        "cover.blind",
        "opening",
        {"current_position": 50, "supported_features": CoverEntityFeature.STOP},
    )

    async def open_cover(_call) -> None:
        return None

    hass.services.async_register("cover", "open_cover", open_cover)
    available_state = binding._available_state
    binding._available_state = lambda _target: None
    binding._send_cover_stop()
    binding._available_state = available_state

    await hass.services.async_call(
        "cover",
        "open_cover",
        {},
        target={"entity_id": "cover.blind"},
        blocking=True,
    )

    assert binding._cover_stop_owed
    binding._clear_owed_stop()


def _live_cover_binding(hass, connected, *, tilt: bool = False) -> LightBinding:
    hass.states.async_set(
        "cover.blind",
        "opening",
        {"current_position": 50, "supported_features": 15},
    )
    binding = LightBinding(
        hass,
        {
            CONF_NODE_ID: 101,
            CONF_ENDPOINT: 1,
            CONF_TARGET: "cover.blind",
            CONF_HOLD_ACTION: HOLD_RAMP,
            CONF_HOLD_TARGET: "cover.blind",
            CONF_RAMP_DIRECTION: RAMP_DIRECTION_UP,
        },
        is_connected=lambda: connected[0],
    )
    binding._ramp_tilt = tilt
    binding._cover_moving_state = "opening"
    return binding


@pytest.mark.parametrize(
    ("tilt", "service"),
    [(False, "stop_cover"), (True, "stop_cover_tilt")],
)
async def test_a_failed_cover_stop_retries_on_reconnect_without_state_change(
    hass, monkeypatch, tilt, service
) -> None:
    connected = [False]
    calls = []

    async def call_service(_registry, _domain, actual_service, _data=None, **kwargs):
        assert kwargs["blocking"] is True
        assert kwargs["context"] is not None
        calls.append(actual_service)
        if len(calls) == 1:
            raise RuntimeError("Matter disconnected")

    monkeypatch.setattr(ServiceRegistry, "async_call", call_service)
    binding = _live_cover_binding(hass, connected, tilt=tilt)

    binding._send_cover_stop()
    await hass.async_block_till_done()

    assert calls == [service]
    assert binding._cover_stop_owed

    connected[0] = True
    binding._handle_connection_change()
    await hass.async_block_till_done()

    assert calls == [service, service]
    assert not binding._cover_stop_owed


async def test_movement_retry_budget_survives_disconnect_and_unavailable_reconnect(
    hass, monkeypatch
) -> None:
    connected = [False]
    calls = []

    async def call_service(_registry, _domain, service, _data=None, **_kwargs):
        calls.append(service)
        if len(calls) == 1:
            raise RuntimeError("Matter disconnected")

    monkeypatch.setattr(ServiceRegistry, "async_call", call_service)
    binding = _live_cover_binding(hass, connected)
    binding._send_cover_stop()
    await hass.async_block_till_done()

    moving = hass.states.get("cover.blind")
    binding._handle_target_state_change(
        SimpleNamespace(data={"entity_id": "cover.blind", "new_state": moving})
    )
    assert binding._cover_stop_retry_pending
    assert not binding._cover_stop_retry_used

    hass.states.async_set("cover.blind", "unavailable")
    connected[0] = True
    binding._handle_connection_change()
    await hass.async_block_till_done()
    assert calls == ["stop_cover"]
    assert binding._cover_stop_retry_pending
    assert not binding._cover_stop_retry_used

    hass.states.async_set(
        "cover.blind",
        "opening",
        {"current_position": 50, "supported_features": 15},
    )
    moving = hass.states.get("cover.blind")
    binding._handle_target_state_change(
        SimpleNamespace(data={"entity_id": "cover.blind", "new_state": moving})
    )
    await hass.async_block_till_done()

    assert calls == ["stop_cover", "stop_cover"]
    assert not binding._cover_stop_owed
    assert binding._owed_stop_unsub is None
    assert binding._owed_stop_expiry_unsub is None


async def _fire_timers(hass, *, settle: bool = True) -> None:
    """Run every timer that falls due within a second, without waiting.

    `settle=False` is for a paused service handler: waiting for HA's tasks
    would wait for the handler.
    """
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=1))
    if settle:
        await hass.async_block_till_done()
    else:
        await asyncio.sleep(0)


async def _started(event: asyncio.Event) -> None:
    """Wait for a paused service handler to start, but never forever."""
    await asyncio.wait_for(event.wait(), 2)


@contextlib.contextmanager
def _releasing(*gates: asyncio.Event):
    """Let the paused service handlers go however the test body ends."""
    try:
        yield
    finally:
        for gate in gates:
            gate.set()


async def test_a_pending_movement_retry_survives_stop_failure_while_disconnected(
    hass, monkeypatch
) -> None:
    connected = [True]
    first_started = asyncio.Event()
    fail_first = asyncio.Event()
    calls = []

    async def call_service(_registry, _domain, service, _data=None, **_kwargs):
        calls.append(service)
        if len(calls) == 1:
            first_started.set()
            await fail_first.wait()
            raise RuntimeError("Matter disconnected")

    monkeypatch.setattr(ServiceRegistry, "async_call", call_service)
    binding = _live_cover_binding(hass, connected)
    with _releasing(fail_first):
        binding._send_cover_stop()
        await _started(first_started)

        connected[0] = False
        moving = hass.states.get("cover.blind")
        binding._handle_target_state_change(
            SimpleNamespace(data={"entity_id": "cover.blind", "new_state": moving})
        )
        fail_first.set()
        await hass.async_block_till_done()

        assert calls == ["stop_cover"]
        assert binding._cover_stop_owed
        assert binding._cover_stop_retry_pending
        assert not binding._cover_stop_retry_used

        hass.states.async_set("cover.blind", "unavailable")
        connected[0] = True
        binding._handle_connection_change()
        await hass.async_block_till_done()
        assert calls == ["stop_cover"]
        assert binding._cover_stop_retry_pending
        assert not binding._cover_stop_retry_used

        hass.states.async_set(
            "cover.blind",
            "opening",
            {"current_position": 50, "supported_features": 15},
        )
        moving = hass.states.get("cover.blind")
        binding._handle_target_state_change(
            SimpleNamespace(data={"entity_id": "cover.blind", "new_state": moving})
        )
        await hass.async_block_till_done()

        assert calls == ["stop_cover", "stop_cover"]
        assert not binding._cover_stop_owed
        assert binding._owed_stop_unsub is None
        assert binding._owed_stop_expiry_unsub is None


async def test_a_retry_budget_survives_a_stop_not_accepted_for_dispatch(
    hass,
) -> None:
    connected = [True]
    binding = _live_cover_binding(hass, connected)

    async def stop_cover(_call) -> None:
        return None

    hass.services.async_register("cover", "stop_cover", stop_cover)
    actual_call = binding._call_entity
    dispatches = []

    def call_entity(*args, **kwargs):
        dispatches.append(args[1])
        if len(dispatches) <= 2:
            return False
        return actual_call(*args, **kwargs)

    binding._call_entity = call_entity
    binding._send_cover_stop()
    moving = hass.states.get("cover.blind")
    binding._handle_target_state_change(
        SimpleNamespace(data={"entity_id": "cover.blind", "new_state": moving})
    )

    assert dispatches == ["stop_cover", "stop_cover"]
    assert binding._cover_stop_retry_pending
    assert not binding._cover_stop_retry_used

    binding._call_entity = actual_call
    binding._handle_target_state_change(
        SimpleNamespace(data={"entity_id": "cover.blind", "new_state": moving})
    )
    await hass.async_block_till_done()

    assert dispatches == ["stop_cover", "stop_cover"]
    assert not binding._cover_stop_owed


_ALL_COVER_FEATURES = 15 | 16 | 32 | 64 | 128


def _fail_cover_stops(hass) -> list[str]:
    """Register cover services where every stop fails, so the stop stays owed."""
    calls: list[str] = []

    async def stop_cover(_call) -> None:
        calls.append("stop_cover")
        raise RuntimeError("Matter disconnected")

    async def stop_cover_tilt(_call) -> None:
        calls.append("stop_cover_tilt")
        raise RuntimeError("Matter disconnected")

    async def noop(_call) -> None:
        return None

    hass.services.async_register("cover", "stop_cover", stop_cover)
    hass.services.async_register("cover", "stop_cover_tilt", stop_cover_tilt)
    for service in ("open_cover", "open_cover_tilt"):
        hass.services.async_register("cover", service, noop)
    return calls


async def test_unloading_the_binding_removes_the_owed_stop_listener_and_timer(
    hass,
) -> None:
    release = asyncio.Event()

    async def stop_cover(_call) -> None:
        await release.wait()

    hass.services.async_register("cover", "stop_cover", stop_cover)
    binding = _live_cover_binding(hass, [True])
    unsubscribe = binding.async_attach()
    binding._send_cover_stop()
    await asyncio.sleep(0)
    assert binding._cover_stop_owed
    assert binding._owed_stop_unsub is not None
    assert binding._owed_stop_expiry_unsub is not None

    unsubscribe()

    assert not binding._cover_stop_owed
    assert binding._owed_stop_unsub is None
    assert binding._owed_stop_expiry_unsub is None
    release.set()
    await hass.async_block_till_done()


async def test_a_reconnect_does_not_decide_an_owed_stop_from_a_stale_state(
    hass,
) -> None:
    connected = [False]
    calls = _fail_cover_stops(hass)
    binding = _live_cover_binding(hass, connected)
    binding._send_cover_stop()
    await hass.async_block_till_done()
    assert calls == ["stop_cover"]

    # Home Assistant still reports the state from before the hold began.
    hass.states.async_set("cover.blind", "open", {"supported_features": 15})
    connected[0] = True
    binding._handle_connection_change()
    await hass.async_block_till_done()
    assert binding._cover_stop_owed
    assert calls == ["stop_cover"]

    # A report after the reconnect shows the cover moving: now it is stopped.
    hass.states.async_set("cover.blind", "opening", {"supported_features": 15})
    binding._handle_target_state_change(
        SimpleNamespace(
            data={
                "entity_id": "cover.blind",
                "new_state": hass.states.get("cover.blind"),
            }
        )
    )
    await hass.async_block_till_done()
    assert calls == ["stop_cover", "stop_cover"]
    binding._clear_owed_stop()


@pytest.mark.parametrize("new_state", ["open", "closing", "closed"])
async def test_a_report_after_a_reconnect_that_is_not_the_movement_ends_the_stop(
    hass, new_state
) -> None:
    connected = [False]
    calls = _fail_cover_stops(hass)
    binding = _live_cover_binding(hass, connected)
    binding._send_cover_stop()
    await hass.async_block_till_done()
    hass.states.async_set("cover.blind", "open", {"supported_features": 15})
    connected[0] = True
    binding._handle_connection_change()
    assert binding._cover_stop_owed

    hass.states.async_set("cover.blind", new_state, {"supported_features": 15})
    binding._handle_target_state_change(
        SimpleNamespace(
            data={
                "entity_id": "cover.blind",
                "new_state": hass.states.get("cover.blind"),
            }
        )
    )
    await hass.async_block_till_done()

    assert not binding._cover_stop_owed
    assert calls == ["stop_cover"]
    assert binding._owed_stop_unsub is None
    assert binding._owed_stop_expiry_unsub is None


@pytest.mark.parametrize(
    ("owed_tilt", "other_axis", "same_axis"),
    [
        (False, "open_cover_tilt", "open_cover"),
        (True, "open_cover", "open_cover_tilt"),
    ],
)
async def test_an_external_command_replaces_an_owed_stop_only_on_its_axis(
    hass, owed_tilt, other_axis, same_axis
) -> None:
    _fail_cover_stops(hass)
    binding = _live_cover_binding(hass, [True], tilt=owed_tilt)
    hass.states.async_set(
        "cover.blind", "opening", {"supported_features": _ALL_COVER_FEATURES}
    )
    unsubscribe = binding.async_attach()
    binding._send_cover_stop()
    await hass.async_block_till_done()
    assert binding._cover_stop_owed

    await hass.services.async_call(
        "cover", other_axis, {"entity_id": "cover.blind"}, blocking=True
    )
    await hass.async_block_till_done()
    assert binding._cover_stop_owed

    await hass.services.async_call(
        "cover", same_axis, {"entity_id": "cover.blind"}, blocking=True
    )
    await hass.async_block_till_done()
    assert not binding._cover_stop_owed
    unsubscribe()


@pytest.mark.parametrize(
    ("owed_tilt", "other_axis", "same_axis"),
    [
        (False, "open_cover_tilt", "open_cover"),
        (True, "open_cover", "open_cover_tilt"),
    ],
)
async def test_a_command_of_the_binding_replaces_an_owed_stop_only_on_its_axis(
    hass, owed_tilt, other_axis, same_axis
) -> None:
    _fail_cover_stops(hass)
    binding = _live_cover_binding(hass, [True], tilt=owed_tilt)
    hass.states.async_set(
        "cover.blind", "opening", {"supported_features": _ALL_COVER_FEATURES}
    )
    binding._send_cover_stop()
    await hass.async_block_till_done()
    assert binding._cover_stop_owed
    result = {"kind": "entity_action", "action": "x", "target": "cover.blind"}

    assert binding._call_entity("cover", other_axis, "cover.blind", result=result)
    await hass.async_block_till_done()
    assert binding._cover_stop_owed

    assert binding._call_entity("cover", same_axis, "cover.blind", result=result)
    await hass.async_block_till_done()
    assert not binding._cover_stop_owed


async def test_reconnect_during_a_stop_retries_after_the_failure(
    hass, monkeypatch
) -> None:
    connected = [False]
    first_started = asyncio.Event()
    fail_first = asyncio.Event()
    calls = []

    async def call_service(_registry, _domain, service, _data=None, **_kwargs):
        calls.append(service)
        if len(calls) == 1:
            first_started.set()
            await fail_first.wait()
            raise RuntimeError("Matter disconnected")

    monkeypatch.setattr(ServiceRegistry, "async_call", call_service)
    binding = _live_cover_binding(hass, connected)
    with _releasing(fail_first):
        binding._send_cover_stop()
        await _started(first_started)

        connected[0] = True
        binding._handle_connection_change()
        assert calls == ["stop_cover"]

        fail_first.set()
        await hass.async_block_till_done()

        assert calls == ["stop_cover", "stop_cover"]
        assert not binding._cover_stop_owed


async def test_a_movement_report_during_a_failed_stop_requests_one_retry(
    hass, monkeypatch
) -> None:
    connected = [True]
    first_started = asyncio.Event()
    fail_first = asyncio.Event()
    calls = []

    async def call_service(_registry, _domain, service, _data=None, **_kwargs):
        calls.append(service)
        if len(calls) == 1:
            first_started.set()
            await fail_first.wait()
        raise RuntimeError("Matter disconnected")

    monkeypatch.setattr(ServiceRegistry, "async_call", call_service)
    binding = _live_cover_binding(hass, connected)
    with _releasing(fail_first):
        try:
            binding._send_cover_stop()
            await _started(first_started)

            new_state = hass.states.get("cover.blind")
            binding._handle_target_state_change(
                SimpleNamespace(
                    data={"entity_id": "cover.blind", "new_state": new_state}
                )
            )
            assert binding._cover_stop_retry_pending

            fail_first.set()
            await hass.async_block_till_done()

            assert calls == ["stop_cover", "stop_cover"]
            assert binding._cover_stop_owed
            assert binding._cover_stop_retry_used

            binding._handle_target_state_change(
                SimpleNamespace(
                    data={"entity_id": "cover.blind", "new_state": new_state}
                )
            )
            await hass.async_block_till_done()
            assert calls == ["stop_cover", "stop_cover"]
        finally:
            binding._clear_owed_stop()

    assert not binding._cover_stop_owed
    assert binding._owed_stop_unsub is None
    assert binding._owed_stop_expiry_unsub is None
    await hass.async_block_till_done()
    assert calls == ["stop_cover", "stop_cover"]


async def test_a_stop_does_not_cancel_its_own_owed_stop(hass) -> None:
    connected = [True]
    binding = _live_cover_binding(hass, connected)
    owed_when_called = []

    async def stop_cover(_call) -> None:
        owed_when_called.append(binding._cover_stop_owed)

    hass.services.async_register("cover", "stop_cover", stop_cover)
    binding._send_cover_stop()
    await hass.async_block_till_done()

    assert owed_when_called == [True]
    assert not binding._cover_stop_owed


async def test_an_owed_stop_is_retried_once_per_reconnect(hass, monkeypatch) -> None:
    connected = [False]
    calls = []

    async def call_service(_registry, _domain, service, _data=None, **kwargs):
        assert kwargs["blocking"] is True
        calls.append(service)
        if len(calls) < 3:
            raise RuntimeError("Matter disconnected")

    monkeypatch.setattr(ServiceRegistry, "async_call", call_service)
    binding = _live_cover_binding(hass, connected)
    binding._send_cover_stop()
    await hass.async_block_till_done()

    for state in (True, False, True):
        connected[0] = state
        binding._handle_connection_change()
        await hass.async_block_till_done()

    assert calls == ["stop_cover"] * 3
    assert not binding._cover_stop_owed


async def test_a_newer_cover_command_cancels_an_owed_stop(hass, monkeypatch) -> None:
    connected = [False]
    calls = []

    async def call_service(_registry, _domain, service, _data=None, **_kwargs):
        calls.append(service)
        raise RuntimeError("Matter disconnected")

    monkeypatch.setattr(ServiceRegistry, "async_call", call_service)
    binding = _live_cover_binding(hass, connected)
    binding._send_cover_stop()
    await hass.async_block_till_done()
    assert binding._cover_stop_owed

    hass.bus.async_fire(
        binding_module.EVENT_CALL_SERVICE,
        {
            "domain": "cover",
            "service": "open_cover",
            "service_data": {"entity_id": "cover.blind"},
        },
    )
    await hass.async_block_till_done()

    connected[0] = True
    binding._handle_connection_change()
    await hass.async_block_till_done()

    assert calls == ["stop_cover"]
    assert not binding._cover_stop_owed


async def test_an_owed_stop_expires_and_cleans_up(hass, monkeypatch) -> None:
    connected = [False]
    calls = []

    async def call_service(_registry, _domain, service, _data=None, **_kwargs):
        calls.append(service)
        raise RuntimeError("Matter disconnected")

    monkeypatch.setattr(ServiceRegistry, "async_call", call_service)
    binding = _live_cover_binding(hass, connected)
    binding._send_cover_stop()
    await hass.async_block_till_done()
    assert binding._cover_stop_owed
    assert binding._owed_stop_unsub is not None

    binding._cover_stop_owed_at -= binding_module._COVER_WATCHDOG_SECONDS
    binding._owed_stop_expiry_unsub()
    binding._expire_owed_cover_stop(None)

    assert not binding._cover_stop_owed
    assert binding._owed_stop_unsub is None
    assert binding._owed_stop_expiry_unsub is None

    connected[0] = True
    binding._handle_connection_change()
    await hass.async_block_till_done()
    assert calls == ["stop_cover"]


@pytest.mark.parametrize("returns", ["open", "closed"])
def test_a_cover_back_at_rest_gets_no_owed_stop(monkeypatch, returns) -> None:
    binding, _, _ = _cover_button(monkeypatch, RAMP_DIRECTION_UP)
    binding._handle_dispatched_action(_button_action(101, 1, ACTION_HOLD))
    _cover_report(binding, "unavailable")
    binding._handle_dispatched_action(_button_action(101, 1, ACTION_RELEASE))

    _cover_report(binding, returns)
    _cover_report(binding, "opening")

    assert _cover_calls(binding) == ["open_cover"]


@pytest.mark.parametrize("interrupt", ["watchdog", "connection_change", "another_hold"])
def test_a_moving_cover_is_stopped_without_a_release(monkeypatch, interrupt) -> None:
    binding, _, _ = _cover_button(monkeypatch, RAMP_DIRECTION_UP)
    binding._handle_dispatched_action(_button_action(101, 1, ACTION_HOLD))

    if interrupt == "watchdog":
        binding._ramp_watchdog(None)
    elif interrupt == "connection_change":
        binding._handle_connection_change()
    else:
        binding._handle_dispatched_action(_button_action(101, 1, ACTION_HOLD))

    assert _cover_calls(binding)[:2] == ["open_cover", "stop_cover"]


def test_a_hold_ramps_at_the_configured_speed(monkeypatch) -> None:
    binding, _, _ = _binding(
        monkeypatch, **{CONF_RAMP_NOTCHES: 4, CONF_RAMP_INTERVAL: 0.5}
    )
    scheduled = Mock()
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_track_time_interval", scheduled
    )

    binding._handle_action(_action(ACTION_HOLD))
    binding._ramp_tick(None)

    assert scheduled.call_args.args[2] == timedelta(seconds=0.5)
    assert [call.args for call in binding._rotate_by.call_args_list] == [(4, True)] * 2


def test_without_the_settings_a_hold_ramps_as_before(monkeypatch) -> None:
    binding, _, _ = _binding(monkeypatch)

    assert binding._ramp_interval == timedelta(seconds=0.2)
    assert binding._ramp_notches == 1
    assert binding._ramp_mode == binding._mode == MODE_BRIGHTNESS


def test_a_wheel_hold_changes_its_own_property_and_hands_back(monkeypatch) -> None:
    """The dial turns the colour temperature, a hold dims the same light (#89)."""
    binding, _, _ = _binding(
        monkeypatch,
        **{CONF_MODE: MODE_COLOR_TEMP, CONF_RAMP_MODE: MODE_BRIGHTNESS},
    )
    seen: list[str] = []
    binding._rotate_by = Mock(side_effect=lambda *_: seen.append(binding._mode) or True)
    binding._tracked = 3000.0

    binding._handle_action(_action(ACTION_HOLD))
    assert binding._tracked is None, "a colour temperature is not a brightness"
    binding._ramp_tick(None)
    binding._tracked = 120.0
    binding._handle_action(_action(ACTION_RELEASE))

    assert seen == [MODE_BRIGHTNESS, MODE_BRIGHTNESS]
    assert binding._mode == MODE_COLOR_TEMP
    assert binding._tracked is None
    assert binding._mode_target_valid


@pytest.mark.parametrize(
    "interrupt", [ACTION_ROTATE, ACTION_PRESS, "watchdog", "connection"]
)
def test_every_end_of_a_hold_restores_the_rotation_mode(monkeypatch, interrupt) -> None:
    binding, _, _ = _binding(
        monkeypatch,
        **{CONF_MODE: MODE_COLOR_TEMP, CONF_RAMP_MODE: MODE_BRIGHTNESS},
    )
    binding._rotate = Mock()
    binding._single_press = Mock()
    binding._handle_action(_action(ACTION_HOLD))
    assert binding._mode == MODE_BRIGHTNESS

    if interrupt == "watchdog":
        binding._ramp_watchdog(None)
    elif interrupt == "connection":
        binding._handle_connection_change()
    else:
        binding._handle_action(_action(interrupt, presses=1))

    assert binding._mode == MODE_COLOR_TEMP
    assert not binding._ramp_active


def test_a_button_hold_takes_the_configured_property(monkeypatch) -> None:
    binding, _, _ = _button_binding(
        monkeypatch,
        node_id=101,
        endpoint_id=1,
        target="light.shared",
        **{
            CONF_HOLD_ACTION: HOLD_RAMP,
            CONF_HOLD_TARGET: "light.shared",
            CONF_RAMP_MODE: MODE_COLOR_TEMP,
        },
    )

    assert binding._mode == binding._ramp_mode == MODE_COLOR_TEMP
    assert binding._mode_target_valid


@pytest.mark.parametrize(
    ("features", "moves"),
    # Without STOP, or without OPEN for the upward hold, it is stepped instead.
    [(15, True), (7, False), (4 | 8, False)],
)
def test_a_wheel_hold_moves_a_cover_that_can_stop(monkeypatch, features, moves) -> None:
    """A cover that cannot move the held way and stop keeps being stepped."""
    binding, _, _ = _binding(
        monkeypatch, **{CONF_MODE: MODE_COVER, CONF_TARGET: "cover.blind"}
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="open",
        attributes={"current_position": 50, "supported_features": features},
    )

    binding._handle_action(_action(ACTION_HOLD))
    binding._handle_action(_action(ACTION_RELEASE))

    assert _cover_calls(binding) == (["open_cover", "stop_cover"] if moves else [])
    assert binding._rotate_by.called is not moves
    assert not binding._ramp_active


def test_release_stops_ramp_and_changes_next_direction(monkeypatch) -> None:
    binding, interval_unsub, watchdog_unsub = _binding(monkeypatch)
    binding._start_ramp()
    binding._handle_action(_action(ACTION_RELEASE))
    interval_unsub.assert_called_once()
    watchdog_unsub.assert_called_once()
    assert binding._ramp_up is False


def test_watchdog_stops_ramp_without_changing_direction(monkeypatch) -> None:
    binding, interval_unsub, watchdog_unsub = _binding(monkeypatch)
    binding._start_ramp()
    binding._ramp_watchdog(None)
    interval_unsub.assert_called_once()
    watchdog_unsub.assert_not_called()
    assert binding._ramp_up is True


def _hold_binding(monkeypatch, brightness, **settings):
    binding, _, _ = _binding(monkeypatch, **settings)
    binding._rotate_by = LightBinding._rotate_by.__get__(binding)
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on" if brightness else "off", attributes={"brightness": brightness}
    )
    return binding


def _sent_brightness(binding) -> list[int]:
    return [
        call.args[2]["brightness"]
        for call in binding.hass.services.async_call.call_args_list
    ]


@pytest.mark.parametrize("brightness", [255, 0])
def test_an_alternating_hold_leaves_the_end_it_starts_at(
    monkeypatch, brightness
) -> None:
    """Issue #89: a light at full brightness ignored the first hold."""
    binding = _hold_binding(monkeypatch, brightness)
    binding._ramp_up = brightness == 255

    binding._handle_action(_action(ACTION_HOLD))

    (sent,) = _sent_brightness(binding)
    assert sent < 255 if brightness else sent > 0
    assert binding._ramp_unsub is not None

    # The next hold goes back, as after any other hold.
    binding._handle_action(_action(ACTION_RELEASE))
    assert binding._ramp_up is (brightness == 255)


@pytest.mark.parametrize(
    ("direction", "brightness"), [(RAMP_DIRECTION_UP, 255), (RAMP_DIRECTION_DOWN, 0)]
)
def test_a_fixed_hold_stays_at_its_end(monkeypatch, direction, brightness) -> None:
    binding = _hold_binding(monkeypatch, brightness, **{CONF_RAMP_DIRECTION: direction})

    binding._handle_action(_action(ACTION_HOLD))

    binding.hass.services.async_call.assert_not_called()


def test_a_hold_that_moved_never_turns_around(monkeypatch) -> None:
    binding = _hold_binding(monkeypatch, 250)

    binding._handle_action(_action(ACTION_HOLD))
    for _tick in range(3):
        binding._ramp_tick(None)

    assert _sent_brightness(binding) == [255]


async def test_a_hold_queued_behind_the_switch_off_never_turns_around(hass) -> None:
    """The first step waits for the switch and still counts as movement."""
    hass.states.async_set("light.lab", "on", {"brightness": 250})
    hass.states.async_set("switch.adaptive", "on")
    sent: list[int] = []

    async def light_on(call) -> None:
        sent.append(call.data["brightness"])

    async def switch_off(_call) -> None:
        await asyncio.sleep(0)
        hass.states.async_set("switch.adaptive", "off")

    hass.services.async_register("light", "turn_on", light_on)
    hass.services.async_register("switch", "turn_off", switch_off)
    binding = LightBinding(
        hass,
        {
            CONF_NODE_ID: 1,
            CONF_CHANNEL: 1,
            CONF_TARGET: "light.lab",
            CONF_HOLD_ACTION: HOLD_RAMP,
            CONF_ROTATE_OFF_SWITCH: "switch.adaptive",
        },
    )

    binding._handle_action(_action(ACTION_HOLD))
    await hass.async_block_till_done()
    binding._ramp_tick(None)
    await hass.async_block_till_done()
    binding._stop_ramp(change_direction=False)

    assert sent == [255]


@pytest.mark.parametrize(
    ("settings", "sent"),
    [
        ({CONF_TRANSITION: 0}, None),
        ({CONF_TRANSITION: 0, CONF_FIRST_NOTCH_TRANSITION: 0.3}, 0.3),
        # The 0 keeps the first notch immediate on a light with a default fade.
        ({CONF_TRANSITION: 0.4}, 0.0),
    ],
)
@pytest.mark.parametrize("mode", [MODE_BRIGHTNESS, MODE_COLOR_TEMP, MODE_COLOR])
def test_a_binding_without_fades_names_no_transition(
    monkeypatch, mode, settings, sent
) -> None:
    """Issue #99: some dimmers ignore a brightness that comes with transition 0."""
    binding, _, _ = _binding(monkeypatch, **{CONF_MODE: mode, **settings})
    binding._rotate_by = LightBinding._rotate_by.__get__(binding)
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on",
        attributes={
            "brightness": 128,
            "color_temp_kelvin": 3000,
            "hs_color": (30, 100),
        },
    )

    binding._rotate_by(1, True)

    payload = binding.hass.services.async_call.call_args.args[2]
    assert payload.get("transition") == sent
    assert ("transition" in payload) is (sent is not None)


def test_ramp_already_at_limit_waits_only_for_release_safety(monkeypatch) -> None:
    binding, interval_unsub, watchdog_unsub = _binding(
        monkeypatch, **{CONF_RAMP_DIRECTION: RAMP_DIRECTION_UP}
    )
    binding._rotate_by = LightBinding._rotate_by.__get__(binding)
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on",
        attributes={"brightness": 255},
    )

    binding._handle_action(_action(ACTION_HOLD))

    assert binding._ramp_unsub is None
    assert binding._ramp_action is not None
    interval_unsub.assert_not_called()
    watchdog_unsub.assert_not_called()

    binding._handle_action(_action(ACTION_RELEASE))

    watchdog_unsub.assert_called_once()
    assert binding._ramp_action is None


def test_ramp_pauses_recurring_ticks_when_it_reaches_limit(monkeypatch) -> None:
    binding, interval_unsub, watchdog_unsub = _binding(monkeypatch)
    binding._rotate_by = LightBinding._rotate_by.__get__(binding)
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on",
        attributes={"brightness": 250},
    )

    binding._handle_action(_action(ACTION_HOLD))
    assert binding._ramp_unsub is not None

    binding._ramp_tick(None)

    interval_unsub.assert_called_once()
    assert binding._ramp_unsub is None
    assert binding._ramp_action is not None

    binding._handle_action(_action(ACTION_RELEASE))

    watchdog_unsub.assert_called_once()
    assert binding._ramp_action is None
    assert binding._ramp_up is False


def test_new_gesture_and_connection_change_stop_ramp(monkeypatch) -> None:
    binding, interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    binding._start_ramp()
    binding._handle_action(_action(ACTION_PRESS, presses=2))
    interval_unsub.assert_called_once()

    binding._start_ramp()
    binding._handle_connection_change()
    assert interval_unsub.call_count == 2


def test_fast_press_stops_ramp_paused_at_limit(monkeypatch) -> None:
    binding, interval_unsub, watchdog_unsub = _binding(
        monkeypatch, **{CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_FAST}
    )
    binding._single_press = Mock()
    binding._start_ramp()
    binding._pause_ramp_at_limit()

    assert binding._ramp_active is True
    assert binding._ramp_unsub is None

    binding._handle_raw_button("short_release")

    interval_unsub.assert_called_once()
    watchdog_unsub.assert_called_once()
    binding._single_press.assert_called_once()
    assert binding._ramp_active is False
    assert binding._ramp_action is None


@pytest.mark.parametrize("presses", [1, 2, 3])
def test_fast_single_press_runs_once_and_suppresses_completion(
    monkeypatch, presses: int
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_FAST}
    )
    binding._single_press = Mock()

    binding._handle_raw_button("short_release")
    binding._handle_raw_button("short_release")
    binding._handle_action(_action(ACTION_PRESS, presses=presses))

    binding._single_press.assert_called_once()

    binding._handle_raw_button("short_release")
    assert binding._single_press.call_count == 2


def test_a_fast_press_right_after_an_overflowed_one_runs(monkeypatch) -> None:
    """MultiPressComplete(0) brings no press action, yet it ends the gesture."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_FAST}
    )
    binding._single_press = Mock()

    for _ in range(3):
        binding._handle_raw_button("initial_press")
        binding._handle_raw_button("short_release")
    binding._handle_raw_button("multi_press_complete")
    binding._single_press.assert_called_once()

    binding._handle_raw_button("initial_press")
    binding._handle_raw_button("short_release")
    binding._handle_raw_button("multi_press_complete")
    binding._handle_action(_action(ACTION_PRESS, presses=1))
    assert binding._single_press.call_count == 2


def test_instant_single_press_runs_on_initial_press_exactly_once(
    monkeypatch,
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch,
        **{
            CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_INSTANT,
            CONF_HOLD_ACTION: HOLD_NONE,
        },
    )
    binding._single_press = Mock()

    binding._handle_raw_button("initial_press")
    binding._handle_raw_button("short_release")
    binding._handle_action(_action(ACTION_PRESS, presses=1))

    binding._single_press.assert_called_once()


def test_instant_press_guard_recovers_on_later_gesture(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch,
        **{
            CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_INSTANT,
            CONF_HOLD_ACTION: HOLD_NONE,
        },
    )
    binding._single_press = Mock()
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic",
        _monotonic_values(1.0, 1.0, 4.0, 4.0),
    )

    binding._handle_raw_button("initial_press")
    binding._handle_raw_button("initial_press")

    assert binding._single_press.call_count == 2


def test_ambiguous_stored_instant_policy_falls_back_to_completion(
    monkeypatch,
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch,
        **{
            CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_INSTANT,
            CONF_HOLD_ACTION: HOLD_RAMP,
        },
    )
    binding._single_press = Mock()

    binding._handle_raw_button("initial_press")
    binding._handle_action(_action(ACTION_PRESS, presses=1))

    binding._single_press.assert_called_once()


def test_explicit_multi_press_response_waits_for_completion(
    monkeypatch,
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch,
        **{
            CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_MULTI_PRESS,
            CONF_DOUBLE_TARGET: "switch.double",
        },
    )
    binding._single_press = Mock()
    binding._press_target = Mock()

    binding._handle_raw_button("short_release")
    binding._handle_action(_action(ACTION_PRESS, presses=2))

    binding._single_press.assert_not_called()
    binding._press_target.assert_called_once_with(
        "double_press", "switch.double", "toggle"
    )


def test_missing_response_policy_preserves_completion_aware_behavior(
    monkeypatch,
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    binding._single_press = Mock()

    binding._handle_raw_button("short_release")
    binding._handle_action(_action(ACTION_PRESS, presses=1))

    binding._single_press.assert_called_once()


def test_connection_change_clears_fast_press_guard(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_FAST}
    )
    binding._single_press = Mock()

    binding._handle_raw_button("short_release")
    binding._handle_connection_change()
    binding._handle_raw_button("short_release")

    assert binding._single_press.call_count == 2


def test_lost_completion_guard_recovers_on_later_gesture(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_FAST}
    )
    binding._single_press = Mock()
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic",
        _monotonic_values(1.0, 1.0, 4.0, 4.1, 4.1),
    )

    binding._handle_raw_button("short_release")
    binding._handle_raw_button("initial_press")
    binding._handle_raw_button("short_release")

    assert binding._single_press.call_count == 2


def test_fast_press_debug_trace_records_latency_without_identifiers(
    monkeypatch, caplog
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_FAST}
    )
    now = [10.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    caplog.set_level(logging.DEBUG, logger="custom_components.ikea_bilresa.binding")

    binding._handle_raw_button("short_release")
    now[0] = 10.08
    binding._handle_target_state_change(
        SimpleNamespace(data={"new_state": SimpleNamespace(state="on")})
    )
    now[0] = 10.25
    binding._handle_action(_action(ACTION_PRESS, presses=1))

    messages = [record.getMessage() for record in caplog.records]
    assert any("stage=short_release elapsed_ms=0.0" in msg for msg in messages)
    assert any("stage=service_dispatch elapsed_ms=0.0" in msg for msg in messages)
    assert any("stage=target_state_change elapsed_ms=80.0" in msg for msg in messages)
    assert any(
        "stage=multi_press_complete elapsed_ms=250.0 presses=1" in msg
        for msg in messages
    )
    assert all("light.test" not in msg and "101" not in msg for msg in messages)


def test_hold_sequence_never_runs_fast_single_press(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_FAST}
    )
    binding._single_press = Mock()

    binding._handle_raw_button("initial_press")
    binding._handle_raw_button("long_press")
    binding._handle_raw_button("long_release")

    binding._single_press.assert_not_called()


def test_unload_clears_guard_and_unsubscribes_raw_signal(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_BUTTON_RESPONSE: BUTTON_RESPONSE_FAST}
    )
    unsubscribers = [Mock(), Mock(), Mock(), Mock()]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_dispatcher_connect",
        Mock(side_effect=unsubscribers),
    )

    unsubscribe = binding.async_attach()
    binding._handle_raw_button("short_release")
    unsubscribe()

    assert binding._fast_press_started is None
    for signal_unsubscribe in unsubscribers:
        signal_unsubscribe.assert_called_once()


@pytest.mark.parametrize(
    "method_name",
    [
        "_rotate_brightness",
        "_rotate_color_temp",
        "_rotate_color",
        "_rotate_volume",
        "_rotate_cover",
        "_rotate_temperature",
        "_rotate_fan",
        "_rotate_number",
    ],
)
@pytest.mark.parametrize("unavailable_state", [None, "unknown", "unavailable"])
def test_rotation_modes_do_not_call_services_for_unavailable_target(
    monkeypatch, method_name: str, unavailable_state: str | None
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    state = (
        None
        if unavailable_state is None
        else SimpleNamespace(state=unavailable_state, attributes={})
    )
    binding.hass.states.get.return_value = state

    getattr(binding, method_name)(1, True)

    binding.hass.async_create_task.assert_not_called()


@pytest.mark.parametrize(
    ("method_name", "up", "state_name", "attributes"),
    [
        ("_rotate_brightness", True, "on", {"brightness": 255}),
        ("_rotate_brightness", False, "on", {"brightness": 3}),
        (
            "_rotate_color_temp",
            True,
            "on",
            {
                "color_temp_kelvin": 6500,
                "min_color_temp_kelvin": 2700,
                "max_color_temp_kelvin": 6500,
            },
        ),
        (
            "_rotate_color_temp",
            False,
            "on",
            {
                "color_temp_kelvin": 2700,
                "min_color_temp_kelvin": 2700,
                "max_color_temp_kelvin": 6500,
            },
        ),
        ("_rotate_volume", True, "on", {"volume_level": 1.0}),
        ("_rotate_volume", False, "on", {"volume_level": 0.0}),
        ("_rotate_cover", True, "open", {"current_position": 100}),
        ("_rotate_cover", False, "closed", {"current_position": 0}),
        (
            "_rotate_temperature",
            True,
            "heat",
            {
                "temperature": 35.0,
                "min_temp": 7.0,
                "max_temp": 35.0,
                "target_temp_step": 0.5,
            },
        ),
        (
            "_rotate_temperature",
            False,
            "heat",
            {
                "temperature": 7.0,
                "min_temp": 7.0,
                "max_temp": 35.0,
                "target_temp_step": 0.5,
            },
        ),
        ("_rotate_fan", True, "on", {"percentage": 100}),
        ("_rotate_fan", False, "off", {"percentage": 0}),
        (
            "_rotate_number",
            True,
            "100",
            {"min": 0.0, "max": 100.0, "step": 1.0},
        ),
        (
            "_rotate_number",
            False,
            "0",
            {"min": 0.0, "max": 100.0, "step": 1.0},
        ),
    ],
)
def test_bounded_rotation_does_not_repeat_service_at_limit(
    monkeypatch,
    method_name: str,
    up: bool,
    state_name: str,
    attributes: dict,
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    updates = []
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_dispatcher_send",
        lambda _hass, _signal, payload: updates.append(payload),
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state=state_name,
        attributes=attributes,
    )
    binding._active_action = _action(ACTION_ROTATE)

    getattr(binding, method_name)(1, up)

    binding.hass.services.async_call.assert_not_called()
    binding.hass.async_create_task.assert_not_called()
    assert updates[-1]["dispatch_status"] == "completed"
    assert updates[-1]["reason"] == "target_unchanged"
    assert updates[-1]["result"]["before"] == updates[-1]["result"]["after"]


def test_color_rotation_still_wraps_instead_of_stopping_at_hue_boundary(
    monkeypatch,
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on",
        attributes={"hs_color": (359.0, 80.0)},
    )

    binding._rotate_color(1, True)

    payload = binding.hass.services.async_call.call_args.args[2]
    assert payload["hs_color"] == [9.8, 80.0]


def test_unavailable_ramp_stops_without_recurring_commands(monkeypatch) -> None:
    binding, interval_unsub, watchdog_unsub = _binding(monkeypatch)
    binding._rotate_by = LightBinding._rotate_by.__get__(binding)
    binding._start_ramp()
    assert binding._ramp_unsub is not None

    binding.hass.states.get.return_value = SimpleNamespace(
        state="unavailable", attributes={}
    )
    binding._ramp_tick(None)

    interval_unsub.assert_called_once()
    watchdog_unsub.assert_called_once()
    binding.hass.async_create_task.reset_mock()
    binding._ramp_tick(None)
    binding.hass.async_create_task.assert_not_called()


def test_recovery_resynchronizes_from_real_target_state(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    unavailable = SimpleNamespace(state="unavailable", attributes={})
    recovered = SimpleNamespace(state="on", attributes={"brightness": 51})
    binding.hass.states.get.side_effect = [unavailable, recovered]
    binding._tracked = 220

    assert binding._available_state("light.test") is None
    assert binding._available_state("light.test") is recovered
    assert binding._tracked is None


def test_button_action_skips_unavailable_target_and_recovers(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    binding.hass.states.get.return_value = SimpleNamespace(
        state="unknown", attributes={}
    )

    binding._single_press()
    binding._single_press()
    binding.hass.async_create_task.assert_not_called()

    binding.hass.states.get.return_value = SimpleNamespace(state="on", attributes={})
    binding._single_press()
    binding.hass.async_create_task.assert_called_once()


def test_legacy_incompatible_mode_target_fails_closed(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_MODE: MODE_VOLUME}
    )
    binding._rotate_by = LightBinding._rotate_by.__get__(binding)

    binding._rotate_by(1, True)
    binding._start_ramp()

    binding.hass.async_create_task.assert_not_called()
    assert binding._ramp_unsub is None


def test_trailing_rotation_from_pre_button_gesture_is_suppressed(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    binding._handle_raw_input("scroll_up", "initial_press")
    binding._handle_raw_input("button", "initial_press")
    binding._hold_off_rotation()

    binding._rotate(_action("rotate"))

    binding._rotate_by.assert_not_called()


def test_deliberate_new_rotation_after_button_is_not_suppressed(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    binding._handle_raw_input("scroll_up", "initial_press")
    binding._handle_raw_input("button", "initial_press")
    binding._hold_off_rotation()
    binding._handle_raw_input("scroll_up", "initial_press")

    binding._rotate(_action("rotate"))

    binding._rotate_by.assert_called_once()


def test_missing_gesture_boundary_expires(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic",
        _monotonic_values(1.0, 4.0),
    )
    binding._handle_raw_input("button", "initial_press")
    binding._hold_off_rotation()

    binding._rotate(_action("rotate"))

    binding._rotate_by.assert_called_once()


def test_velocity_acceleration_uses_elapsed_time_not_first_batch_size(
    monkeypatch,
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_ACCELERATION: 100}
    )
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic",
        _monotonic_values(0.0, 1.0),
    )

    assert binding._accelerate(20, DIRECTION_UP) == 20
    assert binding._accelerate(6, DIRECTION_UP) == 12


def test_velocity_acceleration_resets_after_idle_and_direction_change(
    monkeypatch,
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_ACCELERATION: 100}
    )
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic",
        _monotonic_values(0.0, 1.0, 3.0, 3.5),
    )

    assert binding._accelerate(6, DIRECTION_UP) == 6
    assert binding._accelerate(6, DIRECTION_UP) == 12
    assert binding._accelerate(6, DIRECTION_UP) == 6
    assert binding._accelerate(6, DIRECTION_DOWN) == 6


def test_disabled_acceleration_preserves_every_delta(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_ACCELERATION: 0}
    )

    assert [binding._accelerate(n, DIRECTION_UP) for n in (1, 3, 8)] == [1, 3, 8]


def test_velocity_resets_on_gesture_completion_and_reconnect(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_ACCELERATION: 100}
    )
    accelerator = binding._accelerator
    accelerator._samples.extend([(1.0, 2), (2.0, 4)])
    accelerator._direction = DIRECTION_UP

    binding._handle_raw_input("scroll_up", "multi_press_complete")
    assert binding._reset_velocity_after_rotate is True
    binding._handle_connection_change()

    assert not accelerator._samples
    assert accelerator._direction is None


def test_rotate_up_from_off_uses_predictable_configured_floor(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    binding._rotate_by = LightBinding._rotate_by.__get__(binding)
    binding.hass.states.get.return_value = SimpleNamespace(state="off", attributes={})

    binding._rotate_brightness(1, True)

    payload = binding.hass.services.async_call.call_args.args[2]
    assert payload["brightness"] == 8


def test_brightness_reports_calculated_result_before_dispatch(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    updates = []
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_dispatcher_send",
        lambda _hass, _signal, payload: updates.append(payload),
    )
    action = _action(ACTION_ROTATE)
    action.direction = DIRECTION_UP
    action.notches = 1
    binding._active_action = action

    binding._rotate_brightness(1, True)

    pending = updates[-1]
    assert pending["action_id"] == action.action_id
    assert pending["dispatch_status"] == "pending"
    assert pending["result"] == {
        "kind": "brightness",
        "before": 50,
        "after": 53,
        "unit": "%",
    }


@pytest.mark.asyncio
async def test_service_dispatch_reports_acceptance_for_exact_action(
    monkeypatch,
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    updates = []
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_dispatcher_send",
        lambda _hass, _signal, payload: updates.append(payload),
    )
    action = _action(ACTION_PRESS, presses=1)

    async def accepted():
        return None

    await binding._async_dispatch_service(
        "homeassistant",
        "toggle",
        accepted(),
        result={"kind": "entity_action"},
        action=action,
    )

    assert updates[-1]["action_id"] == action.action_id
    assert updates[-1]["dispatch_status"] == "accepted"
    assert updates[-1]["dispatched"] is True


def test_external_state_change_invalidates_tracked_target(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    binding._tracked = 220
    binding._command_authoritative_until = 1.0
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: 2.0
    )
    event = SimpleNamespace(
        data={"new_state": SimpleNamespace(state="on", attributes={"brightness": 40})}
    )

    binding._handle_target_state_change(event)

    assert binding._tracked is None


@pytest.mark.parametrize("now", [0.01, 0.25, 0.99])
def test_initial_state_read_grants_no_command_authority(monkeypatch, now) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now
    )
    assert binding._resync(180, 0) == 180
    binding._handle_target_state_change(
        SimpleNamespace(
            data={
                "new_state": SimpleNamespace(state="on", attributes={"brightness": 80})
            }
        )
    )
    assert binding._resync(80, 0) == 80
    binding.hass.services.async_call.assert_not_called()


def test_own_transition_echo_does_not_rebase_tracking(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    binding._tracked = 220
    binding._command_authoritative_until = 3.0
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: 2.0
    )
    event = SimpleNamespace(
        data={"new_state": SimpleNamespace(state="on", attributes={"brightness": 100})}
    )

    binding._handle_target_state_change(event)

    assert binding._tracked == 220


def test_delayed_zero_transition_echo_does_not_drop_active_gesture_steps(
    monkeypatch,
) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TRANSITION: 0.0}
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )
    binding._handle_raw_input("scroll_down", "initial_press", 2)

    binding._rotate_brightness(1, False)
    now[0] = 0.2
    binding._rotate_brightness(2, False)

    # Shelly may acknowledge an older absolute target after the fixed
    # zero-transition echo margin while the Matter gesture is still active.
    now[0] = 0.6
    stale_echo = SimpleNamespace(state="on", attributes={"brightness": 247})
    binding.hass.states.get.return_value = stale_echo
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": stale_echo}))

    now[0] = 0.7
    binding._rotate_brightness(1, False)

    assert binding.hass.services.async_call.call_args.args[2]["brightness"] == 224


def test_scroll_tracking_survives_overlapping_direction_boundaries(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._tracked = 180
    binding._command_authoritative_until = 0.25

    binding._handle_raw_input("scroll_up", "initial_press", 1)
    now[0] = 0.4
    binding._handle_raw_input("scroll_down", "initial_press", 2)
    binding._handle_raw_input("scroll_up", "multi_press_complete", 1)
    binding._handle_target_state_change(
        SimpleNamespace(
            data={
                "new_state": SimpleNamespace(state="on", attributes={"brightness": 80})
            }
        )
    )

    assert binding._tracked == 180

    now[0] = 0.8
    binding._handle_raw_input("scroll_down", "multi_press_complete", 2)
    binding._handle_target_state_change(
        SimpleNamespace(
            data={
                "new_state": SimpleNamespace(state="on", attributes={"brightness": 80})
            }
        )
    )

    # A completion ends one Matter gesture, not necessarily the physical
    # rotation, so the grace window still owns the calculated target.
    assert binding._tracked == 180

    now[0] = 2.0
    binding._handle_target_state_change(
        SimpleNamespace(
            data={
                "new_state": SimpleNamespace(state="on", attributes={"brightness": 80})
            }
        )
    )

    assert binding._tracked is None


def _smoothing_binding(monkeypatch, **overrides):
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch,
        **{CONF_TRANSITION: 0.4, CONF_STEP: 3, CONF_ACCELERATION: 0, **overrides},
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 128}
    )
    return binding


def _dispatched_transition(binding) -> float:
    return binding.hass.services.async_call.call_args.args[2]["transition"]


def test_a_single_notch_is_never_smoothed(monkeypatch) -> None:
    """The eager first notch must stay immediate at any configured value."""
    binding = _smoothing_binding(monkeypatch)

    binding._rotate_brightness(1, up=True)

    assert _dispatched_transition(binding) == 0.0


@pytest.mark.parametrize(
    ("transition", "notches", "expected"),
    [
        (0.4, 1, 0.3),
        (0.0, 1, 0.3),
        # A larger first batch keeps its longer share and never gets a shorter one.
        (1.4, _SMOOTHING_FULL_BATCH, 1.4),
        (0.4, 2, 0.3),
    ],
)
def test_the_first_batch_fades_as_long_as_the_binding_asks(
    monkeypatch, transition, notches, expected
) -> None:
    binding = _smoothing_binding(
        monkeypatch,
        **{CONF_TRANSITION: transition, CONF_FIRST_NOTCH_TRANSITION: 0.3},
    )

    binding._rotate_brightness(notches, up=True)

    assert _dispatched_transition(binding) == pytest.approx(expected)


def test_a_first_notch_fade_leaves_a_hold_ramp_alone(monkeypatch) -> None:
    binding = _smoothing_binding(monkeypatch, **{CONF_FIRST_NOTCH_TRANSITION: 0.3})
    del binding._rotate_by

    binding._start_ramp()

    assert _dispatched_transition(binding) == 0.0


async def test_rotation_waits_for_switch_off_completion(hass) -> None:
    hass.states.async_set("switch.adaptive", "on")
    hass.states.async_set("light.test", "on", {"brightness": 128})
    switch_started = asyncio.Event()
    finish_switch = asyncio.Event()
    calls = []

    async def turn_off(_call) -> None:
        calls.append("switch-start")
        switch_started.set()
        await finish_switch.wait()
        hass.states.async_set("switch.adaptive", "off")
        calls.append("switch-done")

    async def turn_on(_call) -> None:
        calls.append("value")

    hass.services.async_register("switch", "turn_off", turn_off)
    hass.services.async_register("light", "turn_on", turn_on)
    binding = LightBinding(
        hass,
        {
            CONF_NODE_ID: 101,
            CONF_CHANNEL: 1,
            CONF_TARGET: "light.test",
            CONF_ROTATE_OFF_SWITCH: "switch.adaptive",
        },
    )

    with _releasing(finish_switch):
        binding._min_command_interval = 0.0  # every batch dispatches at once
        assert binding._rotate_by(1, True)
        await _started(switch_started)
        assert calls == ["switch-start"]

        assert binding._rotate_by(1, True)
        assert calls == ["switch-start"]
        finish_switch.set()
        await hass.async_block_till_done()
        assert calls == ["switch-start", "switch-done", "value", "value"]

        assert binding._rotate_by(1, True)
        await hass.async_block_till_done()
        assert calls == ["switch-start", "switch-done", "value", "value", "value"]


async def test_switch_failure_skips_queued_rotation(hass) -> None:
    hass.states.async_set("switch.adaptive", "on")
    hass.states.async_set("light.test", "on", {"brightness": 128})
    calls = []

    async def turn_off(_call) -> None:
        calls.append("switch")
        raise RuntimeError("switch service failed")

    async def turn_on(_call) -> None:
        calls.append("value")

    hass.services.async_register("switch", "turn_off", turn_off)
    hass.services.async_register("light", "turn_on", turn_on)
    binding = LightBinding(
        hass,
        {
            CONF_NODE_ID: 101,
            CONF_CHANNEL: 1,
            CONF_TARGET: "light.test",
            CONF_ROTATE_OFF_SWITCH: "switch.adaptive",
        },
    )

    binding._rotate_by(1, True)
    await hass.async_block_till_done()

    assert calls == ["switch"]
    assert binding._switch_pending_rotations == []
    assert binding._switch_off_task is None


async def test_release_cancels_a_ramp_waiting_for_switch_off(hass) -> None:
    hass.states.async_set("switch.adaptive", "on")
    hass.states.async_set("light.test", "on", {"brightness": 128})
    finish_switch = asyncio.Event()
    switch_started = asyncio.Event()
    calls = []

    async def turn_off(_call) -> None:
        calls.append("switch")
        switch_started.set()
        await finish_switch.wait()
        hass.states.async_set("switch.adaptive", "off")

    async def turn_on(_call) -> None:
        calls.append("value")

    hass.services.async_register("switch", "turn_off", turn_off)
    hass.services.async_register("light", "turn_on", turn_on)
    binding = LightBinding(
        hass,
        {
            CONF_NODE_ID: 101,
            CONF_CHANNEL: 1,
            CONF_TARGET: "light.test",
            CONF_HOLD_ACTION: HOLD_RAMP,
            CONF_ROTATE_OFF_SWITCH: "switch.adaptive",
        },
    )

    with _releasing(finish_switch):
        binding._handle_action(_action(ACTION_HOLD))
        await _started(switch_started)
        binding._handle_action(_action(ACTION_RELEASE))
        finish_switch.set()
        await hass.async_block_till_done()

        assert calls == ["switch"]
        assert not binding._ramp_active
        assert binding._switch_pending_rotations == []


async def _suspended_switch_binding(hass):
    hass.states.async_set("switch.adaptive", "on")
    hass.states.async_set("light.test", "on", {"brightness": 128})
    started = asyncio.Event()
    finish = asyncio.Event()
    calls = []

    async def turn_off(_call) -> None:
        calls.append("switch")
        started.set()
        await finish.wait()
        hass.states.async_set("switch.adaptive", "off")

    async def turn_on(_call) -> None:
        calls.append("value")

    hass.services.async_register("switch", "turn_off", turn_off)
    hass.services.async_register("light", "turn_on", turn_on)
    binding = LightBinding(
        hass,
        {
            CONF_NODE_ID: 101,
            CONF_CHANNEL: 1,
            CONF_TARGET: "light.test",
            CONF_ROTATE_OFF_SWITCH: "switch.adaptive",
        },
    )
    binding._min_command_interval = 0.0
    assert binding._rotate_by(1, True)
    await _started(started)
    return binding, finish, calls


async def test_a_press_discards_rotations_waiting_for_the_switch(hass) -> None:
    binding, finish, calls = await _suspended_switch_binding(hass)

    with _releasing(finish):
        binding._invalidate_tracking("press_changed_target")
        assert binding._switch_pending_rotations == []
    await hass.async_block_till_done()

    assert calls == ["switch"]
    assert binding._switch_off_task is None


async def test_unload_cancels_the_task_waiting_for_the_switch(hass) -> None:
    binding, finish, calls = await _suspended_switch_binding(hass)

    with _releasing(finish):
        binding._stop_sequences()
        await asyncio.wait_for(hass.async_block_till_done(), 2)

    assert calls == ["switch"]
    assert binding._switch_off_task is None
    assert binding._switch_pending_rotations == []


async def test_a_rate_limited_value_waits_for_the_switch_off_to_finish(hass) -> None:
    hass.states.async_set("switch.adaptive", "off")
    hass.states.async_set("light.test", "on", {"brightness": 128})
    switch_started = asyncio.Event()
    finish_switch = asyncio.Event()
    calls: list[tuple[str, int | None]] = []

    async def turn_off(_call) -> None:
        calls.append(("switch-start", None))
        switch_started.set()
        await finish_switch.wait()
        hass.states.async_set("switch.adaptive", "off")
        calls.append(("switch-done", None))

    async def turn_on(call) -> None:
        calls.append(("value", call.data["brightness"]))

    hass.services.async_register("switch", "turn_off", turn_off)
    hass.services.async_register("light", "turn_on", turn_on)
    binding = LightBinding(
        hass,
        {
            CONF_NODE_ID: 101,
            CONF_CHANNEL: 1,
            CONF_TARGET: "light.test",
            CONF_ROTATE_OFF_SWITCH: "switch.adaptive",
        },
    )
    binding._min_command_interval = 0.2
    binding._step = 4  # 4 % of 255 is 10.2 per notch, from the brightness 128

    with _releasing(finish_switch):
        assert binding._rotate_by(1, True)  # sent at once
        assert binding._rotate_by(1, True)  # waits for the interval
        assert binding._pending_command is not None
        await hass.async_block_till_done()
        sent_before = [call for call in calls if call[0] == "value"]
        assert len(sent_before) == 1

        hass.states.async_set("switch.adaptive", "on")
        assert binding._rotate_by(1, True)
        await _started(switch_started)
        # The timer of the queued value runs out while the switch is still
        # turning off: the value is kept and not sent early.
        assert binding._pending_unsub is not None
        await _fire_timers(hass, settle=False)
        assert binding._pending_unsub is None
        assert binding._pending_command is not None
        assert [call[0] for call in calls] == ["value", "switch-start"]

        # The interval is long over when the switch-off completes.
        binding._last_command_at = time.monotonic() - 10
        finish_switch.set()
        await hass.async_block_till_done()
        await _fire_timers(hass)

        names = [call[0] for call in calls]
        assert names[:3] == ["value", "switch-start", "switch-done"]
        # 138 at once; the 148 that waited is replaced by the third turn's 159,
        # which continues from the tracked 148.4 rather than from the state.
        sent = [call[1] for call in calls if call[0] == "value"]
        assert sent == [138, 159]
        assert binding._pending_command is None
        assert binding._pending_unsub is None
        assert binding._switch_off_task is None


async def test_a_queued_value_is_dropped_when_the_switch_off_fails(hass) -> None:
    hass.states.async_set("switch.adaptive", "off")
    hass.states.async_set("light.test", "on", {"brightness": 128})
    calls = []

    async def turn_off(_call) -> None:
        raise RuntimeError("switch service failed")

    async def turn_on(_call) -> None:
        calls.append("value")

    hass.services.async_register("switch", "turn_off", turn_off)
    hass.services.async_register("light", "turn_on", turn_on)
    binding = LightBinding(
        hass,
        {
            CONF_NODE_ID: 101,
            CONF_CHANNEL: 1,
            CONF_TARGET: "light.test",
            CONF_ROTATE_OFF_SWITCH: "switch.adaptive",
        },
    )
    binding._min_command_interval = 0.2
    binding._rotate_by(1, True)
    binding._rotate_by(1, True)
    hass.states.async_set("switch.adaptive", "on")
    binding._rotate_by(1, True)
    await hass.async_block_till_done()
    await _fire_timers(hass)

    assert calls == ["value"]
    assert binding._pending_command is None
    assert binding._pending_unsub is None


_AL_LIGHT = {
    "brightness": 128,
    "color_temp_kelvin": 4000,
    "min_color_temp_kelvin": 2700,
    "max_color_temp_kelvin": 6500,
    "supported_color_modes": ["color_temp"],
}


def _al_binding(hass, turn_off, **extra) -> tuple[LightBinding, list]:
    """A binding with a real paused switch handler and recorded light calls."""
    hass.states.async_set("switch.adaptive", "off")
    hass.states.async_set("light.test", "on", _AL_LIGHT)
    sent: list = []

    async def turn_on(call) -> None:
        sent.append(
            {
                k: v
                for k, v in call.data.items()
                if k in ("brightness", "color_temp_kelvin")
            }
        )

    hass.services.async_register("switch", "turn_off", turn_off)
    hass.services.async_register("light", "turn_on", turn_on)
    binding = LightBinding(
        hass,
        {
            CONF_NODE_ID: 101,
            CONF_CHANNEL: 1,
            CONF_TARGET: "light.test",
            CONF_ROTATE_OFF_SWITCH: "switch.adaptive",
            CONF_STEP: 4,
            **extra,
        },
    )
    binding._min_command_interval = 0.05
    return binding, sent


@pytest.mark.parametrize(
    ("rotation", "ramp", "turned", "ramped"),
    [
        (MODE_BRIGHTNESS, MODE_COLOR_TEMP, "brightness", "color_temp_kelvin"),
        (MODE_COLOR_TEMP, MODE_BRIGHTNESS, "color_temp_kelvin", "brightness"),
    ],
)
@pytest.mark.parametrize("released", [False, True])
async def test_turns_waiting_for_the_switch_off_keep_their_own_mode(
    hass, rotation, ramp, turned, ramped, released
) -> None:
    gate = asyncio.Event()

    async def turn_off(_call) -> None:
        await gate.wait()
        hass.states.async_set("switch.adaptive", "off")

    binding, sent = _al_binding(
        hass,
        turn_off,
        **{CONF_MODE: rotation, CONF_RAMP_MODE: ramp, CONF_HOLD_ACTION: HOLD_RAMP},
    )
    hass.states.async_set("switch.adaptive", "on")
    binding._rotate_by(1, True)
    binding._rotate_by(1, True)
    binding._ramp_interval = timedelta(minutes=5)  # no tick within the test
    binding._start_ramp()  # a hold begins before the switch is off
    assert binding._mode == ramp
    if released:
        binding._stop_ramp(change_direction=False)
        assert binding._mode == rotation

    gate.set()
    await hass.async_block_till_done()
    await _fire_timers(hass)

    keys = [next(iter(call)) for call in sent]
    # Two turns, in the mode they were made for; a hold that is still on then
    # changes its own quantity, and one that was released changes nothing.
    assert keys == [turned, turned] + ([] if released else [ramped])
    assert binding._mode == (rotation if released else ramp)
    binding._stop_ramp(change_direction=False)
    assert binding._pending_command is None
    assert binding._pending_unsub is None
    assert binding._switch_off_task is None
    assert binding._switch_pending_rotations == []


async def test_a_dropped_value_is_not_the_base_of_the_next_step(hass) -> None:
    fail = True

    async def turn_off(_call) -> None:
        if fail:
            raise RuntimeError("switch service failed")
        hass.states.async_set("switch.adaptive", "off")

    binding, sent = _al_binding(hass, turn_off)
    binding._min_command_interval = 0.2
    binding._rotate_by(1, True)  # 138 at once
    binding._rotate_by(1, True)  # 148 waits for the interval
    assert binding._tracked == pytest.approx(148.4)
    hass.states.async_set("switch.adaptive", "on")
    binding._rotate_by(1, True)  # the switch cannot be turned off
    await hass.async_block_till_done()
    assert sent == [{"brightness": 138}]
    assert binding._pending_command is None
    assert binding._tracked is None

    fail = False
    binding._last_command_at = time.monotonic() - 10  # the interval is over
    # The light reports what the 138 reached; the step starts from it.
    hass.states.async_set("light.test", "on", {**_AL_LIGHT, "brightness": 138})
    binding._rotate_by(1, True)
    await hass.async_block_till_done()
    assert sent == [{"brightness": 138}, {"brightness": 148}]
    assert binding._pending_unsub is None


async def test_a_value_is_not_sent_once_the_switch_is_on_again(hass) -> None:
    async def turn_off(_call) -> None:
        hass.states.async_set("switch.adaptive", "off")

    binding, sent = _al_binding(hass, turn_off)
    binding._min_command_interval = 0.2
    binding._rotate_by(1, True)
    binding._rotate_by(1, True)  # waits for its timer
    await hass.async_block_till_done()
    assert sent == [{"brightness": 138}]

    hass.states.async_set("switch.adaptive", "on")  # inside the interval
    await _fire_timers(hass)

    assert sent == [{"brightness": 138}]
    assert binding._pending_command is None
    assert binding._pending_unsub is None
    assert binding._tracked is None
    assert binding._switch_off_task is None


def test_without_a_chosen_switch_nothing_else_is_called(monkeypatch) -> None:
    binding = _smoothing_binding(monkeypatch)
    del binding._rotate_by

    binding._rotate_by(1, True)

    calls = [call.args[:2] for call in binding.hass.services.async_call.call_args_list]
    assert calls == [("light", "turn_on")]


def test_a_full_size_batch_receives_the_configured_transition(monkeypatch) -> None:
    binding = _smoothing_binding(monkeypatch)

    binding._rotate_brightness(_SMOOTHING_FULL_BATCH, up=True)

    assert _dispatched_transition(binding) == 0.4


def test_batch_smoothing_scales_with_batch_size(monkeypatch) -> None:
    """Half a full batch travels half as far, so it is spread half as long."""
    binding = _smoothing_binding(monkeypatch)

    binding._rotate_brightness(_SMOOTHING_FULL_BATCH // 2, up=True)

    assert _dispatched_transition(binding) == pytest.approx(0.2)


def test_a_batch_beyond_the_observed_maximum_stays_at_the_ceiling(monkeypatch) -> None:
    binding = _smoothing_binding(monkeypatch)

    binding._rotate_brightness(_SMOOTHING_FULL_BATCH * 3, up=True)

    assert _dispatched_transition(binding) == 0.4


def test_zero_configured_transition_disables_smoothing(monkeypatch) -> None:
    """The historic instant behavior stays reachable from the existing field."""
    binding = _smoothing_binding(monkeypatch, **{CONF_TRANSITION: 0.0})

    binding._rotate_brightness(_SMOOTHING_FULL_BATCH, up=True)

    payload = binding.hass.services.async_call.call_args.args[2]
    assert "transition" not in payload


def test_hold_to_ramp_steps_are_never_smoothed(monkeypatch) -> None:
    """Ramp ticks are one notch each, so the ramp keeps its own cadence."""
    binding = _smoothing_binding(monkeypatch)
    del binding._rotate_by  # the shared helper mocks it; this test needs the real one

    binding._start_ramp()

    assert DEFAULT_RAMP_NOTCHES == 1
    assert _dispatched_transition(binding) == 0.0


def test_follow_up_batches_in_one_scroll_get_the_full_transition(
    monkeypatch,
) -> None:
    """After the eager first batch, small batches fade instead of stepping.

    Issue #9: a slow scroll arrives as one-to-three notch batches. Scaling
    the transition by batch size shrank each of them to a fraction of the
    configured value, so every step landed as a visible jump. Everything
    after the first dispatched batch of a continuous scroll travels the
    whole configured transition instead.
    """
    binding = _smoothing_binding(monkeypatch)
    binding._min_command_interval = 0.0  # every batch dispatches at once
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)

    binding._rotate_brightness(1, up=False)
    assert _dispatched_transition(binding) == 0.0

    binding._rotate_brightness(1, up=False)
    assert _dispatched_transition(binding) == 0.4

    binding._rotate_brightness(3, up=False)
    assert _dispatched_transition(binding) == 0.4


def test_a_later_matter_gesture_in_the_same_scroll_stays_smoothed(
    monkeypatch,
) -> None:
    """The firmware splits one physical rotation into several gestures.

    A gesture completed only a fraction of a second ago is still inside the
    same scroll, so its first batch is not a fresh eager notch — smoothing
    applies the moment the scroll has already taken a command.
    """
    binding = _smoothing_binding(monkeypatch)
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 0.0  # every batch dispatches at once
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)
    assert _dispatched_transition(binding) == 0.0

    binding._handle_raw_input(ROLE_SCROLL_DOWN, "multi_press_complete", 2)
    now[0] = 0.5
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)

    assert _dispatched_transition(binding) == 0.4


def test_a_fresh_scroll_after_quiet_gets_its_eager_first_batch_back(
    monkeypatch,
) -> None:
    """Once the scroll has been quiet, the next rotation is a new gesture."""
    binding = _smoothing_binding(monkeypatch)
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "multi_press_complete", 2)

    now[0] = _ACTIVE_SCROLL_TIMEOUT + _SCROLL_AUTHORITY_GRACE + 0.1
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)

    assert _dispatched_transition(binding) == 0.0


def test_a_ramp_started_right_after_a_scroll_stays_immediate(monkeypatch) -> None:
    """Ramp ticks keep their own cadence even when a scroll already commanded."""
    binding = _smoothing_binding(monkeypatch)
    del binding._rotate_by  # the shared helper mocks it; this needs the real one
    binding._min_command_interval = 0.0  # every batch dispatches at once
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)

    binding._handle_action(_action(ACTION_HOLD))
    assert _dispatched_transition(binding) == 0.0

    binding._ramp_tick(None)
    assert _dispatched_transition(binding) == 0.0


def test_color_temperature_batches_are_smoothed_too(monkeypatch) -> None:
    binding = _smoothing_binding(monkeypatch, **{CONF_MODE: MODE_COLOR_TEMP})

    binding._rotate_color_temp(_SMOOTHING_FULL_BATCH, up=True)

    assert _dispatched_transition(binding) == 0.4


def test_turning_off_at_the_minimum_is_smoothed_like_its_batch(monkeypatch) -> None:
    binding = _smoothing_binding(monkeypatch, **{CONF_MIN_BRIGHTNESS: 0})
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 10}
    )

    binding._rotate_brightness(_SMOOTHING_FULL_BATCH, up=False)

    assert binding.hass.services.async_call.call_args.args[1] == "turn_off"
    assert _dispatched_transition(binding) == 0.4


def _replay_recorded_fast_scroll(binding, now, *, step_seconds: float = 0.05):
    """Drive the exact recorded capture through the real decoder and binding.

    The raw sequence is the sanitized Matter Server 9.1.0 trace already
    replayed by ``test_sanitized_bilresa_fast_trace_preserves_both_cumulative_
    sequences``: one continuous physical rotation the firmware splits into two
    gestures of 18 and 14 notches.
    """
    engine = GestureEngine()
    wheel = BilresaWheel(
        node_id=101,
        name="Test wheel",
        product_name="BILRESA scroll wheel",
        serial="SER123",
        endpoints={2: SwitchEndpoint(2, 1, ROLE_SCROLL_DOWN)},
    )
    events = [
        ("initial_press", None),
        ("initial_press", None),
        ("multi_press_ongoing", 5),
        ("initial_press", None),
        ("multi_press_ongoing", 10),
        ("initial_press", None),
        ("multi_press_ongoing", 13),
        ("initial_press", None),
        ("multi_press_ongoing", 16),
        ("initial_press", None),
        ("multi_press_ongoing", 18),
        ("multi_press_complete", 18),
        ("initial_press", None),
        ("initial_press", None),
        ("multi_press_ongoing", 3),
        ("initial_press", None),
        ("multi_press_ongoing", 7),
        ("initial_press", None),
        ("multi_press_ongoing", 11),
        ("initial_press", None),
        ("multi_press_ongoing", 14),
        ("multi_press_complete", 14),
    ]

    def _pump(event_type, count):
        # Exactly the coordinator's order: raw hint first, then the decoded
        # action, both inside one synchronous block.
        binding._handle_raw_input(ROLE_SCROLL_DOWN, event_type, 2)
        action = engine.process(
            wheel,
            {
                "node_id": 101,
                "wheel_name": "Test wheel",
                "endpoint_id": 2,
                "channel": 1,
                "role": ROLE_SCROLL_DOWN,
                "event_type": event_type,
                "count": count,
                "raw": {},
            },
        )
        if action is not None:
            binding._rotate_brightness(action.notches, up=False)

    for index, (event_type, count) in enumerate(events):
        now[0] = index * step_seconds
        _pump(event_type, count)
        if event_type == "multi_press_complete" and count == 18:
            yield now[0]


def test_recorded_fast_scroll_applies_every_notch_exactly(monkeypatch) -> None:
    """Both gestures of one rotation must land on the single-shot arithmetic."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TRANSITION: 0.0, CONF_STEP: 3, CONF_ACCELERATION: 0}
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )

    for _gap in _replay_recorded_fast_scroll(binding, now):
        pass

    # 32 notches of 3 % from 255: 255 - 32 * 7.65 = 10.2
    assert binding.hass.services.async_call.call_args.args[2]["brightness"] == 10


def test_stale_echo_between_two_gestures_of_one_scroll_keeps_accounting(
    monkeypatch,
) -> None:
    """The gap after MultiPressComplete must not rebase the next gesture.

    A Shelly Plus 0-10V dimmer acknowledges an older absolute brightness after
    the 250 ms zero-transition margin has already expired. Landing between two
    gestures of one physical rotation, that echo used to erase confirmed
    notches — the RC.5 accounting anomaly (18 notches moved the light by 15).
    """
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TRANSITION: 0.0, CONF_STEP: 3, CONF_ACCELERATION: 0}
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )

    for gap in _replay_recorded_fast_scroll(binding, now):
        # Two batches behind: the value dispatched before the last one.
        stale = SimpleNamespace(state="on", attributes={"brightness": 133})
        binding.hass.states.get.return_value = stale
        now[0] = gap + 0.3
        binding._handle_target_state_change(SimpleNamespace(data={"new_state": stale}))

    assert binding.hass.services.async_call.call_args.args[2]["brightness"] == 10


def test_quantized_echo_of_our_own_value_is_recognized(monkeypatch) -> None:
    """A dimmer storing whole percent returns 155 for a dispatched 156."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TRANSITION: 0.0, CONF_STEP: 3}
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 156}
    )
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)
    dispatched = binding._tracked

    now[0] = 0.4
    quantized = SimpleNamespace(state="on", attributes={"brightness": 147})
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": quantized}))

    assert binding._tracked == dispatched


def test_off_path_report_mid_scroll_cannot_rebase_the_tracked_target(
    monkeypatch,
) -> None:
    """Issue #9: a wandering mid-scroll report is ignored, not trusted.

    A Zigbee2MQTT group republishes whichever member bulb answered last, so
    during a fade the entity's brightness wanders to values nobody sent.
    Each of those reports used to drop the tracked target, and the next
    notch restarted from a stale member level — the jumps to an unrelated
    brightness reported while scrolling. The scroll now finishes on its own
    arithmetic.
    """
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TRANSITION: 0.0, CONF_STEP: 3}
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)

    now[0] = 0.4
    stray = SimpleNamespace(state="on", attributes={"brightness": 12})
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": stray}))

    assert binding._tracked == pytest.approx(255 - 7.65)

    now[0] = 0.6
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": stray}))

    assert binding._tracked == pytest.approx(255 - 7.65)


def test_the_first_report_after_a_scroll_ends_still_rebases(monkeypatch) -> None:
    """The mid-scroll window is bounded: a real external change lands after it."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TRANSITION: 0.0, CONF_STEP: 3}
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)

    now[0] = 0.4
    external = SimpleNamespace(state="on", attributes={"brightness": 12})
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": external}))
    assert binding._tracked is not None

    # Once the scroll has been quiet, the same value is a real external
    # change: the next rotation resyncs onto it.
    now[0] = _ACTIVE_SCROLL_TIMEOUT + _SCROLL_AUTHORITY_GRACE + 0.1
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": external}))
    binding.hass.states.get.return_value = external
    binding._rotate_brightness(1, up=False)

    assert binding._tracked == pytest.approx(12 - 7.65)


def test_wandering_group_reports_do_not_move_a_scroll_in_progress(
    monkeypatch,
) -> None:
    """Regression test for the stale-level jumps reported in issue #9.

    Modelled on the report: a Zigbee2MQTT group republishes whichever member
    bulb answered last, so its brightness wanders off the commanded path
    while a fade is running. Member reports below and above the path must
    all be ignored mid-gesture, and the scroll's arithmetic must land
    exactly where the notches put it.
    """
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TRANSITION: 0.0, CONF_STEP: 3, CONF_ACCELERATION: 0}
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )

    def _member_reported(value: int) -> None:
        binding._handle_target_state_change(
            SimpleNamespace(
                data={
                    "new_state": SimpleNamespace(
                        state="on", attributes={"brightness": value}
                    )
                }
            )
        )

    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)
    now[0] = 0.2
    binding._rotate_brightness(2, up=False)

    # One member still sits near the top, another is deep into its fade:
    # both levels lie off the path between the last report and our commands.
    now[0] = 0.3
    _member_reported(190)
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 190}
    )
    now[0] = 0.5
    _member_reported(254)

    binding._handle_raw_input(ROLE_SCROLL_DOWN, "multi_press_complete", 2)
    now[0] = 0.6
    binding._rotate_brightness(1, up=False)

    # Four notches of 3 % from 255: the group chatter must not have moved it.
    assert binding._tracked == pytest.approx(255 - 4 * 7.65)
    assert binding.hass.services.async_call.call_args.args[2]["brightness"] == round(
        255 - 4 * 7.65
    )


def test_a_lingering_off_path_group_state_does_not_reset_the_next_scroll(
    monkeypatch,
) -> None:
    """A stale member level must not rebase even the scroll after next.

    A Zigbee2MQTT group's entity state is whichever member bulb reported
    last; when that report is a stray member level it lingers after the
    scroll ends. The next scroll must continue from the tracked target it
    calculated — rebasing onto the lingering state would recreate the
    stale-level jump one gesture later.
    """
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TRANSITION: 0.0, CONF_STEP: 3, CONF_ACCELERATION: 0}
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )

    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)
    binding._rotate_brightness(1, up=False)

    # One member reports 190 mid-scroll — off the commanded path, ignored.
    # It stays as the group's entity state: no further reports arrive.
    now[0] = 0.3
    binding._handle_target_state_change(
        SimpleNamespace(
            data={
                "new_state": SimpleNamespace(state="on", attributes={"brightness": 190})
            }
        )
    )
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "multi_press_complete", 2)
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 190}
    )

    # The authority window has expired (1.6 > 0.3 + grace) while _resync's
    # freshness window has not (1.6 < 0 + 3): the tracked target — two
    # notches from 255 — must still win over the lingering member level.
    now[0] = 1.6
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)

    assert binding._tracked == pytest.approx(255 - 3 * 7.65)
    assert binding.hass.services.async_call.call_args.args[2]["brightness"] == round(
        255 - 3 * 7.65
    )


def test_a_mid_scroll_echo_does_not_force_a_later_resync(monkeypatch) -> None:
    """Own echoes ignored mid-scroll must not disturb the next scroll.

    The cumulative accounting the authority window protects has to carry
    straight into a quick successive scroll.
    """
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TRANSITION: 0.0, CONF_STEP: 3, CONF_ACCELERATION: 0}
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )

    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)

    # A report travelling along the commanded path is an own echo: ignored
    # without parking anything for reconciliation.
    now[0] = 0.3
    binding._handle_target_state_change(
        SimpleNamespace(
            data={
                "new_state": SimpleNamespace(state="on", attributes={"brightness": 253})
            }
        )
    )
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "multi_press_complete", 2)
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 253}
    )

    now[0] = 1.6
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_brightness(1, up=False)

    # Nothing external was seen, so the tracked target carries straight on.
    assert binding._tracked == pytest.approx(255 - 2 * 7.65)


def test_an_off_path_report_mid_scroll_is_ignored_for_a_color_temp_light(
    monkeypatch,
) -> None:
    """The light-group distrust covers every mode that targets a light.

    A group bound in color-temperature mode produces the same last-member-
    wins state wanderings as a brightness group, so its off-path reports
    must be ignored mid-scroll too.
    """
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch,
        **{
            CONF_MODE: MODE_COLOR_TEMP,
            CONF_TARGET: "light.kelvin_group",
            CONF_TRANSITION: 0.0,
            CONF_STEP: 3,
            CONF_ACCELERATION: 0,
        },
    )
    binding._min_command_interval = 0.0
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on",
        attributes={
            "color_temp_kelvin": 4000,
            "min_color_temp_kelvin": 2000,
            "max_color_temp_kelvin": 6535,
        },
    )

    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_color_temp(1, up=False)

    # 3 % of the 4535 K span per notch, one notch down: tracked lands at
    # 4000 - 136.05. A member report far outside the commanded path must
    # not move it.
    now[0] = 0.3
    binding._handle_target_state_change(
        SimpleNamespace(
            data={
                "new_state": SimpleNamespace(
                    state="on", attributes={"color_temp_kelvin": 6000}
                )
            }
        )
    )

    now[0] = 0.5
    binding._rotate_color_temp(1, up=False)

    notch = 0.03 * 4535
    assert binding._tracked == pytest.approx(4000 - 2 * notch)
    assert binding.hass.services.async_call.call_args.args[2][
        "color_temp_kelvin"
    ] == round(4000 - 2 * notch)


def test_a_non_light_target_still_rebases_on_a_mid_scroll_external_change(
    monkeypatch,
) -> None:
    """Outside the light modes the established rebase stays.

    A cover, climate, media or number target has no aggregated state to
    distrust, so an off-path report mid-scroll is a real external change
    and must keep winning immediately, exactly as before this fix.
    """
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch,
        **{
            CONF_MODE: MODE_COVER,
            CONF_TARGET: "cover.test",
            CONF_TRANSITION: 0.0,
            CONF_STEP: 3,
            CONF_ACCELERATION: 0,
        },
    )
    binding._min_command_interval = 0.0
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="open", attributes={"current_position": 80}
    )

    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_cover(1, up=False)
    assert binding._tracked == 77

    # A wall switch or another controller moves the cover mid-scroll: the
    # off-path report forgets the tracked target and the next notch
    # resyncs from the real position instead of fighting the change.
    now[0] = 0.3
    binding._handle_target_state_change(
        SimpleNamespace(
            data={
                "new_state": SimpleNamespace(
                    state="open", attributes={"current_position": 30}
                )
            }
        )
    )
    assert binding._tracked is None

    binding.hass.states.get.return_value = SimpleNamespace(
        state="open", attributes={"current_position": 30}
    )
    now[0] = 0.5
    binding._rotate_cover(1, up=False)

    assert binding._tracked == 27
    assert binding.hass.services.async_call.call_args.args[2]["position"] == 27


def test_missing_scroll_completion_expires_target_authority(monkeypatch) -> None:
    binding, _interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._tracked = 180
    binding._command_authoritative_until = 0.25
    binding._handle_raw_input("scroll_up", "initial_press", 1)

    now[0] = 2.1
    binding._handle_target_state_change(
        SimpleNamespace(
            data={
                "new_state": SimpleNamespace(state="on", attributes={"brightness": 80})
            }
        )
    )

    assert binding._tracked is None
    assert binding._active_scrolls == {}


def test_unavailable_state_event_stops_ramp_and_clears_tracking(monkeypatch) -> None:
    binding, interval_unsub, _watchdog_unsub = _binding(monkeypatch)
    binding._start_ramp()
    binding._tracked = 120
    event = SimpleNamespace(
        data={"new_state": SimpleNamespace(state="unavailable", attributes={})}
    )

    binding._handle_target_state_change(event)

    interval_unsub.assert_called_once()
    assert binding._tracked is None


def test_a_burst_of_targets_reaches_the_device_as_one_command(monkeypatch) -> None:
    """Absolute values make intermediate commands redundant.

    Captured on hardware: fourteen calls in 4.3 seconds left the dimmer 68
    units from the value it was last sent. Only the newest value matters, so a
    burst inside the interval must collapse to a single send.
    """
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TRANSITION: 0.0, CONF_STEP: 3}
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    scheduled = []
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_call_later",
        lambda _hass, delay, cb: scheduled.append((delay, cb)) or Mock(),
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )

    binding._rotate_brightness(1, up=False)  # leading edge: sent at once
    now[0] = 0.05
    binding._rotate_brightness(1, up=False)
    now[0] = 0.10
    binding._rotate_brightness(1, up=False)

    assert binding.hass.services.async_call.call_count == 1
    assert len(scheduled) == 1

    now[0] = 0.18
    scheduled[0][1](None)

    # One deferred call carrying the newest target, not the ones in between.
    assert binding.hass.services.async_call.call_count == 2
    assert binding.hass.services.async_call.call_args.args[2]["brightness"] == round(
        255 - 3 * 7.65
    )


def test_the_first_command_of_a_gesture_is_never_delayed(monkeypatch) -> None:
    """The eager response is the point of this integration; it must not queue."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TRANSITION: 0.0, CONF_STEP: 3}
    )
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: 100.0
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )

    binding._rotate_brightness(1, up=False)

    assert binding.hass.services.async_call.call_count == 1


def test_a_queued_command_is_dropped_when_the_target_goes_away(monkeypatch) -> None:
    """A deferred send must not arrive after the target became unavailable."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TRANSITION: 0.0, CONF_STEP: 3}
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    cancel = Mock()
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_call_later",
        lambda *_a: cancel,
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 255}
    )
    binding._rotate_brightness(1, up=False)
    now[0] = 0.05
    binding._rotate_brightness(1, up=False)

    binding._handle_target_state_change(
        SimpleNamespace(
            data={"new_state": SimpleNamespace(state="unavailable", attributes={})}
        )
    )

    cancel.assert_called_once()
    assert binding._pending_command is None


# -- step curve ------------------------------------------------------------


def test_a_binding_without_a_step_curve_keeps_the_historic_arithmetic(
    monkeypatch,
) -> None:
    """The default must not move. Every stored binding predates this field.

    3 % of the 0-255 range is 7.65 units a notch, applied linearly. These are
    the numbers the integration has produced since the step setting existed.
    """
    binding, _i, _w = _binding(monkeypatch)

    assert binding._brightness_step(255, 1, False) == 255 - 7.65
    assert binding._brightness_step(255, 12, False) == 255 - 12 * 7.65
    assert binding._brightness_step(128, 4, True) == 128 + 4 * 7.65
    # Zero notches is a real case (a batch fully consumed by eager credits).
    assert binding._brightness_step(128, 0, True) == 128


def test_an_explicit_linear_curve_matches_the_absent_one(monkeypatch) -> None:
    absent, _i, _w = _binding(monkeypatch)
    explicit, _i2, _w2 = _binding(monkeypatch, **{CONF_STEP_CURVE: "linear"})

    for notches in (1, 3, 12):
        assert absent._brightness_step(
            200, notches, False
        ) == explicit._brightness_step(200, notches, False)


def test_the_perceptual_curve_makes_a_notch_a_constant_apparent_size(
    monkeypatch,
) -> None:
    """The point of the setting, stated as the property it must have.

    Measured on hardware 2026-08-02, a linear 3 % notch covers 1.2 L* at the top
    of the range and 2.1 L* near the bottom. On the perceptual curve both are
    the configured share of the perceptual range, wherever the lamp happens to
    be.
    """
    binding, _i, _w = _binding(monkeypatch, **{CONF_STEP_CURVE: "perceptual"})

    high = to_perceptual(255) - to_perceptual(binding._brightness_step(255, 1, False))
    low = to_perceptual(60) - to_perceptual(binding._brightness_step(60, 1, False))

    assert round(high, 2) == round(low, 2) == 3.0


def test_the_perceptual_curve_cannot_leave_the_brightness_range(monkeypatch) -> None:
    binding, _i, _w = _binding(monkeypatch, **{CONF_STEP_CURVE: "perceptual"})

    assert binding._brightness_step(255, 80, True) <= 255
    assert binding._brightness_step(4, 80, False) >= 0


# -- scenes and scripts as gesture targets ----------------------------------


def _service_calls(binding) -> list[tuple[str, str, dict]]:
    """The (domain, service, data) of every service call the binding started."""
    return [
        (call.args[0], call.args[1], call.args[2])
        for call in binding.hass.services.async_call.call_args_list
    ]


@pytest.mark.parametrize(
    ("domain", "service"), [("script", "toggle"), ("scene", "turn_on")]
)
@pytest.mark.parametrize(
    ("gesture", "overrides"),
    [
        ("short", {CONF_CLICK_TARGET: "{entity}"}),
        ("double", {CONF_DOUBLE_TARGET: "{entity}"}),
        ("hold", {CONF_HOLD_ACTION: HOLD_TOGGLE, CONF_HOLD_TARGET: "{entity}"}),
    ],
)
def test_a_scene_is_run_and_a_script_is_toggled(
    monkeypatch, domain: str, service: str, gesture: str, overrides: dict
) -> None:
    """A scene has no ``toggle``; a script is toggled, so a second press stops it."""
    entity = f"{domain}.evening"
    binding, _i, _w = _binding(
        monkeypatch,
        **{key: value.format(entity=entity) for key, value in overrides.items()},
    )
    binding.hass.states.get.return_value = SimpleNamespace(state="off", attributes={})
    action = {
        "short": _action(ACTION_PRESS, presses=1),
        "double": _action(ACTION_PRESS, presses=2),
        "hold": _action(ACTION_HOLD),
    }[gesture]

    binding._handle_action(action)

    assert _service_calls(binding) == [(domain, service, {"entity_id": entity})]


@pytest.mark.parametrize(
    ("click", "service"),
    [("toggle", "toggle"), ("on", "turn_on"), ("off", "turn_off")],
)
def test_a_script_short_press_follows_the_stored_click_action(
    monkeypatch, click: str, service: str
) -> None:
    binding, _i, _w = _binding(
        monkeypatch, click_action=click, **{CONF_CLICK_TARGET: "script.go"}
    )

    binding._handle_action(_action(ACTION_PRESS, presses=1))

    [(domain, called, data)] = _service_calls(binding)
    assert (domain, called) == ("script", service)
    assert data["entity_id"] == "script.go"
    # Only "run" can tell the script what started it; toggle and stop cannot.
    assert ("variables" in data) is (service == "turn_on")


@pytest.mark.parametrize("click", ["toggle", "on"])
def test_a_scene_short_press_is_always_run(monkeypatch, click: str) -> None:
    binding, _i, _w = _binding(
        monkeypatch, click_action=click, **{CONF_CLICK_TARGET: "scene.go"}
    )

    binding._handle_action(_action(ACTION_PRESS, presses=1))

    assert _service_calls(binding) == [("scene", "turn_on", {"entity_id": "scene.go"})]


def test_a_light_target_still_goes_through_homeassistant(monkeypatch) -> None:
    binding, _i, _w = _binding(monkeypatch, **{CONF_DOUBLE_TARGET: "light.other"})

    binding._handle_action(_action(ACTION_PRESS, presses=2))

    assert _service_calls(binding) == [
        ("homeassistant", "toggle", {"entity_id": "light.other"})
    ]


def test_a_scene_never_activated_still_runs(monkeypatch) -> None:
    """A fresh scene reports ``unknown``; that is no reason to skip it."""
    binding, _i, _w = _binding(monkeypatch, **{CONF_DOUBLE_TARGET: "scene.fresh"})
    binding.hass.states.get.return_value = SimpleNamespace(
        state="unknown", attributes={}
    )

    binding._handle_action(_action(ACTION_PRESS, presses=2))

    assert _service_calls(binding) == [
        ("scene", "turn_on", {"entity_id": "scene.fresh"})
    ]


def test_an_unavailable_scene_or_missing_script_is_skipped(monkeypatch) -> None:
    binding, _i, _w = _binding(monkeypatch, **{CONF_DOUBLE_TARGET: "scene.gone"})
    binding.hass.states.get.return_value = SimpleNamespace(
        state="unavailable", attributes={}
    )
    binding._handle_action(_action(ACTION_PRESS, presses=2))

    binding.hass.states.get.return_value = None
    binding._handle_action(_action(ACTION_PRESS, presses=2))

    assert _service_calls(binding) == []


def test_scene_cycling_runs_a_scene_that_was_never_activated(monkeypatch) -> None:
    binding, _i, _w = _binding(
        monkeypatch, scenes=["scene.a", "scene.b"], click_action="toggle"
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="unknown", attributes={}
    )

    binding._handle_action(_action(ACTION_PRESS, presses=1))
    binding._handle_action(_action(ACTION_PRESS, presses=1))

    assert [call[2]["entity_id"] for call in _service_calls(binding)] == [
        "scene.a",
        "scene.b",
    ]


@pytest.mark.parametrize(
    ("entity", "named"),
    [("scene.go", "run"), ("script.go", "toggle"), ("light.other", "toggle")],
)
def test_the_live_activity_names_what_a_press_did(
    monkeypatch, entity: str, named: str
) -> None:
    """A scene is shown as run, not as "turned on"."""
    binding, _i, _w = _binding(monkeypatch, **{CONF_DOUBLE_TARGET: entity})
    binding._report_activity = Mock()

    binding._handle_action(_action(ACTION_PRESS, presses=2))

    pending = [
        call
        for call in binding._report_activity.call_args_list
        if call.args[0] == "pending"
    ]
    assert pending[0].kwargs["result"] == {
        "kind": "entity_action",
        "action": named,
        "target": entity,
    }


# -- one action per gesture --------------------------------------------------

_PRESS_GESTURES = {
    "double_press": (CONF_DOUBLE_TARGET, "double_press_action", 2),
    "triple_press": (CONF_TRIPLE_TARGET, "triple_press_action", 3),
}


def _press(binding, gesture: str) -> None:
    if gesture == "hold":
        binding._handle_action(_action(ACTION_HOLD))
    else:
        presses = {"short_press": 1, "double_press": 2, "triple_press": 3}[gesture]
        binding._handle_action(_action(ACTION_PRESS, presses=presses))


def _gesture_binding(monkeypatch, gesture: str, target: str, action: str | None):
    """A binding whose one gesture acts on ``target`` with ``action``."""
    if gesture == "short_press":
        overrides = {CONF_CLICK_TARGET: target, "click_action": action or "toggle"}
    elif gesture == "hold":
        overrides = {
            CONF_HOLD_ACTION: HOLD_TOGGLE,
            CONF_HOLD_TARGET: target,
            **({"hold_target_action": action} if action else {}),
        }
    else:
        target_key, action_key, _presses = _PRESS_GESTURES[gesture]
        overrides = {target_key: target, **({action_key: action} if action else {})}
    binding, _i, _w = _binding(monkeypatch, **overrides)
    binding.hass.states.get.return_value = SimpleNamespace(state="off", attributes={})
    return binding


@pytest.mark.parametrize(
    "gesture", ["short_press", "double_press", "triple_press", "hold"]
)
@pytest.mark.parametrize(
    ("action", "domain", "service"),
    [
        ("toggle", "homeassistant", "toggle"),
        ("on", "homeassistant", "turn_on"),
        ("off", "homeassistant", "turn_off"),
    ],
)
def test_every_gesture_can_toggle_turn_on_or_turn_off_a_light(
    monkeypatch, gesture: str, action: str, domain: str, service: str
) -> None:
    binding = _gesture_binding(monkeypatch, gesture, "switch.fan", action)

    _press(binding, gesture)

    assert _service_calls(binding) == [(domain, service, {"entity_id": "switch.fan"})]


@pytest.mark.parametrize(
    "gesture", ["short_press", "double_press", "triple_press", "hold"]
)
@pytest.mark.parametrize(
    ("action", "service"),
    [("toggle", "toggle"), ("on", "turn_on"), ("off", "turn_off")],
)
def test_every_gesture_can_run_stop_or_toggle_a_script(
    monkeypatch, gesture: str, action: str, service: str
) -> None:
    binding = _gesture_binding(monkeypatch, gesture, "script.go", action)

    _press(binding, gesture)

    [(domain, called, data)] = _service_calls(binding)
    assert (domain, called) == ("script", service)
    assert data["entity_id"] == "script.go"
    assert ("variables" in data) is (action == "on")


@pytest.mark.parametrize("gesture", ["double_press", "triple_press", "hold"])
def test_a_gesture_stored_without_an_action_still_toggles(
    monkeypatch, gesture: str
) -> None:
    """Bindings saved before the choice existed toggled their target."""
    binding = _gesture_binding(monkeypatch, gesture, "script.go", None)

    _press(binding, gesture)

    assert _service_calls(binding) == [("script", "toggle", {"entity_id": "script.go"})]


@pytest.mark.parametrize(
    "gesture", ["short_press", "double_press", "triple_press", "hold"]
)
def test_a_scene_is_run_whether_the_action_is_toggle_or_on(
    monkeypatch, gesture: str
) -> None:
    for action in ("toggle", "on"):
        binding = _gesture_binding(monkeypatch, gesture, "scene.evening", action)
        _press(binding, gesture)
        assert _service_calls(binding) == [
            ("scene", "turn_on", {"entity_id": "scene.evening"})
        ]


@pytest.mark.parametrize(
    "gesture", ["short_press", "double_press", "triple_press", "hold"]
)
def test_a_scene_cannot_be_turned_off_and_nothing_is_sent(
    monkeypatch, gesture: str
) -> None:
    """Data that predates the check is skipped, not sent to a missing service."""
    binding = _gesture_binding(monkeypatch, gesture, "scene.evening", "off")
    binding._report_activity = Mock()

    _press(binding, gesture)

    assert _service_calls(binding) == []
    assert binding._report_activity.call_args.args[0] == "skipped"
    assert binding._report_activity.call_args.kwargs["reason"] == "action_not_supported"


@pytest.mark.parametrize(
    ("gesture", "presses"),
    [("short_press", 1), ("double_press", 2), ("triple_press", 3), ("hold", 0)],
)
def test_a_script_is_told_which_gesture_started_it(
    monkeypatch, gesture: str, presses: int
) -> None:
    binding = _gesture_binding(monkeypatch, gesture, "script.go", "on")

    _press(binding, gesture)

    [(_domain, _service, data)] = _service_calls(binding)
    assert data["variables"] == {
        "gesture": gesture,
        "presses": presses,
        "channel": 1,
        "endpoint": None,
        "device": "Test wheel",
    }


@pytest.mark.parametrize(
    ("action", "named"),
    [("on", "run"), ("off", "stop"), ("toggle", "toggle")],
)
def test_the_live_activity_names_a_script_press(
    monkeypatch, action: str, named: str
) -> None:
    binding = _gesture_binding(monkeypatch, "double_press", "script.go", action)
    binding._report_activity = Mock()

    _press(binding, "double_press")

    pending = [
        call
        for call in binding._report_activity.call_args_list
        if call.args[0] == "pending"
    ]
    assert pending[0].kwargs["result"]["action"] == named


@pytest.mark.parametrize(
    ("response", "raw_events"),
    [
        (BUTTON_RESPONSE_FAST, ["short_release"]),
        (BUTTON_RESPONSE_INSTANT, ["initial_press"]),
    ],
)
def test_a_script_started_by_an_early_press_is_told_the_device_name(
    monkeypatch, response: str, raw_events: list[str]
) -> None:
    """Fast and Instant run before the engine has named the wheel."""
    binding, _i, _w = _binding(
        monkeypatch,
        **{
            CONF_BUTTON_RESPONSE: response,
            CONF_CLICK_TARGET: "script.go",
            "click_action": "on",
            CONF_HOLD_ACTION: HOLD_NONE,
        },
    )
    binding._device_name = lambda: "Living room wheel"
    binding.hass.states.get.return_value = SimpleNamespace(state="off", attributes={})

    for event in raw_events:
        binding._handle_raw_button(event)

    [(_domain, _service, data)] = _service_calls(binding)
    assert data["variables"]["device"] == "Living room wheel"
    assert data["variables"]["gesture"] == "short_press"
    assert data["variables"]["presses"] == 1


def test_a_completed_press_names_the_device_from_its_own_action(monkeypatch) -> None:
    binding, _i, _w = _binding(
        monkeypatch, **{CONF_DOUBLE_TARGET: "script.go", "double_press_action": "on"}
    )
    binding._device_name = lambda: "Another name"
    binding.hass.states.get.return_value = SimpleNamespace(state="off", attributes={})

    binding._handle_action(_action(ACTION_PRESS, presses=2))

    [(_domain, _service, data)] = _service_calls(binding)
    assert data["variables"]["device"] == "Test wheel"


# -- verbs by kind of target -------------------------------------------------

_STATELESS_VERBS = [
    ("media_player.sonos", "play_pause", "media_player", "media_play_pause"),
    ("media_player.sonos", "play", "media_player", "media_play"),
    ("media_player.sonos", "pause", "media_player", "media_pause"),
    ("media_player.sonos", "stop", "media_player", "media_stop"),
    ("media_player.sonos", "next", "media_player", "media_next_track"),
    ("media_player.sonos", "previous", "media_player", "media_previous_track"),
    ("media_player.sonos", "volume_up", "media_player", "volume_up"),
    ("media_player.sonos", "volume_down", "media_player", "volume_down"),
    ("media_player.sonos", "toggle", "homeassistant", "toggle"),
    ("cover.blind", "toggle", "cover", "toggle"),
    ("cover.blind", "open", "cover", "open_cover"),
    ("cover.blind", "close", "cover", "close_cover"),
    ("cover.blind", "stop", "cover", "stop_cover"),
    ("lock.door", "lock", "lock", "lock"),
    ("vacuum.robot", "start", "vacuum", "start"),
    ("vacuum.robot", "pause", "vacuum", "pause"),
    ("vacuum.robot", "stop", "vacuum", "stop"),
    ("vacuum.robot", "return_home", "vacuum", "return_to_base"),
    ("vacuum.robot", "locate", "vacuum", "locate"),
    ("valve.water", "close", "valve", "close_valve"),
    ("valve.water", "stop", "valve", "stop_valve"),
    ("siren.alarm", "off", "siren", "turn_off"),
    ("button.doorbell", "press", "button", "press"),
    ("input_button.go", "press", "input_button", "press"),
    ("automation.night", "trigger", "automation", "trigger"),
    ("fan.bedroom", "speed_up", "fan", "increase_speed"),
    ("fan.bedroom", "speed_down", "fan", "decrease_speed"),
    ("input_select.mode", "next_option", "input_select", "select_next"),
    ("input_select.mode", "previous_option", "input_select", "select_previous"),
    ("input_select.mode", "first_option", "input_select", "select_first"),
    ("input_select.mode", "last_option", "input_select", "select_last"),
    ("select.mode", "next_option", "select", "select_next"),
    ("input_number.level", "step_up", "input_number", "increment"),
    ("input_number.level", "step_down", "input_number", "decrement"),
]


@pytest.mark.parametrize(
    "gesture", ["short_press", "double_press", "triple_press", "hold"]
)
@pytest.mark.parametrize(
    ("entity", "verb", "domain", "service"),
    _STATELESS_VERBS,
    ids=[f"{e}-{v}" for e, v, _d, _s in _STATELESS_VERBS],
)
def test_every_gesture_can_carry_out_a_verb_of_its_kind_of_target(
    monkeypatch, gesture: str, entity: str, verb: str, domain: str, service: str
) -> None:
    binding = _gesture_binding(monkeypatch, gesture, entity, verb)

    _press(binding, gesture)

    assert _service_calls(binding) == [(domain, service, {"entity_id": entity})]


@pytest.mark.parametrize(("muted", "asked"), [(False, True), (True, False)])
def test_mute_asks_for_the_opposite_of_what_the_player_is_now(
    monkeypatch, muted: bool, asked: bool
) -> None:
    binding = _gesture_binding(
        monkeypatch, "double_press", "media_player.tv", "mute_toggle"
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="playing", attributes={"is_volume_muted": muted}
    )

    _press(binding, "double_press")

    assert _service_calls(binding) == [
        (
            "media_player",
            "volume_mute",
            {"entity_id": "media_player.tv", "is_volume_muted": asked},
        )
    ]


@pytest.mark.parametrize(
    "attributes", [{}, {"is_volume_muted": None}, {"is_volume_muted": "no"}]
)
def test_mute_is_skipped_when_the_player_does_not_say_whether_it_is_muted(
    monkeypatch, attributes: dict
) -> None:
    """A mute toggled the wrong way is worse than a press that did nothing."""
    binding = _gesture_binding(
        monkeypatch, "double_press", "media_player.tv", "mute_toggle"
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="off", attributes=attributes
    )
    binding._report_activity = Mock()

    _press(binding, "double_press")

    assert _service_calls(binding) == []
    assert binding._report_activity.call_args_list[-1].kwargs["reason"] == (
        "state_not_readable"
    )


def test_a_verb_the_target_does_not_have_is_skipped(monkeypatch) -> None:
    """Stored data can predate a check; the runtime must not guess a service."""
    binding = _gesture_binding(monkeypatch, "double_press", "lock.door", "play_pause")
    binding._report_activity = Mock()

    _press(binding, "double_press")

    assert _service_calls(binding) == []
    assert binding._report_activity.call_args_list[-1].kwargs["reason"] == (
        "action_not_supported"
    )


@pytest.mark.parametrize(
    ("entity", "verb"),
    [("lock.door", "toggle"), ("lock.door", "off"), ("siren.alarm", "on")],
)
def test_nothing_unlocks_or_sounds_through_the_switchable_words(
    monkeypatch, entity: str, verb: str
) -> None:
    """One stray press must not open a door or sound a siren."""
    binding = _gesture_binding(monkeypatch, "short_press", entity, verb)

    _press(binding, "short_press")

    assert _service_calls(binding) == []


def test_a_button_that_was_never_pressed_still_acts_though_its_state_is_unknown(
    monkeypatch,
) -> None:
    binding = _gesture_binding(monkeypatch, "double_press", "button.doorbell", "press")
    binding.hass.states.get.return_value = SimpleNamespace(
        state="unknown", attributes={}
    )

    _press(binding, "double_press")

    assert _service_calls(binding) == [
        ("button", "press", {"entity_id": "button.doorbell"})
    ]


def test_an_unavailable_target_is_skipped_whatever_the_verb(monkeypatch) -> None:
    binding = _gesture_binding(
        monkeypatch, "double_press", "media_player.tv", "play_pause"
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="unavailable", attributes={}
    )

    _press(binding, "double_press")

    assert _service_calls(binding) == []


@pytest.mark.parametrize(
    ("entity", "verb", "named"),
    [
        ("media_player.tv", "play_pause", "play_pause"),
        ("vacuum.robot", "return_home", "return_home"),
        ("media_player.tv", "toggle", "toggle"),
    ],
)
def test_the_live_activity_names_a_verb_after_the_verb(
    monkeypatch, entity: str, verb: str, named: str
) -> None:
    binding = _gesture_binding(monkeypatch, "double_press", entity, verb)
    binding._report_activity = Mock()

    _press(binding, "double_press")

    pending = [
        call
        for call in binding._report_activity.call_args_list
        if call.args and call.args[0] == "pending"
    ]
    assert pending[0].kwargs["result"]["action"] == named


# -- action sequences --------------------------------------------------------

_PLAY_PAUSE = [
    {
        "action": "media_player.media_play_pause",
        "target": {"entity_id": "media_player.tv"},
    }
]


class _FakeScript:
    """Stands in for Home Assistant's Script: records what it was asked."""

    built: list[_FakeScript] = []

    def __init__(self, hass, sequence, name, domain, **options) -> None:
        self.sequence, self.name, self.options = sequence, name, options
        self.runs: list[tuple[dict, object]] = []
        self.stopped = False
        targets = [step.get("target", {}) for step in sequence]
        self.referenced_entities = {t["entity_id"] for t in targets if "entity_id" in t}
        self.referenced_areas = {t["area_id"] for t in targets if "area_id" in t}
        self.referenced_devices = self.referenced_floors = set()
        self.referenced_labels = set()
        _FakeScript.built.append(self)

    async def async_run(self, run_variables=None, context=None):
        self.runs.append((run_variables, context))

    async def async_stop(self):
        self.stopped = True


def _sequence_binding(monkeypatch, gesture: str, sequence=None, **extra):
    """A binding whose one gesture is set to run ``sequence``; coroutines it
    schedules are collected so a test can run them."""
    _FakeScript.built = []
    validated = []

    async def _validate(hass, actions):
        validated.append(actions)
        return actions

    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_validate_actions_config",
        _validate,
    )
    monkeypatch.setattr("custom_components.ikea_bilresa.binding.Script", _FakeScript)
    sequence = _PLAY_PAUSE if sequence is None else sequence
    overrides = {
        "short_press": {"click_action": "run", "click_sequence": sequence},
        "double_press": {
            "double_press_action": "run",
            "double_press_sequence": sequence,
        },
        "triple_press": {
            "triple_press_action": "run",
            "triple_press_sequence": sequence,
        },
        "hold": {"hold_action": "run", "hold_sequence": sequence},
    }[gesture]
    binding, _i, _w = _binding(monkeypatch, **overrides, **extra)
    binding.validated = validated
    binding.pending = []
    binding.hass.async_create_task = Mock(side_effect=binding.pending.append)
    binding._report_activity = Mock()
    return binding


def _drain(binding) -> None:
    """Run every coroutine the binding handed to Home Assistant, in order."""
    import asyncio

    async def _run() -> None:
        while binding.pending:
            await binding.pending.pop(0)

    asyncio.run(_run())


def _statuses(binding) -> list[str]:
    return [call.args[0] for call in binding._report_activity.call_args_list]


@pytest.mark.parametrize(
    ("gesture", "presses"),
    [("short_press", 1), ("double_press", 2), ("triple_press", 3), ("hold", 0)],
)
def test_a_gesture_set_to_run_runs_its_sequence_with_the_gesture_in_it(
    monkeypatch, gesture: str, presses: int
) -> None:
    binding = _sequence_binding(monkeypatch, gesture)

    _press(binding, gesture)
    _drain(binding)

    [script] = _FakeScript.built
    assert script.sequence == _PLAY_PAUSE
    [(variables, context)] = script.runs
    assert variables["gesture"] == gesture
    assert variables["channel"] == 1
    assert variables["device"] == "Test wheel"
    assert context is not None
    assert _statuses(binding) == ["pending", "accepted"]


def test_a_run_action_dispatches_a_fixed_cover_position(monkeypatch) -> None:
    sequence = [
        {
            "action": "cover.set_cover_position",
            "target": {"entity_id": "cover.blind"},
            "data": {"position": 42},
        }
    ]
    binding = _sequence_binding(monkeypatch, "hold", sequence)

    _press(binding, "hold")
    _drain(binding)

    [script] = _FakeScript.built
    assert script.sequence == sequence
    assert binding.validated == [sequence]
    assert len(script.runs) == 1


def test_runs_are_queued_so_two_quick_presses_keep_their_order(monkeypatch) -> None:
    from custom_components.ikea_bilresa.binding import SCRIPT_MODE_QUEUED

    binding = _sequence_binding(monkeypatch, "double_press")

    _press(binding, "double_press")
    _press(binding, "double_press")
    _drain(binding)

    [script] = _FakeScript.built  # built once, run twice
    assert len(script.runs) == 2
    assert script.options["script_mode"] == SCRIPT_MODE_QUEUED
    assert script.options["max_runs"] == 5
    assert len(binding.validated) == 1


def test_a_sequence_that_no_longer_validates_is_reported_not_raised(
    monkeypatch,
) -> None:
    import voluptuous as vol

    binding = _sequence_binding(monkeypatch, "double_press")

    async def _broken(hass, actions):
        raise vol.Invalid("the integration was removed")

    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_validate_actions_config", _broken
    )

    _press(binding, "double_press")
    _drain(binding)

    assert _FakeScript.built == []
    last = binding._report_activity.call_args_list[-1]
    assert last.args[0] == "failed"
    assert last.kwargs["reason"] == "invalid_actions"


def test_a_gesture_set_to_run_with_no_sequence_is_skipped(monkeypatch) -> None:
    binding = _sequence_binding(monkeypatch, "double_press")
    binding._sequences.clear()

    _press(binding, "double_press")

    assert binding.pending == []
    last = binding._report_activity.call_args_list[-1]
    assert (last.args[0], last.kwargs["reason"]) == ("skipped", "actions_missing")


def test_unloading_the_binding_stops_what_its_sequences_still_do(monkeypatch) -> None:
    binding = _sequence_binding(monkeypatch, "double_press")
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_dispatcher_connect",
        lambda *_args: Mock(),
    )
    unsubscribe = binding.async_attach()
    _press(binding, "double_press")
    _drain(binding)

    unsubscribe()
    _drain(binding)

    [script] = _FakeScript.built
    assert script.stopped


def test_a_sequence_on_a_double_press_rules_out_the_instant_response(
    monkeypatch,
) -> None:
    binding = _sequence_binding(
        monkeypatch,
        "double_press",
        button_response="instant",
        hold_action="none",
    )

    assert binding._instant_single is False


def test_two_quick_first_presses_share_one_script_so_their_runs_queue(
    monkeypatch,
) -> None:
    """Both would build a script while the first awaits its validation."""
    import asyncio

    binding = _sequence_binding(monkeypatch, "double_press")

    async def _slow_validate(hass, actions):
        await asyncio.sleep(0)
        return actions

    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_validate_actions_config",
        _slow_validate,
    )
    _press(binding, "double_press")
    _press(binding, "double_press")

    async def _both() -> None:
        first, second = binding.pending
        binding.pending.clear()
        await asyncio.gather(first, second)

    asyncio.run(_both())
    _drain(binding)

    [script] = _FakeScript.built
    assert len(script.runs) == 2


def test_nothing_starts_after_the_binding_was_unloaded_during_a_build(
    monkeypatch,
) -> None:
    binding = _sequence_binding(monkeypatch, "double_press")
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_dispatcher_connect",
        lambda *_args: Mock(),
    )
    unsubscribe = binding.async_attach()
    _press(binding, "double_press")

    unsubscribe()
    _drain(binding)

    assert all(not script.runs for script in _FakeScript.built)


# -- multi-light bindings ------------------------------------------------------
#
# One binding, several lights. The binding reads the lights only when it has
# nothing tracked, then keeps one brightness and sends that same value to every
# light. A light that acknowledges late is catching up, not changing anything.

_LIGHTS = ["light.left", "light.middle", "light.right"]


def _lights_binding(monkeypatch, levels: dict[str, Any], **overrides):
    """A multi-light binding over real-looking per-entity states."""
    binding, interval_unsub, watchdog_unsub = _binding(
        monkeypatch,
        **{
            CONF_TARGET: list(levels),
            CONF_TRANSITION: 0.0,
            CONF_STEP: 3,
            CONF_ACCELERATION: 0,
            CONF_HOLD_ACTION: HOLD_NONE,
            **overrides,
        },
    )
    del binding._rotate_by  # the real rotation path, not the helper's mock
    states: dict[str, Any] = {}

    def _set(entity_id: str, level: Any) -> SimpleNamespace:
        if isinstance(level, tuple):
            state = SimpleNamespace(
                entity_id=entity_id, state=level[0], attributes=dict(level[1])
            )
        elif isinstance(level, dict):
            state = SimpleNamespace(
                entity_id=entity_id, state="on", attributes=dict(level)
            )
        elif level is None or isinstance(level, str):
            state = SimpleNamespace(
                entity_id=entity_id, state=level or "off", attributes={}
            )
        else:
            state = SimpleNamespace(
                entity_id=entity_id, state="on", attributes={"brightness": level}
            )
        states[entity_id] = state
        return state

    for entity_id, level in levels.items():
        _set(entity_id, level)
    binding.hass.states.get = Mock(side_effect=states.get)
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )

    def report(entity_id: str, level: Any) -> None:
        state = _set(entity_id, level)
        binding._handle_target_state_change(
            SimpleNamespace(data={"entity_id": entity_id, "new_state": state})
        )

    return binding, now, report


def _last_payload(binding: LightBinding) -> dict[str, Any]:
    return binding.hass.services.async_call.call_args.args[2]


def test_one_scroll_sends_one_value_to_every_light(monkeypatch) -> None:
    binding, _now, _report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))

    binding._rotate_by(1, False)

    payload = _last_payload(binding)
    assert payload["entity_id"] == _LIGHTS
    assert payload["brightness"] == round(200 - 7.65)
    assert binding.hass.services.async_call.call_count == 1


def test_lights_at_different_levels_start_from_their_mean(monkeypatch) -> None:
    """Like a light group: the lit lights' mean, and the dark one joins in."""
    binding, _now, _report = _lights_binding(
        monkeypatch, {"light.left": 100, "light.middle": 200, "light.right": None}
    )

    binding._rotate_by(1, True)

    payload = _last_payload(binding)
    assert payload["entity_id"] == ["light.left", "light.middle", "light.right"]
    assert payload["brightness"] == round(150 + 7.65)


def test_a_lagging_light_does_not_make_the_next_gesture_jump(monkeypatch) -> None:
    """The reported multi-light jump, end to end.

    Three lights are scrolled down together. Two acknowledge promptly; the
    third reports a level from the middle of its fade only after the scroll
    and its transition window are long over. The next gesture must continue
    from the brightness the binding sent, not restart from that bulb.
    """
    binding, now, report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 255))

    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    for notch in range(10):
        now[0] = notch * 0.2
        binding._rotate_by(1, False)
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "multi_press_complete", 2)
    sent = round(255 - 10 * 7.65)
    assert _last_payload(binding)["brightness"] == sent

    now[0] = 2.5
    report("light.left", sent)
    report("light.middle", sent)
    # Well after the scroll and its transition: the slow bulb, still fading.
    now[0] = 6.0
    report("light.right", 214)
    assert binding._tracked == pytest.approx(255 - 10 * 7.65)

    # Long enough that a single-target binding would re-read the light.
    now[0] = 12.0
    binding._rotate_by(1, False)

    assert _last_payload(binding)["brightness"] == round(255 - 11 * 7.65)


def test_the_tracked_level_outlives_an_idle_pause(monkeypatch) -> None:
    """With several lights, brightness is not re-read just because time passed."""
    binding, now, _report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._rotate_by(1, False)
    tracked = binding._tracked

    # Every light still claims the old level, as stale state would.
    now[0] = 20.0
    binding._rotate_by(1, False)

    assert _last_payload(binding)["brightness"] == round(tracked - 7.65)


def test_the_tracked_level_does_not_outlive_a_long_pause(monkeypatch) -> None:
    """After half a minute nothing vouches for it, so the lights are read again."""
    binding, now, _report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._rotate_by(1, False)

    now[0] = 60.0
    binding._rotate_by(1, False)

    # The lights still report 200: read again, not 7.65 below the tracked 192.
    assert _last_payload(binding)["brightness"] == round(200 - 7.65)


def test_a_light_changed_elsewhere_still_takes_over(monkeypatch) -> None:
    """A light that settles off its own path was changed by someone else."""
    binding, now, report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._rotate_by(1, False)

    now[0] = 5.0
    report("light.left", 30)
    assert binding._tracked is None

    now[0] = 6.0
    binding._rotate_by(1, False)
    # The next read is the group mean (143) of the three, one of them now at 30.
    assert _last_payload(binding)["brightness"] == round(143 - 7.65)


def test_switching_the_lights_off_elsewhere_is_honoured(monkeypatch) -> None:
    binding, now, report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._rotate_by(1, False)

    now[0] = 5.0
    for entity_id in _LIGHTS:
        report(entity_id, None)

    assert binding._tracked is None
    binding._rotate_by(1, False)
    # Scrolling down does not switch dark lights on.
    assert binding.hass.services.async_call.call_count == 1


def test_an_unavailable_light_is_left_out_without_a_jump(monkeypatch) -> None:
    binding, now, report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._rotate_by(1, False)
    tracked = binding._tracked

    now[0] = 1.0
    report("light.middle", "unavailable")
    assert binding._tracked == tracked

    binding._rotate_by(1, False)
    payload = _last_payload(binding)
    assert payload["entity_id"] == ["light.left", "light.right"]
    assert payload["brightness"] == round(tracked - 7.65)

    # It comes back at whatever level it had: the next command realigns it
    # instead of the binding resyncing everything to it.
    now[0] = 2.0
    report("light.middle", 255)
    binding._rotate_by(1, False)
    payload = _last_payload(binding)
    assert payload["entity_id"] == _LIGHTS
    assert payload["brightness"] == round(tracked - 2 * 7.65)


def test_every_light_unavailable_stops_the_binding(monkeypatch) -> None:
    binding, now, report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._rotate_by(1, False)

    for entity_id in _LIGHTS:
        report(entity_id, "unavailable")

    assert binding._tracked is None
    assert binding._rotate_by(1, False) is False
    assert binding.hass.services.async_call.call_count == 1


def test_a_short_press_switches_the_lights_as_one(monkeypatch) -> None:
    """Toggle must not invert a mixed set: any light on means all go off."""
    binding, _now, report = _lights_binding(
        monkeypatch, {"light.left": 120, "light.middle": None, "light.right": None}
    )

    binding._single_press()
    domain, service, payload = binding.hass.services.async_call.call_args.args[:3]
    assert (domain, service) == ("homeassistant", "turn_off")
    assert payload["entity_id"] == _LIGHTS

    report("light.left", None)
    binding._single_press()
    domain, service, payload = binding.hass.services.async_call.call_args.args[:3]
    assert (domain, service) == ("homeassistant", "turn_on")
    assert payload["entity_id"] == _LIGHTS


def test_an_explicit_click_target_is_still_used_alone(monkeypatch) -> None:
    binding, _now, _report = _lights_binding(
        monkeypatch,
        dict.fromkeys(_LIGHTS, 200),
        **{CONF_CLICK_TARGET: "light.left"},
    )

    binding._single_press()
    assert binding.hass.services.async_call.call_count == 1

    _domain, service, payload = binding.hass.services.async_call.call_args.args[:3]
    assert service == "toggle"
    assert payload["entity_id"] == "light.left"


def test_several_targets_outside_a_light_mode_are_disabled(monkeypatch) -> None:
    binding, _i, _w = _binding(
        monkeypatch,
        **{CONF_TARGET: ["cover.a", "cover.b"], CONF_MODE: MODE_COVER},
    )

    assert binding._mode_target_valid is False


def test_a_single_target_list_behaves_like_the_string(monkeypatch) -> None:
    """A one-entity list is the historic binding, including its payload."""
    binding, _now, _report = _lights_binding(monkeypatch, {"light.left": 200})

    binding._rotate_by(1, False)

    assert binding._multi is False
    assert _last_payload(binding)["entity_id"] == "light.left"


def test_a_multi_light_trace_describes_every_light(monkeypatch) -> None:
    binding, _now, _report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))

    config = binding.trace_config()

    assert config["target"] == "light.left"
    assert config["targets"] == _LIGHTS


def _press_once(binding: LightBinding) -> None:
    binding._handle_action(_action(ACTION_PRESS, presses=1))


def test_a_short_press_that_switches_the_lights_off_resets_the_level(
    monkeypatch,
) -> None:
    """The next scroll down must not relight what the press switched off."""
    binding, now, report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_by(1, False)
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "multi_press_complete", 2)

    now[0] = 0.4  # inside the scroll-authority grace
    _press_once(binding)
    assert binding._tracked is None
    for entity_id in _LIGHTS:
        report(entity_id, None)  # off, reported while the scroll still owns it

    calls = binding.hass.services.async_call.call_count
    now[0] = 5.0
    binding._rotate_by(1, False)

    assert binding.hass.services.async_call.call_count == calls


def test_every_light_going_off_is_honoured_inside_the_scroll_window(
    monkeypatch,
) -> None:
    binding, now, report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_by(1, False)

    now[0] = 0.2
    for entity_id in _LIGHTS:
        report(entity_id, None)

    assert binding._tracked is None


def _colour_lights(monkeypatch, hues: dict[str, tuple[float, float]], **overrides):
    return _lights_binding(
        monkeypatch,
        {entity_id: {"hs_color": list(colour)} for entity_id, colour in hues.items()},
        **{CONF_MODE: MODE_COLOR, CONF_STEP: 10, **overrides},
    )


def test_a_hue_between_the_last_report_and_the_command_is_catching_up(
    monkeypatch,
) -> None:
    binding, now, report = _colour_lights(
        monkeypatch, {"light.a": (0.0, 80.0), "light.b": (0.0, 80.0)}
    )
    binding._rotate_by(1, True)  # sends hue 36 to both
    assert binding._tracked == pytest.approx(36.0)

    now[0] = 6.0  # past the transition and the scroll window
    report("light.a", {"hs_color": [18.0, 80.0]})

    assert binding._tracked == pytest.approx(36.0)


def test_a_hue_off_the_path_still_counts_as_an_outside_change(monkeypatch) -> None:
    binding, now, report = _colour_lights(
        monkeypatch, {"light.a": (0.0, 80.0), "light.b": (0.0, 80.0)}
    )
    binding._rotate_by(1, True)

    now[0] = 6.0
    report("light.a", {"hs_color": [200.0, 80.0]})

    assert binding._tracked is None


def test_a_hue_across_the_wrap_is_on_the_path(monkeypatch) -> None:
    binding, now, report = _colour_lights(
        monkeypatch, {"light.a": (350.0, 80.0), "light.b": (350.0, 80.0)}
    )
    binding._rotate_by(1, True)  # 350 -> 26, through 0

    now[0] = 6.0
    report("light.a", {"hs_color": [5.0, 80.0]})

    assert binding._tracked == pytest.approx(26.0)


def test_the_starting_hue_is_the_mean_of_the_lit_lights(monkeypatch) -> None:
    """Not the first light's hue: 350 and 10 average to 0, not to 350 or 180."""
    binding, _now, _report = _colour_lights(
        monkeypatch, {"light.a": (350.0, 40.0), "light.b": (10.0, 80.0)}
    )

    binding._rotate_by(1, True)

    hue, saturation = _last_payload(binding)["hs_color"]
    assert hue == pytest.approx(36.0)  # mean 0 plus one 36-degree notch
    assert saturation == pytest.approx(60.0)


def _kelvin(low: int, high: int, now: int | None = None) -> dict[str, Any]:
    attributes: dict[str, Any] = {
        "min_color_temp_kelvin": low,
        "max_color_temp_kelvin": high,
    }
    if now is not None:
        attributes["color_temp_kelvin"] = now
    return attributes


def test_an_off_light_limits_the_shared_colour_temperature(monkeypatch) -> None:
    binding, _now, _report = _lights_binding(
        monkeypatch,
        {
            "light.a": _kelvin(2700, 6500, 3900),
            "light.b": ("off", _kelvin(2000, 4000)),
        },
        **{CONF_MODE: MODE_COLOR_TEMP, CONF_STEP: 50},
    )

    binding._rotate_by(1, True)

    payload = _last_payload(binding)
    assert payload["entity_id"] == ["light.a", "light.b"]
    assert payload["color_temp_kelvin"] == 4000  # the lower of the two maxima


def test_lights_with_no_colour_temperature_in_common_are_not_commanded(
    monkeypatch, caplog
) -> None:
    binding, _now, _report = _lights_binding(
        monkeypatch,
        {
            "light.a": _kelvin(2000, 3000, 2500),
            "light.b": _kelvin(4000, 6500, 5000),
        },
        **{CONF_MODE: MODE_COLOR_TEMP},
    )

    binding._rotate_by(1, True)

    assert binding.hass.services.async_call.call_count == 0
    assert "no colour temperature in common" in caplog.text


def test_a_light_that_is_off_joins_the_others_at_the_maximum(monkeypatch) -> None:
    """At the limit the value no longer changes, but the dark light must follow."""
    binding, _now, _report = _lights_binding(
        monkeypatch,
        {"light.a": 255, "light.b": None},
        **{CONF_MODE: MODE_BRIGHTNESS},
    )

    binding._rotate_by(1, True)

    payload = _last_payload(binding)
    assert payload["entity_id"] == ["light.a", "light.b"]
    assert payload["brightness"] == 255


def test_lights_all_at_the_maximum_are_not_commanded_again(monkeypatch) -> None:
    binding, _now, _report = _lights_binding(
        monkeypatch, {"light.a": 255, "light.b": 255}
    )

    binding._rotate_by(1, True)

    assert binding.hass.services.async_call.call_count == 0


def test_a_light_unavailable_at_start_does_not_move_the_others(monkeypatch) -> None:
    binding, now, report = _lights_binding(
        monkeypatch, {"light.a": 200, "light.b": "unavailable"}
    )
    binding._seed_rejoining()
    binding._rotate_by(1, False)
    tracked = binding._tracked

    now[0] = 6.0
    report("light.b", 30)  # it wakes up somewhere else entirely

    assert binding._tracked == tracked


def test_attaching_marks_the_lights_that_are_already_unavailable(monkeypatch) -> None:
    binding, _now, _report = _lights_binding(
        monkeypatch, {"light.a": 200, "light.b": "unavailable"}
    )

    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_dispatcher_connect",
        lambda *_args: Mock(),
    )

    unsubscribe = binding.async_attach()

    assert binding._rejoining == {"light.b"}
    unsubscribe()


def test_a_rejected_dispatch_makes_the_next_gesture_read_the_lights(
    monkeypatch,
) -> None:
    binding, _now, _report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._rotate_by(1, False)
    assert binding._tracked is not None

    async def _rejected() -> None:
        raise RuntimeError("rejected")

    asyncio.run(
        binding._async_dispatch_service(
            "light", "turn_on", _rejected(), result={}, action=None
        )
    )

    assert binding._tracked is None


def test_only_the_click_targets_reports_time_the_latency_trace(monkeypatch) -> None:
    binding, _now, report = _lights_binding(
        monkeypatch, dict.fromkeys(_LIGHTS, 200), **{CONF_CLICK_TARGET: "light.right"}
    )
    binding._handle_latency_target_state_change = Mock()

    report("light.left", 200)
    report("light.right", 200)

    assert binding._handle_latency_target_state_change.call_count == 1


def test_a_light_that_is_off_joins_at_the_colour_temperature_limit(
    monkeypatch,
) -> None:
    binding, _now, _report = _lights_binding(
        monkeypatch,
        {
            "light.a": _kelvin(2700, 6500, 6500),
            "light.b": ("off", _kelvin(2700, 6500)),
        },
        **{CONF_MODE: MODE_COLOR_TEMP},
    )

    binding._rotate_by(1, True)

    payload = _last_payload(binding)
    assert payload["entity_id"] == ["light.a", "light.b"]
    assert payload["color_temp_kelvin"] == 6500


def test_late_reports_do_not_drift_the_saturation(monkeypatch) -> None:
    binding, now, report = _colour_lights(
        monkeypatch, {"light.a": (0.0, 80.0), "light.b": (0.0, 40.0)}
    )
    binding._rotate_by(1, True)
    first = _last_payload(binding)["hs_color"][1]
    assert first == pytest.approx(60.0)

    now[0] = 1.0
    report("light.a", {"hs_color": [36.0, 60.0]})  # one acknowledged, one did not
    binding._rotate_by(1, True)

    assert _last_payload(binding)["hs_color"][1] == pytest.approx(60.0)


def test_a_light_without_kelvin_bounds_keeps_the_fallback_range(monkeypatch) -> None:
    binding, _now, _report = _lights_binding(
        monkeypatch,
        {
            "light.a": {"color_temp_kelvin": 5000},
            "light.b": _kelvin(2000, 9000, 5000),
        },
        **{CONF_MODE: MODE_COLOR_TEMP, CONF_STEP: 100},
    )

    binding._rotate_by(1, True)

    from custom_components.ikea_bilresa.binding import FALLBACK_MAX_KELVIN

    assert _last_payload(binding)["color_temp_kelvin"] <= FALLBACK_MAX_KELVIN


def test_a_single_light_press_cancels_a_rotation_still_queued(monkeypatch) -> None:
    """A pending brightness command must not relight a single light after a press."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, click_action="off"
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 5.0
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 200}
    )

    binding._rotate_brightness(1, up=False)  # dispatched immediately
    now[0] = 0.05
    binding._rotate_brightness(1, up=False)  # waiting to be sent
    assert binding._pending_command is not None

    binding._handle_action(_action(ACTION_PRESS, presses=1))  # turn the light off

    assert _service_calls(binding)[-1][:2] == ("homeassistant", "turn_off")
    assert binding._pending_command is None
    assert binding._tracked is None
    calls_after_press = binding.hass.services.async_call.call_count
    binding._flush_pending_command()
    assert binding.hass.services.async_call.call_count == calls_after_press


def test_a_single_light_sequence_cancels_a_rotation_still_queued(monkeypatch) -> None:
    """A gesture sequence may turn off the light before a queued dim is sent."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch,
        click_action="run",
        click_sequence=[
            {"action": "light.turn_off", "target": {"entity_id": "light.test"}}
        ],
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 5.0
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 200}
    )
    binding._rotate_brightness(1, up=False)
    now[0] = 0.05
    binding._rotate_brightness(1, up=False)
    assert binding._pending_command is not None

    binding._handle_action(_action(ACTION_PRESS, presses=1))

    assert binding._pending_command is None
    calls_after_press = binding.hass.services.async_call.call_count
    binding._flush_pending_command()
    assert binding.hass.services.async_call.call_count == calls_after_press


def test_unavailable_single_light_press_does_not_cancel_pending_command(
    monkeypatch,
) -> None:
    """A skipped press should not itself discard a pending rotation."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, click_action="off"
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 5.0
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 200}
    )
    binding._rotate_brightness(1, up=False)
    now[0] = 0.05
    binding._rotate_brightness(1, up=False)
    pending = binding._pending_command
    assert pending is not None

    binding.hass.states.get.return_value = SimpleNamespace(
        state="unavailable", attributes={}
    )
    binding._handle_action(_action(ACTION_PRESS, presses=1))

    assert binding._pending_command == pending
    assert len(_service_calls(binding)) == 1


def test_a_scene_press_cancels_queued_dimming_for_one_light(monkeypatch) -> None:
    """Scene activation may change the rotating light behind a pending dim."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, scenes=["scene.night"]
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 5.0
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 200}
    )
    binding._rotate_brightness(1, up=False)
    now[0] = 0.05
    binding._rotate_brightness(1, up=False)
    assert binding._pending_command is not None

    binding._handle_action(_action(ACTION_PRESS, presses=1))

    assert _service_calls(binding)[-1][:2] == ("scene", "turn_on")
    assert binding._pending_command is None
    assert binding._tracked is None


def test_play_pause_keeps_queued_volume_change(monkeypatch) -> None:
    """Playback changes neither volume_level nor a queued volume_set."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch,
        **{
            CONF_TARGET: "media_player.test",
            CONF_MODE: MODE_VOLUME,
            "click_action": "play_pause",
        },
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 5.0
    binding.hass.states.get.return_value = SimpleNamespace(
        state="playing", attributes={"volume_level": 0.5}
    )
    binding._rotate_volume(1, up=True)
    now[0] = 0.05
    binding._rotate_volume(1, up=True)
    pending = binding._pending_command
    tracked = binding._tracked
    assert pending is not None

    binding._handle_action(_action(ACTION_PRESS, presses=1))

    assert _service_calls(binding)[-1][:2] == ("media_player", "media_play_pause")
    assert binding._pending_command == pending
    assert binding._tracked == tracked


def test_missing_action_sequence_does_not_cancel_queued_rotation(monkeypatch) -> None:
    """A missing sequence never dispatches, so it must not erase queued dimming."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, click_action="run"
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 5.0
    binding.hass.states.get.return_value = SimpleNamespace(
        state="on", attributes={"brightness": 200}
    )
    binding._rotate_brightness(1, up=False)
    now[0] = 0.05
    binding._rotate_brightness(1, up=False)
    pending = binding._pending_command
    tracked = binding._tracked
    assert pending is not None

    binding._handle_action(_action(ACTION_PRESS, presses=1))

    assert binding._pending_command == pending
    assert binding._tracked == tracked
    assert len(_service_calls(binding)) == 1


@pytest.mark.parametrize(
    ("press_action", "expected_domain", "expected_service", "should_cancel"),
    [
        ("off", "homeassistant", "turn_off", True),
        ("mute_toggle", "media_player", "volume_mute", False),
    ],
)
def test_media_power_off_cancels_but_mute_preserves_queued_volume(
    monkeypatch, press_action, expected_domain, expected_service, should_cancel
) -> None:
    """Power-off invalidates pending volume, but mute does not change its level."""
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch,
        **{
            CONF_TARGET: "media_player.test",
            CONF_MODE: MODE_VOLUME,
            "click_action": press_action,
        },
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 5.0
    binding.hass.states.get.return_value = SimpleNamespace(
        state="playing",
        attributes={"volume_level": 0.5, "is_volume_muted": False},
    )
    binding._rotate_volume(1, up=True)
    now[0] = 0.05
    binding._rotate_volume(1, up=True)
    pending = binding._pending_command
    tracked = binding._tracked
    assert pending is not None

    binding._handle_action(_action(ACTION_PRESS, presses=1))

    assert _service_calls(binding)[-1][:2] == (expected_domain, expected_service)
    if should_cancel:
        assert binding._pending_command is None
        assert binding._tracked is None
    else:
        assert binding._pending_command == pending
        assert binding._tracked == tracked


# -- two bindings on one light -------------------------------------------------
#
# A press of one binding must also cancel a rotation another binding still has
# queued for the same light, or the older value relights it (issue #63).


def _signal_bus(monkeypatch) -> dict[str, list]:
    """Deliver dispatcher signals between bindings, as Home Assistant does.

    Install it after the bindings are made: ``_binding`` mocks the sender.
    """
    targets: dict[str, list] = {}

    def connect(_hass, signal, target):
        targets.setdefault(signal, []).append(target)
        return lambda: targets[signal].remove(target)

    def send(_hass, signal, *args):
        for target in list(targets.get(signal, [])):
            target(*args)

    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_dispatcher_connect", connect
    )
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_dispatcher_send", send
    )
    return targets


def _clock(monkeypatch) -> list[float]:
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    return now


def _queue_rotation(binding, now: list[float], rotate: str, state) -> None:
    """Send one rotation at once and queue a second one behind it."""
    binding._min_command_interval = 5.0
    binding.hass.states.get.return_value = state
    getattr(binding, rotate)(1, up=False)
    now[0] += 0.05
    getattr(binding, rotate)(1, up=False)
    assert binding._pending_command is not None


_LIT = SimpleNamespace(state="on", attributes={"brightness": 200})


def test_a_press_of_another_binding_cancels_a_rotation_still_queued(
    monkeypatch,
) -> None:
    """Wheel A dims, wheel B turns the same light off; A must not relight it."""
    now = _clock(monkeypatch)
    dimmer, _i, _w = _binding(monkeypatch)
    switch, _i2, _w2 = _binding(monkeypatch, **{CONF_CHANNEL: 2, "click_action": "off"})
    _signal_bus(monkeypatch)
    dimmer.async_attach()
    switch.async_attach()
    _queue_rotation(dimmer, now, "_rotate_brightness", _LIT)
    switch.hass.states.get.return_value = _LIT

    switch._handle_action(_action(ACTION_PRESS, presses=1))

    assert _service_calls(switch)[-1][:2] == ("homeassistant", "turn_off")
    assert dimmer._pending_command is None
    assert dimmer._tracked is None
    calls = len(_service_calls(dimmer))
    dimmer._flush_pending_command()
    assert len(_service_calls(dimmer)) == calls


@pytest.mark.parametrize(
    ("acted_on", "cancels"), [("light.test", True), ("light.other", False)]
)
def test_actions_of_another_binding_cancel_a_rotation_only_for_their_light(
    monkeypatch, acted_on: str, cancels: bool
) -> None:
    now = _clock(monkeypatch)
    dimmer, _i, _w = _binding(monkeypatch)
    runner = _sequence_binding(
        monkeypatch,
        "short_press",
        [{"action": "light.turn_off", "target": {"entity_id": acted_on}}],
        **{CONF_CHANNEL: 2, CONF_TARGET: "light.elsewhere"},
    )
    _signal_bus(monkeypatch)
    dimmer.async_attach()
    runner.async_attach()
    _queue_rotation(dimmer, now, "_rotate_brightness", _LIT)
    pending = dimmer._pending_command

    _press(runner, "short_press")
    _drain(runner)

    assert _FakeScript.built[0].runs
    assert dimmer._pending_command == (None if cancels else pending)


def test_a_binding_ignores_its_own_signal(monkeypatch) -> None:
    """A press on a group holding the light keeps this binding's queue, as before.

    Only another binding's press cancels through the signal; the binding's own
    presses keep the rules of issue #59.
    """
    now = _clock(monkeypatch)
    binding, _i, _w = _binding(monkeypatch, **{CONF_DOUBLE_TARGET: "light.group"})
    _signal_bus(monkeypatch)
    binding.async_attach()
    _queue_rotation(binding, now, "_rotate_brightness", _LIT)
    pending = binding._pending_command
    group = SimpleNamespace(state="on", attributes={"entity_id": ["light.test"]})
    binding.hass.states.get = Mock(
        side_effect=lambda entity: group if entity == "light.group" else _LIT
    )

    binding._handle_action(_action(ACTION_PRESS, presses=2))

    assert _service_calls(binding)[-1][:2] == ("homeassistant", "toggle")
    assert binding._pending_command == pending


def test_a_press_of_another_binding_on_another_light_keeps_the_queue(
    monkeypatch,
) -> None:
    now = _clock(monkeypatch)
    dimmer, _i, _w = _binding(monkeypatch)
    switch, _i2, _w2 = _binding(
        monkeypatch,
        **{CONF_CHANNEL: 2, CONF_TARGET: "light.other", "click_action": "off"},
    )
    _signal_bus(monkeypatch)
    dimmer.async_attach()
    switch.async_attach()
    _queue_rotation(dimmer, now, "_rotate_brightness", _LIT)
    pending, tracked = dimmer._pending_command, dimmer._tracked
    switch.hass.states.get.return_value = _LIT

    switch._handle_action(_action(ACTION_PRESS, presses=1))

    assert _service_calls(switch)[-1] == (
        "homeassistant",
        "turn_off",
        {"entity_id": "light.other"},
    )
    assert dimmer._pending_command == pending
    assert dimmer._tracked == tracked


def test_a_press_on_a_nested_group_of_the_light_cancels_the_queue(
    monkeypatch,
) -> None:
    now = _clock(monkeypatch)
    dimmer, _i, _w = _binding(monkeypatch)
    switch, _i2, _w2 = _binding(
        monkeypatch,
        **{CONF_CHANNEL: 2, CONF_CLICK_TARGET: "light.house", "click_action": "off"},
    )
    groups = {
        # A group listing itself must not loop.
        "light.house": ["light.house", "light.room"],
        "light.room": ["light.test"],
    }
    switch.hass.states.get = Mock(
        side_effect=lambda entity: SimpleNamespace(
            state="on", attributes={"entity_id": groups.get(entity, [])}
        )
    )
    _signal_bus(monkeypatch)
    dimmer.async_attach()
    switch.async_attach()
    _queue_rotation(dimmer, now, "_rotate_brightness", _LIT)

    switch._handle_action(_action(ACTION_PRESS, presses=1))

    assert _service_calls(switch)[-1][2] == {"entity_id": "light.house"}
    assert dimmer._pending_command is None


def test_a_press_on_a_light_of_a_rotated_group_cancels_the_queue(
    monkeypatch,
) -> None:
    now = _clock(monkeypatch)
    dimmer, _i, _w = _binding(monkeypatch, **{CONF_TARGET: "light.group"})
    switch, _i2, _w2 = _binding(
        monkeypatch,
        **{CONF_CHANNEL: 2, CONF_CLICK_TARGET: "light.test", "click_action": "off"},
    )
    _signal_bus(monkeypatch)
    dimmer.async_attach()
    switch.async_attach()
    group = SimpleNamespace(
        state="on",
        attributes={"brightness": 200, "entity_id": ["light.test", "light.two"]},
    )
    _queue_rotation(dimmer, now, "_rotate_brightness", group)
    switch.hass.states.get.return_value = _LIT

    switch._handle_action(_action(ACTION_PRESS, presses=1))

    assert dimmer._pending_command is None


def test_actions_on_an_area_of_the_light_cancel_the_queue(monkeypatch) -> None:
    from homeassistant.helpers.target import SelectedEntities

    now = _clock(monkeypatch)
    dimmer, _i, _w = _binding(monkeypatch)
    runner = _sequence_binding(
        monkeypatch,
        "short_press",
        [{"action": "light.turn_off", "target": {"area_id": "living_room"}}],
        **{CONF_CHANNEL: 2, CONF_TARGET: "light.elsewhere"},
    )
    areas = {"living_room": {"light.test"}}

    def _extract(_hass, selection):
        return SelectedEntities(
            indirectly_referenced=set().union(
                *(areas.get(area, set()) for area in selection.area_ids)
            )
        )

    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_extract_referenced_entity_ids",
        _extract,
    )
    _signal_bus(monkeypatch)
    dimmer.async_attach()
    runner.async_attach()
    _queue_rotation(dimmer, now, "_rotate_brightness", _LIT)

    _press(runner, "short_press")
    _drain(runner)

    assert dimmer._pending_command is None


@pytest.mark.parametrize(
    ("press_action", "cancels"), [("mute_toggle", False), ("off", True)]
)
def test_another_binding_mutes_without_cancelling_queued_volume(
    monkeypatch, press_action: str, cancels: bool
) -> None:
    now = _clock(monkeypatch)
    playing = SimpleNamespace(
        state="playing", attributes={"volume_level": 0.5, "is_volume_muted": False}
    )
    volume, _i, _w = _binding(
        monkeypatch, **{CONF_TARGET: "media_player.test", CONF_MODE: MODE_VOLUME}
    )
    remote, _i2, _w2 = _binding(
        monkeypatch,
        **{
            CONF_CHANNEL: 2,
            CONF_TARGET: "light.other",
            CONF_CLICK_TARGET: "media_player.test",
            "click_action": press_action,
        },
    )
    _signal_bus(monkeypatch)
    volume.async_attach()
    remote.async_attach()
    _queue_rotation(volume, now, "_rotate_volume", playing)
    pending = volume._pending_command
    remote.hass.states.get.return_value = playing

    remote._handle_action(_action(ACTION_PRESS, presses=1))

    assert _service_calls(remote)
    assert volume._pending_command == (None if cancels else pending)


def test_unloading_a_binding_releases_its_command_signal(monkeypatch) -> None:
    from custom_components.ikea_bilresa.const import SIGNAL_TARGETS_COMMANDED

    binding, _i, _w = _binding(monkeypatch)
    bus = _signal_bus(monkeypatch)
    unsubscribe = binding.async_attach()
    assert bus[SIGNAL_TARGETS_COMMANDED] == [binding._handle_targets_commanded]

    unsubscribe()

    assert bus[SIGNAL_TARGETS_COMMANDED] == []


def test_a_press_cancels_a_rotation_still_queued(monkeypatch) -> None:
    """A coalesced value must not fire afterwards and relight the lights."""
    binding, _now, _report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._min_command_interval = 5.0
    binding._rotate_by(1, False)  # sent at once
    binding._rotate_by(1, False)  # queued behind it
    assert binding._pending_command is not None

    _press_once(binding)
    calls = binding.hass.services.async_call.call_count
    binding._flush_pending_command()

    assert binding._pending_command is None
    assert binding.hass.services.async_call.call_count == calls


def test_a_scroll_right_after_a_press_off_does_not_relight_the_lights(
    monkeypatch,
) -> None:
    """The lights have not reported off yet; the press is what counts."""
    binding, now, _report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._rotate_by(1, False)
    now[0] = 1.0
    _press_once(binding)  # off: the mocked lights still say 'on'
    calls = binding.hass.services.async_call.call_count

    now[0] = 1.5
    binding._rotate_by(1, False)

    assert binding.hass.services.async_call.call_count == calls


def test_a_failed_older_call_does_not_discard_a_newer_level(monkeypatch) -> None:
    binding, _now, _report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._min_command_interval = 0.0
    binding._rotate_by(1, False)
    older = binding._command_seq
    binding._rotate_by(1, False)
    assert binding._command_seq == older + 1

    async def _rejected() -> None:
        raise RuntimeError("rejected")

    asyncio.run(
        binding._async_dispatch_service(
            "light", "turn_on", _rejected(), result={}, action=None, seq=older
        )
    )

    assert binding._tracked is not None


def test_scrolling_up_switches_on_lights_that_are_all_off(monkeypatch) -> None:
    binding, _now, _report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, None))

    binding._rotate_by(1, True)

    payload = _last_payload(binding)
    assert payload["entity_id"] == _LIGHTS
    assert payload["brightness"] > 0


def test_scrolling_down_does_not_switch_on_lights_that_are_all_off(
    monkeypatch,
) -> None:
    binding, _now, _report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, None))

    binding._rotate_by(1, False)

    assert binding.hass.services.async_call.call_count == 0


def test_a_light_at_another_level_still_gets_the_value_at_the_maximum(
    monkeypatch,
) -> None:
    binding, _now, report = _lights_binding(
        monkeypatch, {"light.a": 255, "light.b": 255}
    )
    binding._rotate_by(1, True)
    assert binding.hass.services.async_call.call_count == 0
    binding._rejoining.add("light.b")
    report("light.b", 100)  # it came back at its own level
    assert binding._tracked == pytest.approx(255)

    binding._rotate_by(1, True)

    payload = _last_payload(binding)
    assert payload["entity_id"] == ["light.a", "light.b"]
    assert payload["brightness"] == 255


def test_one_light_off_the_path_takes_over_even_mid_scroll(monkeypatch) -> None:
    binding, now, report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_by(1, False)

    now[0] = 0.2
    report("light.left", 30)

    assert binding._tracked is None


def test_running_actions_invalidates_the_tracked_level(monkeypatch) -> None:
    binding, _now, _report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._sequences["short_press"] = [
        {"action": "light.turn_off", "target": {"entity_id": "light.left"}}
    ]
    binding._rotate_by(1, False)
    assert binding._tracked is not None

    binding._run_sequence("short_press")

    assert binding._tracked is None


def test_a_hue_half_way_round_is_on_the_path_either_way(monkeypatch) -> None:
    binding, now, report = _colour_lights(
        monkeypatch,
        {"light.a": (0.0, 80.0), "light.b": (0.0, 80.0)},
        **{CONF_STEP: 50},
    )
    binding._rotate_by(1, True)  # 0 -> 180
    assert binding._tracked == pytest.approx(180.0)

    now[0] = 6.0
    report("light.a", {"hs_color": [90.0, 80.0]})

    assert binding._tracked == pytest.approx(180.0)


def test_every_light_going_off_cancels_a_rotation_still_queued(monkeypatch) -> None:
    binding, now, report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._min_command_interval = 5.0
    binding._rotate_by(1, False)
    binding._rotate_by(1, False)
    assert binding._pending_command is not None

    now[0] = 2.0
    for entity_id in _LIGHTS:
        report(entity_id, None)

    assert binding._pending_command is None


def test_a_failed_call_keeps_the_level_while_a_newer_one_is_queued(
    monkeypatch,
) -> None:
    binding, _now, _report = _lights_binding(monkeypatch, dict.fromkeys(_LIGHTS, 200))
    binding._min_command_interval = 5.0
    binding._rotate_by(1, False)
    sent = binding._command_seq
    binding._rotate_by(1, False)  # queued, not dispatched: the seq is unchanged

    async def _rejected() -> None:
        raise RuntimeError("rejected")

    asyncio.run(
        binding._async_dispatch_service(
            "light", "turn_on", _rejected(), result={}, action=None, seq=sent
        )
    )

    assert binding._tracked is not None


# -- invalid number and thermostat ranges ------------------------------------
# The invalid-range cases are adapted from the tests of pull request #71
# (Hinrixx3026), extended with non-finite limits and a queued command.

_INVALID_RANGES = [
    (None, 0),  # the default minimum meets an explicit maximum
    (0, 0),
    (5, 0),
    (3, 3),
    ("nan", 10),
    (0, "inf"),
    ("-inf", 0),
]


def _numeric_state(mode: str, value: float, minimum: Any, maximum: Any):
    if mode == "number":
        attributes = {"min": minimum, "max": maximum, "step": 1}
        return SimpleNamespace(state=str(value), attributes=attributes)
    attributes = {
        "temperature": value,
        "min_temp": minimum,
        "max_temp": maximum,
        "target_temp_step": 0.5,
    }
    return SimpleNamespace(state="heat", attributes=attributes)


def _numeric_binding(monkeypatch, mode: str) -> LightBinding:
    target = "number.test" if mode == "number" else "climate.test"
    binding, _interval_unsub, _watchdog_unsub = _binding(
        monkeypatch, **{CONF_TARGET: target, CONF_MODE: mode, CONF_STEP: 10}
    )
    return binding


def _rotate_value(binding: LightBinding, up: bool = True) -> bool:
    if binding._mode == "number":
        return binding._rotate_number(1, up)
    return binding._rotate_temperature(1, up)


@pytest.mark.parametrize("mode", ["number", "temperature"])
@pytest.mark.parametrize(("minimum", "maximum"), _INVALID_RANGES)
def test_an_invalid_value_range_dispatches_nothing(
    monkeypatch, mode, minimum, maximum
) -> None:
    binding = _numeric_binding(monkeypatch, mode)
    binding.hass.states.get.return_value = _numeric_state(mode, -1, minimum, maximum)

    assert not _rotate_value(binding)
    binding.hass.services.async_call.assert_not_called()
    assert binding._tracked is None


@pytest.mark.parametrize(
    ("mode", "minimum", "maximum", "value", "up", "expected"),
    [
        # One limit missing: the other side takes its default.
        ("number", -10, None, 0, True, 11.0),  # span 110, 10 % is 11
        ("number", None, 50, 10, False, 5.0),  # span 50, 10 % is 5
        ("temperature", None, 20, 10, True, 11.5),  # 7..20, 10 % is 1.3
        ("temperature", 10, None, 20, True, 22.5),  # 10..35, 10 % is 2.5
        # A limit of 0 with a valid other side stays valid.
        ("number", -10, 0, -1, True, 0.0),
        ("temperature", 0, 30, 1, False, 0.0),
    ],
)
def test_a_valid_value_range_still_dispatches(
    monkeypatch, mode, minimum, maximum, value, up, expected
) -> None:
    binding = _numeric_binding(monkeypatch, mode)
    binding.hass.states.get.return_value = _numeric_state(mode, value, minimum, maximum)

    assert _rotate_value(binding, up)
    payload = binding.hass.services.async_call.call_args.args[2]
    assert payload["value" if mode == "number" else "temperature"] == expected


# -- steps smaller than the target's own step ---------------------------------
# The idea of keeping the lost part of a turn comes from an earlier version of
# pull request #71 (Hinrixx3026).


class _SteppedTarget:
    """A number or thermostat that takes every value sent to it."""

    def __init__(
        self, monkeypatch, mode: str, value: float, low: float, high: float, grid: float
    ) -> None:
        self.now = [0.0]
        monkeypatch.setattr(
            "custom_components.ikea_bilresa.binding.time.monotonic",
            lambda: self.now[0],
        )
        self.binding = _numeric_binding(monkeypatch, mode)
        self.binding._rotate_by = LightBinding._rotate_by.__get__(self.binding)
        self.binding._min_command_interval = 0
        self.key = "value" if mode == "number" else "temperature"
        self.mode, self.low, self.high, self.grid = mode, low, high, grid
        self.set(value)

    def set(self, value: float) -> None:
        state = _numeric_state(self.mode, value, self.low, self.high)
        step = "step" if self.mode == "number" else "target_temp_step"
        state.attributes[step] = self.grid
        self.binding.hass.states.get.return_value = state

    def turn(self, notches: int, up: bool = True, pause: float = 0.3) -> list[float]:
        """Turn notch by notch and return the values sent."""
        call = self.binding.hass.services.async_call
        before = call.call_count
        for _ in range(notches):
            self.now[0] += pause
            count = call.call_count
            self.binding._rotate_by(1, up)
            if call.call_count > count:
                self.set(call.call_args.args[2][self.key])
        return [c.args[2][self.key] for c in call.call_args_list[before:]]


@pytest.mark.parametrize("pause", [0.3, 10.0])  # within one scroll, and far apart
@pytest.mark.parametrize(
    ("mode", "value", "low", "high", "grid", "step", "up", "expected"),
    [
        ("number", 50, 0, 100, 5, 1, True, [55, 60]),
        ("number", 50, 0, 100, 5, 1, False, [45, 40]),
        ("temperature", 20, 5, 35, 1, 1, True, [21, 22, 23]),
        ("temperature", 20, 5, 35, 1, 1, False, [19, 18, 17]),
    ],
)
def test_slow_turns_add_up_to_the_targets_own_step(
    monkeypatch, pause, mode, value, low, high, grid, step, up, expected
) -> None:
    """One notch is less than half a step of the target, yet it must count."""
    target = _SteppedTarget(monkeypatch, mode, value, low, high, grid)
    target.binding._step = step

    assert target.turn(10, up, pause) == expected


def test_a_fine_turn_covers_the_same_distance_as_on_a_fine_target(monkeypatch) -> None:
    """Rounding up must not make a turn run ahead either."""
    target = _SteppedTarget(monkeypatch, "number", 0, 0, 100, 5)
    target.binding._step = 4

    assert target.turn(20)[-1] == 80


@pytest.mark.parametrize(("up", "limit"), [(True, 100), (False, 0)])
def test_a_turn_reaches_a_limit_off_the_targets_steps(monkeypatch, up, limit) -> None:
    target = _SteppedTarget(monkeypatch, "number", 51, 0, 100, 3)
    target.binding._step = 1

    assert target.turn(60, up)[-1] == limit
    # Nothing is saved up past the limit: the way back starts at once.
    back = target.turn(3, not up)
    assert back and abs(back[-1] - limit) <= 4


def test_a_change_from_elsewhere_drops_the_saved_part_of_a_turn(monkeypatch) -> None:
    target = _SteppedTarget(monkeypatch, "number", 50, 0, 100, 5)
    target.binding._step = 1
    assert target.turn(2) == []

    target.binding._forget_target("test")
    target.set(20)

    assert target.turn(2) == []
    assert target.turn(1) == [25]


def test_a_value_between_the_steps_never_moves_against_the_turn(monkeypatch) -> None:
    target = _SteppedTarget(monkeypatch, "number", 52, 0, 100, 5)
    target.binding._step = 0.2

    assert target.turn(2) == []  # 52.4 is nearer to 50, but the turn goes up
    assert target.turn(1) == [55]


def test_a_hold_keeps_going_while_its_steps_add_up(monkeypatch) -> None:
    """A tick too small to send is progress, not the end of the range."""
    target = _SteppedTarget(monkeypatch, "number", 50, 0, 100, 5)
    target.binding._step = 1

    assert target.binding._rotate_by(1, True)
    target.binding.hass.services.async_call.assert_not_called()

    target.set(100)
    target.binding._forget_target("test")
    assert not target.binding._rotate_by(1, True)


@pytest.mark.parametrize(
    ("value", "first_up", "back", "hold_up", "expected"),
    [
        (95, True, 0, True, [95, 90]),  # rounding has just reached the limit
        (5, False, 0, False, [5, 10]),
        (100, True, 2, True, [95]),  # a small turn back does not show yet
        (0, False, 2, False, [5]),
    ],
)
def test_an_alternating_hold_turns_around_at_a_limit_reached_by_rounding(
    monkeypatch, value, first_up, back, hold_up, expected
) -> None:
    """The target stands at its limit, whatever part of a turn is kept."""
    target = _SteppedTarget(monkeypatch, "number", value, 0, 100, 5)
    binding = target.binding
    binding._step = 1
    target.turn(3, first_up)
    target.turn(back, not first_up)
    binding._ramp_active = True
    binding._ramp_alternates = True
    binding._ramp_moved = False
    binding._ramp_up = hold_up
    binding._ramp_notches = 3
    sent = []
    for _ in range(3):
        target.now[0] += 0.3
        count = binding.hass.services.async_call.call_count
        assert binding._ramp_step()
        if binding.hass.services.async_call.call_count > count:
            sent.append(binding.hass.services.async_call.call_args.args[2]["value"])
            target.set(sent[-1])

    assert binding._ramp_up is not hold_up
    assert sent[: len(expected)] == expected


@pytest.mark.parametrize(("up", "limit", "inside"), [(True, 100, 95), (False, 0, 5)])
def test_a_slow_turn_away_from_a_limit_adds_up(monkeypatch, up, limit, inside) -> None:
    """The first notches back still round to the limit, and must be kept."""
    target = _SteppedTarget(monkeypatch, "number", limit, 0, 100, 5)
    target.binding._step = 1

    assert target.turn(2, not up) == []
    assert target.turn(1, not up) == [inside]


def test_turning_on_past_a_limit_reached_by_rounding_saves_nothing(monkeypatch) -> None:
    target = _SteppedTarget(monkeypatch, "number", 95, 0, 98, 5)
    target.binding._step = 3

    assert target.turn(1) == [98]  # 97.94 rounds past the limit
    assert not target.binding._rotate_by(1, True)


@pytest.mark.parametrize(
    ("up", "low", "high"),
    [(True, 0, 51), (False, 49, 100)],
)
def test_a_range_that_shrinks_never_turns_a_value_against_the_turn(
    monkeypatch, up, low, high
) -> None:
    """The kept part of a turn may lie outside the entity's new range."""
    target = _SteppedTarget(monkeypatch, "number", 50, 0, 100, 5)
    target.binding._step = 1
    assert target.turn(2, up) == []

    target.low, target.high = low, high
    target.set(50)

    sent = target.turn(8, not up)
    assert sent
    assert all((value < 50) is up for value in sent)


def _report_during_a_turn(target, *values: float) -> None:
    """Let the entity report these values while the wheel still turns."""
    states = target.binding.hass.states
    for value in values:
        old_state = states.get.return_value
        target.binding._last_scroll_seen = target.now[0]
        target.set(value)
        target.binding._handle_target_state_change(
            SimpleNamespace(
                data={
                    "entity_id": target.binding._target,
                    "old_state": old_state,
                    "new_state": states.get.return_value,
                }
            )
        )


@pytest.mark.parametrize(
    ("mode", "value", "low", "high", "grid", "elsewhere"),
    [
        ("number", 50, 0, 100, 5, 51),
        ("number", 50, 0, 100, 5, 49),
        ("temperature", 20, 5, 35, 1, 20.2),
    ],
)
def test_a_short_change_from_elsewhere_during_a_turn_drops_the_saved_part(
    monkeypatch, mode, value, low, high, grid, elsewhere
) -> None:
    """It is small enough to pass for an echo, but nothing had been sent."""
    target = _SteppedTarget(monkeypatch, mode, value, low, high, grid)
    target.binding._step = 1
    fresh = 2 if mode == "number" else 1  # notches that are still too small
    assert target.turn(fresh) == []

    _report_during_a_turn(target, elsewhere, value)

    assert target.turn(fresh) == []
    assert target.turn(1) == [value + grid]


@pytest.mark.parametrize(
    "reports",
    [
        (50,),  # the same value again
        (55, 50),  # late answers to both commands of a turn there and back
    ],
)
def test_a_late_answer_during_a_turn_keeps_the_saved_part(monkeypatch, reports) -> None:
    target = _SteppedTarget(monkeypatch, "number", 50, 0, 100, 5)
    target.binding._step = 1
    assert target.turn(3) == [55]
    assert target.turn(1, False) == [50]
    base, rest = target.binding._step_rest
    assert (base, rest) == (50, pytest.approx(2))

    _report_during_a_turn(target, *reports)

    assert target.binding._step_rest == (base, rest)
    assert target.turn(1) == [55]


def test_a_change_to_a_value_sent_long_ago_drops_the_saved_part(monkeypatch) -> None:
    target = _SteppedTarget(monkeypatch, "number", 50, 0, 100, 5)
    target.binding._step = 1
    assert target.turn(3) == [55]
    assert target.turn(1, False) == [50]
    target.now[0] += 60
    assert target.turn(1) == [55]
    assert target.turn(1, False) == [50]
    target.now[0] += 60

    _report_during_a_turn(target, 55, 50)

    assert target.binding._step_rest[1] == 0


def test_a_change_after_a_late_answer_drops_the_saved_part(monkeypatch) -> None:
    target = _SteppedTarget(monkeypatch, "number", 50, 0, 100, 5)
    target.binding._step = 1
    assert target.turn(3) == [55]
    assert target.turn(1, False) == [50]
    _report_during_a_turn(target, 55)
    target.now[0] += 60

    _report_during_a_turn(target, 53, 50)

    assert target.binding._step_rest[1] == 0


def test_a_value_on_the_way_to_a_command_keeps_the_saved_part(monkeypatch) -> None:
    """Some targets report the values between two commands."""
    target = _SteppedTarget(monkeypatch, "number", 50, 0, 100, 5)
    target.binding._step = 1
    assert target.turn(3) == [55]
    assert target.turn(1, False) == [50]

    _report_during_a_turn(target, 52, 55, 52, 50)

    assert target.binding._step_rest == (50, pytest.approx(2))


@pytest.mark.parametrize("latency", [0.5, 2.0])
def test_a_slow_target_does_not_make_a_turn_run_ahead(monkeypatch, latency) -> None:
    """Each answer arrives when the turn has already sent the next value."""
    target = _SteppedTarget(monkeypatch, "number", 0, 0, 100, 5)
    target.binding._step = 2
    target.turn(2)
    for _ in range(18):
        answer = target.binding.hass.states.get.return_value.state
        sent = target.turn(1, pause=0.1)
        if sent:
            target.now[0] += latency
            _report_during_a_turn(target, float(answer), sent[-1])

    assert float(target.binding.hass.states.get.return_value.state) == 40


@pytest.mark.parametrize(("up", "expected"), [(True, 21), (False, 20)])
def test_a_turn_goes_on_from_where_an_outside_change_left_the_target(
    monkeypatch, up, expected
) -> None:
    """Other readings repeat the new value after every notch."""
    target = _SteppedTarget(monkeypatch, "temperature", 20, 5, 35, 1)
    target.binding._step = 1
    assert target.turn(1) == []

    _report_during_a_turn(target, 20.2)
    sent = []
    for _ in range(4):
        sent += target.turn(1, up)
        if not sent:
            _report_during_a_turn(target, 20.2)

    assert sent[0] == expected


def test_a_very_late_answer_does_not_turn_the_target_back(monkeypatch) -> None:
    """Two commands are on the way, and the first is answered after seconds."""
    target = _SteppedTarget(monkeypatch, "number", 50, 0, 100, 5)
    target.binding._step = 1
    assert target.turn(8) == [55, 60]  # 58 by now, two notches ahead
    target.set(50)
    for _ in range(4):
        target.now[0] += 1
        _report_during_a_turn(target, 50)
    kept = target.binding._step_rest
    assert kept == (60, pytest.approx(-2))

    # It may also repeat an answer, with another reading of its own.
    _report_during_a_turn(target, 55, 55)
    assert target.binding._step_rest == kept
    assert target.binding._tracked == 60

    _report_during_a_turn(target, 60)
    assert target.turn(4) == []
    assert target.turn(1) == [65]


def test_an_answered_value_set_again_from_elsewhere_counts(monkeypatch) -> None:
    target = _SteppedTarget(monkeypatch, "number", 50, 0, 100, 5)
    target.binding._step = 1
    assert target.turn(8) == [55, 60]
    target.set(50)
    _report_during_a_turn(target, 55, 60)
    target.now[0] += 4

    _report_during_a_turn(target, 55)

    assert target.turn(2) == []
    assert target.turn(1) == [60]


def test_a_trace_tells_a_kept_notch_from_a_sent_one(monkeypatch) -> None:
    target = _SteppedTarget(monkeypatch, "number", 50, 0, 100, 5)
    target.binding._step = 1
    record = Mock()
    monkeypatch.setattr(
        target.binding,
        "_trace",
        SimpleNamespace(enabled=True, record=record, describe_binding=Mock()),
    )

    assert target.turn(3) == [55]

    rows = [c.kwargs for c in record.call_args_list if c.args[0] == "rotate"]
    assert [row["dispatched"] for row in rows] == [False, False, True]


@pytest.mark.parametrize(
    ("reported", "expected"),
    [
        (20, []),  # changed elsewhere and set back before the next notch
        (None, []),  # the value can no longer be trusted
        (50, [55]),  # a thermostat reports again with the same value
    ],
)
def test_the_saved_part_of_a_turn_lasts_as_long_as_its_value(
    monkeypatch, reported, expected
) -> None:
    target = _SteppedTarget(monkeypatch, "number", 50, 0, 100, 5)
    target.binding._step = 1
    assert target.turn(2) == []

    target.binding._forget_target("test", reported)

    assert target.turn(1) == expected


@pytest.mark.parametrize("mode", ["number", "temperature"])
@pytest.mark.parametrize("rotate_again", [True, False])
def test_a_queued_value_is_dropped_when_the_range_becomes_invalid(
    monkeypatch, mode, rotate_again
) -> None:
    binding = _numeric_binding(monkeypatch, mode)
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 5.0
    binding.hass.states.get.return_value = _numeric_state(mode, 10, 0, 30)
    assert _rotate_value(binding)  # dispatched immediately
    now[0] = 0.05
    _rotate_value(binding)  # waiting to be sent
    assert binding._pending_command is not None
    sent = binding.hass.services.async_call.call_count

    binding.hass.states.get.return_value = _numeric_state(mode, 10, 30, 30)
    if rotate_again:
        assert not _rotate_value(binding)
    binding._flush_pending_command()

    assert binding.hass.services.async_call.call_count == sent
    assert binding._pending_command is None


@pytest.mark.parametrize(
    ("maximum", "current", "notches", "up", "expected"),
    [
        (40, 0.39, 1, True, 0.4),
        (40.06, 0.39, 1, True, 0.4006),
        (40.06, 0.401, 1, True, 0.4006),
        (40, 0.1, 100, True, 0.4),
        (40, 0.8, 1, True, 0.4),
        (40, 0.8, 1, False, 0.4),
        (40, 0.3, 1, False, 0.27),
        (40, 0.01, 1, False, 0.0),
        (0, 0.3, 1, True, 0.0),
        (0, 0.0001, 1, True, 0.0),
        (None, 0.99, 1, True, 1.0),
    ],
)
def test_volume_rotation_respects_maximum(
    monkeypatch, maximum, current, notches, up, expected
) -> None:
    overrides = {CONF_TARGET: "media_player.test", CONF_MODE: MODE_VOLUME, CONF_STEP: 3}
    if maximum is not None:
        overrides[CONF_MAX_VOLUME] = maximum
    binding, _, _ = _binding(monkeypatch, **overrides)
    binding.hass.states.get.return_value = SimpleNamespace(
        state="playing", attributes={"volume_level": current}
    )

    binding._rotate_volume(notches, up)

    call = binding.hass.services.async_call.call_args.args
    assert call[:2] == ("media_player", "volume_set")
    assert call[2]["volume_level"] == expected


@pytest.mark.parametrize("maximum", [0, 40, 40.06, 100])
def test_volume_rotation_at_maximum_sends_no_command(monkeypatch, maximum) -> None:
    binding, _, _ = _binding(
        monkeypatch,
        **{
            CONF_TARGET: "media_player.test",
            CONF_MODE: MODE_VOLUME,
            CONF_MAX_VOLUME: maximum,
        },
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="playing", attributes={"volume_level": maximum / 100}
    )

    binding._rotate_volume(10, up=True)
    binding._rotate_volume(10, up=True)

    binding.hass.services.async_call.assert_not_called()


@pytest.mark.parametrize("verb", ["volume_up", "volume_down"])
def test_maximum_volume_does_not_cap_button_actions(monkeypatch, verb) -> None:
    binding, _, _ = _binding(
        monkeypatch,
        **{
            CONF_MODE: MODE_VOLUME,
            CONF_TARGET: "media_player.test",
            CONF_MAX_VOLUME: 40,
            "click_action": verb,
        },
    )
    binding.hass.states.get.return_value = SimpleNamespace(
        state="playing", attributes={"volume_level": 0.8}
    )

    _press(binding, "short_press")

    assert _service_calls(binding) == [
        ("media_player", verb, {"entity_id": "media_player.test"})
    ]


@pytest.mark.parametrize("active_scroll", [False, True])
@pytest.mark.parametrize("reported", [0.41, 0.8])
@pytest.mark.parametrize("up", [False, True])
def test_above_ceiling_report_rebases_next_volume_rotation(
    monkeypatch, active_scroll, reported, up
) -> None:
    """An above-cap report cannot be hidden by echo or command authority."""
    binding, _, _ = _binding(
        monkeypatch,
        **{
            CONF_MODE: MODE_VOLUME,
            CONF_TARGET: "media_player.test",
            CONF_MAX_VOLUME: 40,
            CONF_STEP: 3,
        },
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 0.0
    binding.hass.states.get.return_value = SimpleNamespace(
        state="playing", attributes={"volume_level": 0.39}
    )
    if active_scroll:
        binding._handle_raw_input("scroll_up", "initial_press", 1)
    binding._rotate_volume(1, up=True)
    assert _service_calls(binding)[-1][2]["volume_level"] == 0.4

    now[0] = 0.1
    external = SimpleNamespace(state="playing", attributes={"volume_level": reported})
    binding.hass.states.get.return_value = external
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": external}))
    assert len(_service_calls(binding)) == 1, "a report alone must not change volume"

    binding._rotate_volume(1, up=up)

    expected = min(0.4, round(reported + (0.03 if up else -0.03), 3))
    assert len(_service_calls(binding)) == 2
    assert _service_calls(binding)[-1][2]["volume_level"] == expected
    if up:
        # The snapshot can still be stale before the correction is acknowledged.
        binding._rotate_volume(1, up=True)
        assert len(_service_calls(binding)) == 2
        now[0] = 0.2
        echo = SimpleNamespace(state="playing", attributes={"volume_level": expected})
        binding.hass.states.get.return_value = echo
        binding._handle_target_state_change(SimpleNamespace(data={"new_state": echo}))
        binding._rotate_volume(1, up=True)
        assert len(_service_calls(binding)) == 2


@pytest.mark.parametrize("active_scroll", [False, True])
@pytest.mark.parametrize("reported", [0.39, 0.4])
def test_in_range_volume_echo_keeps_ceiling_quiet(
    monkeypatch, active_scroll, reported
) -> None:
    """An in-range acknowledgement must not create duplicate capped commands."""
    binding, _, _ = _binding(
        monkeypatch,
        **{
            CONF_MODE: MODE_VOLUME,
            CONF_TARGET: "media_player.test",
            CONF_MAX_VOLUME: 40,
            CONF_STEP: 3,
        },
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 0.0
    binding.hass.states.get.return_value = SimpleNamespace(
        state="playing", attributes={"volume_level": 0.39}
    )
    if active_scroll:
        binding._handle_raw_input("scroll_up", "initial_press", 1)
    binding._rotate_volume(1, up=True)

    now[0] = 0.1
    echo = SimpleNamespace(state="playing", attributes={"volume_level": reported})
    binding.hass.states.get.return_value = echo
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": echo}))
    binding._rotate_volume(1, up=True)

    assert len(_service_calls(binding)) == 1


def test_fractional_volume_ceiling_rebases_after_a_quantized_echo(monkeypatch) -> None:
    binding, _, _ = _binding(
        monkeypatch,
        **{
            CONF_MODE: MODE_VOLUME,
            CONF_TARGET: "media_player.test",
            CONF_MAX_VOLUME: 40.6,
            CONF_STEP: 3,
        },
    )
    now = [5.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 0.0
    binding.hass.states.get.return_value = SimpleNamespace(
        state="playing", attributes={"volume_level": 0.39}
    )
    binding._handle_raw_input("scroll_up", "initial_press", 1)
    binding._rotate_volume(1, up=True)

    # A player with whole-percent reports can round 40.6% up to 41%.
    now[0] += 0.1
    reported = SimpleNamespace(state="playing", attributes={"volume_level": 0.41})
    binding.hass.states.get.return_value = reported
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": reported}))
    binding._rotate_volume(1, up=False)

    assert [call[2]["volume_level"] for call in _service_calls(binding)] == [
        0.406,
        0.38,
    ]


def test_above_ceiling_report_keeps_queued_volume_correction(monkeypatch) -> None:
    """A report must not cancel the last bounded command of a coalesced burst."""
    binding, _, _ = _binding(
        monkeypatch,
        **{
            CONF_MODE: MODE_VOLUME,
            CONF_TARGET: "media_player.test",
            CONF_MAX_VOLUME: 40,
            CONF_STEP: 3,
        },
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 1.0
    binding.hass.states.get.return_value = SimpleNamespace(
        state="playing", attributes={"volume_level": 0.1}
    )
    binding._rotate_volume(1, up=True)
    now[0] = 0.05
    binding._rotate_volume(100, up=True)
    pending = binding._pending_command
    assert pending is not None

    now[0] = 0.1
    external = SimpleNamespace(state="playing", attributes={"volume_level": 0.8})
    binding.hass.states.get.return_value = external
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": external}))
    assert binding._pending_command is pending
    assert len(_service_calls(binding)) == 1

    now[0] = 1.0
    binding._flush_pending_command()

    assert len(_service_calls(binding)) == 2
    assert _service_calls(binding)[-1][2]["volume_level"] == 0.4


@pytest.mark.parametrize("active_scroll", [False, True])
def test_delayed_above_ceiling_echo_keeps_downward_volume_steps(
    monkeypatch, active_scroll
) -> None:
    """A player still reporting its old high level must not undo downward steps."""
    binding, _, _ = _binding(
        monkeypatch,
        **{
            CONF_MODE: MODE_VOLUME,
            CONF_TARGET: "media_player.test",
            CONF_MAX_VOLUME: 40,
            CONF_STEP: 3,
        },
    )
    now = [0.0]
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.time.monotonic", lambda: now[0]
    )
    binding._min_command_interval = 0.0
    binding.hass.states.get.return_value = SimpleNamespace(
        state="playing", attributes={"volume_level": 0.8}
    )
    if active_scroll:
        binding._handle_raw_input(ROLE_SCROLL_DOWN, "initial_press", 2)
    binding._rotate_volume(1, up=False)
    now[0] = 0.05
    binding._rotate_volume(1, up=False)
    now[0] = 0.1
    echo = SimpleNamespace(state="playing", attributes={"volume_level": 0.7})
    binding.hass.states.get.return_value = echo
    binding._handle_target_state_change(SimpleNamespace(data={"new_state": echo}))
    binding._rotate_volume(1, up=False)

    assert [data["volume_level"] for _, _, data in _service_calls(binding)] == [
        0.4,
        0.37,
        0.34,
    ]


def _record_pending_actions(binding: LightBinding) -> list[str]:
    """The id of the gesture every light command is reported against."""
    reported: list[str] = []
    report = binding._report_activity

    def record(status, *, action=None, **kwargs) -> None:
        if status == "pending" and action is not None:
            reported.append(action.action_id)
        report(status, action=action, **kwargs)

    binding._report_activity = record  # type: ignore[method-assign]
    return reported


async def _instant_switch_off(_call) -> None:
    pass


@pytest.mark.parametrize(
    ("first", "second", "key_first", "key_second"),
    [
        (MODE_BRIGHTNESS, MODE_COLOR_TEMP, "brightness", "color_temp_kelvin"),
        (MODE_COLOR_TEMP, MODE_BRIGHTNESS, "color_temp_kelvin", "brightness"),
    ],
)
@pytest.mark.parametrize("after_interval", [False, True])
async def test_a_value_of_another_quantity_is_never_replaced(
    hass, first, second, key_first, key_second, after_interval
) -> None:
    binding, sent = _al_binding(hass, _instant_switch_off, **{CONF_MODE: first})
    binding._min_command_interval = 0.2
    binding._rotate_by(1, True)  # sent at once
    binding._rotate_by(1, True)  # waits for its timer
    assert binding._pending_unsub is not None
    if after_interval:
        # The interval is over, the timer has not run yet.
        binding._last_command_at = time.monotonic() - 10
    binding._use_mode(second)
    binding._rotate_by(1, True)
    await hass.async_block_till_done()
    await _fire_timers(hass)

    keys = [next(iter(call)) for call in sent]
    assert keys == [key_first, key_first, key_second]
    assert binding._pending_command is None
    assert binding._pending_unsub is None


async def test_a_value_kept_through_a_timer_during_switch_off_is_sent_once(
    hass,
) -> None:
    gate = asyncio.Event()

    async def turn_off(_call) -> None:
        await gate.wait()
        hass.states.async_set("switch.adaptive", "off")

    binding, sent = _al_binding(hass, turn_off, **{CONF_MODE: MODE_BRIGHTNESS})
    binding._min_command_interval = 0.2
    with _releasing(gate):
        binding._rotate_by(1, True)
        binding._rotate_by(1, True)  # brightness waits for its timer
        hass.states.async_set("switch.adaptive", "on")
        binding._use_mode(MODE_COLOR_TEMP)
        binding._rotate_by(1, True)  # waits for the switch-off
        await asyncio.sleep(0)
        assert binding._switch_off_task is not None

        await _fire_timers(hass, settle=False)  # timer runs out during switch-off
        assert binding._pending_unsub is None
        assert len(sent) == 1
        binding._last_command_at = time.monotonic() - 10
        gate.set()
        await hass.async_block_till_done()
        await _fire_timers(hass)

    keys = [next(iter(call)) for call in sent]
    assert keys == ["brightness", "brightness", "color_temp_kelvin"]
    assert binding._pending_command is None
    assert binding._pending_unsub is None


async def test_a_queued_value_is_reported_against_its_own_gesture(hass) -> None:
    binding, _sent = _al_binding(hass, _instant_switch_off, **{CONF_MODE: "brightness"})
    binding._min_command_interval = 0.2
    reported = _record_pending_actions(binding)
    turn, hold = _action(ACTION_ROTATE), _action(ACTION_HOLD)

    binding._active_action = turn
    binding._rotate_by(1, True)  # sent at once
    binding._rotate_by(1, True)  # queued by the turn
    binding._active_action = hold  # a hold begins before the timer runs
    await _fire_timers(hass)

    assert reported == [turn.action_id, turn.action_id]
    # The other quantity: the older value goes out as its own gesture's.
    binding._active_action = turn
    binding._last_command_at = time.monotonic() - 10
    binding._rotate_by(1, True)
    binding._rotate_by(1, True)
    binding._active_action = hold
    binding._use_mode(MODE_COLOR_TEMP)
    binding._rotate_by(1, True)
    await _fire_timers(hass)
    assert reported[2:] == [turn.action_id, turn.action_id, hold.action_id]


@pytest.mark.parametrize("queued_value", [False, True])
async def test_a_switch_that_stays_on_after_turning_off_blocks_every_value(
    hass, queued_value
) -> None:
    turned_off = []

    async def turn_off(_call) -> None:
        turned_off.append(1)  # the handler returns, the switch still says on

    binding, sent = _al_binding(hass, turn_off)
    binding._min_command_interval = 0.2
    if queued_value:
        binding._rotate_by(1, True)
        binding._rotate_by(1, True)  # a value waiting for its timer
    hass.states.async_set("switch.adaptive", "on")
    binding._rotate_by(1, True)
    await hass.async_block_till_done()
    await _fire_timers(hass)

    assert sent == ([{"brightness": 138}] if queued_value else [])
    assert turned_off == [1]  # no retry
    assert binding._pending_command is None
    assert binding._pending_unsub is None
    assert binding._switch_pending_rotations == []
    assert binding._switch_off_task is None
    assert binding._tracked is None


_COVER_STOP = CoverEntityFeature.STOP
_COVER_OPEN = CoverEntityFeature.OPEN
_COVER_CLOSE = CoverEntityFeature.CLOSE


@pytest.mark.parametrize("ramp_mode", [None, MODE_COVER, "cover_tilt"])
@pytest.mark.parametrize("direction", ["up", "down", "alternate"])
@pytest.mark.parametrize(
    "features",
    [
        _COVER_STOP | _COVER_OPEN | _COVER_CLOSE,
        _COVER_STOP | _COVER_OPEN,
        _COVER_STOP | _COVER_CLOSE,
        _COVER_OPEN | _COVER_CLOSE,
        _COVER_STOP,
    ],
)
@pytest.mark.parametrize("position", [None, 0, 50, 100])
async def test_the_panel_describes_what_a_button_cover_hold_really_does(
    hass, features, direction, ramp_mode, position
) -> None:
    """The panel's hold row is compared with the services the runtime calls."""
    from custom_components.ikea_bilresa.panel_models import (
        _button_gesture_summaries,
    )

    attributes = {"supported_features": int(features)}
    if position is not None:
        attributes["current_position"] = position
        attributes["current_tilt_position"] = position
    hass.states.async_set("cover.blind", "open", attributes)
    calls: list[str] = []

    def recorder(service: str):
        async def handler(_call) -> None:
            calls.append(service)

        return handler

    for service in ("open_cover", "close_cover", "stop_cover", "stop_cover_tilt"):
        hass.services.async_register("cover", service, recorder(service))
    for service in ("open_cover_tilt", "close_cover_tilt"):
        hass.services.async_register("cover", service, recorder(service))
    data = {
        CONF_NODE_ID: 101,
        CONF_ENDPOINT: 1,
        CONF_CHANNEL: None,
        CONF_TARGET: None,
        CONF_HOLD_ACTION: HOLD_RAMP,
        CONF_HOLD_TARGET: "cover.blind",
        CONF_RAMP_DIRECTION: direction,
        **({CONF_RAMP_MODE: ramp_mode} if ramp_mode else {}),
    }
    binding = LightBinding(hass, data)
    try:
        # Two holds, so an alternating one gets to try both ways.
        for _ in range(2):
            binding._start_ramp()
            await hass.async_block_till_done()
            binding._stop_ramp(change_direction=True)
            await hass.async_block_till_done()
    finally:
        binding._clear_owed_stop()
        binding._stop_ramp(change_direction=False)
        await hass.async_block_till_done()

    rows = _button_gesture_summaries(hass, data, "en", multi_press_max=2)
    label = next(r for r in rows if r.gesture == "hold").action_label
    moves = {call for call in calls if call in ("open_cover", "close_cover")}
    assert (
        moves
        == {
            "No action": set(),
            "Open while held": {"open_cover"},
            "Close while held": {"close_cover"},
            "Open or close while held": {"open_cover", "close_cover"},
        }[label]
    )
    # Never a tilt, and a stop only after a movement.
    assert not any("tilt" in call for call in calls)
    assert ("stop_cover" in calls) is bool(moves)


async def _noop_service(_call) -> None:
    return None


@pytest.mark.parametrize(
    ("owed_tilt", "service", "missing"),
    [
        (False, "close_cover", CoverEntityFeature.CLOSE),
        (False, "open_cover", CoverEntityFeature.OPEN),
        (True, "close_cover_tilt", CoverEntityFeature.CLOSE_TILT),
        (True, "open_cover_tilt", CoverEntityFeature.OPEN_TILT),
    ],
)
@pytest.mark.parametrize("supported", [False, True])
async def test_a_command_the_cover_cannot_run_keeps_the_owed_stop(
    hass, owed_tilt, service, missing, supported
) -> None:
    """Home Assistant rejects it, so nothing replaces the stop still owed."""
    _fail_cover_stops(hass)
    for name in ("close_cover", "close_cover_tilt"):
        hass.services.async_register("cover", name, _noop_service)
    features = _ALL_COVER_FEATURES & ~(0 if supported else int(missing))
    binding = _live_cover_binding(hass, [True], tilt=owed_tilt)
    hass.states.async_set("cover.blind", "opening", {"supported_features": features})
    unsubscribe = binding.async_attach()
    binding._send_cover_stop()
    await hass.async_block_till_done()
    assert binding._cover_stop_owed
    result = {"kind": "entity_action", "action": "x", "target": "cover.blind"}

    # The binding's own press, then the same command from outside.
    binding._call_entity("cover", service, "cover.blind", result=result)
    await hass.async_block_till_done()
    assert binding._cover_stop_owed is (not supported)

    if supported:
        binding._send_cover_stop()
        await hass.async_block_till_done()
        assert binding._cover_stop_owed
    with contextlib.suppress(Exception):
        await hass.services.async_call(
            "cover", service, {"entity_id": "cover.blind"}, blocking=True
        )
    await hass.async_block_till_done()
    assert binding._cover_stop_owed is (not supported)
    binding._clear_owed_stop()
    unsubscribe()
    await hass.async_block_till_done()


def _ramp_binding(hass, **extra) -> tuple[LightBinding, list]:
    async def turn_off(_call) -> None:
        hass.states.async_set("switch.adaptive", "off")

    binding, sent = _al_binding(
        hass,
        turn_off,
        **{
            CONF_MODE: MODE_BRIGHTNESS,
            CONF_RAMP_MODE: MODE_BRIGHTNESS,
            CONF_HOLD_ACTION: HOLD_RAMP,
            **extra,
        },
    )
    binding._min_command_interval = 0.2
    binding._ramp_interval = timedelta(minutes=5)  # no tick within the test
    return binding, sent


@pytest.mark.parametrize("ramp_mode", [MODE_BRIGHTNESS, MODE_COLOR_TEMP])
async def test_a_value_a_hold_left_waiting_goes_when_the_hold_is_released(
    hass, ramp_mode
) -> None:
    binding, sent = _ramp_binding(hass, **{CONF_RAMP_MODE: ramp_mode})
    key = "brightness" if ramp_mode == MODE_BRIGHTNESS else "color_temp_kelvin"
    binding._rotate_by(1, True)  # 138, at once
    binding._start_ramp()  # the hold's first value waits for the interval
    await hass.async_block_till_done()
    assert binding._pending_command is not None
    assert binding._pending_unsub is not None

    binding._stop_ramp(change_direction=True)
    assert binding._pending_command is None
    assert binding._pending_unsub is None
    assert binding._tracked is None
    await _fire_timers(hass)
    assert sent == [{"brightness": 138}], key

    # A later hold is its own: its value goes out once the interval is over.
    binding._last_command_at = time.monotonic() - 10
    binding._start_ramp()
    await hass.async_block_till_done()
    assert len(sent) == 2
    binding._stop_ramp(change_direction=False)
    assert binding._pending_command is None


async def test_a_turn_during_a_hold_outlives_the_release_of_the_hold(hass) -> None:
    binding, sent = _ramp_binding(hass)
    binding._rotate_by(1, True)  # 138, at once
    binding._start_ramp()  # waits: the hold's value
    hold = binding._ramp_action
    turn = _action(ACTION_HOLD)
    binding._active_action = turn
    binding._rotate_by(1, True)  # the same quantity, by another gesture
    binding._active_action = None
    assert binding._pending_command is not None
    assert binding._pending_command[5] is turn

    binding._stop_ramp(change_direction=False)

    assert hold is not turn
    assert binding._pending_command is not None  # the turn stays queued
    await _fire_timers(hass)
    assert [list(c) for c in sent] == [["brightness"], ["brightness"]]
    assert binding._pending_command is None


async def test_a_released_hold_while_the_switch_is_off_sends_nothing_later(
    hass,
) -> None:
    gate = asyncio.Event()

    async def turn_off(_call) -> None:
        await gate.wait()
        hass.states.async_set("switch.adaptive", "off")

    binding, sent = _al_binding(
        hass,
        turn_off,
        **{CONF_MODE: MODE_BRIGHTNESS, CONF_RAMP_MODE: MODE_COLOR_TEMP},
        **{CONF_HOLD_ACTION: HOLD_RAMP},
    )
    binding._ramp_interval = timedelta(minutes=5)
    binding._rotate_by(1, True)  # 138
    binding._min_command_interval = 0.2
    hass.states.async_set("switch.adaptive", "on")
    with _releasing(gate):
        binding._start_ramp()  # queued behind the switch-off
        binding._stop_ramp(change_direction=False)  # released before it ends
        gate.set()
        await hass.async_block_till_done()
    await _fire_timers(hass)

    assert [list(c) for c in sent] == [["brightness"]]
    assert binding._pending_command is None
    assert binding._switch_pending_rotations == []


@pytest.mark.parametrize(
    ("after", "sent_values"),
    [
        ("off", [{"brightness": 138}]),
        ("on", []),
        ("unknown", []),
        ("unavailable", []),
    ],
)
async def test_only_a_switch_that_reports_off_lets_a_value_through(
    hass, after, sent_values
) -> None:
    async def turn_off(_call) -> None:
        hass.states.async_set("switch.adaptive", after)

    binding, sent = _al_binding(hass, turn_off)
    hass.states.async_set("switch.adaptive", "on")
    binding._min_command_interval = 0.0

    binding._rotate_by(1, True)
    await hass.async_block_till_done()

    assert sent == sent_values
    assert binding._switch_off_task is None
    assert binding._pending_command is None
    assert binding._switch_pending_rotations == []
    assert (binding._tracked is None) is (not sent_values)


@pytest.mark.parametrize("before", ["unknown", "unavailable"])
async def test_a_switch_that_does_not_report_off_is_turned_off_first(
    hass, before
) -> None:
    called = []

    async def turn_off(_call) -> None:
        called.append("turn_off")
        hass.states.async_set("switch.adaptive", "off")

    binding, sent = _al_binding(hass, turn_off)
    hass.states.async_set("switch.adaptive", before)
    binding._min_command_interval = 0.0

    binding._rotate_by(1, True)
    await hass.async_block_till_done()

    assert called == ["turn_off"]
    assert sent == [{"brightness": 138}]


async def test_a_switch_that_does_not_exist_blocks_nothing(hass) -> None:
    called = []

    async def turn_off(_call) -> None:
        called.append("turn_off")

    binding, sent = _al_binding(hass, turn_off)
    hass.states.async_remove("switch.adaptive")
    binding._min_command_interval = 0.0

    binding._rotate_by(1, True)
    await hass.async_block_till_done()

    assert called == []
    assert sent == [{"brightness": 138}]


@pytest.mark.parametrize("state", ["unknown", "unavailable"])
async def test_a_waiting_value_is_dropped_when_the_switch_stops_reporting_off(
    hass, state
) -> None:
    async def turn_off(_call) -> None:
        return None

    binding, sent = _al_binding(hass, turn_off)
    binding._min_command_interval = 0.2
    binding._rotate_by(1, True)
    binding._rotate_by(1, True)  # waits for its timer
    await hass.async_block_till_done()
    assert sent == [{"brightness": 138}]

    hass.states.async_set("switch.adaptive", state)
    await _fire_timers(hass)

    assert sent == [{"brightness": 138}]
    assert binding._pending_command is None
    assert binding._pending_unsub is None
    assert binding._tracked is None


async def test_a_waiting_value_keeps_the_scroll_it_was_made_in(hass) -> None:
    async def turn_off(_call) -> None:
        hass.states.async_set("switch.adaptive", "off")

    binding, sent = _al_binding(hass, turn_off)
    binding._transition = 0.5
    binding._min_command_interval = 0.2
    binding._scroll_epoch = 3
    binding._rotate_by(1, True)
    binding._rotate_by(1, True)  # waits, made in scroll 3
    await hass.async_block_till_done()
    assert binding._commanded_epoch == 3

    binding._scroll_epoch = 4  # a new scroll begins before the value goes out
    await _fire_timers(hass)

    assert len(sent) == 2
    assert binding._commanded_epoch == 3
    # The new scroll has sent nothing: its first batch is not a follow-up.
    assert binding._smoothing_transition(1) == binding._first_transition


async def test_a_rotation_waiting_for_the_switch_keeps_its_scroll(hass) -> None:
    gate = asyncio.Event()

    async def turn_off(_call) -> None:
        await gate.wait()
        hass.states.async_set("switch.adaptive", "off")

    binding, sent = _al_binding(hass, turn_off)
    binding._transition = 0.5
    binding._min_command_interval = 0.0
    hass.states.async_set("switch.adaptive", "on")
    binding._scroll_epoch = 3
    with _releasing(gate):
        binding._rotate_by(1, True)
        binding._scroll_epoch = 4
        gate.set()
        await hass.async_block_till_done()

    assert len(sent) == 1
    assert binding._commanded_epoch == 3
    assert binding._origin_epoch is None
    assert binding._smoothing_transition(1) == binding._first_transition


def test_a_channel_without_a_rotation_target_only_presses(monkeypatch) -> None:
    """Issue #100: one channel used for its button alone."""
    binding, _, _ = _binding(
        monkeypatch, target=None, click_target="light.other", hold_action="ramp"
    )
    hass = binding.hass
    del binding._rotate_by
    skipped: list[str | None] = []
    monkeypatch.setattr(
        binding, "_report_activity", lambda _s, **kw: skipped.append(kw.get("reason"))
    )

    binding._handle_action(
        WheelAction(101, "Test wheel", 1, 1, ACTION_ROTATE, DIRECTION_UP, 3)
    )
    binding._handle_action(_action("hold"))
    hass.services.async_call.assert_not_called()
    assert not binding._ramp_active
    assert skipped[0] == "target_not_configured"

    binding._handle_action(_action("press", presses=1))
    call = hass.services.async_call.call_args
    assert call.args[:2] == ("homeassistant", "toggle")
    assert call.args[2]["entity_id"] == "light.other"


@pytest.mark.parametrize(
    ("saturation", "expected"), [(None, 12.0), (100, 100.0), (0, 0.0)]
)
def test_a_fixed_saturation_replaces_the_one_the_light_reports(
    monkeypatch, saturation, expected
) -> None:
    """Issue #96: colours scrolled after white light were pale."""
    binding = _hold_binding(
        monkeypatch, 128, **{CONF_MODE: MODE_COLOR, CONF_SATURATION: saturation}
    )
    binding.hass.states.get.return_value.attributes["hs_color"] = (30.0, 12.0)

    binding._rotate_by(1, True)
    binding._handle_action(_action(ACTION_HOLD))

    calls = [call.args[2] for call in binding.hass.services.async_call.call_args_list]
    assert [data["hs_color"][1] for data in calls] == [expected] * len(calls)
    assert calls and all("brightness" not in data for data in calls)


def test_a_button_ramps_the_colour_at_its_fixed_saturation(monkeypatch) -> None:
    binding, _, _ = _button_binding(
        monkeypatch,
        node_id=101,
        endpoint_id=1,
        target="light.test",
        **{
            CONF_HOLD_ACTION: HOLD_RAMP,
            CONF_HOLD_TARGET: "light.test",
            CONF_RAMP_MODE: MODE_COLOR,
            CONF_SATURATION: 80,
        },
    )
    binding._rotate_by = LightBinding._rotate_by.__get__(binding)
    binding.hass.states.get.return_value.attributes["hs_color"] = (30.0, 12.0)

    binding._handle_action(_button_action(101, 1, ACTION_HOLD))

    (call,) = binding.hass.services.async_call.call_args_list
    assert call.args[2]["hs_color"][1] == 80


def _bounce_run(monkeypatch, start: dict, ticks: int, **settings) -> list:
    """The attributes a light goes through while a bouncing hold runs."""
    binding = _hold_binding(
        monkeypatch, 128, **{CONF_RAMP_DIRECTION: RAMP_DIRECTION_BOUNCE, **settings}
    )
    state = binding.hass.states.get.return_value
    state.state, state.attributes = start.get("state", "on"), dict(start)
    seen: list = []

    def call(_domain, service, data, **_kwargs):
        assert service == "turn_on"
        state.state = "on"
        state.attributes.update(data)
        seen.append(data.get("brightness", data.get("color_temp_kelvin")))
        return object()

    binding.hass.services.async_call.side_effect = call
    # Dispatch each step at once, as the rate limit does between two ticks.
    clock = iter(range(1, 10_000))
    monkeypatch.setattr(binding_module.time, "monotonic", lambda: float(next(clock)))
    binding._handle_action(_action(ACTION_HOLD))
    for _tick in range(ticks):
        binding._ramp_tick(None)
    assert binding._ramp_unsub is not None
    binding._handle_action(_action(ACTION_RELEASE))
    assert not binding._ramp_active
    return seen


def _turns(values: list) -> list:
    """The values at which a sequence changes its direction."""
    return [
        b
        for a, b, c in zip(values, values[1:], values[2:], strict=False)
        if (b - a) * (c - b) < 0
    ]


@pytest.mark.parametrize("curve", ["linear", "perceptual"])
@pytest.mark.parametrize(("minimum", "low"), [(0, 3), (10, 26)])
def test_a_bouncing_hold_sweeps_between_its_limits(
    monkeypatch, curve, minimum, low
) -> None:
    """Issue #95: one hold turns around at each end, and never turns it off."""
    settings = {
        CONF_STEP: 5,
        CONF_STEP_CURVE: curve,
        CONF_MIN_BRIGHTNESS: minimum,
        "max_brightness": 80,
    }

    seen = _bounce_run(monkeypatch, {"brightness": 128}, 90, **settings)

    assert _turns(seen)[:4] == [204, low, 204, low]
    assert min(seen) == low


@pytest.mark.parametrize(
    ("start", "falling"),
    [
        ({"brightness": 255}, True),
        ({"brightness": 3}, False),
        ({"state": "off"}, False),
    ],
)
def test_a_bouncing_hold_leaves_the_end_it_starts_at_at_once(
    monkeypatch, start, falling
) -> None:
    seen = _bounce_run(monkeypatch, start, 2, **{CONF_STEP: 5})

    assert len(seen) == 3
    assert seen == sorted(seen, reverse=falling)


def test_a_bouncing_hold_of_tiny_steps_does_not_stick_at_the_bottom(
    monkeypatch,
) -> None:
    """A step the light cannot show adds up instead of turning around."""
    settings = {CONF_STEP: 1, CONF_STEP_CURVE: "perceptual", CONF_MIN_BRIGHTNESS: 0}

    seen = _bounce_run(monkeypatch, {"brightness": 10}, 260, **settings)

    assert _turns(seen)[:2] == [255, 3]


def test_a_bouncing_hold_sweeps_the_colour_temperature(monkeypatch) -> None:
    start = {
        "color_temp_kelvin": 3000,
        "min_color_temp_kelvin": 2200,
        "max_color_temp_kelvin": 4000,
    }

    seen = _bounce_run(
        monkeypatch, start, 60, **{CONF_MODE: MODE_COLOR_TEMP, CONF_STEP: 10}
    )

    assert _turns(seen)[:3] == [4000, 2200, 4000]


def test_the_watchdog_and_a_reconnect_end_a_bouncing_hold(monkeypatch) -> None:
    for end in (
        lambda binding: binding._ramp_watchdog(None),
        lambda binding: binding._handle_connection_change(),
    ):
        binding = _hold_binding(
            monkeypatch, 128, **{CONF_RAMP_DIRECTION: RAMP_DIRECTION_BOUNCE}
        )
        binding._handle_action(_action(ACTION_HOLD))
        assert binding._ramp_active
        end(binding)
        assert not binding._ramp_active and binding._ramp_unsub is None
