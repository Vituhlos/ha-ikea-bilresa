"""Drive a real binding through a captured rotation, offline.

A capture from `ikea_bilresa/trace` carries the raw Matter gesture boundaries,
the target's own state reports and the decoded rotations, each with a relative
timestamp. That is everything needed to put a real `LightBinding` through the
same sequence without Home Assistant, without Matter and without the wheel.

Two things this buys, both of which today's session did without:

* a defect seen on the physical wheel is reproduced here in milliseconds, and
  the same capture keeps reproducing it, so it becomes a regression test;
* two candidate fixes are compared on *identical* input, instead of on two
  different turns of a wheel that can never be repeated exactly.

Replay supports the ``brightness`` and ``volume`` modes only; a capture in any
other mode is refused with ``NotImplementedError``.

The simulated target deliberately models the real one: it applies whatever
absolute value it is sent, and it only *reports* that value back when the
capture says a report arrived. That separation is the whole point — the defect
under investigation lives in the gap between the two.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

from custom_components.ikea_bilresa.binding import LightBinding
from custom_components.ikea_bilresa.const import (
    CONF_ACCELERATION,
    CONF_CHANNEL,
    CONF_FIRST_NOTCH_TRANSITION,
    CONF_MAX_VOLUME,
    CONF_MODE,
    CONF_NODE_ID,
    CONF_SATURATION,
    CONF_STEP,
    CONF_TARGET,
    CONF_TRANSITION,
    DIRECTION_UP,
)

_VALUE_KEYS = ("brightness", "color_temp_kelvin", "volume_level", "position")


def perceptual(units: float, *, full_scale: float = 255) -> float:
    """Convert a brightness to CIE L*, a roughly perceptually uniform scale.

    Raw units lie about how a step looks. A 7.65-unit notch is 1.2 L* at the
    top of the range and 2.1 L* near the bottom, so a metric in raw units
    scores a visibly uneven ramp as perfectly even.

    This assumes the entity's brightness is proportional to luminance. Many LED
    drivers apply their own curve, so treat the result as a consistent yardstick
    for comparing two runs, not as a photometric measurement.
    """
    y = max(0.0, min(1.0, units / full_scale))
    return 116 * y ** (1 / 3) - 16 if y > 0.008856 else 903.3 * y


@dataclass
class Smoothness:
    """How evenly a run's dispatched values were spaced, perceptually.

    `ratio` is the owner's actual complaint made numeric: rc.5 emits one eager
    notch per gesture and the rest of the batch arrives together, so a run
    alternates between a tiny step and a large one. `cv` is the same property
    across the whole run; 0 would be perfectly even motion.
    """

    steps: list[float] = field(default_factory=list)
    smallest: float = 0.0
    largest: float = 0.0
    ratio: float = 0.0
    cv: float = 0.0

    @property
    def total(self) -> float:
        """Perceptual distance travelled, for comparing runs of equal length."""
        return sum(self.steps)


@dataclass
class ReplayResult:
    """What a replayed capture produced, ready to assert on or to score."""

    sent: list[float] = field(default_factory=list)
    # Every service call as (domain, service, payload), for exact comparison.
    calls: list[tuple[str, str, dict[str, Any]]] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)
    final_value: float | None = None
    initial_value: float = 255

    def smoothness(self, *, full_scale: float = 255) -> Smoothness:
        """Score how evenly this run moved, in perceptual steps.

        Use it as a gate: a change to smoothing or step size is only an
        improvement if it lowers `cv`. Measured on 2026-08-02, transition 0,
        0.2 and 0.5 scored 1.38, 1.66 and 1.09 on the same wheel and target —
        the same order of magnitude, which is why that A/B decided nothing.
        """
        if not self.sent:
            return Smoothness()
        steps: list[float] = []
        previous = self.initial_value
        for value in self.sent:
            steps.append(
                abs(
                    perceptual(previous, full_scale=full_scale)
                    - perceptual(value, full_scale=full_scale)
                )
            )
            previous = value
        smallest, largest = min(steps), max(steps)
        mean = sum(steps) / len(steps)
        deviation = (sum((step - mean) ** 2 for step in steps) / len(steps)) ** 0.5
        return Smoothness(
            steps=steps,
            smallest=smallest,
            largest=largest,
            ratio=largest / smallest if smallest else float("inf"),
            cv=deviation / mean if mean else 0.0,
        )

    @property
    def rotations(self) -> list[dict[str, Any]]:
        return [row for row in self.rows if row["kind"] == "rotate"]

    @property
    def forgets(self) -> list[dict[str, Any]]:
        return [row for row in self.rows if row["kind"] == "forget"]

    @property
    def notches(self) -> int:
        """Total notches the capture asked the binding to apply."""
        return sum(row["notches"] for row in self.rotations)


class _Clock:
    """Monotonic time driven by the capture's own relative timestamps."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class _Target:
    """A target that obeys absolute commands and reports back only on cue."""

    def __init__(
        self, value: float, state: str = "on", mode: str = "brightness"
    ) -> None:
        self.applied = value
        self.reported = value
        self.state = state
        self.value_attribute = "volume_level" if mode == "volume" else "brightness"

    def snapshot(self) -> SimpleNamespace:
        return SimpleNamespace(
            state=self.state, attributes={self.value_attribute: self.reported}
        )


