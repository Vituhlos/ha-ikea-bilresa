"""What the lab exercises, what it blocks on purpose, and what it never reaches.

A finding is only as wide as the paths the run could take. This map says where a
run's reach ends, so a quiet run is not read as "the production code is fine there".
"""

from __future__ import annotations

CAPABILITIES = {
    "exercised": [
        "coordinator._on_event: nodes, node events, connect/disconnect/shutdown",
        "parse_node, decode_event, GestureEngine, LightBinding (production code)",
        "the reconnect repair issue, through an in-memory registry",
        "the public event, with a device_id from an assumed device link",
        "light, number, climate and media_player targets with delayed echo",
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
            "path": "any service a lab target does not model "
            "(cover.set_cover_position, fan.set_percentage, ...)",
            "where": "binding._dispatch_call",
            "how": "the service spy refuses it and records it; the cover and fan "
            "modes cannot be explored yet",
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
        "Switch.CurrentPosition attribute reports (not in the recording format v1)",
        "the panel API and the config flow",
    ],
    "assumptions_built_in": [
        "every node is linked to a device registry entry",
        "events arrive one by one, in order, unless a fault rule says otherwise",
        "one session per process at a time; runs one after another are independent",
    ],
}
