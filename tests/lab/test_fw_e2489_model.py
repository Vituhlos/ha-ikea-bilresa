"""E2489 profile: new input sequences, refusals, determinism and independence.

The sequences below are not in the stored emulation cases. Their expected events
were worked out by hand from the rules in the F4 report (a scan every 20 ticks, a
hold at the 35th pass, a window closed after the 25th) and written down before
the profile ran, so they are not produced by the code they test.
"""

from __future__ import annotations

import ast
from dataclasses import replace
import hashlib
import json
from pathlib import Path

import pytest

from .firmware import contracts, e2489, oracle
from .firmware.contracts import (
    FirmwareInput,
    InconsistentTimeError,
    InvalidInputError,
    ProfileIdentityError,
    UnsupportedInputError,
)
from .firmware.e2489 import (
    DEFAULT_RULES,
    E2489_PROFILE,
    E2489Profile,
    ScanRules,
    run_e2489,
)
from .firmware.oracle import (
    MUTANTS,
    inputs_from_edges,
    load_fixture,
    observed,
    packets,
)

I, S, L, R, O, C = (  # noqa: E741
    "InitialPress",
    "ShortRelease",
    "LongPress",
    "LongRelease",
    "MultiPressOngoing",
    "MultiPressComplete",
)
ROOT = Path(__file__).parents[2]
PACKAGE = Path(__file__).parent / "firmware"


def run(edges: list[list[int]], through: int, **kwargs) -> list[tuple]:
    return observed(run_e2489(inputs_from_edges(edges), through, **kwargs))


# (name, edges [tick, line, pressed], through_tick, expected (tick, ep, name, count))
NOVEL = [
    (
        "press at tick 0 is seen by the first scan",
        [[0, 1, 1], [41, 1, 0]],
        700,
        [(0, 1, I, None), (60, 1, S, None), (580, 1, C, 1)],
    ),
    (
        "EXTRAPOLATION (hold of 50 passes, the evidence reaches 38): one LongRelease",
        [[0, 1, 1], [1000, 1, 0]],
        1100,
        [(0, 1, I, None), (700, 1, L, None), (1000, 1, R, None)],
    ),
    (
        "EXTRAPOLATION (count 5, evidence to 4): five presses end in Complete(0)",
        [
            [1, 1, 1],
            [61, 1, 0],
            [141, 1, 1],
            [201, 1, 0],
            [281, 1, 1],
            [341, 1, 0],
            [421, 1, 1],
            [481, 1, 0],
            [561, 1, 1],
            [621, 1, 0],
        ],
        1200,
        [
            (20, 1, I, None),
            (80, 1, S, None),
            (220, 1, I, None),
            (220, 1, O, 2),
            (220, 1, S, None),
            (1160, 1, C, 0),
        ],
    ),
    (
        "a held EP1 does not disturb a single click on EP2",
        [[1, 1, 1], [301, 2, 1], [361, 2, 0], [761, 1, 0]],
        1000,
        [
            (20, 1, I, None),
            (320, 2, I, None),
            (380, 2, S, None),
            (720, 1, L, None),
            (780, 1, R, None),
            (900, 2, C, 1),
        ],
    ),
    (
        "hold boundary shifted by a phase: release in the 35th pass",
        [[21, 1, 1], [739, 1, 0]],
        1300,
        [(40, 1, I, None), (740, 1, R, None)],
    ),
    (
        "hold boundary shifted by a phase: release in the 34th pass",
        [[21, 1, 1], [719, 1, 0]],
        1300,
        [(40, 1, I, None), (720, 1, S, None), (1240, 1, C, 1)],
    ),
    (
        "hold boundary shifted by a phase: release just after the LongPress",
        [[21, 1, 1], [759, 1, 0]],
        1300,
        [(40, 1, I, None), (740, 1, L, None), (760, 1, R, None)],
    ),
    (
        "second press seen in the closing pass joins the first click",
        [[101, 1, 1], [161, 1, 0], [681, 1, 1], [761, 1, 0]],
        1320,
        [
            (120, 1, I, None),
            (180, 1, S, None),
            (780, 1, I, None),
            (780, 1, O, 2),
            (780, 1, S, None),
            (1300, 1, C, 2),
        ],
    ),
    (
        "second press one scan later is a new gesture",
        [[101, 1, 1], [161, 1, 0], [701, 1, 1], [761, 1, 0]],
        1320,
        [
            (120, 1, I, None),
            (180, 1, S, None),
            (700, 1, C, 1),
            (720, 1, I, None),
            (780, 1, S, None),
            (1300, 1, C, 1),
        ],
    ),
]


