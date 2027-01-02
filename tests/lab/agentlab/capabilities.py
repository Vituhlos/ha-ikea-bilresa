"""What the lab exercises, what it blocks on purpose, and what it never reaches.

A finding is only as wide as the paths the run could take. This map says where a
run's reach ends, so a quiet run is not read as "the production code is fine there".
"""

from __future__ import annotations

CAPABILITIES = {
    "exercised": [
        "coordinator._on_event: nodes, node events, connect/disconnect/shutdown, "
        "attribute_updated (recording v2 'attribute' op)",
        "parse_node, decode_event, GestureEngine, LightBinding (production code)",
        "the reconnect repair issue, through an in-memory registry",
        "the public event, with a device_id from an assumed device link",
        "all 8 scroll modes against light (brightness, colour temperature, hs/rgb), "
        "light group, cover, fan, media_player, climate, number and input_number "
        "targets that treat service data as Home Assistant core 2026.9 does "
        "(clamp, refuse, convert, drop), with per-target echo delay, outside "
        "changes and stale echoes",
        "multi-target bindings: one call reaches every listed light",
        "opt-in linear light fades with interruption, command delays and "
        "sampled reports",
        "homeassistant.turn_on/off/toggle on a cover or number: a no-op, as in core",
    ],
    "blocked_on_purpose": [
        {
            "path": "user action sequences (scripts)",
            "where": "binding._async_run_sequence",
            "how": "Script, the action validator and the registry reads are replaced "
            "by doubles that record a safety event and refuse",
        },
        {
            "path": "area, device and label targets",
            "where": "binding._sequence_entities",
            "how": "the registry read is refused",
        },
        {
            "path": "any service no lab target models (scene, script, lock, vacuum, "
            "media transport other than play/pause, ...)",
            "where": "binding._dispatch_call / binding._call_entity",
            "how": "the service spy refuses it and records it",
        },
        {
            "path": "the real network, the real Matter Server, the real hass",
            "where": "everything",
            "how": "a network guard, a fail-closed hass with four attributes and a "
            "patch-drift check",
        },
    ],
    "never_reached": [
        "event entities and device triggers (event.py, trigger.py)",
        "the Matter source layers (matter_core.py, matter_ws.py): events enter at "
        "coordinator._on_event",
        "the panel API and the config flow (the v2 generator only calls "
        "binding_config.validate_binding_data to store bindings as the flow would)",
        "real entity platforms: the target profiles model core plus assumed "
        "device behavior",
    ],
    "assumptions_built_in": [
        "every node is linked to a device registry entry",
        "events arrive one by one, in order, unless a fault rule says otherwise",
        "one session per process at a time; runs one after another are independent",
    ],
}
