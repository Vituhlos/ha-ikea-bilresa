"""Seeded fuzzing of the production integration through the Agent Lab.

``generate(seed)`` builds a valid recording from a seed (devices, targets, production
bindings, user gestures, optionally lab-model faults). ``fuzz`` runs a range of seeds,
keeps every run that violates an invariant, and returns them as *findings*. A finding
is only a lead: ``minimize`` shrinks it, ``classify`` says whether it needs a lab fault
model, and nothing here says anything about physical devices.

A finding made WITHOUT faults (``faults=False``) depends only on the firmware models
(emulated original code) and the production code. A finding that needs a fault depends
on the lab's delivery model too and is labelled so.
"""

from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Any

from custom_components.ikea_bilresa.binding_config import validate_binding_data
from custom_components.ikea_bilresa.const import (
    MODE_BRIGHTNESS,
    MODE_COLOR,
    MODE_COLOR_TEMP,
    MODE_COVER,
    MODE_COVER_TILT,
    MODE_FAN,
    MODE_NUMBER,
    MODE_TEMPERATURE,
    MODE_VOLUME,
    MODES,
    MULTI_TARGET_MODES,
)
from tests.lab.firmware.contracts import FirmwareProfileError

from .oracles import FUZZ_INVARIANTS, status
from .recording import Assumptions, InvalidRecording, schema_for, sha256_of
from .session import BudgetExceeded, LabSession, run

SCHEMA = "bilresa-lab-finding/1"
WHEEL, PAIR = 14, 9001
GAPS = (0, 1, 3, 20, 60, 200, 480, 500, 506, 520, 1000, 1010, 1500, 2600)
BRIGHT_STEPS = (1, 3, 5, 10)
RESPONSES = ("multi_press", "fast")  # "instant" is disabled by the integration itself


@dataclass(frozen=True)
class Options:
    faults: bool = False  # lab delivery faults (drop, duplicate, outage)
    max_gestures: int = 7
    wheel: bool = True
    pair: bool = True
    # 1: the AL-02a generator, unchanged (same seed, same recording). 2: every
    # scroll mode, every target kind, several devices, multi-target bindings and
    # outside changes, drawn from its own seed namespace.
    version: int = 1
    # v2 only: the same seed with what defeats the effect oracles' preconditions
    # taken out (no acceleration, linear curve, no fade, immediate echoes, still
    # covers, no outside change) and a light's hold toggle turned into a ramp, so
    # a campaign also judges final values. Off: v2 seeds are unchanged.
    effects: bool = False
    # v2 only (AL-03 WP-F): attribute reports, targets dropping out and coming
    # back, hold ramps and, with faults, malformed counts. Drawn from a stream of
    # their own, so the rest of a v2 recording is what it was without them.
    extras: bool = True


def _faults(rng: random.Random) -> tuple[list[dict[str, Any]], bool]:
    faults: list[dict[str, Any]] = []
    outage = False
    for _ in range(rng.randint(1, 2)):
        kind = rng.choice(("duplicate", "drop", "outage"))
        if kind == "outage":
            start = rng.choice((100, 600, 1200, 2000))
            faults.append(
                {
                    "kind": kind,
                    "from": start,
                    "to": start + rng.choice((400, 1500, 3000)),
                }
            )
            outage = True
        else:
            faults.append(
                {
                    "kind": kind,
                    "event": rng.choice(
                        (
                            "initial_press",
                            "multi_press_ongoing",
                            "multi_press_complete",
                            "short_release",
                        )
                    ),
                    "nth": rng.randint(1, 3),
                }
            )
    return faults, outage


