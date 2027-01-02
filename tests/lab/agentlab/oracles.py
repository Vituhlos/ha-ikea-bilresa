"""Effect oracles: where the controlled entities end up, not only what was counted.

Every oracle here judges the *effect* of a run on its targets: the values the
integration asked for and the state each lab target is in at the end. None of
them repeats the binding's arithmetic. They use bounds (range containment),
signs (monotonicity), facts a target states itself (a service it does not have),
counts from the input side (completed presses, firmware notches) and, for the
linear no-acceleration case only, a one-line linear reference with a stated
tolerance.

A property that does not hold universally is judged only under preconditions read
from the recording (binding config, target options, outside changes). When they
are not met the oracle says so: ``{"held": True, "applicable": False, "detail":
{"reason": ...}}``. ``not_applicable`` is never a pass in disguise: the report
(``judged``) and the fuzz summary count it, so a quiet campaign says how much it
actually judged. The reasons are the owner's list (``references/oracles.md``):
acceleration, perceptual curves, clamping, step grids and rounding, transitions
and delayed echoes, outside changes, presses that change the starting point.

Everything is read from the lab side: the recording's bindings and targets, the
timeline (decoded actions, service calls, target history, firmware requests) and
the lab targets' final state. Nothing reads the engine or the bindings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import TYPE_CHECKING, Any

from custom_components.ikea_bilresa.const import (
    CONF_DOUBLE_ACTION,
    CONF_DOUBLE_TARGET,
    CONF_HOLD_TARGET,
    CONF_HOLD_TARGET_ACTION,
    CONF_TRIPLE_ACTION,
    CONF_TRIPLE_TARGET,
    DEFAULT_ACCELERATION,
    DEFAULT_BUTTON_RESPONSE,
    DEFAULT_CLICK_ACTION,
    DEFAULT_HOLD_ACTION,
    DEFAULT_MAX_BRIGHTNESS,
    DEFAULT_MIN_BRIGHTNESS,
    DEFAULT_MODE,
    DEFAULT_STEP,
    DEFAULT_STEP_CURVE,
    DEFAULT_TARGET_ACTION,
    DEFAULT_TRANSITION,
    MODE_BRIGHTNESS,
    MODE_COLOR,
    MODE_COLOR_TEMP,
    MODE_COVER,
    MODE_FAN,
    MODE_NUMBER,
    MODE_TEMPERATURE,
    MODE_VOLUME,
    binding_targets,
)

from .invariants import (
    EXTENDED_INVARIANTS,
    INVARIANTS,
    Invariant,
    notches_first_told,
)

if TYPE_CHECKING:
    from .session import LabSession

EPS = 1e-6
# The integration's documented minimum spacing of value calls per binding
# (binding._MIN_COMMAND_INTERVAL; its docstring: "further ones inside the interval
# replace a pending send"). Written out, not imported, so a patched constant
# cannot patch the oracle too.
MIN_COMMAND_INTERVAL = 0.18
# A value call may follow a release by one pending, coalesced send.
RELEASE_GRACE = 0.25
# Kinds whose on/off state a switch verb changes, and how to read it.
POWER = {
    "light": lambda t: t.requested()["state"] == "on",
    "temporal_light": lambda t: t.requested()["state"] == "on",
    "group_light": lambda t: t.requested()["state"] == "on",
    "fan": lambda t: t.requested()["state"] == "on",
    "media_player": lambda t: t.power,
    "climate": lambda t: t.hvac_mode != "off",
}
SWITCH_VERBS = {"toggle", "on", "off"}
# gesture -> (its target field, its action field) in a stored binding
GESTURE_FIELDS = {
    "double": (CONF_DOUBLE_TARGET, CONF_DOUBLE_ACTION),
    "triple": (CONF_TRIPLE_TARGET, CONF_TRIPLE_ACTION),
    "hold": (CONF_HOLD_TARGET, CONF_HOLD_TARGET_ACTION),
}
# Rotation modes whose calls never switch a target on or off.
POWER_NEUTRAL = {MODE_VOLUME, MODE_TEMPERATURE}


# -- what a run did, read from the lab side ------------------------------------


@dataclass
class Binding:
    raw: dict[str, Any]
    node: int
    channel: int | None
    endpoint: int | None
    targets: list[str]  # what a rotation (or a button's ramp) moves
    mode: str | None  # None: the binding moves nothing by rotation or ramp
    step: float
    curve: str
    acceleration: float
    min_pct: float
    max_pct: float
    transition: float
    click: str
    response: str
    hold: str

    @property
    def wheel(self) -> bool:
        return self.channel is not None

    def press_targets(self) -> dict[str, set[str]]:
        """Entity -> the gestures of this binding that press it."""
        out: dict[str, set[str]] = {}
        click = self.raw.get("click_target")
        # Without its own short-press target a binding presses what it moves (a
        # wheel's rotation target, a ramping button's hold target) or, for an
        # older button binding, its ``target``.
        default = self.targets or binding_targets(self.raw.get("target"))
        for entity in [click] if click else default:
            out.setdefault(entity, set()).add("click")
        for gesture, (target_field, _action_field) in GESTURE_FIELDS.items():
            entity = self.raw.get(target_field)
            if entity and (gesture != "hold" or self.hold == "toggle"):
                out.setdefault(entity, set()).add(gesture)
        return out

    def matches(self, action: dict[str, Any]) -> bool:
        """Whether a decoded action reaches this binding."""
        if action["node_id"] != self.node:
            return False
        if self.wheel:
            return action["channel"] == self.channel
        return action["endpoint_id"] == self.endpoint

    def endpoints(self) -> tuple[int, int, int] | None:
        """(up, down, centre) endpoints of a wheel channel."""
        if not self.wheel:
            return None
        base = 3 * (self.channel - 1)  # type: ignore[operator]
        return base + 1, base + 2, base + 3


def _binding(raw: dict[str, Any]) -> Binding:
    """A binding as the integration reads it: stored values, else the defaults."""
    channel, endpoint = raw.get("channel"), raw.get("endpoint")
    hold = raw.get("hold_action", DEFAULT_HOLD_ACTION)
    if channel is not None:
        targets, mode = (
            binding_targets(raw.get("target")),
            raw.get("mode", DEFAULT_MODE),
        )
    elif hold == "ramp":
        targets, mode = binding_targets(raw.get("hold_target")), MODE_BRIGHTNESS
    else:
        targets, mode = [], None
    return Binding(
        raw=raw,
        node=int(raw["node_id"]),
        channel=None if channel is None else int(channel),
        endpoint=None if endpoint is None else int(endpoint),
        targets=targets,
        mode=mode,
        step=float(raw.get("step", DEFAULT_STEP)),
        curve=raw.get("step_curve", DEFAULT_STEP_CURVE),
        acceleration=float(raw.get("acceleration", DEFAULT_ACCELERATION)),
        min_pct=float(raw.get("min_brightness", DEFAULT_MIN_BRIGHTNESS)),
        max_pct=float(raw.get("max_brightness", DEFAULT_MAX_BRIGHTNESS)),
        transition=float(raw.get("transition", DEFAULT_TRANSITION)),
        click=raw.get("click_action", DEFAULT_CLICK_ACTION),
        response=raw.get("button_response", DEFAULT_BUTTON_RESPONSE),
        hold=hold,
    )


def intent_mode(intent: dict[str, Any]) -> tuple[str, Any] | None:
    """(mode, requested value) of a call a rotation or a ramp makes, else None."""
    domain, service, data = intent["domain"], intent["service"], intent["data"]
    if domain == "light" and service == "turn_off":
        return MODE_BRIGHTNESS, 0
    if domain == "light" and service == "turn_on":
        for key, mode in (
            ("brightness", MODE_BRIGHTNESS),
            ("color_temp_kelvin", MODE_COLOR_TEMP),
            ("hs_color", MODE_COLOR),
        ):
            if key in data:
                return mode, data[key]
        return None
    single = {
        ("media_player", "volume_set"): (MODE_VOLUME, "volume_level"),
        ("cover", "set_cover_position"): (MODE_COVER, "position"),
        ("climate", "set_temperature"): (MODE_TEMPERATURE, "temperature"),
        ("fan", "set_percentage"): (MODE_FAN, "percentage"),
        ("number", "set_value"): (MODE_NUMBER, "value"),
        ("input_number", "set_value"): (MODE_NUMBER, "value"),
    }.get((domain, service))
    return None if single is None else (single[0], data.get(single[1]))


def device_value(mode: str, state: dict[str, Any]) -> float | None:
    """The one number a mode moves, from a target's ``requested()`` dict."""
    if mode == MODE_BRIGHTNESS:
        return 0.0 if state["state"] == "off" else float(state["brightness"])
    if mode in (MODE_COLOR_TEMP, MODE_COLOR) and state["state"] == "off":
        return None  # an unlit light shows no colour; the binding skips it
    if mode == MODE_COLOR_TEMP:
        if state.get("color_mode") != "color_temp":
            return None
        return float(state["color_temp_kelvin"])
    if mode == MODE_COLOR:
        if state.get("color_mode") not in ("hs", "rgb") or not state.get("hs_color"):
            return None
        return float(state["hs_color"][0])
    if mode == MODE_FAN:
        return 0.0 if state["state"] == "off" else float(state["percentage"])
    key = {
        MODE_VOLUME: "volume_level",
        MODE_COVER: "position",
        MODE_TEMPERATURE: "temperature",
        MODE_NUMBER: "value",
    }[mode]
    return float(state[key])


