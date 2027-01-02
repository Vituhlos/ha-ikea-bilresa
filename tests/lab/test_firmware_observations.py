"""The versioned firmware observation interface uses existing ARM adapters."""

import json

import pytest

from .agentlab import arm_bridge
from .agentlab.__main__ import main
from .agentlab.firmware_observations import SCHEMA, observe
from .agentlab.recording import InvalidRecording
from .agentlab.session import LabSession


def _recording():
    with LabSession(id="firmware-observation") as lab:
        pair = lab.add_e2489("pair", node_id=15)
        lab.add_e2490("idle-wheel", node_id=14)
        pair.click("ep1", at=200)
        return lab.recording()


def test_model_and_import_share_recording_id_hide_raw_fields_and_compare():
    recording = _recording()
    model = observe(recording)
    predicted = arm_bridge.model_prediction(recording, "pair")
    raw = {
        "events": predicted["events"],
        "internal": predicted["internal"],
        "private_diagnostic": "must-not-escape",
    }
    imported = observe(recording, observations={"pair": raw})
    assert imported["schema"] == SCHEMA
    assert imported["recording_sha256"] == model["recording_sha256"]
    assert imported["hardware_claim"] == "none"
    assert model["devices"]["pair"]["status"] == "ready"
    assert imported["devices"]["pair"]["status"] == "match"
    assert model["devices"]["pair"]["evidence"] == "simulated"
    assert (
        imported["devices"]["pair"]["evidence"]
        == "caller_supplied_original_firmware_log"
    )
    assert imported["devices"]["idle-wheel"]["status"] == "unsupported"
    assert "must-not-escape" not in json.dumps(imported)

    raw["events"] = []
    mismatch = observe(recording, observations={"pair": raw})
    assert mismatch["devices"]["pair"]["status"] == "mismatch"
    assert mismatch["devices"]["pair"]["differences"]["events"] == {
        "first_index": 0,
        "model_count": len(predicted["events"]),
        "observed_count": 0,
    }


def test_missing_or_malformed_observation_is_not_a_match():
    recording = _recording()
    assert (
        observe(recording, observations={})["devices"]["pair"]["status"]
        == "missing_observation"
    )
    assert (
        observe(recording, observations={"pair": {}})["devices"]["pair"]["status"]
        == "invalid_observation"
    )
    result = observe(recording, observations={"pair": {"failure": "private-data"}})
    assert result["devices"]["pair"]["status"] == "harness_refused"
    assert "private-data" not in json.dumps(result)


def test_alias_collision_detected_before_looking_up_imported_logs():
    with LabSession(id="alias-collision") as lab:
        a = lab.add_e2489("a?", node_id=14)
        b = lab.add_e2489("a!", node_id=15)
        a.click("ep1", at=200)
        b.click("ep1", at=200)
        recording = lab.recording()
    with pytest.raises(InvalidRecording, match="alias"):
        observe(recording)


def test_cli_reports_missing_observations_with_nonzero_exit(tmp_path, capsys):
    source = tmp_path / "scenario.json"
    source.write_text(json.dumps(_recording()), encoding="utf-8")
    assert main(["firmware", str(source), "--observations", str(tmp_path)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["devices"]["pair"]["status"] == "missing_observation"


def test_bus_cursor_preserves_decoded_event_order_when_other_events_interleave():
    from custom_components.ikea_bilresa.const import EVENT_BILRESA

    from .agentlab.session import LabSession

    with LabSession(id="mixed-bus") as session:
        session.start()
        session.lab.bus.async_fire("unrelated", {})
        session.lab.bus.async_fire(EVENT_BILRESA, {"type": "first"})
        session._collect()
        session.lab.bus.async_fire("unrelated", {})
        session.lab.bus.async_fire(EVENT_BILRESA, {"type": "second"})
        session._collect()
        session._collect()
        assert [
            row["data"]["type"] for row in session.timeline if row["layer"] == "decoded"
        ] == ["first", "second"]


def test_probe_fixture_exports_both_layouts_and_all_switch_events():
    from pathlib import Path

    fixture = Path(__file__).parents[1] / "fixtures/virtual_lab/switch_events.json"
    report = observe(json.loads(fixture.read_text(encoding="utf-8")), include_plan=True)
    wheel = report["devices"]["wheel"]["protocol_template"]
    pair = report["devices"]["pair"]["protocol_template"]
    assert [row["endpoint"] for row in wheel["switches"]] == list(range(1, 10))
    assert [row["feature_map"] for row in wheel["switches"]] == [22, 22, 30] * 3
    assert [row["multi_press_max"] for row in pair["switches"]] == [2, 2]
    for template in (wheel, pair):
        assert template["payload_evidence"] == "synthetic"
        assert {row["event"] for row in template["events"]} == {
            "InitialPress",
            "ShortRelease",
            "LongPress",
            "LongRelease",
            "MultiPressOngoing",
            "MultiPressComplete",
        }
