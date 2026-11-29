"""E2490 profile: new sequences, generated sequences, refusals and independence.

The hand-derived sequences are not in the stored emulation cases. Their expected
requests were worked out from the rules of the F5 report (a sample every tick, two
steps per impulse, a batch timer of 500 ticks, a cap of 18, scans every 20 ticks)
and written down before the profile ran, so the code under test did not make them.
The generated sequences are checked against an independent decoder and against
invariants, not against stored outputs.
"""

from __future__ import annotations

import ast
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import random
import re

import pytest

from .firmware import contracts, e2490, oracle_e2490
from .firmware.contracts import (
    FirmwareInput,
    InconsistentTimeError,
    InvalidInputError,
    ProfileIdentityError,
    UnsupportedInputError,
)
from .firmware.e2490 import E2490_PROFILE, E2490Profile, run_e2490
from .firmware.oracle_e2490 import FIXTURE, load_fixture
from .test_fw_e2490_oracle import MUTANTS

I, S, L, R, O, C = (  # noqa: E741
    "InitialPress",
    "ShortRelease",
    "LongPress",
    "LongRelease",
    "MultiPressOngoing",
    "MultiPressComplete",
)
PACKAGE = Path(__file__).parent / "firmware"
FORWARD = (1, 0, 2, 3)  # levels of one electrical cycle, direction 1: 11 01 00 10 11
BACKWARD = (2, 0, 1, 3)  # direction 0: 11 10 00 01 11


def ab(tick, level) -> FirmwareInput:
    return FirmwareInput("electrical_ab", tick, "ab", level)


def button(tick, source, pressed) -> FirmwareInput:
    return FirmwareInput("gpio_button", tick, source, 0 if pressed else 1)


def cycles(start: int, direction: int, count: int = 1, step: int = 2):
    """AB edges of ``count`` full electrical cycles, one edge every ``step`` ticks."""
    levels = FORWARD if direction == 1 else BACKWARD
    return [
        ab(start + step * (index * 4 + phase), level)
        for index in range(count)
        for phase, level in enumerate(levels)
    ]


def run(inputs, through, **kwargs) -> E2490Profile:
    return run_e2490(inputs, through, **kwargs)


def events(profile: E2490Profile) -> list[tuple]:
    return [(i.fw_tick, i.endpoint, i.event_name, i.count) for i in profile.intents]


# (name, inputs, through tick, expected requests)
NOVEL = [
    (
        "one forward cycle: two impulses in one batch on EP2",
        cycles(3, 1),
        1100,
        [
            (6, 2, I, None),
            (6, 2, S, None),
            (506, 2, I, None),
            (506, 2, O, 2),
            (506, 2, S, None),
            (1006, 2, C, 2),
        ],
    ),
    (
        "one backward cycle: the other direction, EP1",
        cycles(3, 0),
        1100,
        [
            (6, 1, I, None),
            (6, 1, S, None),
            (506, 1, I, None),
            (506, 1, O, 2),
            (506, 1, S, None),
            (1006, 1, C, 2),
        ],
    ),
    (
        "twenty impulses before the first deadline are capped at 18",
        cycles(3, 1, 10),
        1100,
        [
            (6, 2, I, None),
            (6, 2, S, None),
            (506, 2, I, None),
            (506, 2, O, 18),
            (506, 2, S, None),
            (1006, 2, C, 18),
        ],
    ),
    (
        "impulses after the first publication give a second Ongoing",
        [*cycles(3, 1), *cycles(603, 1)],
        2000,
        [
            (6, 2, I, None),
            (6, 2, S, None),
            (506, 2, I, None),
            (506, 2, O, 2),
            (506, 2, S, None),
            (1006, 2, I, None),
            (1006, 2, O, 4),
            (1006, 2, S, None),
            (1506, 2, C, 4),
        ],
    ),
    (
        "a single click of the centre button, EP3",
        [button(1, "center", True), button(61, "center", False)],
        700,
        [(20, 3, I, None), (80, 3, S, None), (600, 3, C, 1)],
    ),
    (
        "five centre clicks: Ongoing stops at 3 and the Complete is 0",
        [
            button(t, "center", pressed)
            for t, pressed in (
                (1, True),
                (61, False),
                (141, True),
                (201, False),
                (281, True),
                (341, False),
                (421, True),
                (481, False),
                (561, True),
                (621, False),
            )
        ],
        1200,
        [
            (20, 3, I, None),
            (80, 3, S, None),
            (220, 3, I, None),
            (220, 3, O, 2),
            (220, 3, S, None),
            (360, 3, I, None),
            (360, 3, O, 3),
            (360, 3, S, None),
            (1160, 3, C, 0),
        ],
    ),
    (
        "a group click after the impulses and before the publication: EP5",
        [*cycles(3, 1), button(21, "group", True), button(41, "group", False)],
        1100,
        [
            (6, 2, I, None),
            (6, 2, S, None),
            (506, 5, I, None),
            (506, 5, O, 2),
            (506, 5, S, None),
            (1006, 5, C, 2),
        ],
    ),
    (
        "with group 2 inactive a group click skips it: rotation lands on EP8",
        [button(1, "group", True), button(21, "group", False), *cycles(123, 1)],
        1300,
        [
            (126, 8, I, None),
            (126, 8, S, None),
            (626, 8, I, None),
            (626, 8, O, 2),
            (626, 8, S, None),
            (1126, 8, C, 2),
        ],
    ),
]
INACTIVE_2 = (True, False, True)


