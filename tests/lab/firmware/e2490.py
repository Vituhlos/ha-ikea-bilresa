"""IKEA BILRESA E2490 (scroll wheel), Matter firmware 1.9.15: rotary and button model.

Written from the behaviour the original ARM code showed in the phase-5 emulation
(``README.md``). It computes direction impulses, batches and Switch event requests
from electrical levels and integer ticks; it stores no expected output. It imports
nothing from the E2489 profile: the two firmware images are separate programs, so
the button scan below is its own copy of a similar automaton, not a shared one.

Rotary chain:

* The sampling task reads the two encoder lines once per tick. A level is *raw*;
  only a sample equal to the previous raw sample is *stable*. The stable pair
  maps to a phase code (11, 01, 00, 10 -> 1, 2, 3, 4).
* A stable sample that differs from the accepted phase moves it. A step of +1
  counts for direction 1, a step of -1 for direction 0, and a counted step clears
  the count of the other direction. A diagonal step does nothing at all and leaves
  the accepted phase where it was (both are visible in the RAM writes of the F5
  logs). A direction that has counted ``IMPULSE_STEPS`` steps makes one impulse (so
  one full electrical cycle makes two) and starts counting again.
* An impulse is a ``(value, direction)`` pair in a FIFO. A consumer pass takes at
  most one pair.
* Each direction owns a slot ``(current, last_published)``. The first impulse of
  an idle slot opens a batch: both are 1, a 500-tick timer starts, and
  InitialPress and ShortRelease are requested. Further impulses raise ``current``
  up to ``COUNT_MAX`` (a 19th is dropped). When the timer fires, a differing
  ``current`` is published (InitialPress, MultiPressOngoing, ShortRelease) and the
  timer runs again; an equal one is completed (MultiPressComplete) and the slot
  is cleared.
* The endpoint is chosen again at every request, from the selector, so a batch
  can start on one endpoint and end on another: the row whose id equals the
  selector (ids 1..3), else row 0 (group 1), gives ``3 * (group - 1) + role + 1``
  with role 0 and 1 for the two directions and 2 for the centre button. The
  per-row active flag is not read when publishing: requests are dropped only when
  no group is active.

Buttons: the centre button and the group contact use a scan state machine on a
20-tick grid with the shape of the E2489 one (window, hold, click count). A press
still held makes stage packets: 4 at pass 35, 6 at pass 100, 8 at pass 150 and 10
every 35 passes after that; its release makes 5, 7 or 9 by the last boundary
reached (at exactly a boundary without that stage's packet). A press that starts
inside an open window is never a long press: its release is the next click. The
centre publishes with at most 3 presses; 7 and 9 publish LongRelease, 6, 8 and 10
nothing. The group contact changes the group on packet 5, 7, 9 or 11 at any click
count. A group change with at most one active group keeps the selector (whatever
it is) and requests ``indicator_a`` 1, 2, 0; with two or more it moves to the next
row (a selector of 3 or more wraps to 1), tries again while that row is
inactive, and requests ``indicator_a`` for the other rows and ``indicator_b`` for
the selected one. The selector at start is an input (``initial_selector``,
default 1, the emulation used 0..4; other values are refused).

Same tick, same order. When a timer deadline falls on a tick that also has inputs,
the order is a *policy* (``input-first``, what the emulation host did, or
``timer-first``); an explicit order is available through the low-level operations.

Evidence: research phase F5, the held-out set 1 and the confirmatory experiments
(training data now). All of it is emulation of the original firmware.

Not modelled, because the evidence does not cover it (UNKNOWN):

* the length of a tick in seconds, and the relation of a mechanical detent to an
  electrical cycle or an impulse;
* the optical meaning of an indicator request (colour, brightness, duration);
* what a full FIFO does (this model refuses to go past its capacity; three set-1
  cases do so and stay refusals);
* the value byte of a FIFO pair (only the direction decides anything);
* priorities, preemption and the wake-up phase of the real RTOS;
* how the active flags follow subscriptions, and how the firmware itself would set
  the selector (the flags and the initial selector are inputs here);
* a hold beyond 65535 passes (the width of the pass counter).

Flagged in the results (``extrapolated=True`` and a name in ``assumptions``): a
press of the group contact held to the hold pass after a click inside its window
(``group_hold_after_click``: no emulated case, the centre rule is applied); a
group change in the same pass as a centre packet (``centre_and_group_in_one_pass``:
set 1 shows the centre scanned first, but not which group that centre request then
lands on); a hold beyond 65535 passes (``hold_beyond_pass_counter``).

Shown by the data, so not flagged: the decoder starting with no accepted phase (the
logs record the first stable sample), the group-contact window of 2 passes, a
release exactly at a stage boundary, a press seen in the pass that closes the window
joining the clicks, the centre on groups 2 and 3. A FIFO of exactly 256 pairs is a
refusal, not a guess. ``unmodelled`` is kept for callers and stays empty.

Conventions of the emulation host that the model copies: sampling starts at tick 1,
button scans start at tick 0, an input at a tick is applied before that
tick's sample, and the consumer pass follows each sample.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Literal

from .contracts import (
    EVENT_IDS,
    DriverRequest,
    FirmwareEventIntent,
    FirmwareInput,
    FirmwareProfile,
    InconsistentTimeError,
    InvalidInputError,
    ProfileIdentityError,
    UnsupportedInputError,
)

E2490_PROFILE = FirmwareProfile(
    model="E2490",
    vid=0x117C,
    pid=0x8000,
    firmware_version="1.9.15",
    sw_version=17367055,
    image_sha256="2f7171fd83b90858e1149a074c25485fd8ed7d354473c1a92310c6cfdb0c65ba",
)

BATCH_PERIOD = 500
COUNT_MAX = 18
IMPULSE_STEPS = 2
SCAN_PERIOD = 20
WINDOW_PASSES = 25
HOLD_PASSES = 35
STAGE_TIERS = (100, 150)
REPEAT_PASSES = 35
PASS_COUNTER_MAX = 65535  # holds past this are UNKNOWN (counter width/overflow)
CENTER_MAX = 3
TYPE_CAP = 3
GROUP_WINDOW_PASSES = 2
FIFO_CAPACITY = 256  # 512 bytes, two per pair
INDICATOR_ARG = 6
ROLE_CENTER = 2
# Descriptor ids of the two button scans in the emulation's packets.
DESCRIPTOR_CENTER, DESCRIPTOR_GROUP = 2, 0
# Initial selector bytes the emulation was run with; others are refused.
SELECTOR_RANGE = range(5)

# (A, B) as A * 2 + B -> phase code of the original transition table.
PHASE = {3: 1, 1: 2, 0: 3, 2: 4}

PACKET_PRESS, PACKET_LONG, PACKET_LONG_RELEASE, PACKET_COMPLETE = 0, 4, 5, 11
STAGE_PACKETS = (PACKET_LONG, 6, 8)
RELEASE_PACKETS = (PACKET_LONG_RELEASE, 7, 9)
PACKET_REPEAT = 10
# Group-contact packets that change the group, whatever their count.
GROUP_CHANGE_PACKETS = (*RELEASE_PACKETS, PACKET_COMPLETE)

TieOrder = Literal["input-first", "timer-first"]


@dataclass(frozen=True, slots=True)
class E2490Rules:
    """The observed rules as data. TEST SEAM: the mutation tests break one at a
    time; a profile must be run with the defaults."""

    batch_period: int = BATCH_PERIOD
    count_max: int = COUNT_MAX
    impulse_steps: int = IMPULSE_STEPS
    scan_period: int = SCAN_PERIOD
    window_passes: int = WINDOW_PASSES
    hold_passes: int = HOLD_PASSES
    center_max: int = CENTER_MAX
    group_window_passes: int = GROUP_WINDOW_PASSES
    fifo_capacity: int = FIFO_CAPACITY
    # The endpoint of a request is looked up when it is made, not when the batch
    # was opened.
    resolve_endpoint_when_publishing: bool = True
    # A counted step clears the other direction's count; a diagonal step leaves the
    # accepted phase alone (RAM writes of the F5 logs).
    clear_opposite_count: bool = True
    diagonal_keeps_phase: bool = True
    # Timer deadline on a tick that also has inputs.
    tie_order: TieOrder = "input-first"
    # Hold stages after the LongPress (both button scans) and their repeat period.
    stage_tiers: tuple[int, int] = STAGE_TIERS
    repeat_passes: int = REPEAT_PASSES
    # A press that starts inside an open window is a click, never a long press.
    hold_after_click_is_click: bool = True
    # Group-contact packets that change the group (any click count).
    group_change_packets: tuple[int, ...] = GROUP_CHANGE_PACKETS
    group_change_any_count: bool = True
    # A group change skips an inactive row and tries the next one.
    retry_inactive_rows: bool = True
    # With at most one active group a group change keeps the selector.
    keep_selector_single_group: bool = True
    # Requests are dropped only when no group is active (the row flag is not read).
    drop_only_when_none_active: bool = True
    # The group a selector without a matching row publishes on (row 0).
    fallback_selector: int = 1


DEFAULT_RULES = E2490Rules()


class _ButtonScan:
    """The scan automaton of one button line (idle 0, down 1, window 2).

    A packet comes back as ``(type, count, extrapolated)``. ``reasons`` collects the
    names of the carried-over rules the automaton has relied on, and a gesture that
    relied on one stays marked until the line is idle again.
    """

    __slots__ = (
        "count",
        "hold_after_click_reason",
        "passes",
        "reasons",
        "rules",
        "state",
        "tainted",
        "window",
    )

    def __init__(
        self, rules: E2490Rules, window: int, hold_after_click_reason: str | None
    ) -> None:
        self.rules, self.window = rules, window
        # Named when this line's hold-after-click path has no emulated case.
        self.hold_after_click_reason = hold_after_click_reason
        self.state = self.passes = self.count = 0
        self.reasons: set[str] = set()
        self.tainted = False

    def scan(self, pressed: bool) -> list[tuple[int, int, bool]]:
        """One pass; the packets ``(type, count, extrapolated)`` it made."""
        packets = self._step(pressed)
        if self.tainted:
            packets = [(kind, count, True) for kind, count, _ in packets]
            if self.state == 0:
                self.tainted = False
        return packets

    def _click(self) -> list[tuple[int, int, bool]]:
        self.count += 1
        self.state, self.passes = 2, 0
        return [(min(self.count, TYPE_CAP), self.count, False)]

    def _taint(self, reason: str) -> None:
        self.reasons.add(reason)
        self.tainted = True

    def _step(self, pressed: bool) -> list[tuple[int, int, bool]]:
        rules = self.rules
        if self.state == 0:
            if pressed:
                self.state, self.passes, self.count = 1, 0, 0
                return [(PACKET_PRESS, 0, False)]
            return []
        self.passes += 1
        if self.state == 1:
            if self.passes > PASS_COUNTER_MAX:
                self._taint("hold_beyond_pass_counter")
            if self.count > 0:
                if self.hold_after_click_reason and self.passes == rules.hold_passes:
                    self._taint(self.hold_after_click_reason)
                if rules.hold_after_click_is_click:
                    return [] if pressed else self._click()
            if pressed:
                stage = _stage_packet(self.passes, rules)
                return [] if stage is None else [(stage, 0, False)]
            release = _release_packet(self.passes, rules)
            if release is not None:
                self.state = 0
                return [(release, 0, False)]
            return self._click()
        if pressed:  # a press seen in the deciding pass joins the clicks (set 1)
            self.state, self.passes = 1, 0
            return []
        if self.passes > self.window:
            self.state = 0
            return [(PACKET_COMPLETE, self.count, False)]
        return []


def _boundaries(rules: E2490Rules) -> tuple[int, int, int]:
    return (rules.hold_passes, *rules.stage_tiers)


def _stage_packet(passes: int, rules: E2490Rules) -> int | None:
    """The stage packet a line still pressed makes at this pass, if any."""
    boundaries = _boundaries(rules)
    if passes in boundaries:
        return STAGE_PACKETS[boundaries.index(passes)]
    last = boundaries[-1]
    if passes > last and (passes - last) % rules.repeat_passes == 0:
        return PACKET_REPEAT
    return None


def _release_packet(passes: int, rules: E2490Rules) -> int | None:
    """The packet a release at this pass makes, or None for a click. At exactly a
    boundary the release comes without that stage's packet."""
    for boundary, packet in reversed(
        list(zip(_boundaries(rules), RELEASE_PACKETS, strict=True))
    ):
        if passes >= boundary:
            return packet
    return None


