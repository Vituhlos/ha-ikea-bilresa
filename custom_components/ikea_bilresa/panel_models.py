"""Privacy-reviewed read models for the panel.

`PANEL_ROADMAP.md` Phase 1: pure, deterministic serializers over state that
already exists — the coordinator, config subentries, and the device/entity/area
registries. Nothing here mutates anything, subscribes to anything, or touches
Matter. Import it, call it, get a dict.

Three rules from the roadmap that shaped every function below:

- **Never serialize coordinator internals.** `BilresaCoordinator`, `BilresaWheel`
  and raw subentry dicts must not reach the frontend. Everything crossing the
  wire is built by hand here.
- **Never expose the Matter node ID.** The panel addresses a wheel by an opaque
  key; see `wheel_key`.
- **`unknown` is not `healthy`.** Where evidence is missing, say so.

The frontend contract these feed is drafted outside this repository. Keep the
two in step, or the panel will render fields nobody produces.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from typing import Any

from homeassistant.components.cover import CoverEntityFeature
from homeassistant.const import (
    ATTR_SUPPORTED_FEATURES,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .binding_config import binding_revision, editor_data
from .const import (
    ACTION_RUN,
    CLICK_NONE,
    CLICK_OFF,
    CLICK_ON,
    CLICK_TOGGLE,
    CONF_CHANNEL,
    CONF_CHANNEL_EXTERNAL,
    CONF_CLICK_ACTION,
    CONF_CLICK_TARGET,
    CONF_DOUBLE_ACTION,
    CONF_DOUBLE_TARGET,
    CONF_ENDPOINT,
    CONF_HOLD_ACTION,
    CONF_HOLD_TARGET,
    CONF_HOLD_TARGET_ACTION,
    CONF_MODE,
    CONF_NODE_ID,
    CONF_RAMP_DIRECTION,
    CONF_RAMP_MODE,
    CONF_SCENES,
    CONF_TARGET,
    CONF_TRIPLE_ACTION,
    CONF_TRIPLE_TARGET,
    DEFAULT_CLICK_ACTION,
    DEFAULT_HOLD_ACTION,
    DEFAULT_MODE,
    DEFAULT_TARGET_ACTION,
    DOMAIN,
    HOLD_NONE,
    HOLD_RAMP,
    HOLD_RUN,
    HOLD_TOGGLE,
    MODE_BRIGHTNESS,
    MODE_COLOR,
    MODE_COLOR_TEMP,
    MODE_COVER,
    MODE_COVER_TILT,
    MODE_FAN,
    MODE_NUMBER,
    MODE_TEMPERATURE,
    MODE_VOLUME,
    RAMP_DIRECTION_BOUNCE,
    ROLE_BUTTON,
    SUBENTRY_BINDING,
    SUBENTRY_WHEEL,
    binding_targets,
)
from .device_link import WheelAvailability, resolve_matter_device, wheel_availability
from .gesture_actions import target_service
from .model import BilresaWheel
from .panel_strings import localize

CONTRACT_VERSION = 6

# What the panel may say about a configured target, least to most severe.
TARGET_OK = "ok"
# The entity exists and cannot be reached right now: a bulb switched off at
# the wall, a device that is rebooting. Nothing in the binding is wrong.
TARGET_UNAVAILABLE = "unavailable"
# Home Assistant no longer knows the entity at all. Only this one is a
# problem the owner can fix by editing the binding.
TARGET_MISSING = "missing"
_TARGET_SEVERITY = (TARGET_OK, TARGET_UNAVAILABLE, TARGET_MISSING)

# Deliberately short: this is an addressing token, not a secret. Long enough not
# to collide across a household, short enough to read in a bug report.
_KEY_LENGTH = 12


def wheel_key(node_id: int) -> str:
    """Return a stable, opaque key for one wheel.

    The Matter node ID must not cross the wire (`PANEL_ROADMAP.md`), but the key
    must survive reloads and restarts or the panel loses its selection every time
    the integration reconnects. A hash of the node ID is both: deterministic
    without being the thing itself.

    This is not a security boundary. It stops the node ID leaking into
    screenshots, exported diagnostics and bug reports — which is the actual
    failure mode this project has already had once.
    """
    digest = sha256(f"{DOMAIN}:{node_id}".encode()).hexdigest()
    return digest[:_KEY_LENGTH]


@dataclass(slots=True)
class GestureSummary:
    """One physical gesture and the configured action it maps to."""

    gesture: str
    gesture_label: str
    action_label: str
    target_label: str | None = None
    target_state: str = TARGET_OK
    # True only for TARGET_MISSING. Kept beside target_state so a panel
    # script cached from before contract 6 still marks the right rows.
    target_missing: bool = False


@dataclass(slots=True)
class BindingEditor:
    """Editable binding data with an optimistic-concurrency token."""

    id: str
    revision: str
    data: dict[str, Any]


@dataclass(slots=True)
class ChannelSummary:
    """One channel of one wheel, as a human reads it."""

    channel: int
    # False means the owner switched this selector position off entirely: the
    # coordinator drops its actions before anything else sees them.
    enabled: bool = True
    configured: bool = False
    profile: str | None = None
    behaviour: str | None = None
    target_label: str | None = None
    target_state: str = TARGET_OK
    # True only for TARGET_MISSING. Kept beside target_state so a panel
    # script cached from before contract 6 still marks the right rows.
    target_missing: bool = False
    actions: list[GestureSummary] = field(default_factory=list)
    binding: BindingEditor | None = None


@dataclass(slots=True)
class ButtonSummary:
    """One physical button, addressed by its safe 1-based display index."""

    button: int
    configured: bool = False
    behaviour: str | None = None
    target_label: str | None = None
    target_state: str = TARGET_OK
    # True only for TARGET_MISSING. Kept beside target_state so a panel
    # script cached from before contract 6 still marks the right rows.
    target_missing: bool = False
    actions: list[GestureSummary] = field(default_factory=list)
    binding: BindingEditor | None = None


@dataclass(slots=True)
class WheelSettingsEditor:
    """The editable per-wheel settings, with a concurrency token.

    `subentry_id` is None until the owner saves for the first time: a wheel
    without stored settings still renders its defaults, and the first save
    creates the subentry.
    """

    subentry_id: str | None
    revision: str | None
    step: float
    acceleration: float
    channel_external: dict[str, bool] = field(default_factory=dict)


@dataclass(slots=True)
class WheelOverview:
    """One physical BILRESA device. No node ID, endpoint, serial or product."""

    key: str
    variant: str
    name: str
    area: str | None
    availability: WheelAvailability
    linked_to_matter: bool
    last_activity: str | None
    last_active_channel: int | None
    last_active_button: int | None
    channels: list[ChannelSummary] = field(default_factory=list)
    buttons: list[ButtonSummary] = field(default_factory=list)
    settings: WheelSettingsEditor | None = None


@dataclass(slots=True)
class OverviewSnapshot:
    """What the grid renders. `matter_connected` is integration-wide."""

    wheels: list[WheelOverview]
    matter_connected: bool
    event_source: str
    contract_version: int = CONTRACT_VERSION


def _entity_label(hass: HomeAssistant, entity_id: str | None) -> str | None:
    """Resolve an entity to the name the user gave it.

    Falls back to the entity_id only when nothing better exists. That is a
    deliberate leak of an identifier the user chose and can see in their own UI;
    it is not household-sensitive the way a node ID or serial is.
    """
    if not entity_id:
        return None
    state = hass.states.get(entity_id)
    if state is not None and (name := state.attributes.get("friendly_name")):
        return str(name)
    entry = er.async_get(hass).async_get(entity_id)
    if entry is not None and (label := entry.name or entry.original_name):
        return str(label)
    return entity_id


def _target_state(hass: HomeAssistant, entity_id: str | None) -> str:
    """Tell a target that is gone from one that is only out of reach.

    ``unknown`` is not a fault: a scene that was never activated and an idle
    media player both report it and both work. An entity with no state that
    the registry still knows (disabled, or its integration is not loaded) is
    out of reach, not gone.

    Detection only. The binding's own fail-closed behaviour is untouched — this
    must never be the thing that decides whether a command is sent.
    """
    if not entity_id:
        return TARGET_OK
    state = hass.states.get(entity_id)
    if state is None:
        if er.async_get(hass).async_get(entity_id) is not None:
            return TARGET_UNAVAILABLE
        return TARGET_MISSING
    if state.state == STATE_UNAVAILABLE:
        return TARGET_UNAVAILABLE
    return TARGET_OK


def _worst_target_state(states: Iterable[str]) -> str:
    """Return the most severe of several target states."""
    return max(states, key=_TARGET_SEVERITY.index, default=TARGET_OK)


def _targets_state(hass: HomeAssistant, value: Any) -> str:
    """The worst state among one target or the lights of a multi-light binding."""
    return _worst_target_state(
        _target_state(hass, entity_id) for entity_id in binding_targets(value)
    )


def _targets_label(hass: HomeAssistant, value: Any, language: str | None) -> str | None:
    """Name one target, or count several while naming one that is in trouble.

    A multi-light binding reads as "3 targets" while every light is fine. When
    one of them is missing or unavailable, the label names that light, so the
    warning the panel appends to it points at the light that needs attention.
    """
    targets = binding_targets(value)
    if len(targets) <= 1:
        return _entity_label(hass, targets[0] if targets else None)
    states = {entity_id: _target_state(hass, entity_id) for entity_id in targets}
    worst = _worst_target_state(states.values())
    if worst != TARGET_OK:
        culprit = next(e for e, state in states.items() if state == worst)
        return _entity_label(hass, culprit)
    return localize(language, "multiple_targets", count=len(targets))


def _as_int(value: Any) -> int | None:
    """Coerce a stored selector value to int, or None if it is not one.

    **Stored bindings hold `node_id` and `channel` as strings**, not ints: they
    come from config-flow selectors, and `"1"` is what lands in the subentry.
    Comparing them to `wheel.node_id`, which really is an int, silently matches
    nothing — every binding disappears and every channel reads "not configured".

    Do not "simplify" this to a direct comparison. It was written after the grid
    shipped claiming four configured channels were empty.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


