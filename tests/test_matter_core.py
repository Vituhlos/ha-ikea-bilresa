"""Tests for reuse of Home Assistant's core Matter client."""

from __future__ import annotations

import copy
from dataclasses import dataclass
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from custom_components.ikea_bilresa.matter_core import (
    _UNAVAILABLE_CHECKS_BEFORE_FALLBACK,
    CoreMatterEventSource,
    CoreMatterUnavailable,
)

_WILDCARD = "*"

DUAL_BUTTON_FIXTURE = (
    Path(__file__).parent / "fixtures" / "bilresa_dual_button_node.json"
)

# A scroll wheel with one channel: scroll up, scroll down, button.
_WHEEL_ATTRIBUTES: dict[str, Any] = {
    "0/40/3": "BILRESA scroll wheel",
    "0/29/3": [1, 2, 3],
    "1/59/65532": 22,
    "1/29/4": [{"1": 8, "2": 6, "3": "1"}, {"1": 67, "2": 3}],
    "1/59/0": 0,
    "2/59/65532": 22,
    "2/29/4": [{"1": 8, "2": 6, "3": "1"}, {"1": 67, "2": 4}],
    "2/59/0": 0,
    "3/59/65532": 30,
    "3/29/4": [{"1": 8, "2": 6, "3": "1"}, {"1": 67, "2": 8, "3": "button"}],
    "3/59/0": 0,
}


def wheel_attributes() -> dict[str, Any]:
    return copy.deepcopy(_WHEEL_ATTRIBUTES)


@dataclass
class FakeNodeData:
    node_id: int
    attributes: dict[str, Any]


@dataclass
class FakeNodeEvent:
    node_id: int
    endpoint_id: int
    cluster_id: int
    event_id: int
    data: dict[str, Any]


class FakeEventType:
    def __init__(self, value: str) -> None:
        self.value = value


class FakeMatterClient:
    """Mirrors matter-python-client 1.3.0-1.5.5 subscription semantics.

    `subscribe_events` stores each callback under an
    ``event/node/attribute-path`` key with ``*`` for an absent filter, and
    `signal` looks the callbacks up exactly as the client's `_signal_event`
    does. Like the real client, the node cache is updated before callbacks run.
    """

    def __init__(self, node_id: int = 12) -> None:
        self.server_info = SimpleNamespace(sdk_version="test-sdk")
        self._nodes = [
            SimpleNamespace(node_data=FakeNodeData(node_id, wheel_attributes()))
        ]
        self._subscribers: dict[str, list[Any]] = {}
        # Callbacks invoked by `signal`, so a test can show that an event
        # reached no subscriber of the integration at all.
        self.deliveries = 0

    def subscribe_events(
        self,
        callback,
        event_filter=None,
        node_filter=None,
        attr_path_filter=None,
    ):
        event_key = _WILDCARD if event_filter is None else event_filter.value
        node_key = _WILDCARD if node_filter is None else str(node_filter)
        path_key = _WILDCARD if attr_path_filter is None else attr_path_filter
        key = f"{event_key}/{node_key}/{path_key}"
        self._subscribers.setdefault(key, []).append(callback)

        def unsubscribe() -> None:
            self._subscribers[key].remove(callback)

        return unsubscribe

    def subscription_keys(self) -> list[str]:
        return sorted(
            key for key, callbacks in self._subscribers.items() for _ in callbacks
        )

    def position_subscriptions(self) -> set[str]:
        return {
            key
            for key, callbacks in self._subscribers.items()
            if callbacks and not key.endswith(f"/{_WILDCARD}")
        }

    def signal(
        self,
        event: str,
        data: Any = None,
        node_id: int | None = None,
        attribute_path: str | None = None,
    ) -> None:
        event_type = FakeEventType(event)
        for event_key in (event, _WILDCARD):
            for node_key in (node_id, _WILDCARD):
                if node_key is None:
                    continue
                for path_key in (attribute_path, _WILDCARD):
                    if path_key is None:
                        continue
                    key = f"{event_key}/{node_key}/{path_key}"
                    for callback in list(self._subscribers.get(key, ())):
                        self.deliveries += 1
                        callback(event_type, data)

    def node(self, node_id: int) -> FakeNodeData:
        return next(
            node.node_data for node in self._nodes if node.node_data.node_id == node_id
        )

    def update_attribute(self, node_id: int, path: str, value: Any) -> None:
        self.node(node_id).attributes[path] = value
        self.signal("attribute_updated", value, node_id, path)

    def get_nodes(self):
        return self._nodes

    def set_position(self, endpoint_id: int, value: int) -> None:
        node_id = self._nodes[0].node_data.node_id
        self.update_attribute(node_id, f"{endpoint_id}/59/0", value)