def run_novel(inputs, through, **kwargs) -> list[tuple]:
    groups = INACTIVE_2 if inputs and inputs[0].source == "group" else (True,) * 3
    return events(run(inputs, through, active_groups=groups, **kwargs))


@pytest.mark.parametrize(
    ("inputs", "through", "expected"),
    [case[1:] for case in NOVEL],
    ids=[case[0] for case in NOVEL],
)
def test_new_sequences_match_the_hand_derived_requests(inputs, through, expected):
    assert run_novel(inputs, through) == expected


NOVEL_MUTANTS = [
    "batch-499",
    "batch-501",
    "cap-17",
    "cap-19",
    "one-step-per-impulse",
    "three-steps-per-impulse",
    "window-24",
    "window-26",
    "center-max-2",
    "center-max-4",
    "group-window-1",
    "group-window-3",
    "endpoint-pinned-when-the-batch-opens",
]


@pytest.mark.parametrize("name", NOVEL_MUTANTS)
def test_a_mutated_rule_fails_the_new_sequences(name: str) -> None:
    """Counting, capping, timing and endpoint choice are caught outside the goldens."""
    rules = MUTANTS[name]
    failed = []
    for label, inputs, through, expected in NOVEL:
        try:
            if run_novel(inputs, through, rules=rules) != expected:
                failed.append(label)
        except contracts.FirmwareProfileError:
            failed.append(label)
    # A group click (press 1, release 21) changes the group at tick 100: the scans
    # at 40 (up), 60, 80 and 100 are the window of 2 passes after the first release.
    click = [button(1, "group", True), button(21, "group", False)]
    ticks = {r.fw_tick for r in run(click, 300, rules=rules).driver_requests}
    if ticks != {100}:
        failed.append("group click at tick 100")
    assert failed, f"mutant {name!r} survived the new sequences"


def test_a_batch_that_is_saturated_counts_the_impulses_it_drops() -> None:
    profile = run(cycles(3, 1, 10), 1100)
    assert len(profile.impulses) == 20 and profile.dropped_impulses == 2
    assert profile.is_idle()


def test_nothing_is_requested_when_every_group_is_inactive() -> None:
    profile = run(cycles(3, 1), 1100, active_groups=(False, False, False))
    assert len(profile.impulses) == 2 and profile.intents == []
    assert profile.is_idle()


# -- indicator requests ------------------------------------------------------------


def test_the_indicator_requests_of_a_group_change_follow_the_report() -> None:
    """Report, section 6: others ascending, then the selected group."""
    click = [button(1, "group", True), button(21, "group", False)]
    profile = run(click, 300)
    assert [(r.kind, r.index, r.arg, r.fw_tick) for r in profile.driver_requests] == [
        ("indicator_a", 0, 6, 100),
        ("indicator_a", 2, 6, 100),
        ("indicator_b", 1, 6, 100),
    ]
    assert not any(r.extrapolated for r in profile.driver_requests)


def test_with_at_most_one_active_group_all_three_requests_are_the_same_kind() -> None:
    """Report, section 6: three times the same driver call for 1, 2, 0."""
    click = [button(1, "group", True), button(21, "group", False)]
    profile = run(click, 300, active_groups=(True, False, False))
    assert [(r.kind, r.index) for r in profile.driver_requests] == [
        ("indicator_a", 1),
        ("indicator_a", 2),
        ("indicator_a", 0),
    ]
    assert not any(r.extrapolated for r in profile.driver_requests)


