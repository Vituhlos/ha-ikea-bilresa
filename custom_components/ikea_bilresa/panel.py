"""Panel lifecycle: frontend assets, custom icon provider and sidebar entry.

Two Home Assistant constraints shaped this module, and both are easy to trip on:

- **Static paths cannot be unregistered.** `async_register_static_paths` adds
  aiohttp routes for the life of the process; there is no removal API. Reloading
  the config entry must therefore not re-register the path, or the second
  attempt raises on the duplicate route. The panel itself *can* be removed and
  re-added, so only the static path is guarded.
- **`async_register_built_in_panel` and `async_remove_panel` are `@callback`,
  not coroutines**, despite the `async_` prefix. `panel_custom.async_register_panel`
  genuinely is a coroutine. Do not await the first two.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .panel_schema import panel_schema
from .panel_strings import STRINGS, panel_strings, resolve_language

_LOGGER = logging.getLogger(__name__)

PANEL_URL_PATH = "ikea-bilresa"
PANEL_WEBCOMPONENT = "ikea-bilresa-panel"
PANEL_TITLE = "IKEA BILRESA"
PANEL_ICON = "bilresa:scroll-wheel"

STATIC_URL_PATH = "/ikea_bilresa_frontend"
FRONTEND_DIR = "frontend"
PANEL_FILENAME = "ikea_bilresa_panel.js"
ICONSET_FILENAME = "bilresa_icons.js"

_STATIC_REGISTERED = f"{DOMAIN}_static_registered"
_ICONSET_URL = f"{DOMAIN}_iconset_url"
_PANEL_SIDEBAR_CONFIGURED = f"{DOMAIN}_panel_sidebar_configured"
_PANEL_LOCK = f"{DOMAIN}_panel_lock"


def _panel_lock(hass: HomeAssistant) -> asyncio.Lock:
    """Serialize panel setup and replacement for a Home Assistant instance."""
    lock: asyncio.Lock | None = hass.data.get(_PANEL_LOCK)
    if lock is None:
        lock = asyncio.Lock()
        hass.data[_PANEL_LOCK] = lock
    return lock


def _frontend_asset_path(hass: HomeAssistant, filename: str) -> Path:
    return Path(hass.config.path("custom_components", DOMAIN, FRONTEND_DIR, filename))


def _remove_iconset_url(hass: HomeAssistant) -> None:
    """Stop advertising the global icon module without breaking unload."""
    if not (iconset_url := hass.data.pop(_ICONSET_URL, None)):
        return
    try:
        frontend.remove_extra_js_url(hass, iconset_url)
    except Exception:  # noqa: BLE001 - frontend cleanup must never break unload
        _LOGGER.exception("Failed to remove the BILRESA icon provider URL")


async def async_setup_panel(
    hass: HomeAssistant, *, show_in_sidebar: bool = True
) -> bool:
    """Serve the panel asset and optionally add the sidebar entry.

    When ``show_in_sidebar`` is False, the panel is still registered without a
    sidebar title or icon so administrators can open ``/ikea-bilresa`` directly
    without adding an item to the sidebar.

    Returns whether the panel is now registered. Never raises: a panel that
    cannot be served must degrade to "no panel", never to a failed integration
    setup. Gesture processing and bindings do not depend on any of this.
    """
    async with _panel_lock(hass):
        return await _async_setup_panel_locked(hass, show_in_sidebar=show_in_sidebar)


async def _async_setup_panel_locked(
    hass: HomeAssistant, *, show_in_sidebar: bool
) -> bool:
    """Register or replace the panel while holding ``_panel_lock``."""
    previous_panel = (
        hass.data.get(frontend.DATA_PANELS, {}).get(PANEL_URL_PATH)
        if frontend.async_panel_exists(hass, PANEL_URL_PATH)
        else None
    )
    panel_removed = False
    try:
        panel_asset = _frontend_asset_path(hass, PANEL_FILENAME)
        iconset_asset = _frontend_asset_path(hass, ICONSET_FILENAME)
        # Path.is_file() hits the filesystem; never do that on the event loop.
        assets_exist = await hass.async_add_executor_job(
            lambda: panel_asset.is_file() and iconset_asset.is_file()
        )
        if not assets_exist:
            _LOGGER.warning(
                "BILRESA frontend assets are incomplete at %s; continuing "
                "without a panel. Wheels, bindings and events are unaffected",
                panel_asset.parent,
            )
            return False

        if not hass.data.get(_STATIC_REGISTERED):
            await hass.http.async_register_static_paths(
                [
                    StaticPathConfig(
                        STATIC_URL_PATH,
                        str(panel_asset.parent),
                        # Safe to cache hard: the module URL carries the
                        # integration version, so an upgrade changes the URL.
                        cache_headers=True,
                    )
                ]
            )
            hass.data[_STATIC_REGISTERED] = True

        integration = await async_get_integration(hass, DOMAIN)
        language = resolve_language(getattr(hass.config, "language", None))
        # Cache-busting. Without this an upgrade leaves browsers on the old
        # bundle until a hard refresh, which looks exactly like a broken panel.
        module_url = f"{STATIC_URL_PATH}/{PANEL_FILENAME}?v={integration.version}"
        iconset_url = f"{STATIC_URL_PATH}/{ICONSET_FILENAME}?v={integration.version}"

        # The sidebar is rendered before the panel module is opened. Register a
        # small global module first so bilresa:scroll-wheel can resolve there
        # immediately, including when the sidebar option is later toggled on
        # without reloading the browser page.
        if hass.data.get(_ICONSET_URL) != iconset_url:
            _remove_iconset_url(hass)
            frontend.add_extra_js_url(hass, iconset_url)
            hass.data[_ICONSET_URL] = iconset_url

        # panel_custom.async_register_panel registers with update=False, so an
        # existing registration must be removed first when toggling visibility
        # in place without unloading the integration.
        if previous_panel is not None:
            frontend.async_remove_panel(hass, PANEL_URL_PATH, warn_if_unknown=False)
            panel_removed = True

        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=PANEL_URL_PATH,
            webcomponent_name=PANEL_WEBCOMPONENT,
            module_url=module_url,
            sidebar_title=PANEL_TITLE if show_in_sidebar else None,
            sidebar_icon=PANEL_ICON if show_in_sidebar else None,
            # Admin-only for now. PANEL_ROADMAP.md: if per-device permission
            # filtering cannot be done safely in the first package, restrict to
            # administrators and record the decision rather than over-serving.
            require_admin=True,
            # The panel's own vocabulary travels in its config: Home Assistant has
            # no translation category a custom panel could use, and the frontend
            # would not fetch one. See panel_strings for why both languages live
            # in a single Python file rather than two JSON files.
            #
            # Every language ships, and the panel picks the one its user chose in
            # their profile. Until 0.6.0 only the instance language shipped, so
            # a user who had set English saw a Czech panel inside an English UI.
            # `language` and `labels` stay for a panel script cached from then.
            config={
                "version": str(integration.version),
                "language": language,
                "labels": panel_strings(language),
                "labels_by_language": {code: panel_strings(code) for code in STRINGS},
                # Ranges, units and target domains, from the same source the
                # server validates against. The panel keeps a fallback copy
                # only for a script cached from before this key existed.
                "schema": panel_schema(),
            },
        )
    except Exception:  # noqa: BLE001 - a panel must never break setup
        if panel_removed and previous_panel is not None:
            hass.data.setdefault(frontend.DATA_PANELS, {})[PANEL_URL_PATH] = (
                previous_panel
            )
            hass.bus.async_fire(frontend.EVENT_PANELS_UPDATED)
        elif previous_panel is None:
            hass.data.pop(_PANEL_SIDEBAR_CONFIGURED, None)
            _remove_iconset_url(hass)
        _LOGGER.exception("Failed to register the BILRESA panel; continuing without it")
        return False

    hass.data[_PANEL_SIDEBAR_CONFIGURED] = show_in_sidebar
    _LOGGER.debug(
        "Registered the BILRESA panel at /%s (show_in_sidebar=%s)",
        PANEL_URL_PATH,
        show_in_sidebar,
    )
    return True


async def async_sync_panel(
    hass: HomeAssistant, *, show_in_sidebar: bool = True
) -> bool:
    """Update the panel registration only when its sidebar option changed."""
    async with _panel_lock(hass):
        if (
            _PANEL_SIDEBAR_CONFIGURED in hass.data
            and hass.data[_PANEL_SIDEBAR_CONFIGURED] is show_in_sidebar
        ):
            return True
        return await _async_setup_panel_locked(hass, show_in_sidebar=show_in_sidebar)


def async_remove_panel(hass: HomeAssistant) -> None:
    """Remove the sidebar entry on unload.

    The static path stays registered; Home Assistant offers no way to remove it,
    and leaving it costs one route. `warn_if_unknown=False` because unload runs
    even when registration was skipped or failed.
    """
    hass.data.pop(_PANEL_SIDEBAR_CONFIGURED, None)
    frontend.async_remove_panel(hass, PANEL_URL_PATH, warn_if_unknown=False)
    _remove_iconset_url(hass)