class FakeConfigEntries:
    def __init__(self, client: Any | None, url: str = "ws://matter/ws") -> None:
        self.client = client
        self.url = url

    def async_loaded_entries(self, domain: str):
        assert domain == "matter"
        if self.client is None:
            return []
        runtime_data = SimpleNamespace(
            adapter=SimpleNamespace(matter_client=self.client)
        )
        return [SimpleNamespace(data={"url": self.url}, runtime_data=runtime_data)]


@pytest.mark.asyncio
async def test_reuses_nodes_and_node_events(monkeypatch) -> None:
    client = FakeMatterClient()
    config_entries = FakeConfigEntries(client)
    hass = SimpleNamespace(config_entries=config_entries)
    events: list[tuple[str, Any]] = []
    monitor_unsubscribe = Mock()
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.matter_core.async_track_time_interval",
        lambda *_args: monitor_unsubscribe,
    )

    source = CoreMatterEventSource(
        hass,
        "ws://matter/ws",
        lambda event, data: events.append((event, data)),
    )
    await source.start()

    assert events[0] == ("__connected__", None)
    assert events[1][0] == "__nodes__"
    assert events[1][1][0]["node_id"] == 12
    assert source.server_info == {"sdk_version": "test-sdk"}

    node_event = FakeNodeEvent(12, 1, 0x003B, 0x05, {"count": 4})
    client.signal("node_event", node_event, 12)
    assert events[-1] == (
        "node_event",
        {
            "node_id": 12,
            "endpoint_id": 1,
            "cluster_id": 0x003B,
            "event_id": 0x05,
            "data": {"count": 4},
        },
    )

    await source.stop()
    assert client.subscription_keys() == []
    monitor_unsubscribe.assert_called_once()
    assert events[-1] == ("__disconnected__", None)


@pytest.mark.asyncio
async def test_restores_attribute_path_context_from_core_node_cache(
    monkeypatch,
) -> None:
    client = FakeMatterClient()
    hass = SimpleNamespace(config_entries=FakeConfigEntries(client))
    events: list[tuple[str, Any]] = []
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.matter_core.async_track_time_interval",
        lambda *_args: Mock(),
    )
    source = CoreMatterEventSource(
        hass, "ws://matter/ws", lambda event, data: events.append((event, data))
    )
    await source.start()

    client.set_position(1, 1)

    assert events[-1] == ("attribute_updated", [12, "1/59/0", 1])


@pytest.mark.asyncio
async def test_reattaches_after_core_matter_reload(monkeypatch) -> None:
    first = FakeMatterClient(12)
    second = FakeMatterClient(13)
    config_entries = FakeConfigEntries(first)
    hass = SimpleNamespace(config_entries=config_entries)
    events: list[tuple[str, Any]] = []
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.matter_core.async_track_time_interval",
        lambda *_args: Mock(),
    )
    source = CoreMatterEventSource(
        hass,
        "ws://matter/ws",
        lambda event, data: events.append((event, data)),
    )
    await source.start()

    config_entries.client = second
    source._check_client(None)

    assert first.subscription_keys() == []
    assert events[-2] == ("__connected__", None)
    assert events[-1][0] == "__nodes__"
    assert events[-1][1][0]["node_id"] == 13