def test_two_active_groups_ending_on_group_3_are_the_observed_order() -> None:
    """The log of F5 ``C-mask-101``: groups 1 and 3 active, the selector ends on 3."""
    click = [button(1, "group", True), button(21, "group", False)]
    profile = run(click, 300, active_groups=INACTIVE_2)
    assert [(r.kind, r.index) for r in profile.driver_requests] == [
        ("indicator_a", 0),
        ("indicator_a", 1),
        ("indicator_b", 2),
    ]
    assert not any(r.extrapolated for r in profile.driver_requests)


def test_a_group_change_ending_on_group_2_with_two_active_groups() -> None:
    """Experiment A3 (mask 110): the pattern follows the selector, not flagged."""
    click = [button(1, "group", True), button(21, "group", False)]
    profile = run(click, 300, active_groups=(True, True, False))
    assert profile.selectors == [2]
    assert [(r.kind, r.index) for r in profile.driver_requests] == [
        ("indicator_a", 0),
        ("indicator_a", 2),
        ("indicator_b", 1),
    ]
    assert not any(r.extrapolated for r in profile.driver_requests)


def test_a_group_double_click_changes_the_group_once() -> None:
    """Experiment A5: packet 11 changes the group at any click count. Press seen at
    20, released at 40 (click), pressed again at 60, released at 100 (count 2), the
    window of 2 passes closes at 160."""
    double = [
        button(1, "group", True),
        button(21, "group", False),
        button(61, "group", True),
        button(81, "group", False),
    ]
    profile = run(double, 600)
    assert profile.selectors == [2]
    assert {r.fw_tick for r in profile.driver_requests} == {160}
    assert profile.unmodelled == [] and profile.assumptions == []


def test_a_group_hold_changes_the_group_at_its_release() -> None:
    """Experiment A5: the release packets 5/7/9 change the group; 4/6/8/10 do not."""
    hold = [button(1, "group", True), button(2041, "group", False)]  # A5 hold101
    profile = run(hold, 2500)
    assert profile.selectors == [2]
    assert {r.fw_tick for r in profile.driver_requests} == {2060}
    assert [p[2] for p in profile.button_packets] == [0, 4, 6, 7]


def test_a_centre_press_held_after_a_click_is_the_next_click() -> None:
    """Experiment B5: no long press inside an open window; the release is click 2."""
    inputs = [
        button(1, "center", True),
        button(61, "center", False),
        button(141, "center", True),
        button(1001, "center", False),
    ]
    profile = run(inputs, 1600)
    assert events(profile) == [
        (20, 3, I, None),
        (80, 3, S, None),
        (1020, 3, I, None),
        (1020, 3, O, 2),
        (1020, 3, S, None),
        (1540, 3, C, 2),
    ]
    assert not any(i.extrapolated for i in profile.intents)
    assert profile.assumptions == []


def test_a_group_contact_held_after_a_click_is_flagged() -> None:
    """ASSUMPTION: no emulated case; the centre rule is applied to the contact."""
    inputs = [
        button(1, "group", True),
        button(21, "group", False),
        button(61, "group", True),  # seen at 60, inside the window of 2 passes
        button(1001, "group", False),
    ]
    profile = run(inputs, 1300)
    assert profile.assumptions == ["group_hold_after_click"]
    assert profile.selectors == [2]
    assert all(r.extrapolated for r in profile.driver_requests)


# -- generated sequences: an independent decoder and invariants --------------------

PHASE = {3: 1, 1: 2, 0: 3, 2: 4}


def reference_impulses(levels: list[int]) -> list[tuple[int, int]]:
    """A second decoder, written from the RAM writes of the logs: a counted step
    clears the other direction, a diagonal step leaves the accepted phase alone.
    ``levels[i]`` is the pair read at tick ``i + 1``. The decoder-state fixture, not
    this function, is what ties the rules to the emulation."""
    accepted, counts, out = None, {0: 0, 1: 0}, []
    for index, level in enumerate(levels):
        if index == 0 or level != levels[index - 1]:
            continue  # a sample counts only if it repeats the one before
        phase = PHASE[level]
        if accepted is None:
            accepted = phase
            continue
        step = {1: 1, 3: 0}.get((phase - accepted) % 4)
        if step is None:  # the same phase or a diagonal
            continue
        accepted = phase
        counts[1 - step] = 0
        counts[step] += 1
        if counts[step] == 2:
            counts[step] = 0
            out.append((index + 1, step))
    return out


