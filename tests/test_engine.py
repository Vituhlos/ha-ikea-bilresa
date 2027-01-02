"""Unit tests for the gesture engine (pure logic, no Home Assistant runtime)."""

from __future__ import annotations

import pytest

from custom_components.ikea_bilresa.const import (
    ACTION_HOLD,
    ACTION_PRESS,
    ACTION_RELEASE,
    ACTION_ROTATE,
    ACTION_SHORT_RELEASE,
    DIRECTION_DOWN,
    DIRECTION_UP,
    ROLE_BUTTON,
    ROLE_SCROLL_DOWN,
    ROLE_SCROLL_UP,
)
from custom_components.ikea_bilresa.engine import GestureEngine
from custom_components.ikea_bilresa.model import BilresaWheel, SwitchEndpoint

NODE = 12


@pytest.fixture
def wheel() -> BilresaWheel:
    return BilresaWheel(
        node_id=NODE,
        name="Test wheel",
        product_name="BILRESA scroll wheel",
        serial="SER123",
        endpoints={
            1: SwitchEndpoint(1, 1, ROLE_SCROLL_UP),
            2: SwitchEndpoint(2, 1, ROLE_SCROLL_DOWN),
            3: SwitchEndpoint(3, 1, ROLE_BUTTON),
        },
    )


def _decoded(endpoint_id: int, role: str, event_type: str, count=None) -> dict:
    return {
        "node_id": NODE,
        "wheel_name": "Test wheel",
        "endpoint_id": endpoint_id,
        "channel": 1,
        "role": role,
        "event_type": event_type,
        "count": count,
        "raw": {},
    }


def test_single_notch(wheel: BilresaWheel) -> None:
    engine = GestureEngine()
    action = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 1)
    )
    assert action is not None
    assert action.type == ACTION_ROTATE
    assert action.direction == DIRECTION_UP
    assert action.notches == 1


def test_cumulative_ongoing_yields_deltas(wheel: BilresaWheel) -> None:
    engine = GestureEngine()
    a1 = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 6))
    a2 = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 12))
    a3 = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 18))
    assert [a1.notches, a2.notches, a3.notches] == [6, 6, 6]


def test_new_gesture_resets_after_complete(wheel: BilresaWheel) -> None:
    engine = GestureEngine()
    engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 4))
    action = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 5)
    )
    assert action.notches == 5


def test_ongoing_counter_wrap_resets(wheel: BilresaWheel) -> None:
    engine = GestureEngine()
    engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 8))
    # A lower count than last means a new gesture began.
    action = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 3)
    )
    assert action.notches == 3


def test_scroll_down_direction(wheel: BilresaWheel) -> None:
    engine = GestureEngine()
    action = engine.process(
        wheel, _decoded(2, ROLE_SCROLL_DOWN, "multi_press_complete", 2)
    )
    assert action.direction == DIRECTION_DOWN
    assert action.notches == 2


def test_scroll_initial_press_dispatches_first_notch_immediately(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    action = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))

    assert action is not None
    assert action.type == ACTION_ROTATE
    assert action.direction == DIRECTION_UP
    assert action.notches == 1


def test_scroll_initial_notch_is_not_counted_again_on_complete(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    first = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
    complete = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 1)
    )

    assert first is not None
    assert first.notches == 1
    assert complete is None


def test_scroll_initial_notch_is_subtracted_from_first_cumulative_batch(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    first = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
    ongoing = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 6)
    )
    complete = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 6)
    )

    assert first is not None
    assert ongoing is not None
    assert [first.notches, ongoing.notches] == [1, 5]
    assert complete is None


def test_eager_first_notch_preserves_exact_eighteen_count_total(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    actions = [
        engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press")),
        engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 6)),
        engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 12)),
        engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 18)),
        engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 18)),
    ]

    assert [action.notches for action in actions if action is not None] == [1, 5, 6, 6]
    assert sum(action.notches for action in actions if action is not None) == 18


