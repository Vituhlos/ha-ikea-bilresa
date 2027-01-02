"""E2490 firmware profile against the phase-5 emulation results.

* every stored emulation case is reproduced (events, ticks, directions, queue
  ticks, selectors, indicator requests, slot diagnostics) and leaves no batch open;
* the same scenarios, where they are regular, are run again as electrical inputs
  and a clock only, which exercises the profile's own sampling grid;
* mutation tests break one rule of the model at a time and require the oracle to
  fail, so a green run is not an artefact of the comparison.

Everything here is simulation (``firmware_emulated``), not a recording from a
physical device.
"""

from __future__ import annotations

import pytest

from .firmware.e2490 import E2490_PROFILE, E2490Rules
from .firmware.oracle_e2490 import (
    decoder_failures,
    decoder_load,
    electrical_failures,
    electrical_mismatches,
    electrical_stimulus,
    failing_cases,
    load_fixture,
    mismatches,
    report_statement_failures,
    run_electrical,
    run_plan,
)

CASES = load_fixture()["cases"]


def test_the_fixture_holds_all_53_phase_5_cases() -> None:
    ids = [case["case_id"] for case in CASES]
    assert len(ids) == 53
    assert len(set(ids)) == 53


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["case_id"])
def test_reproduces_the_emulation(case: dict) -> None:
    """Every stored expectation of the case is met and no batch is left open."""
    assert mismatches(case, run_plan(case)) == {}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["case_id"])
def test_no_stored_case_touches_an_extrapolated_request(case: dict) -> None:
    profile = run_plan(case)
    assert not any(i.extrapolated for i in profile.intents), case["case_id"]
    assert profile.assumptions == [], case["case_id"]


def test_the_two_events_a_complete_can_differ_in_order() -> None:
    """The report's two orders of one tick give different results (not a mutant)."""
    assert failing_cases(tie_order="timer-first") != []
    assert failing_cases(tie_order="input-first") == []


REGULAR = [case for case in CASES if electrical_stimulus(case) is not None]


def test_enough_scenarios_are_regular_to_make_the_electrical_run_meaningful() -> None:
    assert len(REGULAR) >= 25


@pytest.mark.parametrize("case", REGULAR, ids=lambda case: case["case_id"])
def test_the_same_scenario_as_electrical_inputs_and_a_clock(case: dict) -> None:
    """The profile's own sampling grid and timers reproduce the scenario."""
    profile = run_electrical(case)
    assert profile is not None and profile.is_idle()
    assert electrical_mismatches(case, profile) == {}


# -- mutation tests: a broken rule must make the oracle fail --------------------

MUTANTS = {
    "batch-499": E2490Rules(batch_period=499),
    "batch-501": E2490Rules(batch_period=501),
    "cap-17": E2490Rules(count_max=17),
    "cap-19": E2490Rules(count_max=19),
    "one-step-per-impulse": E2490Rules(impulse_steps=1),
    "three-steps-per-impulse": E2490Rules(impulse_steps=3),
    "scan-period-10": E2490Rules(scan_period=10),
    "scan-period-40": E2490Rules(scan_period=40),
    "window-24": E2490Rules(window_passes=24),
    "window-26": E2490Rules(window_passes=26),
    "hold-34": E2490Rules(hold_passes=34),
    "hold-36": E2490Rules(hold_passes=36),
    "center-max-2": E2490Rules(center_max=2),
    "center-max-4": E2490Rules(center_max=4),
    "group-window-1": E2490Rules(group_window_passes=1),
    "group-window-3": E2490Rules(group_window_passes=3),
    "endpoint-pinned-when-the-batch-opens": E2490Rules(
        resolve_endpoint_when_publishing=False
    ),
    "opposite-count-not-cleared": E2490Rules(clear_opposite_count=False),
    "diagonal-moves-the-phase": E2490Rules(diagonal_keeps_phase=False),
}


def test_the_unmutated_rules_pass_every_case() -> None:
    assert failing_cases() == []
    assert E2490_PROFILE.pid == 0x8000


def test_the_decoder_state_follows_the_emulations_ram_writes() -> None:
    """Accepted phase and the two direction counts, tick by tick, for 48 scenarios.

    The golden cases cannot tell the decoder's rules apart (several rule sets give the
    same events); the RAM writes in the logs can."""
    assert len(decoder_load()["cases"]) == 48
    assert decoder_failures() == []


def test_the_report_statements_hold_for_the_unmutated_rules() -> None:
    assert report_statement_failures() == []


@pytest.mark.parametrize("name", MUTANTS)
def test_a_mutated_rule_fails_the_golden_cases(name: str) -> None:
    """The stored expectations, the report's tick statements, the electrical run or
    the decoder state of the logs must notice."""
    rules = MUTANTS[name]
    assert (
        failing_cases(rules)
        or report_statement_failures(rules)
        or electrical_failures(rules)
        or decoder_failures(rules)
    ), f"mutant {name!r} survived"
