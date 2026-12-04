"""A Matter event delivered again must not act twice."""

from __future__ import annotations

from collections import deque
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.ikea_bilresa.coordinator import BilresaCoordinator


def _event(number: int, stamp: int = 500, **extra):
    return {
        "node_id": 7,
        "endpoint_id": 1,
        "cluster_id": 59,
        "event_id": 2,
        "event_number": number,
        "timestamp": stamp,
        **extra,
    }


def test_an_event_delivered_again_is_dropped() -> None:
    coordinator = BilresaCoordinator(SimpleNamespace(), "ws://matter/ws")
    coordinator._handle_node_event = Mock()

    for data in (
        _event(1),
        _event(2),
        _event(1),  # replayed
        _event(1, stamp=900),  # numbering began anew: a new event
        _event(3, stamp=0),  # nothing to tell it apart by
        _event(3, stamp=0),
        _event(2, endpoint_id=2),
    ):
        coordinator._on_event("node_event", data)

    assert coordinator._handle_node_event.call_count == 6
    assert coordinator._ignored_counts["repeated_event"] == 1


def test_a_removed_node_forgets_its_events(monkeypatch) -> None:
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.coordinator.async_dispatcher_send", Mock()
    )
    coordinator = BilresaCoordinator(SimpleNamespace(), "ws://matter/ws")
    coordinator._handle_node_event = Mock()
    coordinator.wheels[7] = Mock()
    coordinator._on_event("node_event", _event(1))

    coordinator._remove_node(7)

    assert 7 not in coordinator._seen_events


def test_removing_a_non_wheel_node_prunes_only_its_history() -> None:
    coordinator = BilresaCoordinator(SimpleNamespace(), "ws://matter/ws")
    coordinator._seen_store = Mock()
    coordinator._seen_events = {
        7: deque([(5, 6)]),
        8: deque([(1, 2)]),
        9: deque([(3, 4)]),
    }

    coordinator._remove_node(8)

    assert set(coordinator._seen_events) == {7, 9}
    coordinator._seen_store.async_delay_save.assert_called_once()
    save_data = coordinator._seen_store.async_delay_save.call_args.args[0]
    assert set(save_data()) == {"7", "9"}


async def test_an_event_seen_before_a_reload_is_still_a_repeat(hass) -> None:
    """A reload or a restart starts a new coordinator; the memory stays."""
    first = BilresaCoordinator(hass, "ws://matter/ws")
    first._client = Mock(start=AsyncMock(), stop=AsyncMock())
    await first.async_start()
    first._handle_node_event = Mock()
    first._on_event("node_event", _event(41, stamp=1234))
    await first.async_stop()

    second = BilresaCoordinator(hass, "ws://matter/ws")
    second._client = Mock(start=AsyncMock(), stop=AsyncMock())
    await second.async_start()
    second._handle_node_event = Mock()
    second._on_event("node_event", _event(41, stamp=1234))  # re-sent old hold
    second._on_event("node_event", _event(42, stamp=1300))  # a new event

    assert second._handle_node_event.call_count == 1
    assert second._ignored_counts["repeated_event"] == 1
    await second.async_stop()


@pytest.mark.parametrize(
    "stored",
    [
        {"version": 1, "key": "ikea_bilresa.seen_events", "data": {"7": [5]}},
        {"version": 1, "key": "ikea_bilresa.seen_events"},
        {"key": "ikea_bilresa.seen_events", "data": {"7": [5]}},
    ],
)
async def test_a_damaged_history_file_does_not_stop_the_integration(
    hass, hass_storage, stored
) -> None:
    hass_storage["ikea_bilresa.seen_events"] = stored
    coordinator = BilresaCoordinator(hass, "ws://matter/ws")
    coordinator._client = Mock(start=AsyncMock(), stop=AsyncMock())

    await coordinator.async_start()

    coordinator._client.start.assert_awaited_once()
    assert coordinator._seen_events == {}
    await coordinator.async_stop()


async def test_an_unrelated_store_key_error_still_fails_startup(hass, monkeypatch):
    store = Mock(async_load=AsyncMock(side_effect=KeyError("unexpected")))
    monkeypatch.setattr(
        "custom_components.ikea_bilresa.coordinator.Store", lambda *_args: store
    )
    coordinator = BilresaCoordinator(hass, "ws://matter/ws")
    coordinator._client = Mock(start=AsyncMock(), stop=AsyncMock())

    with pytest.raises(KeyError, match="unexpected"):
        await coordinator.async_start()

    coordinator._client.start.assert_not_awaited()