def generate(seed: int, options: Options | None = None) -> dict[str, Any]:
    """A valid recording that is a pure function of ``seed`` and ``options``."""
    options = options or Options()
    if options.max_gestures < 2:
        raise ValueError("Options.max_gestures is at least 2")
    if not (options.wheel or options.pair):
        raise ValueError("Options with neither wheel nor pair generate nothing")
    if options.version == 2:
        return _generate_v2(seed, options)
    if options.version != 1:
        raise ValueError(f"unknown generator version {options.version}")
    rng = random.Random(seed)
    faults, outage = _faults(rng) if options.faults else ([], False)
    session = LabSession(
        id=f"fuzz-{seed}", seed=seed, assumptions=Assumptions(faults=faults)
    )
    wheel = pair = None
    light_kwargs = {
        "on": rng.random() < 0.8,
        "brightness": rng.choice((1, 30, 128, 254, 255)),
    }
    session.add_target("light", "light.a", **light_kwargs)
    if rng.random() < 0.5:
        session.add_target("light", "light.b", on=True, brightness=100)
    targets = ["light.a"] + (["light.b"] if len(session._targets) > 1 else [])
    if options.wheel:
        wheel = session.add_e2490("wheel", WHEEL)
        for channel in rng.sample((1, 2, 3), rng.randint(1, 3)):
            binding = {
                "node_id": WHEEL,
                "channel": channel,
                "target": rng.choice(targets),
                "mode": "brightness",
                "step": rng.choice(BRIGHT_STEPS),
                "step_curve": rng.choice(("linear", "perceptual")),
                "transition": rng.choice((0.0, 0.0, 0.5)),
            }
            if rng.random() < 0.6:
                binding["click_action"] = rng.choice(("toggle", "none"))
            session.add_binding(binding)
    if options.pair:
        pair = session.add_e2489("pair", PAIR)
        for endpoint in rng.sample((1, 2), rng.randint(1, 2)):
            session.add_binding(
                {
                    "node_id": PAIR,
                    "endpoint": endpoint,
                    "target": rng.choice(targets),
                    "click_action": "toggle",
                    "button_response": rng.choice(RESPONSES),
                }
            )
    handles = [h for h in (wheel, pair) if h is not None]
    _gestures(rng, handles, options)
    _outages(session, faults)
    recording = session.recording()
    recording.pop("end_tick", None)  # nothing ran yet: let the replay settle
    recording["fuzz"] = {"seed": seed, "faults": options.faults}
    return recording


def _gestures(rng: random.Random, handles: list[Any], options: Options) -> None:
    for _ in range(rng.randint(2, options.max_gestures)):
        handle = rng.choice(handles)
        at = max(handle.cursor, 3) + rng.choice(GAPS)
        if handle.model == "E2490":
            kind = rng.choices(("rotate", "center", "group"), (6, 2, 2))[0]
            if kind == "rotate":
                handle.rotate(
                    rng.randint(0, 1),
                    rng.randint(1, 9),
                    at=at,
                    step=rng.choice((2, 2, 3)),
                )
            else:
                handle.click(
                    kind,
                    at=at,
                    count=rng.randint(1, 4),
                    hold=rng.choice((60, 60, 300, 800)),
                )
        else:
            handle.click(
                rng.choice(("ep1", "ep2")),
                at=at,
                count=rng.randint(1, 5),
                hold=rng.choice((60, 60, 120, 760)),
                gap=rng.choice((40, 80, 400, 500)),
            )


def _outages(session: LabSession, faults: list[dict[str, Any]]) -> None:
    for fault in faults:
        if fault["kind"] == "outage":
            session.transport("disconnected", at=fault["from"])
            session.transport("connected", at=fault["to"])
            session.transport("nodes", at=fault["to"])


# -- generator v2 ----------------------------------------------------------------

V2_NAMESPACE = "bilresa-fuzz/2"
WHEELS_V2, PAIRS_V2 = (14, 15), (9001, 9002)
MODE_DOMAIN = {
    MODE_BRIGHTNESS: "light",
    MODE_COLOR_TEMP: "light",
    MODE_COLOR: "light",
    MODE_VOLUME: "media_player",
    MODE_COVER: "cover",
    MODE_COVER_TILT: "cover",
    MODE_TEMPERATURE: "climate",
    MODE_FAN: "fan",
    MODE_NUMBER: "number",  # or input_number, drawn per binding
}
LIGHT_MODES_V2 = (
    ["brightness"],
    ["color_temp"],
    ["hs"],
    ["rgb"],
    ["color_temp", "hs"],
    ["color_temp", "rgb"],
)
NUMBER_RANGES = ((0.0, 100.0, 1.0), (0.0, 10.0, 0.5), (-20.0, 20.0, 0.1))
CLIMATE_RANGES = ((7.0, 35.0, 0.5), (5.0, 30.0, 1.0), (16.0, 30.0, 0.1))
# What a press may do to each kind of target (gesture_verbs.VERBS decides; a
# choice the target has no verb for is refused by binding_errors and replaced).
CLICKS_V2 = ("toggle", "toggle", "on", "off", "none")


