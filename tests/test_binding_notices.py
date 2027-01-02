"""The Repairs notice for a binding whose target no longer exists."""

from __future__ import annotations

from types import SimpleNamespace

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
import pytest

from custom_components.ikea_bilresa.binding_notices import (
    async_refresh_binding_notices,
    async_setup_binding_notices,
    used_targets,
)
from custom_components.ikea_bilresa.const import DOMAIN, SUBENTRY_BINDING

ISSUE = (DOMAIN, "missing_target_one")


def _entry(**data) -> SimpleNamespace:
    subentry = SimpleNamespace(
        subentry_id="one",
        subentry_type=SUBENTRY_BINDING,
        title="Desk",
        data=data,
    )
    return SimpleNamespace(subentries={"one": subentry})


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"target": ["light.a", "light.b"]}, ["light.a", "light.b"]),
        ({"target": "light.a", "click_target": "light.a"}, ["light.a"]),
        (
            {
                "target": "light.a",
                "scenes": ["scene.x"],
                "click_target": "light.unused",
            },
            ["light.a", "scene.x"],
        ),
        (
            {"double_press_action": "run", "double_press_target": "light.unused"},
            [],
        ),
        ({"click_action": "none", "click_target": "light.unused"}, []),
        ({"hold_action": "none", "hold_target": "light.unused"}, []),
        ({"hold_action": "toggle", "hold_target": "fan.a"}, ["fan.a"]),
        # A binding stored before hold_action existed runs the default hold.
        ({"hold_target": "fan.a"}, ["fan.a"]),
        ({"hold_action": "ramp", "hold_target": "light.unused"}, []),
        (
            {"endpoint": "1", "hold_action": "ramp", "hold_target": "cover.a"},
            ["cover.a"],
        ),
        ({"rotate_off_switch": "switch.a"}, ["switch.a"]),
    ],
)
def test_only_targets_in_use_are_checked(data, expected) -> None:
    assert used_targets(data) == expected


async def test_a_removed_target_raises_a_notice_and_returning_clears_it(
    hass: HomeAssistant,
) -> None:
    entry = _entry(target="light.gone")
    issues = ir.async_get(hass)

    async_refresh_binding_notices(hass, entry)

    issue = issues.async_get_issue(*ISSUE)
    assert issue is not None
    assert issue.translation_placeholders == {
        "binding": "Desk",
        "entities": "light.gone",
    }

    hass.states.async_set("light.gone", "unavailable")
    async_refresh_binding_notices(hass, entry)

    assert issues.async_get_issue(*ISSUE) is None


async def test_a_registered_target_without_a_state_is_not_reported(
    hass: HomeAssistant,
) -> None:
    entity = er.async_get(hass).async_get_or_create("light", "demo", "1")

    async_refresh_binding_notices(hass, _entry(target=entity.entity_id))

    assert ir.async_get(hass).async_get_issue(*ISSUE) is None


async def test_removing_an_entity_is_noticed_and_unloading_clears(
    hass: HomeAssistant,
) -> None:
    registry = er.async_get(hass)
    entity = registry.async_get_or_create("light", "demo", "2")
    unloads = []
    entry = _entry(target=entity.entity_id)
    entry.async_on_unload = unloads.append
    issues = ir.async_get(hass)

    async_setup_binding_notices(hass, entry)
    await hass.async_block_till_done()
    assert issues.async_get_issue(*ISSUE) is None

    registry.async_remove(entity.entity_id)
    await hass.async_block_till_done()
    assert issues.async_get_issue(*ISSUE) is not None

    for unload in unloads:
        unload()
    assert issues.async_get_issue(*ISSUE) is None


async def test_a_target_without_registry_entry_is_followed_by_its_state(
    hass: HomeAssistant,
) -> None:
    hass.states.async_set("light.yaml", "on")
    unloads = []
    entry = _entry(target="light.yaml")
    entry.async_on_unload = unloads.append
    issues = ir.async_get(hass)
    async_setup_binding_notices(hass, entry)
    await hass.async_block_till_done()
    assert issues.async_get_issue(*ISSUE) is None

    hass.states.async_remove("light.yaml")
    await hass.async_block_till_done()
    assert issues.async_get_issue(*ISSUE) is not None

    hass.states.async_set("light.yaml", "on")
    await hass.async_block_till_done()
    assert issues.async_get_issue(*ISSUE) is None
    for unload in unloads:
        unload()
