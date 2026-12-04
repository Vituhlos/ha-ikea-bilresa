"""The standard button events of Home Assistant 2026.12 (issue #92).

The core installed here may be older than 2026.12, so the entity is tested on
its own: what it declares and which standard event each decoded action becomes.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from custom_components.ikea_bilresa.const import (
    ACTION_HOLD,
    ACTION_PRESS,
    ACTION_RELEASE,
    ACTION_ROTATE,
    ACTION_SHORT_RELEASE,
)
from custom_components.ikea_bilresa.device_link import MatterDeviceLink
from custom_components.ikea_bilresa.engine import GestureEngine, WheelAction
from custom_components.ikea_bilresa.event import (
    BilresaNativeButton,
    native_button_event_types,
)
from custom_components.ikea_bilresa.model import SwitchEndpoint, parse_node

ALL = ["single_press", "multi_press", "long_press_start", "long_press_end"]


def _endpoint(endpoint_id=1, channel=None, maximum=2, features=30) -> SwitchEndpoint:
    return SwitchEndpoint(endpoint_id, channel, "button", maximum, features)


def _entity(**endpoint) -> BilresaNativeButton:
    entity = BilresaNativeButton(
        Mock(),
        SimpleNamespace(node_id=15, name="Remote"),
        _endpoint(**endpoint),
        1,
        MatterDeviceLink(None),
    )
    entity._trigger_event = Mock()
    entity.async_write_ha_state = Mock()
    return entity


def _action(action_type: str, *, endpoint_id=1, presses=0, counted=True):
    return WheelAction(
        node_id=15,
        wheel_name="Remote",
        channel=None,
        endpoint_id=endpoint_id,
        type=action_type,
        presses=presses,
        counted=counted,
    )


@pytest.mark.parametrize(
    ("maximum", "features", "expected"),
    [
        (2, 30, ALL),
        (3, 30, ALL),
        (None, None, ALL),
        (1, 30, ["single_press", "long_press_start", "long_press_end"]),
        (2, 0x06, ["single_press"]),
        (18, 22, ["single_press", "multi_press"]),
    ],
)
def test_only_what_the_button_can_send_is_declared(maximum, features, expected):
    endpoint = _endpoint(maximum=maximum, features=features)

    assert native_button_event_types(endpoint) == expected


def test_the_feature_map_is_read_from_the_node() -> None:
    path = Path(__file__).parent / "fixtures" / "bilresa_dual_button_node.json"
    wheel = parse_node(json.loads(path.read_text(encoding="utf-8")))

    assert wheel is not None
    assert {e.feature_map for e in wheel.endpoints.values()} == {30}


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        (_action(ACTION_PRESS, presses=1), ("single_press", None)),
        (_action(ACTION_PRESS, presses=2), ("multi_press", {"press_count": 2})),
        (_action(ACTION_HOLD), ("long_press_start", None)),
        (_action(ACTION_RELEASE), ("long_press_end", None)),
    ],
)
def test_one_action_is_one_standard_event(action, expected) -> None:
    entity = _entity()

    entity._handle_action(action)

    entity._trigger_event.assert_called_once_with(*expected)


@pytest.mark.parametrize(
    "action",
    [
        _action(ACTION_PRESS, presses=1, counted=False),
        _action(ACTION_SHORT_RELEASE),
        _action(ACTION_ROTATE),
        _action(ACTION_HOLD, endpoint_id=2),
    ],
)
def test_nothing_is_invented_or_taken_from_elsewhere(action) -> None:
    entity = _entity()

    entity._handle_action(action)

    entity._trigger_event.assert_not_called()


def test_identity_does_not_collide_with_the_existing_entity() -> None:
    button = _entity(endpoint_id=2)
    channel = _entity(endpoint_id=6, channel=2, maximum=3)

    assert button.unique_id == "15_ep2_button"
    assert button.translation_key == "button_press"
    assert channel.unique_id == "15_ep6_button"
    assert channel.translation_key == "channel_press"
    assert channel.translation_placeholders == {"channel": "2"}


def test_a_firmware_update_refreshes_what_is_declared() -> None:
    entity = _entity()
    entity.hass = Mock()

    entity.update_endpoint(Mock(), _endpoint(maximum=1))

    assert "multi_press" not in entity.event_types


def test_a_completion_without_a_count_is_marked_uncounted() -> None:
    wheel = parse_node(
        json.loads(
            (
                Path(__file__).parent / "fixtures" / "bilresa_dual_button_node.json"
            ).read_text(encoding="utf-8")
        )
    )
    engine = GestureEngine()
    decoded = {
        "node_id": wheel.node_id,
        "endpoint_id": 1,
        "channel": None,
        "role": "button",
        "event_type": "multi_press_complete",
    }

    assert engine.process(wheel, {**decoded, "count": None}).counted is False
    assert engine.process(wheel, {**decoded, "count": 1}).counted is True