def _entities(intent: dict[str, Any]) -> list[str]:
    entities = intent["entity_id"]
    return [entities] if isinstance(entities, str) else list(entities)


@dataclass
class Event:
    """One change of one entity's device state: a call that reached it, or an
    outside change."""

    seq: int
    t: float
    entity: str
    source: str  # "intent" | "external"
    intent: dict[str, Any] | None
    before: dict[str, Any]
    after: dict[str, Any]
    noop: bool = False  # the target has no such service (history "unsupported")

    @property
    def value_call(self) -> tuple[str, Any] | None:
        return intent_mode(self.intent) if self.intent else None

    @property
    def press_call(self) -> bool:
        return self.intent is not None and self.value_call is None


@dataclass
class World:
    bindings: list[Binding]
    kinds: dict[str, str]
    targets: dict[str, Any]  # entity -> a fresh target object as configured
    final: dict[str, Any]  # entity -> the target object at the end of the run
    timeline: list[dict[str, Any]]
    nodes: dict[str, int]  # device name -> node id
    events: dict[str, list[Event]] = field(default_factory=dict)
    intents: list[tuple[int, dict[str, Any]]] = field(default_factory=list)
    misaligned: bool = False  # a list call was refused half-way: rows unpaired

    def decoded(self) -> list[dict[str, Any]]:
        return [r for r in self.timeline if r["layer"] == "decoded"]

    def externals(self, entity: str) -> list[Event]:
        return [e for e in self.events.get(entity, []) if e.source == "external"]

    def movers(self, entity: str) -> list[Binding]:
        """Bindings that move ``entity`` by rotation or by a ramp."""
        return [b for b in self.bindings if b.mode and entity in b.targets]

    def lag_free(self, entity: str, binding: Binding) -> bool:
        """Reported state always equals the device state (no echo delay, no fade,
        no travelling cover, no wandering group)."""
        target, kind = self.targets[entity], self.kinds[entity]
        if target.echo_delay != 0 or kind in ("group_light", "temporal_light"):
            return False
        if kind == "cover" and target.travel_seconds:
            return False
        return not (
            kind == "light" and binding.transition > 0 and target.transition_supported
        )

    def fw_requests(self, binding: Binding) -> list[dict[str, Any]]:
        """Firmware requests of the binding's device, in order."""
        return [
            r
            for r in self.timeline
            if r["layer"] == "firmware_request"
            and self.nodes.get(r.get("device", "")) == binding.node
        ]


