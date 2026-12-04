"""A Repairs notice for each binding that names an entity that no longer exists.

Only a removed entity counts: one that is unavailable, disabled or whose
integration is not loaded is still in the registry and comes back on its own.
Named so that Home Assistant does not take it for a ``repairs`` platform.
"""

from __future__ import annotations

from collections.abc import Container, Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.start import async_at_started

from .const import (
    ACTION_RUN,
    CLICK_NONE,
    CONF_CLICK_ACTION,
    CONF_CLICK_TARGET,
    CONF_DOUBLE_ACTION,
    CONF_DOUBLE_TARGET,
    CONF_ENDPOINT,
    CONF_HOLD_ACTION,
    CONF_HOLD_TARGET,
    CONF_HOLD_TARGET_ACTION,
    CONF_ROTATE_OFF_SWITCH,
    CONF_SCENES,
    CONF_TARGET,
    CONF_TRIPLE_ACTION,
    CONF_TRIPLE_TARGET,
    DEFAULT_HOLD_ACTION,
    DOMAIN,
    HOLD_RAMP,
    HOLD_TOGGLE,
    SUBENTRY_BINDING,
    binding_targets,
)

ISSUE_MISSING_TARGET = "missing_target"


def used_targets(data: Mapping[str, Any]) -> list[str]:
    """The entities some gesture of this binding actually acts on."""
    scenes = list(data.get(CONF_SCENES) or [])
    targets = [*binding_targets(data.get(CONF_TARGET)), *scenes]
    targets.append(data.get(CONF_ROTATE_OFF_SWITCH))
    presses = [
        (CONF_DOUBLE_TARGET, CONF_DOUBLE_ACTION),
        (CONF_TRIPLE_TARGET, CONF_TRIPLE_ACTION),
    ]
    # Scene cycling replaces the short press, so its target is not used.
    if not scenes:
        presses.append((CONF_CLICK_TARGET, CONF_CLICK_ACTION))
    hold = data.get(CONF_HOLD_ACTION, DEFAULT_HOLD_ACTION)
    if hold == HOLD_TOGGLE:
        presses.append((CONF_HOLD_TARGET, CONF_HOLD_TARGET_ACTION))
    # A button ramps its hold target; a wheel ramps what it turns.
    if hold == HOLD_RAMP and CONF_ENDPOINT in data:
        targets.append(data.get(CONF_HOLD_TARGET))
    targets += [
        data.get(target)
        for target, action in presses
        if data.get(action) not in (ACTION_RUN, CLICK_NONE)
    ]
    return list(dict.fromkeys(target for target in targets if target))


@callback
def async_refresh_binding_notices(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Raise or clear the notices to match the stored bindings."""
    registry = er.async_get(hass)
    wanted: dict[str, dict[str, str]] = {}
    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_BINDING:
            continue
        missing = [
            entity_id
            for entity_id in used_targets(subentry.data)
            if hass.states.get(entity_id) is None
            and registry.async_get(entity_id) is None
        ]
        if missing:
            wanted[f"{ISSUE_MISSING_TARGET}_{subentry.subentry_id}"] = {
                "binding": subentry.title,
                "entities": ", ".join(missing),
            }
    _delete_notices(hass, keep=wanted)
    for issue_id, placeholders in wanted.items():
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_MISSING_TARGET,
            translation_placeholders=placeholders,
        )


@callback
def _delete_notices(hass: HomeAssistant, keep: Container[str] = ()) -> None:
    for domain, issue_id in list(ir.async_get(hass).issues):
        if (
            domain == DOMAIN
            and issue_id.startswith(f"{ISSUE_MISSING_TARGET}_")
            and issue_id not in keep
        ):
            ir.async_delete_issue(hass, DOMAIN, issue_id)


@callback
def async_setup_binding_notices(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Check once everything has loaded, and whenever an entity comes or goes."""

    @callback
    def _refresh(_hass: HomeAssistant) -> None:
        # Before Home Assistant has started, a missing entity may just be late.
        if hass.is_running:
            async_refresh_binding_notices(hass, entry)

    @callback
    def _registry_changed(_event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        _refresh(hass)

    @callback
    def _appears_or_goes(data: EventStateChangedData) -> bool:
        # An entity without a registry entry exists only as a state.
        return data["old_state"] is None or data["new_state"] is None

    @callback
    def _state_existence(_event: Event[EventStateChangedData]) -> None:
        _refresh(hass)

    entry.async_on_unload(async_at_started(hass, _refresh))
    entry.async_on_unload(
        hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, _registry_changed)
    )
    entry.async_on_unload(
        hass.bus.async_listen(
            EVENT_STATE_CHANGED, _state_existence, event_filter=_appears_or_goes
        )
    )
    entry.async_on_unload(lambda: _delete_notices(hass))
