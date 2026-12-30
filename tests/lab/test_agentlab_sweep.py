"""AL-01c: a finding is classified by whether it survives the assumptions.

`violated_in_grid` means violated under every combination tried (tick length and
tie order), not robustness. It is never a confirmation of a physical device, and the
report says so each time.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.lab.agentlab import __main__ as cli
from tests.lab.agentlab.recording import TICK_SWEEP, TIE_ORDERS
from tests.lab.agentlab.session import LabSession
from tests.lab.agentlab.sweep import CAVEAT, classify, sweep

NODE = 14
LIGHT = {
    "node_id": NODE,
    "channel": 1,
    "target": "light.lab",
    "mode": "brightness",
    "step": 3,
    "step_curve": "linear",
    "transition": 0.0,
}


def _session(name: str) -> LabSession:
    session = LabSession(id=name)
    session.add_target("light", "light.lab", on=True, brightness=128)
    session.add_binding(LIGHT)
    return session


def clean_recording() -> dict[str, Any]:
    with _session("clean") as session:
        session.add_e2490("wheel", NODE).rotate(1, 4, at=3)
        session.settle()
        return session.recording()


def c_open_recording() -> dict[str, Any]:
    """Two impulses, a group click completing in the open batch (C-open, electrical)."""
    with _session("c-open") as session:
        wheel = session.add_e2490("wheel", NODE)
        wheel.rotate(1, 2, at=3)
        wheel.press("group", at=21, hold=20)
        session.settle()
        return session.recording()


def tie_recording() -> dict[str, Any]:
    """The second impulse is consumed on the tick of the first batch's deadline."""
    with LabSession(id="tie") as session:
        wheel = session.add_e2490("wheel", NODE)
        for level, at in ((1, 3), (0, 5), (2, 503), (3, 505)):
            wheel.ab(level, at=at)
        session.settle()
        return session.recording()


def one_complete(session: LabSession) -> dict[str, Any]:
    """A check that is deliberately about the tie policy: one Complete, not two."""
    n = sum(
        1
        for device in session.devices.values()
        for i in device.profile.intents
        if i.event_name == "MultiPressComplete"
    )
    return {"held": n == 1, "detail": {"completes": n}}


def test_the_classes_follow_the_outcomes() -> None:
    assert classify([True, True, True]) == "held_everywhere"
    assert classify([False, False]) == "violated_in_grid"
    assert classify([True, False, True]) == "model_dependent"
    assert classify([None, None]) == "not_applicable"  # None: it did not apply
    assert classify([True, None]) == "model_dependent"


def test_a_check_that_never_applied_is_not_held_everywhere() -> None:
    def never(_session: LabSession) -> dict[str, Any]:
        return {"held": True, "applicable": False, "detail": {}}

    result = sweep(clean_recording(), checks={"never": never})
    finding = next(f for f in result["findings"] if f["name"] == "never")
    assert finding["classification"] == "not_applicable"
    assert finding["not_applicable_runs"] == 6
    assert result["verdict"] == "held"  # vacuous, as in one run; never "violated"


@pytest.mark.parametrize("axis", ["ticks", "ties"])
def test_an_empty_grid_axis_is_refused(axis: str) -> None:
    with pytest.raises(ValueError, match="at least one"):
        sweep(clean_recording(), **{axis: ()})


def test_a_clean_run_holds_under_every_assumption() -> None:
    result = sweep(clean_recording())
    assert result["grid"] == {
        "seconds_per_tick": list(TICK_SWEEP),
        "tie_order": list(TIE_ORDERS),
    }
    assert len(result["runs"]) == len(TICK_SWEEP) * len(TIE_ORDERS) == 6
    assert result["verdict"] == "held"
    assert {f["classification"] for f in result["findings"]} == {"held_everywhere"}
    # the digest differs with the tick (the seconds differ), the verdicts do not
    assert len({r["digest"] for r in result["runs"]}) >= len(TICK_SWEEP)


def test_c_open_holds_in_every_cell() -> None:
    assert sweep(c_open_recording())["verdict"] == "held"


def test_c_open_without_the_fix_is_violated_in_grid_and_never_a_hardware_finding(
    group_change_ignored,
) -> None:
    result = sweep(c_open_recording())
    by_name = {f["name"]: f for f in result["findings"]}
    conserved = by_name["notch_conservation"]
    assert conserved["classification"] == "violated_in_grid"
    assert len(conserved["violated_under"]) == 6 and not conserved["detail_varies"]
    assert conserved["detail"]["firmware"] == {"wheel": {"up": 0, "down": 2}}
    assert conserved["detail"]["production"] == {"wheel": {"up": 0, "down": 3}}
    assert by_name["no_stale_engine_state"]["white_box"] is True
    assert result["verdict"] == "violated"
    assert result["hardware_claim"] == "none" and result["caveat"] == CAVEAT
    assert {f["physical_confirmation"] for f in result["findings"]} == {"none"}


def test_a_tie_policy_dependent_result_is_labelled_model_dependent() -> None:
    result = sweep(tie_recording(), checks={"one_complete": one_complete})
    finding = next(f for f in result["findings"] if f["name"] == "one_complete")
    assert finding["classification"] == "model_dependent"
    assert {v["tie_order"] for v in finding["violated_under"]} == {"timer-first"}
    assert len(finding["violated_under"]) == len(TICK_SWEEP)
    assert finding["detail_varies"] is True


def test_the_sweep_is_repeatable_and_leaves_nothing_behind() -> None:
    first = sweep(c_open_recording())
    second = sweep(c_open_recording())
    assert [r["digest"] for r in first["runs"]] == [r["digest"] for r in second["runs"]]
    assert first["findings"] == second["findings"]


def _duplicated_initial(impulses: int) -> dict[str, Any]:
    with _session("dup") as session:
        session.add_e2490("wheel", NODE).rotate(1, impulses, at=3)
        session.assumptions.faults = [
            {"kind": "duplicate", "event": "initial_press", "nth": 1}
        ]
        session.settle()
        return session.recording()


def test_the_recording_fixes_what_the_sweep_does_not_vary() -> None:
    """A fault named in the recording is the same in all six runs."""
    one = sweep(_duplicated_initial(1))
    conserved = next(f for f in one["findings"] if f["name"] == "notch_conservation")
    assert conserved["classification"] == "violated_in_grid"
    assert conserved["detail"]["firmware"] == {"wheel": {"up": 0, "down": 1}}
    assert conserved["detail"]["production"] == {"wheel": {"up": 0, "down": 2}}
    # the same duplicate in a longer gesture is absorbed by the engine's credit
    many = sweep(_duplicated_initial(4))
    assert {f["classification"] for f in many["findings"]} == {"held_everywhere"}
    assert one["recording_sha256"] != many["recording_sha256"]


@pytest.fixture
def written(tmp_path: Path):
    def write(rec: dict[str, Any]) -> str:
        path = tmp_path / "rec.json"
        path.write_text(json.dumps(rec), encoding="utf-8")
        return str(path)

    return write


def test_the_cli_sweeps_and_maps_the_verdict(
    written, tmp_path, capsys, group_change_ignored
) -> None:
    out = tmp_path / "sweep.json"
    assert cli.main(["sweep", written(clean_recording()), "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["verdict"] == "held"
    assert cli.main(["sweep", written(c_open_recording())]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert (
        printed["schema"] == "bilresa-lab-sweep/1" and printed["verdict"] == "violated"
    )
    assert cli.main(["sweep", str(tmp_path / "missing.json")]) == 2
