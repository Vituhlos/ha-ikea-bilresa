"""C-open: the production engine against the firmware's own accounting.

The E2490 firmware counts a batch per *direction* and looks the endpoint up again
at every request (research F5, case ``C-open``). When the group changes while a
batch is open, the batch starts on one endpoint and ends on another. The
production ``GestureEngine`` keys its accounting by ``(node, endpoint)``.

Two tests, on purpose:

* ``test_the_current_engine_behaviour_is_pinned`` documents what the engine does
  today. It is evidence, not an endorsement. If the engine is fixed it fails, and
  it must then be deleted together with the marker in ``known_issues.py``.
* ``test_the_engine_keeps_the_firmware_count`` is the failing regression contract:
  an expected failure that turns green (and therefore fails, being strict) once the
  engine conserves the count. The firmware side is never edited to make it pass.

Both run the F5 case ``C-open`` as it is stored (a group change at tick 7, between
the two impulses at 6 and 10) and then the stored case ``B-1-6`` (six clean impulses
on EP2) to show the effect on the next gesture. The same two checks also run on an
electrical variant: a group click that completes at tick 120, after both impulses.

The firmware requests come from the E2490 profile, written from the emulation, not
from the engine. The tick-to-second factor below is an assumption of this file only:
the rotation accounting does not depend on it.
"""

from __future__ import annotations

from typing import Any

import pytest

from .fake_matter import Wire, e2490_node
from .firmware.contracts import FirmwareEventIntent, FirmwareInput
from .firmware.e2490 import E2490Profile, run_e2490
from .firmware.oracle_e2490 import load_fixture, run_plan
from .known_issues import SUSPECTED_CHANNEL_SWITCH_ACCOUNTING

TICK_SECONDS = 0.001  # from the firmware's SysTick set-up; not measured on a device
NODE = 14
SNAKE = {
    "InitialPress": "initial_press",
    "LongPress": "long_press",
    "ShortRelease": "short_release",
    "LongRelease": "long_release",
    "MultiPressOngoing": "multi_press_ongoing",
    "MultiPressComplete": "multi_press_complete",
}
FORWARD = (1, 0, 2, 3)  # one electrical cycle, direction 1: 11 01 00 10 11
CASES = {case["case_id"]: case for case in load_fixture()["cases"]}


def cycles(start: int, count: int) -> list[FirmwareInput]:
    return [
        FirmwareInput("electrical_ab", start + 2 * (4 * n + p), "ab", level)
        for n in range(count)
        for p, level in enumerate(FORWARD)
    ]


def deliver(lab: Any, wire: Wire, intents: list[FirmwareEventIntent], base: float):
    """Hand the firmware requests to the production chain, in order, on a fake clock."""
    for intent in intents:
        lab.at(base + intent.fw_tick * TICK_SECONDS)
        lab.emit(
            wire.event(intent.endpoint, SNAKE[intent.event_name], count=intent.count)
        )


def notches(lab: Any, first: int = 0) -> int:
    return sum(n for _, _, n in lab.rotations()[first:])


def stored_case() -> tuple[E2490Profile, int]:
    """F5 ``C-open`` as stored: the group changes at tick 7, between the impulses."""
    profile = run_plan(CASES["C-open"])
    return profile, 7


def electrical_variant() -> tuple[E2490Profile, int]:
    """A group click (press 21, release 41) that completes at tick 120, after both
    impulses and before the first publication at 506."""
    click = [
        FirmwareInput("gpio_button", 21, "group", 0),
        FirmwareInput("gpio_button", 41, "group", 1),
    ]
    return run_e2490([*cycles(3, 1), *click], 1100), 120


SCENARIOS = {"stored C-open": stored_case, "electrical variant": electrical_variant}


def scenario(lab: Any, make: Any) -> dict[str, Any]:
    """Two impulses split by a group change, then a clean gesture of six."""
    lab.load(e2490_node(NODE))
    wire = Wire(NODE)
    split, _ = make()
    deliver(lab, wire, split.intents, base=0.0)
    first_total, first_count = notches(lab), len(lab.rotations())
    stale = dict(lab.coordinator._engine._previewed_notches)
    # Later, the selector is back on group 1 (the stored B-1-6 starts there).
    clean = run_plan(CASES["B-1-6"])
    deliver(lab, wire, clean.intents, base=5.0)
    return {
        "impulses": len(split.impulses),
        "first": first_total,
        "stale": stale,
        "after": dict(lab.coordinator._engine._previewed_notches),
        "second_impulses": len(clean.impulses),
        "second": notches(lab, first_count),
        "endpoints": sorted({i.endpoint for i in split.intents}),
    }


@pytest.mark.parametrize("name", SCENARIOS)
def test_the_current_engine_behaviour_is_pinned(lab, name: str) -> None:
    """Evidence of the mismatch, as it is today (F5 ``C-open``)."""
    seen = scenario(lab, SCENARIOS[name])
    # The firmware: 2 impulses, one batch that starts on EP2 and ends on EP5.
    assert seen["impulses"] == 2 and seen["endpoints"] == [2, 5]
    # The engine: 3 notches, and a stale credit of 1 is left on EP2 ...
    assert seen["first"] == 3
    assert seen["stale"] == {(NODE, 2): 1}
    # ... which takes a notch from the next clean gesture of 6 on EP2.
    assert seen["second_impulses"] == 6 and seen["second"] == 5
    assert seen["after"] == {}


@pytest.mark.parametrize("name", SCENARIOS)
@SUSPECTED_CHANNEL_SWITCH_ACCOUNTING
def test_the_engine_keeps_the_firmware_count(lab, name: str) -> None:
    """Failing regression contract: the count is conserved and nothing is left over."""
    seen = scenario(lab, SCENARIOS[name])
    assert seen["first"] == seen["impulses"]
    assert seen["stale"] == {}
    assert seen["second"] == seen["second_impulses"]
