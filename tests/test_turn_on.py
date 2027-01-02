"""A press that switches a light on with the binding's own values (issue #97)."""

from __future__ import annotations

import pytest

from custom_components.ikea_bilresa.binding import LightBinding
from custom_components.ikea_bilresa.binding_config import validate_binding_data
from custom_components.ikea_bilresa.engine import WheelAction

LAMP = "light.lamp"
FULL = {
    "supported_color_modes": ["color_temp", "hs"],
    "min_color_temp_kelvin": 2200,
    "max_color_temp_kelvin": 4000,
}
WHITE = {"on_brightness": 100, "on_color_mode": "color_temp", "on_kelvin": 2700}
PURPLE = {"on_color_mode": "color", "on_hue": 280, "on_saturation": 90}


def _record(hass) -> list[tuple[str, str, dict]]:
    calls: list[tuple[str, str, dict]] = []

    async def handler(call) -> None:
        calls.append((call.domain, call.service, dict(call.data)))

    for domain in ("homeassistant", "light"):
        for service in ("toggle", "turn_on", "turn_off"):
            hass.services.async_register(domain, service, handler)
    return calls


async def _press(hass, data: dict, *, kind: str = "press", presses: int = 1) -> list:
    calls = _record(hass)
    binding = LightBinding(hass, {"node_id": 1, "channel": 1, **data})
    binding._handle_action(WheelAction(1, "Wheel", 1, 3, kind, presses=presses))
    await hass.async_block_till_done()
    return calls


async def test_a_toggle_of_a_dark_light_sends_the_values(hass) -> None:
    hass.states.async_set(LAMP, "off", FULL)

    calls = await _press(hass, {"target": LAMP, **WHITE, "on_transition": 0.5})

    (call,) = calls
    assert call == (
        "light",
        "turn_on",
        {
            "entity_id": LAMP,
            "brightness_pct": 100,
            "color_temp_kelvin": 2700,
            "transition": 0.5,
        },
    )


async def test_a_toggle_of_a_lit_light_stays_a_plain_toggle(hass) -> None:
    hass.states.async_set(LAMP, "on", FULL)

    calls = await _press(hass, {"target": LAMP, **WHITE})

    assert calls == [("homeassistant", "toggle", {"entity_id": LAMP})]


@pytest.mark.parametrize("state", ["on", "off"])
async def test_turn_on_sets_the_values_whatever_the_light_does(hass, state) -> None:
    hass.states.async_set(LAMP, state, FULL)

    calls = await _press(hass, {"target": LAMP, "click_action": "on", **PURPLE})

    assert calls == [("light", "turn_on", {"entity_id": LAMP, "hs_color": [280, 90]})]


@pytest.mark.parametrize("action", ["toggle", "on", "off"])
async def test_without_values_or_for_turn_off_nothing_changes(hass, action) -> None:
    hass.states.async_set(LAMP, "off", FULL)
    values = WHITE if action == "off" else {"on_transition": 0}

    calls = await _press(hass, {"target": LAMP, "click_action": action, **values})

    service = {"toggle": "toggle", "on": "turn_on", "off": "turn_off"}[action]
    assert calls == [("homeassistant", service, {"entity_id": LAMP})]


@pytest.mark.parametrize(
    ("attributes", "values", "expected"),
    [
        (
            {"supported_color_modes": ["brightness"]},
            {**PURPLE, "on_brightness": 60},
            {"brightness_pct": 60},
        ),
        ({"supported_color_modes": ["brightness"]}, WHITE, {"brightness_pct": 100}),
        (
            {"supported_color_modes": ["hs"]},
            WHITE,
            {"brightness_pct": 100, "color_temp_kelvin": 2700},
        ),
        (FULL, {**WHITE, "on_kelvin": 6500}, {"brightness_pct": 100, "kelvin": 4000}),
        ({"supported_color_modes": ["onoff"]}, WHITE, None),
        ({}, WHITE, None),
    ],
)
async def test_a_light_only_gets_what_it_can_show(
    hass, attributes, values, expected
) -> None:
    hass.states.async_set(LAMP, "off", attributes)

    calls = await _press(hass, {"target": LAMP, **values})

    if expected is None:
        assert calls == [("homeassistant", "toggle", {"entity_id": LAMP})]
        return
    if "kelvin" in expected:
        expected["color_temp_kelvin"] = expected.pop("kelvin")
    assert calls == [("light", "turn_on", {"entity_id": LAMP, **expected})]


@pytest.mark.parametrize(
    ("gesture", "kind", "presses"),
    [
        ({"double_press_target": LAMP}, "press", 2),
        ({"triple_press_target": LAMP}, "press", 3),
        ({"hold_target": LAMP}, "hold", 0),
    ],
)
async def test_every_press_uses_the_values(hass, gesture, kind, presses) -> None:
    hass.states.async_set(LAMP, "off", FULL)
    hass.states.async_set("light.other", "off", FULL)

    calls = await _press(
        hass, {"target": "light.other", **gesture, **WHITE}, kind=kind, presses=presses
    )

    assert [(domain, data["entity_id"]) for domain, _, data in calls] == [
        ("light", LAMP)
    ]


async def test_another_kind_of_target_is_pressed_as_before(hass) -> None:
    hass.states.async_set("switch.fan", "off")

    calls = await _press(hass, {"click_target": "switch.fan", **WHITE})

    assert calls == [("homeassistant", "toggle", {"entity_id": "switch.fan"})]


async def test_several_lights_get_what_each_can_show(hass) -> None:
    targets = ["light.a", "light.b", "light.c"]
    hass.states.async_set("light.a", "off", FULL)
    hass.states.async_set("light.b", "off", {"supported_color_modes": ["brightness"]})
    hass.states.async_set("light.c", "off", FULL)

    calls = await _press(hass, {"target": targets, **WHITE})

    white = {"brightness_pct": 100, "color_temp_kelvin": 2700}
    assert calls == [
        ("light", "turn_on", {"entity_id": ["light.a", "light.c"], **white}),
        ("light", "turn_on", {"entity_id": ["light.b"], "brightness_pct": 100}),
    ]


async def test_several_lights_with_one_lit_all_go_off(hass) -> None:
    hass.states.async_set("light.a", "off", FULL)
    hass.states.async_set("light.b", "on", FULL)

    calls = await _press(hass, {"target": ["light.a", "light.b"], **WHITE})

    assert calls == [
        ("homeassistant", "turn_off", {"entity_id": ["light.a", "light.b"]})
    ]


@pytest.mark.parametrize("address", [{"channel": "1"}, {"endpoint": "1"}])
def test_the_values_are_optional_and_belong_together(address) -> None:
    base = {"target": LAMP, "click_target": LAMP, "hold_action": "none"}

    def saved(**values):
        return validate_binding_data({**base, **values}, node_id="3", **address)

    data, errors = saved()
    assert errors == {} and not [key for key in data if key.startswith("on_")]
    data, errors = saved(**WHITE, on_hue=10)
    assert errors == {} and "on_hue" not in data and data["on_kelvin"] == 2700
    data, errors = saved(on_kelvin=2700, on_color_mode="")
    assert errors == {} and "on_kelvin" not in data
    assert saved(on_color_mode="color_temp")[1] == {"on_kelvin": "value_required"}
    assert saved(on_color_mode="color")[1] == {"on_hue": "value_required"}
    assert saved(on_brightness=0)[1] == {"on_brightness": "invalid_value"}
