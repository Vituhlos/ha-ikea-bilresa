"""Tests for integration setup metadata and config-entry migration."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from homeassistant.const import Platform
from homeassistant.helpers.device_registry import DeviceEntryType
import pytest

import custom_components.ikea_bilresa as integration
from custom_components.ikea_bilresa import (
    PLATFORMS,
    _async_update_listener,
    async_migrate_entry,
    async_setup_entry,
)
from custom_components.ikea_bilresa.const import (
    CONF_SHOW_IN_SIDEBAR,
    CONF_URL,
    SUBENTRY_BINDING,
)


def test_only_physical_device_platform_is_forwarded() -> None:
    """The integration overview must not gain an integration service device.

    Every forwarded platform attaches its entities to a wheel's own reconciled
    device identifiers. A platform that needed a device of its own would be the
    regression this guards against.
    """
    assert PLATFORMS == [Platform.EVENT, Platform.NUMBER, Platform.SWITCH]


@pytest.mark.asyncio
async def test_migration_removes_connection_service_device(monkeypatch) -> None:
    """Version 1.2 removes the retired connection entity and service device."""
    entity_registry = MagicMock()
    entity_registry.async_get_entity_id.return_value = (
        "binary_sensor.ikea_bilresa_connection"
    )
    service_device = SimpleNamespace(
        id="service-device-id", entry_type=DeviceEntryType.SERVICE
    )
    device_registry = MagicMock()
    device_registry.async_get_device_by_identifier.return_value = service_device
    monkeypatch.setattr(
        integration, "async_get_entity_registry", lambda hass: entity_registry
    )
    monkeypatch.setattr(
        integration, "async_get_device_registry", lambda hass: device_registry
    )

    generated_subentry = SimpleNamespace(
        subentry_type=SUBENTRY_BINDING,
        title="Kitchen wheel · channel 1",
    )
    custom_subentry = SimpleNamespace(
        subentry_type=SUBENTRY_BINDING,
        title="My evening scenes",
    )
    entry = SimpleNamespace(
        entry_id="entry-id",
        version=1,
        minor_version=1,
        subentries={
            "generated": generated_subentry,
            "custom": custom_subentry,
        },
    )
    hass = SimpleNamespace(
        config_entries=SimpleNamespace(
            async_update_entry=MagicMock(),
            async_update_subentry=MagicMock(),
        )
    )

    assert await async_migrate_entry(hass, entry) is True

    entity_registry.async_get_entity_id.assert_called_once_with(
        Platform.BINARY_SENSOR,
        "ikea_bilresa",
        "entry-id_connection",
    )
    entity_registry.async_remove.assert_called_once_with(
        "binary_sensor.ikea_bilresa_connection"
    )
    device_registry.async_get_device_by_identifier.assert_called_once_with(
        ("ikea_bilresa", "entry-id"), "entry-id"
    )
    device_registry.async_remove_device.assert_called_once_with("service-device-id")
    hass.config_entries.async_update_subentry.assert_called_once_with(
        entry,
        generated_subentry,
        title="Kitchen wheel · CH 1",
    )
    hass.config_entries.async_update_entry.assert_called_once_with(
        entry, minor_version=2
    )


@pytest.mark.asyncio
async def test_migration_rejects_unknown_major_version() -> None:
    """A future config-entry format must not be modified by older code."""
    entry = SimpleNamespace(version=2, minor_version=1)

    assert await async_migrate_entry(SimpleNamespace(), entry) is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("options", "expected"),
    [({}, True), ({CONF_SHOW_IN_SIDEBAR: False}, False)],
)
async def test_setup_entry_passes_sidebar_option_to_panel(
    monkeypatch, options: dict[str, bool], expected: bool
) -> None:
    """Setup forwards the configured sidebar visibility option to the panel."""
    coordinator = SimpleNamespace(
        url="ws://matter/ws",
        async_start=AsyncMock(),
        async_setup_settings=MagicMock(),
        async_setup_device_links=MagicMock(),
        async_setup_bindings=MagicMock(),
    )
    setup_panel = AsyncMock(return_value=True)
    monkeypatch.setattr(
        integration, "BilresaCoordinator", lambda hass, url: coordinator
    )
    monkeypatch.setattr(integration, "async_setup_legacy_trigger_notice", MagicMock())
    monkeypatch.setattr(integration, "async_setup_binding_notices", MagicMock())
    monkeypatch.setattr(integration, "async_register_commands", MagicMock())
    monkeypatch.setattr(integration, "async_setup_panel", setup_panel)

    hass = SimpleNamespace(
        data={},
        config_entries=SimpleNamespace(
            async_forward_entry_setups=AsyncMock(),
        ),
    )
    entry = SimpleNamespace(
        entry_id="entry-id",
        data={CONF_URL: "ws://matter/ws"},
        options=options,
        subentries={},
        runtime_data=None,
        async_on_unload=MagicMock(),
        add_update_listener=MagicMock(return_value=MagicMock()),
    )

    assert await async_setup_entry(hass, entry) is True
    setup_panel.assert_awaited_once_with(hass, show_in_sidebar=expected)


@pytest.mark.asyncio
async def test_update_listener_options_only_change_does_not_reset_bindings(
    monkeypatch,
) -> None:
    """Changing sidebar visibility updates the panel without detaching bindings."""
    setup_panel = AsyncMock(return_value=True)
    sync_panel = AsyncMock(return_value=True)
    refresh_notices = MagicMock()
    coordinator = SimpleNamespace(
        url="ws://matter/ws",
        async_start=AsyncMock(),
        async_setup_settings=MagicMock(),
        async_setup_device_links=MagicMock(),
        async_setup_bindings=MagicMock(),
    )
    monkeypatch.setattr(
        integration, "BilresaCoordinator", lambda hass, url: coordinator
    )
    monkeypatch.setattr(integration, "async_setup_legacy_trigger_notice", MagicMock())
    monkeypatch.setattr(integration, "async_setup_binding_notices", MagicMock())
    monkeypatch.setattr(integration, "async_register_commands", MagicMock())
    monkeypatch.setattr(integration, "async_setup_panel", setup_panel)
    monkeypatch.setattr(integration, "async_sync_panel", sync_panel)
    monkeypatch.setattr(integration, "async_refresh_binding_notices", refresh_notices)

    binding = SimpleNamespace(
        subentry_type=SUBENTRY_BINDING,
        title="Wheel · CH 1",
        data={"node_id": "1", "channel": "1"},
    )
    hass = SimpleNamespace(
        data={},
        is_running=True,
        config_entries=SimpleNamespace(
            async_forward_entry_setups=AsyncMock(),
            async_reload=AsyncMock(),
        ),
    )
    entry = SimpleNamespace(
        entry_id="entry-id",
        data={CONF_URL: "ws://matter/ws"},
        options={},
        subentries={"b1": binding},
        runtime_data=None,
        async_on_unload=MagicMock(),
        add_update_listener=MagicMock(return_value=MagicMock()),
    )

    assert await async_setup_entry(hass, entry) is True
    coordinator.async_setup_settings.reset_mock()
    coordinator.async_setup_bindings.reset_mock()

    # Options-only change: panel updates, bindings stay attached.
    entry.options = {CONF_SHOW_IN_SIDEBAR: False}
    await _async_update_listener(hass, entry)

    hass.config_entries.async_reload.assert_not_awaited()
    sync_panel.assert_awaited_once_with(hass, show_in_sidebar=False)
    coordinator.async_setup_settings.assert_not_called()
    coordinator.async_setup_bindings.assert_not_called()
    refresh_notices.assert_not_called()

    # Title-only binding rename: refreshes repair notices without detaching bindings.
    entry.subentries = {
        "b1": SimpleNamespace(
            subentry_type=SUBENTRY_BINDING,
            title="Kitchen wheel · CH 1",
            data={"node_id": "1", "channel": "1"},
        )
    }
    await _async_update_listener(hass, entry)

    coordinator.async_setup_settings.assert_not_called()
    coordinator.async_setup_bindings.assert_not_called()
    refresh_notices.assert_called_once_with(hass, entry)
    refresh_notices.reset_mock()

    # Subentry data change: bindings, settings, and repair notices re-sync in place.
    entry.subentries = {
        "b1": SimpleNamespace(
            subentry_type=SUBENTRY_BINDING,
            title="Kitchen wheel · CH 1",
            data={"node_id": "1", "channel": "2"},
        )
    }
    await _async_update_listener(hass, entry)

    coordinator.async_setup_settings.assert_called_once_with(entry)
    coordinator.async_setup_bindings.assert_called_once_with(entry)
    refresh_notices.assert_called_once_with(hass, entry)