def _state(target: Any) -> dict[str, Any]:
    return dict(target.requested())


def world_of(session: LabSession) -> World:
    """What the oracles read, built once per session state."""
    cached = getattr(session, "_effect_world", None)
    if cached is not None and cached[0] == len(session.timeline):
        return cached[1]
    from .session import TARGETS  # noqa: PLC0415 (session imports this module)

    specs = {t["entity_id"]: t for t in session._targets}
    targets = {
        e: TARGETS[s["type"]](
            e, **{k: v for k, v in s.items() if k not in ("type", "entity_id")}
        )
        for e, s in specs.items()
    }
    world = World(
        bindings=[_binding(b) for b in session._bindings],
        kinds={e: s["type"] for e, s in specs.items()},
        targets=targets,
        final={e: session.lab.registry.target(e) for e in specs},
        timeline=session.timeline,
        nodes={d.name: d.node_id for d in session.devices.values()},
    )
    state = {e: _state(t) for e, t in targets.items()}
    pending: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    for row in session.timeline:
        data = row["data"]
        if row["layer"] == "service_intent":
            if data["status"].startswith("rejected_by_target"):
                world.misaligned = True
            if data["status"] != "accepted":
                continue
            world.intents.append((row["seq"], data))
            for e in _entities(data):
                pending.setdefault(e, []).append((row["seq"], data))
            continue
        if row["layer"] != "target_state" or data["event"] not in (
            "requested",
            "unsupported",
            "external",
            "skipped_unavailable",
            "unavailable",
            "available",
        ):
            continue
        e, kind = data["entity_id"], data["event"]
        before = state[e]
        after = before
        if kind in ("unavailable", "available"):
            # The device state does not change, but what the binding can see and
            # do does: for every oracle this is something from outside.
            event = Event(row["seq"], data["t"], e, "external", None, before, after)
            world.events.setdefault(e, []).append(event)
            continue
        if kind == "skipped_unavailable":  # core skipped the call: nothing moved
            if pending.get(e):
                seq, intent = pending[e].pop(0)
                world.events.setdefault(e, []).append(
                    Event(seq, data["t"], e, "intent", intent, before, after)
                )
            else:
                world.misaligned = True
            continue
        if kind != "unsupported":
            # "value" stays: it is a number's own field (and harmless elsewhere)
            skip = ("t", "entity_id", "event", "service")
            after = {k: v for k, v in data.items() if k not in skip}
        if kind == "external":
            event = Event(row["seq"], data["t"], e, "external", None, before, after)
        elif pending.get(e):
            seq, intent = pending[e].pop(0)
            event = Event(
                seq,
                data["t"],
                e,
                "intent",
                intent,
                before,
                after,
                kind == "unsupported",
            )
        else:
            world.misaligned = True
            continue
        world.events.setdefault(e, []).append(event)
        state[e] = after
    session._effect_world = (len(session.timeline), world)  # type: ignore[attr-defined]
    return world


def _na(reason: str, **detail: Any) -> dict[str, Any]:
    return {"held": True, "applicable": False, "detail": {"reason": reason, **detail}}


def _judged(bad: list[Any], **detail: Any) -> dict[str, Any]:
    return {"held": not bad, "applicable": True, "detail": {"bad": bad, **detail}}


def _count(reasons: dict[str, int], reason: str) -> None:
    reasons[reason] = reasons.get(reason, 0) + 1


