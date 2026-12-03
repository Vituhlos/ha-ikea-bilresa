"""AL-03 WP-B: effect oracles and metamorphic relations.

Every oracle is shown three ways: it holds on a plain run, it says
``not_applicable`` (never a silent pass) where its preconditions fail, and it
flags a deliberately broken integration. The breakage is a ``monkeypatch`` of the
production code for the one test, never an edit: the mutant must be killed, or
the oracle proves nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.ikea_bilresa import binding as binding_module
from custom_components.ikea_bilresa.binding import LightBinding
from tests.lab.agentlab import __main__ as cli
from tests.lab.agentlab import metamorphic, oracles
from tests.lab.agentlab.fuzz import Options, fuzz, generate
from tests.lab.agentlab.oracles import EFFECT_INVARIANTS, FUZZ_INVARIANTS, status
from tests.lab.agentlab.session import LabSession
from tests.lab.catalog import covers

Build = Callable[[LabSession], None]


def _outcome(build: Build, name: str) -> dict[str, Any]:
    with LabSession(id=f"oracle-{name}") as session:
        build(session)
        session.settle()
        return session.report(invariants=(name,)).expectation(name)


def _wheel_binding(target: Any, mode: str, **extra: Any) -> dict[str, Any]:
    return {
        "node_id": "14",
        "channel": "1",
        "target": target,
        "mode": mode,
        "step": 3,
        "step_curve": "linear",
        "acceleration": 0,
        "transition": 0.0,
        "click_action": "none",
        **extra,
    }


def number_wheel(
    *, value: float = 50.0, impulses: int = 4, echo: float = 0.0, **extra: Any
) -> Build:
    """A wheel turning a 0..100 number up: linear, 3 % a notch."""

    def build(session: LabSession) -> None:
        wheel = session.add_e2490("wheel", 14)
        session.add_target(
            "number",
            "number.n",
            minimum=0.0,
            maximum=100.0,
            step=1.0,
            value=value,
            echo_delay=echo,
        )
        session.add_binding(_wheel_binding("number.n", "number", **extra))
        wheel.rotate(0, impulses, at=3)

    return build


def light_wheel(
    *, brightness: int = 128, impulses: int = 3, direction: int = 0, **extra: Any
) -> Build:
    def build(session: LabSession) -> None:
        wheel = session.add_e2490("wheel", 14)
        session.add_target("light", "light.l", on=True, brightness=brightness)
        session.add_binding(_wheel_binding("light.l", "brightness", **extra))
        wheel.rotate(direction, impulses, at=3)

    return build


def pair_clicks(
    *, target_kind: str = "light", response: str = "multi_press", clicks: int = 3
) -> Build:
    """An E2489 button pressing a target once, ``clicks`` times, far apart."""

    def build(session: LabSession) -> None:
        pair = session.add_e2489("pair", 9001)
        entity = f"{target_kind}.t"
        kwargs = {
            "light": {"on": True, "brightness": 100},
            "number": {"minimum": 0.0, "maximum": 10.0, "step": 1.0, "value": 5.0},
            "cover": {"position": 0},
        }[target_kind]
        session.add_target(target_kind, entity, **kwargs)
        session.add_binding(
            {
                "node_id": "9001",
                "endpoint": "1",
                "click_action": "toggle",
                "click_target": entity,
                "button_response": response,
                "hold_action": "none",
            }
        )
        for k in range(clicks):
            pair.click("ep1", at=3 + 2000 * k)

    return build


def _held(outcome: dict[str, Any]) -> None:
    assert status(outcome) == "held", outcome


def _not_applicable(outcome: dict[str, Any], why: str) -> None:
    assert status(outcome) == "not_applicable", outcome
    assert why in str(outcome["detail"]), outcome["detail"]


def _killed(outcome: dict[str, Any]) -> None:
    assert status(outcome) == "violated", outcome
    assert outcome["detail"]["bad"]


# -- mutants: one wrong copy of an integration function each --------------------


def flip_direction(monkeypatch: pytest.MonkeyPatch) -> None:
    original = LightBinding._delta
    monkeypatch.setattr(
        LightBinding,
        "_delta",
        staticmethod(lambda step, span, n, up: original(step, span, n, not up)),
    )


def double_step(monkeypatch: pytest.MonkeyPatch, *, only_up: bool = False) -> None:
    original = LightBinding._delta

    def delta(step: float, span: float, n: int, up: bool) -> float:
        factor = 2 if up or not only_up else 1
        return factor * original(step, span, n, up)

    monkeypatch.setattr(LightBinding, "_delta", staticmethod(delta))


# -- effect_in_range ---------------------------------------------------------------


def test_in_range_holds_not_applicable_and_kills(monkeypatch) -> None:
    _held(_outcome(number_wheel(), "effect_in_range"))
    _not_applicable(_outcome(pair_clicks(), "effect_in_range"), "no value call")
    # mutant: the brightness limits computed 40 units too high
    original = binding_module._pct_to_units
    monkeypatch.setattr(binding_module, "_pct_to_units", lambda p: original(p) + 40)
    _killed(_outcome(light_wheel(brightness=250), "effect_in_range"))


# -- effect_monotone ---------------------------------------------------------------


def test_monotone_holds_not_applicable_and_kills(monkeypatch) -> None:
    held = _outcome(number_wheel(), "effect_monotone")
    _held(held)
    assert held["detail"]["judged"] >= 1
    _not_applicable(_outcome(number_wheel(echo=0.6), "effect_monotone"), "echo")
    # the light starts above its 80 % limit: an up notch clamps it down, by design
    _not_applicable(
        _outcome(light_wheel(brightness=255, max_brightness=80), "effect_monotone"),
        "limit",
    )
    flip_direction(monkeypatch)
    _killed(_outcome(number_wheel(), "effect_monotone"))


# -- effect_net_movement -----------------------------------------------------------


def test_net_movement_holds_against_the_linear_reference() -> None:
    outcome = _outcome(number_wheel(), "effect_net_movement")
    _held(outcome)
    (row,) = outcome["detail"]["judged"]
    assert row["net_notches"] == 4 and row["expected"] == 62.0 and row["final"] == 62.0


@pytest.mark.parametrize(
    ("build", "why"),
    [
        (number_wheel(acceleration=50), "acceleration"),
        (light_wheel(step_curve="perceptual"), "perceptual"),
        (number_wheel(value=95.0), "limit"),
        (number_wheel(echo=0.6), "echo"),
    ],
    ids=["acceleration", "perceptual", "clamp", "echo"],
)
def test_net_movement_does_not_judge_what_is_not_linear(build: Build, why: str) -> None:
    _not_applicable(_outcome(build, "effect_net_movement"), why)


@covers(
    "conf:mode",
    "mode:color_temp",
    "mode:color",
    "mode:cover_position",
    "mode:fan_speed",
)
@pytest.mark.parametrize(
    ("kind", "state", "mode"),
    [
        (
            "light",
            {"color_modes": ["color_temp"], "color_temp_kelvin": 4000},
            "color_temp",
        ),
        ("light", {"color_modes": ["hs"], "hs_color": [100.0, 80.0]}, "color"),
        ("cover", {"position": 50}, "cover_position"),
        ("fan", {"percentage": 50}, "fan_speed"),
    ],
    ids=["color_temp", "color", "cover_position", "fan_speed"],
)
def test_the_other_scroll_modes_move_their_target_by_the_linear_reference(
    kind: str, state: dict[str, Any], mode: str
) -> None:
    """Three notches up through the production binding land where the linear
    reference of ``effect_net_movement`` says, and the value moved."""

    def build(session: LabSession) -> None:
        wheel = session.add_e2490("wheel", 14)
        session.add_target(kind, f"{kind}.t", **state)
        session.add_binding(_wheel_binding(f"{kind}.t", mode))
        wheel.rotate(0, 3, at=3)

    outcome = _outcome(build, "effect_net_movement")
    _held(outcome)
    (row,) = outcome["detail"]["judged"]
    assert row["net_notches"] == 3 and row["final"] == row["expected"]
    assert row["final"] != row["start"], row


def test_net_movement_kills_a_doubled_step(monkeypatch) -> None:
    double_step(monkeypatch)
    _killed(_outcome(number_wheel(), "effect_net_movement"))


# -- effect_attribution ------------------------------------------------------------


def two_channels(session: LabSession) -> None:
    wheel = session.add_e2490("wheel", 14)
    for name, channel in (("number.a", "1"), ("number.b", "2")):
        session.add_target(
            "number", name, minimum=0.0, maximum=100.0, step=1.0, value=50.0
        )
        session.add_binding(_wheel_binding(name, "number", channel=channel))
    wheel.rotate(0, 3, at=3)


def test_attribution_holds_not_applicable_and_kills(monkeypatch) -> None:
    _held(_outcome(two_channels, "effect_attribution"))

    def idle(session: LabSession) -> None:
        session.add_e2490("wheel", 14)
        session.add_target("light", "light.l")

    _not_applicable(_outcome(idle, "effect_attribution"), "no call")
    # mutant: each binding listens on the other channel's signal
    original = binding_module.signal_channel
    swap = {1: 2, 2: 1}
    monkeypatch.setattr(
        binding_module,
        "signal_channel",
        lambda node, channel: original(node, swap.get(channel, channel)),
    )
    _killed(_outcome(two_channels, "effect_attribution"))


# -- press_supported ---------------------------------------------------------------


def test_press_supported_holds_not_applicable_and_kills(monkeypatch) -> None:
    _held(_outcome(pair_clicks(), "press_supported"))
    _not_applicable(_outcome(number_wheel(), "press_supported"), "no press call")
    # mutant: a cover's toggle sent as homeassistant.turn_on (a no-op on a cover)
    monkeypatch.setattr(
        binding_module,
        "gesture_call",
        lambda target, action, attributes=None: ("homeassistant", "turn_on", {}),
    )
    _killed(_outcome(pair_clicks(target_kind="cover", clicks=1), "press_supported"))


def test_press_supported_shows_the_known_switch_verbs_on_a_number() -> None:
    """Integration observation (WP-A, gesture_verbs.py:161-187): toggle/on/off are
    accepted for a number target and sent as ``homeassistant.toggle``, which core
    (and the lab) carry out as a no-op. A defect candidate, not a lab artefact."""
    outcome = _outcome(pair_clicks(target_kind="number", clicks=1), "press_supported")
    _killed(outcome)
    assert outcome["detail"]["bad"] == [
        {"entity": "number.t", "service": "homeassistant.toggle"}
    ]


# -- toggle_parity -----------------------------------------------------------------


@covers("response:multi_press")
def test_toggle_parity_holds_not_applicable_and_kills(monkeypatch) -> None:
    _held(_outcome(pair_clicks(), "toggle_parity"))
    _not_applicable(_outcome(pair_clicks(response="fast"), "toggle_parity"), "fast")
    _not_applicable(
        _outcome(pair_clicks(target_kind="number"), "toggle_parity"), "no on/off"
    )
    # mutant: a single press carried out twice
    original = LightBinding._single_press
    monkeypatch.setattr(
        LightBinding, "_single_press", lambda self: (original(self), original(self))
    )
    _killed(_outcome(pair_clicks(), "toggle_parity"))


# -- ramp_stops_on_release ---------------------------------------------------------


def ramp(session: LabSession) -> None:
    pair = session.add_e2489("pair", 9001)
    session.add_target("light", "light.r", on=True, brightness=60)
    session.add_binding(
        {
            "node_id": "9001",
            "endpoint": "1",
            "click_action": "none",
            "hold_action": "ramp",
            "hold_target": "light.r",
            "button_response": "multi_press",
        }
    )
    pair.press("ep1", at=3, hold=1200)


def test_ramp_stops_holds_not_applicable_and_kills(monkeypatch) -> None:
    outcome = _outcome(ramp, "ramp_stops_on_release")
    _held(outcome)
    assert outcome["detail"]["releases"] == 1
    _not_applicable(
        _outcome(pair_clicks(), "ramp_stops_on_release"), "no binding ramps"
    )
    # mutant: the release no longer stops the ramp
    original = LightBinding._stop_ramp

    def stop(self: LightBinding, *, change_direction: bool) -> None:
        if not change_direction:
            original(self, change_direction=False)

    monkeypatch.setattr(LightBinding, "_stop_ramp", stop)
    _killed(_outcome(ramp, "ramp_stops_on_release"))


# -- call_rate_bounded -------------------------------------------------------------


def test_call_rate_holds_not_applicable_and_kills(monkeypatch) -> None:
    _held(_outcome(number_wheel(impulses=9), "call_rate_bounded"))
    _not_applicable(
        _outcome(number_wheel(impulses=1), "call_rate_bounded"), "two value calls"
    )
    # mutant: every value call dispatched four times
    original = LightBinding._dispatch_call

    def burst(self: LightBinding, *args: Any, **kwargs: Any) -> None:
        for _ in range(4):
            original(self, *args, **kwargs)

    monkeypatch.setattr(LightBinding, "_dispatch_call", burst)
    _killed(_outcome(number_wheel(impulses=9), "call_rate_bounded"))


@pytest.mark.parametrize(
    ("calls", "movers", "applicable", "held"),
    [
        (6, 2, True, True),  # within one binding's limit, so every binding is
        (7, 2, False, True),  # one binding may be over its limit: cannot be told
        (13, 2, True, False),  # over the summed bound
        (7, 1, True, False),
    ],
)
def test_call_rate_never_passes_what_it_cannot_attribute(
    calls: int, movers: int, applicable: bool, held: bool, monkeypatch
) -> None:
    events = [SimpleNamespace(value_call=True, t=i * 0.01) for i in range(calls)]
    world = SimpleNamespace(
        events={"light.l": events}, movers=lambda _entity: [None] * movers
    )
    monkeypatch.setattr(oracles, "world_of", lambda _session: world)
    outcome = oracles._call_rate(None)
    assert (outcome["applicable"], outcome["held"]) == (applicable, held)


# -- multi_target_aligned ----------------------------------------------------------


def multi(outside: bool = False) -> Build:
    def build(session: LabSession) -> None:
        wheel = session.add_e2490("wheel", 14)
        session.add_target("light", "light.m1", on=True, brightness=50)
        session.add_target("light", "light.m2", on=True, brightness=200)
        session.add_binding(_wheel_binding(["light.m1", "light.m2"], "brightness"))
        wheel.rotate(0, 2, at=3)
        if outside:
            session.external_change("light.m2", {"brightness": 10}, at=4000)

    return build


def test_multi_aligned_holds_not_applicable_and_kills(monkeypatch) -> None:
    _held(_outcome(multi(), "multi_target_aligned"))
    _not_applicable(_outcome(multi(outside=True), "multi_target_aligned"), "outside")
    # mutant: only the first light of the binding is commanded
    monkeypatch.setattr(
        LightBinding, "_available_targets", lambda self: [self._targets[0]]
    )
    _killed(_outcome(multi(), "multi_target_aligned"))


# -- metamorphic relations ---------------------------------------------------------


def _recording(build: Build) -> dict[str, Any]:
    session = LabSession(id="mm")
    build(session)
    recording = session.recording()
    recording.pop("end_tick", None)
    return recording


def turns(*, accel: int = 0, rounds: bool = False) -> Build:
    """Up 6 notches, then (far apart) down 2 on a number, for every relation."""

    def build(session: LabSession) -> None:
        wheel = session.add_e2490("wheel", 14)
        session.add_target(
            "number",
            "number.n",
            minimum=0.0,
            maximum=100.0,
            step=1.0,
            value=40.0,
            rounds_to_step=rounds,
        )
        session.add_binding(_wheel_binding("number.n", "number", acceleration=accel))
        wheel.rotate(0, 6, at=3)
        wheel.rotate(1, 2, at=6000)

    return build


def _relations(build: Build) -> dict[str, dict[str, Any]]:
    return metamorphic.check(_recording(build))["relations"]


def test_every_relation_holds_on_a_plain_run() -> None:
    relations = _relations(turns())
    assert {k: v["status"] for k, v in relations.items()} == dict.fromkeys(
        metamorphic.RELATIONS, "held"
    ), relations
    names = [v.name for v in metamorphic.variants(_recording(turns()))]
    assert names == list(metamorphic.RELATIONS)


def test_split_and_mirror_do_not_judge_acceleration() -> None:
    relations = _relations(turns(accel=50))
    for name in ("split", "mirror"):
        assert relations[name] == {
            "status": "not_applicable",
            "detail": {"reason": "acceleration"},
        }
    assert relations["rename"]["status"] == relations["shift"]["status"] == "held"


def test_split_kills_a_per_call_offset(monkeypatch) -> None:
    original = LightBinding._delta
    monkeypatch.setattr(
        LightBinding,
        "_delta",
        staticmethod(lambda s, span, n, up: original(s, span, n, up) + 5),
    )
    assert _relations(turns())["split"]["status"] == "violated"


def test_mirror_kills_an_asymmetric_step(monkeypatch) -> None:
    double_step(monkeypatch, only_up=True)
    assert _relations(turns())["mirror"]["status"] == "violated"


def test_tick_kills_a_step_that_depends_on_the_clock(monkeypatch) -> None:
    original = LightBinding._delta

    def delta(step: float, span: float, n: int, up: bool) -> float:
        seconds = binding_module.time.monotonic()  # the lab's fake clock
        return original(step, span, n, up) * (1 + int(seconds) % 3)

    monkeypatch.setattr(LightBinding, "_delta", staticmethod(delta))
    assert _relations(turns())["tick"]["status"] == "violated"


def test_rename_kills_a_binding_that_reads_its_entity_name(monkeypatch) -> None:
    original = LightBinding._rotate_number

    def rotate(self: LightBinding, notches: int, up: bool) -> bool:
        # the mutant: the entity's name changes how far it moves
        return original(self, notches + self._target.endswith("_mm"), up)

    monkeypatch.setattr(LightBinding, "_rotate_number", rotate)
    assert _relations(turns())["rename"]["status"] == "violated"


# -- fuzz, report and CLI wiring ---------------------------------------------------


def test_reports_count_what_they_judged() -> None:
    with LabSession(id="judged") as session:
        number_wheel()(session)
        session.settle()
        report = session.report(invariants=FUZZ_INVARIANTS)
    judged = report.data["judged"]
    assert sum(judged.values()) == len(FUZZ_INVARIANTS)
    assert judged["not_applicable"] == len(report.data["not_applicable"]) > 0
    assert "ramp_stops_on_release" in report.data["not_applicable"]


@pytest.mark.slow
def test_a_campaign_counts_applicability_and_runs_relations() -> None:
    result = fuzz(0, 3, Options(version=2), metamorphic=True)
    assert set(result["judged"]) == set(FUZZ_INVARIANTS)
    for row in result["judged"].values():
        assert row["held"] + row["violated"] + row["not_applicable"] == 3
    assert set(result["metamorphic"]) == set(metamorphic.RELATIONS)


def test_effects_option_keeps_the_seed_and_removes_what_cannot_be_judged() -> None:
    plain, effects = (
        generate(5, Options(version=2)),
        generate(5, Options(version=2, effects=True)),
    )
    removed = ("external_change", "availability")
    assert [o["at"] for o in plain["ops"] if o["op"] not in removed] == [
        o["at"] for o in effects["ops"]
    ]
    assert all(
        t.get("echo_delay", 0.0) == 0.0
        for t in effects["targets"]
        if t["type"] != "group_light"
    )
    wheels = [b for b in effects["bindings"] if "channel" in b]
    assert wheels and all(
        b["acceleration"] == 0 and b["step_curve"] == "linear" for b in wheels
    )


def test_describe_lists_the_effect_oracles_and_relations() -> None:
    described = cli.describe()
    assert described["effect_invariants"] == list(EFFECT_INVARIANTS)
    assert described["metamorphic_relations"] == list(metamorphic.RELATIONS)
    names = {i["name"] for i in described["invariants"]}
    assert set(EFFECT_INVARIANTS) <= names