def test_sanitized_bilresa_fast_trace_preserves_both_cumulative_sequences(
    wheel: BilresaWheel,
) -> None:
    """Replay the count jumps observed on Matter Server 9.1.0."""
    engine = GestureEngine()
    events = [
        ("initial_press", None),
        ("initial_press", None),
        ("multi_press_ongoing", 5),
        ("initial_press", None),
        ("multi_press_ongoing", 10),
        ("initial_press", None),
        ("multi_press_ongoing", 13),
        ("initial_press", None),
        ("multi_press_ongoing", 16),
        ("initial_press", None),
        ("multi_press_ongoing", 18),
        ("multi_press_complete", 18),
        ("initial_press", None),
        ("initial_press", None),
        ("multi_press_ongoing", 3),
        ("initial_press", None),
        ("multi_press_ongoing", 7),
        ("initial_press", None),
        ("multi_press_ongoing", 11),
        ("initial_press", None),
        ("multi_press_ongoing", 14),
        ("multi_press_complete", 14),
    ]
    actions = [
        engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, event_type, count))
        for event_type, count in events
    ]
    first_sequence = [action.notches for action in actions[:12] if action is not None]
    second_sequence = [action.notches for action in actions[12:] if action is not None]

    assert first_sequence == [1, 1, 3, 1, 4, 1, 2, 1, 2, 1, 1]
    assert sum(first_sequence) == 18
    assert second_sequence == [1, 1, 1, 1, 3, 1, 3, 1, 2]
    assert sum(second_sequence) == 14


def test_every_spec_ordered_sequence_from_one_to_eighteen_is_exact(
    wheel: BilresaWheel,
) -> None:
    for final_count in range(1, 19):
        engine = GestureEngine()
        actions = [engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))]
        for count in range(2, final_count + 1):
            actions.append(
                engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
            )
            actions.append(
                engine.process(
                    wheel,
                    _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", count),
                )
            )
        actions.append(
            engine.process(
                wheel,
                _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", final_count),
            )
        )

        assert sum(action.notches for action in actions if action is not None) == (
            final_count
        )


def test_duplicate_cumulative_count_does_not_repeat_a_batch(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    first = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 6))
    duplicate = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 6)
    )

    assert first is not None
    assert first.notches == 6
    assert duplicate is None


def test_stale_equal_count_keeps_new_eager_credit_for_next_increment(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 6))
    eager = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
    stale = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 6))
    next_count = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 7)
    )

    assert eager is not None
    assert eager.notches == 1
    assert stale is None
    assert next_count is None


@pytest.mark.parametrize("invalid_count", [None, True, -1, "2", 19])
def test_invalid_scroll_completion_clears_eager_accounting(
    wheel: BilresaWheel,
    invalid_count,
) -> None:
    wheel.endpoints[1].multi_press_max = 18
    engine = GestureEngine()
    eager = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
    invalid = engine.process(
        wheel,
        _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", invalid_count),
    )
    next_complete = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 1)
    )

    assert eager is not None
    assert eager.notches == 1
    assert invalid is None
    assert next_complete is not None
    assert next_complete.notches == 1


def test_scroll_zero_completion_ends_sequence_without_duplicate(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    eager = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
    overflow = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 0)
    )
    next_eager = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
    next_complete = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 1)
    )

    assert eager is not None
    assert eager.notches == 1
    assert overflow is None
    assert next_eager is not None
    assert next_eager.notches == 1
    assert next_complete is None


def test_multiple_initial_credits_preserve_exact_cumulative_total(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    first = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
    second = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
    ongoing = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 2)
    )

    assert first is not None
    assert second is not None
    assert [first.notches, second.notches] == [1, 1]
    assert ongoing is None


def test_eager_credits_are_isolated_by_direction_endpoint(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    up = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
    down = engine.process(wheel, _decoded(2, ROLE_SCROLL_DOWN, "initial_press"))
    up_complete = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 1)
    )
    down_complete = engine.process(
        wheel, _decoded(2, ROLE_SCROLL_DOWN, "multi_press_complete", 1)
    )

    assert up is not None
    assert down is not None
    assert up.direction == DIRECTION_UP
    assert down.direction == DIRECTION_DOWN
    assert up_complete is None
    assert down_complete is None


def test_scroll_release_events_add_no_delta(wheel: BilresaWheel) -> None:
    engine = GestureEngine()
    assert engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "short_release")) is None


@pytest.mark.parametrize(("count", "presses"), [(1, 1), (2, 2), (3, 3)])
def test_button_click_counts(wheel: BilresaWheel, count: int, presses: int) -> None:
    engine = GestureEngine()
    action = engine.process(
        wheel, _decoded(3, ROLE_BUTTON, "multi_press_complete", count)
    )
    assert action.type == ACTION_PRESS
    assert action.presses == presses


