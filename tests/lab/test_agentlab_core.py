"""AL-01b: the Agent Lab session, its recording, delivery model, report and CLI."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import socket
from typing import Any

import pytest

from custom_components.ikea_bilresa import const
from tests.lab.agentlab import __main__ as cli
from tests.lab.agentlab.guards import ProcessGuards
from tests.lab.agentlab.recording import (
    Assumptions,
    InvalidRecording,
    sha256_of,
    validate,
)
from tests.lab.agentlab.session import BudgetExceeded, LabSession, run
from tests.lab.firmware.contracts import FirmwareInput
from tests.lab.firmware.e2490 import run_e2490
from tests.lab.service_spy import LabSafetyViolation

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


def wheel_session(
    impulses: int = 6, assumptions: Assumptions | None = None, bound: bool = True
) -> LabSession:
    session = LabSession(id="t", assumptions=assumptions)
    wheel = session.add_e2490("wheel", NODE)
    if bound:
        session.add_target("light", "light.lab", on=True, brightness=128)
        session.add_binding(LIGHT)
    wheel.rotate(1, impulses, at=3)
    return session


def recorded(impulses: int = 6, **kwargs: Any) -> dict[str, Any]:
    with wheel_session(impulses, **kwargs) as session:
        session.settle()
        return session.recording()


# -- the recording --


def test_macros_are_recorded_as_absolute_primitive_operations() -> None:
    rec = recorded(2)
    assert rec["schema"] == "bilresa-lab-run/1"
    ops = [(op["at"], op["op"], op["level"]) for op in rec["ops"]]
    assert ops == [(3, "ab", 1), (5, "ab", 0), (7, "ab", 2), (9, "ab", 3)]
    assert {op["group"] for op in rec["ops"]} == {
        "rotate#1"
    }  # the macro that made them
    validate(rec)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: r.update(schema="other"),
        lambda r: r["ops"][0].update(at=-1),
        lambda r: r["ops"][0].update(at=1.5),
        lambda r: r["ops"][0].update(device="nobody"),
        lambda r: r["ops"][0].update(level=7),
        lambda r: r["ops"].reverse(),
        lambda r: r["devices"].append(dict(r["devices"][0])),
        lambda r: r["ops"].append({"at": 99, "op": "teleport"}),
        lambda r: r["assumptions"].update(seconds_per_tick="0"),
        lambda r: r["assumptions"].update(tie_order="whenever"),
        lambda r: r["assumptions"].update(faults=[{"kind": "explode"}]),
        lambda r: r["assumptions"].update(unknown_key=1),
    ],
)
def test_a_malformed_recording_is_refused_before_anything_runs(mutate) -> None:
    rec = copy.deepcopy(recorded(2))
    mutate(rec)
    with pytest.raises(InvalidRecording):
        run(rec)


def test_a_past_operation_is_refused() -> None:
    with wheel_session(2) as session:
        session.advance_to(20)
        with pytest.raises(InvalidRecording):
            session.handles["wheel"].ab(3, at=10)


def test_setup_cannot_change_after_the_first_step() -> None:
    with wheel_session(2) as session:
        session.advance_to(0)
        with pytest.raises(RuntimeError):
            session.add_e2489("late")


# -- one run, three ways to look at it --


def test_an_interactive_run_and_its_replay_are_the_same_run() -> None:
    with wheel_session(6) as session:
        session.settle()
        first = session.report()
        rec = session.recording()
    again = run(rec)
    assert again.digest == first.digest
    assert again.data["recording_sha256"] == first.data["recording_sha256"]
    assert again.verdict == "held" and again.data["hardware_claim"] == "none"
    assert again.data["code_changed_since_recording"] is False


def test_the_report_is_self_describing_and_replayable() -> None:
    report = run(recorded(4))
    data = json.loads(report.to_json())
    assert data["schema"] == "bilresa-lab-report/1"
    assert {
        "code",
        "devices",
        "assumptions",
        "assumptions_used",
        "guards",
        "timeline",
        "summary",
        "expectations",
        "recording",
        "capabilities",
    } <= set(data)
    assert data["recording_sha256"] == sha256_of(
        {k: v for k, v in data["recording"].items() if k != "code"}
    )
    assert (
        run(data["recording"]).digest == report.digest
    )  # the report carries its own input
    layers = {row["layer"] for row in data["timeline"]}
    assert {
        "setup",
        "stimulus",
        "firmware_request",
        "delivery",
        "decoded",
        "service_intent",
        "target_state",
    } <= layers


def test_the_firmware_layer_equals_a_direct_run_of_the_profile() -> None:
    """The session adds time handling, not behaviour: the bare model's requests."""
    report = run(recorded(6, bound=False))
    shown = [
        (r["tick"], r["data"]["endpoint"], r["data"]["event"], r["data"]["count"])
        for r in report.layer("firmware_request")
    ]
    inputs = [
        FirmwareInput("electrical_ab", o["at"], "ab", o["level"])
        for o in report.data["recording"]["ops"]
    ]
    bare = run_e2490(inputs, 3000)
    assert shown == [
        (i.fw_tick, i.endpoint, i.event_name, i.count) for i in bare.intents
    ]


