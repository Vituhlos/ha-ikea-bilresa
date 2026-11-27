"""Does a finding survive the assumptions the lab had to make?

The delivery model needs a tick length and the firmware model has a policy for
events that share a tick. Neither is measured. A run is therefore repeated under
every combination of a few plausible values, and each expectation is classified:

* ``held_everywhere``: it held under every combination tried;
* ``violated_in_grid``: it was violated under every assumption combination of the
  grid tried (named ``violated_robust`` before AL-03; it never meant robustness);
* ``model_dependent``: it held under some and not under others.

Both "everywhere" and "in grid" mean the combinations tried here and nothing more.
Neither is a confirmation of how a physical device behaves: the firmware profile and
the delivery are models, the recording's own latency and faults are the same in
every run, and only the values listed in ``grid`` were varied.
"""

from __future__ import annotations

from typing import Any

from tests.lab.agentlab.recording import (
    TICK_SWEEP,
    TIE_ORDERS,
    Assumptions,
    canonical,
    sha256_of,
)
from tests.lab.agentlab.session import Check, run

SCHEMA = "bilresa-lab-sweep/1"
CAVEAT = (
    "held_everywhere / violated_in_grid mean: it held, or failed, under every "
    "assumption combination of the grid tried here, and nothing more; this is not "
    "robustness (the class was called violated_robust before AL-03). The firmware "
    "profile and the delivery are models and the tick length is assumed, so such a "
    "finding is NOT a confirmation of a physical device. The tie order only "
    "matters where two events fall on one tick; a run without such a coincidence "
    "is identical under both."
)


def classify(outcomes: list[bool]) -> str:
    """``held`` per combination -> the class of the expectation."""
    if all(outcomes):
        return "held_everywhere"
    if not any(outcomes):
        return "violated_in_grid"
    return "model_dependent"


def sweep(
    recording: dict[str, Any],
    *,
    ticks: tuple[str, ...] = TICK_SWEEP,
    ties: tuple[str, ...] = TIE_ORDERS,
    invariants: tuple[str, ...] | None = None,
    checks: dict[str, Check] | None = None,
) -> dict[str, Any]:
    """Run the recording under every (tick, tie order) and classify each expectation."""
    base = dict(recording["assumptions"])
    runs: list[dict[str, Any]] = []
    outcomes: dict[str, list[dict[str, Any]]] = {}
    for tick in ticks:
        for tie in ties:
            assumptions = Assumptions.from_dict(
                {
                    **base,
                    "seconds_per_tick": tick,
                    "tick_basis": "assumed",
                    "tie_order": tie,
                }
            )
            kwargs: dict[str, Any] = {"assumptions": assumptions, "checks": checks}
            if invariants is not None:
                kwargs["invariants"] = invariants
            report = run(recording, **kwargs)
            runs.append(
                {
                    "seconds_per_tick": tick,
                    "tie_order": tie,
                    "verdict": report.verdict,
                    "digest": report.digest,
                }
            )
            for item in report.expectations:
                outcomes.setdefault(item["name"], []).append(
                    {
                        "seconds_per_tick": tick,
                        "tie_order": tie,
                        "held": item["held"],
                        "applicable": item.get("applicable", True),
                        "detail": item["detail"],
                        "white_box": item["white_box"],
                    }
                )
    findings = []
    for name, items in outcomes.items():
        details = {canonical(i["detail"]) for i in items}
        findings.append(
            {
                "name": name,
                "classification": classify([i["held"] for i in items]),
                "violated_under": [
                    {k: i[k] for k in ("seconds_per_tick", "tie_order")}
                    for i in items
                    if not i["held"]
                ],
                # an effect oracle that did not apply held vacuously: say how often
                "not_applicable_runs": sum(1 for i in items if not i["applicable"]),
                "detail_varies": len(details) > 1,
                "detail": items[0]["detail"] if len(details) == 1 else None,
                "white_box": items[0]["white_box"],
                "physical_confirmation": "none",
            }
        )
    return {
        "schema": SCHEMA,
        "hardware_claim": "none",
        "recording_sha256": sha256_of(
            {k: v for k, v in recording.items() if k != "code"}
        ),
        "grid": {"seconds_per_tick": list(ticks), "tie_order": list(ties)},
        "caveat": CAVEAT,
        # False when no tick length gave a different run under the other tie order:
        # then the tie order tested nothing here and only the tick length varied.
        "tie_order_exercised": any(
            len({r["digest"] for r in runs if r["seconds_per_tick"] == t}) > 1
            for t in ticks
        ),
        "runs": runs,
        "findings": findings,
        "verdict": "unsettled"
        if any(r["verdict"] == "unsettled" for r in runs)
        else (
            "held"
            if all(f["classification"] == "held_everywhere" for f in findings)
            else "violated"
        ),
    }
