"""Event entities: wheel channels and buttons, and the standard button gestures.

Each wheel channel and each button of the dual button keeps its own event
entity with this integration's event types. From Home Assistant 2026.12 every
physical button also has an entity that reports the standard button events, so
the native *button pressed*, *held* and *hold ended* automations work. It is a
separate entity because rotation events on a channel entity would end a hold,
and because the existing event types must keep meaning what they meant. From 2027.1
Home Assistant's own Matter integration reports the same standard events.
"""

from __future__ import annotations

import logging

from homeassistant.components import event as ha_event
from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.const import MAJOR_VERSION, MINOR_VERSION, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    ACTION_HOLD,
    ACTION_PRESS,
    ACTION_RELEASE,
    ACTION_ROTATE,
    DIRECTION_UP,
    ET_HOLD,
    ET_RELEASE,
    ET_ROTATE_DOWN,
    ET_ROTATE_UP,
    PRESS_EVENT_TYPES,
    ROLE_BUTTON,
    SIGNAL_CONNECTION,
    SIGNAL_WHEELS_UPDATED,
    SWITCH_FEATURE_LONG_PRESS,
    SWITCH_FEATURE_MULTI_PRESS,
    WHEEL_EVENT_TYPES,
    button_event_types,
    signal_channel,
)
from .coordinator import BilresaCoordinator
from .device_link import MatterDeviceLink
from .engine import WheelAction
from .entity import attach_to_device
from .model import BilresaWheel, SwitchEndpoint

_LOGGER = logging.getLogger(__name__)

# The standard button event types, as strings: older cores do not define them.
SINGLE_PRESS = "single_press"
MULTI_PRESS = "multi_press"
LONG_PRESS_START = "long_press_start"
LONG_PRESS_END = "long_press_end"
ATTR_PRESS_COUNT = "press_count"

# Whether this Home Assistant knows them, and so has the native button triggers.
NATIVE_BUTTON_EVENTS = SINGLE_PRESS in {
    str(value) for value in getattr(ha_event, "ButtonEventType", ())
}

# Whether Home Assistant's own Matter integration reports them for the same button.
# Two such entities on one device would run an automation aimed at the device twice.
CORE_BUTTON_EVENTS = (MAJOR_VERSION, MINOR_VERSION) >= (2027, 1)


def native_button_event_types(endpoint: SwitchEndpoint) -> list[str]:
    """The standard events this button can report.

    Only what it can truly send: several presses need a MultiPressMax above one,
    a hold needs the long press feature. A node that does not say is assumed to
    have the features every BILRESA button reports.

    The physical press edges are left out: on the dual button three taps were
    seen to report only two presses (docs/DEVICE_REFERENCE_BUTTON.md), and the
    standard allows them only when every press is reported.
    """
    features = endpoint.feature_map
    types = [SINGLE_PRESS]
    if (features is None or features & SWITCH_FEATURE_MULTI_PRESS) and (
        endpoint.multi_press_max is None or endpoint.multi_press_max >= 2
    ):
        types.append(MULTI_PRESS)
    if features is None or features & SWITCH_FEATURE_LONG_PRESS:
        types += [LONG_PRESS_START, LONG_PRESS_END]
    return types