class _World:
    """The targets of one v2 recording, created on first use, in a fixed order."""

    def __init__(self, rng: random.Random, session: LabSession) -> None:
        self.rng, self.session = rng, session
        self.kinds: dict[str, str] = {}  # entity_id -> target kind, in creation order
        self.options: dict[str, dict[str, Any]] = {}

    def of_domain(self, domain: str) -> list[str]:
        return [e for e in self.kinds if e.partition(".")[0] == domain]

    def pick(self, domain: str, fresh: float = 0.3, limit: int = 4) -> str:
        """An existing entity of the domain, or (sometimes, or if none) a new one."""
        have = self.of_domain(domain)
        if have and (len(have) >= limit or self.rng.random() >= fresh):
            return self.rng.choice(have)
        return self.add(domain)

    def add(self, domain: str) -> str:
        rng = self.rng
        entity = f"{domain}.t{len(self.kinds)}"
        echo = rng.choice((0.0, 0.0, 0.2, 0.6, 1.5))
        kind = domain if domain in ("light", "cover", "fan", "climate") else None
        if domain == "light":
            modes = rng.choice(LIGHT_MODES_V2)
            kw: dict[str, Any] = {
                "on": rng.random() < 0.8,
                "brightness": rng.choice((1, 30, 128, 254, 255)),
                "color_modes": list(modes),
                "transition_supported": rng.random() < 0.9,
            }
            if "color_temp" in modes:
                low, high = rng.choice(((2000, 6500), (2200, 4000), (2700, 6500)))
                kw.update(
                    min_kelvin=low,
                    max_kelvin=high,
                    color_temp_kelvin=rng.randint(low, high),
                    kelvin_in_mireds=rng.random() < 0.5,
                )
            if "hs" in modes or "rgb" in modes:
                kw["hs_color"] = [
                    rng.choice((0.0, 30.0, 200.0, 359.0)),
                    rng.choice((40.0, 100.0)),
                ]
            if rng.random() < 0.15 and modes == ["brightness"]:
                kind = "group_light"
                kw = {"brightness": kw["brightness"], "echo_delay": 0.6}
            else:
                kw["echo_delay"] = echo
        elif domain == "cover":
            kw = {
                "position": rng.choice((0, 37, 50, 100)),
                "travel_seconds": rng.choice((0.0, 0.0, 4.0, 15.0)),
                "echo_delay": echo,
            }
        elif domain == "fan":
            kw = {
                "on": rng.random() < 0.7,
                "percentage": rng.choice((1, 33, 50, 100)),
                "speed_count": rng.choice((100, 3, 4, 6)),
                "echo_delay": echo,
            }
        elif domain == "media_player":
            kind = "media_player"
            kw = {
                "volume": rng.choice((0.0, 0.3, 1.0)),
                "volume_steps": rng.choice((None, 100, 30, 15)),
                "echo_delay": echo,
            }
        elif domain == "climate":
            low, high, step = rng.choice(CLIMATE_RANGES)
            kw = {
                "min_temp": low,
                "max_temp": high,
                "target_temp_step": step,
                "temperature": rng.choice((low, (low + high) / 2, high)),
                "rounds_to_step": rng.random() < 0.5,
                "echo_delay": echo,
            }
        else:  # number / input_number
            kind = "number"
            low, high, step = rng.choice(NUMBER_RANGES)
            kw = {
                "minimum": low,
                "maximum": high,
                "step": step,
                "value": rng.choice((low, (low + high) / 2, high)),
                "rounds_to_step": rng.random() < 0.3,
                "echo_delay": echo,
            }
        kw = {k: v for k, v in kw.items() if v is not None}
        self.session.add_target(kind or domain, entity, **kw)
        self.kinds[entity] = kind or domain
        self.options[entity] = kw
        return entity

    def outside_state(self, entity: str) -> dict[str, Any]:
        """Plausible fields for an outside change of this target."""
        rng, kind, kw = self.rng, self.kinds[entity], self.options[entity]
        if kind in ("light", "group_light"):
            choice = rng.choice(("brightness", "on", "colour"))
            if choice == "on":
                return {"on": rng.random() < 0.5}
            modes = kw.get("color_modes", ["brightness"])
            if choice == "colour" and "color_temp" in modes:
                return {"color_temp_kelvin": rng.randint(2000, 6500)}
            if choice == "colour" and ("hs" in modes or "rgb" in modes):
                return {"hs_color": [float(rng.randint(0, 359)), 80.0]}
            return {"on": True, "brightness": rng.randint(1, 255)}
        if kind == "cover":
            return {"position": rng.randint(0, 100)}
        if kind == "fan":
            if rng.random() < 0.2:
                return {"on": False}
            return {"on": True, "percentage": rng.randint(1, 100)}
        if kind == "media_player":
            return {"volume_level": round(rng.random(), 2)}
        if kind == "climate":
            low, high = kw["min_temp"], kw["max_temp"]
            return {"temperature": round(rng.uniform(low, high), 1)}
        low, high = kw["minimum"], kw["maximum"]
        return {"value": round(rng.uniform(low, high), 1)}


