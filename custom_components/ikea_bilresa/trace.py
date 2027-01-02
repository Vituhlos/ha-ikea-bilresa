"""A bounded black box for absolute-value rotation, readable from diagnostics.

Rotation bugs in this integration are not visible in a text log. What matters
is *why* one step started from the value it did — whether the binding used its
own calculated target or re-read the entity, and if it re-read it, which state
report threw the calculated one away. Text logs answer neither question, and in
practice a busy Home Assistant log rotates the interesting lines out of reach
before they can be read.

So each step is recorded as a structured row in a ring buffer, and the buffer
is served through the existing diagnostics download. Nothing is written unless
tracing is switched on, and the buffer is bounded, so leaving it on costs a
fixed amount of memory and no I/O.

**A capture is also an input, not only a report.** Rows carry the raw Matter
events, the target's own state reports and their relative timing, which is
everything `tests/replay.py` needs to drive a binding through the same sequence
offline — no Home Assistant, no hardware, no waiting for a release cycle. A
capture of a real defect therefore becomes a permanent regression test, and two
candidate fixes can be compared on identical input instead of on two different
turns of a wheel.

Household identifiers are not special-cased here: rows carry ``node_id``,
``target`` and ``targets`` under exactly those keys, and ``diagnostics.py``
redacts them by key along with everything else.
"""

from __future__ import annotations

from collections import deque
import time
from typing import Any

# A capture is read after the fact, so the window has to be long enough to
# still contain the beginning. A 166-second session on the physical wheel
# produced 400 rows and lost its own start; at roughly 2.5 rows per second of
# active scrolling this holds several minutes, which is what a "scroll for a
# while and see what happens" session actually needs. Each row is a small dict,
# so the cost of the larger window is on the order of a few hundred kilobytes.
TRACE_LIMIT = 2000

CAPTURE_VERSION = 1
PANEL_TRACE_SECONDS = 300