def test_button_hold_and_release(wheel: BilresaWheel) -> None:
    times = iter((10.0, 10.72, 11.5, 11.5))
    engine = GestureEngine(clock=lambda: next(times))
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    hold = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press"))
    release = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_release"))
    assert hold.type == ACTION_HOLD
    assert release.type == ACTION_RELEASE


@pytest.mark.parametrize("count", [1, 2, 3])
def test_short_release_precedes_completed_click(
    wheel: BilresaWheel, count: int
) -> None:
    now = [0.0]

    def clock() -> float:
        now[0] += 0.4  # every event 0.4 s after the one before
        return now[0]

    engine = GestureEngine(clock=clock)
    for _ in range(count):
        assert engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press")) is None
        action = engine.process(wheel, _decoded(3, ROLE_BUTTON, "short_release"))
        assert action is not None
        assert action.type == ACTION_SHORT_RELEASE
        assert (action.node_id, action.channel, action.endpoint_id) == (NODE, 1, 3)
    complete = engine.process(
        wheel, _decoded(3, ROLE_BUTTON, "multi_press_complete", count)
    )
    assert complete is not None
    assert (complete.type, complete.presses) == (ACTION_PRESS, count)
    # Holding still produces only hold and long-release actions.
    assert engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press")) is None
    hold = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press"))
    release = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_release"))
    assert hold is not None and hold.type == ACTION_HOLD
    assert release is not None and release.type == ACTION_RELEASE


@pytest.mark.parametrize(
    ("press", "gap"),
    [
        (False, None),  # no press seen in this connection
        (True, 12.0),  # hold arriving long after its press
    ],
)
def test_a_hold_not_seen_starting_live_acts_on_nothing(
    wheel: BilresaWheel, press: bool, gap: float | None
) -> None:
    now = [100.0]
    engine = GestureEngine(clock=lambda: now[0])
    if press:
        engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
        now[0] += gap

    assert engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press")) is None
    assert engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_release")) is None
    assert engine.stale_holds_dropped == 1

    # The next real press and hold work.
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    now[0] += 0.72
    hold = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press"))
    now[0] += 1.0
    release = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_release"))
    assert hold is not None and hold.type == ACTION_HOLD
    assert release is not None and release.type == ACTION_RELEASE


def test_a_press_and_hold_in_one_report_is_live(wheel: BilresaWheel) -> None:
    """Hardware has delivered a press and its next event in one report."""
    engine = GestureEngine(clock=lambda: 3.0)
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))

    hold = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press"))

    assert hold is not None and hold.type == ACTION_HOLD


def test_a_hold_reported_on_the_next_group_after_its_press_is_live(
    wheel: BilresaWheel,
) -> None:
    """The emulated firmware moves a press held across a group change."""
    now = [5.0]
    engine = GestureEngine(clock=lambda: now[0])
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    now[0] += 0.7

    hold = engine.process(wheel, _decoded(6, ROLE_BUTTON, "long_press"))

    assert hold is not None and hold.type == ACTION_HOLD


@pytest.mark.parametrize(("first", "second"), [(3, 6), (6, 3)])
def test_an_old_press_start_does_not_override_a_new_group_change(
    wheel: BilresaWheel, first: int, second: int
) -> None:
    """Each press ends on the other group's endpoint, twice, 20 s apart."""
    now = [5.0]
    engine = GestureEngine(clock=lambda: now[0])
    engine.process(wheel, _decoded(first, ROLE_BUTTON, "initial_press"))
    now[0] += 0.7
    hold = engine.process(wheel, _decoded(second, ROLE_BUTTON, "long_press"))
    release = engine.process(wheel, _decoded(second, ROLE_BUTTON, "long_release"))
    assert hold is not None and hold.type == ACTION_HOLD
    assert release is not None and release.type == ACTION_RELEASE

    # The first endpoint's start was never closed; the opposite change follows.
    now[0] += 20.0
    engine.process(wheel, _decoded(second, ROLE_BUTTON, "initial_press"))
    now[0] += 0.7
    hold = engine.process(wheel, _decoded(first, ROLE_BUTTON, "long_press"))
    release = engine.process(wheel, _decoded(first, ROLE_BUTTON, "long_release"))

    assert hold is not None and hold.type == ACTION_HOLD
    assert hold.endpoint_id == first
    assert hold.observed_duration_ms is None
    assert release is not None and release.type == ACTION_RELEASE
    assert engine.stale_holds_dropped == 0


