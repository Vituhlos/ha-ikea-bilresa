"""AL-01d: the experiment pack, its outcomes and the contracts it produced.

Every experiment states what it expects before it runs. Four predictions of a defect
came true under every tick length tried (the tie order changed no run), one
control held, one control of reversals held, and two predictions of a defect were
refuted. The table below pins all of that, so a change in the integration or in the
models shows up as a diff.

The defects are *violated in the grid of assumptions tried* (nothing more); two
of them (the outage and the duplicate) are faults of the lab's delivery model,
which no physical device has
been seen to show. None of this is a result about hardware.
"""

from __future__ import annotations

import functools
import json
from typing import Any

import pytest

from tests.lab.agentlab import __main__ as cli
from tests.lab.agentlab.experiments import EXPERIMENTS, run_experiment
from tests.lab.agentlab.recording import Assumptions, validate
from tests.lab.agentlab.session import run

from .known_issues import (
    SUSPECTED_DUPLICATE_COMPLETE_RUNS_TWICE,
    SUSPECTED_DUPLICATE_INITIAL_COUNTED_TWICE,
    SUSPECTED_FAST_SINGLE_SWALLOWED_AFTER_OVERFLOW,
    SUSPECTED_STALE_CREDIT_AFTER_OUTAGE,
)

# experiment -> (expectation, class the sweep found, prediction came true)
TABLE = {
    "reconnect_lost_events": ("second_gesture_exact", "violated_in_grid", True),
    "duplicate_initial_press": ("notch_conservation", "violated_in_grid", True),
    "duplicate_complete_click": ("one_toggle", "violated_in_grid", True),
    "fast_single_after_overflow": ("both_gestures_act", "violated_in_grid", True),
    "multi_press_single_after_overflow": (
        "only_the_single_acts",
        "held_everywhere",
        True,
    ),
    "rotation_across_centre_press": (
        "light_followed_rotation",
        "held_everywhere",
        False,
    ),
    "reverse_inside_batches": ("notch_conservation", "held_everywhere", True),
    "late_own_echo": ("final_brightness_matches", "held_everywhere", False),
}


@functools.cache
def result(name: str) -> dict[str, Any]:
    return run_experiment(EXPERIMENTS[name])


def outcome(name: str, expectation: str) -> dict[str, Any]:
    return next(o for o in result(name)["outcomes"] if o["name"] == expectation)


def test_the_pack_is_what_the_table_says() -> None:
    assert set(EXPERIMENTS) == set(TABLE)


@pytest.mark.parametrize("name", TABLE)
def test_an_experiment_replays_and_its_outcome_is_the_pinned_one(name: str) -> None:
    experiment = EXPERIMENTS[name]
    recording = experiment.build()
    validate(recording)
    first, second = (run(recording, checks=experiment.checks) for _ in range(2))
    assert first.digest == second.digest  # the same recording, the same run
    expectation, observed, met = TABLE[name]
    found = result(name)
    assert found["hardware_claim"] == "none"
    assert outcome(name, expectation)["observed"] == observed
    assert outcome(name, expectation)["prediction_met"] is met
    assert found["all_predictions_met"] is met
    assert found["as_recorded"] is True
    # the checks the experiment did not predict anything about must hold
    others = [o for o in found["outcomes"] if o["name"] != expectation]
    assert all(o["observed"] == "held_everywhere" for o in others)


@pytest.mark.parametrize("name", TABLE)
def test_a_refuted_prediction_carries_a_note_and_a_defect_names_its_hardware_question(
    name: str,
) -> None:
    experiment = EXPERIMENTS[name]
    _, observed, met = TABLE[name]
    assert bool(experiment.note) is (not met)
    if observed == "violated_in_grid":
        assert experiment.needs_hardware


def test_the_sweep_behind_a_finding_covers_six_assumption_combinations() -> None:
    sweep = result("reconnect_lost_events")["sweep"]
    assert len(sweep["runs"]) == 6
    assert sweep["caveat"].startswith("held_everywhere / violated_in_grid mean")
    assert {f["physical_confirmation"] for f in sweep["findings"]} == {"none"}


# -- the contracts the pack produced: the expected behaviour, failing today --


def _holds(name: str) -> None:
    expectation, _, _ = TABLE[name]
    got = outcome(name, expectation)
    assert got["observed"] == "held_everywhere", got["detail"]


@SUSPECTED_STALE_CREDIT_AFTER_OUTAGE
def test_a_lost_gesture_does_not_cost_the_next_one_a_notch() -> None:
    _holds("reconnect_lost_events")


@SUSPECTED_DUPLICATE_INITIAL_COUNTED_TWICE
def test_a_repeated_initial_press_is_not_a_second_notch() -> None:
    _holds("duplicate_initial_press")


@SUSPECTED_DUPLICATE_COMPLETE_RUNS_TWICE
def test_a_repeated_completion_does_not_toggle_twice() -> None:
    _holds("duplicate_complete_click")


@SUSPECTED_FAST_SINGLE_SWALLOWED_AFTER_OVERFLOW
def test_a_single_press_after_an_overflow_acts() -> None:
    _holds("fast_single_after_overflow")


# -- the command line --