def _valid(data: dict[str, Any], **address: Any) -> dict[str, Any]:
    """The binding as the config flow stores it; a refused press becomes "none"."""
    normalized, errors = validate_binding_data(data, **address)
    if errors:
        data = {**data, "click_action": "none"}
        normalized, errors = validate_binding_data(data, **address)
    if normalized is None:
        raise RuntimeError(f"the v2 generator built an invalid binding: {errors}")
    return normalized


def _wheel_binding(
    rng: random.Random, world: _World, node: int, channel: int
) -> dict[str, Any]:
    mode = rng.choice(MODES)
    domain = MODE_DOMAIN[mode]
    if domain == "number" and rng.random() < 0.5:
        domain = "input_number"
    target: str | list[str] = world.pick(domain)
    if mode in MULTI_TARGET_MODES and rng.random() < 0.3:
        group = [target]
        for _ in range(rng.randint(1, 2)):
            group.append(world.pick("light", fresh=0.6))
        members = [e for e in dict.fromkeys(group) if world.kinds[e] == "light"]
        if len(members) > 1:
            target = members
    data = {
        "target": target,
        "mode": mode,
        "step": rng.choice((1, 3, 5, 10, 25)),
        "step_curve": rng.choice(("linear", "perceptual")),
        "acceleration": rng.choice((0, 0, 50, 100)),
        "min_brightness": rng.choice((0, 1, 1, 10)),
        "max_brightness": rng.choice((100, 100, 80)),
        "transition": rng.choice((0.0, 0.0, 0.5, 1.0)),
        "click_action": rng.choice(CLICKS_V2),
        "button_response": rng.choice(RESPONSES),
    }
    return _valid(data, node_id=node, channel=channel)


def _pair_binding(
    rng: random.Random, world: _World, node: int, endpoint: int
) -> dict[str, Any]:
    domain = rng.choice(("light", "light", "fan", "media_player", "climate", "cover"))
    target = world.pick(domain)
    data = {
        "click_action": rng.choice(CLICKS_V2[:-1]),
        "click_target": target,
        "button_response": rng.choice(RESPONSES),
        "hold_action": rng.choice(("none", "toggle")),
    }
    if data["hold_action"] == "toggle":
        data["hold_target"] = target
    return _valid(data, node_id=node, endpoint=endpoint)