def _duration_attributes(action: WheelAction) -> dict[str, int] | None:
    """Expose a duration only when one uninterrupted host observation exists."""
    if action.observed_duration_ms is None:
        return None
    return {"observed_duration_ms": action.observed_duration_ms}


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up event entities, reconciling as wheels are added or removed."""
    coordinator: BilresaCoordinator = entry.runtime_data
    # Keyed by (node_id, sub_id): sub_id is the channel for a wheel and the
    # endpoint id for a dual button. One node is only ever one variant, so the
    # two key spaces never collide within a node.
    entities: dict[tuple[int, int], EventEntity] = {}
    # Shared with the per-variant helpers below; cleared at the start of each
    # _sync so those helpers can append to them through the closure.
    desired: set[tuple[int, int]] = set()
    pending: list[EventEntity] = []
    # The standard button entities, keyed by (node_id, endpoint_id).
    natives: dict[tuple[int, int], BilresaNativeButton] = {}

    @callback
    def _sync() -> None:
        desired.clear()
        pending.clear()
        for _node_id, wheel in coordinator.wheels.items():
            # Reconcile before constructing: existing registry entries are
            # moved first, so a new entity never lands beside a stale one.
            link = coordinator.device_links.link_for(wheel)
            if wheel.is_dual_button:
                _sync_buttons(wheel, link)
            else:
                _sync_channels(wheel, link)
        for key in list(entities):
            if key not in desired:
                entity = entities.pop(key)
                hass.async_create_task(entity.async_remove(force_remove=True))
        if NATIVE_BUTTON_EVENTS:
            _sync_natives()
        if pending:
            async_add_entities(list(pending))

    @callback
    def _sync_channels(wheel: BilresaWheel, link: MatterDeviceLink) -> None:
        channels = sorted(
            {e.channel for e in wheel.endpoints.values() if e.channel is not None}
        )
        for channel in channels:
            key = (wheel.node_id, channel)
            desired.add(key)
            existing = entities.get(key)
            if existing is None:
                entity = BilresaChannelEvent(coordinator, wheel, channel, link)
                entities[key] = entity
                pending.append(entity)
            elif isinstance(existing, BilresaChannelEvent):
                existing.update_wheel(wheel)

    @callback
    def _sync_buttons(wheel: BilresaWheel, link: MatterDeviceLink) -> None:
        # One entity per physical button, numbered 1..N in endpoint order.
        button_eps = sorted(
            ep for ep, e in wheel.endpoints.items() if e.role == ROLE_BUTTON
        )
        for index, endpoint_id in enumerate(button_eps, start=1):
            key = (wheel.node_id, endpoint_id)
            desired.add(key)
            existing = entities.get(key)
            if existing is None:
                entity = BilresaButtonEvent(
                    coordinator,
                    wheel,
                    endpoint_id,
                    index,
                    wheel.endpoints[endpoint_id].multi_press_max,
                    link,
                )
                entities[key] = entity
                pending.append(entity)
            elif isinstance(existing, BilresaButtonEvent):
                existing.update_wheel(wheel)

    @callback
    def _sync_natives() -> None:
        present: set[tuple[int, int]] = set()
        for node_id, wheel in coordinator.wheels.items():
            buttons = sorted(
                ep for ep, e in wheel.endpoints.items() if e.role == ROLE_BUTTON
            )
            for index, endpoint_id in enumerate(buttons, start=1):
                key = (node_id, endpoint_id)
                present.add(key)
                existing = natives.get(key)
                if existing is None:
                    natives[key] = entity = BilresaNativeButton(
                        coordinator,
                        wheel,
                        wheel.endpoints[endpoint_id],
                        index,
                        coordinator.device_links.link_for(wheel),
                    )
                    pending.append(entity)
                else:
                    existing.update_endpoint(wheel, wheel.endpoints[endpoint_id])
        for key in list(natives):
            if key not in present:
                hass.async_create_task(natives.pop(key).async_remove(force_remove=True))

    _sync()
    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_WHEELS_UPDATED, _sync))


class BilresaChannelEvent(EventEntity):
    """A single wheel channel as an event entity."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_device_class = EventDeviceClass.BUTTON
    _attr_icon = "mdi:knob"
    _attr_event_types = WHEEL_EVENT_TYPES
    _attr_translation_key = "channel"

    def __init__(
        self,
        coordinator: BilresaCoordinator,
        wheel: BilresaWheel,
        channel: int,
        link: MatterDeviceLink,
    ) -> None:
        self._coordinator = coordinator
        self._wheel = wheel
        self._channel = channel
        self._attr_unique_id = f"{wheel.node_id}_ch{channel}"
        self._attr_translation_placeholders = {"channel": str(channel)}
        attach_to_device(self, wheel, link, model="BILRESA scroll wheel")

    @callback
    def update_wheel(self, wheel: BilresaWheel) -> None:
        """Refresh metadata after a Matter node or firmware update."""
        self._wheel = wheel

    @property
    def available(self) -> bool:
        return self._coordinator.connected

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                signal_channel(self._wheel.node_id, self._channel),
                self._handle_action,
            )
        )
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_CONNECTION, self.async_write_ha_state
            )
        )

    @callback
    def _handle_action(self, action: WheelAction) -> None:
        if action.type == ACTION_ROTATE:
            event_type = (
                ET_ROTATE_UP if action.direction == DIRECTION_UP else ET_ROTATE_DOWN
            )
            self._trigger_event(event_type, {"notches": action.notches})
        elif action.type == ACTION_PRESS:
            event_type = PRESS_EVENT_TYPES.get(action.presses, PRESS_EVENT_TYPES[1])
            self._trigger_event(event_type, {"presses": action.presses})
        elif action.type == ACTION_HOLD:
            if attributes := _duration_attributes(action):
                self._trigger_event(ET_HOLD, attributes)
            else:
                self._trigger_event(ET_HOLD)
        elif action.type == ACTION_RELEASE:
            if attributes := _duration_attributes(action):
                self._trigger_event(ET_RELEASE, attributes)
            else:
                self._trigger_event(ET_RELEASE)
        else:
            return
        self.async_write_ha_state()


