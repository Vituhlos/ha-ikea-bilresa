"""Inputs the lab refuses or skips instead of running them wrongly.

Each test pins one input that used to run with a silently wrong meaning or crash
outside the documented errors: a rotation queued before an earlier one, a selector
on a global outage, an impossible fuzz configuration, a hand-made ``rotate#`` group
of buttons, a ``null`` operation list, and a plan sampled at tick 0.
"""

from __future__ import annotations

import pytest

from tests.lab.agentlab import arm_bridge, metamorphic
from tests.lab.agentlab.fuzz import Options, generate
from tests.lab.agentlab.recording import Assumptions, InvalidRecording, validate
from tests.lab.agentlab.session import LabSession
from tests.lab.firmware.oracle_e2490 import electrical_stimulus


def test_a_rotation_before_an_earlier_one_of_the_same_wheel_is_refused() -> None:
    wheel = LabSession(id="order").add_e2490("wheel", 14)
    wheel.rotate(1, 1, at=100)
    with pytest.raises(InvalidRecording, match="previous rotation"):
        wheel.rotate(1, 1, at=3)  # its levels would follow call order, not ticks
    wheel.rotate(1, 1, at=104)  # right after the first one: fine


@pytest.mark.parametrize(
    "selector", [{"device": "wheel"}, {"event": "initial_press"}, {"endpoint": 1}]
)
def test_an_outage_takes_no_selector(selector: dict) -> None:
    fault = {"kind": "outage", "from": 100, "to": 200, **selector}
    with pytest.raises(InvalidRecording, match="no selector"):
        Assumptions(faults=[fault]).validate()
    Assumptions(faults=[{"kind": "outage", "from": 100, "to": 200}]).validate()


@pytest.mark.parametrize(
    "options",
    [
        Options(max_gestures=1),
        Options(max_gestures=1, version=2),
        Options(wheel=False, pair=False),
    ],
)
def test_an_impossible_fuzz_configuration_is_an_option_error(options) -> None:
    with pytest.raises(ValueError, match="max_gestures|neither wheel nor pair"):
        generate(0, options)


def test_a_rotate_group_of_buttons_is_no_rotation() -> None:
    ops = [
        {"at": 10 * k, "device": "wheel", "op": "button", "line": "center",
         "pressed": k % 2 == 0, "group": "rotate#manual"}
        for k in range(4)
    ]  # fmt: skip
    assert metamorphic._rotations({"ops": ops}) == []


def test_a_null_operation_list_is_an_invalid_recording() -> None:
    with LabSession(id="null-ops") as session:
        session.add_e2490("wheel", 14)
        session.settle()
        recording = session.recording()
    recording["ops"] = None
    with pytest.raises(InvalidRecording):
        validate(recording)
    with pytest.raises(InvalidRecording):  # not a TypeError from the tick check
        arm_bridge.to_harness(recording)


def test_a_plan_sampled_at_tick_0_is_not_replayed_electrically() -> None:
    operations = []
    for tick in range(6):
        level = {0: "11", 2: "01", 4: "00"}.get(tick)
        if level:
            operations.append([tick, "ab", level])
        operations += [[tick, "sample"], [tick, "read_queue"]]
    case = {"case_id": "tick0", "operations": operations, "active_groups": [1, 1, 1]}
    assert electrical_stimulus(case) is None  # the automatic grid starts at tick 1
    later = {**case, "operations": [[t + 1, *rest] for t, *rest in operations]}
    assert electrical_stimulus(later) is not None