def _generate_v2(seed: int, options: Options) -> dict[str, Any]:
    rng = random.Random(f"{V2_NAMESPACE}:{seed}")
    faults, outage = _faults(rng) if options.faults else ([], False)
    session = LabSession(
        id=f"fuzz2-{seed}", seed=seed, assumptions=Assumptions(faults=faults)
    )
    world = _World(rng, session)
    handles = []
    wheels = rng.randint(1, 2) if options.wheel else 0
    pairs = rng.randint(0 if wheels else 1, 2) if options.pair else 0
    for index, node in enumerate(WHEELS_V2[:wheels]):
        handles.append(session.add_e2490(f"wheel{index}", node))
        for channel in sorted(rng.sample((1, 2, 3), rng.randint(1, 3))):
            session.add_binding(_wheel_binding(rng, world, node, channel))
    for index, node in enumerate(PAIRS_V2[:pairs]):
        handles.append(session.add_e2489(f"pair{index}", node))
        for endpoint in sorted(rng.sample((1, 2), rng.randint(1, 2))):
            session.add_binding(_pair_binding(rng, world, node, endpoint))
    if not handles:
        raise ValueError("Options with neither wheel nor pair generate nothing")
    _gestures(rng, handles, options)
    horizon = max(h.cursor for h in handles) + 600
    for at in sorted(rng.randint(3, horizon) for _ in range(rng.choice((0, 1, 2, 3)))):
        entity = rng.choice(list(world.kinds))
        session.external_change(
            entity,
            world.outside_state(entity),
            at=at,
            stale_echoes=rng.choice(("drop", "drop", "deliver")),
        )
    _outages(session, faults)
    recording = session.recording()
    recording.pop("end_tick", None)
    recording["fuzz"] = {"seed": seed, "faults": options.faults, "version": 2}
    if options.extras:
        _extras(recording, seed, options.faults)
    if options.effects:
        _for_effects(recording)
    return recording


# Switch.CurrentPosition is attribute 1. The integration follows attribute 0
# (known_issues.SUSPECTED_CURRENT_POSITION), so these reports reach only its
# "irrelevant" path, which is what a real device would cause today.
SWITCH_POSITION = "{}/59/1"
BATTERY = "0/47/12"  # PowerSource.BatPercentRemaining: an attribute the hint ignores
E2489_ENDPOINT = {"ep1": 1, "ep2": 2}
# Lab MODEL of a corrupt event: counts no known firmware path sends (0 is the
# Matter 1.6 overflow sentinel; -1 and 300 do not fit a uint8; None leaves it out).
MALFORMED_COUNTS = (0, -1, 300, None)