@pytest.mark.asyncio
async def test_transient_core_matter_restart_reattaches_without_fallback(
    monkeypatch,
) -> None:
    first = FakeMatterClient(12)
    second = FakeMatterClient(13)
    config_entries = FakeConfigEntries(first)
    hass = SimpleNamespace(config_entries=config_entries)
    events: list[tuple[str, Any]] = []
    unavailable = Mock()
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.matter_core.async_track_time_interval",
        lambda *_args: Mock(),
    )
    source = CoreMatterEventSource(
        hass,
        "ws://matter/ws",
        lambda event, data: events.append((event, data)),
        on_unavailable=unavailable,
    )
    await source.start()

    config_entries.client = None
    for _ in range(5):
        source._check_client(None)

    unavailable.assert_not_called()
    assert first.subscription_keys() == []
    assert events[-1] == ("__disconnected__", None)

    config_entries.client = second
    source._check_client(None)

    unavailable.assert_not_called()
    assert events[-2] == ("__connected__", None)
    assert events[-1][0] == "__nodes__"
    assert events[-1][1][0]["node_id"] == 13


@pytest.mark.asyncio
async def test_unavailable_without_loaded_matter_entry(monkeypatch) -> None:
    hass = SimpleNamespace(config_entries=FakeConfigEntries(None))
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.matter_core.async_track_time_interval",
        lambda *_args: Mock(),
    )
    source = CoreMatterEventSource(hass, "ws://matter/ws", Mock())

    with pytest.raises(CoreMatterUnavailable):
        await source.start()


@pytest.mark.asyncio
async def test_rejects_core_client_for_different_server_url(monkeypatch) -> None:
    hass = SimpleNamespace(
        config_entries=FakeConfigEntries(
            FakeMatterClient(), url="ws://different-matter/ws"
        )
    )
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.matter_core.async_track_time_interval",
        lambda *_args: Mock(),
    )
    source = CoreMatterEventSource(hass, "ws://configured-matter/ws", Mock())

    with pytest.raises(CoreMatterUnavailable):
        await source.start()


@pytest.mark.asyncio
async def test_runtime_incompatibility_requests_fallback(monkeypatch) -> None:
    client = FakeMatterClient()
    config_entries = FakeConfigEntries(client)
    hass = SimpleNamespace(config_entries=config_entries)
    unavailable = Mock()
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.matter_core.async_track_time_interval",
        lambda *_args: Mock(),
    )
    source = CoreMatterEventSource(
        hass, "ws://matter/ws", Mock(), on_unavailable=unavailable
    )
    await source.start()

    config_entries.url = "ws://different-matter/ws"
    for _ in range(_UNAVAILABLE_CHECKS_BEFORE_FALLBACK - 1):
        source._check_client(None)
        unavailable.assert_not_called()
    source._check_client(None)
    unavailable.assert_called_once()


# -- filtered Switch.CurrentPosition subscriptions ---------------------------