def random_walk(seed: int, with_group: bool):
    rng = random.Random(seed)
    inputs, levels_at, tick, level = [], {}, 2, 3
    for _ in range(rng.randint(20, 70)):
        tick += rng.randint(1, 6)
        level = rng.choice(
            [FORWARD[(FORWARD.index(level) + 1) % 4] if level in FORWARD else 3] * 3
            + list(range(4))
        )
        inputs.append(ab(tick, level))
    if with_group:
        inputs.append(button(rng.randint(1, 60), "group", True))
        inputs.append(button(rng.randint(61, 140), "group", False))
        inputs.sort(key=lambda item: item.tick)
    last = max(item.tick for item in inputs)
    current, edges = 3, [i for i in inputs if i.kind == "electrical_ab"]
    for sample_tick in range(1, last + 6):
        while edges and edges[0].tick <= sample_tick:
            current = edges.pop(0).level
        levels_at[sample_tick] = current
    return inputs, [levels_at[t] for t in sorted(levels_at)], last


SEEDS = range(60)


@pytest.mark.parametrize("seed", SEEDS)
def test_generated_rotation_matches_the_independent_decoder(seed: int) -> None:
    inputs, levels, last = random_walk(seed, with_group=False)
    profile = run(inputs, last + 6 + 2500)
    assert profile.impulses == reference_impulses(levels)
    assert profile.is_idle()
    completed = sum(c for _, _, name, c in events(profile) if name == C)
    assert completed + profile.dropped_impulses == len(profile.impulses)
    for endpoint in (1, 2):
        stream = [e for e in events(profile) if e[1] == endpoint]
        shape = "".join(
            {I: "I ", S: "S ", O: "O ", C: "C "}[name] for _, _, name, _ in stream
        )
        assert re.fullmatch(r"(I S (I O S )*C )*", shape), shape
        batch = []
        for _, _, name, count in stream:
            if name == O:
                batch.append(count)
            elif name == C:
                assert not batch or count == batch[-1]
                assert batch == sorted(set(batch)) and all(c <= 18 for c in batch)
                batch = []


@pytest.mark.parametrize("seed", SEEDS)
def test_generated_runs_are_deterministic_and_independent_of_the_stepping(
    seed: int,
) -> None:
    inputs, _, last = random_walk(seed, with_group=seed % 2 == 0)
    horizon = last + 2600
    first = run(inputs, horizon)
    assert events(run(inputs, horizon)) == events(first)
    rng = random.Random(seed)
    stepped = E2490Profile()
    for item in inputs:
        stepped.apply(item)
    tick = 0
    while tick < horizon:
        tick = min(horizon, tick + rng.randint(1, 97))
        stepped.advance_to(tick)
    assert events(stepped) == events(first)
    assert stepped.impulses == first.impulses
    assert stepped.selectors == first.selectors
    completed = sum(c for _, _, name, c in events(first) if name == C)
    assert completed + first.dropped_impulses == len(first.impulses)


# -- refusals -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "identity",
    [
        replace(E2490_PROFILE, image_sha256="0" * 64),
        replace(E2490_PROFILE, pid=0x8001),  # the E2489 product id
        replace(E2490_PROFILE, model="E2489"),
        replace(E2490_PROFILE, firmware_version="1.8.7"),
        replace(E2490_PROFILE, sw_version=1),
        replace(E2490_PROFILE, vid=0x1234),
    ],
)
def test_a_wrong_identity_is_refused(identity) -> None:
    with pytest.raises(ProfileIdentityError):
        E2490Profile(identity=identity)
    with pytest.raises(ProfileIdentityError):
        run_e2490([], 20, identity=identity)


@pytest.mark.parametrize(
    "item",
    [
        FirmwareInput("detected_rotary_impulse", 5, "ab", 1),
        FirmwareInput("approx_mechanical_notch", 5, "ab", 1),
        FirmwareInput("gpio_button", 5, "ep1", 0),  # an E2489 line
        FirmwareInput("electrical_ab", 5, "center", 1),
        FirmwareInput("gpio_button", 5, "ab", 0),
    ],
)
def test_inputs_without_verified_behaviour_are_refused(item) -> None:
    with pytest.raises(UnsupportedInputError):
        E2490Profile().apply(item)


@pytest.mark.parametrize(
    "item",
    [
        ab(-1, 3),
        ab(1.5, 3),
        ab("5", 3),
        ab(True, 3),
        ab(5, 4),
        ab(5, -1),
        ab(5, True),
        ab(5, 1.0),
        FirmwareInput("gpio_button", 5, "center", 2),
        FirmwareInput("gpio_button", 5, "center", 0.0),
        FirmwareInput("gpio_button", 5, "center", None),
    ],
)
def test_malformed_inputs_are_refused(item) -> None:
    with pytest.raises(InvalidInputError):
        E2490Profile().apply(item)