@callback
def _binding_by_channel(entry: Any, node_id: int) -> dict[int, Any]:
    """Index this wheel's binding subentries by channel."""
    bindings: dict[int, Any] = {}
    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_BINDING:
            continue
        data = dict(subentry.data)
        if _as_int(data.get(CONF_NODE_ID)) != node_id:
            continue
        channel = _as_int(data.get(CONF_CHANNEL))
        if channel is not None:
            bindings[channel] = subentry
    return bindings


@callback
def settings_subentry(entry: Any, node_id: int) -> Any | None:
    """This wheel's `wheel_settings` subentry, if it has been saved yet."""
    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_WHEEL:
            continue
        if _as_int(dict(subentry.data).get(CONF_NODE_ID)) == node_id:
            return subentry
    return None


@callback
def _settings_editor(entry: Any, node_id: int, settings: Any) -> WheelSettingsEditor:
    """Serialize a wheel's settings with a token for conflict detection."""
    subentry = settings_subentry(entry, node_id)
    raw_external = (
        dict(subentry.data).get(CONF_CHANNEL_EXTERNAL, {}) if subentry else {}
    )
    channels = {
        str(endpoint.channel)
        for endpoint in entry.runtime_data.wheels[node_id].endpoints.values()
        if endpoint.channel is not None
    }
    return WheelSettingsEditor(
        subentry_id=subentry.subentry_id if subentry else None,
        # `binding_revision` is generic over subentries despite its name; the
        # token has to change whenever the stored data does, nothing more.
        revision=binding_revision(subentry) if subentry else None,
        step=settings.step,
        acceleration=settings.acceleration,
        channel_external={
            channel: raw_external.get(channel) is True for channel in channels
        }
        if isinstance(raw_external, Mapping)
        else {},
    )


