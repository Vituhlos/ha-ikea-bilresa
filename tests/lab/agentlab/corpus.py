"""A corpus of minimized findings: each file is a replayable recording plus a note.

``add`` fuzzes nothing; it takes a recording that violates an invariant, minimizes it,
classifies it and stores it under a stable signature. ``replay`` re-runs every stored
finding and says whether it still violates the same expectations (a fixed defect shows
as ``gone``; a changed result as ``changed``). Everything here is a simulation result:
``hardware_claim`` is ``none``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .fuzz import evaluate
from .minimize import minimize
from .oracles import FUZZ_INVARIANTS
from .recording import canonical, sha256_of
from .sweep import sweep

DIR = Path(__file__).parent / "corpus"
SCHEMA = "bilresa-lab-corpus-entry/1"


def _lab_faults(recording: dict[str, Any]) -> list[str]:
    """What the finding needs from the lab's delivery model: fault kinds, and a link
    that goes down (events sent while it is down are lost by the lab, not queued)."""
    kinds = {f["kind"] for f in recording["assumptions"].get("faults", [])}
    if any(op["op"] == "transport" for op in recording["ops"]):
        kinds.add("link_transport")
    return sorted(kinds)


def signature(recording: dict[str, Any], violated: list[str]) -> str:
    """Stable id: what is violated, by which devices, under which faults."""
    models = sorted({d["model"] for d in recording["devices"]})
    faults = _lab_faults(recording)
    kinds = sorted(
        {
            op.get("line") or op["op"]
            for op in recording["ops"]
            if op["op"] != "transport"
        }
    )
    text = canonical([violated, models, faults, kinds])
    return "+".join(violated)[:48] + "-" + sha256_of(text)[:8]


def add(
    recording: dict[str, Any], directory: Path = DIR, budget: int = 400
) -> dict[str, Any]:
    small = minimize(recording, budget=budget)
    result = evaluate(small)
    assert result and result["kind"] == "violated"
    swept = sweep(small, invariants=FUZZ_INVARIANTS)  # what the finding was judged by
    entry = {
        "schema": SCHEMA,
        "hardware_claim": "none",
        "signature": signature(small, result["violated"]),
        "violated": result["violated"],
        "digest": result["digest"],
        "needs_lab_fault": bool(_lab_faults(small)),
        "lab_model_needs": _lab_faults(small),
        "ops": len(small["ops"]),
        "sweep": {
            "tie_order_exercised": swept["tie_order_exercised"],
            "classification": {
                f["name"]: f["classification"] for f in swept["findings"]
            },
        },
        "recording": small,
    }
    if entry["lab_model_needs"] == ["link_transport"]:
        # Only "events sent while the link is down are lost": true by the lab's own
        # construction and not a finding about the integration. Not stored.
        entry["stored"] = False
        return entry
    entry["stored"] = True
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{entry['signature']}.json").write_text(
        json.dumps(entry, indent=1) + "\n", encoding="utf-8"
    )
    return entry


def load(directory: Path = DIR) -> list[dict[str, Any]]:
    return [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(directory.glob("*.json"))
    ]


def mark_known(
    findings: dict[str, dict[str, Any]], directory: Path = DIR
) -> dict[str, dict[str, Any]]:
    """Mark each fuzz finding (keyed by violated set) ``known`` or ``new``.

    shortcut: matched by the violated set, the signature's leading part; the full
    signature needs the minimized recording, which fuzz does not make per seed.
    """
    stored = {"+".join(e["violated"]) for e in load(directory)}
    for name, item in findings.items():
        item["status"] = "known" if name in stored else "new"
    return findings


def replay(directory: Path = DIR) -> list[dict[str, Any]]:
    rows = []
    for entry in load(directory):
        result = evaluate(entry["recording"])
        if result is None:
            state = "gone"
        elif result["kind"] != "violated":
            state = result["kind"]
        elif (
            result["violated"] != entry["violated"]
            or result["digest"] != entry["digest"]
        ):
            state = "changed"
        else:
            state = "same"
        rows.append({"signature": entry["signature"], "state": state})
    return rows