def test_the_cli_lists_and_runs_experiments(capsys, tmp_path) -> None:
    assert cli.main(["experiment", "list"]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert [e["id"] for e in listing] == list(TABLE)
    assert (
        cli.main(["experiment", "run", "duplicate_initial_press"]) == 0
    )  # as predicted
    printed = json.loads(capsys.readouterr().out)
    assert (
        printed[0]["all_predictions_met"] is True
        and printed[0]["hardware_claim"] == "none"
    )
    out = tmp_path / "late.json"
    # refuted as recorded: not a failure, except under --strict
    assert cli.main(["experiment", "run", "late_own_echo", "--out", str(out)]) == 0
    late = json.loads(out.read_text(encoding="utf-8"))[0]
    assert late["note"].startswith("Refuted") and late["as_recorded"] is True
    assert late["all_predictions_met"] is False
    assert (
        cli.main(["experiment", "run", "late_own_echo", "--strict", "--out", str(out)])
        == 1
    )
    assert cli.main(["experiment", "run", "nope"]) == 2
    assert cli.main(["experiment", "run"]) == 2


# -- gate 2: honesty about what a run covered --


def test_a_replay_that_stops_before_the_production_timers_is_unsettled() -> None:
    recording = EXPERIMENTS["late_own_echo"].build()
    shorter = Assumptions.from_dict(
        {**recording["assumptions"], "seconds_per_tick": "1/4096"}
    )
    report = run(recording, assumptions=shorter)
    assert report.verdict == "unsettled"  # the echo timers had not fired yet


def test_fast_forward_gives_the_same_digest_as_stepping(monkeypatch) -> None:
    from tests.lab.agentlab import session as session_module

    recording = EXPERIMENTS["late_own_echo"].build()
    odd = Assumptions.from_dict(
        {**recording["assumptions"], "seconds_per_tick": "1/950"}
    )
    skipped = run(recording, assumptions=odd).digest
    monkeypatch.setattr(session_module, "QUIET_TICKS", 10**9)  # never skips
    assert run(recording, assumptions=odd).digest == skipped


def test_the_sweep_says_whether_the_tie_order_was_exercised() -> None:
    assert result("reconnect_lost_events")["sweep"]["tie_order_exercised"] is False


def test_an_unsettled_sweep_is_never_as_recorded(monkeypatch) -> None:
    from tests.lab.agentlab import experiments

    def unsettled(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {"runs": [{"verdict": "unsettled"}], "findings": []}

    monkeypatch.setattr(experiments, "sweep", unsettled)
    refuted = EXPERIMENTS["late_own_echo"]  # carries a note
    assert experiments.run_experiment(refuted)["as_recorded"] is False


def test_a_refutation_with_a_failed_control_is_not_as_recorded(monkeypatch) -> None:
    from tests.lab.agentlab import experiments

    def swept(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {
            "runs": [{"verdict": "violated"}],
            "findings": [  # the refutation reproduces, but a control check fails
                {
                    "name": "final_brightness_matches",
                    "classification": "held_everywhere",
                    "detail": {},
                },
                {
                    "name": "all_idle",
                    "classification": "violated_in_grid",
                    "detail": {},
                },
            ],
        }

    monkeypatch.setattr(experiments, "sweep", swept)
    late = experiments.run_experiment(EXPERIMENTS["late_own_echo"])
    assert late["as_recorded"] is False


def test_a_recorded_class_goes_with_every_note() -> None:
    for experiment in EXPERIMENTS.values():
        assert bool(experiment.note) is bool(experiment.recorded), experiment.id
        assert set(experiment.recorded) <= set(experiment.prediction), experiment.id


class _Timeline:
    def __init__(self, ticks: list[int]) -> None:
        data = {"service": "toggle", "status": "accepted"}
        self.timeline = [
            {"layer": "service_intent", "tick": t, "data": data} for t in ticks
        ]


@pytest.mark.parametrize(
    ("ticks", "held"),
    [([1150], True), ([600], False), ([600, 1150], False), ([], False)],
)
def test_only_a_toggle_after_the_single_press_counts(
    ticks: list[int], held: bool
) -> None:
    from tests.lab.agentlab.experiments import _only_the_single_acts

    found = _only_the_single_acts(_Timeline(ticks))  # type: ignore[arg-type]
    assert found["held"] is held


def test_a_violated_relation_fails_the_fuzz_run(monkeypatch, capsys) -> None:
    def broken(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {
            "findings": {},
            "baseline": {"differs": []},
            "metamorphic": {"rename": {"held": 0, "violated": 1}},
        }

    monkeypatch.setattr(cli, "fuzz", broken)
    monkeypatch.setattr(cli.corpus_module, "compare", lambda result: None)
    for extra in ([], ["--strict"]):
        args = ["fuzz", "--seeds", "0:1", "--v2", "--metamorphic", *extra]
        assert cli.main(args) == cli.EXIT["violated"]
    capsys.readouterr()


@pytest.mark.parametrize("kind", ["unsettled", "refused", "budget"])
def test_a_seed_without_a_verdict_fails_the_fuzz_run(
    kind: str, monkeypatch, capsys
) -> None:
    def silent(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        counts = {"unsettled": 0, "refused": 0, "budget": 0, kind: 1}
        return {"findings": {}, "baseline": {"differs": []}, "not_a_finding": counts}

    monkeypatch.setattr(cli, "fuzz", silent)
    monkeypatch.setattr(cli.corpus_module, "compare", lambda result: None)
    assert cli.main(["fuzz", "--seeds", "0:1"]) == cli.EXIT["violated"]
    capsys.readouterr()
