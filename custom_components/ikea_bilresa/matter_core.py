"""Adapter for reusing Home Assistant's active Matter client.

The core Matter integration already owns a connected ``MatterClient`` and its
``start_listening`` subscription. This adapter consumes that client's supported
``subscribe_events`` callback instead of opening another WebSocket. All access
is feature-detected so older/incompatible Home Assistant versions can fall back
to the integration's standalone passive listener.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, is_dataclass
from datetime import timedelta
from functools import partial
import logging
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval

from .const import ATTR_SWITCH_CURRENT_POSITION, CLUSTER_SWITCH
from .model import parse_node

_LOGGER = logging.getLogger(__name__)

EventCallback = Callable[[str, Any], None]
UnavailableCallback = Callable[[str], None]
# A lost Matter Server shows only as the core entry leaving the loaded state
# (it does so within a second); a hold must not keep a cover moving longer.
_CLIENT_CHECK_INTERVAL = timedelta(seconds=1)
# A Matter Server app restart temporarily unloads the core Matter config entry.
# Keep preferring the supported core client for one minute before treating a
# runtime outage as permanent enough to require the compatibility WebSocket.
_UNAVAILABLE_CHECKS_BEFORE_FALLBACK = 60

PositionKey = tuple[int, str]


class _EventFilter:
    """Stand-in for one member of the client's ``EventType`` enum.

    ``subscribe_events`` reads only ``event_filter.value`` to build its
    subscription key. That holds for matter-python-client 1.3.0 (Home Assistant
    2026.8), 1.4.0 (2026.10), 1.5.5 (2026.11) and 1.6.1 (2026.12). Using the
    value directly keeps this module free of an import from a package that core
    Matter, not this integration, installs.
    """

    __slots__ = ("value",)

    def __init__(self, value: str) -> None:
        self.value = value


_ATTRIBUTE_UPDATED = _EventFilter("attribute_updated")
# The node and server events this source consumes, each subscribed on its own.
# A subscription without an event filter would also receive every
# attribute_updated of every Matter device; CurrentPosition comes through the
# filtered subscriptions of _sync_position_subscriptions instead.
_NODE_AND_SERVER_EVENTS = tuple(
    _EventFilter(value)
    for value in (
        "node_added",
        "node_updated",
        "node_removed",
        "node_event",
        "server_shutdown",
    )
)


def _position_path(endpoint_id: int) -> str:
    """The client's attribute path of one endpoint's Switch.CurrentPosition."""
    return f"{endpoint_id}/{CLUSTER_SWITCH}/{ATTR_SWITCH_CURRENT_POSITION}"


class CoreMatterUnavailable(RuntimeError):
    """Raised when the loaded core Matter client cannot be reused safely."""


def _as_mapping(value: Any) -> dict[str, Any]:
    """Convert Matter client dataclasses to the mapping used by the decoder."""
    if isinstance(value, dict):
        return value
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    try:
        return dict(vars(value))
    except TypeError as err:
        raise CoreMatterUnavailable(
            f"Unsupported Matter client data type: {type(value).__name__}"
        ) from err


class CoreMatterEventSource:
    """Expose core MatterClient events through the local listener interface."""

    source = "core_matter_client"

    def __init__(
        self,
        hass: HomeAssistant,
        configured_url: str,
        on_event: EventCallback,
        on_unavailable: UnavailableCallback | None = None,
    ) -> None:
        self._hass = hass
        self._configured_url = configured_url.rstrip("/")
        self._on_event = on_event
        self._on_unavailable = on_unavailable
        self._matter_client: Any = None
        self._event_unsubs: list[Callable[[], None]] = []
        self._monitor_unsubscribe: Callable[[], None] | None = None
        self._connected = False
        self._unavailable_checks = 0
        # Last forwarded Switch.CurrentPosition per BILRESA node and path.
        self._switch_positions: dict[PositionKey, Any] = {}
        # One filtered client subscription per BILRESA switch endpoint. See
        # _sync_position_subscriptions.
        self._position_unsubs: dict[PositionKey, Callable[[], None]] = {}

    @property
    def server_info(self) -> dict[str, Any] | None:
        """Return Matter Server information from the reused client."""
        if self._matter_client is None:
            return None
        info = getattr(self._matter_client, "server_info", None)
        return _as_mapping(info) if info is not None else None

    async def start(self) -> None:
        """Subscribe to the already-running core Matter client."""
        try:
            self._attach_client(self._get_loaded_client())
        except (AttributeError, IndexError, RuntimeError, TypeError) as err:
            self._unsubscribe_safely()
            self._matter_client = None
            raise CoreMatterUnavailable(
                "Home Assistant's loaded Matter client is not reusable"
            ) from err

        self._monitor_unsubscribe = async_track_time_interval(
            self._hass, self._check_client, _CLIENT_CHECK_INTERVAL
        )
        _LOGGER.info("Reusing Home Assistant's existing Matter client event stream")

    async def stop(self) -> None:
        """Unsubscribe without stopping the core-owned Matter client."""
        if self._monitor_unsubscribe is not None:
            self._monitor_unsubscribe()
            self._monitor_unsubscribe = None
        self._unsubscribe_safely()
        self._matter_client = None
        self._set_connected(False)

    def _get_loaded_client(self) -> Any:
        entries = self._hass.config_entries.async_loaded_entries("matter")
        if not entries:
            raise RuntimeError("Core Matter config entry is temporarily not loaded")
        entry = entries[0]
        core_url = entry.data.get("url")
        if (
            not isinstance(core_url, str)
            or core_url.rstrip("/") != self._configured_url
        ):
            raise RuntimeError("Core Matter entry uses a different server URL")
        runtime_data = entry.runtime_data
        matter_client = runtime_data.adapter.matter_client
        if not callable(matter_client.subscribe_events) or not callable(
            matter_client.get_nodes
        ):
            raise TypeError("Matter client event API is not callable")
        return matter_client

    @callback
    def _attach_client(self, matter_client: Any) -> None:
        self._matter_client = matter_client
        for event_filter in _NODE_AND_SERVER_EVENTS:
            self._event_unsubs.append(
                matter_client.subscribe_events(
                    callback=self._handle_event, event_filter=event_filter
                )
            )
        nodes = [self._node_to_mapping(node) for node in matter_client.get_nodes()]
        for node in nodes:
            self._sync_position_subscriptions(node)
        self._set_connected(True)
        self._unavailable_checks = 0
        self._on_event("__nodes__", nodes)

    @callback
    def _check_client(self, _now: Any) -> None:
        """Reattach after the core Matter config entry reloads."""
        try:
            matter_client = self._get_loaded_client()
        except (AttributeError, IndexError, RuntimeError, TypeError) as err:
            if self._matter_client is not None:
                self._unsubscribe_safely()
                self._matter_client = None
                self._set_connected(False)
            self._unavailable_checks += 1
            if (
                self._on_unavailable is not None
                and self._unavailable_checks >= _UNAVAILABLE_CHECKS_BEFORE_FALLBACK
            ):
                self._on_unavailable(str(err))
            return
        if matter_client is self._matter_client:
            return
        self._unsubscribe_safely()
        self._matter_client = None
        self._set_connected(False)
        try:
            self._attach_client(matter_client)
        except (AttributeError, IndexError, RuntimeError, TypeError) as err:
            self._unsubscribe_safely()
            self._matter_client = None
            _LOGGER.warning("Failed to reattach to core Matter client: %s", err)
            if self._on_unavailable is not None:
                self._on_unavailable(str(err))

    @callback
    def _handle_event(self, event_type: Any, data: Any) -> None:
        event_name = getattr(event_type, "value", event_type)
        if event_name in ("node_added", "node_updated"):
            node = self._node_to_mapping(data)
            self._sync_position_subscriptions(node)
            self._on_event("node_added", node)
        elif event_name == "node_removed":
            node_id = getattr(data, "node_id", data)
            if isinstance(node_id, int) and not isinstance(node_id, bool):
                self._drop_position_subscriptions(node_id)
            self._on_event("node_removed", data)
        elif event_name == "node_event":
            self._on_event("node_event", _as_mapping(data))
        elif event_name == "server_shutdown":
            self._set_connected(False)

    @callback
    def _sync_position_subscriptions(self, node: dict[str, Any]) -> None:
        """Subscribe to Switch.CurrentPosition of one node's BILRESA endpoints.

        The client calls an attribute_updated callback with only the new value,
        naming neither the node nor the path. A subscription filtered to one
        node and one path does not need to: the client calls it only for that
        pair, so the callback is bound to both when it is registered. No
        subscription of this source receives attribute updates of any other
        Matter device.

        Covers every BILRESA variant `parse_node` recognizes, the scroll wheel
        and the dual button alike. A node that is not, or no longer, a BILRESA
        keeps no subscription.
        """
        node_id = node.get("node_id")
        if not isinstance(node_id, int) or self._matter_client is None:
            return
        wheel = parse_node(node)
        wanted = (
            {_position_path(endpoint_id) for endpoint_id in wheel.endpoints}
            if wheel is not None
            else set()
        )
        current = {path for owner, path in self._position_unsubs if owner == node_id}
        for path in current - wanted:
            self._drop_position_subscription((node_id, path))
        attributes = node.get("attributes")
        if not isinstance(attributes, dict):
            attributes = {}
        for path in wanted - current:
            key = (node_id, path)
            # The value at discovery is the baseline, not an update: only a
            # later change is forwarded, as before.
            self._switch_positions[key] = attributes.get(path)
            self._position_unsubs[key] = self._matter_client.subscribe_events(
                callback=partial(self._handle_switch_position, node_id, path),
                event_filter=_ATTRIBUTE_UPDATED,
                node_filter=node_id,
                attr_path_filter=path,
            )

    @callback
    def _handle_switch_position(
        self, node_id: int, path: str, _event_type: Any, value: Any
    ) -> None:
        """Forward one changed CurrentPosition with its node and path context."""
        key = (node_id, path)
        if self._switch_positions.get(key) == value:
            return
        self._switch_positions[key] = value
        self._on_event("attribute_updated", [node_id, path, value])

    @callback
    def _drop_position_subscriptions(self, node_id: int) -> None:
        for key in [key for key in self._position_unsubs if key[0] == node_id]:
            self._drop_position_subscription(key)

    @callback
    def _drop_position_subscription(self, key: PositionKey) -> None:
        unsubscribe = self._position_unsubs.pop(key, None)
        self._switch_positions.pop(key, None)
        if unsubscribe is not None:
            unsubscribe()

    @staticmethod
    def _node_to_mapping(node: Any) -> dict[str, Any]:
        node_data = getattr(node, "node_data", node)
        return _as_mapping(node_data)

    @callback
    def _unsubscribe_safely(self) -> None:
        for key in list(self._position_unsubs):
            self._drop_position_subscription(key)
        for unsubscribe in self._event_unsubs:
            unsubscribe()
        self._event_unsubs.clear()

    @callback
    def _set_connected(self, connected: bool) -> None:
        if self._connected == connected:
            return
        self._connected = connected
        self._on_event("__connected__" if connected else "__disconnected__", None)
