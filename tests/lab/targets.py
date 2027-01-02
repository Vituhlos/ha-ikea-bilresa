"""In-memory targets: lights, a light group, covers, fans, media players,
thermostats and numbers.

A target models the *device and its service validation*, not the binding. It
accepts a service call, remembers what was requested and reports it back after
a delay the scenario chooses (``echo_delay``; ``None`` never reports). None of
the binding's arithmetic is repeated here.

Three different things are kept apart:

* *requested* / *applied*: what the device actually is (``_applied``). A service
  call changes it at once, and so does an outside change.
* *reported*: what Home Assistant sees (``_reported``). It follows the device
  only when a report arrives: a delayed echo of a command, or the report that
  goes with an outside change.
* an *echo* only moves the reported value. It never changes the device.

An outside change (``TargetRegistry.external_change``) moves both. An echo that
was already in flight when it happened is, by default, superseded and dropped:
the device reports in order, and its newest state supersedes older reports.
``stale_echoes="drop"`` models the opposite, a reordered stale report that
arrives after the change and leaves reported and device disagreeing.

How the service data is treated follows Home Assistant core 2026.9 (the
version in the test environment): the service schema of each domain, then what
the entity base class does (``light.filter_turn_on_params`` drops what a light
does not support, ``number``/``climate`` refuse a value outside the range, a fan
``set_percentage`` of 0 turns it off, ...). Where a value is changed further it
is the *device* doing it (a bulb clamps a colour temperature to its range and
may store mireds, a fan has a few speeds, a speaker has volume steps); each
such model is an option and is named where it is made. Every refusal raises
``TargetRejected`` with a short reason; nothing is silently accepted that Home
Assistant would refuse. Simplifications are marked ``SIMPLIFICATION``.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
import math
from types import SimpleNamespace
from typing import Any

from homeassistant.core import State
from homeassistant.util import color as color_util
from homeassistant.util.percentage import (
    percentage_to_ranged_value,
    ranged_value_to_percentage,
)

from .fake_clock import FakeClock, FakeScheduler
from .service_spy import LabSafetyViolation, SafetyLog, TargetRejected

_STAMP = datetime(2026, 1, 1, tzinfo=UTC)
_SWITCH = ("turn_on", "turn_off", "toggle")
# gesture_verbs sends a switchable entity's toggle/on/off through ``homeassistant``.
_SHARED = frozenset(("homeassistant", name) for name in _SWITCH)


class Target:
    """One simulated entity. ``apply`` returns (snapshot, extra report delay)."""

    # The fields an outside change (``external_change`` op) may set.
    EXTERNAL_FIELDS: frozenset[str] = frozenset()
    # ``homeassistant.<service>`` calls the entity's own domain has no service for.
    # Core logs "does not support entities" and does nothing; so does the lab
    # (the call succeeds, the history shows an ``unsupported`` row).
    NOOP_SERVICES: frozenset[str] = frozenset()

    def __init__(self, entity_id: str, *, echo_delay: float | None = 0.0) -> None:
        if echo_delay is not None and echo_delay < 0:
            raise ValueError("echo_delay is None or >= 0")
        self.entity_id = entity_id
        self.echo_delay = echo_delay
        self.available = True

    def services(self) -> frozenset[tuple[str, str]]:
        """The (domain, service) pairs this kind of entity understands."""
        raise NotImplementedError

    def accepts(self, domain: str, service: str) -> bool:
        return (domain, service) in self.services()

    def device_snapshot(self) -> Any:
        """The device state before a command (for reports that depend on it)."""
        return self._applied  # type: ignore[attr-defined]

    def extra_reports(self, before: Any, after: Any) -> list[tuple[float, Any]]:
        """Further reports a command causes besides its echo: (delay, snapshot)."""
        return []

    def apply(self, service: str, data: dict[str, Any]) -> tuple[Any, float]:
        raise NotImplementedError

    def publish(self, snapshot: Any) -> None:
        """A report arrived: only what Home Assistant sees changes."""
        self._reported = snapshot

    def set_device(self, snapshot: Any) -> None:
        """Somebody else changed the device: it is that now, and it says so."""
        self._applied = snapshot
        self._reported = snapshot

    def snapshot_from(self, fields: dict[str, Any]) -> Any:
        """The device state an outside change with these fields leaves."""
        raise NotImplementedError

    def reported_state(self) -> tuple[str, dict[str, Any]]:
        raise NotImplementedError

    def requested(self) -> dict[str, Any]:
        raise NotImplementedError

    def value(self) -> Any:
        """The one number a timeline prints for this target's reported state."""
        raise NotImplementedError


def _number(data: dict[str, Any], key: str) -> float:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TargetRejected(f"{key}_not_numeric")
    return float(value)


def _only(data: dict[str, Any], allowed: set[str]) -> None:
    extra = set(data) - allowed
    if extra:
        raise TargetRejected(f"unsupported_attribute:{sorted(extra)[0]}")


def _fields(fields: dict[str, Any], allowed: frozenset[str]) -> None:
    extra = set(fields) - allowed
    if extra or not fields:
        raise ValueError(f"an outside change sets some of {sorted(allowed)}")


def _clamp(value: float, low: float, high: float) -> float:
    return min(high, max(low, value))


# -- lights -----------------------------------------------------------------

LIGHT_COLOR_MODES = ("brightness", "color_temp", "hs", "rgb")
_COLOUR_KEYS = ("color_temp_kelvin", "hs_color", "rgb_color")