# -- bounds and grids ------------------------------------------------------------


def request_bounds(world: World, entity: str, mode: str) -> tuple[float, float]:
    """The closed interval a requested value lies in: the target's own range,
    narrowed by the binding limits for brightness. 0 is "off" there."""
    target = world.targets[entity]
    if mode == MODE_BRIGHTNESS:
        movers = [b for b in world.movers(entity) if b.mode == mode]
        if not movers:
            return 0.0, 255.0
        # the configured percentages in units, loosened to whole units
        low = min(math.floor(b.min_pct * 2.55) for b in movers)
        high = max(math.ceil(b.max_pct * 2.55) for b in movers)
        off_allowed = any(b.min_pct < 1 for b in movers)
        return (0.0 if off_allowed else max(1.0, low)), min(255.0, high)
    if mode == MODE_COLOR_TEMP:
        if "color_temp" not in target.color_modes:
            return 0.0, math.inf  # converted by core; no device range is reported
        return float(target.min_kelvin), float(target.max_kelvin)
    if mode == MODE_COLOR:
        return 0.0, 360.0
    if mode == MODE_VOLUME:
        return 0.0, 1.0
    if mode in (MODE_COVER, MODE_FAN):
        return 0.0, 100.0
    if mode == MODE_TEMPERATURE:
        return float(target.min_temp), float(target.max_temp)
    return float(target.minimum), float(target.maximum)


def device_grid(world: World, entity: str, mode: str) -> float:
    """The grid the device stores a value on (0: it stores what it is sent)."""
    target = world.targets[entity]
    if mode == MODE_COLOR_TEMP and target.kelvin_in_mireds:
        return target.max_kelvin**2 / 1e6 + 1  # one mired at the warm end
    if mode == MODE_COLOR and "rgb" in target.color_modes:
        return 1.0  # hue through rgb bytes
    if mode == MODE_VOLUME and target.volume_steps:
        return 1 / target.volume_steps
    if mode == MODE_FAN:
        return 100 / target.speed_count
    if mode == MODE_TEMPERATURE and target.rounds_to_step:
        return target.target_temp_step or 0.0
    if mode == MODE_NUMBER and target.rounds_to_step:
        return target.step
    return 0.0


def grain(world: World, entity: str, mode: str) -> float:
    """How far one computed step may land from the exact value: half the grid a
    request is rounded to, plus the device grid."""
    target = world.targets[entity]
    half = {
        MODE_BRIGHTNESS: 0.5,
        MODE_COLOR_TEMP: 0.5,
        MODE_COLOR: 0.05,
        MODE_VOLUME: 0.0005,
        MODE_COVER: 0.5,
        MODE_FAN: 0.5,
    }.get(mode)
    if half is None:
        step = (
            (target.target_temp_step or 0.5)
            if mode == MODE_TEMPERATURE
            else target.step
        )
        half = step / 2
    return half + device_grid(world, entity, mode)


def span(world: World, entity: str, mode: str) -> float:
    target = world.targets[entity]
    if mode == MODE_COLOR_TEMP:
        return float(target.max_kelvin - target.min_kelvin)
    if mode == MODE_TEMPERATURE:
        return float(target.max_temp - target.min_temp)
    if mode == MODE_NUMBER:
        return float(target.maximum - target.minimum)
    return {MODE_BRIGHTNESS: 255.0, MODE_COLOR: 360.0, MODE_VOLUME: 1.0}.get(
        mode, 100.0
    )


# -- range ---------------------------------------------------------------------


def _effect_in_range(session: LabSession) -> dict[str, Any]:
    world = world_of(session)
    bad: list[Any] = []
    checked = 0
    for _seq, intent in world.intents:
        found = intent_mode(intent)
        if found is None:
            continue
        mode, value = found
        if mode == MODE_COLOR:
            value, saturation = value
            if not 0 <= saturation <= 100:
                bad.append({"intent": intent, "why": "saturation"})
        for e in _entities(intent):
            checked += 1
            low, high = request_bounds(world, e, mode)
            off = mode == MODE_BRIGHTNESS and value == 0
            if not low - EPS <= value <= high + EPS or (off and low > 0):
                bad.append(
                    {"entity": e, "mode": mode, "value": value, "range": [low, high]}
                )
    if not checked:
        return _na("no value call was made")
    return _judged(bad, checked=checked)


# -- monotonicity ----------------------------------------------------------------


def _directions(world: World, binding: Binding, after: int, seq: int) -> set[str]:
    """Directions of the binding's decoded rotations between its previous value
    call (``after``) and this one: a coalesced send carries all of them."""
    return {
        row["data"]["direction"]
        for row in world.timeline
        if after < row["seq"] < seq
        and row["layer"] == "decoded"
        and row["data"]["type"] == "rotate"
        and binding.matches(row["data"])
    }


def _inside_limits(binding: Binding, value: float) -> bool:
    """Strictly inside the binding's brightness limits (or off), so no clamp can
    turn a step the other way; the other modes have no binding limit."""
    if binding.mode != MODE_BRIGHTNESS or value == 0:
        return True
    return binding.min_pct * 2.55 + 1 <= value <= binding.max_pct * 2.55 - 1


