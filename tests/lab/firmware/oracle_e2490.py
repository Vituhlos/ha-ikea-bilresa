"""Helpers that compare an E2490 run with the stored phase-5 results."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from fractions import Fraction
from itertools import groupby
import json
from pathlib import Path
import re
from typing import Any

from .contracts import FirmwareInput, FirmwareProfileError
from .e2490 import DEFAULT_RULES, E2490Profile, E2490Rules, TieOrder, run_e2490

FIXTURE = Path(__file__).parent / "fixtures" / "e2490_f5.json"
DECODER_FIXTURE = Path(__file__).parent / "fixtures" / "e2490_f5_decoder.json"
AUTO_TAIL = 2500  # ticks after the last operation, enough for every batch to end


def load_fixture() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def to_tick(value: float) -> int | Fraction:
    """A JSON tick as an exact number (the fixture only uses quarter ticks)."""
    fraction = Fraction(value)
    return int(fraction) if fraction.denominator == 1 else fraction


def run_plan(
    case: dict[str, Any],
    rules: E2490Rules = DEFAULT_RULES,
    tie_order: TieOrder = "input-first",
    on_sample: Callable[[int, E2490Profile], None] | None = None,
    host_selectors: list[int] | None = None,
) -> E2490Profile:
    """Play a scenario's operations through the low-level interface.

    The scenario fixes the order of everything it lists. A timer deadline it does
    not list fires by the tie policy: before the operations of its tick
    (``timer-first``) or after them (``input-first``). ``host_selectors`` collects
    the selector after each host group packet, as the emulation host logged it.
    """
    profile = E2490Profile(
        active_groups=tuple(bool(flag) for flag in case["active_groups"]),  # type: ignore[arg-type]
        rules=replace(rules, tie_order=tie_order),
        initial_selector=case.get("initial_selector", 1),
    )

    def fire(limit: float, inclusive: bool) -> None:
        while (timer := profile.next_timer()) is not None:
            due, direction = timer
            if due > limit or (due == limit and not inclusive):
                return
            profile.expire(direction, due)
            profile.work(due)

    for tick, operations in groupby(case["operations"], key=lambda op: op[0]):
        fire(tick, tie_order == "timer-first")
        for _, name, *args in operations:
            at = int(tick)
            if name == "ab":
                profile.set_level("ab", int(args[0], 2))
            elif name == "sample":
                profile.sample(at)
                if on_sample is not None:
                    on_sample(at, profile)
            elif name == "read_queue":
                profile.read_queue(at)
            elif name == "expire":
                profile.expire(args[0], at)
            elif name == "work":
                profile.work(at)
            elif name == "group_packet":
                profile.inject_group_packet(at)
                if host_selectors is not None:
                    host_selectors.append(profile.selectors[-1])
            elif name == "buttons":
                profile.scan_buttons(at, bool(args[0]), bool(args[1]))
            else:
                raise ValueError(f"unknown operation {name!r}")
    fire(float("inf"), True)
    return profile


def observed(profile: E2490Profile) -> dict[str, Any]:
    """The run in the shape of the stored expectations."""
    return {
        "directions": [direction for _, direction in profile.impulses],
        "events": [[i.endpoint, i.event_name, i.count] for i in profile.intents],
        "event_ticks": [i.fw_tick for i in profile.intents],
        "queue_ticks": profile.queue_ticks,
        "slot_at_last_drain": profile.slots_at_last_drain,
        "transient_19": profile.dropped_impulses,
        "selectors": profile.selectors,
        "led": [[r.index, r.arg] for r in profile.driver_requests],
        "led_order": [[r.kind, r.index, r.arg] for r in profile.driver_requests],
        "logged_events": [
            [i.fw_tick, i.endpoint, i.event_name, i.count] for i in profile.intents
        ],
        "logged_indicator": [
            [r.fw_tick, r.kind, r.index, r.arg] for r in profile.driver_requests
        ],
    }


def mismatches(case: dict[str, Any], profile: E2490Profile) -> dict[str, Any]:
    """Every stored expectation the run does not meet, plus a leftover check."""
    got = observed(profile)
    bad = {
        key: [want, got[key]]
        for key, want in case["expected"].items()
        if want != got[key]
    }
    bad.update(_logged_mismatches(case, got))
    if not profile.is_idle():
        bad["not_idle"] = [True, False]
    return bad


def _logged_mismatches(case: dict[str, Any], got: dict[str, Any]) -> dict[str, Any]:
    """The ticks of every request and indicator call in the emulation's own log."""
    logged = case["logged"]
    return {
        key: [logged[name], got[f"logged_{name}"]]
        for key, name in (
            ("logged_events", "events"),
            ("logged_indicator", "indicator"),
        )
        if logged[name] != got[f"logged_{name}"]
    }