class CountingAttributes(dict):
    """A node's attribute table that counts how often it is walked."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.walks = 0

    def items(self):
        self.walks += 1
        return super().items()

    def __iter__(self):
        self.walks += 1
        return super().__iter__()


class BusyMatterClient(FakeMatterClient):
    """Many other Matter devices with large tables, plus one BILRESA wheel."""

    def __init__(self, nodes: int = 40, attributes: int = 300) -> None:
        super().__init__(12)
        self.tables: dict[int, CountingAttributes] = {}
        self._nodes = []
        for node_id in range(1, nodes + 1):
            if node_id == 12:
                table = CountingAttributes(wheel_attributes())
            else:
                table = CountingAttributes(
                    {
                        "0/40/3": "Some Matter light",
                        "1/59/0": 0,
                        **{
                            f"1/{cluster}/{attribute}": 0
                            for cluster in range(60, 60 + attributes // 10)
                            for attribute in range(10)
                        },
                    }
                )
            self.tables[node_id] = table
            self._nodes.append(SimpleNamespace(node_data=FakeNodeData(node_id, table)))

    def walks(self) -> int:
        return sum(table.walks for table in self.tables.values())


async def _started(monkeypatch, client) -> tuple[CoreMatterEventSource, list]:
    hass = SimpleNamespace(config_entries=FakeConfigEntries(client))
    events: list[tuple[str, Any]] = []
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.matter_core.async_track_time_interval",
        lambda *_args: Mock(),
    )
    source = CoreMatterEventSource(
        hass, "ws://matter/ws", lambda event, data: events.append((event, data))
    )
    await source.start()
    return source, events


@pytest.mark.asyncio
async def test_subscribes_only_to_bilresa_switch_positions(monkeypatch) -> None:
    client = BusyMatterClient()
    await _started(monkeypatch, client)

    assert client.position_subscriptions() == {
        "attribute_updated/12/1/59/0",
        "attribute_updated/12/2/59/0",
        "attribute_updated/12/3/59/0",
    }


@pytest.mark.asyncio
async def test_dual_button_positions_are_subscribed(monkeypatch) -> None:
    client = FakeMatterClient()
    dual = json.loads(DUAL_BUTTON_FIXTURE.read_text(encoding="utf-8"))
    client._nodes = [
        SimpleNamespace(node_data=FakeNodeData(dual["node_id"], dual["attributes"]))
    ]
    _source, events = await _started(monkeypatch, client)

    assert client.position_subscriptions() == {
        "attribute_updated/9001/1/59/0",
        "attribute_updated/9001/2/59/0",
    }
    client.update_attribute(9001, "2/59/0", 1)
    assert events[-1] == ("attribute_updated", [9001, "2/59/0", 1])


@pytest.mark.asyncio
async def test_no_subscription_receives_every_event(monkeypatch) -> None:
    """Each node and server event is subscribed on its own, never as `*`."""
    client = BusyMatterClient()
    await _started(monkeypatch, client)

    assert not any(key.startswith("*/") for key in client.subscription_keys())
    assert {key for key in client.subscription_keys() if key.endswith("/*/*")} == {
        "node_added/*/*",
        "node_updated/*/*",
        "node_removed/*/*",
        "node_event/*/*",
        "server_shutdown/*/*",
    }


@pytest.mark.asyncio
async def test_updates_from_other_devices_reach_no_callback(monkeypatch) -> None:
    """Issue #21: every attribute update used to look at every Matter node."""
    client = BusyMatterClient()
    _source, events = await _started(monkeypatch, client)
    events.clear()
    walks_after_start = client.walks()
    deliveries_after_start = client.deliveries

    for node_id in (1, 2, 40):
        for _ in range(20):
            client.update_attribute(node_id, "1/59/0", 1)
            client.update_attribute(node_id, "1/60/0", 7)
    # Other attributes of the BILRESA itself are not subscribed either.
    client.update_attribute(12, "0/40/3", "BILRESA scroll wheel")

    assert events == []
    assert client.deliveries == deliveries_after_start
    assert client.walks() == walks_after_start


@pytest.mark.asyncio
async def test_updates_convert_no_node_to_a_mapping(monkeypatch) -> None:
    client = BusyMatterClient()
    source, events = await _started(monkeypatch, client)
    converted = []
    real = source._node_to_mapping
    monkeypatch.setattr(
        CoreMatterEventSource,
        "_node_to_mapping",
        staticmethod(lambda node: converted.append(node) or real(node)),
    )

    events.clear()
    for value in (1, 0) * 10:
        client.update_attribute(12, "1/59/0", value)
        client.update_attribute(3, "1/60/0", value)

    assert converted == []
    assert events == [
        ("attribute_updated", [12, "1/59/0", value]) for value in (1, 0) * 10
    ]