def test_skipping_idle_stretches_changes_nothing() -> None:
    def stepped() -> str:
        with wheel_session(6) as session:
            for tick in range(4001):
                session.advance_to(tick)
            return session.report().digest

    with wheel_session(6) as session:
        session.advance_to(4000)
        jumped = session.report().digest
    assert stepped() == jumped


def test_time_conversion_follows_the_assumed_tick() -> None:
    slow = run(
        recorded(2, bound=False), assumptions=Assumptions(seconds_per_tick="1/1000")
    )
    fast = run(
        recorded(2, bound=False), assumptions=Assumptions(seconds_per_tick="1/1024")
    )
    first = lambda r: r.layer("delivery")[0]  # noqa: E731
    assert first(slow)["tick"] == first(fast)["tick"] == 6
    assert first(slow)["t_s"] == 0.006 and first(fast)["t_s"] == round(6 / 1024, 6)
    assert slow.digest != fast.digest


# -- the delivery model --


def _deliveries(faults: list[dict[str, Any]]) -> list[tuple[int, str]]:
    report = run(recorded(2, bound=False), assumptions=Assumptions(faults=faults))
    return [(r["tick"], ",".join(r["data"]["notes"])) for r in report.layer("delivery")]


def test_without_faults_every_request_is_delivered_once_at_its_tick() -> None:
    assert [t for t, _ in _deliveries([])] == [6, 6, 506, 506, 506, 1006]


def test_a_dropped_event_is_never_delivered() -> None:
    got = _deliveries([{"kind": "drop", "event": "multi_press_complete", "nth": 1}])
    assert [t for t, _ in got] == [6, 6, 506, 506, 506]


def test_a_duplicated_event_is_delivered_twice_with_the_same_event_number() -> None:
    report = run(
        recorded(2, bound=False),
        assumptions=Assumptions(
            faults=[{"kind": "duplicate", "event": "initial_press", "nth": 1}]
        ),
    )
    rows = report.layer("delivery")
    assert len(rows) == 7
    assert rows[0]["data"]["event_number"] == rows[1]["data"]["event_number"]
    assert rows[1]["data"]["notes"] == ["duplicate"]


def test_a_delayed_event_arrives_later_and_latency_shifts_everything() -> None:
    delayed = _deliveries(
        [{"kind": "delay", "event": "multi_press_complete", "ticks": 30}]
    )
    assert delayed[-1] == (1036, "delayed 30")
    shifted = run(recorded(2, bound=False), assumptions=Assumptions(latency_ticks=10))
    assert [r["tick"] for r in shifted.layer("delivery")][:2] == [16, 16]


# -- the transport and the blocked paths --


def test_a_reconnect_operation_opens_and_closes_the_repair_issue() -> None:
    with LabSession(id="rc") as session:
        session.add_e2490("wheel", NODE)
        session.transport("connected", at=1)
        session.transport("disconnected", at=2)
        session.advance_to(2 + int((const.DISCONNECT_GRACE_SECONDS + 1) * 1000))
        assert list(session.lab.issues.open) == ["cannot_connect"]
        session.transport("connected")
        session.advance_to(session.tick + 1)
        assert session.lab.issues.open == {}
        assert [
            r["data"]["kind"] for r in session.timeline if r["layer"] == "transport"
        ] == [
            "connected",
            "disconnected",
            "connected",
        ]


def test_a_blocked_path_is_reported_and_must_be_acknowledged() -> None:
    sequence = [{"action": "script.turn_on", "target": {"entity_id": "script.evil"}}]
    session = LabSession(id="blocked")
    wheel = session.add_e2490("wheel", NODE)
    session.add_target("light", "light.lab")
    session.add_binding({**LIGHT, "click_action": "run", "click_sequence": sequence})
    wheel.click("center", at=3)
    session.settle()
    report = session.report()
    assert report.expectation("no_leak")["held"] is False
    assert report.data["summary"]["blocked"] == ["script_blocked"]
    assert report.verdict == "violated"
    with pytest.raises(LabSafetyViolation):  # not acknowledged: the close refuses
        session.close()
    other = LabSession(id="blocked-2")
    wheel = other.add_e2490("wheel", NODE)
    other.add_target("light", "light.lab")
    other.add_binding({**LIGHT, "click_action": "run", "click_sequence": sequence})
    wheel.click("center", at=3)
    other.settle()
    other.acknowledge_safety()
    other.close()