def _fails(case: dict[str, Any], rules: E2490Rules, tie_order: TieOrder) -> bool:
    """True if the case is not reproduced; a refusal of the model counts as one."""
    try:
        return bool(mismatches(case, run_plan(case, rules, tie_order)))
    except FirmwareProfileError:
        return True


def failing_cases(
    rules: E2490Rules = DEFAULT_RULES, tie_order: TieOrder = "input-first"
) -> list[str]:
    return [
        case["case_id"]
        for case in load_fixture()["cases"]
        if _fails(case, rules, tie_order)
    ]


def decoder_load() -> dict[str, Any]:
    return json.loads(DECODER_FIXTURE.read_text(encoding="utf-8"))


def decoder_changes(
    case: dict[str, Any], rules: E2490Rules = DEFAULT_RULES
) -> list[list[int]]:
    """``[tick, accepted phase, count dir 1, count dir 0]`` where the state changed."""
    changes: list[list[int]] = []
    last = [(0, 0, 0)]

    def record(tick: int, profile: E2490Profile) -> None:
        state = profile.decoder_state
        if state != last[0]:
            changes.append([tick, *state])
            last[0] = state

    run_plan(case, rules, on_sample=record)
    return changes


def decoder_failures(rules: E2490Rules = DEFAULT_RULES) -> list[str]:
    """Cases whose decoder state does not follow the emulation's RAM writes."""
    cases = {case["case_id"]: case for case in load_fixture()["cases"]}
    failed = []
    for entry in decoder_load()["cases"]:
        try:
            got = decoder_changes(cases[entry["case_id"]], rules)
        except FirmwareProfileError:
            failed.append(entry["case_id"])
            continue
        if got != entry["changes"]:
            failed.append(entry["case_id"])
    return failed


# -- the same scenario as electrical inputs only ---------------------------------

_REGULAR_TICK = re.compile(r"(ab )*(sample read_queue )?(buttons )?$")