class LightTarget(Target):
    """A light; ``transition`` delays the report, as a real fade does.

    ``color_modes`` is the light's ``supported_color_modes`` (default
    ``["brightness"]``, a plain dimmer; ``"brightness"`` cannot be combined, as in
    Home Assistant). The snapshot is ``(on, brightness, color_mode, kelvin, hs)``;
    an outside change may still pass the old ``(on, brightness)`` pair.

    Service data, as Home Assistant core treats it: ``brightness`` is coerced to
    an integer and clamped to 0..255, and 0 turns the light off; ``transition``
    is clamped to 0..6553 s and dropped if ``transition_supported`` is False;
    ``hs_color`` outside 0..360 / 0..100 and an ``rgb_color`` that is not three
    bytes are refused; a colour the light has no mode for is converted the way
    ``process_turn_on_params`` does (kelvin -> hs on a colour light, hs -> rgb
    on an rgb light, hs/rgb -> kelvin through xy on a white-only light) or, with
    no mode to take it, dropped; any other key is refused (the schema is closed).

    The device then clamps a colour temperature to ``min_kelvin``..``max_kelvin``
    (core does not; a real bulb does) and, with ``kelvin_in_mireds``, stores it
    in whole mireds as Zigbee bulbs do, so 2701 K comes back as 2702 K. An rgb
    light stores bytes, so its hue comes back quantized.

    SIMPLIFICATION: turning on a light that is off without a brightness sets 255
    (a real light often restores its last level); ``toggle`` acts on the device
    state, not on the reported one; a fade is one report at its end.
    """

    EXTERNAL_FIELDS = frozenset(
        {"on", "brightness", "color_mode", "color_temp_kelvin", "hs_color"}
    )

    def __init__(
        self,
        entity_id: str,
        *,
        on: bool = True,
        brightness: int = 128,
        echo_delay: float | None = 0.0,
        color_modes: list[str] | None = None,
        color_temp_kelvin: int | None = None,
        min_kelvin: int = 2000,
        max_kelvin: int = 6500,
        hs_color: list[float] | None = None,
        kelvin_in_mireds: bool = False,
        transition_supported: bool = True,
    ) -> None:
        super().__init__(entity_id, echo_delay=echo_delay)
        modes = list(color_modes or ["brightness"])
        if (
            len(set(modes)) != len(modes)
            or set(modes) - set(LIGHT_COLOR_MODES)
            or ("brightness" in modes and len(modes) > 1)
        ):
            raise ValueError(
                f"color_modes is one of {LIGHT_COLOR_MODES} or a mix of colour modes"
            )
        if not 0 < min_kelvin <= max_kelvin:
            raise ValueError("0 < min_kelvin <= max_kelvin")
        self.color_modes = modes
        self.min_kelvin, self.max_kelvin = int(min_kelvin), int(max_kelvin)
        self.kelvin_in_mireds = kelvin_in_mireds
        self.transition_supported = transition_supported
        self._legacy = modes == ["brightness"]
        kelvin = hs = None
        mode = "brightness"
        if "color_temp" in modes:
            kelvin = self._device_kelvin(
                color_temp_kelvin or (self.min_kelvin + self.max_kelvin) // 2
            )
            mode = "color_temp"
        if self._colour_modes():
            hs = tuple(hs_color or (30.0, 60.0))
            if hs_color is not None or mode == "brightness":
                mode = self._colour_modes()[0]
                hs = self._device_hs(hs)  # type: ignore[arg-type]
        self._applied = (on, brightness, mode, kelvin, hs)
        self._reported = self._applied
        self._colour0 = self._applied[2:]

    def _colour_modes(self) -> list[str]:
        return [m for m in self.color_modes if m in ("hs", "rgb")]

    def _device_kelvin(self, kelvin: float) -> int:
        kelvin = int(_clamp(kelvin, self.min_kelvin, self.max_kelvin))
        if self.kelvin_in_mireds:
            mired = color_util.color_temperature_kelvin_to_mired(kelvin)
            kelvin = color_util.color_temperature_mired_to_kelvin(mired)
        return kelvin

    def _device_hs(self, hs: tuple[float, float]) -> tuple[float, float]:
        if "hs" in self.color_modes:
            return (float(hs[0]), float(hs[1]))
        return color_util.color_RGB_to_hs(*color_util.color_hs_to_RGB(*hs))

    def _coerce(self, snapshot: Any) -> tuple[Any, ...]:
        if len(snapshot) == 2:  # the old (on, brightness) form
            device = (
                self._applied if len(self._applied) == 5 else (0, 0, *self._colour0)
            )
            return (*snapshot, *device[2:])
        return tuple(snapshot)

    def services(self) -> frozenset[tuple[str, str]]:
        return frozenset({("light", name) for name in _SWITCH} | _SHARED)

    def _colour(self, data: dict[str, Any]) -> tuple[str, Any] | None:
        """(mode, value) the request asks the device for, after core's conversions."""
        modes = self.color_modes
        if "color_temp_kelvin" in data:
            kelvin = int(_number(data, "color_temp_kelvin"))
            if kelvin < 0:
                raise TargetRejected("color_temp_kelvin_out_of_range")
            if "color_temp" in modes:
                return "color_temp", kelvin
            if self._colour_modes():
                return "hs", color_util.color_temperature_to_hs(kelvin)
            return None
        hs = None
        if "hs_color" in data:
            raw = data["hs_color"]
            if not isinstance(raw, list | tuple) or len(raw) != 2:
                raise TargetRejected("hs_color_invalid")
            hs = (_number({"h": raw[0]}, "h"), _number({"s": raw[1]}, "s"))
            if not (0 <= hs[0] <= 360 and 0 <= hs[1] <= 100):
                raise TargetRejected("hs_color_out_of_range")
        elif "rgb_color" in data:
            raw = data["rgb_color"]
            if (
                not isinstance(raw, list | tuple)
                or len(raw) != 3
                or not all(type(c) is int and 0 <= c <= 255 for c in raw)
            ):
                raise TargetRejected("rgb_color_invalid")
            hs = color_util.color_RGB_to_hs(*raw)
        if hs is None:
            return None
        if self._colour_modes():
            return "hs", hs
        if "color_temp" in modes:
            xy = color_util.color_hs_to_xy(*hs)
            return "color_temp", color_util.color_xy_to_temperature(*xy)
        return None

    def apply(self, service: str, data: dict[str, Any]) -> tuple[Any, float]:
        on, brightness, mode, kelvin, hs = self._coerce(self._applied)
        turn_on_keys = {"brightness", "transition", *_COLOUR_KEYS}
        _only(data, {"transition"} if service == "turn_off" else turn_on_keys)
        if service == "turn_off" or (service == "toggle" and on):
            transition = self._transition(data)
            self._applied = (False, brightness, mode, kelvin, hs)
            return self._applied, transition
        if sum(k in data for k in _COLOUR_KEYS) > 1:
            raise TargetRejected("two_colours")  # vol.Exclusive in the schema
        transition = self._transition(data)
        colour = self._colour(data)
        if "brightness" in data:
            brightness = int(_clamp(int(_number(data, "brightness")), 0, 255))
            if brightness == 0:  # core turns the light off
                self._applied = (False, self._applied[1], mode, kelvin, hs)
                return self._applied, transition
        elif not on:
            brightness = 255
        if colour is not None:
            mode = colour[0] if colour[0] == "color_temp" else self._colour_modes()[0]
            if colour[0] == "color_temp":
                kelvin = self._device_kelvin(colour[1])
            else:
                hs = self._device_hs(colour[1])
        self._applied = (True, brightness, mode, kelvin, hs)
        return self._applied, transition

    def _transition(self, data: dict[str, Any]) -> float:
        if "transition" not in data or not self.transition_supported:
            return 0.0
        return _clamp(_number(data, "transition"), 0.0, 6553.0)

    def publish(self, snapshot: Any) -> None:
        self._reported = self._coerce(snapshot)

    def set_device(self, snapshot: Any) -> None:
        self._applied = self._reported = self._coerce(snapshot)

    def snapshot_from(self, fields: dict[str, Any]) -> Any:
        _fields(fields, self.EXTERNAL_FIELDS)
        on, brightness, mode, kelvin, hs = self._coerce(self._applied)
        on = bool(fields.get("on", on))
        if "brightness" in fields:
            brightness = int(_clamp(int(fields["brightness"]), 1, 255))
        if "color_temp_kelvin" in fields and "color_temp" in self.color_modes:
            kelvin, mode = (
                self._device_kelvin(fields["color_temp_kelvin"]),
                "color_temp",
            )
        if "hs_color" in fields and self._colour_modes():
            hs, mode = (
                self._device_hs(tuple(fields["hs_color"])),
                self._colour_modes()[0],
            )
        if fields.get("color_mode", mode) not in self.color_modes:
            raise ValueError(f"color_mode is one of {self.color_modes}")
        return (on, brightness, fields.get("color_mode", mode), kelvin, hs)

    def reported_state(self) -> tuple[str, dict[str, Any]]:
        on, brightness, mode, kelvin, hs = self._coerce(self._reported)
        attributes: dict[str, Any] = {
            "supported_color_modes": list(self.color_modes),
            "brightness": brightness if on else None,
        }
        if self._legacy:
            return ("on" if on else "off"), attributes
        attributes["color_mode"] = mode if on else None
        if "color_temp" in self.color_modes:
            attributes["min_color_temp_kelvin"] = self.min_kelvin
            attributes["max_color_temp_kelvin"] = self.max_kelvin
        shown = None
        if on and mode == "color_temp":
            shown = color_util.color_temperature_to_hs(kelvin)
        elif on and mode in ("hs", "rgb"):
            shown = hs
        attributes["color_temp_kelvin"] = (
            kelvin if on and mode == "color_temp" else None
        )
        attributes["hs_color"] = (
            (round(shown[0], 3), round(shown[1], 3)) if shown is not None else None
        )
        attributes["rgb_color"] = (
            color_util.color_hs_to_RGB(*shown) if shown is not None else None
        )
        return ("on" if on else "off"), attributes

    def requested(self) -> dict[str, Any]:
        on, brightness, mode, kelvin, hs = self._coerce(self._applied)
        out: dict[str, Any] = {"state": "on" if on else "off", "brightness": brightness}
        if not self._legacy:
            out.update(
                color_mode=mode,
                color_temp_kelvin=kelvin,
                hs_color=None if hs is None else [round(hs[0], 3), round(hs[1], 3)],
            )
        return out

    def value(self) -> Any:
        on, brightness = self._coerce(self._reported)[:2]
        return brightness if on else 0


