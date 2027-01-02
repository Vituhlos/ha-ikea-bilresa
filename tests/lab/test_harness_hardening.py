"""AL-01a: paths the lab used to block are now reachable, and a run leaves no trace.

Before this, a Matter reconnect ended in ``LabSafetyViolation`` (the coordinator
touches the issue registry), the public event never carried a ``device_id``, the
rotation trace stamped rows with the real clock, and a class attribute of the
script double outlived every run. An agent that explores the production code needs
those paths open and a clean process between runs.
"""

from __future__ import annotations

import pytest

from custom_components.ikea_bilresa import const

from .conftest import _drift
from .fake_matter import Wire, e2490_node
from .harness import LabHarness
from .service_spy import ForbiddenScript

NODE = 14
UP1 = 1  # scroll up of channel 1


def _burst(lab: LabHarness, wire: Wire) -> None:
    for event in wire.scroll(UP1, ongoing=(2,), complete=2):
        lab.emit(event)


def test_a_reconnect_opens_and_closes_the_repair_issue(lab: LabHarness) -> None:
    lab.load(e2490_node(NODE))
    lab.coordinator._on_event("__connected__", None)
    lab.coordinator._on_event("__disconnected__", None)
    lab.advance(const.DISCONNECT_GRACE_SECONDS + 1)
    assert list(lab.issues.open) == [const.ISSUE_CANNOT_CONNECT]
    lab.coordinator._on_event("__connected__", None)
    assert lab.issues.open == {}
    assert [kind for kind, _ in lab.issues.log].count("create") == 1
    assert lab.safety.kinds() == []


def test_a_short_outage_never_opens_the_issue(lab: LabHarness) -> None:
    lab.load(e2490_node(NODE))
    lab.coordinator._on_event("__connected__", None)
    lab.coordinator._on_event("__disconnected__", None)
    lab.advance(const.DISCONNECT_GRACE_SECONDS - 1)
    lab.coordinator._on_event("__connected__", None)
    assert lab.issues.open == {} and [k for k, _ in lab.issues.log] == [
        "delete",
        "delete",
    ]


def test_the_public_event_carries_a_device_id(lab: LabHarness) -> None:
    lab.load(e2490_node(NODE))
    _burst(lab, Wire(NODE))
    fired = [f for f in lab.bus.fired if f["event_type"] == const.EVENT_BILRESA]
    assert fired
    assert {f["data"]["device_id"] for f in fired} == {f"lab-device-{NODE}"}


def test_the_rotation_trace_stamps_rows_with_the_lab_clock(lab: LabHarness) -> None:
    trace = lab.coordinator.rotation_trace
    trace.set_enabled(True)
    lab.at(1.0)
    trace.record("probe")
    lab.at(11.0)
    trace.record("probe")
    first, second = (row["t"] for row in trace.dump())
    assert (first, second) == (0.0, 10.0)  # not 0.0 and ~0.0002 of real time


def test_the_script_double_does_not_outlive_a_run() -> None:
    with pytest.MonkeyPatch.context() as patch:
        lab = LabHarness(patch)
        assert ForbiddenScript.safety is lab.safety
        lab.close()
    assert ForbiddenScript.safety is None
    assert _drift() == []


def test_four_hundred_runs_in_one_process_leave_nothing_behind() -> None:
    """The reason the lab needs no per-instance ports: runs are independent."""
    digests, leftovers = set(), []
    for _ in range(400):
        with pytest.MonkeyPatch.context() as patch:
            lab = LabHarness(patch)
            lab.load(e2490_node(NODE))
            _burst(lab, Wire(NODE))
            lab.advance(2.0)
            digests.add(lab.digest())
            lab.close()
            leftovers.append(lab.leftovers_at_close)
    assert len(digests) == 1
    empty = {"timers": [], "subscribers": 0, "state_listeners": 0, "tasks": 0}
    assert all(item == empty for item in leftovers)
    assert _drift() == [] and ForbiddenScript.safety is None