def test_inconsistent_time_is_refused() -> None:
    profile = E2490Profile()
    profile.apply(ab(30, 1))
    with pytest.raises(InconsistentTimeError):  # before the previous input
        profile.apply(ab(20, 3))
    profile.advance_to(40)
    with pytest.raises(InconsistentTimeError):  # not after the last tick
        profile.apply(ab(40, 3))
    with pytest.raises(InconsistentTimeError):  # the clock does not go back
        profile.advance_to(39)
    with pytest.raises(InvalidInputError):
        profile.advance_to(-1)
    profile.apply(ab(41, 3))
    with pytest.raises(InconsistentTimeError):  # beyond the run horizon
        run_e2490([ab(100, 1)], 80)
    with pytest.raises(InvalidInputError):
        run_e2490([ab("5", 1)], 80)


def test_a_quarter_tick_edge_moves_the_sampled_length_by_a_whole_sample() -> None:
    """Report, section 3: the same electrical cycle with its edges half a tick later
    is seen as a different pair of samples. Run as exact quarter-tick inputs."""
    cases = {case["case_id"]: case for case in load_fixture()["cases"]}
    seen = oracle_e2490.run_electrical(cases["A-phase-0"])
    missed = oracle_e2490.run_electrical(cases["A-phase-0.5"])
    assert seen is not None and missed is not None
    assert [d for _, d in seen.impulses] == [1]
    assert missed.impulses == []
    stimulus = oracle_e2490.electrical_stimulus(cases["A-phase-0"])
    assert stimulus is not None
    assert any(not isinstance(i.tick, int) for i in stimulus[0])  # exact fractions


def _hold(profile: E2490Profile, tick: int, level: int) -> int:
    """Set the pair and sample it twice (a raw sample, then a stable one)."""
    profile.set_level("ab", level)
    profile.sample(tick)
    profile.sample(tick + 1)
    return tick + 2


def test_a_fifo_of_256_pairs_is_accepted_and_one_more_is_refused() -> None:
    """The capacity is 512 bytes of two-byte pairs; the model refuses to guess."""
    profile, tick = E2490Profile(), 1
    tick = _hold(profile, tick, 3)
    for _ in range(128):  # 128 cycles, 256 impulses, nothing taken from the FIFO
        for level in FORWARD:
            tick = _hold(profile, tick, level)
    assert len(profile.impulses) == 256
    tick = _hold(profile, tick, 1)
    with pytest.raises(UnsupportedInputError):
        _hold(profile, tick, 0)


def test_the_fifo_is_taken_in_order() -> None:
    """Two impulses of opposite directions wait for the consumer: oldest first."""
    profile, tick = E2490Profile(), 1
    for level in (3, 1, 0, 1, 3):  # 11 01 00: direction 1; 00 01 11: direction 0
        tick = _hold(profile, tick, level)
    assert [d for _, d in profile.impulses] == [1, 0]
    profile.read_queue(tick)
    profile.read_queue(tick + 1)
    assert [(i.endpoint, i.event_name) for i in profile.intents] == [
        (2, I),
        (2, S),
        (1, I),
        (1, S),
    ]


def test_a_deadline_on_the_tick_of_an_impulse_follows_the_tie_policy() -> None:
    """Report, section 4: the second impulse is consumed at tick 506, the deadline."""
    inputs = [ab(3, 1), ab(5, 0), ab(503, 2), ab(505, 3)]
    first = [(6, 2, I, None), (6, 2, S, None)]
    input_first = run(inputs, 1100)
    assert events(input_first) == [
        *first,
        (506, 2, I, None),
        (506, 2, O, 2),
        (506, 2, S, None),
        (1006, 2, C, 2),
    ]
    timer_first = run(inputs, 1100, rules=e2490.E2490Rules(tie_order="timer-first"))
    assert events(timer_first) == [
        *first,
        (506, 2, C, 1),
        (506, 2, I, None),
        (506, 2, S, None),
        (1006, 2, C, 1),
    ]


def test_the_low_level_operations_check_their_order() -> None:
    profile = E2490Profile()
    with pytest.raises(InconsistentTimeError):
        profile.work(5)  # nothing is queued
    profile.sample(10)
    with pytest.raises(InconsistentTimeError):
        profile.sample(9)
    with pytest.raises(InconsistentTimeError):
        profile.expire(0, 10)  # no timer runs
    with pytest.raises(InvalidInputError):
        E2490Profile(active_groups=(True, True))  # type: ignore[arg-type]


