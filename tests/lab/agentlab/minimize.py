"""Shrink a failing recording to a small one that still shows the same violation.

Strategy (deterministic, no randomness): drop units of operations with ddmin, drop
faults and whole devices, shorten rotations, then pull later units earlier in time
(bisection on the shift). A candidate counts only if it is valid, settles, and still
violates every expectation in ``target``.
"""

from __future__ import annotations

import copy
from typing import Any

from .fuzz import evaluate
from .recording import InvalidRecording, validate


def units(ops: list[dict[str, Any]]) -> list[list[int]]:
    """Indexes of ops grouped by macro ``group`` (a lone op is its own unit)."""
    order: list[list[int]] = []
    seen: dict[str, int] = {}
    for i, op in enumerate(ops):
        group = op.get("group")
        if group is None:
            order.append([i])
        elif group in seen:
            order[seen[group]].append(i)
        else:
            seen[group] = len(order)
            order.append([i])
    return order


class Shrinker:
    def __init__(
        self, recording: dict[str, Any], target: list[str], budget: int = 400
    ) -> None:
        self.target = set(target)
        self.budget = budget
        self.runs = 0
        self.best = copy.deepcopy(recording)

    def fails(self, candidate: dict[str, Any]) -> bool:
        if self.runs >= self.budget:
            return False
        self.runs += 1
        candidate.pop("end_tick", None)  # run until it settles, whatever was removed
        try:
            validate(candidate)
        except InvalidRecording:
            return False
        result = evaluate(candidate)
        return bool(
            result
            and result["kind"] == "violated"
            and self.target <= set(result["violated"])
        )

    def _try(self, candidate: dict[str, Any]) -> bool:
        if self.fails(candidate):
            self.best = candidate
            return True
        return False

    def _with_ops(self, keep: set[int]) -> dict[str, Any]:
        rec = copy.deepcopy(self.best)
        rec["ops"] = [op for i, op in enumerate(self.best["ops"]) if i in keep]
        return rec

    def drop_units(self) -> None:
        """ddmin over the units of operations."""
        n = 2
        while True:
            groups = units(self.best["ops"])
            if len(groups) < 2:
                return
            size = max(1, len(groups) // n)
            chunks = [groups[i : i + size] for i in range(0, len(groups), size)]
            reduced = False
            for chunk in chunks:
                drop = {i for unit in chunk for i in unit}
                keep = set(range(len(self.best["ops"]))) - drop
                if keep and self._try(self._with_ops(keep)):
                    reduced = True
                    n = max(n - 1, 2)
                    break
            if reduced:
                continue
            if size == 1:
                return
            n = min(len(groups), n * 2)

    def drop_setup(self) -> None:
        rec = copy.deepcopy(self.best)
        if rec["assumptions"].get("faults"):
            rec["assumptions"]["faults"] = []
            rec["ops"] = [op for op in rec["ops"] if op["op"] != "transport"]
            if self._try(rec):
                pass
        for i in reversed(range(len(self.best["assumptions"].get("faults", [])))):
            rec = copy.deepcopy(self.best)
            del rec["assumptions"]["faults"][i]
            self._try(rec)
        for op in [o for o in self.best["ops"] if o["op"] == "transport"]:
            rec = copy.deepcopy(self.best)
            rec["ops"] = [o for o in rec["ops"] if o is not op and o != op]
            self._try(rec)
        for device in [d["name"] for d in self.best["devices"]]:
            rec = copy.deepcopy(self.best)
            rec["ops"] = [o for o in rec["ops"] if o.get("device") != device]
            if rec["ops"] != self.best["ops"]:
                self._try(rec)

    def drop_unused_setup(self) -> None:
        """Bindings, then devices without operations, then unreferenced targets."""
        for i in reversed(range(len(self.best["bindings"]))):
            rec = copy.deepcopy(self.best)
            del rec["bindings"][i]
            self._try(rec)
        used = {op.get("device") for op in self.best["ops"]}
        for device in [d for d in self.best["devices"] if d["name"] not in used]:
            rec = copy.deepcopy(self.best)
            rec["devices"] = [d for d in rec["devices"] if d["name"] != device["name"]]
            rec["bindings"] = [
                b
                for b in rec["bindings"]
                if str(b.get("node_id")) != str(device["node_id"])
            ]
            self._try(rec)
        wanted = {
            entity
            for b in self.best["bindings"]
            for value in b.values()
            if isinstance(value, str | list)  # v2 bindings also hold numbers
            for entity in ([value] if isinstance(value, str) else value)
            if isinstance(entity, str)
        } | {
            op["target"]
            for op in self.best["ops"]
            if op["op"] in ("external_change", "availability")
        }
        for target in [t for t in self.best["targets"] if t["entity_id"] not in wanted]:
            rec = copy.deepcopy(self.best)
            rec["targets"] = [
                t for t in rec["targets"] if t["entity_id"] != target["entity_id"]
            ]
            self._try(rec)

    def shorten_rotations(self) -> None:
        progress = True
        while progress:
            progress = False
            for unit in units(self.best["ops"]):
                ops = self.best["ops"]
                if len(unit) <= 2 or ops[unit[0]]["op"] != "ab":
                    continue
                keep = set(range(len(ops))) - set(unit[-2:])
                if self._try(self._with_ops(keep)):
                    progress = True
                    break

    def compress_time(self) -> None:
        """Pull each unit (and everything after it) earlier, as far as still fails."""
        for index in range(1, len(units(self.best["ops"]))):
            groups = units(self.best["ops"])
            if index >= len(groups):
                break
            ops = self.best["ops"]
            start = ops[groups[index][0]]["at"]
            before = max(ops[i]["at"] for g in groups[:index] for i in g)
            lo, hi = 0, max(0, start - before - 1)
            if hi == 0:
                continue
            ceiling = 0
            while lo <= hi:
                mid = (lo + hi) // 2
                rec = copy.deepcopy(self.best)
                late = {i for g in groups[index:] for i in g}
                for i in late:
                    rec["ops"][i]["at"] -= mid
                if mid == 0 or self.fails(rec):
                    ceiling = max(ceiling, mid)
                    lo = mid + 1
                else:
                    hi = mid - 1
            if ceiling:
                rec = copy.deepcopy(self.best)
                for i in {i for g in groups[index:] for i in g}:
                    rec["ops"][i]["at"] -= ceiling
                self._try(rec)

    def run(self) -> dict[str, Any]:
        self.drop_setup()
        self.drop_units()
        self.drop_setup()
        self.shorten_rotations()
        self.compress_time()
        self.drop_units()
        self.drop_unused_setup()
        out = copy.deepcopy(self.best)
        out.pop("end_tick", None)
        out["minimized"] = {"target": sorted(self.target), "runs": self.runs}
        return out


def minimize(
    recording: dict[str, Any], target: list[str] | None = None, budget: int = 400
) -> dict[str, Any]:
    """Return a smaller recording that still violates ``target`` (default: whatever
    the original violates). Raises ValueError if the original does not fail."""
    if target is None:
        result = evaluate(recording)
        if not result or result["kind"] != "violated":
            raise ValueError("the recording does not violate an invariant")
        target = result["violated"]
    shrinker = Shrinker(recording, target, budget)
    if not shrinker.fails(copy.deepcopy(recording)):
        raise ValueError("the recording does not fail as stated")
    return shrinker.run()
