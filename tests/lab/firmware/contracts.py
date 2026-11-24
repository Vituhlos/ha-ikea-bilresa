"""Data contracts shared by every firmware profile (fields and errors only).

Time is an integer count of firmware ticks. One tick is *not* one millisecond:
the length of a tick in seconds is UNKNOWN and must never be defaulted here.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

# Matter Switch cluster event ids, written out from the specification so that a
# wrong constant in the production code can disagree with the lab.
EVENT_IDS = {
    "InitialPress": 1,
    "LongPress": 2,
    "ShortRelease": 3,
    "LongRelease": 4,
    "MultiPressOngoing": 5,
    "MultiPressComplete": 6,
}

InputKind = Literal[
    "gpio_button",  # an electrical level on a button line
    "electrical_ab",  # rotary encoder phases (E2490, not implemented yet)
    "detected_rotary_impulse",  # an internal rotary impulse (E2490)
    "approx_mechanical_notch",  # a UI convenience with no verified electrical mapping
]

# Provenance of everything a profile emits. Never ``recorded_raw``: no event
# below was seen from a physical device.
EVIDENCE_KIND = "firmware_emulated"


class FirmwareProfileError(Exception):
    """Base class of every refusal a firmware profile raises."""


class ProfileIdentityError(FirmwareProfileError):
    """The profile was asked to run as a firmware identity it does not model."""


class UnsupportedInputError(FirmwareProfileError):
    """An input kind or source the profile has no verified behaviour for."""


class InvalidInputError(FirmwareProfileError):
    """A malformed input (bad tick, level or source)."""


class InconsistentTimeError(FirmwareProfileError):
    """Inputs or the clock moved backwards, or an input arrived too late."""


@dataclass(frozen=True, slots=True)
class FirmwareProfile:
    """Identity of one firmware build a profile claims to reproduce."""

    model: str
    vid: int
    pid: int
    firmware_version: str
    sw_version: int
    image_sha256: str


@dataclass(frozen=True, slots=True)
class FirmwareInput:
    """One electrical input at a firmware tick.

    ``level`` is the electrical level of a button line: ``0`` is pressed and
    ``1`` is released, as the original GPIO read shows. ``source`` names the line
    (``"ep1"`` / ``"ep2"`` for the E2489, ``"center"`` / ``"group"`` for the E2490).
    The two encoder lines of the E2490 are one input, ``source="ab"``, whose level
    is the pair ``(A, B)`` as the integer ``A * 2 + B`` (``3`` is both high). Only
    an electrical edge may fall between two integer ticks, hence ``Fraction``.
    """

    kind: InputKind
    tick: int | Fraction
    source: str
    level: int | None = None


@dataclass(frozen=True, slots=True)
class InternalPacket:
    """What the scan automaton hands to the Matter publisher, before publishing."""

    fw_tick: int
    descriptor_id: int
    packet_type: int
    count: int
    # True when the packet comes from a path no emulated case exercised.
    extrapolated: bool = False


@dataclass(frozen=True, slots=True)
class FirmwareEventIntent:
    """A Switch event request at the firmware/scheduler boundary.

    This is not a received Matter report: serialisation, transport, ``eventNumber``
    and receive time are outside the evidence and are deliberately absent. The
    attribute payloads (``newPosition`` and friends) are not part of the evidence
    either; only the count of Ongoing/Complete is.
    """

    profile: FirmwareProfile
    fw_tick: int
    op_seq: int  # order of the request in the run, the tie-break at equal ticks
    endpoint: int
    event_id: int
    event_name: str
    count: int | None = None
    evidence_kind: str = EVIDENCE_KIND
    # True when the request comes from a path no emulated case exercised.
    extrapolated: bool = False


@dataclass(frozen=True, slots=True)
class DriverRequest:
    """A request the firmware makes to an indicator driver.

    Only the request is evidenced: its optical meaning, colour, brightness and
    duration are UNKNOWN, so ``kind`` is a neutral name and ``arg`` an opaque value.
    """

    profile: FirmwareProfile
    fw_tick: int
    op_seq: int
    kind: str
    index: int
    arg: int
    evidence_kind: str = EVIDENCE_KIND
    extrapolated: bool = False
