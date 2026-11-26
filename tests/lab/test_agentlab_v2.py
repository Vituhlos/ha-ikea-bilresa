"""AL-03: recording v2 (every scroll mode, outside changes, attribute reports) and
the v2 generator. v1 recordings and v1 seeds stay exactly what they were."""

from __future__ import annotations

import pytest

from custom_components.ikea_bilresa.binding_config import validate_binding_data
from custom_components.ikea_bilresa.const import MODES
from tests.lab.agentlab.fuzz import Options, evaluate, fuzz, generate
from tests.lab.agentlab.minimize import minimize
from tests.lab.agentlab.recording import (
    SCHEMA,
    SCHEMA_V2,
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