@pytest.mark.asyncio
async def test_a_changed_position_is_forwarded_once(monkeypatch) -> None:
    client = BusyMatterClient()
    _source, events = await _started(monkeypatch, client)
    events.clear()

    client.update_attribute(12, "1/59/0", 0)  # the value at discovery
    client.update_attribute(12, "1/59/0", 1)
    client.update_attribute(12, "1/59/0", 1)
    client.update_attribute(12, "1/59/0", 0)

    assert events == [
        ("attribute_updated", [12, "1/59/0", 1]),
        ("attribute_updated", [12, "1/59/0", 0]),
    ]


@pytest.mark.asyncio
async def test_node_update_follows_the_endpoint_set(monkeypatch) -> None:
    client = FakeMatterClient()
    _source, events = await _started(monkeypatch, client)

    # Re-interview: the button endpoint is gone, the update reports it.
    node = client.node(12)
    node.attributes["0/29/3"] = [1, 2]
    client.signal("node_updated", node, 12)

    assert client.position_subscriptions() == {
        "attribute_updated/12/1/59/0",
        "attribute_updated/12/2/59/0",
    }
    client.update_attribute(12, "3/59/0", 1)
    assert ("attribute_updated", [12, "3/59/0", 1]) not in events

    # And comes back.
    node.attributes["0/29/3"] = [1, 2, 3]
    client.signal("node_updated", node, 12)
    client.update_attribute(12, "3/59/0", 0)
    assert events[-1] == ("attribute_updated", [12, "3/59/0", 0])


@pytest.mark.asyncio
async def test_a_wheel_added_at_runtime_is_subscribed(monkeypatch) -> None:
    client = FakeMatterClient()
    client._nodes = []
    _source, events = await _started(monkeypatch, client)
    assert client.position_subscriptions() == set()

    node = FakeNodeData(21, wheel_attributes())
    client._nodes.append(SimpleNamespace(node_data=node))
    client.signal("node_added", node, 21)
    client.update_attribute(21, "1/59/0", 1)

    assert events[-1] == ("attribute_updated", [21, "1/59/0", 1])


@pytest.mark.asyncio
async def test_a_removed_node_leaves_nothing_behind(monkeypatch) -> None:
    client = FakeMatterClient()
    source, events = await _started(monkeypatch, client)

    client.signal("node_removed", 12, 12)

    assert events[-1] == ("node_removed", 12)
    assert client.position_subscriptions() == set()
    assert source._switch_positions == {}
    assert source._position_unsubs == {}


@pytest.mark.asyncio
async def test_reattach_moves_position_subscriptions(monkeypatch) -> None:
    first = FakeMatterClient(12)
    second = FakeMatterClient(12)
    config_entries = FakeConfigEntries(first)
    hass = SimpleNamespace(config_entries=config_entries)
    events: list[tuple[str, Any]] = []
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.matter_core.async_track_time_interval",
        lambda *_args: Mock(),
    )
    source = CoreMatterEventSource(
        hass, "ws://matter/ws", lambda event, data: events.append((event, data))
    )
    await source.start()

    config_entries.client = second
    source._check_client(None)

    assert first.subscription_keys() == []
    assert len(second.position_subscriptions()) == 3
    second.set_position(1, 1)
    assert events[-1] == ("attribute_updated", [12, "1/59/0", 1])


@pytest.mark.asyncio
async def test_removing_an_unknown_node_is_harmless(monkeypatch) -> None:
    client = FakeMatterClient()
    _source, events = await _started(monkeypatch, client)
    before = client.position_subscriptions()

    client.signal("node_removed", 999)
    client.signal("node_removed", None)
    client.signal("node_removed", True)

    assert ("node_removed", 999) in events
    assert client.position_subscriptions() == before