@pytest.mark.parametrize(
    ("edges", "through", "expected"),
    [case[1:] for case in NOVEL],
    ids=[case[0] for case in NOVEL],
)
def test_new_sequences_match_the_hand_derived_events(edges, through, expected) -> None:
    assert run(edges, through) == expected


NOVEL_MUTANTS = [
    "window-24",
    "window-26",
    "hold-34",
    "hold-36",
    "max-1",
    "max-3",
    "scan-period-10",
    "press-loses-the-closing-pass",
    "no-long-release-at-the-boundary",
]


@pytest.mark.parametrize("name", NOVEL_MUTANTS)
def test_a_mutated_rule_fails_the_new_sequences(name: str) -> None:
    """Classification, timing and click count are all caught outside the goldens."""
    rules = MUTANTS[name]
    failed = [
        label
        for label, edges, through, expected in NOVEL
        if run(edges, through, rules=rules) != expected
    ]
    assert failed, f"mutant {name!r} survived the new sequences"


# -- refusals ------------------------------------------------------------------


def press(tick: int, source: str = "ep1", level: int = 0) -> FirmwareInput:
    return FirmwareInput("gpio_button", tick, source, level)


@pytest.mark.parametrize(
    "identity",
    [
        replace(E2489_PROFILE, image_sha256="0" * 64),
        replace(E2489_PROFILE, pid=0x8000),  # the E2490 product id
        replace(E2489_PROFILE, model="E2490"),
        replace(E2489_PROFILE, firmware_version="1.8.7"),
        replace(E2489_PROFILE, sw_version=1),
        replace(E2489_PROFILE, vid=0x1234),
    ],
)
def test_a_wrong_identity_is_refused(identity) -> None:
    with pytest.raises(ProfileIdentityError):
        E2489Profile(identity=identity)
    with pytest.raises(ProfileIdentityError):
        run_e2489([], 20, identity=identity)


@pytest.mark.parametrize(
    "item",
    [
        FirmwareInput("electrical_ab", 5, "ep1", 1),
        FirmwareInput("detected_rotary_impulse", 5, "ep1", 1),
        FirmwareInput("approx_mechanical_notch", 5, "ep1", 1),
        FirmwareInput("gpio_button", 5, "ep3", 0),
        FirmwareInput("gpio_button", 5, "center", 0),
    ],
)
def test_inputs_without_verified_behaviour_are_refused(item) -> None:
    with pytest.raises(UnsupportedInputError):
        E2489Profile().apply(item)


@pytest.mark.parametrize(
    "item",
    [
        press(-1),
        press(1.5),  # type: ignore[arg-type]
        press("5"),  # type: ignore[arg-type]
        press(True),  # type: ignore[arg-type]
        press(5, level=2),
        press(5, level=True),  # type: ignore[arg-type]
        press(5, level=0.0),  # type: ignore[arg-type]
        FirmwareInput("gpio_button", 5, "ep1", None),
    ],
)
def test_malformed_inputs_are_refused(item) -> None:
    with pytest.raises(InvalidInputError):
        E2489Profile().apply(item)


def test_inconsistent_time_is_refused() -> None:
    profile = E2489Profile()
    profile.apply(press(50))
    with pytest.raises(InconsistentTimeError):  # before the previous input
        profile.apply(press(40, level=1))
    profile.advance_to(59)  # the scans of 20 and 40 have run
    with pytest.raises(InconsistentTimeError):  # in the past
        profile.apply(press(55, level=1))
    with pytest.raises(InconsistentTimeError):  # the clock does not go back
        profile.advance_to(58)
    profile.apply(press(60, level=1))  # the scan of 60 has not run yet
    profile.advance_to(60)
    with pytest.raises(InconsistentTimeError):  # the scan of 60 already ran
        profile.apply(press(60, "ep2"))
    with pytest.raises(InvalidInputError):
        profile.advance_to(-5)
    with pytest.raises(InconsistentTimeError):  # beyond the run horizon
        run_e2489([press(100)], 80)


# -- determinism and isolation ---------------------------------------------------