def electrical_stimulus(
    case: dict[str, Any],
) -> tuple[list[FirmwareInput], int] | None:
    """The scenario as inputs for ``advance_to``, or None if it is not regular.

    A scenario qualifies when it only uses encoder edges, samples, consumer passes
    and button scans, its first sample is not at tick 0, every tick between its
    first and last sample has a sample
    followed by a consumer pass, the button scans fall on the 20-tick grid from 0
    without a gap, and the encoder is sampled at least twice after its last edge
    (so that dense sampling cannot add an impulse the scenario never sampled).
    An edge at a tick is seen by that tick's sample.
    """
    operations = case["operations"]
    if any(op[1] not in ("ab", "sample", "read_queue", "buttons") for op in operations):
        return None
    by_tick = [
        (t, [op[1] for op in ops]) for t, ops in groupby(operations, lambda o: o[0])
    ]
    for _, names in by_tick:
        if not _REGULAR_TICK.match("".join(f"{n} " for n in names)):
            return None
    sample_ticks = [t for t, names in by_tick if "sample" in names]
    if sample_ticks and int(sample_ticks[0]) < 1:
        return None  # the automatic runner samples from tick 1, never at tick 0
    if sample_ticks and sample_ticks != list(
        range(int(sample_ticks[0]), int(sample_ticks[-1]) + 1)
    ):
        return None
    scan_ticks = [t for t, names in by_tick if "buttons" in names]
    if scan_ticks and scan_ticks != list(range(0, int(scan_ticks[-1]) + 1, 20)):
        return None
    edge_ticks = [t for t, names in by_tick if "ab" in names]
    if edge_ticks and sum(1 for t in sample_ticks if t >= edge_ticks[-1]) < 2:
        return None
    inputs: list[FirmwareInput] = []
    levels = {"center": 1, "group": 1}
    for op in operations:
        tick = to_tick(op[0])
        if op[1] == "ab":
            inputs.append(FirmwareInput("electrical_ab", tick, "ab", int(op[2], 2)))
        elif op[1] == "buttons":
            for source, pressed in (("center", op[2]), ("group", op[3])):
                level = 0 if pressed else 1
                if levels[source] != level:
                    levels[source] = level
                    inputs.append(FirmwareInput("gpio_button", tick, source, level))
    return inputs, int(operations[-1][0])


def run_electrical(
    case: dict[str, Any],
    rules: E2490Rules = DEFAULT_RULES,
    tie_order: TieOrder = "input-first",
) -> E2490Profile | None:
    stimulus = electrical_stimulus(case)
    if stimulus is None:
        return None
    inputs, last = stimulus
    return run_e2490(
        inputs,
        last + AUTO_TAIL,
        active_groups=tuple(bool(f) for f in case["active_groups"]),  # type: ignore[arg-type]
        rules=replace(rules, tie_order=tie_order),
    )


# -- statements of the F5 report that the stored expectations do not carry ---------
# The expectations of the button cases (D-*) hold no ticks. The report gives some:
# "InitialPress at 20, LongPress at 720, LongRelease at 820", "EP3 completed 1 at
# 580, EP2 completed 2 at 1006", "the group contact changed at tick 120".


def report_statement_failures(
    rules: E2490Rules = DEFAULT_RULES,
) -> list[str]:
    """Statements of the report that the run must meet, as a plan and as electrical
    inputs alone."""
    cases = {case["case_id"]: case for case in load_fixture()["cases"]}
    failed = []
    for runner in (run_plan, run_electrical):
        label = runner.__name__

        def profile(case_id: str, runner=runner) -> E2490Profile | None:
            return runner(cases[case_id], rules)

        try:
            if (hold := profile("D-center-hold")) is not None and [
                (i.fw_tick, i.event_name) for i in hold.intents
            ] != [(20, "InitialPress"), (720, "LongPress"), (820, "LongRelease")]:
                failed.append(f"{label}: D-center-hold at 20 / 720 / 820")
            if (rotary := profile("D-center-rotary")) is not None:
                done = {
                    (i.endpoint, i.fw_tick, i.event_name, i.count)
                    for i in rotary.intents
                }
                if {
                    (3, 580, "MultiPressComplete", 1),
                    (2, 1006, "MultiPressComplete", 2),
                } - done:
                    failed.append(f"{label}: D-center-rotary completes at 580, 1006")
            if (group := profile("D-group-rotary")) is not None and {
                r.fw_tick for r in group.driver_requests
            } != {120}:
                failed.append(f"{label}: D-group-rotary changes the group at 120")
        except FirmwareProfileError:
            failed.append(f"{label}: a refusal of the model")
    return failed


# What a plan's diagnostics depend on is its own sampling schedule, not the model.
SCHEDULE_FREE = ("directions", "events", "event_ticks", "selectors", "led", "led_order")


