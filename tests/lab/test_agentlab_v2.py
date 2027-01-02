"""AL-03: recording v2 (every scroll mode, outside changes, attribute reports) and
the v2 generator. v1 recordings and v1 seeds stay exactly what they were."""

from __future__ import annotations

import pytest

from custom_components.ikea_bilresa.binding_config import validate_binding_data
from custom_components.ikea_bilresa.const import MODES
from tests.lab.agentlab.fuzz import (
    Options,
    _for_effects,
    evaluate,
    fuzz,
    generate,
    judge,
)
from tests.lab.agentlab.minimize import minimize
from tests.lab.agentlab.oracles import FUZZ_INVARIANTS
from tests.lab.agentlab.recording import (
    DEFAULT_SECONDS_PER_TICK,
    SCHEMA,
    SCHEMA_V2,
    Assumptions,
    InvalidRecording,
    canonical,
    sha256_of,
    validate,
)
from tests.lab.agentlab.session import LabSession, run

V2 = Options(version=2)
# generate(0..11) with and without faults, "code" left out, as AL-02a made them.
V1_SEEDS_SHA = "20466d83252a355972d787b126b6a9b9e051a5726fb09e5c60bb7175d11655b4"


def test_the_v1_generator_is_unchanged() -> None:
    made = [
        {k: v for k, v in generate(s, Options(faults=f)).items() if k != "code"}
        for s in range(12)
        for f in (False, True)
    ]
    for recording in made:  # the hash was taken when the default tick was 1/1024 s
        assert recording["assumptions"]["seconds_per_tick"] == DEFAULT_SECONDS_PER_TICK
        recording["assumptions"]["seconds_per_tick"] = "1/1024"
    assert sha256_of(made) == V1_SEEDS_SHA
    assert all(r["schema"] == SCHEMA for r in made)


def test_a_v1_recording_cannot_carry_v2_content() -> None:
    recording = generate(3, V2)
    assert recording["schema"] == SCHEMA_V2
    with pytest.raises(InvalidRecording, match="needs"):
        validate({**recording, "schema": SCHEMA})


def _cover_session() -> LabSession:
    session = LabSession(id="v2-cover")
    wheel = session.add_e2490("wheel", 14)
    session.add_target("cover", "cover.blind", position=50, travel_seconds=4.0)
    session.add_binding(
        {
            "node_id": 14,
            "channel": 1,
            "target": "cover.blind",
            "mode": "cover_position",
            "step": 10,
            "transition": 0.0,
        }
    )
    wheel.rotate(direction=0, impulses=3, at=3)
    session.external_change(
        "cover.blind", {"position": 10}, at=3000, stale_echoes="deliver"
    )
    wheel.rotate(direction=0, impulses=2, at=4000)
    session.attribute("wheel", "1/59/1", 0, at=6000)
    return session


def test_a_v2_session_records_and_replays_to_the_same_digest() -> None:
    with _cover_session() as session:
        session.settle()
        report = session.report()
        recording = session.recording()
    assert recording["schema"] == SCHEMA_V2
    validate(recording)
    layers = {row["layer"] for row in report.data["timeline"]}
    assert {"attribute", "target_state", "service_intent"} <= layers
    intents = [
        r["data"] for r in report.data["timeline"] if r["layer"] == "service_intent"
    ]
    assert {i["service"] for i in intents} == {"set_cover_position"}
    events = [
        r["data"]["event"]
        for r in report.data["timeline"]
        if r["layer"] == "target_state"
    ]
    assert "external" in events
    again = run(recording)
    assert again.digest == report.digest
    assert canonical(again.data["recording"]["ops"]) == canonical(recording["ops"])


def test_an_outside_change_with_unknown_fields_is_refused() -> None:
    session = LabSession(id="bad")
    session.add_target("fan", "fan.a")
    with pytest.raises(InvalidRecording):
        session.external_change("fan.a", {"volume_level": 1.0}, at=5)
    with pytest.raises(InvalidRecording):
        session.external_change("fan.nope", {"on": True}, at=5)
    with pytest.raises(InvalidRecording):
        session.external_change("fan.a", {"on": True}, at=5, stale_echoes="maybe")


