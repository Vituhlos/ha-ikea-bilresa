from copy import deepcopy
from itertools import product

import pytest
from tests.lab.agentlab.arm_bridge import model_prediction
from tools.virtual_matter.engine import ExperimentRequest, execute, read_result
from tools.virtual_matter.firmware_research import (
    boundary_recordings,
    reduce_difference,
    signatures,
)


def test_api_keeps_untrusted_requests_out_of_adapters(tmp_path):
    with pytest.raises(ValueError, match="schema or fields"):
        ExperimentRequest.from_document(
            {
                "schema": "bilresa-experiment-request/1",
                "backends": ["fast"],
                "arm_lab": ".",
            }
        )
    for names in (["__dict__"], [["fast"]], [None]):
        request = ExperimentRequest.from_document(
            {"schema": "bilresa-experiment-request/1", "backends": names}
        )
        with pytest.raises(ValueError, match="backend selection"):
            execute(request, tmp_path)
    assert not list(tmp_path.iterdir())
    with pytest.raises(ValueError, match="Invalid run ID"):
        read_result(tmp_path, "../report.json")


def test_catalog_run_and_result_api(tmp_path):
    recording = next(boundary_recordings())
    request = ExperimentRequest.from_document(
        {
            "schema": "bilresa-experiment-request/1",
            "backends": ["fast"],
            "recording": recording,
        }
    )
    path, code = execute(request, tmp_path)
    assert code == 0
    report = read_result(tmp_path, path.parent.name)
    assert report["backends"]["fast"]["status"] == "observed"
    assert report["scenario"]["path"] == "recording.json"


@pytest.mark.parametrize(("extra_groups", "budget"), product(range(4), range(1, 5)))
def test_reducer_preserves_contact_pairs_fingerprint_and_budget(extra_groups, budget):
    recording = next(boundary_recordings())
    recording["ops"].extend(
        {**row, "group": str(index)}
        for index in range(extra_groups)
        for row in deepcopy(recording["ops"][:2])
    )
    original = deepcopy(recording)
    checks = []

    def remains(candidate):
        operations = candidate["ops"]
        checks.append(len(operations))
        groups = {row["group"] for row in operations}
        for group in groups:
            assert sum(row["group"] == group for row in operations) == 2
        return "center" in groups

    reduced, count = reduce_difference(recording, remains, budget)
    assert count <= budget and count == len(checks)
    assert any(row["group"] == "center" for row in reduced["ops"])
    assert recording == original


def test_fingerprint_ignores_matching_prefix_but_distinguishes_direction():
    common = [[1, "InitialPress"]]
    a = {"wheel": [[2, "ShortRelease"]]}
    b = {"wheel": [[3, "ShortRelease"]]}
    (digest,) = signatures(a, b)
    assert list(
        signatures({"wheel": common + a["wheel"]}, {"wheel": common + b["wheel"]})
    ) == [digest]
    assert digest not in signatures(b, a)
    assert not signatures(a, {})


def test_recorded_original_center_group_scan_endpoint_order():
    # Trusted original-harness result from the center-group-scan/1 campaign.
    expected = [[3, 3, 6], [3, 6, 6], [6, 6, 6]]
    rows = [model_prediction(recording, "wheel") for recording in boundary_recordings()]
    assert all(row["status"] == "ok" for row in rows)
    assert [[event[1] for event in row["events"]] for row in rows] == expected
