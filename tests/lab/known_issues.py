"""Every expected failure in the lab, in one place.

Each marker is ``xfail(strict=True, raises=AssertionError)``:

* ``strict``: when the behaviour is fixed or the feature appears, the test turns
  into an XPASS and fails, which forces the marker out;
* ``raises=AssertionError``: only a failed *assertion* counts as the expected
  failure. Any other exception (a harness error, a bad input, and also
  ``LabSafetyViolation``, which is not an ``AssertionError``) is an ordinary
  failure and is never hidden.

Three kinds are kept apart, and the reason text always names the reference, what
is wrong or missing, and when the marker goes:

* KNOWN DEFECT: reproduced here, with the observed wrong value pinned by a
  separate characterization test (none is open at the moment: #71 is fixed);
* MISSING FEATURE: not on this branch, and the test is the executable contract;
* SUSPECTED DEFECT: a mismatch with an authoritative source whose effect on real
  hardware is not proven.
"""

from __future__ import annotations

import pytest

from custom_components.ikea_bilresa import const

HAS_MAX_VOLUME = hasattr(const, "CONF_MAX_VOLUME")
# Proposed contract for the follow-up to PR #73: a per-binding behaviour when the
# volume is already above the limit, stored under this constant and key.
HAS_VOLUME_OVER_LIMIT = hasattr(const, "CONF_VOLUME_OVER_LIMIT_BEHAVIOR")


def _expected_failure(reason: str, *, condition: bool = True) -> pytest.MarkDecorator:
    return pytest.mark.xfail(
        condition, raises=AssertionError, strict=True, reason=reason
    )


# A stand-in expected failure for the meta tests (``test_meta_safety.py``), which
# need *some* marker of this kind to prove what pytest does with it. It marks no
# real defect.
SELFTEST_EXPECTED_FAILURE = _expected_failure(
    "SELFTEST | the lab's own meta tests | a stand-in expected failure | never removed"
)

MISSING_FEATURE_MAX_VOLUME = _expected_failure(
    "MISSING FEATURE | PR #73, https://github.com/Vituhlos/ha-ikea-bilresa/pull/73"
    " | no `max_volume` binding setting on this branch (const.CONF_MAX_VOLUME)"
    " | the condition turns false by itself once PR #73 is merged; nothing to edit",
    condition=not HAS_MAX_VOLUME,
)

MISSING_FEATURE_VOLUME_OVER_LIMIT = _expected_failure(
    "MISSING FEATURE (contract proposed, no PR yet) | follow-up to PR #73"
    " | no `volume_over_limit_behavior` binding setting"
    " (const.CONF_VOLUME_OVER_LIMIT_BEHAVIOR = 'volume_over_limit_behavior',"
    " values 'clamp' | 'gradual') | the condition turns false once PR #73 and"
    " that constant exist; nothing to edit",
    condition=not (HAS_MAX_VOLUME and HAS_VOLUME_OVER_LIMIT),
)

SUSPECTED_CURRENT_POSITION = _expected_failure(
    "SUSPECTED DEFECT (spec mismatch; real hardware impact not proven)"
    " | Matter Switch cluster 0x003B: NumberOfPositions is 0x0000 and"
    " CurrentPosition is 0x0001 (project-chip/connectedhomeip data_model/1.3 and"
    " 1.4 Switch.xml; matter.js switch.element.ts) | const.py"
    " ATTR_SWITCH_CURRENT_POSITION is 0, so the coordinator and the core Matter"
    " source follow attribute 0x0000 and ignore 0x0001"
    " | remove when the constant (and matter_core._SWITCH_CURRENT_POSITION_"
    "ATTRIBUTE_ID) follow the specification, or a raw capture shows the device"
    " really reports its position at attribute 0"
)

SUSPECTED_CHANNEL_SWITCH_ACCOUNTING = _expected_failure(
    "SUSPECTED DEFECT (reproduced in the lab; real hardware not tested)"
    " | research F5 case C-open: the firmware counts a batch per direction and"
    " looks the endpoint up again at every request, so a batch can start on EP2 and"
    " end on EP5 | engine.py keys the eager InitialPress credit by (node, endpoint):"
    " 2 impulses give 3 notches and a stale credit stays on EP2, which takes a"
    " notch from the next gesture there | remove when the engine accounts per node"
    " and direction (or the owner decides the current behaviour is intended and"
    " rewrites the contract)"
)

# The four below come from the Agent Lab experiment pack (tests/lab/agentlab). Each
# failed under every tick length tried (the tie order changed no run), and the
# outage and the duplicate are faults of the lab's DELIVERY MODEL: no physical device
# has been seen to do either.
SUSPECTED_STALE_CREDIT_AFTER_OUTAGE = _expected_failure(
    "SUSPECTED DEFECT (model fault; hardware not tested)"
    " | Agent Lab experiment reconnect_lost_events: the reports that end a gesture are"
    " lost in a link outage | engine.py keeps the eager InitialPress credit of the"
    " endpoint across the outage and the reconnect (coordinator.py resets the engine"
    " only for a new node): the next clean gesture of 3 gives 2 notches"
    " | remove when the engine drops its open-gesture state on a disconnect, or the"
    " owner decides a lost report is out of scope"
)

SUSPECTED_DUPLICATE_INITIAL_COUNTED_TWICE = _expected_failure(
    "SUSPECTED DEFECT (model fault; hardware not tested)"
    " | Agent Lab experiment duplicate_initial_press: one InitialPress is delivered"
    " twice with the same event_number | engine.py adds a notch per InitialPress and"
    " never looks at event_number: a one-notch gesture gives 2 notches"
    " | remove when a repeated event_number is ignored, or a raw capture shows the"
    " transport never repeats an event"
)

SUSPECTED_DUPLICATE_COMPLETE_RUNS_TWICE = _expected_failure(
    "SUSPECTED DEFECT (model fault; hardware not tested)"
    " | Agent Lab experiment duplicate_complete_click: the same MultiPressComplete is"
    " delivered twice with the same event_number | the coordinator has no"
    " de-duplication, so a click toggles the light twice"
    " | remove when a repeated event_number is ignored, or a raw capture shows the"
    " transport never repeats an event"
)

SUSPECTED_FAST_SINGLE_SWALLOWED_AFTER_OVERFLOW = _expected_failure(
    "SUSPECTED DEFECT (reproduced in the lab; hardware not tested)"
    " | Agent Lab experiment fast_single_after_overflow: three presses (past"
    " MultiPressMax, Complete(0)) and a deliberate single press about one second later,"
    " fast button response | binding.py clears _fast_press_started only on a press"
    " action, which Complete(0) never produces; the following single is dropped as"
    " already_dispatched until the 2 s timeout | remove when Complete(0) also ends the"
    " fast gesture, or the owner decides the 2 s window is intended"
)