def test_v2_seeds_are_deterministic_valid_and_cover_every_mode() -> None:
    assert canonical(generate(7, V2)) == canonical(generate(7, V2))
    assert canonical(generate(7, V2)) != canonical(generate(7))
    modes, kinds, multi, outside = set(), set(), 0, 0
    for seed in range(40):
        recording = generate(seed, V2)
        validate(recording)
        assert recording["fuzz"] == {"seed": seed, "faults": False, "version": 2}
        kinds |= {t["type"] for t in recording["targets"]}
        outside += sum(op["op"] == "external_change" for op in recording["ops"])
        for binding in recording["bindings"]:
            address = (
                {"channel": binding["channel"]}
                if "channel" in binding
                else {"endpoint": binding["endpoint"]}
            )
            normalized, errors = validate_binding_data(
                binding, node_id=binding["node_id"], **address
            )
            assert errors == {} and normalized == binding
            if "mode" in binding:
                modes.add(binding["mode"])
                multi += isinstance(binding["target"], list)
    assert modes == set(MODES)
    assert kinds >= {"light", "cover", "fan", "media_player", "climate", "number"}
    assert multi and outside


@pytest.mark.slow
def test_a_v2_fuzz_range_is_never_a_lab_failure_and_a_finding_minimizes() -> None:
    result = fuzz(0, 24, V2)
    assert result["not_a_finding"] == {"refused": 0, "budget": 0, "unsettled": 0}
    assert result["options"]["version"] == 2
    for name in result["findings"]:
        assert "no_rejected_intent" not in name and "no_leak" not in name
    name, finding = next(iter(result["findings"].items()))
    small = minimize(generate(finding["seeds"][0], V2), budget=60)
    assert set(name.split("+")) <= set(evaluate(small)["violated"])


def test_v2_faults_stay_valid() -> None:
    for seed in range(6):
        recording = generate(seed, Options(version=2, faults=True))
        validate(recording)
        assert recording["assumptions"]["faults"]


# -- AL-03 WP-F: availability, malformed counts, generator extras ------------------


def _dimmer_session(**kwargs: object) -> LabSession:
    session = LabSession(id="v2-available", **kwargs)  # type: ignore[arg-type]
    wheel = session.add_e2490("wheel", 14)
    session.add_target("light", "light.a", on=True, brightness=128)
    session.add_binding(
        {"node_id": 14, "channel": 1, "target": "light.a", "mode": "brightness"}
    )
    wheel.rotate(direction=0, impulses=3, at=3)
    return session


def test_an_unavailable_target_skips_calls_and_counts_as_an_outside_change() -> None:
    session = _dimmer_session()
    session.availability("light.a", False, at=2)
    session.availability("light.a", True, at=3000)
    with session:
        session.settle()
        report = session.report(invariants=FUZZ_INVARIANTS)
        recording = session.recording()
    assert recording["schema"] == SCHEMA_V2
    validate(recording)
    events = [
        r["data"]["event"]
        for r in report.data["timeline"]
        if r["layer"] == "target_state"
    ]
    assert events[0] == "unavailable" and "available" in events
    assert "requested" not in events  # the binding itself holds back, or core skips
    assert report.expectation("effect_net_movement")["applicable"] is False
    assert run(recording).digest == run(recording).digest
    with pytest.raises(InvalidRecording):
        validate({**recording, "ops": [{"at": 1, "op": "availability", "target": "x"}]})


def test_core_skips_a_call_to_an_unavailable_entity() -> None:
    session = _dimmer_session()
    with session:
        session.run_for(1)
        registry = session.lab.registry
        registry.set_available("light.a", False)
        registry.apply("light.a", "turn_on", {"brightness": 10})
        assert registry.history[-1]["event"] == "skipped_unavailable"
        assert registry.target("light.a").requested()["brightness"] == 128