class TemporalLightTarget(LightTarget):
    """Opt-in linear fade with independent command and report timing.

    Timing, interpolation, quantization and delayed report samples are model
    assumptions. A delayed sample retains the brightness at its sample time.
    """

    def __init__(
        self,
        entity_id: str,
        *,
        command_delay: float = 0.0,
        transition_scale: float = 1.0,
        report_quantum: int = 1,
        report_samples: list[list[float]] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(entity_id, **kwargs)
        if not math.isfinite(command_delay) or not 0 <= command_delay <= 60:
            raise ValueError("command_delay is in 0..60 seconds")
        if not math.isfinite(transition_scale) or not 0 <= transition_scale <= 10:
            raise ValueError("transition_scale is in 0..10")
        if type(report_quantum) is not int or not 1 <= report_quantum <= 255:
            raise ValueError("report_quantum is an integer in 1..255")
        samples = report_samples or []
        if len(samples) > 32 or any(
            len(pair) != 2 or not (0 <= pair[0] < 1 and 0 <= pair[1] <= 60)
            for pair in samples
        ):
            raise ValueError(
                "up to 32 report samples use [fraction in [0,1), delay in 0..60 s]"
            )
        self.command_delay = command_delay
        self.transition_scale = transition_scale
        self.report_quantum = report_quantum
        self.report_samples = tuple(tuple(pair) for pair in samples)
        self.clock: FakeClock | None = None
        self._fade: tuple[float, float, float, float] | None = None
        self.phases: list[dict[str, float | bool]] = []

    def physical_brightness(self) -> float:
        if self._fade is None or self.clock is None:
            return float(self._applied[1] if self._applied[0] else 0)
        began, duration, source, goal = self._fade
        fraction = (
            _clamp((self.clock.elapsed() - began) / duration, 0, 1) if duration else 1
        )
        return source + fraction * (goal - source)

    def apply(self, service: str, data: dict[str, Any]) -> tuple[Any, float]:
        if self.clock is None:
            raise RuntimeError(
                "add the temporal light to the registry before applying a command"
            )
        now = self.clock.elapsed()
        source = self.physical_brightness()
        interrupted = self._fade is not None and now < self._fade[0] + self._fade[1]
        snapshot, duration = super().apply(service, data)
        duration *= self.transition_scale
        goal = float(snapshot[1] if snapshot[0] else 0)
        self._fade = (now, duration, source, goal)
        self.phases.append(
            {
                "t": now,
                "duration": duration,
                "source": source,
                "goal": goal,
                "interrupted": interrupted,
            }
        )
        return snapshot, duration

    def _report(self, snapshot: Any, brightness: float) -> tuple[Any, ...]:
        quantized = int(
            _clamp(
                round(brightness / self.report_quantum) * self.report_quantum, 0, 255
            )
        )
        return (quantized > 0, quantized, *snapshot[2:])

    def sample(self) -> tuple[Any, ...]:
        """Quantize the physical state at the instant a report is generated."""
        return self._report(self._applied, self.physical_brightness())

    def set_device(self, snapshot: Any) -> None:
        self._fade = None
        super().set_device(snapshot)


class GroupLightTarget(LightTarget):
    """A Zigbee2MQTT-style light group (issue #9).

    The group does not report an average. It passes up whichever member reported
    last, so while the bulbs fade its reported brightness wanders: for each
    command the group first reports the *old* level (a member that had not moved
    yet), then a much *brighter* unrelated level (another member), and only then
    the new level. All three are reports; the device itself is only ever at the
    new level.

    ``members`` is reported as the ``entity_id`` attribute, as a group entity
    does. SIMPLIFICATION: a command to the group is not forwarded to member
    targets (a Zigbee group is one device for Home Assistant); the members only
    matter to code that reads the attribute.
    """

    def __init__(
        self,
        entity_id: str,
        *,
        brightness: int = 128,
        stale_after: float = 0.15,
        bright_after: float = 0.35,
        bright_jump: int = 60,
        echo_delay: float | None = 0.6,
        members: list[str] | None = None,
    ) -> None:
        super().__init__(entity_id, brightness=brightness, echo_delay=echo_delay)
        self._stale_after = stale_after
        self._bright_after = bright_after
        self._bright_jump = bright_jump
        self.members = list(members or [])

    def extra_reports(self, before: Any, after: Any) -> list[tuple[float, Any]]:
        on, brightness, *rest = after
        return [
            (self._stale_after, before),
            (self._bright_after, (on, min(255, brightness + self._bright_jump), *rest)),
        ]

    def reported_state(self) -> tuple[str, dict[str, Any]]:
        state, attributes = super().reported_state()
        if self.members:
            attributes["entity_id"] = list(self.members)
        return state, attributes


# -- cover ------------------------------------------------------------------


class CoverTarget(Target):
    """A cover with a position 0..100 (``current_position``; 0 is closed).

    ``set_cover_position`` takes an integer 0..100 (core: ``vol.Coerce(int)`` and
    ``vol.Range``; outside is refused) and is refused as unsupported when
    ``set_position`` is False. ``open_cover``/``close_cover`` go to 100/0,
    ``stop_cover`` stops, ``toggle`` follows ``CoverEntity._get_toggle_function``
    (stop while moving, open when closed, else close).

    ``travel_seconds`` is the time for a full 0..100 run: the final report comes
    after ``echo_delay`` plus the share of it the move takes, with one report of
    the half-way position in between, and while the reported position differs
    from the device's the state is ``opening``/``closing``.

    SIMPLIFICATION: the device is at its target at once (only the reports
    travel), so ``stop_cover`` stops at the last *reported* position.
    """

    EXTERNAL_FIELDS = frozenset({"position"})
    NOOP_SERVICES = frozenset({"turn_on", "turn_off"})  # there is no cover.turn_on

    def __init__(
        self,
        entity_id: str,
        *,
        position: int = 50,
        travel_seconds: float = 0.0,
        set_position: bool = True,
        echo_delay: float | None = 0.0,
    ) -> None:
        super().__init__(entity_id, echo_delay=echo_delay)
        if type(position) is not int or not 0 <= position <= 100 or travel_seconds < 0:
            raise ValueError("position is an integer 0..100, travel_seconds >= 0")
        self.travel_seconds = float(travel_seconds)
        self.set_position = set_position
        self._applied = self._reported = position

    def services(self) -> frozenset[tuple[str, str]]:
        names = ("set_cover_position", "open_cover", "close_cover", "stop_cover")
        # homeassistant.toggle reaches cover.toggle; turn_on/off reach nothing.
        return frozenset({("cover", name) for name in (*names, "toggle")} | _SHARED)

    def apply(self, service: str, data: dict[str, Any]) -> tuple[Any, float]:
        before = self._applied
        if service == "set_cover_position":
            if not self.set_position:  # core: ServiceNotSupported
                raise TargetRejected("service_not_supported")
            _only(data, {"position"})
            target = int(_number(data, "position"))
            if not 0 <= target <= 100:
                raise TargetRejected("position_out_of_range")
        else:
            _only(data, set())
            moving = self._applied != self._reported
            if service == "toggle":
                service = (
                    "stop_cover"
                    if moving
                    else ("open_cover" if self._reported == 0 else "close_cover")
                )
            target = {"open_cover": 100, "close_cover": 0}.get(service, self._reported)
        self._applied = target
        return target, self.travel_seconds * abs(target - before) / 100

    def extra_reports(self, before: Any, after: Any) -> list[tuple[float, Any]]:
        if not self.travel_seconds or abs(after - before) < 2:
            return []
        half = self.travel_seconds * abs(after - before) / 200
        return [((self.echo_delay or 0.0) + half, (before + after) // 2)]

    def snapshot_from(self, fields: dict[str, Any]) -> Any:
        _fields(fields, self.EXTERNAL_FIELDS)
        return int(_clamp(int(fields["position"]), 0, 100))

    def reported_state(self) -> tuple[str, dict[str, Any]]:
        position = self._reported
        if self._applied != position:
            state = "opening" if self._applied > position else "closing"
        else:
            state = "closed" if position == 0 else "open"
        features = 1 | 2 | 8 | (4 if self.set_position else 0)
        return state, {
            "current_position": position,
            "is_closed": position == 0,
            "supported_features": features,
        }

    def requested(self) -> dict[str, Any]:
        return {"position": self._applied}

    def value(self) -> Any:
        return self._reported


# -- fan --------------------------------------------------------------------


class FanTarget(Target):
    """A fan with ``speed_count`` speeds (``percentage_step`` = 100 / count).

    ``set_percentage`` takes an integer 0..100 (outside is refused) and 0 turns
    the fan off, as ``FanEntity.async_set_percentage`` does. The device runs at a
    whole speed, ``ceil(percentage_to_ranged_value)``, and reports that speed's
    percentage, so with 3 speeds 50 % comes back as 66 %. ``increase_speed`` /
    ``decrease_speed`` follow ``FanEntity._async_adjust_speed``. ``turn_on``
    without a percentage resumes the last speed. A fan that is off reports
    percentage 0.
    """

    EXTERNAL_FIELDS = frozenset({"on", "percentage"})

    def __init__(
        self,
        entity_id: str,
        *,
        on: bool = True,
        percentage: int = 50,
        speed_count: int = 100,
        echo_delay: float | None = 0.0,
    ) -> None:
        super().__init__(entity_id, echo_delay=echo_delay)
        if type(speed_count) is not int or not 1 <= speed_count <= 100:
            raise ValueError("speed_count is an integer 1..100")
        self.speed_count = speed_count
        level = self._device(percentage) or self._device(1)
        self._applied = self._reported = (on, level)

    def _device(self, percentage: float) -> int:
        if percentage <= 0:
            return 0
        speed = math.ceil(percentage_to_ranged_value((1, self.speed_count), percentage))
        return ranged_value_to_percentage((1, self.speed_count), speed)

    def services(self) -> frozenset[tuple[str, str]]:
        names = (*_SWITCH, "set_percentage", "increase_speed", "decrease_speed")
        return frozenset({("fan", name) for name in names} | _SHARED)

    def _set(self, percentage: int) -> tuple[Any, float]:
        on, level = self._applied
        self._applied = (
            (False, level) if percentage == 0 else (True, self._device(percentage))
        )
        return self._applied, 0.0

    def apply(self, service: str, data: dict[str, Any]) -> tuple[Any, float]:
        on, level = self._applied
        if service in ("set_percentage", "turn_on") and "percentage" in data:
            _only(data, {"percentage"})
            percentage = int(_number(data, "percentage"))
            if not 0 <= percentage <= 100:
                raise TargetRejected("percentage_out_of_range")
            return self._set(percentage)
        if service == "set_percentage":
            raise TargetRejected("percentage_missing")
        if service in ("increase_speed", "decrease_speed"):
            _only(data, {"percentage_step"})
            sign = 1 if service == "increase_speed" else -1
            current = level if on else 0
            if "percentage_step" in data:
                step = int(_number(data, "percentage_step"))
                if not 0 <= step <= 100:
                    raise TargetRejected("percentage_step_out_of_range")
                new = current + sign * step
            else:
                speed = math.ceil(
                    percentage_to_ranged_value((1, self.speed_count), current)
                )
                new = ranged_value_to_percentage((1, self.speed_count), speed + sign)
            return self._set(int(_clamp(new, 0, 100)))
        _only(data, set())
        if service == "turn_off" or (service == "toggle" and on):
            self._applied = (False, level)
        else:
            self._applied = (True, level)
        return self._applied, 0.0

    def snapshot_from(self, fields: dict[str, Any]) -> Any:
        _fields(fields, self.EXTERNAL_FIELDS)
        on, level = self._applied
        if "percentage" in fields:
            level = self._device(int(_clamp(fields["percentage"], 1, 100)))
        return (bool(fields.get("on", on)), level)

    def reported_state(self) -> tuple[str, dict[str, Any]]:
        on, level = self._reported
        return ("on" if on else "off"), {
            "percentage": level if on else 0,
            "percentage_step": 100 / self.speed_count,
            "preset_mode": None,
        }

    def requested(self) -> dict[str, Any]:
        on, level = self._applied
        return {"state": "on" if on else "off", "percentage": level}

    def value(self) -> Any:
        on, level = self._reported
        return level if on else 0


# -- number, climate, media player ---------------------------------------------


class NumberTarget(Target):
    """``number`` / ``input_number`` with a range; out-of-range is refused.

    Both core platforms refuse a value outside min..max and neither checks the
    step. ``input_number.increment``/``decrement`` move one step, clamped. With
    ``rounds_to_step`` the device stores the value on its step grid (some
    devices do; core does not).
    """

    EXTERNAL_FIELDS = frozenset({"value"})
    NOOP_SERVICES = frozenset(_SWITCH)  # number/input_number have no turn_on/off

    def __init__(
        self,
        entity_id: str,
        *,
        minimum: float,
        maximum: float,
        step: float,
        value: float,
        echo_delay: float | None = 0.0,
        rounds_to_step: bool = False,
    ) -> None:
        super().__init__(entity_id, echo_delay=echo_delay)
        if not minimum < maximum or step <= 0:
            raise ValueError("minimum < maximum and step > 0")
        self.minimum, self.maximum, self.step = minimum, maximum, step
        self.rounds_to_step = rounds_to_step
        self._applied = float(value)
        self._reported = float(value)

    def services(self) -> frozenset[tuple[str, str]]:
        domain = self.entity_id.partition(".")[0]
        own = ("set_value", "increment", "decrement")
        names = own if domain == "input_number" else ("set_value",)
        return frozenset({(domain, name) for name in names} | _SHARED)

    def _device(self, value: float) -> float:
        if not self.rounds_to_step:
            return value
        steps = round((value - self.minimum) / self.step)
        return round(self.minimum + steps * self.step, 10)

    def apply(self, service: str, data: dict[str, Any]) -> tuple[Any, float]:
        if service in ("increment", "decrement"):
            _only(data, set())
            sign = 1 if service == "increment" else -1
            value = _clamp(
                self._reported + sign * self.step, self.minimum, self.maximum
            )
        else:
            _only(data, {"value"})
            value = _number(data, "value")
            if not self.minimum <= value <= self.maximum:
                raise TargetRejected("value_out_of_range")
        self._applied = self._device(value)
        return self._applied, 0.0

    def set_device(self, snapshot: Any) -> None:
        self._applied = self._reported = float(snapshot)

    def snapshot_from(self, fields: dict[str, Any]) -> Any:
        _fields(fields, self.EXTERNAL_FIELDS)
        return float(_clamp(float(fields["value"]), self.minimum, self.maximum))

    def reported_state(self) -> tuple[str, dict[str, Any]]:
        return str(self._reported), {
            "min": self.minimum,
            "max": self.maximum,
            "step": self.step,
            "mode": "slider",
        }

    def requested(self) -> dict[str, Any]:
        return {"value": self._applied}

    def value(self) -> Any:
        return self._reported


class ClimateTarget(Target):
    """A thermostat: ``set_temperature`` inside ``min_temp``..``max_temp``.

    Core refuses a temperature outside the range (``temp_out_of_range``) and does
    not round to ``target_temp_step``; with ``rounds_to_step`` the device does.
    ``hvac_mode`` (``off``/``heat``) is changed by ``set_hvac_mode``, by
    ``set_temperature`` with an ``hvac_mode`` and by ``homeassistant.turn_on`` /
    ``turn_off`` / ``toggle``; it is reported at once, not echoed.
    """

    EXTERNAL_FIELDS = frozenset({"temperature"})
    HVAC_MODES = ("off", "heat")

    def __init__(
        self,
        entity_id: str,
        *,
        min_temp: float,
        max_temp: float,
        temperature: float,
        target_temp_step: float | None = 0.5,
        echo_delay: float | None = 0.0,
        hvac_mode: str = "heat",
        rounds_to_step: bool = False,
    ) -> None:
        super().__init__(entity_id, echo_delay=echo_delay)
        if not min_temp < max_temp or hvac_mode not in self.HVAC_MODES:
            raise ValueError("min_temp < max_temp, hvac_mode off/heat")
        self.min_temp, self.max_temp = min_temp, max_temp
        self.target_temp_step = target_temp_step
        self.hvac_mode = hvac_mode
        self.rounds_to_step = rounds_to_step
        self._applied = float(temperature)
        self._reported = float(temperature)

    def services(self) -> frozenset[tuple[str, str]]:
        own = {("climate", "set_temperature"), ("climate", "set_hvac_mode")}
        return frozenset(own | _SHARED)

    def _mode(self, data: dict[str, Any]) -> None:
        if data.get("hvac_mode") not in self.HVAC_MODES:
            raise TargetRejected("hvac_mode_not_supported")
        self.hvac_mode = data["hvac_mode"]

    def apply(self, service: str, data: dict[str, Any]) -> tuple[Any, float]:
        if service in _SWITCH:
            _only(data, set())
            on = service == "turn_on" or (
                service == "toggle" and self.hvac_mode == "off"
            )
            self.hvac_mode = "heat" if on else "off"
            return self._applied, 0.0
        if service == "set_hvac_mode":
            _only(data, {"hvac_mode"})
            self._mode(data)
            return self._applied, 0.0
        _only(data, {"temperature", "hvac_mode"})
        value = _number(data, "temperature")
        if not self.min_temp <= value <= self.max_temp:
            raise TargetRejected("temperature_out_of_range")
        if "hvac_mode" in data:
            self._mode(data)
        if self.rounds_to_step and self.target_temp_step:
            value = round(
                round(value / self.target_temp_step) * self.target_temp_step, 4
            )
        self._applied = value
        return value, 0.0

    def set_device(self, snapshot: Any) -> None:
        self._applied = self._reported = float(snapshot)

    def snapshot_from(self, fields: dict[str, Any]) -> Any:
        _fields(fields, self.EXTERNAL_FIELDS)
        return float(_clamp(float(fields["temperature"]), self.min_temp, self.max_temp))

    def reported_state(self) -> tuple[str, dict[str, Any]]:
        attributes: dict[str, Any] = {
            "temperature": self._reported,
            "current_temperature": self._reported,
            "min_temp": self.min_temp,
            "max_temp": self.max_temp,
            "hvac_modes": list(self.HVAC_MODES),
        }
        if self.target_temp_step is not None:
            attributes["target_temp_step"] = self.target_temp_step
        return self.hvac_mode, attributes

    def requested(self) -> dict[str, Any]:
        return {"temperature": self._applied}

    def value(self) -> Any:
        return self._reported


class MediaPlayerTarget(Target):
    """A media player: ``volume_level`` 0.0-1.0, mute, play/pause and power.

    ``volume_set`` outside 0..1 is refused (core: ``cv.small_float``).
    ``volume_up``/``volume_down`` move by ``volume_step`` (core's default 0.1)
    from the *reported* level and clamp, as ``MediaPlayerEntity`` does. With
    ``volume_steps`` the device has that many discrete levels and reports the
    nearest one (a speaker with 0..100 or 0..30 levels).

    Mute, play/pause and power change the device and are reported at once; only a
    volume command is reported after ``echo_delay``.
    """

    EXTERNAL_FIELDS = frozenset({"volume_level"})

    def __init__(
        self,
        entity_id: str,
        *,
        volume: float,
        echo_delay: float | None = 0.0,
        volume_step: float = 0.1,
        volume_steps: int | None = None,
    ) -> None:
        super().__init__(entity_id, echo_delay=echo_delay)
        if volume_steps is not None and (
            type(volume_steps) is not int or volume_steps < 1
        ):
            raise ValueError("volume_steps is None or a positive integer")
        self.volume_step = volume_step
        self.volume_steps = volume_steps
        self._applied = float(volume)
        self._reported = float(volume)
        self.muted = False
        self.playing = True
        self.power = True

    def services(self) -> frozenset[tuple[str, str]]:
        names = (
            "volume_set",
            "volume_up",
            "volume_down",
            "volume_mute",
            "media_play_pause",
        )
        return frozenset({("media_player", name) for name in names} | _SHARED)

    def _device(self, value: float) -> float:
        if self.volume_steps is None:
            return value
        return round(value * self.volume_steps) / self.volume_steps

    def apply(self, service: str, data: dict[str, Any]) -> tuple[Any, float]:
        if service == "volume_mute":
            _only(data, {"is_volume_muted"})
            self.muted = bool(data["is_volume_muted"])
            return self._applied, 0.0
        if service == "media_play_pause":
            _only(data, set())
            self.playing = not self.playing
            return self._applied, 0.0
        if service in _SWITCH:
            _only(data, set())
            self.power = not self.power if service == "toggle" else service == "turn_on"
            return self._applied, 0.0
        if service in ("volume_up", "volume_down"):
            _only(data, set())
            sign = 1 if service == "volume_up" else -1
            value = _clamp(self._reported + sign * self.volume_step, 0.0, 1.0)
        else:
            _only(data, {"volume_level"})
            value = _number(data, "volume_level")
            if not 0.0 <= value <= 1.0:
                raise TargetRejected("volume_out_of_range")
        self._applied = self._device(value)
        return self._applied, 0.0

    def set_device(self, snapshot: Any) -> None:
        self._applied = self._reported = float(snapshot)

    def snapshot_from(self, fields: dict[str, Any]) -> Any:
        _fields(fields, self.EXTERNAL_FIELDS)
        return self._device(float(_clamp(float(fields["volume_level"]), 0.0, 1.0)))

    def reported_state(self) -> tuple[str, dict[str, Any]]:
        state = "off" if not self.power else ("playing" if self.playing else "paused")
        return state, {
            "volume_level": self._reported,
            "is_volume_muted": self.muted,
        }

    def requested(self) -> dict[str, Any]:
        return {"volume_level": self._applied}

    def value(self) -> Any:
        return self._reported


class TargetRegistry:
    """``hass.states`` for the lab: the only entities that exist are ours."""

    def __init__(
        self, clock: FakeClock, scheduler: FakeScheduler, safety: SafetyLog
    ) -> None:
        self._clock = clock
        self._scheduler = scheduler
        self._safety = safety
        self._targets: dict[str, Target] = {}
        # Bumped by every outside change; an echo remembers the one it was made in.
        self._generation: dict[str, int] = {}
        self._drop_below: dict[str, int] = {}
        self._listeners: list[tuple[frozenset[str], Callable[[Any], None]]] = []
        self.history: list[dict[str, Any]] = []

    def __getattr__(self, name: str) -> Any:
        self._safety.record("states_attribute_blocked", name=name)
        raise LabSafetyViolation(f"the lab states have no {name!r}")

    # -- what the binding sees ------------------------------------------

    def get(self, entity_id: str) -> State | None:
        target = self._targets.get(entity_id)
        if target is None:
            return None
        if not target.available:
            return self._state(entity_id, "unavailable", {})
        state, attributes = target.reported_state()
        return self._state(entity_id, state, attributes)

    def track(
        self, entity_ids: list[str], action: Callable[[Any], None]
    ) -> Callable[[], None]:
        entry = (frozenset(entity_ids), action)
        self._listeners.append(entry)

        def unsubscribe() -> None:
            if entry in self._listeners:
                self._listeners.remove(entry)

        return unsubscribe

    @property
    def listeners(self) -> int:
        return len(self._listeners)

    # -- what the spy and the scenarios use ------------------------------

    def add(self, target: Target) -> Target:
        if isinstance(target, TemporalLightTarget):
            target.clock = self._clock
        self._targets[target.entity_id] = target
        self._generation[target.entity_id] = 0
        self._drop_below[target.entity_id] = 0
        return target

    def owns(self, entity_id: str) -> bool:
        return entity_id in self._targets

    def target(self, entity_id: str) -> Target:
        return self._targets[entity_id]

    def apply(self, entity_id: str, service: str, data: dict[str, Any]) -> None:
        target = self._targets[entity_id]
        if isinstance(target, TemporalLightTarget) and target.command_delay:
            self._scheduler.call_later(
                target.command_delay,
                lambda _now: self._apply(target, service, data),
                label=f"command:{entity_id}",
            )
        else:
            self._apply(target, service, data)

    def _apply(self, target: Target, service: str, data: dict[str, Any]) -> None:
        entity_id = target.entity_id
        if not target.available:
            # Core's entity service call skips an unavailable entity silently.
            self.history.append(
                {
                    "t": self._clock.elapsed(),
                    "entity_id": entity_id,
                    "event": "skipped_unavailable",
                    "service": service,
                }
            )
            return
        if service in target.NOOP_SERVICES:
            self.history.append(
                {
                    "t": self._clock.elapsed(),
                    "entity_id": entity_id,
                    "event": "unsupported",
                    "service": service,
                }
            )
            return
        before = target.device_snapshot()
        snapshot, extra = target.apply(service, data)
        if isinstance(target, TemporalLightTarget):
            self._generation[entity_id] += 1
        self.history.append(
            {
                "t": self._clock.elapsed(),
                "entity_id": entity_id,
                "event": "requested",
                **target.requested(),
            }
        )
        if target.echo_delay is None:
            return

        if isinstance(target, TemporalLightTarget):
            self._schedule_light_sample(target, extra, target.echo_delay)
            if extra:
                for fraction, delay in target.report_samples:
                    self._schedule_light_sample(target, fraction * extra, delay)
        else:
            self._schedule_report(target, snapshot, target.echo_delay + extra)
            for delay, extra_snapshot in target.extra_reports(before, snapshot):
                self._schedule_report(target, extra_snapshot, delay)

    def _schedule_light_sample(
        self, target: TemporalLightTarget, after: float, report_delay: float
    ) -> None:
        entity_id = target.entity_id
        made_in = self._generation[entity_id]

        def sample(_now: float) -> None:
            if made_in == self._generation[entity_id]:
                self._schedule_report(target, target.sample(), report_delay)

        self._scheduler.call_later(after, sample, label=f"sample:{entity_id}")

    def _schedule_report(self, target: Target, snapshot: Any, delay: float) -> None:
        entity_id = target.entity_id
        made_in = self._generation[entity_id]

        def report(_now: float) -> None:
            if made_in < self._drop_below[entity_id]:
                self.history.append(
                    {
                        "t": self._clock.elapsed(),
                        "entity_id": entity_id,
                        "event": "stale_echo_dropped",
                    }
                )
                return
            self._publish(target, snapshot, stale=made_in < self._generation[entity_id])

        self._scheduler.call_later(delay, report, label=f"echo:{entity_id}")

    def external_change(
        self, entity_id: str, snapshot: Any, *, stale_echoes: str = "drop"
    ) -> None:
        """Somebody else changed the entity.

        The device really is in the new state (``_applied``) and reports it at
        once (``_reported``). Echoes of earlier commands still in flight are
        dropped (``"drop"``, the default: the device's newest state supersedes
        older reports) or delivered after all (``"deliver"``: a reordered stale
        report, which then leaves the reported value and the device apart).
        """
        if stale_echoes not in ("drop", "deliver"):
            raise ValueError(stale_echoes)
        target = self._targets[entity_id]
        self._generation[entity_id] += 1
        if stale_echoes == "drop":
            self._drop_below[entity_id] = self._generation[entity_id]
        before = self.get(entity_id)
        target.set_device(snapshot)
        self.history.append(
            {
                "t": self._clock.elapsed(),
                "entity_id": entity_id,
                "event": "external",
                "value": target.value(),
                **target.requested(),
            }
        )
        self._notify(entity_id, before)

    def set_available(self, entity_id: str, available: bool) -> None:
        """The entity drops out (``unavailable``) or comes back with what it
        last reported; the device state itself does not change."""
        target = self._targets[entity_id]
        if target.available == available:
            return
        before = self.get(entity_id)
        target.available = available
        self.history.append(
            {
                "t": self._clock.elapsed(),
                "entity_id": entity_id,
                "event": "available" if available else "unavailable",
            }
        )
        self._notify(entity_id, before)

    # -- internals ------------------------------------------------------

    def _publish(self, target: Target, snapshot: Any, *, stale: bool = False) -> None:
        before = self.get(target.entity_id)
        target.publish(snapshot)
        row: dict[str, Any] = {
            "t": self._clock.elapsed(),
            "entity_id": target.entity_id,
            "event": "reported",
            "value": target.value(),
        }
        if stale:
            row["stale"] = True
        self.history.append(row)
        self._notify(target.entity_id, before)

    def _notify(self, entity_id: str, before: State | None) -> None:
        after = self.get(entity_id)
        # core writes no state change while the entity stays unavailable
        if all(s is not None and s.state == "unavailable" for s in (before, after)):
            return
        event = SimpleNamespace(
            data={"entity_id": entity_id, "old_state": before, "new_state": after}
        )
        for ids, action in list(self._listeners):
            if entity_id in ids:
                action(event)

    @staticmethod
    def _state(entity_id: str, state: str, attributes: dict[str, Any]) -> State:
        return State(
            entity_id, state, attributes, last_changed=_STAMP, last_updated=_STAMP
        )