def _extras(recording: dict[str, Any], seed: int, faults: bool) -> None:
    """``Options.extras``: what reaches the attribute hint, the availability paths,
    the hold ramp and (with faults) the count validation. Ops only ever join; the
    base recording's ops, targets and gestures stay as they were."""
    rng = random.Random(f"{V2_NAMESPACE}/extras:{seed}")
    ops = recording["ops"]
    models = {d["name"]: d["model"] for d in recording["devices"]}
    added: list[dict[str, Any]] = []
    presses: dict[str, dict[str, Any]] = {}
    for op in ops:
        group = str(op.get("group", ""))
        if op["op"] != "button" or models[op["device"]] != "E2489":
            continue
        if op["pressed"]:
            presses[group] = op
            continue
        start = presses.pop(group, None)
        if start is None or rng.random() >= 0.3:
            continue
        # A real switch reports pressed, then released; the report travels apart
        # from the events, so it may land before or after ShortRelease.
        path = SWITCH_POSITION.format(E2489_ENDPOINT[op["line"]])
        up = start["at"] + rng.choice((1, 10, 30))
        if up < op["at"]:
            added.append(_attr(start["device"], path, 1, up))
        added.append(_attr(op["device"], path, 0, op["at"] + rng.choice((0, 5, 40))))
    for name, model in models.items():
        if rng.random() < 0.3:
            starts = [op["at"] for op in ops if op.get("device") == name] or [3]
            # shortcut: the tick can fall inside a hold (released while pressed);
            # harmless while the integration ignores attribute 1, draw an idle tick
            # once it follows it (that changes every v2 seed).
            at = max(rng.choice(starts) - 1, 0)
            endpoint = rng.choice((1, 2) if model == "E2489" else range(1, 10))
            added.append(_attr(name, SWITCH_POSITION.format(endpoint), 0, at))
        if rng.random() < 0.2:
            added.append(
                _attr(name, BATTERY, rng.randint(0, 200), rng.randint(3, 3000))
            )
        if rng.random() < 0.2:  # a subscription priming report: NumberOfPositions
            added.append(_attr(name, "1/59/0", 2, rng.randint(3, 3000)))
    entities = [t["entity_id"] for t in recording["targets"]]
    if entities and rng.random() < 0.35:
        horizon = max([op["at"] for op in ops] or [3]) + 600
        entity, gone = rng.choice(entities), rng.randint(3, horizon)
        added.append(_availability(entity, False, gone))
        if rng.random() < 0.8:  # sometimes it stays away
            added.append(
                _availability(entity, True, gone + rng.choice((300, 1500, 4000)))
            )
    recording["ops"] = sorted([*ops, *added], key=lambda op: op["at"])
    recording["bindings"] = [_maybe_ramp(rng, b) for b in recording["bindings"]]
    if faults and rng.random() < 0.5:
        recording["assumptions"]["faults"].append(
            {
                "kind": "malformed",
                "event": rng.choice(("multi_press_ongoing", "multi_press_complete")),
                "count": rng.choice(MALFORMED_COUNTS),
                "nth": rng.randint(1, 3),
            }
        )
    recording["schema"] = schema_for(recording)


def _attr(device: str, path: str, value: int, at: int) -> dict[str, Any]:
    return {"at": at, "op": "attribute", "device": device, "path": path, "value": value}


def _availability(entity: str, available: bool, at: int) -> dict[str, Any]:
    return {"at": at, "op": "availability", "target": entity, "available": available}


def _maybe_ramp(rng: random.Random, binding: dict[str, Any]) -> dict[str, Any]:
    """Sometimes a hold that ramps a light (on a pair, or the wheel's centre)."""
    if rng.random() >= 0.35:
        return binding
    data = dict(binding)
    if "channel" in data:
        target = data.get("target")
        if data.get("mode") != MODE_BRIGHTNESS or not isinstance(target, str):
            return binding
        data["hold_action"] = "ramp"
        address = {"channel": data["channel"]}
    else:
        target = data.get("click_target")
        if not str(target).startswith("light."):
            return binding
        data.update(hold_action="ramp", hold_target=target)
        address = {"endpoint": data["endpoint"]}
    normalized, errors = validate_binding_data(data, node_id=data["node_id"], **address)
    return binding if errors or normalized is None else normalized


def _for_effects(recording: dict[str, Any]) -> None:
    """``Options.effects``: neutralise what the effect oracles cannot judge.

    A ``cover_tilt`` wheel is judged as ``cover_position``: the lab model has no
    tilt, so a tilt is covered only by the production binding tests.
    """
    recording["fuzz"]["effects"] = True
    for target in recording["targets"]:
        if target["type"] != "group_light":
            target["echo_delay"] = 0.0
        if target["type"] == "cover":
            target["travel_seconds"] = 0.0
    recording["ops"] = [
        op
        for op in recording["ops"]
        if op["op"] not in ("external_change", "availability")
    ]
    bindings = []
    for binding in recording["bindings"]:
        data = dict(binding)
        if "channel" in data:
            data.update(acceleration=0.0, step_curve="linear", transition=0.0)
            # The lab cover has a position only: the effect oracles cannot judge
            # a tilt, so the campaign judges the position of that cover instead.
            if data.get("mode") == MODE_COVER_TILT:
                data["mode"] = MODE_COVER
            if data.get("ramp_mode") == MODE_COVER_TILT:
                data["ramp_mode"] = MODE_COVER
            address = {"channel": data["channel"]}
        else:
            if data.get("hold_action") == "toggle" and str(
                data.get("hold_target")
            ).startswith("light."):
                data["hold_action"] = "ramp"
            address = {"endpoint": data["endpoint"]}
        bindings.append(_valid(data, node_id=data["node_id"], **address))
    recording["bindings"] = bindings