def test_requests_are_numbered_in_the_order_they_were_made() -> None:
    click = [button(21, "group", True), button(41, "group", False)]
    profile = run([*cycles(3, 1), *click], 1100)
    numbers = [i.op_seq for i in profile.intents]
    assert numbers == sorted(set(numbers))
    both = sorted(numbers + [r.op_seq for r in profile.driver_requests])
    assert both == list(range(len(both)))  # one sequence, no gap, no repeat
    tick = profile.driver_requests[0].fw_tick
    before = [i.op_seq for i in profile.intents if i.fw_tick < tick]
    after = [i.op_seq for i in profile.intents if i.fw_tick > tick]
    driver = [r.op_seq for r in profile.driver_requests]
    assert max(before) < min(driver) and max(driver) < min(after)


def test_the_profile_is_idle_only_when_nothing_is_open() -> None:
    profile = run(cycles(3, 1), 100)
    assert not profile.is_idle()  # a batch is open, its timer runs
    profile.advance_to(1100)
    assert profile.is_idle()


def test_event_ids_are_the_matter_switch_ids() -> None:
    ids = {I: 1, L: 2, S: 3, R: 4, O: 5, C: 6}
    profile = run(cycles(3, 1), 1100)
    assert profile.intents
    assert all(i.event_id == ids[i.event_name] for i in profile.intents)


def test_time_zero_runs_only_the_button_scan() -> None:
    profile = E2490Profile()
    assert profile.advance_to(0) == []
    assert profile.advance_to(0) == []  # the same tick again changes nothing
    with pytest.raises(InconsistentTimeError):
        profile.apply(ab(0, 1))  # tick 0 has been processed
    assert profile.decoder_state == (0, 0, 0)  # sampling starts at tick 1


def test_advance_to_returns_exactly_the_new_requests() -> None:
    profile = E2490Profile()
    for item in cycles(3, 1):
        profile.apply(item)
    first = profile.advance_to(20)
    assert [i.event_name for i in first] == [I, S]
    assert profile.advance_to(20) == []
    second = profile.advance_to(600)
    assert [i.event_name for i in second] == [I, O, S]
    assert profile.intents == first + second


def test_the_low_level_lines_and_ticks_are_checked() -> None:
    profile = E2490Profile()
    with pytest.raises(UnsupportedInputError):
        profile.set_level("nope", 1)
    with pytest.raises(InvalidInputError):
        profile.sample(-1)
    with pytest.raises(InvalidInputError):
        profile.sample(True)  # type: ignore[arg-type]


def test_an_input_exactly_at_the_horizon_is_applied() -> None:
    assert run([ab(80, 1)], 80).decoder_state == (1, 0, 0)  # accepted at tick 2
    with pytest.raises(InconsistentTimeError):
        run([ab(81, 1)], 80)


def test_the_order_of_inputs_is_checked_against_the_last_queued_one() -> None:
    profile = E2490Profile()
    profile.apply(ab(10, 1))
    profile.apply(ab(50, 3))
    with pytest.raises(InconsistentTimeError):
        profile.apply(ab(30, 1))  # after the first, before the last


def test_sampling_starts_at_tick_one_and_accepts_the_phase_at_tick_two() -> None:
    profile = E2490Profile()
    profile.advance_to(1)
    assert profile.decoder_state == (0, 0, 0)  # the first sample is only recorded
    profile.advance_to(2)
    assert profile.decoder_state == (1, 0, 0)  # the second one is the first stable


def test_queued_timer_work_runs_in_the_order_it_was_queued() -> None:
    profile = E2490Profile()
    tick = 1
    for level in (3, 1, 0, 1, 3):  # one impulse of each direction, direction 1 first
        tick = _hold(profile, tick, level)
    profile.read_queue(tick)
    profile.read_queue(tick)  # both batches open at the same tick
    due = tick + 500
    profile.expire(1, due)
    profile.expire(0, due)
    profile.work(due)  # the oldest queued work is direction 1
    assert [(i.endpoint, i.event_name) for i in profile.intents[-1:]] == [(2, C)]
    profile.work(due)
    assert [(i.endpoint, i.event_name) for i in profile.intents[-1:]] == [(1, C)]


def test_a_centre_release_at_the_35th_pass_is_a_long_release() -> None:
    """Set 1 (G6-hold-35): a LongRelease without a LongPress, not flagged."""
    inputs = [button(1, "center", True), button(719, "center", False)]
    profile = run(inputs, 800)
    assert events(profile) == [(20, 3, I, None), (720, 3, R, None)]
    assert not any(i.extrapolated for i in profile.intents)
    assert profile.assumptions == []