CASES = load_fixture()["cases"]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["case_id"])
def test_a_run_is_deterministic_and_independent_of_how_time_is_stepped(case) -> None:
    inputs = inputs_from_edges(case["edges"])
    gate = bool(case["operating_gate"])
    reference = run_e2489(inputs, case["through_tick"], operating_gate=gate)
    again = run_e2489(inputs, case["through_tick"], operating_gate=gate)
    assert observed(again) == observed(reference)
    assert [i.op_seq for i in reference.intents] == list(range(len(reference.intents)))

    # Inputs and time interleaved, in uneven steps.
    stepped = E2489Profile(operating_gate=gate)
    clock = 0
    for item in inputs:
        clock = max(clock, item.tick - 1)
        stepped.advance_to(clock)
        stepped.apply(item)
    for target in range(clock, case["through_tick"] + 1, 7):
        stepped.advance_to(target)
    stepped.advance_to(case["through_tick"])
    assert observed(stepped) == observed(reference)
    assert packets(stepped) == packets(reference)


def test_instances_share_no_state() -> None:
    first, second = E2489Profile(), E2489Profile()
    first.apply(press(1))
    first.advance_to(40)
    assert second.intents == [] and second.internal_packets == []
    second.apply(press(1, "ep2"))
    second.advance_to(40)
    assert [i.endpoint for i in first.intents] == [1]
    assert [i.endpoint for i in second.intents] == [2]
    assert E2489Profile().intents == []  # a new one starts clean
    assert ScanRules() == DEFAULT_RULES


# -- the fixture is a provisional precursor, not the public contract ---------------


def _keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in _keys(v)}
    return set()


def test_the_fixture_declares_its_provenance_and_stays_free_of_binary_traces() -> None:
    data = load_fixture()
    assert data["format"] == "lab-firmware-vectors/0"
    assert data["status"].startswith("provisional")
    assert data["clock_mode"] == "firmware_ticks"
    source = data["provenance"]["evidence_source"]
    assert source["kind"] == "firmware_emulated" and source["not"] == "recorded_raw"
    assert len(source["archive_sha256"]) == len(source["source_file_sha256"]) == 64
    firmware = data["provenance"]["firmware"]
    assert firmware["image_sha256"] == E2489_PROFILE.image_sha256
    assert int(firmware["vid"], 16) == E2489_PROFILE.vid
    assert int(firmware["pid"], 16) == E2489_PROFILE.pid
    assert firmware["sw_version"] == E2489_PROFILE.sw_version
    assert firmware["firmware_version"] == E2489_PROFILE.firmware_version
    # Nothing that points into the original binary.
    assert not _keys(data["cases"]) & {"pc", "state_changes", "trace", "logs"}
    text = (
        Path(__file__)
        .parent.joinpath("firmware/fixtures/e2489_f4.json")
        .read_text(encoding="utf-8")
    )
    assert "0x1003" not in text and "0x2000" not in text


# -- independence from the production code --------------------------------------------


def test_the_firmware_package_imports_nothing_from_the_integration() -> None:
    forbidden = ("custom_components", "homeassistant")
    for path in PACKAGE.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                assert node.level <= 1, f"{path.name} reaches above its package"
                modules = [node.module or ""] if node.level == 0 else []
            else:
                continue
            assert not [m for m in modules if m.split(".")[0] in forbidden], path.name
        source = path.read_text(encoding="utf-8")
        for name in ("GestureEngine", "LightBinding", "parse_node", "decode_event"):
            assert name not in source, f"{path.name} mentions {name}"


def test_nothing_in_the_loaded_package_comes_from_the_integration() -> None:
    """At run time too: no name in the package's modules was defined in production."""
    for module in (e2489, contracts, oracle):
        for name, value in vars(module).items():
            origin = getattr(value, "__module__", None) or ""
            if isinstance(value, type(module)):  # an imported module
                origin = value.__name__
            assert not origin.startswith(("custom_components", "homeassistant")), (
                f"{module.__name__}.{name} comes from {origin}"
            )


# -- gaps the review found: boundaries, return values, extrapolation flags -----------


def test_an_input_exactly_at_the_horizon_is_applied() -> None:
    assert observed(run_e2489([press(80)], 80)) == [(80, 1, I, None)]
    with pytest.raises(InvalidInputError):
        run_e2489([press("5")], 80)  # type: ignore[arg-type]


def test_advance_to_returns_exactly_the_new_requests() -> None:
    profile = E2489Profile()
    profile.apply(press(1))
    first = profile.advance_to(20)
    assert [i.event_name for i in first] == [I]
    assert profile.advance_to(20) == []  # nothing new
    profile.apply(press(61, level=1))
    second = profile.advance_to(80)
    assert [i.event_name for i in second] == [S]
    assert profile.intents == first + second