def test_a_session_that_never_settles_hits_its_budget() -> None:
    with LabSession(id="budget") as session:
        session.add_e2490("wheel", NODE)
        # a press that is never released keeps the button automaton busy forever
        session.handles["wheel"]._queue(3, "button", line="center", pressed=True)
        with pytest.raises(BudgetExceeded):
            session.settle(max_ticks=2000)


# -- a violation, found and reported --


def test_an_ignored_group_change_in_an_open_batch_violates_notch_conservation(
    group_change_ignored,
) -> None:
    """C-open through the session without the fix: 2 impulses, 3 notches."""
    with LabSession(id="c-open") as session:
        wheel = session.add_e2490("wheel", NODE)
        session.add_target("light", "light.lab", on=False, brightness=0)
        session.add_binding(LIGHT)
        wheel.rotate(1, 2, at=3)
        wheel.press("group", at=21, hold=20)
        session.settle()
        report = session.report()
    conserved = report.expectation("notch_conservation")
    assert conserved["held"] is False
    assert conserved["detail"]["firmware"] == {"wheel": {"up": 0, "down": 2}}
    assert conserved["detail"]["production"] == {"wheel": {"up": 0, "down": 3}}
    assert report.expectation("no_stale_engine_state")["held"] is False
    assert report.verdict == "violated"


# -- the guards --


def test_the_process_guards_are_always_installed_and_refuse_the_network() -> None:
    guards = ProcessGuards()
    assert guards.installed is False
    guards.__enter__()  # installed even though the lab conftest has its own guard
    try:
        assert guards.installed is True
        with pytest.raises(LabSafetyViolation):
            socket.create_connection(("203.0.113.9", 80), timeout=0.1)
        assert guards.attempts
    finally:
        guards.attempts.clear()  # the refusal was the point of this test
        guards.__exit__(None, None, None)


# -- the command line --


def _write(tmp_path: Path, rec: dict[str, Any]) -> str:
    path = tmp_path / "rec.json"
    path.write_text(json.dumps(rec), encoding="utf-8")
    return str(path)