def _monotone_skip(world: World, event: Event, outside: bool) -> str | None:
    entity, mode = event.entity, event.value_call[0]  # type: ignore[index]
    movers = world.movers(entity)
    if outside:
        return "after an outside change"
    if len(movers) != 1 or not movers[0].wheel:
        return "several bindings move this entity, or a ramp does"
    binding = movers[0]
    if binding.mode != mode or len(binding.targets) != 1:
        return "multi-target binding (see multi_target_aligned)"
    if mode == MODE_COLOR:
        return "hue is circular"
    if not world.lag_free(entity, binding):
        return "delayed echo or transition: the binding may read a stale state"
    before = device_value(mode, event.before)
    if before is None or device_value(mode, event.after) is None:
        return "the light is not in this colour mode"
    if not _inside_limits(binding, before):
        return "started at or past a binding limit (clamp)"
    return None


def _effect_monotone(session: LabSession) -> dict[str, Any]:
    """A value call made while turning one way never moves the device the other
    way. Judged per call; ``skipped`` says what was not judged and why."""
    world = world_of(session)
    if world.misaligned:
        return _na("a call was refused part way; see no_rejected_intent")
    bad: list[Any] = []
    judged, reasons = 0, dict[str, int]()
    for entity, events in world.events.items():
        outside, previous = False, -1
        for event in events:
            if event.source == "external":
                outside = True
                continue
            if event.value_call is None:
                continue
            reason = _monotone_skip(world, event, outside)
            since, previous = previous, event.seq
            direction = None
            if not reason:
                turns = _directions(world, world.movers(entity)[0], since, event.seq)
                if len(turns) != 1:
                    reason = "no rotation, or both ways, since the previous call"
                else:
                    direction = turns.pop()
            if reason:
                _count(reasons, reason)
                continue
            judged += 1
            mode = event.value_call[0]
            before = device_value(mode, event.before)
            after = device_value(mode, event.after)
            wrong = after < before - EPS if direction == "up" else after > before + EPS  # type: ignore[operator]
            if wrong:
                bad.append(
                    {
                        "entity": entity,
                        "direction": direction,
                        "before": before,
                        "after": after,
                        "t": event.t,
                    }
                )
    if not judged:
        return _na("no call met the preconditions", skipped=reasons)
    return _judged(bad, judged=judged, skipped=reasons)


# -- the linear reference --------------------------------------------------------


def firmware_steps(world: World, binding: Binding) -> list[int]:
    """Signed notches the firmware first reported on a wheel binding's channel."""
    up, down, _centre = binding.endpoints()  # type: ignore[misc]
    sign = {up: 1, down: -1}
    reports = (
        (row["data"]["event"], row["data"]["endpoint"], row["data"]["count"])
        for row in world.fw_requests(binding)
    )
    return [
        sign[endpoint] * notches
        for endpoint, notches in notches_first_told(reports)
        if endpoint in sign
    ]


def _net_reason(world: World, binding: Binding) -> str | None:
    """Why the linear reference does not apply to this binding, or None."""
    if len(binding.targets) != 1:
        return "multi-target binding"
    entity, mode = binding.targets[0], binding.mode
    if binding.acceleration > 0:
        return "acceleration"
    if mode == MODE_BRIGHTNESS and binding.curve != "linear":
        return "perceptual curve"
    if len(world.movers(entity)) != 1:
        return "several bindings move the target"
    if world.externals(entity):
        return "outside change"
    if any(e.press_call for e in world.events.get(entity, [])):
        return "a press acted on the target"
    if any(
        r["data"]["type"] in ("press", "hold") and binding.matches(r["data"])
        for r in world.decoded()
    ):
        return "a press on the channel (trailing rotation is suppressed by design)"
    if not world.lag_free(entity, binding):
        return "delayed echo or transition"
    start = device_value(mode, _state(world.targets[entity]))  # type: ignore[arg-type]
    if start is None or (mode == MODE_BRIGHTNESS and start == 0):
        return "start undefined (light off, or not in this colour mode)"
    if not firmware_steps(world, binding):
        return "no notch on the channel"
    return None


