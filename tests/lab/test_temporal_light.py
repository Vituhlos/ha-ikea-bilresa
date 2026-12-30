"""Deterministic properties of the opt-in light fade."""

import pytest

from .fake_clock import FakeClock, FakeScheduler
from .service_spy import SafetyLog
from .targets import TargetRegistry, TemporalLightTarget


def test_a_new_command_continues_from_physical_brightness_during_a_fade():
    clock = FakeClock()
    scheduler = FakeScheduler(clock)
    registry = TargetRegistry(clock, scheduler, SafetyLog())
    light = TemporalLightTarget("light.lab", brightness=20, echo_delay=0.25)
    registry.add(light)
    registry.apply("light.lab", "turn_on", {"brightness": 220, "transition": 2})
    scheduler.advance(1)
    assert light.requested()["brightness"] == 220
    assert light.physical_brightness() == pytest.approx(120)
    assert light.value() == 20

    registry.apply("light.lab", "turn_on", {"brightness": 20, "transition": 2})
    assert light.physical_brightness() == pytest.approx(120)
    scheduler.advance(1)
    assert light.physical_brightness() == pytest.approx(70)
    assert light.value() == 20
    scheduler.advance(1.25)
    assert light.physical_brightness() == light.value() == 20


def test_starting_off_and_reporting_late_does_not_change_physical_brightness():
    clock = FakeClock()
    scheduler = FakeScheduler(clock)
    registry = TargetRegistry(clock, scheduler, SafetyLog())
    light = TemporalLightTarget(
        "light.lab",
        on=False,
        brightness=120,
        command_delay=0.25,
        report_samples=[[0.25, 1.0], [0.5, 0.125]],
        report_quantum=5,
    )
    registry.add(light)
    registry.apply("light.lab", "turn_on", {"brightness": 83, "transition": 1})
    scheduler.advance(0.125)
    assert light.physical_brightness() == light.value() == 0
    scheduler.advance(0.75)
    assert light.physical_brightness() == pytest.approx(51.875)
    assert light.value() == 40
    scheduler.advance(0.625)
    assert light.physical_brightness() == 83
    assert light.value() == 20


def test_a_sample_waiting_for_delivery_can_become_stale():
    clock = FakeClock()
    scheduler = FakeScheduler(clock)
    registry = TargetRegistry(clock, scheduler, SafetyLog())
    light = TemporalLightTarget("light.lab", brightness=20, report_samples=[[0.25, 1]])
    registry.add(light)
    registry.apply(light.entity_id, "turn_on", {"brightness": 220, "transition": 2})
    scheduler.advance(1)
    registry.apply(light.entity_id, "turn_on", {"brightness": 30})
    scheduler.advance(0.5)
    assert light.physical_brightness() == 30
    assert light.value() == 70
    assert registry.history[-1]["stale"] is True
    scheduler.advance(0.5)
    assert light.value() == 70  # the interrupted fade never sampled its final target


@pytest.mark.parametrize("mutation", ["instant_jump", "restart_from_report"])
def test_continuity_check_rejects_broken_interruption_models(monkeypatch, mutation):
    clock = FakeClock()
    scheduler = FakeScheduler(clock)
    registry = TargetRegistry(clock, scheduler, SafetyLog())
    light = TemporalLightTarget("light.lab", brightness=20, echo_delay=5)
    registry.add(light)
    registry.apply(light.entity_id, "turn_on", {"brightness": 220, "transition": 2})
    scheduler.advance(1)
    before = light.physical_brightness()
    if mutation == "instant_jump":
        monkeypatch.setattr(light, "_transition", lambda _data: 0.0)
        registry.apply(light.entity_id, "turn_on", {"brightness": 200, "transition": 2})
    else:
        # Mutate just the value used to start the next interpolation.
        with monkeypatch.context() as altered:
            altered.setattr(light, "physical_brightness", light.value)
            registry.apply(
                light.entity_id, "turn_on", {"brightness": 200, "transition": 2}
            )
    assert abs(light.physical_brightness() - before) > 1


def test_temporal_light_profiles_round_trip_through_v2_recordings():
    from .agentlab.recording import SCHEMA_V2
    from .agentlab.session import LabSession, run

    with LabSession(id="uneven-fade") as session:
        wheel = session.add_e2490("wheel", node_id=14)
        session.add_target(
            "temporal_light", "light.a", command_delay=0.05, report_quantum=5
        )
        session.add_target(
            "temporal_light", "light.b", command_delay=0.10, transition_scale=0.5
        )
        session.add_binding(
            {
                "node_id": 14,
                "channel": 1,
                "target": ["light.a", "light.b"],
                "mode": "brightness",
                "step": 5,
                "first_notch_transition": 0.4,
            }
        )
        wheel.rotate(direction=0, impulses=4, at=3)
        session.settle()
        report = session.report()
        recording = session.recording()
        assert (
            session.lab.registry.target("light.a").phases[0]["t"]
            < session.lab.registry.target("light.b").phases[0]["t"]
        )
    assert recording["schema"] == SCHEMA_V2
    assert run(recording).digest == report.digest