@callback
def _binding_by_endpoint(entry: Any, node_id: int) -> dict[int, Any]:
    """Index this dual button's binding subentries by Matter endpoint."""
    bindings: dict[int, Any] = {}
    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_BINDING:
            continue
        data = dict(subentry.data)
        if _as_int(data.get(CONF_NODE_ID)) != node_id:
            continue
        endpoint = _as_int(data.get(CONF_ENDPOINT))
        if endpoint is not None:
            bindings[endpoint] = subentry
    return bindings


# The `panel_strings` key for each stored scroll mode.
#
# NOT keyed by CONF_BINDING_PROFILE: that is a config-flow-only field used to
# pick sensible defaults, and it is **never written to the subentry**. Reading it
# back returns None for every binding, which is how the first version of this
# grid reported four configured channels as "not configured".
_MODE_KEYS = {
    MODE_BRIGHTNESS: "mode_brightness",
    MODE_COLOR_TEMP: "mode_color_temp",
    MODE_COLOR: "mode_color",
    MODE_VOLUME: "mode_volume",
    MODE_COVER: "mode_cover_position",
    MODE_COVER_TILT: "mode_cover_tilt",
    MODE_TEMPERATURE: "mode_temperature",
    MODE_FAN: "mode_fan_speed",
    MODE_NUMBER: "mode_number",
}

# The same modes, named as the quantity a rotation moves rather than as the
# behavior of the binding. Kept beside `_MODE_KEYS` so a new mode cannot be
# added to one map and forgotten in the other.
_QUANTITY_KEYS = {
    MODE_BRIGHTNESS: "quantity_brightness",
    MODE_COLOR_TEMP: "quantity_color_temp",
    MODE_COLOR: "quantity_color",
    MODE_VOLUME: "quantity_volume",
    MODE_COVER: "quantity_cover_position",
    MODE_COVER_TILT: "quantity_cover_tilt",
    MODE_TEMPERATURE: "quantity_temperature",
    MODE_FAN: "quantity_fan_speed",
    MODE_NUMBER: "quantity_number",
}