# The modes whose target the simulation can model (see _Target).
REPLAY_MODES = ("brightness", "volume")


def _binding_data(
    config: dict[str, Any], node_id: int, channel: int, rows: list[dict[str, Any]]
) -> dict[str, Any]:
    if len(config.get("targets") or ()) > 1 or any("member" in row for row in rows):
        # The simulated target is one light; feeding it every member's reports
        # would replay a trajectory no real set of lights followed.
        raise NotImplementedError(
            "replay cannot reproduce a capture of a multi-light binding yet"
        )
    mode = config.get("mode", "brightness")
    if mode not in REPLAY_MODES:
        # The simulated target is a light brightness or a player volume; any
        # other mode would be driven against a state it never reports.
        raise NotImplementedError(
            f"replay cannot reproduce a capture in mode {mode!r}; "
            f"supported modes: {', '.join(REPLAY_MODES)}"
        )
    return {
        CONF_NODE_ID: node_id,
        CONF_CHANNEL: channel,
        CONF_TARGET: config.get("target") or "light.replay",
        CONF_MODE: mode,
        CONF_MAX_VOLUME: config.get("max_volume", 100),
        CONF_STEP: config.get("step", 3),
        CONF_ACCELERATION: config.get("acceleration", 0),
        CONF_TRANSITION: config.get("transition", 0.0),
        CONF_FIRST_NOTCH_TRANSITION: config.get("first_notch_transition", 0.0),
        CONF_SATURATION: config.get("saturation"),
    }


def simulate_target(
    capture: dict[str, Any],
    *,
    profile: str = "instant",
    delay: float = 0.25,
    travel: float = 0.0,
    quantum: float = 0.0,
    initial_value: float = 255,
    floor: float = 3.0,
) -> dict[str, Any]:
    """Add the state reports a given class of target would have produced.

    A capture recorded against one device only proves the behaviour on that
    device. These profiles let the same gesture be replayed against the kinds
    of target the integration actually claims to support:

    * ``instant`` — reports the commanded value after ``delay`` (WLED, a fast
      Wi-Fi dimmer);
    * ``fade`` — travels at ``travel`` units per second and reports where it
      has got to, so it emits values that were never commanded (Shelly with a
      fade, and any Zigbee bulb with a default transition);
    * ``slow`` — the same, at cover-motor speed, where a single move outlasts
      the whole gesture.

    ``quantum`` rounds reports the way a device storing whole percent does, and
    ``floor`` is the minimum the binding itself clamps to — a simulated target
    that ignores it would report "off" for a light the binding is holding lit,
    which is a fault in the simulation rather than in the code under test.
    """
    rows = [row for row in capture["rows"] if row["kind"] != "state"]
    commands: list[tuple[float, float]] = []
    value = initial_value
    for row in sorted(rows, key=lambda item: item["t"]):
        if row["kind"] != "rotate":
            continue
        step = row["notches"] * 7.65
        value = max(
            floor,
            min(255.0, value + (step if row["direction"] == DIRECTION_UP else -step)),
        )
        commands.append((row["t"], value))

    reports: list[dict[str, Any]] = []
    position = initial_value
    previous_time = commands[0][0] if commands else 0.0
    for issued_at, commanded in commands:
        at = round(issued_at + delay, 4)
        if profile == "instant":
            position = commanded
        else:
            # How far the target could travel since the last report, capped by
            # the command it is heading for.
            reach = travel * max(0.0, at - previous_time)
            if commanded > position:
                position = min(commanded, position + reach)
            else:
                position = max(commanded, position - reach)
        previous_time = at
        reported = position
        if quantum:
            reported = round(reported / quantum) * quantum
        reports.append(
            {
                "kind": "state",
                "binding": next(r["binding"] for r in rows if r.get("binding")),
                "t": at,
                "state": "on" if reported > 0 else "off",
                "value": round(reported),
            }
        )

    merged = sorted(
        rows + reports, key=lambda item: (item["t"], item["kind"] != "state")
    )
    for index, row in enumerate(merged):
        row["seq"] = index + 1
    return {**capture, "rows": merged, "expect": None}


