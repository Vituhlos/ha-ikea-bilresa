"""IKEA BILRESA E2489 (dual button), Matter firmware 1.9.15: scan state machine.

Written from the behaviour the original ARM code showed in the phase-4 emulation
(``README.md``). It computes internal packets and Switch event requests from
electrical levels and integer ticks; it stores no expected output.

Model, per button line (one scan descriptor each):

* The scan runs on a grid of ``SCAN_PERIOD`` ticks (0, 20, 40, ...). An input at
  tick ``t`` is applied before the scan of tick ``t``. A pulse that starts and
  ends between two scans is never seen.
* Idle (0): a pressed line starts the press (state 1, pass counter 0): packet 0.
* Down (1): every later scan counts a pass. A line still pressed makes a stage
  packet at fixed passes: 4 (LongPress) at ``HOLD_PASSES``, 6 at the first tier
  (100), 8 at the second tier (150) and 10 every ``REPEAT_PASSES`` (35) after it.
  A released line with the counter at or past ``HOLD_PASSES`` ends the hold with
  packet 5, at or past the first tier with 7, at or past the second with 9; at
  exactly a boundary this happens without the stage packet before it. Released
  earlier: the click count grows, the window opens (state 2, counter 0) and
  packet 1/2/3 is made.
* A press that starts inside an open window (a click count above zero) is never
  a long press: it makes no stage packet however long it is held, and its
  release counts as the next click.
* Window (2): every scan counts a pass. A pressed line wins, even in the pass that
  would close the window, and joins the clicks. A released line with the counter
  past ``WINDOW_PASSES`` closes the window: packet 11 with the click count.
* Packet types 2 and 3 carry the click count; the count keeps growing past 3
  while the type stays 3.

Publishing turns a packet into Switch requests. The E2489 reports at most
``MULTI_PRESS_MAX`` presses: packets 2/3 above it publish nothing and packet 11
above it publishes ``MultiPressComplete`` with count 0. Packets 7 and 9 publish
LongRelease like 5; packets 6, 8 and 10 publish nothing.

Both lines share one clock and are scanned in the order EP2, EP1 (the order of
the descriptor list in the emulation).

Evidence: research phase F4, the held-out set 1 and the confirmatory experiments
(holds up to 300 passes, click counts up to 12, a hold after one or two clicks).
All of it is emulation of the original firmware, not hardware.

Not modelled, because the evidence does not cover it (UNKNOWN): the length of a
tick in seconds, the first scan phase after the timer was stopped and restarted,
electrical filtering and the IRQ, the bodies of the other packet subscribers,
descriptor id 1 (an internal input with other limits, never pressed in the
emulation), and a hold beyond ``PASS_COUNTER_MAX`` passes (the width and overflow
of the pass counter): packets past it carry ``extrapolated=True``.

Conventions of the emulation host that the model copies (they are not facts about
the firmware): the first scan is at tick 0, an input at a scan tick is applied
before that scan, and scans stay on the common grid while the timer is stopped.
The gate (``operating_gate``) is the report's operating-condition byte, static for
a run; the second condition byte of the report is assumed to be 0.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .contracts import (
    EVENT_IDS,
    FirmwareEventIntent,
    FirmwareInput,
    FirmwareProfile,
    InconsistentTimeError,
    InternalPacket,
    InvalidInputError,
    ProfileIdentityError,
    UnsupportedInputError,
)

SCAN_PERIOD = 20
WINDOW_PASSES = 25
HOLD_PASSES = 35
STAGE_TIERS = (100, 150)
REPEAT_PASSES = 35
PASS_COUNTER_MAX = 65535  # holds past this are UNKNOWN (counter width/overflow)
TYPE_CAP = 3
MULTI_PRESS_MAX = 2

PACKET_PRESS = 0
PACKET_SHORT = 1
PACKET_LONG = 4
PACKET_LONG_RELEASE = 5
PACKET_COMPLETE = 11
# stage packet -> the release packet once that stage was reached
STAGE_PACKETS = (PACKET_LONG, 6, 8)
RELEASE_PACKETS = (PACKET_LONG_RELEASE, 7, 9)
PACKET_REPEAT = 10

# Endpoint -> descriptor id of the scan automaton (id 1 is an internal input that
# stays released in the emulation and is not modelled).
DESCRIPTOR_ID = {1: 0, 2: 2}
# Scan order inside one tick.
SCAN_ORDER = (2, 1)
SOURCES = {"ep1": 1, "ep2": 2}


@dataclass(frozen=True, slots=True)
class ScanRules:
    """The observed rules of the scan automaton, as data.

    TEST SEAM. The defaults are the rules the emulation showed. They are a parameter
    only so that the mutation tests can break one rule at a time and prove that the
    oracle notices; a profile must be run with the defaults.
    """

    scan_period: int = SCAN_PERIOD
    window_passes: int = WINDOW_PASSES
    hold_passes: int = HOLD_PASSES
    type_cap: int = TYPE_CAP
    max_presses: int = MULTI_PRESS_MAX
    scan_order: tuple[int, ...] = SCAN_ORDER
    # A press seen in the pass that would close the window joins the clicks.
    press_wins_closing_pass: bool = True
    # Released exactly at the hold boundary: LongRelease without a LongPress.
    long_release_at_boundary: bool = True
    # A press from idle starts the click count again at zero.
    reset_count_on_new_press: bool = True
    # Further hold stages after the LongPress, and their repeat period.
    stage_tiers: tuple[int, int] = STAGE_TIERS
    repeat_passes: int = REPEAT_PASSES
    # A press that starts inside an open window is a click, never a long press.
    hold_after_click_is_click: bool = True


DEFAULT_RULES = ScanRules()

E2489_PROFILE = FirmwareProfile(
    model="E2489",
    vid=0x117C,
    pid=0x8001,
    firmware_version="1.9.15",
    sw_version=17367055,
    image_sha256="e3fba53993e0c19dd5860e1f0a34c5473094b72478e5ebe06803593c2339d421",
)


class _ButtonScan:
    """The scan automaton of one button line."""

    __slots__ = ("count", "passes", "rules", "state")

    def __init__(self, rules: ScanRules) -> None:
        self.rules = rules
        self.state = 0
        self.passes = 0
        self.count = 0

    def _click(self, guess: bool) -> list[tuple[int, int, bool]]:
        self.count += 1
        self.state, self.passes = 2, 0
        return [(min(self.count, self.rules.type_cap), self.count, guess)]

    def scan(self, pressed: bool) -> list[tuple[int, int, bool]]:
        """One periodic pass; return the packets ``(type, count, extrapolated)``."""
        if self.state == 0:
            if pressed:
                self.state, self.passes = 1, 0
                if self.rules.reset_count_on_new_press:
                    self.count = 0
                return [(PACKET_PRESS, 0, False)]
            return []
        self.passes += 1
        rules = self.rules
        if self.state == 1:
            beyond = self.passes > PASS_COUNTER_MAX
            if self.count > 0 and rules.hold_after_click_is_click:
                if pressed:
                    return []
                return self._click(beyond)
            guess = self.count > 0 or beyond
            if pressed:
                stage = _stage_packet(self.passes, rules)
                return [] if stage is None else [(stage, 0, guess)]
            release = _release_packet(self.passes, rules)
            if release is not None:
                self.state = 0
                return [(release, 0, guess)]
            return self._click(beyond)
        closing = self.passes > rules.window_passes  # state 2
        if pressed and not (closing and not rules.press_wins_closing_pass):
            self.state, self.passes = 1, 0
            return []
        if closing:
            self.state = 0
            return [(PACKET_COMPLETE, self.count, False)]
        return []


def _boundaries(rules: ScanRules) -> tuple[int, int, int]:
    return (rules.hold_passes, *rules.stage_tiers)


def _stage_packet(passes: int, rules: ScanRules) -> int | None:
    """The stage packet a line still pressed makes at this pass, if any."""
    boundaries = _boundaries(rules)
    if passes in boundaries:
        return STAGE_PACKETS[boundaries.index(passes)]
    last = boundaries[-1]
    if passes > last and (passes - last) % rules.repeat_passes == 0:
        return PACKET_REPEAT
    return None


def _release_packet(passes: int, rules: ScanRules) -> int | None:
    """The packet a release at this pass makes, or None for a click."""
    # At exactly a boundary the release comes without that stage's packet.
    shift = 0 if rules.long_release_at_boundary else 1
    for boundary, packet in reversed(
        list(zip(_boundaries(rules), RELEASE_PACKETS, strict=True))
    ):
        if passes >= boundary + shift:
            return packet
    return None


def _publish(
    packet_type: int, count: int, max_presses: int
) -> list[tuple[str, int | None]]:
    """Switch requests for one internal packet, as ``(event name, count)``."""
    if packet_type == PACKET_PRESS:
        return [("InitialPress", None)]
    if packet_type == PACKET_SHORT:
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
    if packet_type == PACKET_COMPLETE:
        return [("MultiPressComplete", count if count <= max_presses else 0)]
    raise ValueError(f"unknown internal packet type {packet_type}")  # pragma: no cover


@dataclass(slots=True)
class E2489Profile:
    """One virtual E2489. Every instance owns all of its state.

    Feed electrical levels with ``apply`` and move time with ``advance_to``; both
    reject anything that would make the run inconsistent instead of repairing it.
    """

    identity: FirmwareProfile = E2489_PROFILE
    operating_gate: bool = True
    rules: ScanRules = DEFAULT_RULES
    internal_packets: list[InternalPacket] = field(default_factory=list)
    intents: list[FirmwareEventIntent] = field(default_factory=list)
    _levels: dict[int, int] = field(init=False)
    _scans: dict[int, _ButtonScan] = field(init=False)
    _queue: list[tuple[int, int, int]] = field(init=False)
    _scanned_through: int = field(init=False)
    _now: int = field(init=False)
    _op_seq: int = field(init=False)

    def __post_init__(self) -> None:
        if self.identity != E2489_PROFILE:
            raise ProfileIdentityError(
                f"this profile models {E2489_PROFILE}, not {self.identity}"
            )
        self._levels = {1: 1, 2: 1}  # released
        self._scans = {1: _ButtonScan(self.rules), 2: _ButtonScan(self.rules)}
        self._queue = []  # (tick, endpoint, level), in input order
        self._scanned_through = -1
        self._now = 0
        self._op_seq = 0

    def apply(self, item: FirmwareInput) -> None:
        """Queue one electrical input."""
        if item.kind != "gpio_button":
            raise UnsupportedInputError(
                f"the E2489 profile has no verified behaviour for {item.kind!r}"
            )
        endpoint = SOURCES.get(item.source)
        if endpoint is None:
            raise UnsupportedInputError(f"unknown input line {item.source!r}")
        if type(item.level) is not int or item.level not in (0, 1):
            raise InvalidInputError(f"a button level is 0 or 1, not {item.level!r}")
        tick = item.tick
        if not isinstance(tick, int) or isinstance(tick, bool) or tick < 0:
            raise InvalidInputError(f"a tick is a non-negative integer, not {tick!r}")
        if tick <= self._scanned_through:
            raise InconsistentTimeError(
                f"tick {tick} is not after the last scan, {self._scanned_through}"
            )
        if tick < self._now:
            raise InconsistentTimeError(
                f"tick {tick} is in the past, the clock is at {self._now}"
            )
        if self._queue and tick < self._queue[-1][0]:
            raise InconsistentTimeError(
                f"tick {tick} is before the previous input, {self._queue[-1][0]}"
            )
        self._queue.append((tick, endpoint, item.level))

    def advance_to(self, tick: int) -> list[FirmwareEventIntent]:
        """Run every scan up to and including ``tick``; return the new requests."""
        if not isinstance(tick, int) or isinstance(tick, bool) or tick < 0:
            raise InvalidInputError(f"a tick is a non-negative integer, not {tick!r}")
        if tick < self._now:
            raise InconsistentTimeError(
                f"cannot go back to tick {tick} after {self._now}"
            )
        made: list[FirmwareEventIntent] = []
        period = self.rules.scan_period
        first = (self._scanned_through // period + 1) * period
        for scan_tick in range(first, tick + 1, period):
            while self._queue and self._queue[0][0] <= scan_tick:
                _, endpoint, level = self._queue.pop(0)
                self._levels[endpoint] = level
            for endpoint in self.rules.scan_order:
                pressed = self._levels[endpoint] == 0
                for packet_type, count, guess in self._scans[endpoint].scan(pressed):
                    self.internal_packets.append(
                        InternalPacket(
                            scan_tick,
                            DESCRIPTOR_ID[endpoint],
                            packet_type,
                            count,
                            guess,
                        )
                    )
                    if not self.operating_gate:
                        continue
                    for name, event_count in _publish(
                        packet_type, count, self.rules.max_presses
                    ):
                        made.append(
                            FirmwareEventIntent(
                                profile=self.identity,
                                fw_tick=scan_tick,
                                op_seq=self._op_seq,
                                endpoint=endpoint,
                                event_id=EVENT_IDS[name],
                                event_name=name,
                                count=event_count,
                                extrapolated=guess,
                            )
                        )
                        self._op_seq += 1
        # Remember the horizon so a later input cannot be placed before a scan that
        # already ran.
        self._now = tick
        self._scanned_through = max(self._scanned_through, tick // period * period)
        self.intents.extend(made)
        return made


def run_e2489(
    inputs: list[FirmwareInput],
    through_tick: int,
    *,
    identity: FirmwareProfile = E2489_PROFILE,
    operating_gate: bool = True,
    rules: ScanRules = DEFAULT_RULES,
) -> E2489Profile:
    """Run a whole input list on a fresh instance and return it."""
    profile = E2489Profile(
        identity=identity, operating_gate=operating_gate, rules=rules
    )
    for item in inputs:
        profile.apply(item)  # validates the tick before it is compared
        if item.tick > through_tick:
            raise InconsistentTimeError(
                f"input at tick {item.tick} is after the run horizon {through_tick}"
            )
    profile.advance_to(through_tick)
    return profile