def test_the_cli_describes_the_lab(capsys) -> None:
    assert cli.main(["describe"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["hardware_claim"].startswith("none")
    assert {i["name"] for i in data["invariants"]} >= {"notch_conservation", "no_leak"}
    assert data["assumptions"]["seconds_per_tick"]["sweep"] == [
        "1/1000",
        "1/1024",
        "1/950",
    ]
    assert data["assumptions"]["seconds_per_tick"]["default"] == "1/1000"
    assert "never_reached" in data["capabilities"]


def test_the_cli_runs_a_recording_and_maps_the_verdict_to_the_exit_code(
    tmp_path, capsys, group_change_ignored
) -> None:
    out = tmp_path / "report.json"
    assert cli.main(["run", _write(tmp_path, recorded(4)), "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["verdict"] == "held"
    with LabSession(id="v") as session:
        wheel = session.add_e2490("wheel", NODE)
        session.add_target("light", "light.lab", on=False, brightness=0)
        session.add_binding(LIGHT)
        wheel.rotate(1, 2, at=3)
        wheel.press("group", at=21, hold=20)
        session.settle()
        violating = session.recording()
    assert cli.main(["run", _write(tmp_path, violating)]) == 1
    capsys.readouterr()


def test_the_cli_maps_bad_input_and_a_tick_override(tmp_path, capsys) -> None:
    assert cli.main(["run", str(tmp_path / "missing.json")]) == 2
    bad = copy.deepcopy(recorded(2))
    bad["schema"] = "nope"
    assert cli.main(["run", _write(tmp_path, bad)]) == 2
    capsys.readouterr()
    assert (
        cli.main(
            [
                "run",
                _write(tmp_path, recorded(2)),
                "--tick",
                "1/1000",
                "--tie",
                "timer-first",
            ]
        )
        == 0
    )
    shown = json.loads(capsys.readouterr().out)["assumptions"]
    assert shown["seconds_per_tick"] == "1/1000" and shown["tie_order"] == "timer-first"


def test_every_request_is_delivered_at_its_own_tick() -> None:
    """Skipping idle time never makes a request arrive late (clicks and rotation)."""
    session = LabSession(id="late")
    wheel = session.add_e2490("wheel", NODE)
    pair = session.add_e2489("pair", 9001)
    wheel.rotate(1, 3, at=3)
    wheel.click("center", at=200)
    pair.click("ep1", at=50, count=2)
    pair.click("ep2", at=900)
    with session:
        session.settle()
        report = session.report()
    firmware = [
        (r["device"], r["tick"], r["data"]["event"])
        for r in report.layer("firmware_request")
    ]
    delivered = [
        (r["device"], r["tick"], r["data"]["event_id"])
        for r in report.layer("delivery")
    ]
    assert len(firmware) == len(delivered) > 12
    assert [(d, t) for d, t, _ in firmware] == [(d, t) for d, t, _ in delivered]


# -- AL-01e: fixes from the first review --


def test_a_replay_after_an_interactive_advance_reaches_the_same_digest() -> None:
    with wheel_session(3) as session:
        session.advance_to(1200)  # stop mid-way, look, carry on
        session.settle()
        first = session.report()
        recording = session.recording()
    assert recording["end_tick"] >= 1200
    assert run(recording).digest == first.digest


def test_an_unsettled_session_reports_unsettled_not_held() -> None:
    with wheel_session(6) as session:
        session.advance_to(100)  # the batch timer is still pending
        report = session.report()
    assert report.data["summary"]["settled"] is False
    assert report.verdict == "unsettled"


def test_ticks_beyond_the_limit_are_refused() -> None:
    bad = recorded(1)
    bad["ops"].append({"at": 10**9, "op": "ab", "device": "wheel", "level": 0})
    with pytest.raises(InvalidRecording):
        validate(bad)
    with wheel_session(1) as session, pytest.raises(BudgetExceeded):
        session.advance_to(10**9)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: r.update(seed="1"),
        lambda r: r.update(ops="x"),
        lambda r: r["assumptions"].update(tick_basis="measured"),
        lambda r: r["assumptions"].update(
            faults=[{"kind": "drop", "device": "ghost", "event": "initial_press"}]
        ),
        lambda r: r["assumptions"].update(faults=[{"kind": "drop", "event": "nope"}]),
        lambda r: r.update(end_tick=-1),
    ],
)
def test_a_malformed_recording_is_invalid(mutate) -> None:
    rec = copy.deepcopy(recorded(1))
    mutate(rec)
    with pytest.raises(InvalidRecording):
        validate(rec)


def test_a_failed_start_leaves_no_patch_or_guard_behind() -> None:
    session = LabSession(id="bad")
    session.add_e2490("wheel", NODE)
    session.add_binding({**LIGHT, "target": "light.nowhere"})
    with pytest.raises(InvalidRecording):
        session.start()
    assert session._lab is None
    ok = recorded(1)  # the process is still usable
    assert run(ok).verdict in ("held", "violated")


def test_a_bad_target_field_is_refused_at_setup() -> None:
    session = LabSession(id="bad")
    with pytest.raises(InvalidRecording):
        session.add_target("light", "light.x", nonsense=1)


def test_events_during_a_link_outage_are_lost_not_queued() -> None:
    session = LabSession(id="link")
    wheel = session.add_e2490("wheel", NODE)
    session.add_target("light", "light.lab", on=True, brightness=128)
    session.add_binding(LIGHT)
    session.transport("disconnected", at=1)
    wheel.rotate(1, 2, at=3)
    session.transport("connected", at=5000)
    with session:
        session.settle()
        lost = [
            r
            for r in session.timeline
            if r["layer"] == "delivery" and "lost: link down" in str(r["data"])
        ]
        assert lost
        assert not any(r["layer"] == "decoded" for r in session.timeline)


def test_the_cli_maps_budget_and_bad_output_paths(tmp_path, capsys) -> None:
    path = tmp_path / "rec.json"
    path.write_text(json.dumps(recorded(1)), encoding="utf-8")
    missing = str(tmp_path / "no" / "dir" / "out.json")
    assert cli.main(["run", str(path), "--out", missing]) == cli.EXIT["invalid"]
    assert cli.EXIT["budget"] == 5 and cli.EXIT["unsettled"] == 6
    capsys.readouterr()


# -- review fixes: closed sessions and detached reports --


def test_a_closed_session_refuses_to_start() -> None:
    session = LabSession(id="closed")
    session.add_e2490("wheel", NODE)
    session.close()
    with pytest.raises(InvalidRecording):
        session.start()
    assert session._lab is None


def test_a_report_holds_what_ran_and_does_not_change_later() -> None:
    with wheel_session(3) as session:
        session.advance_to(1200)
        session.handles["wheel"].rotate(1, 2, at=5000)  # queued, not yet run
        early = session.report()
        rows = len(early.timeline)
        assert max(op["at"] for op in early.data["recording"]["ops"]) < 5000
        assert max(op["at"] for op in session.recording()["ops"]) >= 5000
        session.settle()
        assert len(early.timeline) == rows
    assert run(early.data["recording"]).digest == early.digest