def _behaviour_label(data: dict[str, Any], language: str | None) -> str | None:
    """A short, human phrase for what this binding does, in the user's language.

    Scenes take precedence because scene cycling overrides the normal
    single-press action, which is what a user would notice first.

    Localized here rather than in the frontend: the roadmap requires English and
    Czech to stay aligned, and a second copy of these phrases in JavaScript is
    how they drift.
    """
    if scenes := data.get(CONF_SCENES):
        return localize(language, "mode_scenes", count=len(scenes))
    if not data.get(CONF_TARGET):
        return localize(language, "button_actions")
    mode = data.get(CONF_MODE)
    if mode in _MODE_KEYS:
        return localize(language, _MODE_KEYS[mode])
    # A binding exists but its mode is unrecognised — say so rather than let it
    # read as unconfigured, which is a different and wrong thing.
    return str(mode) if mode else localize(language, "configured")


_CLICK_KEYS = {
    CLICK_TOGGLE: "action_toggle",
    CLICK_ON: "action_turn_on",
    CLICK_OFF: "action_turn_off",
    CLICK_NONE: "action_none",
}


def _action_key(action: str, target: str | list[str] | None) -> str:
    """The label key for what a press does to its target.

    A scene is run whatever was asked, and a script is run, stopped or toggled,
    so the words differ from a light's; ``gesture_actions`` holds the meaning.
    """
    if action == ACTION_RUN:
        # The actions a gesture runs belong to no target.
        return "action_run_actions"
    if action == CLICK_NONE or not target:
        return "action_none"
    # A multi-light binding presses every light the same way: judge by the first.
    call = target_service(binding_targets(target)[0], action)
    if call is None:
        return "action_none"
    domain, service = call
    if domain == "scene" or (domain, service) == ("script", "turn_on"):
        return "action_run"
    if (domain, service) == ("script", "turn_off"):
        return "action_stop"
    if action in _CLICK_KEYS:
        # Toggle, on and off have the same words whichever service carries them.
        return _CLICK_KEYS[action]
    # A verb of the entity's own kind ("play_pause", "return_home"): it has its
    # own words, named after the verb.
    return f"action_{action}"


def _gesture_summary(
    hass: HomeAssistant,
    language: str | None,
    gesture: str,
    action_key: str,
    target: str | list[str] | None = None,
) -> GestureSummary:
    """Build one localized read-only gesture row."""
    state = _targets_state(hass, target)
    return GestureSummary(
        gesture=gesture,
        gesture_label=localize(language, f"binding_gesture_{gesture}"),
        action_label=localize(language, action_key),
        target_label=_targets_label(hass, target, language),
        target_state=state,
        target_missing=state == TARGET_MISSING,
    )


def _cover_can_stop(hass: HomeAssistant, target: str | list[str] | None) -> bool:
    """Whether a wheel hold moves this target and stops it, as the binding does."""
    if not isinstance(target, str) or not target.startswith("cover."):
        return False
    state = hass.states.get(target)
    return state is not None and bool(
        state.attributes.get(ATTR_SUPPORTED_FEATURES, 0) & CoverEntityFeature.STOP
    )


def _cover_hold_direction(state: Any, direction: str) -> str | None:
    """The way a button hold moves a cover, or None when it cannot, as the binding.

    The binding needs STOP to end the movement and the feature of the way it
    moves (OPEN or CLOSE). A hold that alternates starts upward and only turns
    round after a hold that moved, so a cover that cannot open never moves and
    one that cannot close moves on its first hold only. At an end position it
    takes the only way left.
    """
    if state is None:
        return None
    if direction == RAMP_DIRECTION_BOUNCE:
        # A cover has no steps to turn around between: it alternates.
        direction = "alternate"
    features = state.attributes.get(ATTR_SUPPORTED_FEATURES, 0)
    if not features & CoverEntityFeature.STOP:
        return None
    can_open = bool(features & CoverEntityFeature.OPEN)
    can_close = bool(features & CoverEntityFeature.CLOSE)
    # At an end only one way is left; a hold toward that end moves nothing.
    position = state.attributes.get("current_position")
    if direction == "alternate" and position in (0, 100):
        direction = "down" if position == 100 else "up"
    if direction == "up":
        return "up" if can_open and position != 100 else None
    if direction == "down":
        return "down" if can_close and position != 0 else None
    if not can_open:
        return None
    return "alternate" if can_close else "up"


