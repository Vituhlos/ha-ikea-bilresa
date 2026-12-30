"""Issue #21: the Core event loop froze on Matter attribute updates.

On an install with many Matter nodes, every attribute update of *any* device
converted every node to a mapping and walked every attribute of every node: a
minute or two of the Home Assistant event loop on 63 nodes. The integration now
subscribes to the CurrentPosition of its own endpoints only (pull request #98).

This is the same property, end to end and counted instead of timed: the real
``CoreMatterEventSource`` feeds the real ``BilresaCoordinator`` from a client
with 64 nodes of 300 attributes each, which looks its subscribers up by event,
node and path as the real client does. The lab counts how often a callback is
called, a table is walked or read, and a node is converted. Counting operations
is deterministic; wall-clock time would not be.

The connection lifecycle (``__connected__``) goes through Home Assistant's real
issue registry and is not part of this scenario, so it is filtered out.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.ikea_bilresa import const
from custom_components.ikea_bilresa import matter_core as matter_core_module
from custom_components.ikea_bilresa.matter_core import CoreMatterEventSource

from .catalog import covers
from .fake_matter import E2490_ENDPOINTS, Wire, e2490_node
from .harness import LabHarness

WHEEL = 99  # an id none of the 63 other nodes has
UP1 = E2490_ENDPOINTS[1]["up"]
BTN1 = E2490_ENDPOINTS[1]["button"]
NODES = 64  # 63 other devices and one BILRESA wheel
URL = "ws://matter.lab.invalid/ws"
# The path the integration watches; taken from the constant so this scenario is
# about the cost of an update, not about which attribute id that constant has.
POSITION = f"{BTN1}/59/{const.ATTR_SWITCH_CURRENT_POSITION}"


class CountingTable(dict):
    """An attribute table that counts being walked and being read."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.walks = 0
        self.reads = 0

    def items(self):  # type: ignore[no-untyped-def]
        self.walks += 1
        return super().items()

    def __iter__(self):  # type: ignore[no-untyped-def]
        self.walks += 1
        return super().__iter__()

    def __getitem__(self, key):  # type: ignore[no-untyped-def]
        self.reads += 1
        return super().__getitem__(key)

    def __contains__(self, key):  # type: ignore[no-untyped-def]
        self.reads += 1
        return super().__contains__(key)


@dataclass
class _NodeData:
    node_id: int
    attributes: dict[str, Any]


class _EventType:
    def __init__(self, value: str) -> None:
        self.value = value


class BusyClient:
    """Many nodes with large tables, and the one wheel among them."""

    def __init__(self) -> None:
        self.server_info = SimpleNamespace(sdk_version="lab")
        self.subscribers: dict[str, list[Any]] = {}
        self.deliveries = 0
        self.tables: dict[int, CountingTable] = {}
        self._nodes: list[Any] = []
        for node_id in range(1, NODES):  # 1..63
            table = CountingTable(
                {
                    f"1/{cluster}/{attribute}": 0
                    for cluster in range(60, 90)
                    for attribute in range(10)
                }
            )
            self._add(node_id, table)
        wheel = CountingTable(e2490_node(WHEEL)["attributes"])
        wheel[POSITION] = 0
        self._add(WHEEL, wheel)

    def _add(self, node_id: int, table: CountingTable) -> None:
        self.tables[node_id] = table
        self._nodes.append(SimpleNamespace(node_data=_NodeData(node_id, table)))

    def subscribe_events(
        self,
        callback: Any,
        event_filter: Any = None,
        node_filter: int | None = None,
        attr_path_filter: str | None = None,
    ):
        event = "*" if event_filter is None else event_filter.value
        node = "*" if node_filter is None else node_filter
        key = f"{event}/{node}/{attr_path_filter or '*'}"
        self.subscribers.setdefault(key, []).append(callback)
        return lambda: self.subscribers[key].remove(callback)

    def get_nodes(self) -> list[Any]:
        return self._nodes

    def update(self, node_id: int = 1, path: str = "1/60/0", value: Any = 1) -> None:
        """One attribute update; the callback gets only the new value."""
        dict.__setitem__(self.tables[node_id], path, value)
        for event in ("attribute_updated", "*"):
            for node in (node_id, "*"):
                for watched in (path, "*"):
                    key = f"{event}/{node}/{watched}"
                    for callback in list(self.subscribers.get(key, ())):
                        self.deliveries += 1
                        callback(_EventType("attribute_updated"), value)

    def walks(self) -> int:
        return sum(table.walks for table in self.tables.values())

    def reads(self) -> int:
        return sum(table.reads for table in self.tables.values())