def test_input_order_is_checked_against_the_previous_input() -> None:
    profile = E2489Profile()
    profile.apply(press(10))
    profile.apply(press(50, level=1))
    with pytest.raises(InconsistentTimeError):
        profile.apply(press(30))


def test_a_negative_clock_is_invalid() -> None:
    with pytest.raises(InvalidInputError):
        E2489Profile().advance_to(-1)


def test_every_intent_names_its_provenance() -> None:
    intents = run_e2489([press(1), press(61, level=1)], 620).intents
    assert intents
    assert {i.evidence_kind for i in intents} == {"firmware_emulated"}


def test_no_emulated_case_touches_an_extrapolated_path() -> None:
    for case in CASES:
        profile = run_e2489(
            inputs_from_edges(case["edges"]),
            case["through_tick"],
            operating_gate=bool(case["operating_gate"]),
        )
        assert not any(i.extrapolated for i in profile.intents), case["case_id"]
        assert not any(p.extrapolated for p in profile.internal_packets)


def test_a_press_held_after_a_click_is_the_next_click() -> None:
    """Experiment B2: no stage packet while the window's count is above zero; the
    release counts as the second click. Worked out by hand from that rule."""
    edges = [[1, 1, 1], [61, 1, 0], [141, 1, 1], [1001, 1, 0]]
    profile = run_e2489(inputs_from_edges(edges), 1600)
    assert observed(profile) == [
        (20, 1, I, None),
        (80, 1, S, None),
        (1020, 1, I, None),
        (1020, 1, "MultiPressOngoing", 2),
        (1020, 1, S, None),
        (1540, 1, "MultiPressComplete", 2),
    ]
    assert packets(profile) == [
        [20, 0, 0, 0],
        [80, 0, 1, 1],
        [1020, 0, 2, 2],
        [1540, 0, 11, 2],
    ]
    assert not any(i.extrapolated for i in profile.intents)


def test_hold_stages_and_their_releases() -> None:
    """Experiment B1, worked out by hand: 4/6/8 at passes 35/100/150, 10 every 35
    passes after that; only the releases 5/7/9 reach Matter (as LongRelease)."""
    edges = [[1, 2, 1], [20 * 221 + 1, 2, 0]]  # released at pass 221
    profile = run_e2489(inputs_from_edges(edges), 5000)
    assert packets(profile) == [
        [20, 2, 0, 0],
        [720, 2, 4, 0],
        [2020, 2, 6, 0],
        [3020, 2, 8, 0],
        [3720, 2, 10, 0],
        [4420, 2, 10, 0],
        [4440, 2, 9, 0],
    ]
    assert observed(profile) == [
        (20, 2, I, None),
        (720, 2, L, None),
        (4440, 2, R, None),
    ]
    # at exactly a tier the release comes without that stage's packet
    edges = [[1, 1, 1], [20 * 100 + 1, 1, 0]]
    assert packets(run_e2489(inputs_from_edges(edges), 2100))[-1] == [2020, 0, 7, 0]


def test_a_hold_beyond_the_pass_counter_is_flagged() -> None:
    """UNKNOWN: the counter's width and overflow; past 65535 passes it is a guess."""
    end = 20 * 65540
    profile = run_e2489(inputs_from_edges([[1, 1, 1], [end - 19, 1, 0]]), end)
    assert profile.intents[-1].event_name == R and profile.intents[-1].extrapolated
    assert not profile.intents[0].extrapolated


# -- the fixture is pinned: a change of data and model together cannot pass -----------

ARCHIVE_SHA256 = "dd07c0efb3c04daf310f356d3b4f8e4c06f5d721a0cd265c95029d5541144c9b"
SOURCE_SHA256 = "3b100364cd498bf583cbd04f5791446c7b3cf7c0a8a4aaac6889f102d2dae148"
# Canonical JSON (sorted keys, no spaces), so line endings cannot change it.
FIXTURE_SHA256 = "a35926eb77c8a59d7411e6e1c746b4837d5ede262c4b69238ac0767ce4f80c79"


def test_the_fixture_hashes_are_pinned() -> None:
    data = load_fixture()
    source = data["provenance"]["evidence_source"]
    assert source["archive_sha256"] == ARCHIVE_SHA256
    assert source["source_file_sha256"] == SOURCE_SHA256
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    assert hashlib.sha256(canonical.encode()).hexdigest() == FIXTURE_SHA256
