"""E2489 firmware profile against the phase-4 emulation results.

Three independent layers:

* every stored emulation case is reproduced exactly (events and internal packets);
* the cases named in the F4 report are also written out here as literals, so the
  claims of the report do not rest on the fixture file alone;
* mutation tests break one rule of the model at a time and require the oracle to
  fail, which proves a green run is not an artefact of the comparison.

Everything here is simulation (``firmware_emulated``), not a recording from a
physical device.
"""

from __future__ import annotations

import pytest

from .firmware.contracts import EVENT_IDS
from .firmware.e2489 import DEFAULT_RULES, run_e2489
from .firmware.oracle import (
    MUTANTS,
    failing_cases,
    inputs_from_edges,
    load_fixture,
    observed,
    packets,
    run_case,
)

CASES = load_fixture()["cases"]
I, S, L, R, O, C = (  # noqa: E741
    "InitialPress",
    "ShortRelease",
    "LongPress",
    "LongRelease",
    "MultiPressOngoing",
    "MultiPressComplete",
)


def test_event_ids_are_the_matter_switch_ids() -> None:
    """Literals from the Matter Switch cluster, not read from the code under test."""
    assert EVENT_IDS == {
        "InitialPress": 1,
        "LongPress": 2,
        "ShortRelease": 3,
        "LongRelease": 4,
        "MultiPressOngoing": 5,
        "MultiPressComplete": 6,
    }


def test_the_fixture_holds_all_47_phase_4_cases() -> None:
    ids = [case["case_id"] for case in CASES]
    assert len(ids) == 47
    assert len(set(ids)) == 47


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["case_id"])
def test_reproduces_the_emulation(case: dict) -> None:
    """Endpoint, event, count, tick and order of every request, and the packets."""
    profile = run_case(case)
    assert observed(profile) == [tuple(event) for event in case["events"]]
    assert packets(profile) == case["internal"]
    assert [i.event_id for i in profile.intents] == [
        EVENT_IDS[event[2]] for event in case["events"]
    ]


def test_a_gated_off_profile_still_scans_but_publishes_nothing() -> None:
    case = next(c for c in CASES if c["case_id"] == "gate-disabled")
    profile = run_case(case)
    assert profile.intents == []
    assert len(profile.internal_packets) == 3


# -- the report's own statements, written out as literals ---------------------


def _edges(line: int, *pairs: tuple[int, int]) -> list[list[int]]:
    return [[tick, line, pressed] for tick, pressed in pairs]


def _run(line: int, pairs: list[tuple[int, int]], through: int) -> list[tuple]:
    profile = run_e2489(inputs_from_edges(_edges(line, *pairs)), through)
    return observed(profile)


def _ev(line: int, *events: tuple[int, str, int | None]) -> list[tuple]:
    return [(tick, line, name, count) for tick, name, count in events]


CLICK1 = [(1, 1), (61, 0)]
CLICK2 = [*CLICK1, (141, 1), (201, 0)]
CLICK3 = [*CLICK2, (281, 1), (341, 0)]
CLICK4 = [*CLICK3, (421, 1), (481, 0)]
DOUBLE = ((220, I, None), (220, O, 2), (220, S, None))


@pytest.mark.parametrize("line", [1, 2])
class TestReportLiterals:
    def test_single_double_triple_four_and_the_next_single(self, line: int) -> None:
        assert _run(line, CLICK1, 620) == _ev(
            line, (20, I, None), (80, S, None), (600, C, 1)
        )
        assert _run(line, CLICK2, 760) == _ev(
            line, (20, I, None), (80, S, None), *DOUBLE, (740, C, 2)
        )
        # Three and four presses end in Complete(0), never in a click.
        assert _run(line, CLICK3, 900) == _ev(
            line, (20, I, None), (80, S, None), *DOUBLE, (880, C, 0)
        )
        assert _run(line, CLICK4, 1040) == _ev(
            line, (20, I, None), (80, S, None), *DOUBLE, (1020, C, 0)
        )
        again = [*CLICK3, (901, 1), (961, 0)]
        assert _run(line, again, 1520)[6:] == _ev(
            line, (920, I, None), (980, S, None), (1500, C, 1)
        )

    def test_hold_boundary_34_35(self, line: int) -> None:
        assert _run(line, [(1, 1)], 700) == _ev(line, (20, I, None))
        assert _run(line, [(1, 1)], 720) == _ev(line, (20, I, None), (720, L, None))
        assert _run(line, [(1, 1), (761, 0)], 900) == _ev(
            line, (20, I, None), (720, L, None), (780, R, None)
        )
        # Released at the 34th pass: a click. At the 35th: a LongRelease with no
        # LongPress before it. After it: the normal hold and release.
        assert _run(line, [(1, 1), (699, 0)], 1240) == _ev(
            line, (20, I, None), (700, S, None), (1220, C, 1)
        )
        assert _run(line, [(1, 1), (719, 0)], 760) == _ev(
            line, (20, I, None), (720, R, None)
        )
        assert _run(line, [(1, 1), (721, 0)], 760) == _ev(
            line, (20, I, None), (720, L, None), (740, R, None)
        )

    def test_multi_press_window_25_26(self, line: int) -> None:
        assert _run(line, CLICK1, 580) == _ev(line, (20, I, None), (80, S, None))
        assert _run(line, CLICK1, 600) == _ev(
            line, (20, I, None), (80, S, None), (600, C, 1)
        )
        # A press first seen in pass 25 or 26 still joins the first click.
        for press, release, tick in ((579, 639, 640), (599, 659, 660)):
            assert _run(line, [*CLICK1, (press, 1), (release, 0)], 1180) == _ev(
                line,
                (20, I, None),
                (80, S, None),
                (tick, I, None),
                (tick, O, 2),
                (tick, S, None),
                (tick + 520, C, 2),
            )
        # One tick later it starts a new gesture.
        assert _run(line, [*CLICK1, (601, 1), (661, 0)], 1220) == _ev(
            line,
            (20, I, None),
            (80, S, None),
            (600, C, 1),
            (620, I, None),
            (680, S, None),
            (1200, C, 1),
        )

    def test_a_pulse_shifted_by_two_ticks_changes_the_sampled_length(
        self, line: int
    ) -> None:
        assert _run(line, [(19, 1), (715, 0)], 1260) == _ev(
            line, (20, I, None), (720, R, None)
        )
        assert _run(line, [(21, 1), (717, 0)], 1260) == _ev(
            line, (40, I, None), (720, S, None), (1240, C, 1)
        )

    def test_a_pulse_between_two_scans_is_never_seen(self, line: int) -> None:
        assert _run(line, [(1, 1), (19, 0)], 80) == []


def test_both_buttons_at_once_are_scanned_ep2_first() -> None:
    edges = [[1, 1, 1], [1, 2, 1], [61, 1, 0], [61, 2, 0]]
    got = observed(run_e2489(inputs_from_edges(edges), 620))
    assert got == [
        (20, 2, I, None),
        (20, 1, I, None),
        (80, 2, S, None),
        (80, 1, S, None),
        (600, 2, C, 1),
        (600, 1, C, 1),
    ]


# -- mutation tests: a broken rule must make the oracle fail ------------------


def test_the_unmutated_rules_pass_every_case() -> None:
    assert failing_cases(DEFAULT_RULES) == []


@pytest.mark.parametrize("name", MUTANTS)
def test_a_mutated_rule_fails_the_golden_cases(name: str) -> None:
    assert failing_cases(MUTANTS[name]) != [], f"mutant {name!r} survived"