class RotationTrace:
    """Bounded, opt-in record of how each rotation step reached its value."""

    def __init__(self, limit: int = TRACE_LIMIT, clock=time.monotonic) -> None:
        self._rows: deque[dict[str, Any]] = deque(maxlen=limit)
        self._clock = clock
        self._enabled = False
        self._deadline: float | None = None
        self._sequence = 0
        self._generation = 0
        self._started_at: float | None = None
        # One entry per binding that recorded anything, so a replay can rebuild
        # the binding under test without the operator retyping its settings.
        self._bindings: dict[str, dict[str, Any]] = {}

    @property
    def enabled(self) -> bool:
        if self._deadline is not None and self._clock() >= self._deadline:
            self._enabled = False
            self._deadline = None
        return self._enabled

    def set_enabled(self, enabled: bool, *, duration: int | None = None) -> None:
        """Turn recording on or off. Turning it on starts from a clean buffer.

        Clearing on enable means a captured window always begins at a known
        point, instead of blending into whatever happened to be in memory.
        """
        was_enabled = self.enabled
        if enabled and not was_enabled:
            self.clear()
            self._deadline = None if duration is None else self._clock() + duration
        elif not enabled:
            self._deadline = None
        self._enabled = enabled

    def describe_binding(self, key: str, config: dict[str, Any]) -> None:
        """Record the settings a replay needs to reconstruct this binding."""
        if not self.enabled:
            return
        self._bindings[key] = config

    def record(self, kind: str, **fields: Any) -> tuple[int, int] | None:
        """Append one row and return its capture and row identifiers."""
        if not self.enabled:
            return None
        now = self._clock()
        if self._started_at is None:
            self._started_at = now
        self._sequence += 1
        self._rows.append(
            {
                "seq": self._sequence,
                # Relative, so a capture carries no wall-clock timestamp and
                # replays identically wherever it is opened.
                "t": round(now - self._started_at, 4),
                "kind": kind,
                **fields,
            }
        )

        return self._generation, self._sequence

    def record_service(self, kind: str, command: tuple[int, int]) -> None:
        """Correlate a service milestone only within its original capture."""
        generation, seq = command
        if generation == self._generation:
            self.record(kind, command_seq=seq)

    def dump(self) -> list[dict[str, Any]]:
        return list(self._rows)

    def capture(self) -> dict[str, Any]:
        """Return a self-contained capture: settings plus the recorded rows."""
        return {
            "capture_version": CAPTURE_VERSION,
            "bindings": dict(self._bindings),
            "rows": self.dump(),
        }

    def status(self) -> dict[str, Any]:
        """Small status response for the panel; never return private rows."""
        enabled = self.enabled
        return {
            "enabled": enabled,
            "row_count": len(self._rows),
            "truncated": self._sequence > len(self._rows),
        }

    def shareable_capture(self) -> dict[str, Any]:
        """Pseudonymize identifiers consistently without changing replay keys.

        Export only the known trace fields. Keep the mapping local to one
        capture; never include arbitrary entity state text or service data.
        """
        nodes: dict[int, int] = {}
        entities: dict[str, str] = {}

        def node_alias(node: int) -> int:
            return nodes.setdefault(node, len(nodes) + 1)

        def binding_alias(key: str) -> str:
            node, kind, address = key.split(":")
            return f"{node_alias(int(node))}:{kind}:{address}"

        def entity_alias(entity: str) -> str:
            domain = entity.partition(".")[0]
            return entities.setdefault(entity, f"{domain}.trace_{len(entities) + 1}")

        configs = {}
        for key, config in self._bindings.items():
            safe: dict[str, Any] = {
                name: config[name]
                for name in (
                    "mode",
                    "step",
                    "step_curve",
                    "acceleration",
                    "min_units",
                    "max_units",
                    "max_volume",
                    "transition",
                    "first_notch_transition",
                    "saturation",
                )
                if name in config
            }
            if config.get("target"):
                safe["target"] = entity_alias(config["target"])
            if "targets" in config:
                safe["targets"] = [entity_alias(t) for t in config["targets"]]
            configs[binding_alias(key)] = safe

        rows = []
        for row in self._rows:
            safe_row: dict[str, Any] = {
                name: row[name]
                for name in (
                    "seq",
                    "t",
                    "kind",
                    "channel",
                    "endpoint",
                    "role",
                    "event_type",
                    "notches",
                    "direction",
                    "suppressed",
                    "member",
                    "value",
                    "reported",
                    "tracked",
                    "reason",
                    "had_tracked",
                    "recent_commands",
                    "from_source",
                    "from_value",
                    "state_value",
                    "target",
                    "dispatched",
                    "domain",
                    "service",
                    "waited",
                    "transition",
                    "unit",
                    "brightness",
                    "command_seq",
                )
                if name in row
            }
            if row.get("binding") is not None:
                safe_row["binding"] = binding_alias(row["binding"])
            if row.get("node_id") is not None:
                safe_row["node_id"] = node_alias(row["node_id"])
            if "state" in row:
                state = row["state"]
                if state is None or state in (
                    "on",
                    "off",
                    "unknown",
                    "unavailable",
                    "open",
                    "closed",
                    "opening",
                    "closing",
                    "playing",
                    "paused",
                    "idle",
                    "standby",
                ):
                    safe_row["state"] = state
                else:
                    # Number entities can expose a numeric string. Never
                    # preserve arbitrary text from an entity's state.
                    try:
                        safe_row["state"] = str(float(state))
                    except (TypeError, ValueError):
                        safe_row["state"] = "unknown"
            rows.append(safe_row)
        return {
            "capture_version": CAPTURE_VERSION,
            "bindings": configs,
            "rows": rows,
            "truncated": self._sequence > len(self._rows),
        }

    def clear(self) -> None:
        self._rows.clear()
        self._bindings.clear()
        self._sequence = 0
        self._generation += 1
        self._started_at = None