def test_a_malformed_fault_rewrites_the_count_and_needs_v2() -> None:
    fault = {"kind": "malformed", "event": "multi_press_complete", "count": 0}
    with pytest.raises(InvalidRecording):
        Assumptions(faults=[{**fault, "event": "initial_press"}]).validate()
    with pytest.raises(InvalidRecording):
        Assumptions(faults=[{"kind": "drop", "count": 1}]).validate()
    session = _dimmer_session(assumptions=Assumptions(faults=[fault]))
    with session:
        session.settle()
        notes = [
            r["data"]["notes"]
            for r in session.timeline
            if r["layer"] == "delivery" and r["data"]["notes"]
        ]
        recording = session.recording()
    assert notes == [["malformed count 0"]]
    assert recording["schema"] == SCHEMA_V2


@pytest.mark.slow
def test_v2_extras_only_add_to_the_seed_and_reach_the_new_paths() -> None:
    kinds, ramps, malformed = set(), 0, 0
    for seed in range(30):
        plain = generate(seed, Options(version=2, extras=False))
        full = generate(seed, V2)
        validate(full)
        assert canonical(generate(seed, V2)) == canonical(full)
        assert [op for op in full["ops"] if op["op"] in ("ab", "button")] == [
            op for op in plain["ops"] if op["op"] in ("ab", "button")
        ]
        assert plain["targets"] == full["targets"]
        kinds |= {op["op"] for op in full["ops"]}
        ramps += sum(b.get("hold_action") == "ramp" for b in full["bindings"])
        faulty = generate(seed, Options(version=2, faults=True))
        malformed += any(
            f["kind"] == "malformed" for f in faulty["assumptions"]["faults"]
        )
    assert {"attribute", "availability"} <= kinds
    assert ramps and malformed
    effects = generate(3, Options(version=2, effects=True))
    assert not any(op["op"] == "availability" for op in effects["ops"])


def test_an_effects_campaign_never_judges_a_cover_tilt_binding() -> None:
    """The lab cover has no tilt: its effect oracles raised KeyError on one."""
    for seed in range(120):
        recording = generate(seed, Options(version=2, effects=True))
        modes = {b.get("mode") for b in recording["bindings"]}
        modes |= {b.get("ramp_mode") for b in recording["bindings"]}
        assert "cover_tilt" not in modes
        judge(recording)  # raised KeyError for a cover_tilt binding


def test_a_tilt_binding_is_judged_as_a_cover_position_by_the_effect_oracles() -> None:
    """A recording that really holds a tilt reaches the position oracles.

    This is position coverage of the remapped binding, not tilt coverage: the lab
    cover has no tilt, which only the production binding tests cover.
    """
    judged = 0
    for seed in range(60):
        recording = generate(seed, Options(version=2))
        tilted = [
            b
            for b in recording["bindings"]
            if "cover_tilt" in (b.get("mode"), b.get("ramp_mode"))
        ]
        if not tilted:
            continue
        recording["bindings"] = tilted  # judge only the remapped tilt binding
        _for_effects(recording)
        for binding in recording["bindings"]:
            assert "cover_tilt" not in (binding.get("mode"), binding.get("ramp_mode"))
        finding, statuses = judge(recording)
        assert finding is None or "effect_in_range" not in finding["violated"]
        # Evaluated, not refused or unsettled: the oracles saw a movement.
        if statuses["effect_in_range"] == statuses["effect_net_movement"] == "held":
            judged += 1
    assert judged


def test_a_leftover_press_start_is_stale_engine_state() -> None:
    session = _dimmer_session()
    with session:
        session.settle()
        assert session.report().expectation("no_stale_engine_state")["held"]
        session.lab.coordinator._engine._press_started[(14, 3)] = 0.0
        stale = session.report().expectation("no_stale_engine_state")
    assert stale["held"] is False
    assert stale["detail"]["press_started"] == ["14:3"]