def electrical_mismatches(
    case: dict[str, Any], profile: E2490Profile
) -> dict[str, Any]:
    """Expectations that do not depend on the plan's own schedule, and idleness."""
    got = observed(profile)
    bad = {
        key: [want, got[key]]
        for key, want in case["expected"].items()
        if key in SCHEDULE_FREE and want != got[key]
    }
    bad.update(_logged_mismatches(case, got))
    if not profile.is_idle():
        bad["not_idle"] = [True, False]
    return bad


def electrical_failures(
    rules: E2490Rules = DEFAULT_RULES, tie_order: TieOrder = "input-first"
) -> list[str]:
    """Regular scenarios that the profile's own sampling grid does not reproduce."""
    failed = []
    for case in load_fixture()["cases"]:
        try:
            profile = run_electrical(case, rules, tie_order)
        except FirmwareProfileError:
            failed.append(case["case_id"])
            continue
        if profile is not None and electrical_mismatches(case, profile):
            failed.append(case["case_id"])
    return failed


# -- held-out set 1 and the confirmatory experiments (training data now) -----------

SET1_FIXTURE = Path(__file__).parent / "fixtures" / "e2490_set1.json"


def load_set1() -> dict[str, Any]:
    return json.loads(SET1_FIXTURE.read_text(encoding="utf-8"))


def set1_mismatches(
    case: dict[str, Any], rules: E2490Rules = DEFAULT_RULES
) -> dict[str, Any]:
    """Every logged observable of a set-1 case the run does not reproduce."""
    host: list[int] = []
    profile = run_plan(case, rules, host_selectors=host)
    got = {
        "events": [
            [i.fw_tick, i.endpoint, i.event_name, i.count] for i in profile.intents
        ],
        "indicator": [
            [r.fw_tick, r.kind, r.index, r.arg] for r in profile.driver_requests
        ],
        "button_packets": [list(p) for p in profile.button_packets],
        "host_selectors": host,
    }
    logged = case["logged"]
    return {
        key: [logged[key], value] for key, value in got.items() if logged[key] != value
    }


def set1_failing_cases(
    rules: E2490Rules = DEFAULT_RULES, *, first_only: bool = False
) -> list[str]:
    """Set-1 cases not reproduced; a refusal counts as one. The cases in the
    declared UNKNOWN region (``SET1_UNKNOWN``) are left out."""
    failed = []
    for case in load_set1()["cases"]:
        if case["case_id"] in SET1_UNKNOWN:
            continue
        try:
            bad = set1_mismatches(case, rules)
        except FirmwareProfileError:
            bad = {"refused": True}
        if bad:
            failed.append(case["case_id"])
            if first_only:
                break
    return failed


# More than 256 pairs in the FIFO: what a full FIFO does is UNKNOWN and the model
# refuses (the logs show behaviour the model does not claim).
SET1_UNKNOWN = frozenset({"G3-fifo-257", "G3-fifo-300", "G3-fifo-mixed-128-129"})

# The rules found with held-out set 1 and the experiments; each mutant must fail
# the set-1 fixture.
SET1_MUTANTS = {
    "hold-after-click-is-a-long-press": E2490Rules(hold_after_click_is_click=False),
    "tier-1-at-101": E2490Rules(stage_tiers=(101, 150)),
    "tier-2-at-151": E2490Rules(stage_tiers=(100, 151)),
    "repeat-36": E2490Rules(repeat_passes=36),
    "group-changes-on-complete-only": E2490Rules(group_change_packets=(11,)),
    "group-changes-on-one-click-only": E2490Rules(group_change_any_count=False),
    "single-group-moves-the-selector": E2490Rules(keep_selector_single_group=False),
    "inactive-row-drops-requests": E2490Rules(drop_only_when_none_active=False),
    "no-row-falls-back-to-group-3": E2490Rules(fallback_selector=3),
    "no-retry-on-an-inactive-row": E2490Rules(retry_inactive_rows=False),
}
