"""A corpus of minimized findings: each file is a replayable recording plus a note.

``add`` fuzzes nothing; it takes a recording that violates an invariant, minimizes it,
classifies it and stores it under a stable signature. ``replay`` re-runs every stored
finding and says whether it still violates the same expectations (a fixed defect shows
as ``gone``; a changed result as ``changed``). Whether a fuzz finding is known is
decided by the campaign's baseline (``compare``), never by the corpus: a different
defect can violate the same set. Everything here is a simulation result:
``hardware_claim`` is ``none``.

An entry's ``sweep.classification`` is a note made when it was added and is never
replayed. Entries added before ``not_applicable`` existed show ``held_everywhere``
for a check that applied in no cell; re-run ``sweep`` for the current classes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .fuzz import Options, evaluate, generate
from .minimize import minimize
from .oracles import FUZZ_INVARIANTS
from .recording import canonical, sha256_of
from .sweep import sweep

DIR = Path(__file__).parent / "corpus"
SCHEMA = "bilresa-lab-corpus-entry/1"
# Per fuzz campaign (options + seed range): every violating seed, its violated set and
# a digest of the violation details. Written only by `fuzz --update-baseline`.
BASELINES = Path(__file__).parent / "baselines"
BASELINE_SCHEMA = "bilresa-lab-fuzz-baseline/1"
DETAILS = 10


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


def baseline_path(result: dict[str, Any], directory: Path) -> Path:
    """One file per campaign: every option and the exact seed range are in the name's
    hash, so a different campaign never reads another one's baseline."""
    campaign = {k: result[k] for k in ("options", "first_seed", "count")}
    opts = result["options"]
    flags = "".join(f"-{k}" for k in ("faults", "effects") if opts[k])
    name = f"v{opts['version']}{flags}-{result['first_seed']}-{result['count']}"
    return directory / f"{name}-{sha256_of(canonical(campaign))[:8]}.json"


def update_baseline(result: dict[str, Any], directory: Path | None = None) -> Path:
    directory = directory or BASELINES  # read at call time, so a test can redirect it
    path = baseline_path(result, directory)
    directory.mkdir(parents=True, exist_ok=True)
    data = {
        "schema": BASELINE_SCHEMA,
        "hardware_claim": "none",
        **{k: result[k] for k in ("options", "first_seed", "count", "violations")},
    }
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", "utf-8")
    return path


def compare(result: dict[str, Any], directory: Path | None = None) -> dict[str, Any]:
    """Compare every violating seed of a fuzz result with its campaign's baseline.

    A seed is ``new`` when the baseline does not have it, ``changed`` when its
    violated set or the digest of the violation details differs, ``gone`` when the
    baseline has it and the run does not. A finding (violated set) is ``known`` only
    when every one of its seeds is in the baseline unchanged; no baseline knows
    nothing. The diff carries the current details of up to ``DETAILS`` seeds.
    """
    path = baseline_path(result, directory or BASELINES)
    was = json.loads(path.read_text("utf-8"))["violations"] if path.exists() else {}
    now = result["violations"]
    diff: dict[str, Any] = {
        "file": path.name if path.exists() else None,
        "new": {s: dict(v) for s, v in now.items() if s not in was},
        "changed": {
            s: {"was": was[s], "now": dict(v)}
            for s, v in now.items()
            if s in was and was[s] != v
        },
        "gone": {s: v for s, v in was.items() if s not in now},
    }
    options = Options(**result["options"])
    for seed in [*diff["new"], *diff["changed"]][:DETAILS]:  # bounded re-runs
        entry = diff["new"].get(seed) or diff["changed"][seed]["now"]
        entry["details"] = evaluate(generate(int(seed), options))["details"]
    for item in result["findings"].values():
        same = all(was.get(str(s)) == now[str(s)] for s in item["seeds"])
        item["status"] = "known" if same else "new"
    diff["differs"] = bool(diff["new"] or diff["changed"] or diff["gone"])
    result["baseline"] = diff
    return diff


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