@pytest.mark.parametrize(
    "finish", ["short_release", "multi_press_complete", "long_release"]
)
def test_a_finished_press_does_not_admit_a_hold_on_another_endpoint(
    wheel: BilresaWheel, finish: str
) -> None:
    now = [5.0]
    engine = GestureEngine(clock=lambda: now[0])
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    now[0] += 0.1
    # Each finishing event has to end the press by itself.
    engine.process(wheel, _decoded(3, ROLE_BUTTON, finish))
    now[0] += 0.5

    # Its own InitialPress was lost: the finished press is no evidence.
    assert engine.process(wheel, _decoded(6, ROLE_BUTTON, "long_press")) is None
    assert engine.process(wheel, _decoded(6, ROLE_BUTTON, "long_release")) is None
    assert engine.stale_holds_dropped == 1


def test_an_unrelated_completion_keeps_the_live_press_of_another_endpoint(
    wheel: BilresaWheel,
) -> None:
    now = [5.0]
    engine = GestureEngine(clock=lambda: now[0])
    engine.process(wheel, _decoded(6, ROLE_BUTTON, "initial_press"))
    now[0] += 0.3
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "multi_press_complete"))
    now[0] += 0.4

    hold = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press"))
    release = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_release"))

    assert hold is not None and hold.type == ACTION_HOLD
    assert hold.observed_duration_ms is None
    assert release is not None and release.type == ACTION_RELEASE
    assert release.observed_duration_ms is None
    assert engine.stale_holds_dropped == 0


@pytest.mark.parametrize("first", ["hold_on_other", "release_first"])
def test_a_cross_group_hold_uses_up_the_press_it_belongs_to(
    wheel: BilresaWheel, first: str
) -> None:
    now = [5.0]
    engine = GestureEngine(clock=lambda: now[0])
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    now[0] += 0.7
    assert engine.process(wheel, _decoded(6, ROLE_BUTTON, "long_press")) is not None
    if first == "release_first":
        assert engine.process(wheel, _decoded(6, ROLE_BUTTON, "long_release"))
    now[0] += 1.0

    # The press of endpoint 3 is spent: a hold there needs its own press.
    assert engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press")) is None
    assert engine.stale_holds_dropped == 1


@pytest.mark.parametrize("repeat_after", [3.0, 15.0])
def test_a_repeated_cross_group_hold_keeps_its_release(
    wheel: BilresaWheel, repeat_after: float
) -> None:
    """A repeat of an admitted hold is no second hold and no stale one."""
    now = [5.0]
    engine = GestureEngine(clock=lambda: now[0])
    # Endpoint 6 keeps an old start that never closed (its press ended on 3).
    engine.process(wheel, _decoded(6, ROLE_BUTTON, "initial_press"))
    now[0] += 20.0
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    now[0] += 0.7
    hold = engine.process(wheel, _decoded(6, ROLE_BUTTON, "long_press"))
    assert hold is not None and hold.type == ACTION_HOLD
    now[0] += repeat_after
    assert engine.process(wheel, _decoded(6, ROLE_BUTTON, "long_press")) is None

    release = engine.process(wheel, _decoded(6, ROLE_BUTTON, "long_release"))

    assert release is not None and release.type == ACTION_RELEASE
    assert engine.stale_holds_dropped == 0
    # The press is spent; the release does not leave a hold admissible.
    assert engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press")) is None


def test_a_repeated_same_endpoint_hold_keeps_its_release(wheel: BilresaWheel) -> None:
    now = [5.0]
    engine = GestureEngine(clock=lambda: now[0])
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    now[0] += 0.7
    hold = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press"))
    assert hold is not None and hold.type == ACTION_HOLD
    now[0] += 15.0
    assert engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press")) is None

    release = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_release"))

    assert release is not None and release.type == ACTION_RELEASE
    assert engine.stale_holds_dropped == 0


