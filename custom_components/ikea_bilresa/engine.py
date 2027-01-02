"""Turn raw BILRESA switch events into clean, per-gesture wheel actions.

The device starts a scroll with ``initial_press``, then reports
``multi_press_ongoing`` counts that are **cumulative within a gesture** and may
jump by several notches at a time behind a firmware batching delay. A final
``multi_press_complete`` carries the total.

Every confirmed notch carried by ``initial_press`` is emitted immediately.
Later cumulative reports subtract those already-dispatched previews and emit
only the remaining delta. This preserves exact totals while avoiding the
firmware's wait before visible response.

State is keyed by ``(node_id, endpoint_id)``, so any number of wheels and
channels are handled independently. The wheel itself counts a turn per direction,
not per endpoint: after a group change it reports the rest of the same turn on the
new group's endpoint, so the open count follows it there.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import logging
import time
from uuid import uuid4

from .const import (
    ACTION_HOLD,
    ACTION_PRESS,
    ACTION_RELEASE,
    ACTION_ROTATE,
    ACTION_SHORT_RELEASE,
    DIRECTION_DOWN,
    DIRECTION_UP,
    EVT_INITIAL_PRESS,
    EVT_LONG_PRESS,
    EVT_LONG_RELEASE,
    EVT_MULTI_PRESS_COMPLETE,
    EVT_MULTI_PRESS_ONGOING,
    EVT_SHORT_RELEASE,
    ROLE_BUTTON,
    ROLE_SCROLL_DOWN,
    ROLE_SCROLL_UP,
    SWITCH_EVENT_NAMES,
)
from .model import BilresaWheel

_LOGGER = logging.getLogger(__name__)

_ONGOING = SWITCH_EVENT_NAMES[EVT_MULTI_PRESS_ONGOING]
_COMPLETE = SWITCH_EVENT_NAMES[EVT_MULTI_PRESS_COMPLETE]
_INITIAL_PRESS = SWITCH_EVENT_NAMES[EVT_INITIAL_PRESS]
_LONG_PRESS = SWITCH_EVENT_NAMES[EVT_LONG_PRESS]
_LONG_RELEASE = SWITCH_EVENT_NAMES[EVT_LONG_RELEASE]

# A remote reports LongPress about 0.72 s after InitialPress (hardware-observed,
# docs/DEVICE_REFERENCE_BUTTON.md); the two may also arrive in one report. A
# LongPress whose press this connection did not see, or that comes this long
# after it, was delivered late (held while the Matter link was down) and must
# not start a ramp or move a cover with nobody at the button. Events re-sent
# whole are dropped earlier, as repeats (coordinator).
_LATE_HOLD_SECONDS = 10.0
_SHORT_RELEASE = SWITCH_EVENT_NAMES[EVT_SHORT_RELEASE]

# An open turn is reported every 0.5 s, but over Thread a report was seen 5.3 s
# late (docs/DEVICE_REFERENCE.md). An open count older than this lost its
# completion and does not belong to a turn on another group.
_OPEN_TURN_SECONDS = 10.0


@dataclass(slots=True)
class WheelAction:
    """A decoded, high-level action ready to drive entities and bindings."""

    node_id: int
    wheel_name: str
    channel: int | None
    endpoint_id: int
    type: str  # ACTION_ROTATE / _PRESS / _HOLD / _RELEASE / _SHORT_RELEASE
    direction: str | None = None  # DIRECTION_UP / DIRECTION_DOWN for rotate
    notches: int = 0  # rotate delta (this event only)
    presses: int = 0  # 1 / 2 / 3 for press
    observed_duration_ms: int | None = None
    action_id: str = field(default_factory=lambda: uuid4().hex)
    source: str = "matter"
    # False for a press whose completion carried no count and is assumed single.
    counted: bool = True


class GestureEngine:
    """Stateful decoder: raw switch events -> WheelAction stream."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        # cumulative press count seen so far in the current gesture, per endpoint
        self._counts: dict[tuple[int, int], int] = {}
        # InitialPress notches already emitted before a cumulative report.
        self._previewed_notches: dict[tuple[int, int], int] = {}
        # The endpoint and time of the last report of each open turn, per node and
        # direction.
        self._open_turns: dict[tuple[int, str], tuple[int, float]] = {}
        self._press_started: dict[tuple[int, int], float] = {}
        # When Switch.CurrentPosition returned to 0 during that press. The report
        # can precede LongRelease, which then still gets the observed duration.
        self._press_released: dict[tuple[int, int], float] = {}
        # The unfinished press each node last started, as (endpoint, start): after
        # a group change the E2490 reports a hold on another endpoint than its
        # press (emulated original firmware), and that hold is still live. Only
        # an event that finishes that endpoint's press, or a hold admitted
        # from that press, ends the evidence.
        self._node_press_started: dict[int, tuple[int, float]] = {}
        # Holds admitted and not yet released, on their own press or another
        # endpoint's; a repeat of such a hold is not a second hold.
        self._cross_holds: set[tuple[int, int]] = set()
        # Holds judged stale; their LongRelease is dropped with them.
        self._stale_holds: set[tuple[int, int]] = set()
        self.stale_holds_dropped = 0
        # Best-effort Switch.CurrentPosition state. Attribute reports may be
        # coalesced by matterjs-server, so this is only a stuck-state safety
        # signal; actions are always derived from ordered node_event messages.
        self._positions: dict[tuple[int, int], int] = {}

    def process(self, wheel: BilresaWheel, decoded: dict) -> WheelAction | None:
        """Feed one decoded raw event; return a clean action or None."""
        role = decoded["role"]
        if role in (ROLE_SCROLL_UP, ROLE_SCROLL_DOWN):
            return self._rotate(wheel, decoded, role)
        if role == ROLE_BUTTON:
            return self._button(wheel, decoded)
        return None

    def _rotate(
        self, wheel: BilresaWheel, decoded: dict, role: str
    ) -> WheelAction | None:
        event_type = decoded["event_type"]
        count = decoded.get("count")
        key = (wheel.node_id, decoded["endpoint_id"])
        if event_type not in (_INITIAL_PRESS, _ONGOING, _COMPLETE):
            # short_release / long_* carry no additional scroll delta
            return None
        self._follow_group_change(key, role, ends=event_type == _COMPLETE)

        if event_type == _INITIAL_PRESS:
            self._previewed_notches[key] = self._previewed_notches.get(key, 0) + 1
            delta = 1
        else:
            switch = wheel.endpoints.get(decoded["endpoint_id"])
            multi_press_max = switch.multi_press_max if switch is not None else None
            valid_count = (
                isinstance(count, int)
                and not isinstance(count, bool)
                and count >= 0
                and (multi_press_max is None or count <= multi_press_max)
            )
            if not valid_count or count == 0:
                # A completion is still an authoritative sequence boundary even
                # when its uint8 count is absent, malformed or the Matter 1.6
                # overflow sentinel zero. Confirmed InitialPress actions cannot
                # be undone, but stale accounting must not leak forward.
                if event_type == _COMPLETE:
                    self._counts.pop(key, None)
                    self._previewed_notches.pop(key, None)
                return None

            assert isinstance(count, int) and not isinstance(count, bool)
            counted = count
            last = self._counts.get(key, 0)
            if counted < last:  # counter wrapped -> a new gesture started
                last = 0
            cumulative_delta = max(counted - last, 0)
            previewed = self._previewed_notches.get(key, 0)
            credited = min(cumulative_delta, previewed)
            delta = cumulative_delta - credited
            previewed -= credited

            if event_type == _COMPLETE:
                self._counts.pop(key, None)
                self._previewed_notches.pop(key, None)
            else:
                self._counts[key] = counted
                if previewed:
                    self._previewed_notches[key] = previewed
                else:
                    self._previewed_notches.pop(key, None)

        if delta <= 0:
            return None

        return WheelAction(
            node_id=wheel.node_id,
            wheel_name=wheel.name,
            channel=decoded["channel"],
            endpoint_id=decoded["endpoint_id"],
            type=ACTION_ROTATE,
            direction=DIRECTION_UP if role == ROLE_SCROLL_UP else DIRECTION_DOWN,
            notches=delta,
        )

    def _follow_group_change(
        self, key: tuple[int, int], role: str, *, ends: bool
    ) -> None:
        """Move an open turn's count to the endpoint that now reports it."""
        node_id, endpoint_id = key
        now = self._clock()
        turn = (node_id, role)
        last_endpoint, last_seen = self._open_turns.get(turn, (endpoint_id, now))
        if last_endpoint != endpoint_id:
            live = 0 <= now - last_seen <= _OPEN_TURN_SECONDS
            for state in (self._counts, self._previewed_notches):
                # The wheel has one open turn per direction, so whatever either
                # endpoint still held besides it is stale.
                state.pop(key, None)
                moved = state.pop((node_id, last_endpoint), None)
                if live and moved is not None:
                    state[key] = moved
        if ends:
            self._open_turns.pop(turn, None)
        else:
            self._open_turns[turn] = (endpoint_id, now)

    def _button(self, wheel: BilresaWheel, decoded: dict) -> WheelAction | None:
        event_type = decoded["event_type"]
        endpoint_id = decoded["endpoint_id"]
        key = (wheel.node_id, endpoint_id)
        if event_type == SWITCH_EVENT_NAMES[EVT_INITIAL_PRESS]:
            self._press_started[key] = self._clock()
            self._press_released.pop(key, None)
            self._node_press_started[wheel.node_id] = (
                endpoint_id,
                self._press_started[key],
            )
            self._cross_holds.discard(key)
            self._stale_holds.discard(key)
            return None

        base = {
            "node_id": wheel.node_id,
            "wheel_name": wheel.name,
            "channel": decoded["channel"],
            "endpoint_id": endpoint_id,
        }
        if event_type in (_SHORT_RELEASE, _COMPLETE, _LONG_RELEASE):
            # A finished press can no longer be the gesture a later hold on
            # another endpoint belongs to; only an unfinished one can. A finish
            # on another endpoint says nothing about the node's open press.
            node_press = self._node_press_started.get(wheel.node_id)
            if node_press is not None and node_press[0] == endpoint_id:
                del self._node_press_started[wheel.node_id]
        if event_type == _SHORT_RELEASE:
            self._press_started.pop(key, None)
            self._cross_holds.discard(key)
            # Opt-in event: existing completed-click bindings keep their semantics.
            return WheelAction(**base, type=ACTION_SHORT_RELEASE)

        # A hold is judged by its age now, never by an earlier position report.
        observed_duration_ms = self._observed_duration_ms(
            key, None if event_type == _LONG_PRESS else self._press_released.get(key)
        )
        if event_type == _COMPLETE:
            self._press_started.pop(key, None)
            self._cross_holds.discard(key)
            count = decoded.get("count")
            if count is None:
                presses = 1
            elif not isinstance(count, int) or isinstance(count, bool) or count <= 0:
                # Matter 1.6 explicitly permits a zero completion count when
                # MultiPressMax was exceeded. Never reinterpret that as a
                # single press.
                return None
            else:
                presses = count
            switch = wheel.endpoints.get(decoded["endpoint_id"])
            if (
                switch is not None
                and switch.multi_press_max is not None
                and presses > switch.multi_press_max
            ):
                return None
            return WheelAction(
                **base, type=ACTION_PRESS, presses=presses, counted=count is not None
            )
        if event_type == _LONG_PRESS:
            if key in self._cross_holds:
                # A repeat of a hold already admitted is not a second hold, and
                # must not be classified stale: that would drop the release of
                # the hold that is running.
                return None
            since: float | None = (
                None if observed_duration_ms is None else observed_duration_ms / 1000
            )
            node_press = self._node_press_started.get(wheel.node_id)
            if (since is None or since > _LATE_HOLD_SECONDS) and node_press is not None:
                # No start of this endpoint, or one left behind when an earlier
                # press ended on another endpoint after a group change: the
                # node's unfinished press is the one this hold belongs to. The
                # hold uses it up, so that press cannot admit a second hold.
                node_endpoint, started = node_press
                node_since = self._clock() - started
                if 0 <= node_since <= _LATE_HOLD_SECONDS:
                    since = node_since
                    observed_duration_ms = None
                    del self._node_press_started[wheel.node_id]
                    self._press_started.pop((wheel.node_id, node_endpoint), None)
                    self._press_started.pop(key, None)
                    self._cross_holds.add(key)
            if since is None or not 0 <= since <= _LATE_HOLD_SECONDS:
                self._stale_holds.add(key)
                self.stale_holds_dropped += 1
                _LOGGER.info(
                    "Ignoring a hold on node %s endpoint %s that was not seen "
                    "starting live (%s s after its press)",
                    wheel.node_id,
                    endpoint_id,
                    None if since is None else round(since, 2),
                )
                return None
            # A same-endpoint hold consumes only its own adoption evidence.
            # Keep the endpoint start for the observed release duration.
            if node_press is not None and node_press[0] == endpoint_id:
                self._node_press_started.pop(wheel.node_id, None)
            self._stale_holds.discard(key)
            self._cross_holds.add(key)
            return WheelAction(
                **base,
                type=ACTION_HOLD,
                observed_duration_ms=observed_duration_ms,
            )
        if event_type == _LONG_RELEASE:
            self._press_started.pop(key, None)
            self._cross_holds.discard(key)
            if key in self._stale_holds:
                self._stale_holds.discard(key)
                return None
            return WheelAction(
                **base,
                type=ACTION_RELEASE,
                observed_duration_ms=observed_duration_ms,
            )
        # initial_press / ongoing -> not actionable on a button
        return None

    def _observed_duration_ms(
        self, key: tuple[int, int], released: float | None = None
    ) -> int | None:
        """Return a bounded host-observed duration for one uninterrupted press."""
        started = self._press_started.get(key)
        if started is None:
            return None
        elapsed = (self._clock() if released is None else released) - started
        if elapsed < 0:
            return None
        return min(round(elapsed * 1000), 3_600_000)

    def observe_position(self, node_id: int, endpoint_id: int, position: int) -> None:
        """Observe Switch.CurrentPosition without synthesizing an action.

        matterjs-server 1.2.x coalesces attribute reports under backpressure.
        Position changes must never be counted as clicks, chords or sequences.
        A scroll endpoint returns to zero for an individual notch while its
        cumulative multi-press sequence may still be active, so this hint must
        not clear scroll counts or an eager first-notch credit.
        """
        key = (node_id, endpoint_id)
        self._positions[key] = position
        if position != 0:
            self._press_released.pop(key, None)
        elif key in self._press_started:
            self._press_released.setdefault(key, self._clock())

    def reset(self) -> None:
        """Drop all gesture state (e.g. on reconnect)."""
        self._counts.clear()
        self._previewed_notches.clear()
        self._open_turns.clear()
        self._positions.clear()
        self._press_started.clear()
        self._press_released.clear()
        self._node_press_started.clear()
        self._cross_holds.clear()
        self._stale_holds.clear()