def _effect_net_movement(session: LabSession) -> dict[str, Any]:
    """Linear, no acceleration, one binding, nothing else touching the target, no
    limit on the way: the target ends at start + net notches x step x span, within
    ``batches x grain``. Otherwise not applicable."""
    world = world_of(session)
    if world.misaligned:
        return _na("a call was refused part way; see no_rejected_intent")
    bad: list[Any] = []
    judged: list[Any] = []
    reasons: dict[str, int] = {}
    for binding in world.bindings:
        if not binding.wheel or not binding.mode:
            continue
        reason = _net_reason(world, binding)
        if reason:
            _count(reasons, reason)
            continue
        entity, mode = binding.targets[0], binding.mode
        steps = firmware_steps(world, binding)
        rotations = [
            r
            for r in world.decoded()
            if r["data"]["type"] == "rotate" and binding.matches(r["data"])
        ]
        start = device_value(mode, _state(world.targets[entity]))
        per_notch = binding.step / 100 * span(world, entity, mode)
        tolerance = max(len(steps), len(rotations)) * grain(world, entity, mode) + EPS
        low, high = request_bounds(world, entity, mode)
        if mode == MODE_BRIGHTNESS:
            low = max(low, binding.min_pct * 2.55, 1.0)
            high = min(high, binding.max_pct * 2.55)
        path = [start]
        for notches in steps:
            path.append(path[-1] + notches * per_notch)  # type: ignore[operator]
        if mode != MODE_COLOR and not all(
            low + tolerance < p < high - tolerance  # type: ignore[operator]
            for p in path
        ):
            _count(reasons, "the reference path comes near a limit (clamp)")
            continue
        final = device_value(mode, _state(world.final[entity]))
        expected = path[-1]
        if final is None:
            error = math.inf
        elif mode == MODE_COLOR:
            error = abs((final - expected + 180) % 360 - 180)  # type: ignore[operator]
        else:
            error = abs(final - expected)  # type: ignore[operator]
        row = {
            "entity": entity,
            "mode": mode,
            "start": start,
            "net_notches": sum(steps),
            "expected": round(expected, 6),  # type: ignore[arg-type]
            "final": final,
            "tolerance": round(tolerance, 6),
        }
        judged.append(row)
        if error > tolerance:
            bad.append(row)
    if not judged:
        return _na("no binding met the preconditions", skipped=reasons)
    return _judged(bad, judged=judged, skipped=reasons)


# -- buttons -------------------------------------------------------------------


def _press_supported(session: LabSession) -> dict[str, Any]:
    """Every press call the integration made is one the target can carry out (a
    target without the service turns it into a no-op: history ``unsupported``)."""
    world = world_of(session)
    calls = [e for events in world.events.values() for e in events if e.press_call]
    if not calls:
        return _na("no press call was made")
    bad = [
        {"entity": e.entity, "service": f"{e.intent['domain']}.{e.intent['service']}"}  # type: ignore[index]
        for e in calls
        if e.noop
    ]
    return _judged(bad, calls=len(calls))


def _verb_of(binding: Binding, gestures: set[str], data: dict[str, Any]) -> str | None:
    """The verb a completed firmware gesture asks the binding to carry out."""
    if data["event"] == "MultiPressComplete" and data["count"]:
        gesture = {1: "click", 2: "double", 3: "triple"}.get(data["count"])
        if gesture not in gestures:
            return None
        if gesture == "click":
            return binding.click
        return binding.raw.get(GESTURE_FIELDS[gesture][1], DEFAULT_TARGET_ACTION)
    if data["event"] == "LongPress" and "hold" in gestures:
        return binding.raw.get(GESTURE_FIELDS["hold"][1], DEFAULT_TARGET_ACTION)
    return None


def expected_verbs(world: World, entity: str) -> tuple[list[str], str | None]:
    """The switch verbs the completed presses on ``entity`` ask for, in firmware
    order; or why they cannot be read from the input side."""
    verbs: list[tuple[int, int, str]] = []
    for binding in world.bindings:
        gestures = binding.press_targets().get(entity)
        if not gestures:
            continue
        if binding.response != "multi_press":
            return [], "fast or instant response"
        if binding.raw.get("scenes"):
            return [], "scene cycling"
        if binding.wheel and len(binding.targets) > 1 and "click" in gestures:
            return [], "a multi-light press acts on all lights as one"
        centre = binding.endpoints()[2] if binding.wheel else binding.endpoint  # type: ignore[index]
        for row in world.fw_requests(binding):
            if row["data"]["endpoint"] != centre:
                continue
            verb = _verb_of(binding, gestures, row["data"])
            if verb is None or verb == "none":
                continue
            if verb not in SWITCH_VERBS:
                return [], f"verb {verb!r} is not a switch"
            verbs.append((row["tick"], row["seq"], verb))
    return [v for *_order, v in sorted(verbs)], None


def _parity_skip(world: World, entity: str, kind: str) -> str | None:
    if kind not in POWER:
        return f"{kind} has no on/off state"
    if world.externals(entity):
        return "outside change"
    for event in world.events.get(entity, []):
        call = event.value_call
        if call and call[0] not in POWER_NEUTRAL:
            return "a rotation can switch it too"
    return None


def _toggle_parity(session: LabSession) -> dict[str, Any]:
    """Only presses switch the target: it ends in the initial on/off state folded
    through the verbs of the completed presses (toggle flips, on/off set), with
    exactly one switch call per completed press."""
    world = world_of(session)
    bad: list[Any] = []
    judged, reasons = 0, dict[str, int]()
    for entity, kind in world.kinds.items():
        if not any(entity in b.press_targets() for b in world.bindings):
            continue
        verbs, why = expected_verbs(world, entity)
        reason = _parity_skip(world, entity, kind) or why
        if reason:
            _count(reasons, reason)
            continue
        on = POWER[kind](world.targets[entity])
        for verb in verbs:
            on = (not on) if verb == "toggle" else verb == "on"
        calls = [e for e in world.events.get(entity, []) if e.press_call]
        final = POWER[kind](world.final[entity])
        judged += 1
        if final != on or len(calls) != len(verbs):
            bad.append(
                {
                    "entity": entity,
                    "verbs": verbs,
                    "expected_on": on,
                    "final_on": final,
                    "switch_calls": len(calls),
                }
            )
    if not judged:
        return _na("no pressed target met the preconditions", skipped=reasons)
    return _judged(bad, judged=judged, skipped=reasons)