@pytest.mark.parametrize(("first", "second"), [(3, 6), (6, 3)])
def test_a_same_endpoint_hold_uses_up_its_cross_group_press_evidence(
    wheel: BilresaWheel, first: int, second: int
) -> None:
    now = [5.0]
    engine = GestureEngine(clock=lambda: now[0])
    engine.process(wheel, _decoded(first, ROLE_BUTTON, "initial_press"))
    now[0] += 0.7
    hold = engine.process(wheel, _decoded(first, ROLE_BUTTON, "long_press"))
    assert hold is not None and hold.type == ACTION_HOLD
    assert hold.observed_duration_ms == 700
    now[0] += 0.3

    assert engine.process(wheel, _decoded(second, ROLE_BUTTON, "long_press")) is None
    assert engine.process(wheel, _decoded(second, ROLE_BUTTON, "long_release")) is None
    assert engine.stale_holds_dropped == 1
    release = engine.process(wheel, _decoded(first, ROLE_BUTTON, "long_release"))
    assert release is not None and release.type == ACTION_RELEASE
    assert release.observed_duration_ms == 1000

    # A fresh press can still admit a hold, including a group change.
    engine.process(wheel, _decoded(second, ROLE_BUTTON, "initial_press"))
    now[0] += 0.7
    hold = engine.process(wheel, _decoded(first, ROLE_BUTTON, "long_press"))
    release = engine.process(wheel, _decoded(first, ROLE_BUTTON, "long_release"))
    assert hold is not None and hold.type == ACTION_HOLD
    assert release is not None and release.type == ACTION_RELEASE
    assert engine.stale_holds_dropped == 1


def test_a_same_endpoint_hold_preserves_another_endpoints_newer_press(
    wheel: BilresaWheel,
) -> None:
    now = [5.0]
    engine = GestureEngine(clock=lambda: now[0])
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    now[0] += 0.2
    engine.process(wheel, _decoded(6, ROLE_BUTTON, "initial_press"))
    now[0] += 0.5
    first_hold = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press"))
    assert first_hold is not None and first_hold.type == ACTION_HOLD
    now[0] += 0.2

    # Admitting endpoint 3 must not consume the newer press of endpoint 6.
    second_hold = engine.process(wheel, _decoded(9, ROLE_BUTTON, "long_press"))
    assert second_hold is not None and second_hold.type == ACTION_HOLD
    assert second_hold.observed_duration_ms is None
    for endpoint in (3, 9):
        release = engine.process(wheel, _decoded(endpoint, ROLE_BUTTON, "long_release"))
        assert release is not None and release.type == ACTION_RELEASE
    assert engine.stale_holds_dropped == 0


def test_an_endpoints_own_start_older_than_the_guard_is_still_a_stale_hold(
    wheel: BilresaWheel,
) -> None:
    """A late hold with no newer press on the node stays dropped."""
    now = [5.0]
    engine = GestureEngine(clock=lambda: now[0])
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    now[0] += 12.0

    assert engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press")) is None
    assert engine.stale_holds_dropped == 1


def test_an_accepted_hold_clears_the_stale_marker_of_its_endpoint(
    wheel: BilresaWheel,
) -> None:
    now = [5.0]
    engine = GestureEngine(clock=lambda: now[0])
    # A hold whose press was never seen, and whose release is lost.
    assert engine.process(wheel, _decoded(6, ROLE_BUTTON, "long_press")) is None
    now[0] += 30.0
    # The next hold on that endpoint is accepted through its group's press.
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    now[0] += 0.7
    hold = engine.process(wheel, _decoded(6, ROLE_BUTTON, "long_press"))
    release = engine.process(wheel, _decoded(6, ROLE_BUTTON, "long_release"))

    assert hold is not None and hold.type == ACTION_HOLD
    assert release is not None and release.type == ACTION_RELEASE


def test_hold_duration_uses_one_uninterrupted_monotonic_press(
    wheel: BilresaWheel,
) -> None:
    times = iter((10.0, 10.6, 12.25))
    engine = GestureEngine(clock=lambda: next(times))

    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    hold = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press"))
    release = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_release"))

    assert hold is not None
    assert hold.observed_duration_ms == 600
    assert release is not None
    assert release.observed_duration_ms == 2250


def test_current_position_release_bounds_observed_duration(
    wheel: BilresaWheel,
) -> None:
    """A position report can precede LongRelease; the duration must survive it."""
    now = 10.0
    engine = GestureEngine(clock=lambda: now)
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    engine.observe_position(NODE, 3, 1)
    now = 12.0
    engine.observe_position(NODE, 3, 0)
    now = 12.5

    release = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_release"))

    assert release is not None
    assert release.observed_duration_ms == 2000