class BilresaButtonEvent(EventEntity):
    """A single physical button of the dual button (E2489) as an event entity.

    Unlike a wheel channel, a button carries no channel: both endpoints report
    `channel = None`, so they share the same per-channel dispatcher signal and
    are told apart by endpoint id. The advertised event types omit rotation and
    are capped by the endpoint's MultiPressMax, so a device that cannot triple
    press never offers a triple-press trigger.
    """

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_device_class = EventDeviceClass.BUTTON
    _attr_icon = "bilresa:dual-button"
    _attr_translation_key = "button"

    def __init__(
        self,
        coordinator: BilresaCoordinator,
        wheel: BilresaWheel,
        endpoint_id: int,
        button_index: int,
        multi_press_max: int | None,
        link: MatterDeviceLink,
    ) -> None:
        self._coordinator = coordinator
        self._wheel = wheel
        self._endpoint_id = endpoint_id
        self._attr_unique_id = f"{wheel.node_id}_ep{endpoint_id}"
        self._attr_translation_placeholders = {"button": str(button_index)}
        self._attr_event_types = button_event_types(multi_press_max)
        attach_to_device(self, wheel, link, model="BILRESA dual button")

    @callback
    def update_wheel(self, wheel: BilresaWheel) -> None:
        """Refresh metadata after a Matter node or firmware update."""
        self._wheel = wheel

    @property
    def available(self) -> bool:
        return self._coordinator.connected

    async def async_added_to_hass(self) -> None:
        # Both buttons share the channel=None signal; `_handle_action` filters
        # by endpoint so each entity keeps only its own button's gestures.
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                signal_channel(self._wheel.node_id, None),
                self._handle_action,
            )
        )
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_CONNECTION, self.async_write_ha_state
            )
        )

    @callback
    def _handle_action(self, action: WheelAction) -> None:
        if action.endpoint_id != self._endpoint_id:
            return
        if action.type == ACTION_PRESS:
            event_type = PRESS_EVENT_TYPES.get(action.presses, PRESS_EVENT_TYPES[1])
            # A press count above this button's MultiPressMax is not advertised;
            # drop it rather than raise on an unknown event type.
            if event_type not in self.event_types:
                return
            self._trigger_event(event_type, {"presses": action.presses})
        elif action.type == ACTION_HOLD:
            if attributes := _duration_attributes(action):
                self._trigger_event(ET_HOLD, attributes)
            else:
                self._trigger_event(ET_HOLD)
        elif action.type == ACTION_RELEASE:
            if attributes := _duration_attributes(action):
                self._trigger_event(ET_RELEASE, attributes)
            else:
                self._trigger_event(ET_RELEASE)
        else:
            return
        self.async_write_ha_state()


class BilresaNativeButton(EventEntity):
    """One physical button, reporting the standard button events.

    One decoded action becomes at most one standard event. Nothing is invented:
    a completion without a count is not called a single press, and a release that
    never arrives is not made up (Home Assistant ends a hold after 30 s itself).
    Rotation never reaches this entity.
    """

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_device_class = EventDeviceClass.BUTTON

    def __init__(
        self,
        coordinator: BilresaCoordinator,
        wheel: BilresaWheel,
        endpoint: SwitchEndpoint,
        button_index: int,
        link: MatterDeviceLink,
    ) -> None:
        self._coordinator = coordinator
        self._wheel = wheel
        self._endpoint_id = endpoint.endpoint_id
        self._channel = endpoint.channel
        self._attr_unique_id = f"{wheel.node_id}_ep{endpoint.endpoint_id}_button"
        self._attr_event_types = native_button_event_types(endpoint)
        if CORE_BUTTON_EVENTS and link.device is not None:
            # A device, area or label target skips diagnostic entities, so only the
            # Matter entity answers it; an automation that names this one still works.
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
            self._attr_entity_registry_enabled_default = False
        if endpoint.channel is None:
            self._attr_translation_key = "button_press"
            self._attr_translation_placeholders = {"button": str(button_index)}
            model = "BILRESA dual button"
        else:
            self._attr_translation_key = "channel_press"
            self._attr_translation_placeholders = {"channel": str(endpoint.channel)}
            model = "BILRESA scroll wheel"
        attach_to_device(self, wheel, link, model=model)

    @callback
    def update_endpoint(self, wheel: BilresaWheel, endpoint: SwitchEndpoint) -> None:
        """Follow a node or firmware update, including what the button can do."""
        self._wheel = wheel
        types = native_button_event_types(endpoint)
        if types != self._attr_event_types:
            self._attr_event_types = types
            if self.hass is not None:
                self.async_write_ha_state()

    @property
    def available(self) -> bool:
        return self._coordinator.connected

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                signal_channel(self._wheel.node_id, self._channel),
                self._handle_action,
            )
        )
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_CONNECTION, self.async_write_ha_state
            )
        )

    @callback
    def _handle_action(self, action: WheelAction) -> None:
        if action.endpoint_id != self._endpoint_id:
            return
        attributes: dict[str, int] | None = None
        if action.type == ACTION_PRESS and action.counted:
            event_type = SINGLE_PRESS if action.presses == 1 else MULTI_PRESS
            if action.presses > 1:
                attributes = {ATTR_PRESS_COUNT: action.presses}
        elif action.type == ACTION_HOLD:
            event_type = LONG_PRESS_START
        elif action.type == ACTION_RELEASE:
            event_type = LONG_PRESS_END
        else:
            return
        if event_type not in self.event_types:
            return
        self._trigger_event(event_type, attributes)
        self.async_write_ha_state()