def _wheel_gesture_summaries(
    hass: HomeAssistant, data: dict[str, Any], language: str | None
) -> list[GestureSummary]:
    """Describe binding behavior without importing or executing binding.py.

    The defaults mirror ``BindingRuntime.__init__``. This is presentation only:
    it never decides whether an action runs and never calls a service.
    """
    target = data.get(CONF_TARGET)
    click_target = data.get(CONF_CLICK_TARGET) or target
    double_target = data.get(CONF_DOUBLE_TARGET)
    double_action = data.get(CONF_DOUBLE_ACTION, DEFAULT_TARGET_ACTION)
    triple_target = data.get(CONF_TRIPLE_TARGET)
    triple_action = data.get(CONF_TRIPLE_ACTION, DEFAULT_TARGET_ACTION)
    hold_target = data.get(CONF_HOLD_TARGET)
    hold_target_action = data.get(CONF_HOLD_TARGET_ACTION, DEFAULT_TARGET_ACTION)
    hold_action = data.get(CONF_HOLD_ACTION, DEFAULT_HOLD_ACTION)
    scenes = list(data.get(CONF_SCENES) or [])

    # Name the quantity the rotation changes, not the act of changing it. The
    # channel subtitle directly above already names the mode, so repeating it
    # here would say the same thing twice, and an infinitive ("Adjust target")
    # reads as a button rather than a description of what the gesture does.
    # A stored binding may predate the mode field, and BindingRuntime falls back
    # to the same default, so the ledger must not claim a different quantity
    # from the one the binding would actually move.
    mode = str(data.get(CONF_MODE) or DEFAULT_MODE)
    summaries = [
        _gesture_summary(
            hass,
            language,
            "rotation",
            _QUANTITY_KEYS.get(mode, "quantity_brightness")
            if target
            else "action_none",
            target,
        )
    ]

    if scenes:
        scene_labels = [
            label for scene in scenes if (label := _entity_label(hass, scene))
        ]
        scenes_state = _worst_target_state(
            _target_state(hass, scene) for scene in scenes
        )
        summaries.append(
            GestureSummary(
                gesture="short_press",
                gesture_label=localize(language, "binding_gesture_short_press"),
                action_label=localize(language, "action_cycle_scenes"),
                target_label=" / ".join(scene_labels) or None,
                target_state=scenes_state,
                target_missing=scenes_state == TARGET_MISSING,
            )
        )
    else:
        click_action = data.get(CONF_CLICK_ACTION, DEFAULT_CLICK_ACTION)
        summaries.append(
            _gesture_summary(
                hass,
                language,
                "short_press",
                _action_key(click_action, click_target),
                None if click_action == CLICK_NONE else click_target,
            )
        )

    summaries.extend(
        (
            _gesture_summary(
                hass,
                language,
                "double_press",
                _action_key(double_action, double_target),
                double_target,
            ),
            _gesture_summary(
                hass,
                language,
                "triple_press",
                _action_key(triple_action, triple_target),
                triple_target,
            ),
        )
    )

    if hold_action == HOLD_RAMP:
        ramp_mode = str(data.get(CONF_RAMP_MODE) or mode)
        direction = str(data.get(CONF_RAMP_DIRECTION, "alternate"))
        hold_key = "action_ramp"
        if ramp_mode == MODE_COVER and _cover_can_stop(hass, target):
            fixed = direction in ("up", "down")
            hold_key = f"action_cover_ramp_{direction if fixed else 'alternate'}"
        elif ramp_mode == MODE_BRIGHTNESS and direction != "alternate":
            hold_key = f"action_ramp_{direction}"
        elif ramp_mode != mode:
            # Name what the hold changes when it is not what turning changes.
            hold_key = _QUANTITY_KEYS.get(ramp_mode, hold_key)
        summaries.append(_gesture_summary(hass, language, "hold", hold_key, target))
        summaries.append(
            _gesture_summary(hass, language, "release", "action_stop_ramp", target)
        )
    elif hold_action == HOLD_TOGGLE and hold_target:
        summaries.append(
            _gesture_summary(
                hass,
                language,
                "hold",
                _action_key(hold_target_action, hold_target),
                hold_target,
            )
        )
        summaries.append(_gesture_summary(hass, language, "release", "action_none"))
    elif hold_action == HOLD_RUN:
        summaries.append(_gesture_summary(hass, language, "hold", "action_run_actions"))
        summaries.append(_gesture_summary(hass, language, "release", "action_none"))
    else:
        # HOLD_NONE and a toggle without a target both execute nothing.
        summaries.append(_gesture_summary(hass, language, "hold", "action_none"))
        summaries.append(_gesture_summary(hass, language, "release", "action_none"))
    return summaries