def test_a_pressed_position_after_a_stale_release_report_keeps_the_press(
    wheel: BilresaWheel,
) -> None:
    now = 10.0
    engine = GestureEngine(clock=lambda: now)
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    engine.observe_position(NODE, 3, 0)
    engine.observe_position(NODE, 3, 1)
    now = 13.0

    release = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_release"))

    assert release is not None
    assert release.observed_duration_ms == 3000


def test_a_late_hold_stays_stale_after_a_release_position(
    wheel: BilresaWheel,
) -> None:
    """The release report must not make an old press look like a live hold."""
    now = 10.0
    engine = GestureEngine(clock=lambda: now)
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    now = 10.2
    engine.observe_position(NODE, 3, 0)
    now = 40.0

    assert engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press")) is None
    assert engine.stale_holds_dropped == 1


def test_zero_press_completion_is_not_reinterpreted_as_single(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    assert (
        engine.process(wheel, _decoded(3, ROLE_BUTTON, "multi_press_complete", 0))
        is None
    )


def test_button_count_above_reported_multi_press_max_is_ignored(
    wheel: BilresaWheel,
) -> None:
    wheel.endpoints[3].multi_press_max = 2
    engine = GestureEngine()
    assert (
        engine.process(wheel, _decoded(3, ROLE_BUTTON, "multi_press_complete", 3))
        is None
    )


def test_dual_button_overflow_releases_without_a_completed_press() -> None:
    """Three rapid E2489 taps: releases are reported, the completion is not.

    Matter 1.6 permits MultiPressComplete(0) once MultiPressMax is exceeded;
    the short releases already happened, so they stay on the bus.
    """
    dual = BilresaWheel(
        node_id=NODE,
        name="Test button",
        product_name="BILRESA dual button",
        serial=None,
        endpoints={
            1: SwitchEndpoint(1, None, ROLE_BUTTON, multi_press_max=2),
            2: SwitchEndpoint(2, None, ROLE_BUTTON, multi_press_max=2),
        },
    )
    engine = GestureEngine()

    def button(event_type: str, count=None) -> dict:
        return {**_decoded(1, ROLE_BUTTON, event_type, count), "channel": None}

    releases = []
    for _ in range(2):
        engine.process(dual, button("initial_press"))
        releases.append(engine.process(dual, button("short_release")))
    assert [(a.type, a.channel, a.endpoint_id) for a in releases if a] == [
        (ACTION_SHORT_RELEASE, None, 1),
        (ACTION_SHORT_RELEASE, None, 1),
    ]
    assert engine.process(dual, button("multi_press_complete", 0)) is None


def test_released_current_position_preserves_active_scroll_sequence(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 8))
    engine.observe_position(NODE, 1, 0)

    action = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 10)
    )

    assert action is not None
    assert action.notches == 2


def test_position_release_does_not_duplicate_eager_single_notch(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    first = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
    engine.observe_position(NODE, 1, 0)
    complete = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 1)
    )

    assert first is not None
    assert first.notches == 1
    assert complete is None


def test_lower_counter_after_incomplete_gesture_uses_eager_credit_once(
    wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_ongoing", 8))
    first = engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
    complete = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 1)
    )

    assert first is not None
    assert first.notches == 1
    assert complete is None


def test_reset_drops_eager_scroll_credit(wheel: BilresaWheel) -> None:
    engine = GestureEngine()
    engine.process(wheel, _decoded(1, ROLE_SCROLL_UP, "initial_press"))
    engine.reset()

    complete = engine.process(
        wheel, _decoded(1, ROLE_SCROLL_UP, "multi_press_complete", 1)
    )

    assert complete is not None
    assert complete.notches == 1


def test_stuck_button_release_duration_is_bounded(wheel: BilresaWheel) -> None:
    """A retained press cannot expose an unbounded duration to HA automations."""
    now = [5.0]
    engine = GestureEngine(clock=lambda: now[0])
    engine.process(wheel, _decoded(3, ROLE_BUTTON, "initial_press"))
    now[0] += 0.8
    assert engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_press")) is not None

    now[0] += 7200
    release = engine.process(wheel, _decoded(3, ROLE_BUTTON, "long_release"))

    assert release is not None and release.type == ACTION_RELEASE
    assert release.observed_duration_ms == 3_600_000