def test_a_press_in_the_closing_pass_joins_the_clicks() -> None:
    """Set 1 (G6-gap-*): the press seen in the pass that would close the window."""
    inputs = [
        button(1, "center", True),
        button(61, "center", False),
        button(599, "center", True),
        button(659, "center", False),
    ]
    profile = run(inputs, 1300)
    assert events(profile) == [
        (20, 3, I, None),
        (80, 3, S, None),
        (660, 3, I, None),
        (660, 3, O, 2),
        (660, 3, S, None),
        (1180, 3, C, 2),
    ]
    assert not any(i.extrapolated for i in profile.intents)
    assert profile.assumptions == []


def test_a_centre_request_follows_the_selector() -> None:
    """Set 1 (G6-centre-selector2/3): the centre publishes on the selected group."""
    inputs = [
        button(21, "group", True),
        button(41, "group", False),
        button(141, "center", True),
        button(201, "center", False),
    ]
    profile = run(inputs, 800)
    assert profile.selectors == [2]
    assert [(i.endpoint, i.event_name) for i in profile.intents] == [
        (6, I),
        (6, S),
        (6, C),
    ]
    assert not any(i.extrapolated for i in profile.intents)
    assert profile.assumptions == []


def test_the_centre_and_the_group_contact_in_one_pass_are_not_flagged() -> None:
    """Set 1 (G6-centre-and-group-same-pass): centre scanned first; no group
    change shares a pass with a centre packet here."""
    both = [
        button(1, "center", True),
        button(1, "group", True),
        button(61, "center", False),
        button(61, "group", False),
    ]
    profile = run(both, 800)
    assert profile.button_packets[:2] == [(20, 2, 0, 0), (20, 0, 0, 0)]
    completes = [i for i in profile.intents if i.event_name == C]
    assert [(i.fw_tick, i.endpoint, i.extrapolated) for i in completes] == [
        (600, 6, False)
    ]
    assert profile.assumptions == []
    assert profile.driver_requests
    assert not any(r.extrapolated for r in profile.driver_requests)


def test_a_group_change_in_the_pass_of_a_centre_packet_is_flagged() -> None:
    """ASSUMPTION: which group a centre request made in the pass of a group change
    lands on. The group click closes its window at 100, the centre press is seen
    at 100 too."""
    inputs = [
        button(1, "group", True),
        button(21, "group", False),
        button(81, "center", True),
        button(141, "center", False),
    ]
    profile = run(inputs, 800)
    assert {r.fw_tick for r in profile.driver_requests} == {100}
    first = profile.intents[0]
    assert (first.fw_tick, first.event_name, first.extrapolated) == (100, I, True)
    assert all(r.extrapolated for r in profile.driver_requests)
    assert profile.assumptions == ["centre_and_group_in_one_pass"]


def test_a_clean_run_uses_no_assumption() -> None:
    profile = run(
        [*cycles(3, 1), button(21, "group", True), button(41, "group", False)], 1100
    )
    assert profile.assumptions == [] and not any(
        i.extrapolated for i in profile.intents
    )


def test_a_group_change_with_one_active_group_keeps_the_selector() -> None:
    """Experiments A3/G5: with at most one active group the selector stays and the
    pattern is 1, 2, 0; the centre then publishes on group 1 although it is
    inactive (the row flag is not read when publishing)."""
    inputs = [
        button(1, "group", True),
        button(21, "group", False),
        button(141, "center", True),
        button(201, "center", False),
    ]
    profile = run(inputs, 800, active_groups=(False, True, False))
    assert profile.selectors == [1]
    assert [(r.kind, r.index) for r in profile.driver_requests] == [
        ("indicator_a", 1),
        ("indicator_a", 2),
        ("indicator_a", 0),
    ]
    assert not any(r.extrapolated for r in profile.driver_requests)
    assert {i.endpoint for i in profile.intents} == {3}


@pytest.mark.parametrize(
    ("initial", "groups", "after"),
    [
        (0, (True, True, True), 1),
        (4, (True, True, True), 1),
        (3, (True, True, True), 1),
        (0, (False, True, True), 2),
        (1, (True, False, True), 3),
        (4, (False, False, True), 4),
    ],
)
def test_the_initial_selector_is_an_input(initial, groups, after) -> None:
    """Experiment A3: a selector of 3 or more wraps to 1, an inactive row is skipped,
    a selector without a row publishes on group 1."""
    profile = run([], 10, active_groups=groups, initial_selector=initial)
    profile.inject_group_packet(10)
    assert profile.selectors == [after]
    rotation = run(cycles(3, 1), 1100, active_groups=groups, initial_selector=initial)
    group = initial if initial in (1, 2, 3) else 1
    assert {i.endpoint for i in rotation.intents} == {3 * (group - 1) + 2}