def judge(recording: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, str]]:
    """``evaluate`` plus the status of every expectation (held, violated,
    not_applicable), so a campaign can say how much it actually judged."""
    try:
        report = run(recording, invariants=FUZZ_INVARIANTS)
    except (InvalidRecording, FirmwareProfileError) as err:
        return {"kind": "refused", "detail": str(err)}, {}
    except BudgetExceeded as err:
        return {"kind": "budget", "detail": str(err)}, {}
    if report.verdict == "unsettled":
        return {"kind": "unsettled"}, {}
    statuses = {e["name"]: status(e) for e in report.expectations}
    violated = sorted(n for n, s in statuses.items() if s == "violated")
    if not violated:
        return None, statuses
    details = {e["name"]: e.get("detail") for e in report.expectations}
    details = {n: details[n] for n in violated}
    return {
        "kind": "violated",
        "violated": violated,
        "digest": report.digest,
        # what was wrong, not the whole run: the fuzz baseline compares this
        "detail": sha256_of(details)[:16],
        "details": details,
    }, statuses


def evaluate(recording: dict[str, Any]) -> dict[str, Any] | None:
    """Run a recording; return ``{violated, digest}`` or None if nothing is wrong.

    A recording the lab or a firmware model refuses, or one that does not settle, is
    *not* a finding of the integration: it is returned with ``kind`` set so a caller
    can count it. It is judged by ``FUZZ_INVARIANTS`` (extended + effect oracles).
    """
    return judge(recording)[0]


def _tally(counts: dict[str, dict[str, Any]], name: str, state: str) -> None:
    row = counts.setdefault(name, {"held": 0, "violated": 0, "not_applicable": 0})
    row[state] = row.get(state, 0) + 1  # a metamorphic variant may also be not_run


def fuzz(
    first_seed: int,
    count: int,
    options: Options | None = None,
    *,
    metamorphic: bool = False,
) -> dict[str, Any]:
    """Run ``count`` seeds from ``first_seed``; findings are keyed by violated set.

    ``judged`` counts, per expectation, the runs that held it, violated it, or did
    not meet its preconditions (``not_applicable``). With ``metamorphic`` every
    seed is also run through the relations of ``metamorphic.py``, counted alike.
    """
    from . import metamorphic as relations  # noqa: PLC0415 (it imports this module)

    options = options or Options()
    findings: dict[str, list[int]] = {}
    other = {"refused": 0, "budget": 0, "unsettled": 0}
    judged: dict[str, dict[str, Any]] = {}
    related: dict[str, dict[str, Any]] = {}
    violations: dict[str, dict[str, Any]] = {}
    for seed in range(first_seed, first_seed + count):
        recording = generate(seed, options)
        result, statuses = judge(recording)
        for name, state in statuses.items():
            _tally(judged, name, state)
        if metamorphic and (result is None or result["kind"] == "violated"):
            for name, outcome in relations.check(recording)["relations"].items():
                _tally(related, name, outcome["status"])
                if outcome["status"] == "violated":
                    related[name].setdefault("seeds", []).append(seed)
        if result is None:
            continue
        if result["kind"] != "violated":
            other[result["kind"]] += 1
            continue
        findings.setdefault("+".join(result["violated"]), []).append(seed)
        violations[str(seed)] = {
            "violated": result["violated"],
            "detail": result["detail"],
        }
    out = {
        "schema": SCHEMA,
        "hardware_claim": "none",
        "first_seed": first_seed,
        "count": count,
        "options": options.__dict__,
        "findings": {
            k: {"seeds": v, "count": len(v)} for k, v in sorted(findings.items())
        },
        "violations": violations,  # per violating seed, what the baseline compares
        "not_a_finding": other,
        "judged": dict(sorted(judged.items())),
    }
    if metamorphic:
        out["metamorphic"] = dict(sorted(related.items()))
    return out
