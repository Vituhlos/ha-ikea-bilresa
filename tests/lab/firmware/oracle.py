"""Helpers that compare a profile run with the stored emulation results."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .contracts import FirmwareInput
from .e2489 import DEFAULT_RULES, E2489Profile, ScanRules, run_e2489

FIXTURE = Path(__file__).parent / "fixtures" / "e2489_f4.json"
SET1_FIXTURE = Path(__file__).parent / "fixtures" / "e2489_set1.json"


def load_fixture() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def inputs_from_edges(edges: list[list[int]]) -> list[FirmwareInput]:
    """``[tick, line, pressed]`` -> electrical levels (pressed is level 0)."""
    return [
        FirmwareInput("gpio_button", tick, f"ep{line}", 0 if pressed else 1)
        for tick, line, pressed in edges
    ]


def observed(profile: E2489Profile) -> list[tuple[int, int, str, int | None]]:
    return [(i.fw_tick, i.endpoint, i.event_name, i.count) for i in profile.intents]


def packets(profile: E2489Profile) -> list[list[int]]:
    return [
        [p.fw_tick, p.descriptor_id, p.packet_type, p.count]
        for p in profile.internal_packets
    ]


def run_case(case: dict[str, Any], rules: ScanRules = DEFAULT_RULES) -> E2489Profile:
    return run_e2489(
        inputs_from_edges(case["edges"]),
        case["through_tick"],
        operating_gate=bool(case["operating_gate"]),
        rules=rules,
    )


def load_set1() -> dict[str, Any]:
    """Held-out set 1 and the confirmatory experiments (training data now)."""
    return json.loads(SET1_FIXTURE.read_text(encoding="utf-8"))


def failing_cases(
    rules: ScanRules = DEFAULT_RULES, fixture: Path = FIXTURE
) -> list[str]:
    """Ids of the stored cases the profile does not reproduce under ``rules``."""
    failing = []
    for case in json.loads(fixture.read_text(encoding="utf-8"))["cases"]:
        profile = run_case(case, rules)
        expected_events = [tuple(event) for event in case["events"]]
        if observed(profile) != expected_events or packets(profile) != case["internal"]:
            failing.append(case["case_id"])
    return failing


# One broken rule each; the oracle must fail for every one of them.
MUTANTS = {
    "window-24": ScanRules(window_passes=24),
    "window-26": ScanRules(window_passes=26),
    "hold-34": ScanRules(hold_passes=34),
    "hold-36": ScanRules(hold_passes=36),
    "max-1": ScanRules(max_presses=1),
    "max-3": ScanRules(max_presses=3),
    "type-cap-2": ScanRules(type_cap=2),
    "scan-period-10": ScanRules(scan_period=10),
    "scan-period-40": ScanRules(scan_period=40),
    "scan-order-ep1-first": ScanRules(scan_order=(1, 2)),
    "press-loses-the-closing-pass": ScanRules(press_wins_closing_pass=False),
    "no-long-release-at-the-boundary": ScanRules(long_release_at_boundary=False),
    "count-not-reset": ScanRules(reset_count_on_new_press=False),
}

# The rules found with held-out set 1 and the experiments; each mutant must fail
# the set-1 fixture (the F4 cases never reach these paths).
SET1_MUTANTS = {
    "hold-after-click-is-a-long-press": ScanRules(hold_after_click_is_click=False),
    "tier-1-at-99": ScanRules(stage_tiers=(99, 150)),
    "tier-1-at-101": ScanRules(stage_tiers=(101, 150)),
    "tier-2-at-149": ScanRules(stage_tiers=(100, 149)),
    "tier-2-at-151": ScanRules(stage_tiers=(100, 151)),
    "repeat-34": ScanRules(repeat_passes=34),
    "repeat-36": ScanRules(repeat_passes=36),
}


def set1_fails(rules: ScanRules) -> bool:
    """True as soon as one set-1 case is not reproduced."""
    for case in load_set1()["cases"]:
        profile = run_case(case, rules)
        if (
            observed(profile) != [tuple(e) for e in case["events"]]
            or packets(profile) != case["internal"]
        ):
            return True
    return False
