"""The capture/replay harness, and a capture of the defect it exists to find.

A capture recorded on the physical wheel becomes a permanent test here. The
value is that a defect stops depending on somebody being in the room with a
BILRESA in hand, and that two candidate fixes can be compared on identical
input rather than on two different turns of a wheel.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.ikea_bilresa.const import CONF_MAX_VOLUME, CONF_MODE, CONF_TARGET
from custom_components.ikea_bilresa.trace import CAPTURE_VERSION, RotationTrace

from .replay import ReplayResult, perceptual, replay, simulate_target

CAPTURES = Path(__file__).parent / "fixtures" / "captures"

NOTCH_UNITS = 3 / 100 * 255  # a 3 % step of the 0-255 brightness range


def _capture(name: str) -> dict:
    return json.loads((CAPTURES / name).read_text(encoding="utf-8"))


def _rows(*entries) -> list[dict]:
    return [{"seq": index + 1, **entry} for index, entry in enumerate(entries)]


def test_a_replay_reproduces_exact_single_shot_arithmetic(monkeypatch) -> None:
    """The baseline: undisturbed steps must land on the one-shot result."""
    capture = {
        "capture_version": CAPTURE_VERSION,
        "bindings": {"14:channel:1": {"step": 3, "transition": 0.0}},
        "rows": _rows(
            {
                "t": 0.0,
                "kind": "raw",
                "binding": "14:channel:1",
                "role": "scroll_down",
                "event_type": "initial_press",
                "endpoint": 2,
            },
            {
                "t": 0.0,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 1,
                "direction": "down",
            },
            {
                "t": 0.5,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 4,
                "direction": "down",
            },
            {
                "t": 1.0,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 5,
                "direction": "down",
            },
        ),
    }

    result = replay(capture, monkeypatch, initial_value=255)

    assert result.notches == 10
    assert result.sent[-1] == round(255 - 10 * NOTCH_UNITS)
    assert not result.forgets


def test_a_lagging_report_mid_gesture_is_reproduced_offline(monkeypatch) -> None:
    """A stale report inside the gesture must not rebase the next step.

    This is the shape of the rc.5 anomaly: the target acknowledges an older
    absolute value while later notches are still arriving.
    """
    capture = {
        "capture_version": CAPTURE_VERSION,
        "bindings": {"14:channel:1": {"step": 3, "transition": 0.0}},
        "rows": _rows(
            {
                "t": 0.0,
                "kind": "raw",
                "binding": "14:channel:1",
                "role": "scroll_down",
                "event_type": "initial_press",
                "endpoint": 2,
            },
            {
                "t": 0.0,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 1,
                "direction": "down",
            },
            {
                "t": 0.2,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 2,
                "direction": "down",
            },
            # the target reports the value from before the last batch
            {
                "t": 0.45,
                "kind": "state",
                "binding": "14:channel:1",
                "state": "on",
                "value": 247,
            },
            {
                "t": 0.6,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 1,
                "direction": "down",
            },
        ),
    }

    result = replay(capture, monkeypatch, initial_value=255)

    assert result.sent[-1] == round(255 - 4 * NOTCH_UNITS)


def test_replay_is_deterministic(monkeypatch) -> None:
    """Same capture, same result — otherwise it cannot settle an argument."""
    capture = {
        "capture_version": CAPTURE_VERSION,
        "bindings": {"14:channel:1": {"step": 3, "transition": 0.0}},
        "rows": _rows(
            {
                "t": 0.0,
                "kind": "raw",
                "binding": "14:channel:1",
                "role": "scroll_down",
                "event_type": "initial_press",
                "endpoint": 2,
            },
            {
                "t": 0.1,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 3,
                "direction": "down",
            },
            {
                "t": 0.4,
                "kind": "state",
                "binding": "14:channel:1",
                "state": "on",
                "value": 232,
            },
            {
                "t": 0.7,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 2,
                "direction": "down",
            },
        ),
    }

    first = replay(capture, monkeypatch, initial_value=255)
    second = replay(capture, monkeypatch, initial_value=255)

    assert first.sent == second.sent
    assert [row["from_source"] for row in first.rotations] == [
        row["from_source"] for row in second.rotations
    ]


def test_a_capture_reports_which_steps_stayed_on_tracking(monkeypatch) -> None:
    """`from_source` is what a capture is read for: it names the cause.

    A report of a value nobody sent used to restart the next step from the
    entity. During an active scroll it is now ignored — the issue #9 fix —
    so the field must show the step continued its own arithmetic instead.
    """
    capture = {
        "capture_version": CAPTURE_VERSION,
        "bindings": {"14:channel:1": {"step": 3, "transition": 0.0}},
        "rows": _rows(
            {
                "t": 0.0,
                "kind": "raw",
                "binding": "14:channel:1",
                "role": "scroll_down",
                "event_type": "initial_press",
                "endpoint": 2,
            },
            {
                "t": 0.0,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 1,
                "direction": "down",
            },
            # a value nobody sent: group chatter or a third-party change,
            # indistinguishable mid-scroll either way
            {
                "t": 0.3,
                "kind": "state",
                "binding": "14:channel:1",
                "state": "on",
                "value": 100,
            },
            {
                "t": 0.5,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 1,
                "direction": "down",
            },
        ),
    }

    result = replay(capture, monkeypatch, initial_value=255)

    assert [row["from_source"] for row in result.rotations] == [
        "state",
        "tracked",
    ]
    assert not result.forgets


def test_recorded_hardware_captures_still_hold(monkeypatch) -> None:
    """Every capture committed under fixtures/captures replays to its target.

    Each file carries an `expect` block, so adding a capture from the wheel
    adds a regression test without writing any code.
    """
    if not CAPTURES.is_dir():
        return
    for path in sorted(CAPTURES.glob("*.json")):
        capture = _capture(path.name)
        expect = capture.get("expect")
        if not expect:
            continue
        result = replay(
            capture, monkeypatch, initial_value=expect.get("initial_value", 255)
        )
        assert result.sent[-1] == expect["final_sent"], path.name
        if "notches" in expect:
            assert result.notches == expect["notches"], path.name
        if "max_forgets" in expect:
            # A capture can end on the right value by saturating, so the number
            # of discarded targets is asserted separately: that is what the
            # defect actually looked like.
            assert len(result.forgets) <= expect["max_forgets"], (
                f"{path.name}: {[row['reported'] for row in result.forgets]}"
            )


def test_the_same_gesture_survives_every_kind_of_target(monkeypatch) -> None:
    """The integration claims to drive more than one Shelly dimmer.

    A target that fades reports values that were never commanded, and a cover
    motor is still travelling long after the gesture ended. Matching reports
    against commanded values cannot recognize either, so the real hardware
    capture is replayed against each profile: none of them may lose steps.
    """
    base = _capture("hardware-2026-07-29-round1-decode-only.json")
    # The recorded decode log carries one InitialPress; the device emits one
    # per notch, which is what keeps the authority window refreshed.
    rows = list(base["rows"])
    rows += [
        {
            **row,
            "kind": "raw",
            "role": "scroll_down",
            "event_type": "initial_press",
            "endpoint": 2,
            "t": max(0.0, round(row["t"] - 0.001, 3)),
        }
        for row in rows
        if row["kind"] == "rotate"
    ]
    base = {**base, "rows": sorted(rows, key=lambda r: r["t"])}

    profiles = {
        "instant": {"profile": "instant", "delay": 0.25},
        "instant-quantized": {"profile": "instant", "delay": 0.25, "quantum": 2.55},
        "fade": {"profile": "fade", "delay": 0.25, "travel": 120.0},
        "slow-fade": {"profile": "fade", "delay": 0.25, "travel": 40.0},
        "cover-speed": {"profile": "slow", "delay": 0.5, "travel": 8.0},
    }

    for name, options in profiles.items():
        capture = simulate_target(base, initial_value=255, **options)
        result = replay(capture, monkeypatch, initial_value=255)
        rebases = [row for row in result.rotations if row["from_source"] == "state"][
            1:
        ]  # the first step legitimately reads the entity
        assert not rebases, f"{name} rebased mid-gesture: {rebases}"
        assert result.sent[-1] == 3, f"{name} ended at {result.sent[-1]}"


def test_a_genuine_outside_change_is_still_honoured(monkeypatch) -> None:
    """The mid-scroll ignore must not become "ignore everything".

    While the scroll owns the target the off-path report is dropped; once
    the scroll has been quiet the same value is a real external change and
    the next rotation resyncs onto it.
    """
    capture = {
        "capture_version": CAPTURE_VERSION,
        "bindings": {"14:channel:1": {"step": 3, "transition": 0.0}},
        "rows": _rows(
            {
                "t": 0.0,
                "kind": "raw",
                "binding": "14:channel:1",
                "role": "scroll_down",
                "event_type": "initial_press",
                "endpoint": 2,
            },
            {
                "t": 0.0,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 2,
                "direction": "down",
            },
            # far below anything on the path from 255 towards 239: ignored
            # while the scroll is live either way
            {
                "t": 0.3,
                "kind": "state",
                "binding": "14:channel:1",
                "state": "on",
                "value": 40,
            },
            {
                "t": 0.5,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 1,
                "direction": "down",
            },
            # the scroll has gone quiet: the next report is authoritative
            {
                "t": 2.5,
                "kind": "state",
                "binding": "14:channel:1",
                "state": "on",
                "value": 40,
            },
            {
                "t": 2.6,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 1,
                "direction": "down",
            },
        ),
    }

    result = replay(capture, monkeypatch, initial_value=255)

    assert [row["reason"] for row in result.forgets] == ["outside_scroll_authority"]
    assert [row["from_source"] for row in result.rotations] == [
        "state",
        "tracked",
        "state",
    ]
    assert result.sent[-1] == round(40 - NOTCH_UNITS)


# -- smoothness scoring ----------------------------------------------------


def test_perceptual_scale_grows_the_same_notch_towards_the_bottom() -> None:
    """The reason a raw-unit metric would lie about how a ramp looks."""
    top = perceptual(255) - perceptual(255 - NOTCH_UNITS)
    bottom = perceptual(30) - perceptual(30 - NOTCH_UNITS)

    assert top < 1.5
    assert bottom > top * 1.5


def test_even_motion_scores_near_zero() -> None:
    result = ReplayResult(initial_value=255)
    # Equal perceptual steps, so the values themselves are not equally spaced.
    result.sent = [
        round(255 * ((perceptual(255) - drop + 16) / 116) ** 3, 4)
        for drop in (10, 20, 30, 40)
    ]

    score = result.smoothness()

    assert score.cv < 0.01
    assert score.ratio < 1.05


def test_an_eager_notch_followed_by_a_batch_scores_as_uneven() -> None:
    """The shape rc.5 produces: one notch, then the rest of the batch.

    Recorded on hardware 2026-08-02 — a run alternating a single notch with a
    7-to-14 notch batch measured a ratio of 27-50x. Anything that claims to
    make scrolling feel even has to move this number.
    """
    result = ReplayResult(initial_value=255)
    result.sent = [247.35, 239.7, 178.5, 170.85, 117.3, 109.65, 102.0, 3.0]

    score = result.smoothness()

    assert score.ratio > 20
    assert score.cv > 1.0


def test_smoothness_of_an_empty_run_does_not_divide_by_zero() -> None:
    assert ReplayResult().smoothness().cv == 0.0


def test_a_multi_light_capture_is_refused_not_replayed_as_one_light(
    monkeypatch,
) -> None:
    capture = {
        "capture_version": CAPTURE_VERSION,
        "bindings": {
            "14:channel:1": {
                "step": 3,
                "transition": 0.0,
                "target": "light.a",
                "targets": ["light.a", "light.b"],
            }
        },
        "rows": _rows(
            {
                "t": 0.0,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 1,
                "direction": "down",
            },
        ),
    }

    with pytest.raises(NotImplementedError, match="multi-light"):
        replay(capture, monkeypatch, initial_value=255)


@pytest.mark.parametrize("mode", ["cover_tilt", "cover_position", "color_temp"])
def test_a_capture_in_an_unsupported_mode_is_refused(monkeypatch, mode) -> None:
    capture = {
        "capture_version": CAPTURE_VERSION,
        "bindings": {"14:channel:1": {"mode": mode, "target": "cover.blind"}},
        "rows": _rows(
            {
                "t": 0.0,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 1,
                "direction": "down",
            },
        ),
    }

    with pytest.raises(NotImplementedError, match=mode):
        replay(capture, monkeypatch, initial_value=255)


def test_a_capture_with_member_rows_but_no_targets_is_refused(monkeypatch) -> None:
    capture = {
        "capture_version": CAPTURE_VERSION,
        "bindings": {"14:channel:1": {"step": 3, "transition": 0.0}},
        "rows": _rows(
            {
                "t": 0.0,
                "kind": "state",
                "binding": "14:channel:1",
                "state": "on",
                "value": 200,
                "member": 1,
            },
            {
                "t": 0.1,
                "kind": "rotate",
                "binding": "14:channel:1",
                "notches": 1,
                "direction": "down",
            },
        ),
    }

    with pytest.raises(NotImplementedError, match="multi-light"):
        replay(capture, monkeypatch, initial_value=255)


@pytest.mark.parametrize("maximum", [None, 40, 100])
def test_replay_restores_captured_maximum_volume(monkeypatch, maximum) -> None:
    """Restore the recorded ceiling; captures without one retain the 100% range."""
    from .test_trace import _traced

    binding, trace = _traced(
        monkeypatch,
        **{
            CONF_MODE: "volume",
            CONF_TARGET: "media_player.test",
            CONF_MAX_VOLUME: 100 if maximum is None else maximum,
        },
    )
    binding.hass.states.get.return_value.attributes = {"volume_level": 0.39}
    binding._rotate_by(25, True)
    capture = trace.capture()

    config = capture["bindings"][binding.trace_key]
    assert config["max_volume"] == (100 if maximum is None else maximum)
    if maximum is None:
        del config["max_volume"]  # Captures recorded before the setting existed.

    result = replay(capture, monkeypatch, initial_value=0.39)

    expected = 1.0 if maximum is None else maximum / 100
    assert result.sent == [expected]
    assert result.final_value == expected


@pytest.mark.parametrize("reported", [None, 0.1])
def test_volume_replay_uses_observed_level_below_ceiling(monkeypatch, reported) -> None:
    """Initial and captured volume reports must supply the rotation baseline."""
    key = "14:channel:1"
    rows = []
    if reported is not None:
        rows.append({"t": 0.0, "kind": "state", "binding": key, "value": reported})
    rows.append(
        {"t": 0.5, "kind": "rotate", "binding": key, "notches": 1, "direction": "up"}
    )
    capture = {
        "capture_version": CAPTURE_VERSION,
        "bindings": {
            key: {"mode": "volume", "target": "media_player.test", "max_volume": 40}
        },
        "rows": _rows(*rows),
    }

    result = replay(
        capture, monkeypatch, initial_value=0.1 if reported is None else 0.2
    )

    assert result.sent == [0.13]
    assert result.final_value == 0.13


def test_volume_replay_never_defaults_to_a_brightness(monkeypatch) -> None:
    key = "14:channel:1"
    row = {"t": 0.5, "kind": "rotate", "binding": key, "notches": 1, "direction": "up"}
    capture = {
        "capture_version": CAPTURE_VERSION,
        "bindings": {key: {"mode": "volume", "target": "media_player.test"}},
        "rows": _rows(row),
    }
    with pytest.raises(ValueError, match="0..1"):
        replay(capture, monkeypatch)
    with pytest.raises(ValueError, match="0..1"):
        replay(capture, monkeypatch, initial_value=255)
    assert replay(capture, monkeypatch, initial_value=0.2).sent
    capture["rows"] = _rows(
        {"t": 0.0, "kind": "state", "binding": key, "value": 0.2}, row
    )
    assert replay(capture, monkeypatch).sent


def test_volume_replay_ignores_a_report_that_comes_after_the_first_rotation(
    monkeypatch,
) -> None:
    """A later report already holds the result of the step, so it is no baseline."""
    key = "14:channel:1"
    rotate = {
        "t": 0.5,
        "kind": "rotate",
        "binding": key,
        "notches": 1,
        "direction": "up",
    }
    late = {"t": 0.9, "kind": "state", "binding": key, "value": 0.13}
    capture = {
        "capture_version": CAPTURE_VERSION,
        "bindings": {key: {"mode": "volume", "target": "media_player.test"}},
        "rows": _rows(rotate, late),
    }
    with pytest.raises(ValueError, match="0..1"):
        replay(capture, monkeypatch)
    with pytest.raises(ValueError, match="0..1"):
        replay(capture, monkeypatch, initial_value=1.5)
    assert replay(capture, monkeypatch, initial_value=0.1).sent == [0.13]


def test_shareable_rotation_capture_replays_the_same_command_values(
    monkeypatch,
) -> None:
    trace = RotationTrace()
    trace.set_enabled(True)
    key = "45:channel:1"
    trace.describe_binding(
        key,
        {"mode": "brightness", "target": "light.private", "step": 3, "transition": 0.4},
    )
    trace.record(
        "raw", binding=key, role="scroll_down", event_type="initial_press", endpoint=2
    )
    trace.record("rotate", binding=key, notches=1, direction="down")
    trace.record("rotate", binding=key, notches=3, direction="down")
    raw = replay(trace.capture(), monkeypatch, initial_value=255)
    exported = replay(trace.shareable_capture(), monkeypatch, initial_value=255)
    assert raw.sent == exported.sent
    assert raw.final_value == exported.final_value
    assert raw.notches == exported.notches == 4


def test_issue70_rc8_capture_replays_large_batch_and_turn_on(monkeypatch) -> None:
    capture = _capture("issue70-rc8-smoothing.json")
    rows = {row["seq"]: row for row in capture["rows"]}
    result = replay(capture, monkeypatch, binding_key="1:channel:1", initial_value=76)

    assert result.notches == 110
    assert result.final_value == 242
    commands = [row for row in result.rows if row["kind"] == "command"]
    for seq, expected_brightness in [(91, 255), (154, 13)]:
        elapsed = rows[seq]["t"]
        command = next(row for row in commands if row["t"] == elapsed)
        assert command["brightness"] == expected_brightness
        assert command["transition"] == 0.4

    assert [
        rows[seq]["value"] for seq in range(154, 165) if rows[seq]["kind"] == "state"
    ] == [13, 0, 3, 13]


def test_tracing_does_not_change_the_replayed_service_calls(monkeypatch) -> None:
    capture = _capture("issue70-rc8-smoothing.json")
    kwargs = {"binding_key": "1:channel:1", "initial_value": 76}
    traced = replay(capture, monkeypatch, **kwargs)
    untraced = replay(capture, monkeypatch, trace_enabled=False, **kwargs)

    assert traced.rows and not untraced.rows
    assert untraced.calls == traced.calls
    assert untraced.final_value == traced.final_value