@pytest.mark.parametrize("bad", [-1, 5, 255])
def test_an_initial_selector_outside_the_emulated_range_is_refused(bad) -> None:
    with pytest.raises(UnsupportedInputError):
        E2490Profile(initial_selector=bad)
    with pytest.raises(InvalidInputError):
        E2490Profile(initial_selector=True)


# -- independence and the fixture ------------------------------------------------------


def _imports(path: Path) -> list[str]:
    names = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert node.level <= 1, f"{path.name} reaches above its package"
            names.append(("." * node.level) + (node.module or ""))
    return names


def test_the_two_profiles_do_not_import_each_other() -> None:
    assert ".e2489" not in _imports(PACKAGE / "e2490.py")
    assert ".e2490" not in _imports(PACKAGE / "e2489.py")


def test_nothing_in_the_loaded_package_comes_from_the_integration() -> None:
    for module in (e2490, oracle_e2490):
        for name, value in vars(module).items():
            origin = getattr(value, "__module__", None) or ""
            if isinstance(value, type(module)):
                origin = value.__name__
            assert not origin.startswith(("custom_components", "homeassistant")), (
                f"{module.__name__}.{name} comes from {origin}"
            )


ARCHIVE_SHA256 = "46b866fb480968cfc1a9e8c7a9d331a1bee6fcbaaf7519457f1398ec405411e8"
SCENARIOS_SHA256 = "d6537d9bacc5dd71d576b5170af318129fc574c3ca0714002e1e95d2196820c1"
EXPECTATIONS_SHA256 = "bc25bdde4335e557014bef5de4f5f0b17aff57fd8765a01b3ad2e6c3bdc1412a"
# Canonical JSON (sorted keys, no spaces), so line endings cannot change it.
FIXTURE_SHA256 = "60b2a42fdcb49aad73c2d64edf15b954733bbfaefd8d5f3e8afb1f968677bac2"
DECODER_SHA256 = "704e1848759540bdaf0e74f85ab7e692fc771988303b988f81e1b280ad5855ae"


def test_the_fixture_declares_its_provenance_and_is_pinned() -> None:
    data = load_fixture()
    assert data["format"] == "lab-firmware-vectors/0"
    assert data["status"].startswith("provisional")
    assert data["clock_mode"] == "firmware_ticks"
    source = data["provenance"]["evidence_source"]
    assert source["kind"] == "firmware_emulated" and source["not"] == "recorded_raw"
    assert source["archive_sha256"] == ARCHIVE_SHA256
    assert source["scenarios_sha256"] == SCENARIOS_SHA256
    assert source["expectations_sha256"] == EXPECTATIONS_SHA256
    firmware = data["provenance"]["firmware"]
    assert firmware["image_sha256"] == E2490_PROFILE.image_sha256
    assert int(firmware["vid"], 16) == E2490_PROFILE.vid
    assert int(firmware["pid"], 16) == E2490_PROFILE.pid
    assert firmware["sw_version"] == E2490_PROFILE.sw_version
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    assert hashlib.sha256(canonical.encode()).hexdigest() == FIXTURE_SHA256
    text = FIXTURE.read_text(encoding="utf-8")
    assert "0x1003" not in text and "0x2000" not in text
    assert "ac50" not in text and "abf0" not in text  # driver calls are neutral
    assert len(data["cases"]) == 53
    assert all(len(c["logged"]["source_log_sha256"]) == 64 for c in data["cases"])


def test_the_decoder_fixture_is_pinned_and_free_of_addresses() -> None:
    data = oracle_e2490.decoder_load()
    source = data["provenance"]["evidence_source"]
    assert (
        source["kind"] == "firmware_emulated"
        and source["archive_sha256"] == ARCHIVE_SHA256
    )
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    assert hashlib.sha256(canonical.encode()).hexdigest() == DECODER_SHA256
    text = oracle_e2490.DECODER_FIXTURE.read_text(encoding="utf-8")
    assert "0x1003" not in text and "0x2000" not in text
    logs = {
        c["case_id"]: c["logged"]["source_log_sha256"] for c in load_fixture()["cases"]
    }
    for entry in data["cases"]:
        assert entry["source_log_sha256"] == logs[entry["case_id"]]
