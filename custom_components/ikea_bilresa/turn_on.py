"""What a press that switches a light on sets it to.

The values belong to the binding, not to the light: a press that toggles or turns
on a light sends them with ``light.turn_on``. Only what the light can show is
sent, so one binding may serve a brightness-only bulb and a colour one.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.components.light import (
    LightEntityCapabilityAttribute,
    brightness_supported,
    color_supported,
    color_temp_supported,
)
from homeassistant.core import State

from .const import (
    CLICK_ON,
    CLICK_TOGGLE,
    CONF_ON_BRIGHTNESS,
    CONF_ON_COLOR_MODE,
    CONF_ON_HUE,
    CONF_ON_KELVIN,
    CONF_ON_SATURATION,
    CONF_ON_TRANSITION,
    ON_COLOR,
    ON_COLOR_TEMP,
)

# Fields of light.turn_on. Home Assistant 2027.1 deprecates its constants for
# them, and the enum that replaces them does not exist in 2026.8 yet.
_BRIGHTNESS_PCT = "brightness_pct"
_COLOR_TEMP_KELVIN = "color_temp_kelvin"
_HS_COLOR = "hs_color"
_TRANSITION = "transition"


class TurnOnDefaults:
    """The configured values, applied to one light at a time."""

    def __init__(self, data: Mapping[str, Any]) -> None:
        self._brightness = data.get(CONF_ON_BRIGHTNESS)
        self._color_mode = data.get(CONF_ON_COLOR_MODE)
        self._kelvin = data.get(CONF_ON_KELVIN)
        self._hue = data.get(CONF_ON_HUE)
        self._saturation = data.get(CONF_ON_SATURATION, 100)
        self._transition = data.get(CONF_ON_TRANSITION) or 0

    def switches_on(self, state: State, action: str) -> bool:
        """Whether ``action`` on this light means switching it on with values.

        A toggle of a lit light switches it off as ever, and "turn on" sets the
        values on a lit light too: it asks for that state, whatever was before.
        """
        if not self.data(state):
            return False
        return action == CLICK_ON or (action == CLICK_TOGGLE and state.state == "off")

    def data(self, state: State) -> dict[str, Any]:
        """The ``light.turn_on`` data this light can follow; empty for none."""
        modes = (
            state.attributes.get(LightEntityCapabilityAttribute.SUPPORTED_COLOR_MODES)
            or ()
        )
        data: dict[str, Any] = {}
        if self._brightness is not None and brightness_supported(modes):
            data[_BRIGHTNESS_PCT] = self._brightness
        if self._color_mode == ON_COLOR_TEMP and self._kelvin is not None:
            # Home Assistant shows a white on a colour-only light as a colour.
            if color_temp_supported(modes):
                data[_COLOR_TEMP_KELVIN] = self._within(state, self._kelvin)
            elif color_supported(modes):
                data[_COLOR_TEMP_KELVIN] = round(self._kelvin)
        elif (
            self._color_mode == ON_COLOR
            and self._hue is not None
            and color_supported(modes)
        ):
            data[_HS_COLOR] = [self._hue, self._saturation]
        if self._transition:
            data[_TRANSITION] = self._transition
        return data

    @staticmethod
    def _within(state: State, kelvin: float) -> int:
        low = state.attributes.get("min_color_temp_kelvin") or kelvin
        high = state.attributes.get("max_color_temp_kelvin") or kelvin
        return round(min(high, max(low, kelvin)))