def _button_gesture_summaries(
    hass: HomeAssistant,
    data: dict[str, Any],
    language: str | None,
    *,
    multi_press_max: int,
) -> list[GestureSummary]:
    """Describe only gestures the dual-button endpoint can actually emit."""
    click_action = data.get(CONF_CLICK_ACTION, DEFAULT_CLICK_ACTION)
    click_target = data.get(CONF_CLICK_TARGET)
    summaries = [
        _gesture_summary(
            hass,
            language,
            "short_press",
            _action_key(click_action, click_target),
            None if click_action == CLICK_NONE else click_target,
        )
    ]
    if multi_press_max >= 2:
        double_target = data.get(CONF_DOUBLE_TARGET)
        double_action = data.get(CONF_DOUBLE_ACTION, DEFAULT_TARGET_ACTION)
        summaries.append(
            _gesture_summary(
                hass,
                language,
                "double_press",
                _action_key(double_action, double_target),
                double_target,
            )
        )

    hold_action = data.get(CONF_HOLD_ACTION, DEFAULT_HOLD_ACTION)
    hold_target = data.get(CONF_HOLD_TARGET)
    hold_target_action = data.get(CONF_HOLD_TARGET_ACTION, DEFAULT_TARGET_ACTION)
    if hold_action == HOLD_RAMP:
        stored_direction = str(data.get(CONF_RAMP_DIRECTION, "alternate"))
        direction: str | None = stored_direction
        ramp_mode = str(data.get(CONF_RAMP_MODE) or "")
        first_target = (binding_targets(hold_target) or [""])[0]
        # The runtime moves a cover whatever ramp mode is stored: a button hold
        # on a cover is always a cover hold, never a tilt or a light quantity.
        cover = first_target.startswith("cover.")
        if cover:
            direction = _cover_hold_direction(
                hass.states.get(first_target), stored_direction
            )
        if (cover and direction is None) or (
            not cover and ramp_mode in (MODE_COVER, MODE_COVER_TILT)
        ):
            # The runtime skips a hold it could not move and stop. The target
            # stays on the row, so a missing or unavailable one is still seen.
            summaries.append(
                _gesture_summary(hass, language, "hold", "action_none", hold_target)
            )
            summaries.append(
                _gesture_summary(hass, language, "release", "action_none", hold_target)
            )
            return summaries
        if (
            cover
            or ramp_mode in ("", MODE_BRIGHTNESS)
            or ramp_mode not in (_QUANTITY_KEYS)
        ):
            hold_key = f"action_{'cover_' if cover else ''}ramp_{direction}"
        else:
            # Name what the hold changes when it is not the brightness.
            hold_key = _QUANTITY_KEYS[ramp_mode]
        summaries.append(
            _gesture_summary(hass, language, "hold", hold_key, hold_target)
        )
        summaries.append(
            _gesture_summary(
                hass,
                language,
                "release",
                "action_stop_cover" if cover else "action_stop_ramp",
                hold_target,
            )
        )
    elif hold_action == HOLD_TOGGLE and hold_target:
        summaries.append(
            _gesture_summary(
                hass,
                language,
                "hold",
                _action_key(hold_target_action, hold_target),
                hold_target,
            )
        )
        summaries.append(_gesture_summary(hass, language, "release", "action_none"))
    elif hold_action == HOLD_RUN:
        summaries.append(_gesture_summary(hass, language, "hold", "action_run_actions"))
        summaries.append(_gesture_summary(hass, language, "release", "action_none"))
    else:
        summaries.append(_gesture_summary(hass, language, "hold", "action_none"))
        summaries.append(_gesture_summary(hass, language, "release", "action_none"))
    return summaries


def _button_target_label(
    hass: HomeAssistant, data: dict[str, Any], language: str | None
) -> str | None:
    """Summarize one or several configured press targets without hiding either."""
    targets: list[str] = []
    if data.get(CONF_CLICK_ACTION, DEFAULT_CLICK_ACTION) != CLICK_NONE and (
        target := data.get(CONF_CLICK_TARGET)
    ):
        targets.append(str(target))
    if target := data.get(CONF_DOUBLE_TARGET):
        targets.append(str(target))
    if target := data.get(CONF_TRIPLE_TARGET):
        targets.append(str(target))
    if data.get(CONF_HOLD_ACTION, DEFAULT_HOLD_ACTION) != HOLD_NONE and (
        target := data.get(CONF_HOLD_TARGET)
    ):
        targets.append(str(target))
    unique = list(dict.fromkeys(targets))
    if not unique:
        return None
    if len(unique) > 1:
        return localize(language, "multiple_targets", count=len(unique))
    return _entity_label(hass, unique[0])


