"""Experiment pack v1: questions put to the production integration, with the answer
written down *before* the run.

Each experiment builds a recording, states what it expects of every check
(``prediction``), is swept over the tick length and the tie order, and the report
compares prediction and outcome. A prediction that fails is a result too.

Nothing here is a statement about a physical device: the devices are firmware
models and the delivery (outage, duplicate, timing) is a model. ``needs_hardware``
names what only a real device could settle.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from tests.lab.agentlab.invariants import ROLE_NAME
from tests.lab.agentlab.recording import Assumptions
from tests.lab.agentlab.session import Check, LabSession
from tests.lab.agentlab.sweep import sweep
from tests.lab.firmware.e2490 import E2490Profile

NODE = 14
PAIR = 9001
LIGHT = {
    "node_id": NODE,
    "channel": 1,
    "target": "light.lab",
    "mode": "brightness",
    "step": 3,
    "step_curve": "linear",
    "transition": 0.0,
}
STEP_UNITS = 255 * 3 / 100  # one notch of a 3 % step on the 0-255 range


@dataclass(frozen=True)
class Experiment:
    id: str
    title: str
    question: str
    build: Callable[[], dict[str, Any]]
    prediction: dict[str, str]  # expectation name -> "violated" | "held"
    checks: dict[str, Check] = field(default_factory=dict)
    invariants: tuple[str, ...] = ("no_leak", "all_idle")
    needs_hardware: str = ""
    # What the run showed, for a prediction that did not come true. The prediction
    # itself is never rewritten.
    note: str = ""
    # With a note: the class each refuted expectation was recorded with. Every other
    # expectation must still come out as predicted to be "as recorded".
    recorded: dict[str, str] = field(default_factory=dict)


# -- checks -------------------------------------------------------------------


def _accepted(session: LabSession) -> list[dict[str, Any]]:
    return [i for i in session.lab.spy.intents if i["status"] == "accepted"]


def _toggles(session: LabSession) -> int:
    return sum(1 for i in _accepted(session) if i["service"] == "toggle")


def _decoded_notches(session: LabSession, since: int = 0) -> int:
    return sum(
        row["data"]["notches"]
        for row in session.timeline
        if row["layer"] == "decoded"
        and row["data"]["type"] == "rotate"
        and row["tick"] >= since
    )


def _firmware_completed(session: LabSession, since: int = 0) -> int:
    total = 0
    for device in session.devices.values():
        if isinstance(device.profile, E2490Profile):
            for intent in device.profile.intents:
                role = (intent.endpoint - 1) % 3
                if (
                    intent.event_name == "MultiPressComplete"
                    and role in ROLE_NAME
                    and intent.fw_tick >= since
                ):
                    total += intent.count or 0
    return total


def _equal(name: str, got: Any, want: Any) -> dict[str, Any]:
    return {"held": got == want, "detail": {name: got, "expected": want}}


def _second_gesture_exact(session: LabSession) -> dict[str, Any]:
    return _equal(
        "production_notches",
        _decoded_notches(session, 3000),
        _firmware_completed(session, 3000),
    )


def _one_toggle(session: LabSession) -> dict[str, Any]:
    return _equal("toggles", _toggles(session), 1)


def _both_gestures_act(session: LabSession) -> dict[str, Any]:
    return _equal("toggles", _toggles(session), 2)


SINGLE_AT = 1100  # the deliberate single press of ``_after_overflow``


def _only_the_single_acts(session: LabSession) -> dict[str, Any]:
    """One toggle, and it comes from the single press: none before it was pressed."""
    ticks = [
        row["tick"]
        for row in session.timeline
        if row["layer"] == "service_intent"
        and row["data"]["status"] == "accepted"
        and row["data"]["service"] == "toggle"
    ]
    return {
        "held": len(ticks) == 1 and ticks[0] >= SINGLE_AT,
        "detail": {"toggle_ticks": ticks, "single_press_at": SINGLE_AT},
    }


def _light_followed_rotation(session: LabSession) -> dict[str, Any]:
    final = session.lab.registry.target("light.lab").value()
    expected = 128 - _firmware_completed(session) * STEP_UNITS  # direction 1 dims
    return {
        "held": abs(final - expected) <= 3,
        "detail": {"final": final, "expected": round(expected, 1)},
    }


def _final_brightness_matches(session: LabSession) -> dict[str, Any]:
    final = session.lab.registry.target("light.lab").value()
    expected = 100 + _firmware_completed(session) * STEP_UNITS  # direction 0 brightens
    return {
        "held": abs(final - expected) <= 3,
        "detail": {"final": final, "expected": round(expected, 1)},
    }


# -- builders -------------------------------------------------------------------


def _finish(session: LabSession) -> dict[str, Any]:
    with session:
        session.settle()
        return session.recording()


def _wheel(faults: list[dict[str, Any]] | None = None, **light: Any) -> LabSession:
    session = LabSession(id="experiment", assumptions=Assumptions(faults=faults or []))
    session.add_e2490("wheel", NODE)
    session.add_target(
        "light", "light.lab", **({"on": True, "brightness": 128} | light)
    )
    return session


def _reconnect() -> dict[str, Any]:
    session = _wheel(faults=[{"kind": "outage", "from": 100, "to": 2000}])
    session.add_binding(LIGHT)
    wheel = session.handles["wheel"]
    wheel.rotate(1, 6, at=3)
    session.transport("disconnected", at=100)
    session.transport("connected", at=2000)
    session.transport("nodes", at=2000)
    wheel.rotate(1, 3, at=3000)
    return _finish(session)


def _duplicate_initial() -> dict[str, Any]:
    fault = {"kind": "duplicate", "event": "initial_press", "nth": 1}
    session = _wheel(faults=[fault])
    session.add_binding(LIGHT)
    session.handles["wheel"].rotate(1, 1, at=3)
    return _finish(session)


def _pair(
    button_response: str, faults: list[dict[str, Any]] | None = None
) -> LabSession:
    session = LabSession(id="experiment", assumptions=Assumptions(faults=faults or []))
    session.add_e2489("pair", PAIR)
    session.add_target("light", "light.lab", on=True, brightness=128)
    session.add_binding(
        {
            "node_id": PAIR,
            "endpoint": 1,
            "target": "light.lab",
            "click_action": "toggle",
            "button_response": button_response,
        }
    )
    return session


def _duplicate_complete() -> dict[str, Any]:
    fault = {"kind": "duplicate", "event": "multi_press_complete", "nth": 1}
    session = _pair("multi_press", [fault])
    session.handles["pair"].click("ep1", at=50)
    return _finish(session)


def _after_overflow(response: str) -> Callable[[], dict[str, Any]]:
    def build() -> dict[str, Any]:
        session = _pair(response)
        pair = session.handles["pair"]
        pair.click("ep1", at=50, count=3)  # three presses: past MultiPressMax
        pair.click("ep1", at=SINGLE_AT)  # one deliberate press right after
        return _finish(session)

    return build


def _rotation_across_press() -> dict[str, Any]:
    session = _wheel()
    session.add_binding({**LIGHT, "click_action": "none"})
    wheel = session.handles["wheel"]
    wheel.click("center", at=50, hold=40)  # its Complete lands at about tick 620
    wheel.rotate(1, 6, at=300)  # a gesture that starts before it and ends after
    return _finish(session)


def _reverse_inside_batches() -> dict[str, Any]:
    session = _wheel()
    session.add_binding(LIGHT)
    wheel = session.handles["wheel"]
    wheel.rotate(1, 3, at=3)
    wheel.rotate(0, 2, at=100)  # before the first publication
    wheel.rotate(1, 3, at=2000)
    wheel.rotate(0, 2, at=2520)  # after the first Ongoing
    wheel.rotate(1, 3, at=4000)
    wheel.rotate(0, 2, at=5100)  # after the batch completed
    return _finish(session)


def _late_echo() -> dict[str, Any]:
    session = LabSession(id="experiment")
    session.add_e2490("wheel", NODE)
    session.add_target("light", "light.lab", on=True, brightness=100, echo_delay=2.0)
    session.add_binding(LIGHT)
    wheel = session.handles["wheel"]
    wheel.rotate(0, 3, at=3)
    wheel.rotate(0, 3, at=1700)  # about 1.6 s later, while the first echo is on its way
    return _finish(session)


EXPERIMENTS: dict[str, Experiment] = {
    e.id: e
    for e in (
        Experiment(
            "reconnect_lost_events",
            "Reports lost during a Matter outage leave a stale credit",
            "After a link outage that swallows the end of a gesture, does the next "
            "gesture on that endpoint count exactly?",
            _reconnect,
            {"second_gesture_exact": "violated"},
            {"second_gesture_exact": _second_gesture_exact},
            needs_hardware="whether a real outage loses those reports or the server "
            "replays them after the resubscribe",
        ),
        Experiment(
            "duplicate_initial_press",
            "A repeated InitialPress in a one-notch gesture",
            "Is a duplicated delivery of the first event absorbed or counted twice?",
            _duplicate_initial,
            {"notch_conservation": "violated"},
            invariants=("notch_conservation", "no_leak", "all_idle"),
            needs_hardware="whether the transport ever repeats an event (look for "
            "repeated event_number in a real stream)",
        ),
        Experiment(
            "duplicate_complete_click",
            "A repeated MultiPressComplete of a single click",
            "Does a duplicated completion run the click action twice?",
            _duplicate_complete,
            {"one_toggle": "violated"},
            {"one_toggle": _one_toggle},
            needs_hardware="whether the transport ever repeats an event",
        ),
        Experiment(
            "fast_single_after_overflow",
            "A single press right after a triple press, fast response",
            "Does the deliberate single press after an overflowing triple press act?",
            _after_overflow("fast"),
            {"both_gestures_act": "violated"},
            {"both_gestures_act": _both_gestures_act},
            needs_hardware="how often a user presses again within two seconds of an "
            "overflow",
        ),
        Experiment(
            "multi_press_single_after_overflow",
            "The same sequence with the completed-click response (control)",
            "With the normal response, does only the single press act, once?",
            _after_overflow("multi_press"),
            {"only_the_single_acts": "held"},
            {"only_the_single_acts": _only_the_single_acts},
        ),
        Experiment(
            "rotation_across_centre_press",
            "A rotation gesture that spans a centre press",
            "Does the light follow every notch of a gesture a centre press interrupts?",
            _rotation_across_press,
            {"light_followed_rotation": "violated"},
            {"light_followed_rotation": _light_followed_rotation},
            needs_hardware="whether users turn and press at the same time",
            note="Refuted, and the branch was probably not exercised. "
            "The press was decoded (tick 620) and the rotation after it "
            "was applied in full. The hold-off covers only rotations that began "
            "before the press's InitialPress; a batch publishes 500 ticks after its "
            "first impulse and a press completes at least 520 ticks after its release, "
            "so under the modelled timing no such rotation is still pending. The "
            "branch may be unreachable here; a real device could still reach it.",
            recorded={"light_followed_rotation": "held_everywhere"},
        ),
        Experiment(
            "reverse_inside_batches",
            "A reversal before, inside and after a batch (control)",
            "Does the notch count per direction hold at every phase of a reversal?",
            _reverse_inside_batches,
            {"notch_conservation": "held"},
            invariants=(
                "notch_conservation",
                "no_stale_engine_state",
                "no_leak",
                "all_idle",
            ),
        ),
        Experiment(
            "late_own_echo",
            "Two gestures while the first state report is still on its way",
            "Does the light end where the notches say when a report arrives 2 s late?",
            _late_echo,
            {"final_brightness_matches": "violated"},
            {"final_brightness_matches": _final_brightness_matches},
            needs_hardware="the real delay of a light's state report, for example a "
            "Zigbee group",
            note="Refuted for this timing: the light ended within one unit of the "
            "notches (146 against 145.9) with the echo 2 s late. Other delays, "
            "transitions and group echoes are untried.",
            recorded={"final_brightness_matches": "held_everywhere"},
        ),
    )
}


def run_experiment(experiment: Experiment) -> dict[str, Any]:
    """Sweep the experiment and compare every expectation with its prediction."""
    result = sweep(
        experiment.build(), invariants=experiment.invariants, checks=experiment.checks
    )
    expected_class = {"violated": "violated_in_grid", "held": "held_everywhere"}
    table = []
    for finding in result["findings"]:
        predicted = experiment.prediction.get(finding["name"], "held")
        table.append(
            {
                "name": finding["name"],
                "predicted": predicted,
                "observed": finding["classification"],
                "prediction_met": finding["classification"]
                == expected_class[predicted],
                "detail": finding["detail"],
            }
        )
    settled = all(r["verdict"] != "unsettled" for r in result["runs"])
    met = settled and all(row["prediction_met"] for row in table)
    # The recorded outcome: the class a refuted expectation was recorded with, the
    # predicted one for every other. A run that did not settle is never as recorded.
    as_recorded = settled and all(
        row["observed"]
        == experiment.recorded.get(row["name"], expected_class[row["predicted"]])
        for row in table
    )
    return {
        "experiment": experiment.id,
        "title": experiment.title,
        "question": experiment.question,
        "needs_hardware": experiment.needs_hardware,
        "note": experiment.note,
        "hardware_claim": "none",
        "outcomes": table,
        "settled": settled,
        "all_predictions_met": met,
        "as_recorded": as_recorded,
        "sweep": result,
    }