def _addressed(world: World, action: dict[str, Any]) -> set[str]:
    """Entities a decoded action can act on, through any binding it reaches."""
    out: set[str] = set()
    for b in world.bindings:
        if b.matches(action):
            out |= set(b.targets) | set(b.press_targets())
    return out


def _ramp_stops(session: LabSession) -> dict[str, Any]:
    """After a ramp's release no value call reaches its target (one coalesced send
    within ``RELEASE_GRACE`` s excepted) until something else acts on it."""
    world = world_of(session)
    ramps = [b for b in world.bindings if b.hold == "ramp" and b.targets]
    if not ramps:
        return _na("no binding ramps on hold")
    decoded = world.decoded()
    bad, judged = [], 0
    for binding in ramps:
        for release in decoded:
            if release["data"]["type"] != "release" or not binding.matches(
                release["data"]
            ):
                continue
            judged += 1
            for entity in binding.targets:
                for event in world.events.get(entity, []):
                    if event.seq <= release["seq"]:
                        continue
                    later = any(
                        release["seq"] < r["seq"] < event.seq
                        and entity in _addressed(world, r["data"])
                        for r in decoded
                    )
                    if later or event.source == "external":
                        break  # something else acted: the window is over
                    late = event.t > release["t_s"] + RELEASE_GRACE
                    if late and event.value_call:
                        bad.append(
                            {
                                "entity": entity,
                                "release_t": release["t_s"],
                                "call_t": event.t,
                            }
                        )
                        break
    if not judged:
        return _na("no ramp was released")
    return _judged(bad, releases=judged)


def _call_rate(session: LabSession) -> dict[str, Any]:
    """At most ``1 + floor(1 / MIN_COMMAND_INTERVAL)`` value calls per binding that
    moves an entity reach it within any one second.

    A service call names no binding. With several movers, more than the summed
    bound is a violation; more than one binding's limit but within the sum cannot
    be told apart from one binding over its limit, so it is not judged."""
    world = world_of(session)
    per_binding = 1 + math.floor(1 / MIN_COMMAND_INTERVAL)
    bad, judged, unattributed = [], 0, []
    for entity, events in world.events.items():
        times = [e.t for e in events if e.value_call]
        if len(times) < 2:
            continue
        judged += 1
        movers = max(1, len(world.movers(entity)))
        limit = per_binding * movers
        worst = max(sum(1 for u in times if t <= u <= t + 1.0 + EPS) for t in times)
        if worst > limit:
            bad.append({"entity": entity, "calls_in_one_second": worst, "limit": limit})
        elif worst > per_binding and movers > 1:
            unattributed.append(entity)
    if not judged:
        return _na("no entity received two value calls")
    if unattributed and not bad:
        return _na(
            "calls of several movers cannot be attributed to one of them",
            entities=unattributed,
        )
    return _judged(bad, entities=judged)


def _aligned_skip(world: World, binding: Binding) -> str | None:
    members = binding.targets
    if any(world.externals(m) for m in members):
        return "outside change"
    if any(len(world.movers(m)) != 1 for m in members):
        return "a light is moved by another binding too"
    for m in members:
        for e in world.events.get(m, []):
            if e.press_call and _entities(e.intent) != members:  # type: ignore[arg-type]
                return "a light was pressed on its own"
    if binding.mode == MODE_COLOR_TEMP and any(
        "color_temp" not in world.targets[m].color_modes for m in members
    ):
        return "a light has no colour temperature mode"
    if binding.mode == MODE_COLOR and any(
        not {"hs", "rgb"} & set(world.targets[m].color_modes) for m in members
    ):
        return "a light has no hue mode"
    if not any(e.value_call for m in members for e in world.events.get(m, [])):
        return "the binding made no value call"
    return None


def _multi_aligned(session: LabSession) -> dict[str, Any]:
    """A multi-light binding leaves its lights together: all on or all off, and at
    one value in its mode, modulo each light's own storage grid."""
    world = world_of(session)
    bad: list[Any] = []
    judged, reasons = 0, dict[str, int]()
    for binding in world.bindings:
        if not binding.wheel or len(binding.targets) < 2:
            continue
        reason = _aligned_skip(world, binding)
        if reason:
            _count(reasons, reason)
            continue
        judged += 1
        mode, members = binding.mode, binding.targets
        states = {m: _state(world.final[m]) for m in members}
        power = {s["state"] for s in states.values()}
        values = [device_value(mode, s) for s in states.values()]  # type: ignore[arg-type]
        tolerance = max(device_grid(world, m, mode) for m in members) + EPS  # type: ignore[arg-type]
        spread = None
        if power == {"on"} and None not in values:
            if mode == MODE_COLOR:
                spread = max(abs((v - values[0] + 180) % 360 - 180) for v in values)  # type: ignore[operator]
            else:
                spread = max(values) - min(values)  # type: ignore[type-var,operator]
        if len(power) > 1 or (
            power == {"on"} and (spread is None or spread > tolerance)
        ):
            bad.append({"members": states, "spread": spread, "tolerance": tolerance})
    if not judged:
        return _na("no multi-light binding met the preconditions", skipped=reasons)
    return _judged(bad, judged=judged, skipped=reasons)