def _button_requests(
    packet_type: int, count: int, max_presses: int
) -> list[tuple[str, int | None]]:
    """Switch requests for one centre-button packet."""
    if packet_type == PACKET_PRESS:
        return [("InitialPress", None)]
    if packet_type == 1:
        return [("ShortRelease", None)]
    if packet_type in (2, 3):
        if count > max_presses:
            return []
        return [
            ("InitialPress", None),
            ("MultiPressOngoing", count),
            ("ShortRelease", None),
        ]
    if packet_type == PACKET_LONG:
        return [("LongPress", None)]
    if packet_type in RELEASE_PACKETS:
        return [("LongRelease", None)]
    if packet_type in (6, 8, PACKET_REPEAT):
        return []
    return [("MultiPressComplete", count if count <= max_presses else 0)]


def _is_tick(value: object) -> bool:
    return isinstance(value, int | Fraction) and not isinstance(value, bool)


@dataclass(slots=True)
class E2490Profile:
    """One virtual E2490. Every instance owns all of its state.

    ``apply`` queues electrical inputs and ``advance_to`` runs the sampling grid
    (the normal way). The low-level operations (``sample``, ``read_queue``,
    ``expire``, ``work``, ``scan_buttons``, ``inject_group_packet``, ``set_level``)
    let a scenario fix the order of one tick itself.
    """

    identity: FirmwareProfile = E2490_PROFILE
    active_groups: tuple[bool, bool, bool] = (True, True, True)
    rules: E2490Rules = DEFAULT_RULES
    # The selector byte at start (the emulation host wrote 1 unless told otherwise).
    initial_selector: int = 1
    impulses: list[tuple[int, int]] = field(default_factory=list)
    queue_ticks: list[int] = field(default_factory=list)
    selectors: list[int] = field(default_factory=list)
    intents: list[FirmwareEventIntent] = field(default_factory=list)
    driver_requests: list[DriverRequest] = field(default_factory=list)
    # Internal button packets ``(tick, descriptor id, type, count)``.
    button_packets: list[tuple[int, int, int, int]] = field(default_factory=list)
    unmodelled: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    slots_at_last_drain: list[list[int]] = field(default_factory=list)
    dropped_impulses: int = 0
    _level: dict[str, int] = field(init=False)
    _raw: int | None = field(init=False)
    _accepted: int | None = field(init=False)
    _steps: list[int] = field(init=False)
    _fifo: list[int] = field(init=False)
    _slots: list[list[int]] = field(init=False)
    _due: list[int | None] = field(init=False)
    _opened_on: list[int] = field(init=False)
    _work: list[int] = field(init=False)
    _selector: int = field(init=False)
    _center: _ButtonScan = field(init=False)
    _group: _ButtonScan = field(init=False)
    _edges: list[tuple[int | Fraction, str, int]] = field(init=False)
    _done_through: int = field(init=False)
    _tick: int = field(init=False)
    _op_seq: int = field(init=False)

    def __post_init__(self) -> None:
        if self.identity != E2490_PROFILE:
            raise ProfileIdentityError(
                f"this profile models {E2490_PROFILE}, not {self.identity}"
            )
        if len(self.active_groups) != 3 or not all(
            isinstance(g, bool) for g in self.active_groups
        ):
            raise InvalidInputError("active_groups is three booleans")
        if type(self.initial_selector) is not int:
            raise InvalidInputError(
                f"initial_selector is an integer, not {self.initial_selector!r}"
            )
        if self.initial_selector not in SELECTOR_RANGE:
            raise UnsupportedInputError(
                f"initial selector {self.initial_selector} is outside the emulated "
                f"range {SELECTOR_RANGE.start}..{SELECTOR_RANGE.stop - 1}"
            )
        rules = self.rules
        self._level = {"ab": 3, "center": 1, "group": 1}
        self._raw = self._accepted = None
        self._steps = [0, 0]
        self._fifo = []
        self._slots = [[0, 0], [0, 0]]
        self._due = [None, None]
        self._opened_on = [1, 1]
        self._work = []
        self._selector = self.initial_selector
        self._center = _ButtonScan(rules, rules.window_passes, None)
        # no emulated case holds the group contact after a click inside its window
        self._group = _ButtonScan(
            rules, rules.group_window_passes, "group_hold_after_click"
        )
        self._edges = []
        self._done_through = -1
        self._tick = 0
        self._op_seq = 0

    # -- the normal way: electrical inputs and a clock --------------------------

    def apply(self, item: FirmwareInput) -> None:
        """Queue one electrical input."""
        if item.kind == "electrical_ab":
            if item.source != "ab":
                raise UnsupportedInputError(f"unknown input line {item.source!r}")
            if type(item.level) is not int or not 0 <= item.level <= 3:
                raise InvalidInputError(f"an AB level is 0..3, not {item.level!r}")
        elif item.kind == "gpio_button":
            if item.source not in ("center", "group"):
                raise UnsupportedInputError(f"unknown input line {item.source!r}")
            if type(item.level) is not int or item.level not in (0, 1):
                raise InvalidInputError(f"a button level is 0 or 1, not {item.level!r}")
        else:
            raise UnsupportedInputError(
                f"the E2490 profile has no verified behaviour for {item.kind!r}"
            )
        tick = item.tick
        if not _is_tick(tick) or tick < 0:
            raise InvalidInputError(f"a tick is a non-negative number, not {tick!r}")
        if tick <= self._done_through:
            raise InconsistentTimeError(
                f"tick {tick} is not after the last tick, {self._done_through}"
            )
        if self._edges and tick < self._edges[-1][0]:
            raise InconsistentTimeError(
                f"tick {tick} is before the previous input, {self._edges[-1][0]}"
            )
        assert item.level is not None
        self._edges.append((tick, item.source, item.level))

    def advance_to(self, tick: int) -> list[FirmwareEventIntent]:
        """Process every tick up to and including ``tick``; return the new requests."""
        if type(tick) is not int or tick < 0:
            raise InvalidInputError(f"a tick is a non-negative integer, not {tick!r}")
        if tick < self._done_through:
            raise InconsistentTimeError(
                f"cannot go back to tick {tick} after {self._done_through}"
            )
        before = len(self.intents)
        for now in range(self._done_through + 1, tick + 1):
            self._process_tick(now)
        self._done_through = max(self._done_through, tick)
        return self.intents[before:]

    def _process_tick(self, now: int) -> None:
        self._tick = now
        timer_first = self.rules.tie_order == "timer-first"
        if timer_first:
            self._fire_due(now)
        while self._edges and self._edges[0][0] <= now:
            _, source, level = self._edges.pop(0)
            self._level[source] = level
        if now >= 1:
            self.sample(now)
            self.read_queue(now)
        if now % self.rules.scan_period == 0:
            self.scan_buttons(
                now, self._level["center"] == 0, self._level["group"] == 0
            )
        if not timer_first:
            self._fire_due(now)

    def _fire_due(self, now: int) -> None:
        while True:
            earliest = self.next_timer()
            if earliest is None or earliest[0] > now:
                return
            self.expire(earliest[1], earliest[0])
            self.work(now)

    # -- low-level operations, in the order the caller chooses -------------------

    def _stamp(self, tick: int) -> None:
        if type(tick) is not int or tick < 0:
            raise InvalidInputError(f"a tick is a non-negative integer, not {tick!r}")
        if tick < self._tick:
            raise InconsistentTimeError(f"tick {tick} is before {self._tick}")
        self._tick = tick

    def set_level(self, source: str, level: int) -> None:
        """Set a line now (no clock, no queue)."""
        if source not in self._level:
            raise UnsupportedInputError(f"unknown input line {source!r}")
        self._level[source] = level

    def sample(self, tick: int) -> None:
        """One run of the sampling task."""
        self._stamp(tick)
        raw = self._level["ab"]
        if raw != self._raw:  # not stable yet
            self._raw = raw
            return
        code = PHASE[raw]
        previous = self._accepted
        if previous is None:  # the first stable sample only records the phase
            self._accepted = code
            return
        if code == previous:
            return
        step = (code - previous) % 4
        if step == 2:  # diagonal
            if not self.rules.diagonal_keeps_phase:
                self._accepted = code
            return
        self._accepted = code
        direction = 1 if step == 1 else 0
        if self.rules.clear_opposite_count:
            self._steps[1 - direction] = 0
        self._steps[direction] += 1
        if self._steps[direction] < self.rules.impulse_steps:
            return
        self._steps[direction] = 0
        self.impulses.append((tick, direction))
        if len(self._fifo) >= self.rules.fifo_capacity:
            raise UnsupportedInputError("a full FIFO is UNKNOWN; refusing to go on")
        self._fifo.append(direction)

    def read_queue(self, tick: int) -> None:
        """One consumer pass: at most one impulse is taken from the FIFO."""
        self._stamp(tick)
        rules = self.rules
        if self._fifo:
            direction = self._fifo.pop(0)
            self.queue_ticks.append(tick)
            slot = self._slots[direction]
            if slot[0] == 0:
                slot[:] = [1, 1]
                self._due[direction] = tick + rules.batch_period
                self._opened_on[direction] = self._selector
                self._emit(direction, [("InitialPress", None), ("ShortRelease", None)])
            else:
                if slot[0] >= rules.count_max:
                    self.dropped_impulses += 1
                slot[0] = min(slot[0] + 1, rules.count_max)
        self.slots_at_last_drain = [list(slot) for slot in self._slots]

    def expire(self, direction: int, tick: int) -> None:
        """A batch timer fires: its work is queued."""
        self._stamp(tick)
        if self._due[direction] != tick:
            raise InconsistentTimeError(
                f"timer {direction} is due at {self._due[direction]}, not {tick}"
            )
        self._work.append(direction)

    def work(self, tick: int) -> None:
        """Run the oldest queued timer work."""
        self._stamp(tick)
        if not self._work:
            raise InconsistentTimeError("no timer work is queued")
        direction = self._work.pop(0)
        slot = self._slots[direction]
        if slot[0] != slot[1]:
            slot[1] = slot[0]
            self._due[direction] = tick + self.rules.batch_period
            self._emit(
                direction,
                [
                    ("InitialPress", None),
                    ("MultiPressOngoing", slot[0]),
                    ("ShortRelease", None),
                ],
            )
        else:
            self._due[direction] = None
            self._emit(direction, [("MultiPressComplete", slot[0])])
            slot[:] = [0, 0]

    def scan_buttons(
        self, tick: int, center_pressed: bool, group_pressed: bool
    ) -> None:
        """One pass of the centre-button and group-contact automata."""
        self._stamp(tick)
        centre = self._center.scan(center_pressed)
        group = self._group.scan(group_pressed)
        for scan in (self._center, self._group):
            for reason in sorted(scan.reasons):
                self._note(reason)
            scan.reasons.clear()
        for descriptor, packets in (
            (DESCRIPTOR_CENTER, centre),
            (DESCRIPTOR_GROUP, group),
        ):
            self.button_packets.extend(
                (tick, descriptor, kind, count) for kind, count, _ in packets
            )
        # Set 1 shows the centre scanned before the group contact, but never a group
        # change in the same pass as a centre packet: which group that centre
        # request lands on is an assumption.
        changes = [guess for kind, count, guess in group if self._changes(kind, count)]
        same_pass = bool(centre) and bool(changes)
        if same_pass:
            self._note("centre_and_group_in_one_pass")
        for packet_type, count, guess in centre:
            self._emit(
                ROLE_CENTER,
                _button_requests(packet_type, count, self.rules.center_max),
                extrapolated=guess or same_pass,
            )
        for guess in changes:
            self._change_group(assumed=same_pass or guess)

    def _changes(self, packet_type: int, count: int) -> bool:
        """Does this group-contact packet change the group?"""
        rules = self.rules
        if packet_type == PACKET_COMPLETE and not rules.group_change_any_count:
            return count == 1  # the mutant: a single click only
        return packet_type in rules.group_change_packets

    def _note(self, reason: str) -> None:
        if reason not in self.assumptions:
            self.assumptions.append(reason)

    @property
    def decoder_state(self) -> tuple[int, int, int]:
        """``(accepted phase or 0, count of direction 1, count of direction 0)``."""
        return (self._accepted or 0, self._steps[1], self._steps[0])

    def is_idle(self) -> bool:
        """No batch is open, no timer runs, nothing is queued."""
        return (
            not self._fifo
            and not self._work
            and self._due == [None, None]
            and self._slots == [[0, 0], [0, 0]]
        )

    def buttons_idle(self) -> bool:
        """Neither the centre button nor the group contact is in a gesture."""
        return self._center.state == 0 and self._group.state == 0

    def next_timer(self) -> tuple[int, int] | None:
        """The earliest running batch timer as ``(tick, direction)``, if any."""
        running = sorted((t, d) for d, t in enumerate(self._due) if t is not None)
        return running[0] if running else None

    def inject_group_packet(self, tick: int) -> None:
        """A group-change packet put in by the scenario host (not electrical)."""
        self._stamp(tick)
        self._change_group()

    # -- internals ----------------------------------------------------------------

    def _endpoint(self, role: int) -> int | None:
        rules = self.rules
        selector = self._selector
        if role != ROLE_CENTER and not rules.resolve_endpoint_when_publishing:
            selector = self._opened_on[role]  # the mutant: pinned when the batch opened
        if selector not in (1, 2, 3):  # no row has this id: row 0
            selector = rules.fallback_selector
        if rules.drop_only_when_none_active:
            if not any(self.active_groups):
                return None
        elif not self.active_groups[selector - 1]:  # the mutant: the row flag
            return None
        return 3 * (selector - 1) + role + 1

    def _emit(
        self,
        role: int,
        requests: list[tuple[str, int | None]],
        *,
        extrapolated: bool = False,
    ) -> None:
        endpoint = self._endpoint(role)
        if endpoint is None:  # the group is not active: nothing is requested
            return
        for name, count in requests:
            self.intents.append(
                FirmwareEventIntent(
                    profile=self.identity,
                    fw_tick=self._tick,
                    op_seq=self._next_seq(),
                    endpoint=endpoint,
                    event_id=EVENT_IDS[name],
                    event_name=name,
                    count=count,
                    extrapolated=extrapolated,
                )
            )

    def _next_seq(self) -> int:
        self._op_seq += 1
        return self._op_seq - 1

    def _change_group(self, assumed: bool = False) -> None:
        active = sum(self.active_groups)
        if active <= 1 and self.rules.keep_selector_single_group:
            # the selector stays, whatever it is, and the pattern is fixed
            requests = [("indicator_a", index) for index in (1, 2, 0)]
        else:
            # next row, wrapping past 3 to 1, tried again while the row is inactive
            candidate = self._selector
            for _ in range(3):
                candidate = candidate + 1 if candidate < 3 else 1
                if self.active_groups[candidate - 1]:
                    self._selector = candidate
                    break
                if not self.rules.retry_inactive_rows:  # the mutant
                    self._selector = candidate
                    break
            selected = self._selector - 1
            requests = [("indicator_a", i) for i in range(3) if i != selected]
            requests.append(("indicator_b", selected))
        self.selectors.append(self._selector)
        for kind, index in requests:
            self.driver_requests.append(
                DriverRequest(
                    profile=self.identity,
                    fw_tick=self._tick,
                    op_seq=self._next_seq(),
                    kind=kind,
                    index=index,
                    arg=INDICATOR_ARG,
                    extrapolated=assumed,
                )
            )


def run_e2490(
    inputs: list[FirmwareInput],
    through_tick: int,
    *,
    identity: FirmwareProfile = E2490_PROFILE,
    active_groups: tuple[bool, bool, bool] = (True, True, True),
    rules: E2490Rules = DEFAULT_RULES,
    initial_selector: int = 1,
) -> E2490Profile:
    """Run a whole input list on a fresh instance and return it."""
    profile = E2490Profile(
        identity=identity,
        active_groups=active_groups,
        rules=rules,
        initial_selector=initial_selector,
    )
    for item in inputs:
        profile.apply(item)  # validates the tick before it is compared
        if item.tick > through_tick:
            raise InconsistentTimeError(
                f"input at tick {item.tick} is after the run horizon {through_tick}"
            )
    profile.advance_to(through_tick)
    return profile
