"""Both firmware profiles against held-out set 1 and the confirmatory experiments.

Set 1 was a blind test of the F4/F5 models. After it was scored it became training
data: with the experiments that explained its mismatches it fixed the rules of the
hold stages, the hold after a click, the E2490 endpoint lookup and the group change.
The logs of the emulation host are the ground truth (``firmware_emulated``, not
hardware). A second sealed set, unseen by these models, is the next test.
"""

from __future__ import annotations

from dataclasses import replace
import hashlib
import json

import pytest

from .firmware import oracle, oracle_e2490
from .firmware.contracts import UnsupportedInputError
from .firmware.e2489 import DEFAULT_RULES as E2489_RULES
from .firmware.e2490 import DEFAULT_RULES as E2490_RULES

E2489_CASES = oracle.load_set1()["cases"]
E2490_CASES = oracle_e2490.load_set1()["cases"]
# Canonical JSON (sorted keys, no spaces), so line endings cannot change it.
E2489_SHA256 = "1a136c458795e3809a743346b3ab64600811e273bca0d79181d7910474ab0b15"
E2490_SHA256 = "cd7fd4eb9a4472463469f7245e557eed403bee6d18b23d39ffb12edb29b26173"


def _canonical(data: dict) -> str:
    text = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def test_the_fixtures_are_pinned() -> None:
    assert _canonical(oracle.load_set1()) == E2489_SHA256
    assert _canonical(oracle_e2490.load_set1()) == E2490_SHA256


def test_the_fixtures_name_their_evidence() -> None:
    for data in (oracle.load_set1(), oracle_e2490.load_set1()):
        source = data["provenance"]["evidence_source"]
        assert source["kind"] == "firmware_emulated"
        assert "training data" in source["role"]
    labels = {c["evidence"] for c in E2489_CASES} | {c["evidence"] for c in E2490_CASES}
    assert labels == {"heldout-set-1", "exp-A", "exp-B"}
    assert len(E2489_CASES) == 558 and len(E2490_CASES) == 607


def test_no_instruction_address_is_stored() -> None:
    """Only observable fields: no hex address, no state dump."""
    for path in (oracle.SET1_FIXTURE, oracle_e2490.SET1_FIXTURE):
        text = path.read_text(encoding="utf-8")
        assert "0x1003" not in text and "0x2000" not in text
        assert "led_a" not in text  # driver calls carry neutral names


def test_every_e2489_case_is_reproduced() -> None:
    """Events, endpoints, counts, ticks and internal packets of all 558 cases."""
    assert oracle.failing_cases(E2489_RULES, oracle.SET1_FIXTURE) == []


def test_every_e2490_case_outside_the_unknown_region_is_reproduced() -> None:
    """Requests, indicator calls, button packets and host selectors."""
    assert oracle_e2490.set1_failing_cases(E2490_RULES) == []


@pytest.mark.parametrize("case_id", sorted(oracle_e2490.SET1_UNKNOWN))
def test_a_full_fifo_is_refused_not_guessed(case_id: str) -> None:
    case = next(c for c in E2490_CASES if c["case_id"] == case_id)
    with pytest.raises(UnsupportedInputError):
        oracle_e2490.run_plan(case)


def test_the_initial_selector_decides_the_endpoint() -> None:
    """Experiment A1: the same inputs with selector 2 publish on group 2; read as
    selector 1 they would not match."""
    case = next(c for c in E2490_CASES if c["case_id"] == "A1-m111-s2")
    assert oracle_e2490.set1_mismatches(case) == {}
    assert oracle_e2490.set1_mismatches({**case, "initial_selector": 1})


@pytest.mark.parametrize("name", oracle.SET1_MUTANTS)
def test_an_e2489_mutant_fails_set_1(name: str) -> None:
    assert oracle.set1_fails(oracle.SET1_MUTANTS[name]), f"{name!r} survived"


@pytest.mark.parametrize("name", oracle_e2490.SET1_MUTANTS)
def test_an_e2490_mutant_fails_set_1(name: str) -> None:
    rules = oracle_e2490.SET1_MUTANTS[name]
    assert oracle_e2490.set1_failing_cases(rules, first_only=True), f"{name!r} survived"


def test_the_old_e2490_rules_fail_set_1() -> None:
    """All new rules off at once: the frozen behaviour does not explain set 1."""
    old = replace(
        E2490_RULES,
        hold_after_click_is_click=False,
        group_change_packets=(11,),
        group_change_any_count=False,
        keep_selector_single_group=False,
        drop_only_when_none_active=False,
    )
    assert len(oracle_e2490.set1_failing_cases(old)) > 50