@callback
def _channel_summaries(
    hass: HomeAssistant,
    wheel: BilresaWheel,
    bindings: dict[int, Any],
    language: str | None,
    settings: Any,
) -> list[ChannelSummary]:
    """One summary per channel the device itself reports.

    Channels come from the wheel's own Matter descriptors, never from a hard-coded
    three: `model.py` derives them per device, and a future BILRESA may differ.
    An unconfigured channel is a real state the grid must show, so every channel
    appears whether or not a binding exists.
    """
    channels = sorted(
        {ep.channel for ep in wheel.endpoints.values() if ep.channel is not None}
    )
    summaries: list[ChannelSummary] = []
    for channel in channels:
        enabled = settings.channel_enabled(channel)
        subentry = bindings.get(channel)
        if subentry is None:
            summaries.append(ChannelSummary(channel=channel, enabled=enabled))
            continue
        data = dict(subentry.data)
        target = data.get(CONF_TARGET)
        # The click target defaults to the scroll target, mirroring binding.py.
        click_target = data.get(CONF_CLICK_TARGET) or target
        # A scene cycle replaces the short press, and "no action" never uses its
        # target. A target left in the stored data then does nothing, so it must
        # not report a fault that the editor no longer shows.
        if data.get(CONF_SCENES) or (
            data.get(CONF_CLICK_ACTION, DEFAULT_CLICK_ACTION) == CLICK_NONE
        ):
            click_target = None
        actions = _wheel_gesture_summaries(hass, data, language)
        state = _worst_target_state(
            [
                _targets_state(hass, target),
                _targets_state(hass, click_target),
                *(action.target_state for action in actions),
            ]
        )
        summaries.append(
            ChannelSummary(
                channel=channel,
                enabled=enabled,
                configured=True,
                # The stored scroll mode. CONF_BINDING_PROFILE is not persisted.
                profile=data.get(CONF_MODE),
                behaviour=_behaviour_label(data, language),
                target_label=(
                    _targets_label(hass, target, language)
                    if target
                    else _button_target_label(hass, data, language)
                ),
                target_state=state,
                target_missing=state == TARGET_MISSING,
                actions=actions,
                binding=(
                    BindingEditor(
                        id=subentry.subentry_id,
                        revision=binding_revision(subentry),
                        data=editor_data(data),
                    )
                    if hasattr(subentry, "subentry_id") and hasattr(subentry, "title")
                    else None
                ),
            )
        )
    return summaries


@callback
def _button_summaries(
    hass: HomeAssistant,
    wheel: BilresaWheel,
    bindings: dict[int, Any],
    language: str | None,
) -> list[ButtonSummary]:
    """Return the two physical buttons without exposing their Matter endpoints."""
    endpoints = sorted(
        (
            endpoint
            for endpoint in wheel.endpoints.values()
            if endpoint.role == ROLE_BUTTON
        ),
        key=lambda endpoint: endpoint.endpoint_id,
    )
    summaries: list[ButtonSummary] = []
    for button, endpoint in enumerate(endpoints, start=1):
        subentry = bindings.get(endpoint.endpoint_id)
        if subentry is None:
            summaries.append(ButtonSummary(button=button))
            continue
        data = dict(subentry.data)
        actions = _button_gesture_summaries(
            hass,
            data,
            language,
            multi_press_max=endpoint.multi_press_max or 1,
        )
        state = _worst_target_state(action.target_state for action in actions)
        summaries.append(
            ButtonSummary(
                button=button,
                configured=True,
                behaviour=localize(language, "button_actions"),
                target_label=_button_target_label(hass, data, language),
                target_state=state,
                target_missing=state == TARGET_MISSING,
                actions=actions,
                binding=(
                    BindingEditor(
                        id=subentry.subentry_id,
                        revision=binding_revision(subentry),
                        data=editor_data(data),
                    )
                    if hasattr(subentry, "subentry_id") and hasattr(subentry, "title")
                    else None
                ),
            )
        )
    return summaries


