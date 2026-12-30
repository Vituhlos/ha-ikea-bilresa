"""The lab session: the one interface an agent uses.

A session owns one lab harness (the real coordinator, parser, engine and bindings
with every outward path replaced by a recording double), the virtual devices and the
delivery model. Everything the caller does is appended to a recording with absolute
tick times, so ``run(recording)`` reproduces it. One session at a time per process;
sessions one after another are independent (see ``test_harness_hardening``).
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
import copy
import heapq
import itertools
import math
from types import TracebackType
from typing import Any

import pytest

from tests.lab.fake_clock import START
from tests.lab.harness import LabHarness
from tests.lab.service_spy import LabSafetyViolation
from tests.lab.targets import (
    ClimateTarget,
    CoverTarget,
    FanTarget,
    GroupLightTarget,
    LightTarget,
    MediaPlayerTarget,
    NumberTarget,
    TemporalLightTarget,
)

from .capabilities import CAPABILITIES
from .delivery import Delivery, Planned
from .devices import VirtualDevice
from .guards import ProcessGuards
from .identity import code_identity, device_identities
from .invariants import (
    DEFAULT_INVARIANTS,
    INVARIANTS,
    firmware_completed,
    production_notches,
)
from .oracles import status
from .recording import (
    DEVICE_OPS,
    MAX_TICK,
    STALE_ECHOES,
    Assumptions,
    InvalidRecording,
    schema_for,
    sha256_of,
    validate,
)
from .report import SCHEMA as REPORT_SCHEMA
from .report import Report, digest_of

TARGETS = {
    "light": LightTarget,
    "temporal_light": TemporalLightTarget,
    "number": NumberTarget,
    "climate": ClimateTarget,
    "media_player": MediaPlayerTarget,
    "group_light": GroupLightTarget,
    "cover": CoverTarget,
    "fan": FanTarget,
}
CYCLE = (3, 1, 0, 2)  # encoder pair per phase: 11, 01, 00, 10
# A model reacts to an input within a scan period (20 ticks) and a few samples, with
# its own internal ticks in between. Idle stretches are skipped only once this many
# ticks have passed since the last input, so no request is made inside a skip.
QUIET_TICKS = 64
Check = Callable[["LabSession"], dict[str, Any]]


class BudgetExceeded(RuntimeError):
    """A run did not settle within its tick budget."""


class DeviceHandle:
    """What the caller holds for one virtual device; every call is a recorded op."""

    def __init__(self, session: LabSession, name: str, model: str) -> None:
        self.session, self.name, self.model = session, name, model
        self.cursor = 0  # the next tick this device's macros start at
        self._phase = 0  # position in the encoder cycle (E2490)
        self._rotated_to = 0  # the tick after this device's last rotation

    def _start(self, at: int | None) -> int:
        return max(self.cursor, self.session.next_tick) if at is None else at

    def _queue(self, at: int, op: str, group: str | None = None, **fields: Any) -> None:
        item = {"at": at, "device": self.name, "op": op, **fields}
        if group:
            item["group"] = group
        self.session.queue_op(item)

    def ab(self, level: int, at: int | None = None) -> int:
        at = self._start(at)
        self._queue(at, "ab", level=level)
        self.cursor = at + 1
        return at

    def rotate(
        self, direction: int, impulses: int, at: int | None = None, step: int = 2
    ) -> int:
        """Turn the wheel: ``impulses`` impulses, one encoder level per ``step`` ticks.

        Two encoder steps make one impulse. A level has to be sampled twice to count,
        so ``step`` is at least 2. The first edge should not come before tick 3.

        ``direction`` 1 is "down" (dims a light), 0 is "up".
        """
        if self.model != "E2490" or direction not in (0, 1) or impulses < 1 or step < 2:
            raise InvalidRecording(
                "rotate: an E2490, direction 0/1, impulses >= 1, step >= 2"
            )
        at = self._start(at)
        if at < self._rotated_to:
            # the phase follows call order, the run follows tick order: they must agree
            raise InvalidRecording(
                f"rotate at {at}: before the end ({self._rotated_to}) of this "
                "device's previous rotation"
            )
        group = f"rotate#{next(self.session._macro)}"
        move = 1 if direction == 1 else -1
        for k in range(2 * impulses):
            self._phase = (self._phase + move) % 4
            self._queue(at + step * k, "ab", group, level=CYCLE[self._phase])
        self.cursor = self._rotated_to = at + step * 2 * impulses
        return self.cursor

    def press(self, line: str, at: int | None = None, hold: int = 60) -> int:
        at = self._start(at)
        group = f"press#{next(self.session._macro)}"
        self._queue(at, "button", group, line=line, pressed=True)
        self._queue(at + hold, "button", group, line=line, pressed=False)
        self.cursor = at + hold + 1
        return self.cursor

    def click(
        self,
        line: str,
        at: int | None = None,
        count: int = 1,
        hold: int = 60,
        gap: int = 80,
    ) -> int:
        """``count`` presses of ``hold`` ticks, ``gap`` ticks apart."""
        at = self._start(at)
        for _ in range(count):
            self.press(line, at, hold)
            at += hold + gap
        return self.cursor


class LabSession:
    """Run virtual devices against the production integration, step by step."""

    def __init__(
        self,
        *,
        id: str = "session",
        seed: int = 0,
        assumptions: Assumptions | None = None,
    ) -> None:
        self.id, self.seed = id, seed
        self.assumptions = copy.deepcopy(assumptions) if assumptions else Assumptions()
        self.assumptions.validate()
        self.devices: dict[str, VirtualDevice] = {}
        self.handles: dict[str, DeviceHandle] = {}
        self.code_changed = False
        self._specs: list[dict[str, Any]] = []
        self._targets: list[dict[str, Any]] = []
        self._bindings: list[dict[str, Any]] = []
        self._applied: list[dict[str, Any]] = []
        self._queue: list[tuple[int, int, dict[str, Any]]] = []
        self._deliveries: list[tuple[int, int, Planned]] = []
        self._seq = itertools.count()
        self._macro = itertools.count(1)
        self._tick = -1
        self._cur = 0
        self._last_op = -(10**9)
        self.timeline: list[dict[str, Any]] = []
        self._counts = {"bus": 0, "intents": 0, "history": 0}
        self._driver_seen: dict[str, int] = {}
        self._delivery = Delivery(self.assumptions)
        self._guards: ProcessGuards | None = None
        self._patch: pytest.MonkeyPatch | None = None
        self._lab: LabHarness | None = None
        self._closed = False
        self._link_down = False

    # -- setup ---------------------------------------------------------------

    @property
    def lab(self) -> LabHarness:
        if self._lab is None:
            raise RuntimeError("the session has not started")
        return self._lab

    def _require_setup(self) -> None:
        if self._lab is not None:
            raise RuntimeError(
                "devices, targets and bindings are added before the first step"
            )

    def add_device(
        self,
        name: str,
        model: str,
        node_id: int,
        active_groups: tuple[bool, bool, bool] = (True, True, True),
    ) -> DeviceHandle:
        self._require_setup()
        spec = {
            "name": name,
            "model": model,
            "node_id": node_id,
            "active_groups": list(active_groups),
        }
        self._specs.append(spec)
        self.devices[name] = VirtualDevice(
            name,
            model,
            node_id,
            tie_order=self.assumptions.tie_order,
            active_groups=active_groups,
        )
        self.handles[name] = DeviceHandle(self, name, model)
        return self.handles[name]

    def add_e2490(self, name: str, node_id: int = 14, **kwargs: Any) -> DeviceHandle:
        return self.add_device(name, "E2490", node_id, **kwargs)

    def add_e2489(self, name: str, node_id: int = 9001) -> DeviceHandle:
        return self.add_device(name, "E2489", node_id)

    def add_target(self, kind: str, entity_id: str, **kwargs: Any) -> None:
        self._require_setup()
        if kind not in TARGETS:
            raise InvalidRecording(f"unknown target kind {kind!r}")
        try:
            TARGETS[kind](entity_id, **kwargs)  # a dry run: reject a bad field now
        except (TypeError, ValueError) as err:
            raise InvalidRecording(f"bad target {entity_id!r}: {err}") from err
        self._targets.append({"type": kind, "entity_id": entity_id, **kwargs})

    def add_binding(self, config: dict[str, Any]) -> None:
        self._require_setup()
        self._bindings.append(copy.deepcopy(config))

    def start(self) -> None:
        if self._closed:
            # close() would skip the cleanup of anything installed from here on
            raise InvalidRecording("the session is closed; make a new one")
        if self._lab is not None:
            return
        try:
            self._guards = ProcessGuards()
            self._guards.__enter__()
            self._patch = pytest.MonkeyPatch()
            self._lab = LabHarness(self._patch)
            for target in self._targets:
                fields = {
                    k: v for k, v in target.items() if k not in ("type", "entity_id")
                }
                self._lab.add_target(
                    TARGETS[target["type"]](target["entity_id"], **fields)
                )
            for binding in self._bindings:
                entity = binding.get("target")
                for one in [entity] if isinstance(entity, str) else entity or []:
                    if not isinstance(one, str) or not self._lab.registry.owns(one):
                        raise InvalidRecording(
                            f"a binding aims at an unknown entity {one!r}"
                        )
            self._lab.load(*(d.node for d in self.devices.values()))
            self._lab.setup_bindings(*self._bindings)
        except BaseException as err:
            self._abort()
            if isinstance(
                err, InvalidRecording | LabSafetyViolation | KeyboardInterrupt
            ):
                raise
            raise InvalidRecording(f"the setup was refused: {err!r}") from err
        self._cur = 0
        self._log("setup", data={"devices": [s["name"] for s in self._specs]})

    def _abort(self) -> None:
        """Undo a half-finished start: no patch and no guard may stay behind."""
        self._closed = True
        if self._lab is not None:
            with contextlib.suppress(BaseException):
                self._lab.close()
        if self._patch is not None:
            self._patch.undo()
        if self._guards is not None:
            with contextlib.suppress(BaseException):
                self._guards.__exit__(None, None, None)
        self._lab = None

    # -- operations ----------------------------------------------------------

    @property
    def tick(self) -> int:
        return self._tick

    @property
    def next_tick(self) -> int:
        return self._tick + 1

    def queue_op(self, op: dict[str, Any]) -> None:
        if type(op.get("at")) is not int or not self.next_tick <= op["at"] <= MAX_TICK:
            raise InvalidRecording(
                f"an op cannot be in the past (now {self._tick}): {op!r}"
            )
        if op["op"] in (*DEVICE_OPS, "attribute") and op["device"] not in self.devices:
            raise InvalidRecording(f"unknown device in {op!r}")
        if op["op"] == "availability" and (
            op.get("target") not in {t["entity_id"] for t in self._targets}
            or type(op.get("available")) is not bool
        ):
            raise InvalidRecording(f"availability of an unknown target: {op!r}")
        if op["op"] == "external_change":
            kinds = {t["entity_id"]: t["type"] for t in self._targets}
            kind = kinds.get(op.get("target"))  # type: ignore[arg-type]
            allowed = TARGETS[kind].EXTERNAL_FIELDS if kind else frozenset()
            if (
                kind is None
                or not isinstance(op.get("state"), dict)
                or not op["state"]
                or set(op["state"]) - allowed
                or op.get("stale_echoes", "drop") not in STALE_ECHOES
            ):
                raise InvalidRecording(
                    f"external_change sets some of {sorted(allowed)}: {op!r}"
                )
        heapq.heappush(self._queue, (op["at"], next(self._seq), op))

    def external_change(
        self,
        entity_id: str,
        state: dict[str, Any],
        at: int | None = None,
        stale_echoes: str = "drop",
    ) -> None:
        """Somebody else changes a target at tick ``at`` (see ``TargetRegistry``)."""
        op = {
            "at": self.next_tick if at is None else at,
            "op": "external_change",
            "target": entity_id,
            "state": copy.deepcopy(state),
        }
        if stale_echoes != "drop":
            op["stale_echoes"] = stale_echoes
        self.queue_op(op)

    def availability(
        self, entity_id: str, available: bool, at: int | None = None
    ) -> None:
        """A target drops out (``unavailable``) or comes back at tick ``at``."""
        self.queue_op(
            {
                "at": self.next_tick if at is None else at,
                "op": "availability",
                "target": entity_id,
                "available": available,
            }
        )

    def attribute(
        self, device: str, path: str, value: Any, at: int | None = None
    ) -> None:
        """An attribute report of a device (e.g. Switch.CurrentPosition)."""
        self.queue_op(
            {
                "at": self.next_tick if at is None else at,
                "op": "attribute",
                "device": device,
                "path": path,
                "value": value,
            }
        )

    def transport(self, kind: str, at: int | None = None) -> None:
        self.queue_op(
            {
                "at": self.next_tick if at is None else at,
                "op": "transport",
                "kind": kind,
            }
        )

    # -- time ----------------------------------------------------------------

    def _quiescent(self) -> bool:
        """Nothing is in flight: no delivery, no busy device, no production timer."""
        return (
            not self._deliveries
            and all(d.idle for d in self.devices.values())
            and self.lab.scheduler.next_due() is None
        )

    def _next_tick(self, target: int) -> int:
        tick = self._tick + 1
        quiet = tick - self._last_op > QUIET_TICKS
        if (
            quiet and self._quiescent()
        ):  # nothing can happen before the next op or delivery
            heads = [target]
            if self._queue:
                heads.append(self._queue[0][0])
            if self._deliveries:
                heads.append(self._deliveries[0][0])
            due = self.lab.scheduler.next_due()  # the production side's own timers
            if due is not None:
                tau = float(self.assumptions.tau())
                first = math.ceil((due - START) / tau)
                while first > tick and START + tau * (first - 1) >= due:
                    first -= 1  # float rounding must not skip past the due time
                heads.append(first)
            tick = max(tick, min(heads))
        return tick

    def advance_to(self, target: int) -> None:
        self.start()
        if target < self._tick:
            raise InvalidRecording(f"cannot go back to tick {target} from {self._tick}")
        if target > MAX_TICK:
            raise BudgetExceeded(f"tick {target} is beyond the limit of {MAX_TICK}")
        while self._tick < target:
            self._process(self._next_tick(target))

    def run_for(self, ticks: int) -> None:
        self.advance_to(self._tick + ticks)

    def settle(self, tail_seconds: float = 5.0, max_ticks: int = 100_000) -> None:
        """Run until every op is applied, every device is idle and nothing is in flight,
        then a little longer so the production side's own timers run out."""
        self.start()
        begin = self._tick
        tail = math.ceil(tail_seconds / float(self.assumptions.tau()))
        while True:
            while self._queue or not self._quiescent():
                step = self._queue[0][0] if self._queue else self._tick + 1
                if step - begin > max_ticks:
                    raise BudgetExceeded(f"not settled after {max_ticks} ticks")
                self.advance_to(step)
            if self._tick + tail - begin > max_ticks:
                raise BudgetExceeded(f"not settled after {max_ticks} ticks")
            self.advance_to(self._tick + tail)
            if self._quiescent() and not self._queue:
                break

    def _process(self, tick: int) -> None:
        lab, tau = self.lab, self.assumptions.tau()
        self._cur = tick
        while self._queue and self._queue[0][0] == tick:
            op = heapq.heappop(self._queue)[2]
            self._applied.append(op)
            self._last_op = tick
            if op["op"] in DEVICE_OPS:
                self.devices[op["device"]].apply(op)
                shown = {k: v for k, v in op.items() if k not in ("at", "device")}
                self._log("stimulus", op["device"], shown)
            elif op["op"] == "external_change":
                lab.at(float(tau * tick))  # the world acts at this tick's time
                self._external_change(op)
            elif op["op"] == "availability":
                lab.at(float(tau * tick))
                lab.registry.set_available(op["target"], op["available"])
                lab.settle()
                self._collect()
            elif op["op"] == "attribute":
                lab.at(float(tau * tick))
                node_id = self.devices[op["device"]].node_id
                shown = {"path": op["path"], "value": op["value"]}
                self._log("attribute", op["device"], shown)
                lab.attribute_updated(node_id, op["path"], op["value"])
                self._collect()
            else:
                self._transport(op["kind"])
        for device in self.devices.values():
            for intent in device.advance_to(tick):
                self._log(
                    "firmware_request",
                    device.name,
                    {
                        "endpoint": intent.endpoint,
                        "event": intent.event_name,
                        "count": intent.count,
                        "op_seq": intent.op_seq,
                    },
                    extrapolated=intent.extrapolated,
                    tick=intent.fw_tick,
                )
                for plan in self._delivery.plan(device, intent):
                    heapq.heappush(self._deliveries, (plan.tick, next(self._seq), plan))
            self._log_driver_requests(device)
        lab.at(float(tau * tick))
        self._collect()
        while self._deliveries and self._deliveries[0][0] <= tick:
            self._deliver(heapq.heappop(self._deliveries)[2])
        self._tick = tick

    def _transport(self, kind: str) -> None:
        coordinator = self.lab.coordinator
        if kind == "nodes":
            self.lab.load(*(d.node for d in self.devices.values()))
        else:
            event = {
                "connected": "__connected__",
                "disconnected": "__disconnected__",
                "shutdown": "server_shutdown",
            }[kind]
            coordinator._on_event(event, None)
            self.lab.settle()
        if kind in ("disconnected", "shutdown"):
            self._link_down = True
        elif kind == "connected":
            self._link_down = False
        self._log("transport", data={"kind": kind})
        self._collect()

    def _external_change(self, op: dict[str, Any]) -> None:
        registry = self.lab.registry
        try:
            snapshot = registry.target(op["target"]).snapshot_from(op["state"])
        except (TypeError, ValueError) as err:
            raise InvalidRecording(f"bad external_change {op!r}: {err}") from err
        registry.external_change(
            op["target"], snapshot, stale_echoes=op.get("stale_echoes", "drop")
        )
        self.lab.settle()
        self._collect()

    def _deliver(self, plan: Planned) -> None:
        message = plan.message
        if self._link_down:  # the link is down: the event is lost, not queued
            plan.notes.append("lost: link down")
        self._log(
            "delivery",
            plan.device,
            {
                "endpoint": message["endpoint_id"],
                "event_id": message["event_id"],
                "event_number": message["event_number"],
                "notes": plan.notes,
            },
        )
        if self._link_down:
            return
        self.lab.emit(message)
        self._collect()

    # -- the timeline --------------------------------------------------------

    def _log(
        self,
        layer: str,
        device: str | None = None,
        data: dict[str, Any] | None = None,
        *,
        extrapolated: bool = False,
        tick: int | None = None,
    ) -> None:
        at = self._cur if tick is None else tick
        row: dict[str, Any] = {
            "seq": len(self.timeline),
            "tick": at,
            "t_s": round(float(self.assumptions.tau() * at), 6),
            "layer": layer,
        }
        if device:
            row["device"] = device
        row["data"] = data or {}
        if extrapolated:
            row["extrapolated"] = True
        self.timeline.append(row)

    def _log_driver_requests(self, device: VirtualDevice) -> None:
        requests = getattr(device.profile, "driver_requests", [])
        for request in requests[self._driver_seen.get(device.name, 0) :]:
            data = {"kind": request.kind, "index": request.index, "arg": request.arg}
            self._log(
                "firmware_driver_request",
                device.name,
                data,
                extrapolated=request.extrapolated,
                tick=request.fw_tick,
            )
        self._driver_seen[device.name] = len(requests)

    def _collect(self) -> None:
        lab = self.lab
        for action in lab.actions(from_bus_index=self._counts["bus"]):
            self._log("decoded", data=action)
        self._counts["bus"] = len(lab.bus.fired)
        intents = lab.spy.intents
        for intent in intents[self._counts["intents"] :]:
            self._log("service_intent", data=dict(intent))
        self._counts["intents"] = len(intents)
        history = lab.registry.history
        for row in history[self._counts["history"] :]:
            self._log("target_state", data=dict(row))
        self._counts["history"] = len(history)

    # -- results -------------------------------------------------------------

    def recording(self, *, executed_only: bool = False) -> dict[str, Any]:
        """The run so far as a replayable recording (absolute ticks).

        It includes the operations still queued, unless ``executed_only``: a report
        embeds only what ran, so that replaying it reproduces the report.
        """
        order = sorted(self._queue, key=lambda i: (i[0], i[1]))
        queued = [] if executed_only else [item[2] for item in order]
        # a session that never ran has no tick yet: its horizon is its last op
        recording = {
            "schema": "",
            "id": self.id,
            "seed": self.seed,
            "code": code_identity(),
            "assumptions": self.assumptions.as_dict(),
            "devices": copy.deepcopy(self._specs),
            "targets": copy.deepcopy(self._targets),
            "bindings": copy.deepcopy(self._bindings),
            "ops": copy.deepcopy([*self._applied, *queued]),
            # where the run stopped: a replay goes exactly this far, not further
            "end_tick": max([self._tick, 0, *(item["at"] for item in queued)]),
        }
        recording["schema"] = schema_for(recording)  # v1 unless v2 is needed
        return recording

    def report(
        self,
        invariants: tuple[str, ...] = DEFAULT_INVARIANTS,
        checks: dict[str, Check] | None = None,
    ) -> Report:
        self.start()
        expectations = []
        for name in invariants:
            invariant = INVARIANTS[name]
            outcome = invariant.check(self)
            expectations.append(
                {
                    "name": name,
                    "kind": "invariant",
                    "description": invariant.description,
                    "white_box": invariant.white_box,
                    **outcome,
                }
            )
        for name, check in (checks or {}).items():
            expectations.append(
                {"name": name, "kind": "check", "white_box": False, **check(self)}
            )
        # What is in flight in the run so far. Operations still queued are not part
        # of it (the report embeds only what ran), but they keep the verdict open.
        settled = self._quiescent()
        pending = len(self._queue)
        summary = {
            "settled": settled,
            "ticks": self._tick,
            "impulses": {
                n: len(d.profile.impulses)
                for n, d in self.devices.items()
                if hasattr(d.profile, "impulses")
            },
            "dropped_impulses": {
                n: d.profile.dropped_impulses
                for n, d in self.devices.items()
                if hasattr(d.profile, "dropped_impulses")
            },
            "seconds": round(float(self.assumptions.tau() * max(self._tick, 0)), 6),
            "firmware_completed": firmware_completed(self),
            "production_notches": production_notches(self),
            "service_intents": len(self.lab.spy.intents),
            "blocked": self.lab.safety.kinds(),
            "unmodelled": {
                n: list(getattr(d.profile, "unmodelled", []))
                for n, d in self.devices.items()
            },
            "extrapolated_requests": sum(
                1 for r in self.timeline if r.get("extrapolated")
            ),
        }
        recording = self.recording(executed_only=True)
        # a copy: advancing the session later must not change this report
        timeline = [dict(row) for row in self.timeline]
        # Outside the digest: how much the run actually judged. not_applicable
        # counts as held for the verdict and is never a pass in disguise.
        judged: dict[str, list[str]] = {
            "held": [],
            "violated": [],
            "not_applicable": [],
        }
        for item in expectations:
            judged[status(item)].append(item["name"])
        return Report(
            {
                "schema": REPORT_SCHEMA,
                "id": self.id,
                "verdict": "unsettled"
                if pending or not settled
                else ("held" if all(e["held"] for e in expectations) else "violated"),
                "hardware_claim": "none",
                "code": dict(recording["code"]),
                "devices": {
                    d.model: device_identities()[d.model] for d in self.devices.values()
                },
                "assumptions": self.assumptions.as_dict(),
                "assumptions_used": {n: d.assumptions for n, d in self.devices.items()},
                "guards": self._guards.describe() if self._guards else {},
                "capabilities": CAPABILITIES,
                "recording_sha256": sha256_of(
                    {k: v for k, v in recording.items() if k != "code"}
                ),
                "recording": recording,
                "timeline": timeline,
                "pending_ops": pending,
                "summary": summary,
                "expectations": expectations,
                "judged": {k: len(v) for k, v in judged.items()},
                "not_applicable": judged["not_applicable"],
                # Outside the digest: what the integration's diagnostics and the
                # panel's activity feed would show (deterministic in the lab).
                "diagnostics": self._diagnostics(),
                "digest": digest_of(timeline, summary, expectations),
            }
        )

    def _diagnostics(self) -> dict[str, Any]:
        telemetry = self.lab.coordinator.telemetry
        keep = (
            "event_counts",
            "ignored_counts",
            "actions_dispatched",
            "actions_suppressed",
            "connection_count",
        )
        return {
            "telemetry": {k: telemetry[k] for k in keep},
            "activity": copy.deepcopy(self.lab.dispatcher.activity),
        }

    # -- lifecycle -----------------------------------------------------------

    def acknowledge_safety(self) -> None:
        """Declare that the blocked accesses of this run were the point of it."""
        self.lab.safety.acknowledge()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        problem: BaseException | None = None
        try:
            if self._lab is not None:
                self._lab.close()
                left = self._lab.leftovers_at_close
                empty = {
                    "timers": [],
                    "subscribers": 0,
                    "state_listeners": 0,
                    "tasks": 0,
                }
                if left != empty:
                    raise LabSafetyViolation(
                        f"the shutdown left something running: {left}"
                    )
                if self._lab.safety.unacknowledged:
                    kinds = self._lab.safety.unacknowledged
                    raise LabSafetyViolation(
                        f"blocked accesses not acknowledged: {kinds}"
                    )
        except BaseException as err:
            problem = err
        finally:
            if self._patch is not None:
                self._patch.undo()
            if self._guards is not None:
                self._guards.__exit__(type(problem) if problem else None, problem, None)
        if problem is not None:
            raise problem

    def __enter__(self) -> LabSession:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if exc is None:
            self.close()
        else:  # the run already failed; restore the patches and keep that error
            with contextlib.suppress(BaseException):
                self.close()

    # -- replay --------------------------------------------------------------

    @classmethod
    def from_recording(
        cls, recording: dict[str, Any], assumptions: Assumptions | None = None
    ) -> LabSession:
        validate(recording)
        session = cls(
            id=recording["id"],
            seed=recording["seed"],
            assumptions=assumptions or Assumptions.from_dict(recording["assumptions"]),
        )
        for spec in recording["devices"]:
            groups = tuple(spec.get("active_groups", (True, True, True)))
            session.add_device(spec["name"], spec["model"], spec["node_id"], groups)  # type: ignore[arg-type]
        for target in recording.get("targets", []):
            fields = {k: v for k, v in target.items() if k not in ("type", "entity_id")}
            session.add_target(target["type"], target["entity_id"], **fields)
        for binding in recording.get("bindings", []):
            session.add_binding(binding)
        for op in recording["ops"]:
            session.queue_op(copy.deepcopy(op))
        session.code_changed = (
            "code" in recording and recording["code"] != code_identity()
        )
        return session


def run(
    recording: dict[str, Any],
    *,
    assumptions: Assumptions | None = None,
    invariants: tuple[str, ...] = DEFAULT_INVARIANTS,
    checks: dict[str, Check] | None = None,
    tail_seconds: float = 5.0,
) -> Report:
    """Replay a recording from the start and return its report."""
    with LabSession.from_recording(recording, assumptions) as session:
        if "end_tick" in recording:  # exactly as far as the recorded run went
            session.advance_to(recording["end_tick"])
        else:  # a hand-written recording: run it out
            session.settle(tail_seconds)
        report = session.report(invariants, checks)
        report.data["code_changed_since_recording"] = session.code_changed
        return report