def _initial_value(
    config: dict[str, Any],
    rows: list[dict[str, Any]],
    key: str,
    explicit: float | None,
) -> float:
    if config.get("mode", "brightness") != "volume":
        return 255 if explicit is None else explicit
    if explicit is None:
        # Only a report from before the first replayed action is a baseline.
        explicit = None
        for row in rows:
            if row.get("kind") != "state":
                break
            if row.get("binding") in (None, key) and row.get("value") is not None:
                explicit = row["value"]
                break
    if explicit is None or not 0 <= explicit <= 1:
        raise ValueError(
            "a volume replay needs a volume level in 0..1: pass initial_value"
            " or capture a state report before the first action"
        )
    return explicit


def replay(
    capture: dict[str, Any],
    monkeypatch,
    *,
    binding_key: str | None = None,
    initial_value: float | None = None,
    trace_enabled: bool = True,
) -> ReplayResult:
    """Replay one binding's rows from a capture and report what it sent.

    ``initial_value`` is the target's value before the first row. Left out, a
    brightness replay starts at 255 and a volume replay at the first volume the
    capture reported before its first action; a volume capture without one needs
    an explicit 0..1 level (255 is a brightness, never a volume).

    ``trace_enabled=False`` runs the same input with the trace switched off, so
    a test can show that recording changes nothing the binding sends. The
    result then carries no rows.
    """
    rows = capture["rows"]
    key = binding_key or next(
        (row["binding"] for row in rows if row.get("binding")), None
    )
    if key is None:
        raise ValueError("capture contains no binding rows")
    config = capture.get("bindings", {}).get(key, {})
    node_id, _kind, address = key.split(":")
    initial_value = _initial_value(config, rows, key, initial_value)

    clock = _Clock()
    monkeypatch.setattr("custom_components.ikea_bilresa.binding.time.monotonic", clock)
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_track_time_interval",
        lambda *_a: Mock(),
    )

    # The binding defers coalesced commands with async_call_later, so a replay
    # that ignored it would drop exactly the sends the real runtime makes.
    timers: list[list[Any]] = []

    def _later(_hass, delay, callback_fn):
        entry = [clock.now + delay, callback_fn, False]
        timers.append(entry)

        def cancel() -> None:
            entry[2] = True

        return cancel

    def _run_due_timers() -> None:
        for entry in list(timers):
            due, callback_fn, cancelled = entry
            if not cancelled and due <= clock.now:
                entry[2] = True
                callback_fn(clock.now)

    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_call_later", _later
    )
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_track_state_change_event",
        lambda *_a: Mock(),
    )
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.binding.async_dispatcher_send", Mock()
    )

    target = _Target(initial_value, mode=config.get("mode", "brightness"))
    result = ReplayResult(initial_value=initial_value)

    def _service_call(domain, service, payload, **_kw):
        if service == "turn_off":
            target.applied = 0
            target.state = "off"
        else:
            for name in _VALUE_KEYS:
                if name in payload:
                    target.applied = payload[name]
                    target.state = "on"
                    break
        result.sent.append(target.applied)
        result.calls.append((domain, service, dict(payload)))
        return object()

    def _close(coro):
        coro.close()
        return Mock()

    hass = SimpleNamespace(
        states=SimpleNamespace(get=lambda _entity: target.snapshot()),
        services=SimpleNamespace(async_call=Mock(side_effect=_service_call)),
        async_create_task=Mock(side_effect=_close),
    )

    from custom_components.ikea_bilresa.trace import RotationTrace

    trace = RotationTrace(clock=clock)
    trace.set_enabled(trace_enabled)
    binding = LightBinding(
        hass, _binding_data(config, int(node_id), int(address), rows), trace=trace
    )

    for row in rows:
        if row.get("binding") not in (None, key):
            continue
        clock.now = row["t"]
        _run_due_timers()
        kind = row["kind"]
        if kind == "raw":
            binding._handle_raw_input(row["role"], row["event_type"], row["endpoint"])
        elif kind == "state":
            # The captured report, not the value the target actually holds:
            # reproducing the lag is the point of the exercise.
            if row.get("value") is not None:
                target.reported = row["value"]
            if row.get("state"):
                target.state = row["state"]
            binding._handle_target_state_change(
                SimpleNamespace(data={"new_state": target.snapshot()})
            )
        elif kind == "rotate":
            binding._rotate_by(row["notches"], row["direction"] == DIRECTION_UP)

    # A gesture's last value is usually still queued when the rows run out;
    # the real runtime would fire it a fraction of a second later.
    clock.now += 1.0
    _run_due_timers()

    result.rows = trace.dump()
    result.final_value = target.applied
    return result