@callback
def _last_activity(
    hass: HomeAssistant, wheel: BilresaWheel
) -> tuple[str | None, int | None, int | None]:
    """Return (ISO timestamp, channel, button) for the newest device event.

    Read from this integration's own `event` entities, whose state IS the
    timestamp of the last event (`event.py`). The coordinator cannot answer this:
    its `_recent_events` deque carries no node ID, and endpoints are numbered per
    node, so two wheels both have an endpoint 1.

    `EventEntity` does not restore state, so this is `(None, None)` after every
    Home Assistant restart until the wheel is next touched. That is "no activity
    yet" and the UI must render it as such — never as a fault.
    """
    registry = er.async_get(hass)
    candidates: list[tuple[str, int | None, int | None]] = []
    if wheel.is_dual_button:
        endpoints = sorted(
            (ep for ep in wheel.endpoints.values() if ep.role == ROLE_BUTTON),
            key=lambda endpoint: endpoint.endpoint_id,
        )
        candidates.extend(
            (f"{wheel.node_id}_ep{endpoint.endpoint_id}", None, button)
            for button, endpoint in enumerate(endpoints, start=1)
        )
    else:
        candidates.extend(
            (f"{wheel.node_id}_ch{channel}", channel, None)
            for channel in sorted(
                {
                    ep.channel
                    for ep in wheel.endpoints.values()
                    if ep.channel is not None
                }
            )
        )

    newest: tuple[str, int | None, int | None] | None = None
    for unique_id, channel, button in candidates:
        entity_id = registry.async_get_entity_id("event", DOMAIN, unique_id)
        if entity_id is None:
            continue
        state = hass.states.get(entity_id)
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            continue
        # States are ISO 8601 UTC timestamps, so lexical order is chronological.
        if newest is None or state.state > newest[0]:
            newest = (state.state, channel, button)
    return newest if newest is not None else (None, None, None)


@callback
def _wheel_name_and_area(
    hass: HomeAssistant, device: dr.DeviceEntry | None, wheel: BilresaWheel
) -> tuple[str, str | None]:
    """Resolve the user-visible name and area.

    NOT `wheel.name`: `model.py` sets it to the Matter *product* name, which is
    identical for every BILRESA in the household. Using it labels every wheel the
    same. The registry holds the name the user actually chose.
    """
    if device is None:
        return (wheel.name, None)
    name = device.name_by_user or device.name or wheel.name
    area = None
    if device.area_id:
        area_registry = ar.async_get(hass)
        if (area_entry := area_registry.async_get_area(device.area_id)) is not None:
            area = area_entry.name
    return (name, area)


@callback
def async_overview_snapshot(
    hass: HomeAssistant, entry: Any, language: str | None = None
) -> dict[str, Any]:
    """Build the whole overview. Deterministic, bounded, no I/O.

    Bounded by construction: one entry per discovered wheel, one summary per
    channel the device reports. Nothing here grows with uptime or event volume.

    `language` is the viewing user's, sent by the panel: Home Assistant keeps a
    user's language in the browser, not on the connection. Without it (an older
    panel script, or a server-side caller) the instance language is used.
    """
    coordinator = entry.runtime_data
    language = language or getattr(hass.config, "language", None)
    wheels: list[WheelOverview] = []

    for node_id, wheel in sorted(coordinator.wheels.items()):
        link = resolve_matter_device(
            hass,
            matter_url=coordinator.url,
            server_info=coordinator.matter_server_info,
            wheel=wheel,
        )
        name, area = _wheel_name_and_area(hass, link.device, wheel)
        last_activity, last_channel, last_button = _last_activity(hass, wheel)
        settings = coordinator.settings_for(node_id)
        channels = (
            []
            if wheel.is_dual_button
            else _channel_summaries(
                hass, wheel, _binding_by_channel(entry, node_id), language, settings
            )
        )
        buttons = (
            _button_summaries(
                hass, wheel, _binding_by_endpoint(entry, node_id), language
            )
            if wheel.is_dual_button
            else []
        )
        wheels.append(
            WheelOverview(
                key=wheel_key(node_id),
                variant=wheel.variant,
                name=name,
                area=area,
                # Per-wheel reachability, not the server connection. See
                # device_link.wheel_availability.
                availability=wheel_availability(hass, link.device),
                linked_to_matter=link.device is not None,
                last_activity=last_activity,
                last_active_channel=last_channel,
                last_active_button=last_button,
                channels=channels,
                buttons=buttons,
                # A dual button has no channels to disable and no dials, so it
                # gets no settings editor at all.
                settings=(
                    None
                    if wheel.is_dual_button
                    else _settings_editor(entry, node_id, settings)
                ),
            )
        )

    snapshot = OverviewSnapshot(
        wheels=wheels,
        matter_connected=bool(coordinator.connected),
        event_source=str(coordinator.event_source),
    )
    return asdict(snapshot)
