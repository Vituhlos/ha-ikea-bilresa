"""Regression checks for cross-backend evidence projection and boundaries."""

from tools.virtual_matter.engine import compare_sequences, projection_status


def test_comparison_names_first_difference_and_limits_to_common_actors():
    results = {
        "fast": {
            "switch_sequences": {
                "wheel": [[1, "InitialPress"], [1, "ShortRelease"]],
                "pair": [[2, "InitialPress"]],
            }
        },
        "arm": {
            "switch_sequences": {"wheel": [[1, "InitialPress"], [4, "ShortRelease"]]}
        },
        "thread": {},
    }
    diff, no_shared, other_no_shared = compare_sequences(results)
    assert diff == {
        "left": "fast",
        "right": "arm",
        "actor": "wheel",
        "status": "mismatch",
        "counts": [2, 2],
        "first_difference": 1,
    }
    assert no_shared["status"] == other_no_shared["status"] == "unsupported"


def test_wire_rejects_transport_faults_or_virtual_targets():
    recording = {"ops": [{"op": "button"}], "assumptions": {}}
    assert projection_status(recording) is None
    recording["assumptions"]["faults"] = [{"kind": "duplicate"}]
    assert projection_status(recording) is not None
    recording["assumptions"] = {}
    recording["targets"] = [{"type": "cover"}]
    assert projection_status(recording) is not None