class _World:
    def __init__(self, lab: LabHarness, monkeypatch: pytest.MonkeyPatch) -> None:
        self.lab = lab
        self.client = BusyClient()
        self.forwarded: list[tuple[str, Any]] = []
        self.converted = 0
        monkeypatch.setattr(
            matter_core_module,
            "async_track_time_interval",
            lambda _hass, action, interval: lab.scheduler.every(
                interval, action, "core_client_check"
            ),
        )
        real = CoreMatterEventSource._node_to_mapping

        def counted(node: Any) -> dict[str, Any]:
            self.converted += 1
            return real(node)

        monkeypatch.setattr(
            CoreMatterEventSource, "_node_to_mapping", staticmethod(counted)
        )
        entry = SimpleNamespace(
            data={"url": URL},
            runtime_data=SimpleNamespace(
                adapter=SimpleNamespace(matter_client=self.client)
            ),
        )
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_loaded_entries=lambda _d: [entry])
        )
        self.source = CoreMatterEventSource(
            hass,  # type: ignore[arg-type]
            URL,
            self._forward,
        )

    def _forward(self, event: str, data: Any) -> None:
        if event.startswith("__") and event != "__nodes__":
            return  # connection lifecycle: real registries, not this scenario
        if event == "attribute_updated":
            self.forwarded.append((event, data))
        self.lab.coordinator._on_event(event, data)

    def start(self) -> None:
        self.lab.tasks.run_now(self.source.start())
        self.lab.settle()

    def stop(self) -> None:
        self.lab.tasks.run_now(self.source.stop())


@pytest.fixture
def world(lab: LabHarness, monkeypatch: pytest.MonkeyPatch):
    built = _World(lab, monkeypatch)
    built.start()
    yield built
    built.stop()


@covers("conf:url")
def test_the_wheel_is_found_among_sixty_four_nodes(world) -> None:
    assert list(world.lab.coordinator.wheels) == [WHEEL]
    assert world.converted == NODES, "every node is converted once, when attaching"


def flood_does_no_work(world) -> None:
    """200 updates of other devices: nothing called, walked, read or converted."""
    client = world.client
    before = (client.deliveries, client.walks(), client.reads(), world.converted)
    for index in range(200):
        client.update(1 + index % (NODES - 1))

    after = (client.deliveries, client.walks(), client.reads(), world.converted)
    assert after == before


def test_a_flood_of_updates_from_other_devices_does_no_work(world) -> None:
    flood_does_no_work(world)


def test_a_changed_position_is_forwarded_exactly_once(world) -> None:
    for _ in range(5):
        world.client.update(WHEEL, POSITION, 1)

    assert world.forwarded == [("attribute_updated", [WHEEL, POSITION, 1])]
    assert world.lab.record()["ignored"].get("invalid_switch_position", 0) == 0


def test_a_wheel_still_scrolls_correctly_during_the_flood(world) -> None:
    """Gestures and attribute updates interleave; every notch is still counted once."""
    lab = world.lab
    wire = Wire(WHEEL)
    gesture = wire.scroll(UP1, ongoing=(6,), complete=6)
    for index, event in enumerate(gesture):
        for _ in range(50):
            world.client.update()
        lab.at(0.2 * index)
        lab.emit(event)

    assert lab.rotations() == [(1, "up", 1), (1, "up", 5)]


# -- mutations: the old behaviour must fail the scenario ----------------------


def test_mutation_a_catch_all_subscription_is_caught(world) -> None:
    """Without an event filter every update of every device calls back."""
    world.client.subscribe_events(world.source._handle_event)
    with pytest.raises(AssertionError):
        flood_does_no_work(world)


def test_mutation_converting_every_node_on_every_update_is_caught(world) -> None:
    """The old bug itself: every update converted and walked every node."""

    def converting(_event: Any, _value: Any) -> None:
        for node in world.client.get_nodes():
            list(world.source._node_to_mapping(node)["attributes"])

    world.client.subscribe_events(converting)
    world.client.deliveries = 0
    with pytest.raises(AssertionError):
        flood_does_no_work(world)