@pytest.fixture
def grouped_wheel() -> BilresaWheel:
    roles = (ROLE_SCROLL_UP, ROLE_SCROLL_DOWN, ROLE_BUTTON)
    return BilresaWheel(
        node_id=NODE,
        name="Test wheel",
        product_name="BILRESA scroll wheel",
        serial="SER123",
        endpoints={
            endpoint: SwitchEndpoint(
                endpoint, (endpoint - 1) // 3 + 1, roles[(endpoint - 1) % 3]
            )
            for endpoint in range(1, 10)
        },
    )


def _turn(engine: GestureEngine, wheel: BilresaWheel, *reports) -> dict[int, int]:
    """Feed (endpoint, event, count) scroll reports; notches emitted per endpoint."""
    totals: dict[int, int] = {}
    for endpoint, event_type, count in reports:
        role = wheel.endpoints[endpoint].role
        action = engine.process(wheel, _decoded(endpoint, role, event_type, count))
        if action is not None:
            assert action.endpoint_id == endpoint
            totals[endpoint] = totals.get(endpoint, 0) + action.notches
    return totals


def _reports(*steps: str) -> list[tuple[int, str, int | None]]:
    """``"7:I"``, ``"7:R"``, ``"7:O18"``, ``"1:C18"`` as scroll reports."""
    names = {
        "I": "initial_press",
        "R": "short_release",
        "O": "multi_press_ongoing",
        "C": "multi_press_complete",
    }
    return [
        (int(step[0]), names[step[2]], int(step[3:]) if step[3:] else None)
        for step in steps
    ]


# A physical E2490 (firmware 1.9.15, 2026-12-30), events 65808-65822: the group
# button was pressed right after a turn on group 3, so the final count of that turn
# was reported on group 1. The original firmware does the same in emulation.
_GROUP_CHANGED_AFTER_TURN = (
    "7:I 7:R 7:I 7:O7 7:R 7:I 7:O11 7:R 7:I 7:O17 7:R 7:I 7:O18 7:R 1:C18"
)


def test_a_turn_completed_on_the_next_group_is_not_counted_twice(
    grouped_wheel: BilresaWheel,
) -> None:
    engine = GestureEngine()
    turn = _reports(*_GROUP_CHANGED_AFTER_TURN.split())
    assert _turn(engine, grouped_wheel, *turn) == {7: 18}
    # Nothing is left behind for the next turn on either group.
    assert _turn(engine, grouped_wheel, *_reports("7:I", "7:R", "7:C1")) == {7: 1}
    again = _reports("1:I", "1:R", "1:I", "1:O5", "1:R", "1:C5")
    assert _turn(engine, grouped_wheel, *again) == {1: 5}


@pytest.mark.parametrize(
    ("steps", "expected"),
    [
        ("1:I 1:R 4:C1", {1: 1}),
        ("2:I 2:R 5:I 5:O2 5:R 5:C2", {2: 1, 5: 1}),
        ("1:I 1:R 1:I 1:O6 1:R 4:I 4:O11 4:R 7:I 7:O15 7:R 7:C15", {1: 6, 4: 5, 7: 4}),
    ],
)
def test_a_turn_that_continues_on_the_next_group_keeps_its_count(
    grouped_wheel: BilresaWheel, steps: str, expected: dict[int, int]
) -> None:
    engine = GestureEngine()
    assert _turn(engine, grouped_wheel, *_reports(*steps.split())) == expected


def test_a_group_change_keeps_the_other_directions_open_turn(
    grouped_wheel: BilresaWheel,
) -> None:
    """The wheel counts each direction on its own, across the groups."""
    engine = GestureEngine()
    steps = _reports("1:I", "1:R", "2:I", "2:R", "4:C1", "5:I", "5:O3", "5:R", "5:C3")
    assert _turn(engine, grouped_wheel, *steps) == {1: 1, 2: 1, 5: 2}


def test_an_old_unfinished_turn_does_not_take_notches_from_another_group(
    grouped_wheel: BilresaWheel,
) -> None:
    """A completion lost long ago must not swallow a later turn on another group."""
    now = [0.0]
    engine = GestureEngine(clock=lambda: now[0])
    _turn(engine, grouped_wheel, *_reports("1:I", "1:R", "1:I", "1:O5", "1:R"))
    now[0] += 60
    turn = _reports("4:I", "4:R", "4:I", "4:O7", "4:R", "4:C7")
    assert _turn(engine, grouped_wheel, *turn) == {4: 7}
    assert _turn(engine, grouped_wheel, *_reports("1:I", "1:R", "1:C1")) == {1: 1}