# -- attribution -----------------------------------------------------------------


def _reaches(
    binding: Binding, entity: str, call: tuple[str, Any] | None
) -> tuple[str, ...]:
    """The decoded action types after which ``binding`` may call ``entity`` this way."""
    if call:
        if binding.mode != call[0] or entity not in binding.targets:
            return ()
        ramp = ("hold",) if binding.hold == "ramp" else ()
        return ("rotate", *ramp) if binding.wheel else ramp
    return ("press", "hold") if entity in binding.press_targets() else ()


def _pressed_before(world: World, binding: Binding, seq: int) -> bool:
    """The firmware sent anything on the binding's press endpoint before ``seq``
    (a fast or instant response acts on the first InitialPress, before any
    gesture is decoded)."""
    centre = binding.endpoints()[2] if binding.wheel else binding.endpoint  # type: ignore[index]
    return any(
        r["seq"] < seq and r["data"]["endpoint"] == centre
        for r in world.fw_requests(binding)
    )


def _attribution(session: LabSession) -> dict[str, Any]:
    """Every call reaches an entity through a binding that addresses it, after a
    gesture on that binding's own channel or endpoint: a value call after a decoded
    rotation (or a ramp's hold), a press call after the firmware sent something on
    the binding's press endpoint."""
    world = world_of(session)
    if not world.intents:
        return _na("no call was made")
    decoded = world.decoded()
    bad = []
    for seq, intent in world.intents:
        call = intent_mode(intent)
        for e in _entities(intent):
            ok = any(
                r["seq"] < seq and r["data"]["type"] in kinds and b.matches(r["data"])
                for b in world.bindings
                if (kinds := _reaches(b, e, call))
                for r in decoded
            ) or (
                call is None
                and any(
                    _pressed_before(world, b, seq)
                    for b in world.bindings
                    if e in b.press_targets()
                )
            )
            if not ok:
                bad.append(
                    {
                        "entity": e,
                        "call": f"{intent['domain']}.{intent['service']}",
                        "t": intent["t"],
                    }
                )
    return _judged(bad, calls=len(world.intents))


ORACLES: dict[str, Invariant] = {
    oracle.name: oracle
    for oracle in (
        Invariant(
            "effect_in_range",
            "every value call asks for a value inside the target's range and the "
            "binding's brightness limits (no overshoot); applies to every value call",
            _effect_in_range,
        ),
        Invariant(
            "effect_monotone",
            "a value call made while turning one way never moves the device the "
            "other way; judged per call with one single-target binding, no outside "
            "change before it, no echo delay or fade, not hue, start inside the "
            "binding limits",
            _effect_monotone,
        ),
        Invariant(
            "effect_net_movement",
            "linear curve, no acceleration, one binding alone on its target, no "
            "press or outside change, no echo delay or fade, no limit on the way: the "
            "target ends at start + net firmware notches x step x span, within "
            "batches x grain (half the request grid + the device grid)",
            _effect_net_movement,
        ),
        Invariant(
            "effect_attribution",
            "every call reaches an entity through a binding that addresses it, "
            "after a decoded gesture on that binding's own channel or endpoint",
            _attribution,
        ),
        Invariant(
            "press_supported",
            "every press call the integration made is one the target can carry out "
            "(not a no-op of a service its domain lacks)",
            _press_supported,
        ),
        Invariant(
            "toggle_parity",
            "a target only presses switch ends in the on/off state its completed "
            "presses imply, with one switch call each (multi_press response, no "
            "outside change, no rotation that switches it)",
            _toggle_parity,
        ),
        Invariant(
            "ramp_stops_on_release",
            "after a ramp's release no value call reaches its target until something "
            "else acts on it (one coalesced send within 0.25 s excepted)",
            _ramp_stops,
        ),
        Invariant(
            "call_rate_bounded",
            "at most 1 + floor(1 / 0.18 s) value calls per moving binding reach an "
            "entity within any one second",
            _call_rate,
        ),
        Invariant(
            "multi_target_aligned",
            "a multi-light binding leaves its lights all on or all off and at one "
            "value modulo each light's storage grid (no outside change, no press of "
            "one light alone)",
            _multi_aligned,
        ),
    )
}
EFFECT_INVARIANTS = tuple(ORACLES)
INVARIANTS.update(ORACLES)
# What the fuzz campaign, the minimizer and the corpus judge a run by.
FUZZ_INVARIANTS = (*EXTENDED_INVARIANTS, *EFFECT_INVARIANTS)


def status(outcome: dict[str, Any]) -> str:
    """``held`` | ``violated`` | ``not_applicable`` of one expectation."""
    if outcome.get("applicable") is False:
        return "not_applicable"
    return "held" if outcome["held"] else "violated"
