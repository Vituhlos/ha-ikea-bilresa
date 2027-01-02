"""User-facing strings for the panel, in every language it speaks.

**Why these are not in `strings.json`.** Home Assistant's translation files have
fixed categories — `config`, `selector`, `system_health`, `issues`,
`device_automation` — and none of them describes a custom panel. HA has no
translation category for one. Inventing a category risks hassfest, and the
frontend would not fetch it anyway.

`PANEL_ROADMAP.md` requires English and Czech to stay aligned. Two JSON files in
two directories is precisely how they drift: someone adds an English key and the
Czech one silently falls back or vanishes. Here the two languages sit on adjacent
lines, and `test_panel_strings.py` fails the build if one gains a key the other
lacks. Alignment by construction rather than by discipline.

The language is `hass.config.language` — the instance's, not the individual
user's. Home Assistant has no per-user language available to a WebSocket handler
or to panel registration, so a household where one person reads English and
another Czech gets one of them. Recorded as a known limitation rather than
pretended away; revisit if HA exposes a per-connection locale.
"""

from __future__ import annotations

from typing import Any

DEFAULT_LANGUAGE = "en"

# Both languages adjacent, deliberately. Add a key to one, add it to the other.
STRINGS: dict[str, dict[str, str]] = {
    "en": {
        # status
        "connected": "Connected",
        "unavailable": "Unavailable",
        "unknown": "Not reporting",
        # channels
        "not_configured": "Not configured",
        "add_binding": "Add binding",
        "edit_binding": "Edit binding",
        "community_tool_link": "Design labels for your switches",
        "community_tool_note": "Community tool by Liquidmasl",
        "community_tool_new_window": "opens in a new window",
        "save_short": "Save",
        "discard_changes": "Discard",
        "discard_armed": "Discard?",
        "target_unavailable": "{target} — unavailable",
        "target_missing": "{target} — no longer exists",
        "configured": "Configured",
        "button_actions": "Button actions",
        "multiple_targets": "{count} targets",
        # scroll modes — what a rotation does
        "mode_brightness": "Smooth dimming",
        "mode_color_temp": "Colour temperature",
        "mode_color": "Colour",
        "mode_volume": "Volume",
        "mode_cover_position": "Cover position",
        "mode_cover_tilt": "Cover tilt",
        "mode_temperature": "Temperature",
        "mode_fan_speed": "Fan speed",
        "mode_number": "Value",
        "mode_scenes": "Scenes ({count})",
        # what a rotation changes — the gesture ledger names the quantity, while
        # the channel subtitle above it names the mode, so they must not repeat
        "quantity_brightness": "Brightness",
        "quantity_color_temp": "White temperature",
        "quantity_color": "Colour",
        "quantity_volume": "Volume",
        "quantity_cover_position": "Position",
        "quantity_cover_tilt": "Tilt",
        "quantity_temperature": "Temperature",
        "quantity_fan_speed": "Speed",
        "quantity_number": "Value",
        # wheel card
        "no_activity": "No activity yet",
        "last_on_channel": "last on channel {channel}",
        "last_on_button": "last on button {button}",
        # summary
        "overview_title": "BILRESA devices",
        "summary_connected": "{count} connected",
        "summary_unavailable": "{count} unavailable",
        "summary_unknown": "{count} not reporting",
        "matter_connected": "Matter connected",
        "matter_offline": "Matter offline",
        # banners
        "banner_reload_page": (
            "The integration was updated. Reload this page in your browser "
            "to use the new version of the panel."
        ),
        # Only the 0.6.1 script asks for these two, so whoever sees them has an
        # old page open.
        "detail_channels_intro": (
            "The integration was updated. Reload this page in your browser "
            "to use the new version of the panel."
        ),
        "detail_buttons_intro": (
            "The integration was updated. Reload this page in your browser "
            "to use the new version of the panel."
        ),
        "banner_matter_offline": (
            "Matter is disconnected. The devices below show their last known state."
        ),
        "banner_updates_stopped": "Live updates stopped. This view may be out of date.",
        "banner_target_missing": (
            "Bindings on {count} devices point to entities that no longer exist "
            "in Home Assistant. Open a marked control and choose another target."
        ),
        "banner_target_missing_named": (
            "The binding on channel {channel} of {wheel} points to an entity "
            "that no longer exists in Home Assistant. Open the channel and "
            "choose another target."
        ),
        "banner_target_missing_button_named": (
            "The binding on button {button} of {wheel} points to an entity "
            "that no longer exists in Home Assistant. Open the button and "
            "choose another target."
        ),
        # states
        "empty_title": "No BILRESA devices found",
        "empty_connected": (
            "The integration is connected but has not discovered a device yet."
        ),
        "empty_offline": (
            "Home Assistant is not connected to Matter, so no device can be seen."
        ),
        "error_title": "Cannot reach the integration",
        "retry": "Try again",
        # detail
        "back": "Back to all BILRESA devices",
        "detail_views": "Device detail views",
        "field_step_curve": "Step placement",
        "field_step_curve_help": (
            "If fast scrolling looks like it jumps, especially near the bottom "
            "of the range, switch to perceptual and scroll again. Leave it "
            "linear if the lamp already evens out its own dimming — correcting "
            "twice is worse than not correcting at all."
        ),
        "step_curve_linear": "Linear (default)",
        "step_curve_perceptual": "Perceptual (even to the eye)",
        "channel_off_note": "it does nothing until you switch it back on here.",
        "settings_dial_intro": (
            "Each channel's number entity (1 to 100): turning the wheel moves it "
            "and automations can read it. It does not affect the binding."
        ),
        "settings_dial_title": "Dial",
        "settings_step_help": "In the dial's own units, 1 to 100.",
        "settings_channel_enabled": "Channel {channel} active",
        "settings_step": "Dial change per notch",
        "settings_acceleration": "Dial acceleration",
        "settings_acceleration_help": (
            "Turning faster moves the dial further per notch. 0 % switches it off."
        ),
        "settings_save": "Save dial",
        "settings_saved": "Dial saved",
        "settings_disabled_badge": "Off",
        "settings_error_conflict": (
            "These settings were changed elsewhere. Reopen the device and try again."
        ),
        "settings_error_generic": "The settings could not be saved.",
        "settings_saved_refresh_failed": (
            "Saved, but the stored settings could not be reloaded. What is shown"
            " may differ from what is stored; the next save reloads them first."
        ),
        "tab_channels": "Channels",
        "tab_buttons": "Buttons",
        "tab_live": "Live test",
        "tab_diagnostics": "Diagnostics",
        "detail_area_none": "No area",
        "detail_last_activity": "Last activity",
        "detail_last_channel": "Last active channel",
        "detail_no_last_channel": "No channel observed yet",
        "detail_last_button": "Last active button",
        "detail_no_last_button": "No button observed yet",
        "detail_channels_heading": "Physical position behaviour",
        "channel_external": "Handled outside this panel",
        "channel_external_body": (
            "This is a note only. Automations, scripts and events work as before."
        ),
        "channel_external_switch": "Mark as handled outside this panel",
        "channel_switch_label": "Active",
        "channel_title": "Channel {channel}",
        "channel_binding": "Binding",
        "button_title": "Button {button}",
        "target_none": "No target configured",
        # A wheel's short press falls back to the rotation target when this is
        # left empty, so the placeholder must not claim nothing happens.
        "target_same_as_rotation": "Same as the rotation target",
        # binding editor
        "binding_editor_title": "Edit channel {channel} binding",
        "binding_editor_button_title": "Edit button {button} binding",
        "field_mode": "Mode",
        "field_target": "Target",
        "field_target_help": (
            "Choose several lights to control them together. They all receive "
            "the same value, set by the wheel."
        ),
        "target_rotation_none": ("Nothing: turning does nothing"),
        "target_rotation_none_help": ("Leave empty if you only want the presses."),
        "field_step": "Target change per notch",
        "field_step_help": "How far one notch moves the target.",
        "field_acceleration": "Rotation acceleration",
        "field_acceleration_help": (
            "Turning faster moves the target further per notch. 0 % switches it off."
        ),
        "field_transition_help": (
            "Fast rotation arrives in batches of notches. A larger batch is "
            "spread over up to this long; 0 s turns smoothing off. If a light "
            "ignores the wheel, try 0 s here."
        ),
        "target_empty_is_rotation": "Leave empty to use the rotation target.",
        "scene_add": "Add a scene",
        "scene_add_placeholder": "Add a scene…",
        "scene_move_up": "Move {scene} up",
        "scene_move_down": "Move {scene} down",
        "scene_remove": "Remove {scene}",
        "ledger_then_release": "{hold}; on release: {release}",
        "field_transition": "Smoothing of large jumps",
        "field_first_notch_transition": "Fade of the first notch",
        "field_first_notch_transition_help": (
            "A single notch that starts a scroll is applied at once at 0 s. "
            "A short fade, such as 0.4 s, makes slow turning less steppy."
        ),
        "field_rotate_off_switch": "Switch turned off while turning",
        "field_rotate_off_switch_help": (
            "For example an Adaptive Lighting switch, so that it does not take "
            "your value back. Turn it on again with a button or an automation."
        ),
        "field_saturation_mode": ("Colour saturation"),
        "saturation_keep": ("Keep the light's own"),
        "saturation_fixed": ("Fixed"),
        "field_saturation_mode_help": (
            "After white light the kept saturation is low, so the colours look "
            "pale. A fixed one gives the same colours every time."
        ),
        "field_saturation": ("Saturation"),
        "field_min_brightness": "Minimum brightness",
        "field_max_brightness": "Maximum brightness",
        "field_max_volume": "Maximum volume",
        "field_press_response": "Response",
        "rotation_more": "More rotation settings",
        "gesture_needs_waiting": "Needs the short-press response “{response}”.",
        "gesture_action": "Action",
        "gesture_target": "Target",
        "field_ramp_direction": "Ramp direction",
        "field_scenes": "Scenes",
        "field_scenes_help": (
            "Each short press activates the next scene, in this order."
        ),
        "section_rotation": "Rotation",
        "section_turn_on": ("When a press switches a light on"),
        "turn_on_help": (
            "For the lights that this control toggles or turns on. Turning and "
            "holding never change these values."
        ),
        "field_on_brightness_mode": ("Brightness"),
        "field_on_brightness": ("Brightness"),
        "on_unchanged": ("Unchanged"),
        "on_set": ("Set to a value"),
        "field_on_color_mode": ("Colour"),
        "on_color_mode_color_temp": ("White temperature"),
        "on_color_mode_color": ("Colour"),
        "field_on_kelvin": ("White temperature"),
        "field_on_hue": ("Hue"),
        "field_on_hue_help": ("0 is red, 120 green, 240 blue, 280 purple."),
        "field_on_saturation": ("Saturation"),
        "field_on_transition": ("Fade when switching on"),
        "field_on_transition_help": ("0 s sends none."),
        "click_toggle": "Toggle target",
        "click_on": "Turn target on",
        "click_off": "Turn target off",
        "click_none": "No action",
        "click_scenes": "Cycle scenes",
        "click_scene_on": "Run scene",
        "click_script_on": "Run script",
        "click_script_off": "Stop script",
        "click_script_toggle": "Toggle script",
        "click_play_pause": "Play / pause",
        "click_play": "Play",
        "click_pause": "Pause",
        "click_stop": "Stop",
        "click_next": "Next track",
        "click_previous": "Previous track",
        "click_volume_up": "Volume up",
        "click_volume_down": "Volume down",
        "click_mute_toggle": "Mute / unmute",
        "click_open": "Open",
        "click_close": "Close",
        "click_open_tilt": "Open tilt",
        "click_close_tilt": "Close tilt",
        "click_stop_tilt": "Stop tilt",
        "click_lock": "Lock",
        "click_start": "Start",
        "click_return_home": "Return to dock",
        "click_locate": "Locate",
        "click_press": "Press the button",
        "click_trigger": "Run the automation",
        "click_speed_up": "Speed up",
        "click_speed_down": "Slow down",
        "click_next_option": "Next option",
        "click_previous_option": "Previous option",
        "click_first_option": "First option",
        "click_last_option": "Last option",
        "click_step_up": "Increase",
        "click_step_down": "Decrease",
        "cover_cannot_stop": (
            "This cover cannot stop, so holding the button does not move it."
        ),
        "cover_open_warning": (
            "This button opens a garage door or a gate, with nobody watching."
        ),
        "script_run_help": (
            "Starts the script and tells it which gesture started it, in the "
            "variables gesture, presses, channel, endpoint and device."
        ),
        "script_toggle_help": (
            "Starts the script, or stops it if it is running. A toggle cannot "
            "pass the script any variables."
        ),
        "gesture_hold_effect": "Effect on the target",
        "hold_toggle": "Act on the hold target",
        "hold_ramp": "Ramp or move the target while held",
        "hold_none": "No action",
        "field_ramp_mode": "What the hold changes",
        "ramp_mode_same": "The same as turning",
        "ramp_mode_default_button": "Brightness",
        "field_ramp_interval": "Time between steps",
        "field_ramp_interval_help": "A shorter time changes faster.",
        "field_ramp_notches": "Notches per step",
        "field_ramp_notches_help": (
            "Each step is this many notches of the change per notch."
        ),
        "ramp_direction_alternate": "Alternate up and down",
        "ramp_direction_bounce": ("Turn around at the limits"),
        "ramp_direction_bounce_help": (
            "The hold keeps going: at the maximum it turns down, at the minimum up, "
            "until you let go. It never switches the light off."
        ),
        "ramp_direction_up": "Always up (brighten or open)",
        "ramp_direction_down": "Always down (dim or close)",
        "button_response_instant": "Run on initial press",
        "button_response_fast": "Run after the first short release",
        "button_response_multi_press": "Wait for single/double/triple press",
        "dual_button_response_instant": "Run on initial press",
        "dual_button_response_fast": "Run after the first short release",
        "dual_button_response_multi_press": "Wait for single or double press",
        "save_binding": "Save binding",
        "delete_binding": "Delete binding",
        "keep_binding": "Keep binding",
        "delete_binding_confirm": (
            "Delete this channel binding? The wheel will stop controlling its targets."
        ),
        "delete_button_binding_confirm": (
            "Delete this button binding? The button will stop controlling its targets."
        ),
        "binding_saved": "Binding saved and activated.",
        "binding_validation_failed": "Fix the marked fields and save again.",
        "binding_conflict": (
            "This binding changed elsewhere. The latest saved values are shown; "
            "review them before saving."
        ),
        "binding_save_failed": "Could not save the binding: {error}",
        "binding_delete_failed": "Could not delete the binding: {error}",
        "binding_test_failed": "Could not run the test: {error}",
        "binding_error_unloaded": "The integration is not loaded.",
        "binding_error_wheel_missing": "The device is no longer available.",
        "binding_error_binding_missing": "The binding no longer exists.",
        "binding_error_channel_occupied": (
            "This wheel channel already has another binding."
        ),
        "binding_error_button_occupied": ("This button already has another binding."),
        "binding_error_control_mismatch": (
            "This control does not belong to the selected BILRESA device."
        ),
        "binding_error_control_missing": "This control is no longer available.",
        "binding_error_binding_address_mismatch": (
            "This binding belongs to another control. Reload the panel and try again."
        ),
        "binding_error_gesture_unsupported": (
            "This BILRESA device does not support that gesture."
        ),
        "binding_error_binding_not_configured": (
            "Configure this control before testing it."
        ),
        "validation_invalid_value": "Choose or enter a valid value.",
        "validation_value_required": ("Fill in this value."),
        "validation_target_required": "Choose a target.",
        "validation_rotation_or_press_required": (
            "Choose a target for the rotation, or set up at least one press."
        ),
        "validation_ramp_needs_rotation_target": (
            "A hold ramps the rotation target. Choose one, or another action."
        ),
        "validation_ramp_requires_light": (
            "Ramping needs a light or a cover as the hold target."
        ),
        "validation_ramp_mode_target_mismatch": ("The target cannot change that."),
        "validation_scene_cannot_turn_off": (
            "A scene can only be run, not turned off. "
            "Choose Toggle target or Turn target on."
        ),
        "validation_scenes_required": "Add at least one scene.",
        "validation_action_not_supported": (
            "This target cannot do that. Choose one of the actions listed for it."
        ),
        "validation_actions_required": (
            "Add at least one action to run, or choose another action."
        ),
        "validation_actions_incomplete": "Choose an action for every row.",
        "validation_actions_invalid": (
            "What you typed in the actions is not valid. Correct it or reload."
        ),
        "validation_scenes_replace_short_press": (
            "Cycling scenes replaces the short press, so it cannot run actions."
        ),
        "validation_mode_target_mismatch": (
            "The selected rotation mode cannot control this entity."
        ),
        "validation_multiple_targets_require_light_mode": (
            "Several targets work only for lights in a dimming, colour "
            "temperature or colour mode."
        ),
        "validation_maximum_must_exceed_minimum": (
            "Maximum brightness must be greater than minimum brightness."
        ),
        "validation_fast_response_conflicts_with_multi_press": (
            "Fast release cannot be combined with double or triple press."
        ),
        "validation_instant_response_conflicts_with_multi_press": (
            "Instant response cannot be combined with double or triple press."
        ),
        "validation_instant_response_conflicts_with_hold": (
            "Instant response requires the hold action to be set to No action."
        ),
        "binding_gesture_rotation": "Rotate left / right",
        "binding_gesture_short_press": "Short press",
        "binding_gesture_double_press": "Double press",
        "binding_gesture_triple_press": "Triple press",
        "binding_gesture_hold": "Hold",
        "binding_gesture_release": "Release",
        "action_toggle": "Toggle",
        "action_turn_on": "Turn on",
        "action_turn_off": "Turn off",
        "action_run": "Run",
        "action_stop": "Stop",
        "action_none": "No action",
        "action_run_actions": "Run actions",
        "click_run": "Run actions",
        "hold_run": "Run actions",
        "actions_label": "Actions to run",
        "actions_help": (
            "Written as in an automation. The gesture is passed to them as the "
            "variables gesture, presses, channel, endpoint and device."
        ),
        "actions_loading": "Loading Home Assistant's action editor...",
        "actions_fallback": (
            "Home Assistant's action editor is not available here, so the "
            "actions are edited as a simple list. It is the same data: nothing "
            "is lost."
        ),
        "actions_empty": "No actions yet.",
        "actions_add": "Add an action",
        "actions_remove": "Remove",
        "actions_service": "Action",
        "actions_target_ids": "Entities, separated by commas",
        "actions_data": "Data (JSON)",
        "actions_json": "All actions as JSON",
        "actions_json_invalid": "This is not valid JSON of the expected kind.",
        "actions_choose": "Choose an action",
        "actions_complex": "A more complex action; edit it in the JSON below:",
        "action_cycle_scenes": "Cycle scenes",
        "action_ramp": "Ramp target",
        "action_ramp_alternate": "Ramp up or down",
        "action_ramp_bounce": ("Ramp up and down"),
        "action_ramp_up": "Brighten",
        "action_ramp_down": "Dim",
        "action_stop_ramp": "Stop ramp",
        "action_cover_ramp_alternate": "Open or close while held",
        "action_cover_ramp_up": "Open while held",
        "action_cover_ramp_down": "Close while held",
        "action_stop_cover": "Stop the cover",
        "action_play_pause": "Play / pause",
        "action_play": "Play",
        "action_pause": "Pause",
        "action_next": "Next track",
        "action_previous": "Previous track",
        "action_volume_up": "Volume up",
        "action_volume_down": "Volume down",
        "action_mute_toggle": "Mute / unmute",
        "action_open": "Open",
        "action_close": "Close",
        "action_open_tilt": "Open tilt",
        "action_close_tilt": "Close tilt",
        "action_stop_tilt": "Stop tilt",
        "action_lock": "Lock",
        "action_start": "Start",
        "action_return_home": "Return to dock",
        "action_locate": "Locate",
        "action_press": "Press the button",
        "action_trigger": "Run the automation",
        "action_speed_up": "Speed up",
        "action_speed_down": "Slow down",
        "action_next_option": "Next option",
        "action_previous_option": "Previous option",
        "action_first_option": "First option",
        "action_last_option": "Last option",
        "action_step_up": "Increase",
        "action_step_down": "Decrease",
        "wheel_missing_title": "BILRESA device no longer available",
        "wheel_missing_body": (
            "The device was removed or the integration reloaded. Return to the "
            "overview."
        ),
        # live test
        "live_intro": (
            "Turn or press the wheel. You will see the recognized gesture first "
            "and, for configured channels, the action sent to its target."
        ),
        "live_button_intro": (
            "Press either button. You will see the recognized gesture first and, "
            "for configured buttons, the action sent to its target."
        ),
        "live_result_label": "Action result",
        "live_event_label": "Latest gesture",
        "live_listening": "Listening",
        "live_stopped": "Listening stopped",
        "live_waiting_title": "Waiting for the wheel",
        "live_waiting_body": (
            "Turn or press this wheel. Activity appears only while this view is open."
        ),
        "live_button_waiting_title": "Waiting for a button press",
        "live_button_waiting_body": (
            "Press, double-press or hold either button. Activity appears only while "
            "this view is open."
        ),
        "live_error": (
            "Live activity stopped. Leave and reopen Live test to try again."
        ),
        "result_unavailable": "Gesture recognized",
        "result_unavailable_detail": (
            "No detailed result is available for this event."
        ),
        "result_pending_detail": "Waiting for the configured action to finish.",
        "result_not_configured_channel_detail": ("The gesture reached Home Assistant."),
        "result_not_configured_button_detail": ("The gesture reached Home Assistant."),
        "result_gesture_rotate": "Rotation recognized",
        "result_gesture_press": "Press recognized",
        "result_gesture_double_press": "Double press recognized",
        "result_gesture_triple_press": "Triple press recognized",
        "result_gesture_hold": "Hold recognized",
        "result_gesture_release": "Release recognized",
        "result_gesture_received": "Gesture recognized",
        "dispatch_success": "Action dispatched",
        "dispatch_accepted": "Home Assistant accepted the action",
        "dispatch_pending": "Sending action to Home Assistant",
        "dispatch_skipped": "Binding skipped the action",
        "dispatch_no_action": "This gesture has no action set",
        "dispatch_light_is_off": "The light is off, nothing was sent",
        "dispatch_target_unavailable": "The target is not available",
        "dispatch_invalid_range": "The target reports no usable range",
        "dispatch_not_configured": "This channel does not control anything yet",
        "dispatch_not_configured_button": ("This button does not control anything yet"),
        "dispatch_completed": "Binding action completed",
        "dispatch_received": "Gesture received; waiting for the result",
        "dispatch_failed": "Action not dispatched",
        "dispatch_unknown": "Action status is not available",
        "result_kind_brightness": "Brightness",
        "result_kind_color_temperature": "Colour temperature",
        "result_kind_color": "Colour",
        "result_kind_volume": "Volume",
        "result_kind_position": "Position",
        "result_kind_tilt": "Tilt",
        "result_kind_temperature": "Temperature",
        "result_kind_fan_speed": "Fan speed",
        "result_kind_value": "Value",
        "result_scene": "Scene {position}/{total} · {target}",
        "result_entity_action": "{action} · {target}",
        "result_ramp_stopped": "Hold ramp stopped",
        "result_fast_press_complete": "Single press dispatched immediately",
        "service_toggle": "Toggle",
        "service_turn_on": "Turn on",
        "service_turn_off": "Turn off",
        "service_run": "Run",
        "service_stop": "Stop",
        "source_panel_test": "Triggered from the panel test controls",
        "test_controls_heading": "Test configured actions",
        "test_controls_intro": (
            "These controls run the real binding without a physical wheel. They can "
            "change target entities immediately."
        ),
        "test_controls_button_intro": (
            "These controls run the real binding without pressing the physical "
            "button. They can change target entities immediately."
        ),
        "test_channel": "Test channel {channel}",
        "test_button": "Test button {button}",
        "test_rotate_down": "Rotate left",
        "test_rotate_up": "Rotate right",
        "test_single": "Single press",
        "test_double": "Double press",
        "test_triple": "Triple press",
        "test_hold": "Start hold",
        "test_release": "Release hold",
        "test_no_bindings": "Configure a channel to enable panel tests.",
        "test_no_button_bindings": "Configure a button to enable panel tests.",
        "direction_up": "right",
        "direction_down": "left",
        "gesture_rotate": "Channel {channel} · rotate {direction} · {delta} notches",
        "gesture_rotate_one": "Channel {channel} · rotate {direction} · {delta} notch",
        "gesture_press_single": "Channel {channel} · single press",
        "gesture_press_double": "Channel {channel} · double press",
        "gesture_press_triple": "Channel {channel} · triple press",
        "gesture_hold": "Channel {channel} · hold",
        "gesture_release": "Channel {channel} · release",
        "gesture_unknown": "Channel {channel} · activity received",
        "live_channels_heading": "Channels",
        "gesture_button_press_single": "Button {button} · single press",
        "gesture_button_press_double": "Button {button} · double press",
        "gesture_button_hold": "Button {button} · hold",
        "gesture_button_release": "Button {button} · release",
        "gesture_button_unknown": "Button {button} · activity received",
        "gesture_observed_duration": "{duration} s observed",
        "live_buttons_heading": "Buttons",
        "live_recent": "Latest events",
        "live_recent_note": (
            "Shows what was sent. Whether the device did it, the panel cannot see."
        ),
        "live_setup_channel": "Configure channel {channel}",
        "live_setup_button": "Configure button {button}",
        # diagnostics
        "diagnostics_heading": "Device status",
        "diagnostics_intro": (
            "Read-only status from Home Assistant. Private Matter identifiers are "
            "not shown."
        ),
        "diagnostic_availability": "Device availability",
        "diagnostic_matter": "Matter connection",
        "diagnostic_source": "Event source",
        "diagnostic_link": "Matter device link",
        "diagnostic_linked": "Linked",
        "diagnostic_not_linked": "Not linked",
        "diagnostic_health_ok": "Device is ready",
        "diagnostic_health_attention": "Device needs attention",
        "diagnostic_health_ok_body": ("Matter and live event delivery are connected."),
        "diagnostic_connection_heading": "Connection",
        "diagnostic_activity_heading": "Activity",
        "diagnostic_technical_details": "Technical details",
        "trace_heading": "Rotation trace",
        "trace_intro": (
            "Record rotation on any configured wheel for up to five minutes. A new "
            "recording replaces the previous one. Stop before changing binding "
            "settings."
        ),
        "trace_status": "Recording status",
        "trace_unknown": "Unknown — refresh status",
        "trace_recording": "Recording",
        "trace_idle": "Stopped",
        "trace_rows": "Recorded rows",
        "trace_truncated": (
            "The buffer is full. Older rows were discarded; make a shorter "
            "recording if possible."
        ),
        "trace_start": "Start recording",
        "trace_replace_armed": "Replace recording?",
        "trace_stop": "Stop recording",
        "trace_download": "Download trace",
        "trace_refresh": "Refresh status",
        "trace_error": (
            "The trace request failed. Refresh the status before trying again."
        ),
        "trace_privacy": (
            "The recording stays in your Home Assistant until you download it. The "
            "downloaded JSON file replaces node and entity identifiers with "
            "aliases; review it before sharing. Nothing is uploaded automatically."
        ),
        "diagnostic_contract": "Panel contract",
        "source_core": "Home Assistant Matter client",
        "source_fallback": "Passive WebSocket fallback",
        "source_unloaded": "Integration unloaded",
        "recovery_heading": "Recommended action",
        "recovery_ok": "No recovery action is needed.",
        "recovery_matter": (
            "Check the Matter integration and the Matter Server connection."
        ),
        "recovery_unavailable": (
            "Check the device battery and bring it closer to the Matter network."
        ),
        "recovery_unknown": (
            "Check that the device is present in Home Assistant, then reload the "
            "integration."
        ),
        # a11y
        "menu": "Open Home Assistant sidebar",
    },
    "cs": {
        "connected": "Připojeno",
        "unavailable": "Nedostupné",
        "unknown": "Nehlásí se",
        "not_configured": "Nenastaveno",
        "add_binding": "Přidat propojení",
        "edit_binding": "Upravit propojení",
        "community_tool_link": "Navrhnout štítky pro spínače",
        "community_tool_note": "Komunitní nástroj od Liquidmasl",
        "community_tool_new_window": "otevře se v novém okně",
        "save_short": "Uložit",
        "discard_changes": "Zahodit",
        "discard_armed": "Zahodit?",
        "target_unavailable": "{target} — nedostupné",
        "target_missing": "{target} — už neexistuje",
        "configured": "Nastaveno",
        "button_actions": "Akce tlačítka",
        "multiple_targets": "{count} cíle",
        "mode_brightness": "Plynulé stmívání",
        "mode_color_temp": "Teplota bílé",
        "mode_color": "Barva",
        "mode_volume": "Hlasitost",
        "mode_cover_position": "Poloha krytu",
        "mode_cover_tilt": "Náklon lamel",
        "mode_temperature": "Teplota",
        "mode_fan_speed": "Rychlost ventilátoru",
        "mode_number": "Hodnota",
        "mode_scenes": "Scény ({count})",
        "quantity_brightness": "Jas",
        "quantity_color_temp": "Teplota bílé",
        "quantity_color": "Barva",
        "quantity_volume": "Hlasitost",
        "quantity_cover_position": "Poloha",
        "quantity_cover_tilt": "Náklon",
        "quantity_temperature": "Teplota",
        "quantity_fan_speed": "Otáčky",
        "quantity_number": "Hodnota",
        "no_activity": "Zatím žádná aktivita",
        "last_on_channel": "naposledy na kanálu {channel}",
        "last_on_button": "naposledy na tlačítku {button}",
        "overview_title": "Zařízení BILRESA",
        "summary_connected": "{count} připojeno",
        "summary_unavailable": "{count} nedostupné",
        "summary_unknown": "{count} se nehlásí",
        "matter_connected": "Matter připojen",
        "matter_offline": "Matter odpojen",
        "banner_reload_page": (
            "Integrace byla aktualizována. Obnovte tuto stránku v "
            "prohlížeči, aby se načetla nová verze panelu."
        ),
        "detail_channels_intro": (
            "Integrace byla aktualizována. Obnovte tuto stránku v "
            "prohlížeči, aby se načetla nová verze panelu."
        ),
        "detail_buttons_intro": (
            "Integrace byla aktualizována. Obnovte tuto stránku v "
            "prohlížeči, aby se načetla nová verze panelu."
        ),
        "banner_matter_offline": (
            "Matter je odpojený. Zařízení níže ukazují svůj poslední známý stav."
        ),
        "banner_updates_stopped": (
            "Živé aktualizace se zastavily. Tento pohled může být zastaralý."
        ),
        "banner_target_missing": (
            "Propojení na {count} zařízeních míří na entity, které v Home "
            "Assistantu už neexistují. Otevřete označený ovládací prvek a "
            "vyberte jiný cíl."
        ),
        "banner_target_missing_named": (
            "{wheel}: propojení na kanálu {channel} míří na entitu, která "
            "v Home Assistantu už neexistuje. Otevřete kanál a vyberte jiný cíl."
        ),
        "banner_target_missing_button_named": (
            "{wheel}: propojení na tlačítku {button} míří na entitu, která "
            "v Home Assistantu už neexistuje. Otevřete tlačítko a vyberte "
            "jiný cíl."
        ),
        "empty_title": "Nenalezeno žádné zařízení BILRESA",
        "empty_connected": "Integrace je připojená, ale zatím nenašla žádné zařízení.",
        "empty_offline": (
            "Home Assistant není připojený k Matteru, takže nevidí žádné zařízení."
        ),
        "error_title": "Integrace není dostupná",
        "retry": "Zkusit znovu",
        "back": "Zpět na všechna zařízení BILRESA",
        "detail_views": "Pohledy detailu zařízení",
        "field_step_curve": "Rozložení kroků",
        "field_step_curve_help": (
            "Pokud vám rychlé otáčení skáče, hlavně u spodního konce rozsahu, "
            "přepněte na percepční a zkuste to znovu. Ponechte lineární, pokud "
            "si lampa stmívání vyrovnává sama — korigovat dvakrát je horší než "
            "nekorigovat vůbec."
        ),
        "step_curve_linear": "Lineární (výchozí)",
        "step_curve_perceptual": "Percepční (rovnoměrné pro oko)",
        "channel_off_note": "nic nedělá, dokud ho tady znovu nezapnete.",
        "settings_dial_intro": (
            "Číselná entita každého kanálu (1 až 100): otáčení ji mění a mohou "
            "ji číst automatizace. Na propojení nemá vliv."
        ),
        "settings_dial_title": "Číselník",
        "settings_step_help": "V jednotkách číselníku, 1 až 100.",
        "settings_channel_enabled": "Kanál {channel} aktivní",
        "settings_step": "Změna číselníku na jedno cvaknutí",
        "settings_acceleration": "Zrychlení číselníku",
        "settings_acceleration_help": (
            "Čím rychleji otáčíte, tím větší skok číselníku na jedno "
            "cvaknutí. 0 % znamená vypnuto."
        ),
        "settings_save": "Uložit číselník",
        "settings_saved": "Číselník uložen",
        "settings_disabled_badge": "Vypnuto",
        "settings_error_conflict": (
            "Nastavení mezitím změnil někdo jiný. Otevřete zařízení znovu a "
            "zkuste to ještě jednou."
        ),
        "settings_error_generic": "Nastavení se nepodařilo uložit.",
        "settings_saved_refresh_failed": (
            "Uloženo, ale uložené nastavení se nepodařilo znovu načíst. Zobrazené"
            " hodnoty se mohou lišit od uložených; další uložení je nejdřív načte."
        ),
        "tab_channels": "Kanály",
        "tab_buttons": "Tlačítka",
        "tab_live": "Živý test",
        "tab_diagnostics": "Diagnostika",
        "detail_area_none": "Bez oblasti",
        "detail_last_activity": "Poslední aktivita",
        "detail_last_channel": "Naposledy aktivní kanál",
        "detail_no_last_channel": "Zatím nebyl pozorován žádný kanál",
        "detail_last_button": "Naposledy aktivní tlačítko",
        "detail_no_last_button": "Zatím nebylo pozorováno žádné tlačítko",
        "detail_channels_heading": "Chování fyzických poloh",
        "channel_external": "Ovládáno mimo tento panel",
        "channel_external_body": (
            "Jde pouze o poznámku. Automatizace, skripty a události fungují jako dříve."
        ),
        "channel_external_switch": "Označit jako ovládané mimo tento panel",
        "channel_switch_label": "Aktivní",
        "channel_title": "Kanál {channel}",
        "channel_binding": "Propojení",
        "button_title": "Tlačítko {button}",
        "target_none": "Není nastaven žádný cíl",
        "target_same_as_rotation": "Stejný jako cíl otáčení",
        "binding_editor_title": "Upravit propojení kanálu {channel}",
        "binding_editor_button_title": "Upravit propojení tlačítka {button}",
        "field_mode": "Režim",
        "field_target": "Cíl",
        "field_target_help": (
            "Vyberte více světel a ovládejte je společně. Všechna dostanou "
            "stejnou hodnotu, kterou nastavuje kolečko."
        ),
        "target_rotation_none": ("Nic: otáčení nic nedělá"),
        "target_rotation_none_help": ("Nechte prázdné, pokud chcete jen stisky."),
        "field_step": "Změna cíle na jedno cvaknutí",
        "field_step_help": "O kolik jedno cvaknutí posune cíl.",
        "field_acceleration": "Zrychlení otáčení",
        "field_acceleration_help": (
            "Čím rychleji otáčíte, tím větší změna cíle na jedno cvaknutí. "
            "0 % znamená vypnuto."
        ),
        "field_transition_help": (
            "Rychlé otáčení přichází po dávkách cvaknutí. Větší dávka se "
            "rozloží nejvýše na tuto dobu; 0 s vyhlazení vypne. Pokud světlo na "
            "kolečko nereaguje, zkuste tady 0 s."
        ),
        "target_empty_is_rotation": (
            "Když pole necháte prázdné, použije se cíl otáčení."
        ),
        "scene_add": "Přidat scénu",
        "scene_add_placeholder": "Přidat scénu…",
        "scene_move_up": "Posunout scénu {scene} výš",
        "scene_move_down": "Posunout scénu {scene} níž",
        "scene_remove": "Odebrat scénu {scene}",
        "ledger_then_release": "{hold}; po uvolnění: {release}",
        "field_transition": "Vyhlazení velkých skoků",
        "field_first_notch_transition": "Prolnutí prvního cvaknutí",
        "field_first_notch_transition_help": (
            "Při 0 s se jedno cvaknutí, kterým otáčení začíná, provede hned. "
            "Krátké prolnutí, třeba 0,4 s, zjemní pomalé otáčení."
        ),
        "field_rotate_off_switch": "Přepínač vypnutý při otáčení",
        "field_rotate_off_switch_help": (
            "Například přepínač Adaptive Lighting, aby vám nastavenou hodnotu "
            "nepřepsal. Znovu ho zapnete tlačítkem nebo automatizací."
        ),
        "field_saturation_mode": ("Sytost barvy"),
        "saturation_keep": ("Ponechat sytost světla"),
        "saturation_fixed": ("Pevná"),
        "field_saturation_mode_help": (
            "Po bílém světle je ponechaná sytost nízká a barvy vypadají bledě. "
            "Pevná sytost dá pokaždé stejné barvy."
        ),
        "field_saturation": ("Sytost"),
        "field_min_brightness": "Minimální jas",
        "field_max_brightness": "Maximální jas",
        "field_max_volume": "Maximální hlasitost",
        "field_press_response": "Odezva",
        "rotation_more": "Další nastavení otáčení",
        "gesture_needs_waiting": "Vyžaduje odezvu krátkého stisku „{response}“.",
        "gesture_action": "Akce",
        "gesture_target": "Cíl",
        "field_ramp_direction": "Směr plynulé změny",
        "field_scenes": "Scény",
        "field_scenes_help": (
            "Každý krátký stisk aktivuje další scénu v tomto pořadí."
        ),
        "section_rotation": "Otáčení",
        "section_turn_on": ("Když stisk zapne světlo"),
        "turn_on_help": (
            "Pro světla, která tento ovladač přepíná nebo zapíná. Otáčení ani "
            "podržení tyto hodnoty nemění."
        ),
        "field_on_brightness_mode": ("Jas"),
        "field_on_brightness": ("Jas"),
        "on_unchanged": ("Beze změny"),
        "on_set": ("Nastavit na hodnotu"),
        "field_on_color_mode": ("Barva"),
        "on_color_mode_color_temp": ("Teplota bílé"),
        "on_color_mode_color": ("Barva"),
        "field_on_kelvin": ("Teplota bílé"),
        "field_on_hue": ("Odstín"),
        "field_on_hue_help": ("0 je červená, 120 zelená, 240 modrá, 280 fialová."),
        "field_on_saturation": ("Sytost"),
        "field_on_transition": ("Prolnutí při zapnutí"),
        "field_on_transition_help": ("0 s žádné neposílá."),
        "click_toggle": "Přepnout cíl",
        "click_on": "Zapnout cíl",
        "click_off": "Vypnout cíl",
        "click_none": "Bez akce",
        "click_scenes": "Procházet scény",
        "click_scene_on": "Spustit scénu",
        "click_script_on": "Spustit skript",
        "click_script_off": "Zastavit skript",
        "click_script_toggle": "Přepnout skript",
        "click_play_pause": "Přehrát / pozastavit",
        "click_play": "Přehrát",
        "click_pause": "Pozastavit",
        "click_stop": "Zastavit",
        "click_next": "Další skladba",
        "click_previous": "Předchozí skladba",
        "click_volume_up": "Hlasitěji",
        "click_volume_down": "Tišeji",
        "click_mute_toggle": "Ztlumit / zrušit ztlumení",
        "click_open": "Otevřít",
        "click_close": "Zavřít",
        "click_open_tilt": "Otevřít lamely",
        "click_close_tilt": "Zavřít lamely",
        "click_stop_tilt": "Zastavit lamely",
        "click_lock": "Zamknout",
        "click_start": "Spustit",
        "click_return_home": "Vrátit do stanice",
        "click_locate": "Najít",
        "click_press": "Stisknout tlačítko",
        "click_trigger": "Spustit automatizaci",
        "click_speed_up": "Zrychlit",
        "click_speed_down": "Zpomalit",
        "click_next_option": "Další možnost",
        "click_previous_option": "Předchozí možnost",
        "click_first_option": "První možnost",
        "click_last_option": "Poslední možnost",
        "click_step_up": "Zvýšit",
        "click_step_down": "Snížit",
        "cover_cannot_stop": (
            "Tento cover neumí zastavit, takže ho podržení neposune."
        ),
        "cover_open_warning": (
            "Tímto tlačítkem se otevřou garážová vrata nebo brána,"
            " i když se nikdo nedívá."
        ),
        "script_run_help": (
            "Spustí skript a předá mu, které gesto ho spustilo, v proměnných "
            "gesture, presses, channel, endpoint a device."
        ),
        "script_toggle_help": (
            "Spustí skript, nebo ho zastaví, pokud běží. Přepnutí skriptu "
            "nemůže předat žádné proměnné."
        ),
        "gesture_hold_effect": "Účinek na cíl",
        "hold_toggle": "Provést akci na cíli podržení",
        "hold_ramp": "Při podržení plynule měnit nebo posouvat cíl",
        "hold_none": "Bez akce",
        "field_ramp_mode": "Co podržení mění",
        "ramp_mode_same": "Totéž co otáčení",
        "ramp_mode_default_button": "Jas",
        "field_ramp_interval": "Prodleva mezi kroky",
        "field_ramp_interval_help": "Kratší prodleva mění rychleji.",
        "field_ramp_notches": "Cvaknutí na krok",
        "field_ramp_notches_help": (
            "Každý krok odpovídá tolika cvaknutím změny na jedno cvaknutí."
        ),
        "ramp_direction_alternate": "Střídat směr nahoru a dolů",
        "ramp_direction_bounce": ("Obracet směr na krajích"),
        "ramp_direction_bounce_help": (
            "Podržení pokračuje, dokud nepustíte: na maximu se otočí dolů, na "
            "minimu nahoru. Světlo přitom nikdy nevypne."
        ),
        "ramp_direction_up": "Vždy nahoru (zesílit nebo otevřít)",
        "ramp_direction_down": "Vždy dolů (zeslabit nebo zavřít)",
        "button_response_instant": "Spustit už při prvním stisku",
        "button_response_fast": "Spustit po prvním krátkém uvolnění",
        "button_response_multi_press": "Počkat, jestli nepřijde další stisk",
        "dual_button_response_instant": "Spustit už při prvním stisku",
        "dual_button_response_fast": "Spustit po prvním krátkém uvolnění",
        "dual_button_response_multi_press": "Počkat, jestli nepřijde další stisk",
        "save_binding": "Uložit propojení",
        "delete_binding": "Smazat propojení",
        "keep_binding": "Ponechat propojení",
        "delete_binding_confirm": (
            "Smazat propojení tohoto kanálu? Kolečko přestane ovládat jeho cíle."
        ),
        "delete_button_binding_confirm": (
            "Smazat propojení tohoto tlačítka? Tlačítko přestane ovládat své cíle."
        ),
        "binding_saved": "Propojení bylo uloženo a aktivováno.",
        "binding_validation_failed": "Opravte označená pole a uložte znovu.",
        "binding_conflict": (
            "Propojení bylo mezitím změněno jinde. Zobrazují se nejnovější uložené "
            "hodnoty; před uložením je zkontrolujte."
        ),
        "binding_save_failed": "Propojení se nepodařilo uložit: {error}",
        "binding_delete_failed": "Propojení se nepodařilo smazat: {error}",
        "binding_test_failed": "Test se nepodařilo spustit: {error}",
        "binding_error_unloaded": "Integrace není načtená.",
        "binding_error_wheel_missing": "Zařízení už není dostupné.",
        "binding_error_binding_missing": "Propojení už neexistuje.",
        "binding_error_channel_occupied": ("Tento kanál kolečka už má jiné propojení."),
        "binding_error_button_occupied": "Toto tlačítko už má jiné propojení.",
        "binding_error_control_mismatch": (
            "Tento ovládací prvek nepatří k vybranému zařízení BILRESA."
        ),
        "binding_error_control_missing": "Tento ovládací prvek už není dostupný.",
        "binding_error_binding_address_mismatch": (
            "Toto propojení patří jinému ovládacímu prvku. Obnovte panel a zkuste "
            "to znovu."
        ),
        "binding_error_gesture_unsupported": (
            "Toto zařízení BILRESA dané gesto nepodporuje."
        ),
        "binding_error_binding_not_configured": (
            "Před testem nejdřív nastavte tento ovládací prvek."
        ),
        "validation_invalid_value": "Vyberte nebo zadejte platnou hodnotu.",
        "validation_value_required": ("Vyplňte tuto hodnotu."),
        "validation_target_required": "Vyberte cíl.",
        "validation_rotation_or_press_required": (
            "Vyberte cíl otáčení, nebo nastavte aspoň jeden stisk."
        ),
        "validation_ramp_needs_rotation_target": (
            "Podržení plynule mění cíl otáčení. Vyberte ho, nebo zvolte jinou akci."
        ),
        "validation_ramp_requires_light": (
            "Pro plynulou změnu musí být cílem podržení světlo nebo žaluzie."
        ),
        "validation_ramp_mode_target_mismatch": ("U tohoto cíle to měnit nelze."),
        "validation_scene_cannot_turn_off": (
            "Scénu lze jen spustit, ne vypnout. Zvolte Přepnout cíl nebo Zapnout cíl."
        ),
        "validation_scenes_required": "Přidejte alespoň jednu scénu.",
        "validation_action_not_supported": (
            "Tento cíl to neumí. Zvolte některou z nabízených akcí."
        ),
        "validation_actions_required": (
            "Přidejte alespoň jednu akci ke spuštění, nebo zvolte jinou akci."
        ),
        "validation_actions_incomplete": "Vyberte akci u každého řádku.",
        "validation_actions_invalid": (
            "To, co jste u akcí napsali, není platné. Opravte to, nebo "
            "stránku znovu načtěte."
        ),
        "validation_scenes_replace_short_press": (
            "Procházení scén nahrazuje krátký stisk, takže nemůže spouštět akce."
        ),
        "validation_mode_target_mismatch": (
            "Vybraný režim otáčení nemůže ovládat tuto entitu."
        ),
        "validation_multiple_targets_require_light_mode": (
            "Více cílů lze použít jen pro světla v režimu stmívání, teploty "
            "bílé nebo barvy."
        ),
        "validation_maximum_must_exceed_minimum": (
            "Maximální jas musí být vyšší než minimální jas."
        ),
        "validation_fast_response_conflicts_with_multi_press": (
            "Rychlé uvolnění nelze kombinovat s dvojitým nebo trojitým stiskem."
        ),
        "validation_instant_response_conflicts_with_multi_press": (
            "Okamžitou odezvu nelze kombinovat s dvojitým nebo trojitým stiskem."
        ),
        "validation_instant_response_conflicts_with_hold": (
            "Okamžitá odezva vyžaduje nastavit podržení na Bez akce."
        ),
        "binding_gesture_rotation": "Otočení doleva / doprava",
        "binding_gesture_short_press": "Krátký stisk",
        "binding_gesture_double_press": "Dvojitý stisk",
        "binding_gesture_triple_press": "Trojitý stisk",
        "binding_gesture_hold": "Podržení",
        "binding_gesture_release": "Uvolnění",
        "action_toggle": "Přepnout",
        "action_turn_on": "Zapnout",
        "action_turn_off": "Vypnout",
        "action_run": "Spustit",
        "action_stop": "Zastavit",
        "action_none": "Bez akce",
        "action_run_actions": "Spustit akce",
        "click_run": "Spustit akce",
        "hold_run": "Spustit akce",
        "actions_label": "Akce ke spuštění",
        "actions_help": (
            "Zapisují se jako v automatizaci. Gesto se jim předá v proměnných "
            "gesture, presses, channel, endpoint a device."
        ),
        "actions_loading": "Načítá se editor akcí Home Assistantu...",
        "actions_fallback": (
            "Editor akcí Home Assistantu tu není dostupný, proto se akce "
            "upravují v jednoduchém seznamu. Jsou to stejná data: nic se "
            "neztratí."
        ),
        "actions_empty": "Zatím žádné akce.",
        "actions_add": "Přidat akci",
        "actions_remove": "Odebrat",
        "actions_service": "Akce",
        "actions_target_ids": "Entity oddělené čárkami",
        "actions_data": "Data (JSON)",
        "actions_json": "Všechny akce jako JSON",
        "actions_json_invalid": "Neplatný JSON nebo nesprávný tvar.",
        "actions_choose": "Vyberte akci",
        "actions_complex": "Složitější akce; upravte ji v JSONu níže:",
        "action_cycle_scenes": "Procházet scény",
        "action_ramp": "Plynule měnit cíl",
        "action_ramp_alternate": "Plynule zesílit nebo zeslabit",
        "action_ramp_bounce": ("Plynule zesilovat a zeslabovat"),
        "action_ramp_up": "Zesílit",
        "action_ramp_down": "Zeslabit",
        "action_stop_ramp": "Zastavit změnu",
        "action_cover_ramp_alternate": "Otevírat nebo zavírat při podržení",
        "action_cover_ramp_up": "Otevírat při podržení",
        "action_cover_ramp_down": "Zavírat při podržení",
        "action_stop_cover": "Zastavit žaluzie",
        "action_play_pause": "Přehrát / pozastavit",
        "action_play": "Přehrát",
        "action_pause": "Pozastavit",
        "action_next": "Další skladba",
        "action_previous": "Předchozí skladba",
        "action_volume_up": "Hlasitěji",
        "action_volume_down": "Tišeji",
        "action_mute_toggle": "Ztlumit / zrušit ztlumení",
        "action_open": "Otevřít",
        "action_close": "Zavřít",
        "action_open_tilt": "Otevřít lamely",
        "action_close_tilt": "Zavřít lamely",
        "action_stop_tilt": "Zastavit lamely",
        "action_lock": "Zamknout",
        "action_start": "Spustit",
        "action_return_home": "Vrátit do stanice",
        "action_locate": "Najít",
        "action_press": "Stisknout tlačítko",
        "action_trigger": "Spustit automatizaci",
        "action_speed_up": "Zrychlit",
        "action_speed_down": "Zpomalit",
        "action_next_option": "Další možnost",
        "action_previous_option": "Předchozí možnost",
        "action_first_option": "První možnost",
        "action_last_option": "Poslední možnost",
        "action_step_up": "Zvýšit",
        "action_step_down": "Snížit",
        "wheel_missing_title": "Zařízení BILRESA už není dostupné",
        "wheel_missing_body": (
            "Zařízení bylo odebráno nebo se integrace znovu načetla. Vraťte se na "
            "přehled."
        ),
        "live_intro": (
            "Otočte kolečkem nebo ho stiskněte. Hned uvidíte rozpoznané gesto "
            "a u nastaveného kanálu také akci odeslanou do cíle."
        ),
        "live_button_intro": (
            "Stiskněte jedno z tlačítek. Hned uvidíte rozpoznané gesto a u "
            "nastaveného tlačítka také akci odeslanou do cíle."
        ),
        "live_result_label": "Výsledek akce",
        "live_event_label": "Poslední gesto",
        "live_listening": "Naslouchám",
        "live_stopped": "Naslouchání zastaveno",
        "live_waiting_title": "Čekám na kolečko",
        "live_waiting_body": (
            "Otočte kolečkem nebo ho stiskněte. Aktivita se zobrazuje jen v tomto "
            "pohledu."
        ),
        "live_button_waiting_title": "Čekám na stisk tlačítka",
        "live_button_waiting_body": (
            "Stiskněte, dvakrát stiskněte nebo podržte libovolné tlačítko. Aktivita "
            "se zobrazuje jen v tomto pohledu."
        ),
        "live_error": (
            "Živá aktivita se zastavila. Odejděte z Živého testu a znovu ho otevřete."
        ),
        "result_unavailable": "Gesto rozpoznáno",
        "result_unavailable_detail": (
            "Pro tuto událost nejsou dostupné podrobnosti výsledku."
        ),
        "result_pending_detail": "Čekám na dokončení nastavené akce.",
        "result_not_configured_channel_detail": ("Gesto dorazilo do Home Assistantu."),
        "result_not_configured_button_detail": ("Gesto dorazilo do Home Assistantu."),
        "result_gesture_rotate": "Otočení rozpoznáno",
        "result_gesture_press": "Stisk rozpoznán",
        "result_gesture_double_press": "Dvojitý stisk rozpoznán",
        "result_gesture_triple_press": "Trojitý stisk rozpoznán",
        "result_gesture_hold": "Podržení rozpoznáno",
        "result_gesture_release": "Uvolnění rozpoznáno",
        "result_gesture_received": "Gesto rozpoznáno",
        "dispatch_success": "Akce byla odeslána",
        "dispatch_accepted": "Home Assistant akci přijal",
        "dispatch_pending": "Odesílám akci do Home Assistantu",
        "dispatch_skipped": "Propojení akci přeskočilo",
        "dispatch_no_action": "Toto gesto nemá nastavenou akci",
        "dispatch_light_is_off": "Světlo je zhasnuté, nic se neodeslalo",
        "dispatch_target_unavailable": "Cíl není dostupný",
        "dispatch_invalid_range": "Cíl nehlásí použitelný rozsah",
        "dispatch_not_configured": "Tento kanál zatím nic neovládá",
        "dispatch_not_configured_button": ("Toto tlačítko zatím nic neovládá"),
        "dispatch_completed": "Akce propojení byla dokončena",
        "dispatch_received": "Gesto přijato; čekám na výsledek",
        "dispatch_failed": "Akce nebyla odeslána",
        "dispatch_unknown": "Stav akce není dostupný",
        "result_kind_brightness": "Jas",
        "result_kind_color_temperature": "Teplota barvy",
        "result_kind_color": "Barva",
        "result_kind_volume": "Hlasitost",
        "result_kind_position": "Poloha",
        "result_kind_tilt": "Náklon",
        "result_kind_temperature": "Teplota",
        "result_kind_fan_speed": "Rychlost ventilátoru",
        "result_kind_value": "Hodnota",
        "result_scene": "Scéna {position}/{total} · {target}",
        "result_entity_action": "{action} · {target}",
        "result_ramp_stopped": "Plynulá změna byla zastavena",
        "result_fast_press_complete": ("Jednoduchý stisk byl odeslán okamžitě"),
        "service_toggle": "Přepnout",
        "service_turn_on": "Zapnout",
        "service_turn_off": "Vypnout",
        "service_run": "Spustit",
        "service_stop": "Zastavit",
        "source_panel_test": "Spuštěno testovacími ovladači v panelu",
        "test_controls_heading": "Otestovat nastavené akce",
        "test_controls_intro": (
            "Tyto ovladače spustí skutečné propojení bez fyzického kolečka. "
            "Cílové entity se mohou okamžitě změnit."
        ),
        "test_controls_button_intro": (
            "Tyto ovladače spustí skutečné propojení bez stisku fyzického tlačítka. "
            "Cílové entity se mohou okamžitě změnit."
        ),
        "test_channel": "Test kanálu {channel}",
        "test_button": "Test tlačítka {button}",
        "test_rotate_down": "Otočit doleva",
        "test_rotate_up": "Otočit doprava",
        "test_single": "Jednoduchý stisk",
        "test_double": "Dvojitý stisk",
        "test_triple": "Trojitý stisk",
        "test_hold": "Začít podržení",
        "test_release": "Uvolnit podržení",
        "test_no_bindings": "Pro testování nejdřív nastavte některý kanál.",
        "test_no_button_bindings": ("Pro testování nejdřív nastavte některé tlačítko."),
        "direction_up": "doprava",
        "direction_down": "doleva",
        "gesture_rotate": ("Kanál {channel} · otočení {direction} · {delta} cvaknutí"),
        "gesture_rotate_one": (
            "Kanál {channel} · otočení {direction} · {delta} cvaknutí"
        ),
        "gesture_press_single": "Kanál {channel} · jednoduchý stisk",
        "gesture_press_double": "Kanál {channel} · dvojitý stisk",
        "gesture_press_triple": "Kanál {channel} · trojitý stisk",
        "gesture_hold": "Kanál {channel} · podržení",
        "gesture_release": "Kanál {channel} · uvolnění",
        "gesture_unknown": "Kanál {channel} · přijata aktivita",
        "live_channels_heading": "Kanály",
        "gesture_button_press_single": "Tlačítko {button} · jednoduchý stisk",
        "gesture_button_press_double": "Tlačítko {button} · dvojitý stisk",
        "gesture_button_hold": "Tlačítko {button} · podržení",
        "gesture_button_release": "Tlačítko {button} · uvolnění",
        "gesture_button_unknown": "Tlačítko {button} · přijata aktivita",
        "gesture_observed_duration": "zachyceno {duration} s",
        "live_buttons_heading": "Tlačítka",
        "live_recent": "Poslední události",
        "live_recent_note": (
            "Ukazuje, co se odeslalo. Zda to zařízení provedlo, panel nevidí."
        ),
        "live_setup_channel": "Nastavit kanál {channel}",
        "live_setup_button": "Nastavit tlačítko {button}",
        "diagnostics_heading": "Stav zařízení",
        "diagnostics_intro": (
            "Stav z Home Assistantu pouze pro čtení. Soukromé identifikátory Matter "
            "se nezobrazují."
        ),
        "diagnostic_availability": "Dostupnost zařízení",
        "diagnostic_matter": "Připojení Matter",
        "diagnostic_source": "Zdroj událostí",
        "diagnostic_link": "Propojení se zařízením Matter",
        "diagnostic_linked": "Propojeno",
        "diagnostic_not_linked": "Nepropojeno",
        "diagnostic_health_ok": "Zařízení je připravené",
        "diagnostic_health_attention": "Zařízení vyžaduje pozornost",
        "diagnostic_health_ok_body": (
            "Matter i živé doručování událostí jsou připojené."
        ),
        "diagnostic_connection_heading": "Připojení",
        "diagnostic_activity_heading": "Aktivita",
        "diagnostic_technical_details": "Technické podrobnosti",
        "trace_heading": "Záznam otáčení",
        "trace_intro": (
            "Zaznamenejte otáčení kteréhokoli nastaveného kolečka, nejdéle na pět "
            "minut. Nový záznam nahradí předchozí. Před změnou nastavení propojení "
            "záznam zastavte."
        ),
        "trace_status": "Stav záznamu",
        "trace_unknown": "Neznámý — obnovte stav",
        "trace_recording": "Nahrává se",
        "trace_idle": "Zastaveno",
        "trace_rows": "Zaznamenané řádky",
        "trace_truncated": (
            "Paměť záznamu je plná. Nejstarší řádky byly vyřazeny; pokud to jde, "
            "pořiďte kratší záznam."
        ),
        "trace_start": "Spustit záznam",
        "trace_replace_armed": "Nahradit záznam?",
        "trace_stop": "Zastavit záznam",
        "trace_download": "Stáhnout záznam",
        "trace_refresh": "Obnovit stav",
        "trace_error": "Požadavek na záznam selhal. Před dalším pokusem obnovte stav.",
        "trace_privacy": (
            "Záznam zůstává ve vašem Home Assistantu, dokud jej nestáhnete. "
            "Stažený soubor JSON nahrazuje identifikátory uzlů a entit zástupnými "
            "hodnotami; před sdílením jej zkontrolujte. Nic se neodesílá "
            "automaticky."
        ),
        "diagnostic_contract": "Kontrakt panelu",
        "source_core": "Matter klient Home Assistantu",
        "source_fallback": "Pasivní záložní WebSocket",
        "source_unloaded": "Integrace není načtená",
        "recovery_heading": "Doporučený krok",
        "recovery_ok": "Není potřeba žádný opravný krok.",
        "recovery_matter": (
            "Zkontrolujte integraci Matter a připojení k Matter Serveru."
        ),
        "recovery_unavailable": (
            "Zkontrolujte baterii zařízení a přibližte ho k síti Matter."
        ),
        "recovery_unknown": (
            "Zkontrolujte, že je zařízení v Home Assistantu, a potom integraci znovu "
            "načtěte."
        ),
        "menu": "Otevřít postranní panel Home Assistant",
    },
    "de": {
        "connected": "Verbunden",
        "unavailable": "Nicht verfügbar",
        "unknown": "Keine Rückmeldung",
        "not_configured": "Nicht konfiguriert",
        "add_binding": "Zuweisung hinzufügen",
        "edit_binding": "Zuweisung bearbeiten",
        "community_tool_link": "Beschriftungen für deine Schalter gestalten",
        "community_tool_note": "Community-Werkzeug von Liquidmasl",
        "community_tool_new_window": "öffnet sich in einem neuen Fenster",
        "save_short": "Speichern",
        "discard_changes": "Verwerfen",
        "discard_armed": "Verwerfen?",
        "target_unavailable": "{target} — nicht verfügbar",
        "target_missing": "{target} — existiert nicht mehr",
        "configured": "Konfiguriert",
        "button_actions": "Tastenaktionen",
        "multiple_targets": "{count} Ziele",
        "mode_brightness": "Stufenloses Dimmen",
        "mode_color_temp": "Farbtemperatur",
        "mode_color": "Farbe",
        "mode_volume": "Lautstärke",
        "mode_cover_position": "Abdeckungsposition",
        "mode_cover_tilt": "Lamellenneigung",
        "mode_temperature": "Temperatur",
        "mode_fan_speed": "Lüftergeschwindigkeit",
        "mode_number": "Wert",
        "mode_scenes": "Szenen ({count})",
        "quantity_brightness": "Helligkeit",
        "quantity_color_temp": "Weißtemperatur",
        "quantity_color": "Farbe",
        "quantity_volume": "Lautstärke",
        "quantity_cover_position": "Position",
        "quantity_cover_tilt": "Neigung",
        "quantity_temperature": "Temperatur",
        "quantity_fan_speed": "Geschwindigkeit",
        "quantity_number": "Wert",
        "no_activity": "Noch keine Aktivität",
        "last_on_channel": "zuletzt auf Kanal {channel}",
        "last_on_button": "zuletzt auf Taste {button}",
        "overview_title": "BILRESA-Geräte",
        "summary_connected": "{count} verbunden",
        "summary_unavailable": "{count} nicht verfügbar",
        "summary_unknown": "{count} ohne Rückmeldung",
        "matter_connected": "Matter verbunden",
        "matter_offline": "Matter offline",
        "banner_reload_page": (
            "Die Integration wurde aktualisiert. Lade diese Seite im "
            "Browser neu, um die neue Version des Panels zu verwenden."
        ),
        "detail_channels_intro": (
            "Die Integration wurde aktualisiert. Lade diese Seite im "
            "Browser neu, um die neue Version des Panels zu verwenden."
        ),
        "detail_buttons_intro": (
            "Die Integration wurde aktualisiert. Lade diese Seite im "
            "Browser neu, um die neue Version des Panels zu verwenden."
        ),
        "banner_matter_offline": (
            "Matter ist getrennt. Die folgenden Geräte zeigen ihren letzten "
            "bekannten Zustand."
        ),
        "banner_updates_stopped": (
            "Live-Aktualisierungen gestoppt. Diese Ansicht ist möglicherweise veraltet."
        ),
        "banner_target_missing": (
            "Zuweisungen auf {count} Geräten verweisen auf Entitäten, die in "
            "Home Assistant nicht mehr existieren. Öffne ein markiertes "
            "Bedienelement und wähle ein anderes Ziel."
        ),
        "banner_target_missing_named": (
            "Die Zuweisung auf Kanal {channel} von {wheel} verweist auf eine "
            "Entität, die in Home Assistant nicht mehr existiert. Öffne den "
            "Kanal und wähle ein anderes Ziel."
        ),
        "banner_target_missing_button_named": (
            "Die Zuweisung auf Taste {button} von {wheel} verweist auf eine "
            "Entität, die in Home Assistant nicht mehr existiert. Öffne die "
            "Taste und wähle ein anderes Ziel."
        ),
        "empty_title": "Keine BILRESA-Geräte gefunden",
        "empty_connected": (
            "Die Integration ist verbunden, hat aber noch kein Gerät erkannt."
        ),
        "empty_offline": (
            "Home Assistant ist nicht mit Matter verbunden, daher wird kein "
            "Gerät angezeigt."
        ),
        "error_title": "Integration nicht erreichbar",
        "retry": "Erneut versuchen",
        "back": "Zurück zu allen BILRESA-Geräten",
        "detail_views": "Gerätedetailansichten",
        "field_step_curve": "Schrittverteilung",
        "field_step_curve_help": (
            "Wenn schnelles Drehen sprunghaft wirkt, besonders im unteren "
            "Bereich, wechsle auf wahrnehmungsangepasst und drehe erneut. "
            "Belasse es auf linear, wenn die Lampe das Dimmen bereits selbst "
            "ausgleicht – doppeltes Korrigieren ist schlechter als gar keines."
        ),
        "step_curve_linear": "Linear (Standard)",
        "step_curve_perceptual": "Wahrnehmungsangepasst (gleichmäßig fürs Auge)",
        "channel_off_note": "er tut nichts, bis du ihn hier wieder einschaltest.",
        "settings_dial_intro": (
            "Die Zahlen-Entität jedes Kanals (1 bis 100): Das Drehrad verstellt"
            " sie und Automationen können sie lesen. Auf die Verknüpfung hat "
            "sie keinen Einfluss."
        ),
        "settings_dial_title": "Drehregler",
        "settings_step_help": "In den eigenen Einheiten des Drehreglers, 1 bis 100.",
        "settings_channel_enabled": "Kanal {channel} aktiv",
        "settings_step": "Drehregler-Änderung pro Rasterstufe",
        "settings_acceleration": "Drehregler-Beschleunigung",
        "settings_acceleration_help": (
            "Schnelleres Drehen bewegt den Drehregler pro Rasterstufe weiter. 0"
            " % schaltet dies aus."
        ),
        "settings_save": "Drehregler speichern",
        "settings_saved": "Drehregler gespeichert",
        "settings_disabled_badge": "Aus",
        "settings_error_conflict": (
            "Diese Einstellungen wurden an anderer Stelle geändert. Öffne das "
            "Gerät erneut und versuche es noch einmal."
        ),
        "settings_error_generic": "Die Einstellungen konnten nicht gespeichert werden.",
        "settings_saved_refresh_failed": (
            "Gespeichert, aber die gespeicherten Einstellungen konnten nicht neu"
            " geladen werden. Die Anzeige kann abweichen; beim nächsten Speichern"
            " werden sie zuerst neu geladen."
        ),
        "tab_channels": "Kanäle",
        "tab_buttons": "Tasten",
        "tab_live": "Live-Test",
        "tab_diagnostics": "Diagnose",
        "detail_area_none": "Kein Bereich",
        "detail_last_activity": "Letzte Aktivität",
        "detail_last_channel": "Zuletzt aktiver Kanal",
        "detail_no_last_channel": "Noch kein Kanal erfasst",
        "detail_last_button": "Zuletzt aktive Taste",
        "detail_no_last_button": "Noch keine Taste erfasst",
        "detail_channels_heading": "Verhalten der physischen Positionen",
        "channel_external": "Außerhalb dieses Panels gesteuert",
        "channel_external_body": (
            "Das ist nur ein Hinweis. Automationen, Skripte und Ereignisse "
            "funktionieren wie bisher."
        ),
        "channel_external_switch": "Als außerhalb dieses Panels gesteuert markieren",
        "channel_switch_label": "Aktiv",
        "channel_title": "Kanal {channel}",
        "channel_binding": "Zuweisung",
        "button_title": "Taste {button}",
        "target_none": "Kein Ziel konfiguriert",
        "target_same_as_rotation": "Wie das Dreh-Ziel",
        "binding_editor_title": "Zuweisung für Kanal {channel} bearbeiten",
        "binding_editor_button_title": "Zuweisung für Taste {button} bearbeiten",
        "field_mode": "Modus",
        "field_target": "Ziel",
        "field_target_help": (
            "Wähle mehrere Lampen, um sie gemeinsam zu steuern. Alle erhalten "
            "denselben Wert, den das Drehrad vorgibt."
        ),
        "target_rotation_none": ("Nichts: Drehen bewirkt nichts"),
        "target_rotation_none_help": (
            "Leer lassen, wenn du nur die Tastendrücke brauchst."
        ),
        "field_step": "Zieländerung pro Rasterstufe",
        "field_step_help": "Wie weit eine Rasterstufe das Ziel verändert.",
        "field_acceleration": "Drehbeschleunigung",
        "field_acceleration_help": (
            "Schnelleres Drehen bewegt das Ziel pro Rasterstufe weiter. 0 % "
            "schaltet dies aus."
        ),
        "field_transition_help": (
            "Schnelle Drehungen treffen gebündelt ein. Ein größeres Bündel wird"
            " auf bis zu diese Dauer verteilt; 0 s schaltet die Glättung aus."
            " Reagiert eine Lampe nicht auf das Drehrad, versuche hier 0 s."
        ),
        "target_empty_is_rotation": "Leer lassen, um das Dreh-Ziel zu verwenden.",
        "scene_add": "Szene hinzufügen",
        "scene_add_placeholder": "Szene hinzufügen…",
        "scene_move_up": "{scene} nach oben verschieben",
        "scene_move_down": "{scene} nach unten verschieben",
        "scene_remove": "{scene} entfernen",
        "ledger_then_release": "{hold}; beim Loslassen: {release}",
        "field_transition": "Glättung großer Sprünge",
        "field_first_notch_transition": "Überblendung der ersten Rasterstufe",
        "field_first_notch_transition_help": (
            "Bei 0 s wird eine einzelne Rasterstufe, mit der das Drehen "
            "beginnt, sofort ausgeführt. Eine kurze Überblendung, etwa 0,4 s, "
            "macht langsames Drehen weniger stufig."
        ),
        "field_rotate_off_switch": "Beim Drehen ausgeschalteter Schalter",
        "field_rotate_off_switch_help": (
            "Zum Beispiel ein Adaptive-Lighting-Schalter, damit er deinen Wert "
            "nicht zurücknimmt. Schalte ihn mit einer Taste oder einer "
            "Automation wieder ein."
        ),
        "field_saturation_mode": ("Farbsättigung"),
        "saturation_keep": ("Die der Lampe beibehalten"),
        "saturation_fixed": ("Fest"),
        "field_saturation_mode_help": (
            "Nach weißem Licht ist die beibehaltene Sättigung niedrig, die Farben "
            "wirken blass. Eine feste ergibt jedes Mal dieselben Farben."
        ),
        "field_saturation": ("Sättigung"),
        "field_min_brightness": "Minimale Helligkeit",
        "field_max_brightness": "Maximale Helligkeit",
        "field_max_volume": "Maximale Lautstärke",
        "field_press_response": "Reaktion",
        "rotation_more": "Weitere Dreheinstellungen",
        "gesture_needs_waiting": (
            "Benötigt die Reaktion „{response}“ für kurzes Drücken."
        ),
        "gesture_action": "Aktion",
        "gesture_target": "Ziel",
        "field_ramp_direction": "Richtung der Anpassung",
        "field_scenes": "Szenen",
        "field_scenes_help": (
            "Jedes kurze Drücken aktiviert die nächste Szene in dieser Reihenfolge."
        ),
        "section_rotation": "Drehung",
        "section_turn_on": ("Wenn ein Tastendruck eine Lampe einschaltet"),
        "turn_on_help": (
            "Für die Lampen, die dieses Bedienelement umschaltet oder einschaltet. "
            "Drehen und Halten ändern diese Werte nicht."
        ),
        "field_on_brightness_mode": ("Helligkeit"),
        "field_on_brightness": ("Helligkeit"),
        "on_unchanged": ("Unverändert"),
        "on_set": ("Auf einen Wert setzen"),
        "field_on_color_mode": ("Farbe"),
        "on_color_mode_color_temp": ("Farbtemperatur"),
        "on_color_mode_color": ("Farbe"),
        "field_on_kelvin": ("Farbtemperatur"),
        "field_on_hue": ("Farbton"),
        "field_on_hue_help": ("0 ist Rot, 120 Grün, 240 Blau, 280 Violett."),
        "field_on_saturation": ("Sättigung"),
        "field_on_transition": ("Überblendung beim Einschalten"),
        "field_on_transition_help": ("0 s sendet keine."),
        "click_toggle": "Ziel umschalten",
        "click_on": "Ziel einschalten",
        "click_off": "Ziel ausschalten",
        "click_none": "Keine Aktion",
        "click_scenes": "Szenen durchschalten",
        "click_scene_on": "Szene ausführen",
        "click_script_on": "Skript ausführen",
        "click_script_off": "Skript stoppen",
        "click_script_toggle": "Skript umschalten",
        "click_play_pause": "Wiedergabe / Pause",
        "click_play": "Wiedergabe",
        "click_pause": "Pause",
        "click_stop": "Stopp",
        "click_next": "Nächster Titel",
        "click_previous": "Vorheriger Titel",
        "click_volume_up": "Lauter",
        "click_volume_down": "Leiser",
        "click_mute_toggle": "Stumm / laut",
        "click_open": "Öffnen",
        "click_close": "Schließen",
        "click_open_tilt": "Lamellen öffnen",
        "click_close_tilt": "Lamellen schließen",
        "click_stop_tilt": "Lamellen stoppen",
        "click_lock": "Verriegeln",
        "click_start": "Starten",
        "click_return_home": "Zur Basis zurückkehren",
        "click_locate": "Orten",
        "click_press": "Taste drücken",
        "click_trigger": "Automation ausführen",
        "click_speed_up": "Schneller",
        "click_speed_down": "Langsamer",
        "click_next_option": "Nächste Option",
        "click_previous_option": "Vorherige Option",
        "click_first_option": "Erste Option",
        "click_last_option": "Letzte Option",
        "click_step_up": "Erhöhen",
        "click_step_down": "Verringern",
        "cover_cannot_stop": (
            "Diese Abdeckung kann nicht anhalten, daher bewegt sie das "
            "Gedrückthalten nicht."
        ),
        "cover_open_warning": (
            "Diese Taste öffnet ein Garagentor oder ein Tor, ohne dass jemand hinsieht."
        ),
        "script_run_help": (
            "Startet das Skript und teilt ihm mit, welche Geste es gestartet "
            "hat, in den Variablen gesture, presses, channel, endpoint und "
            "device."
        ),
        "script_toggle_help": (
            "Startet das Skript oder stoppt es, wenn es läuft. Ein Umschalten "
            "kann dem Skript keine Variablen übergeben."
        ),
        "gesture_hold_effect": "Wirkung auf das Ziel",
        "hold_toggle": "Auf das Ziel des Gedrückthaltens wirken",
        "hold_ramp": "Ziel stufenlos anpassen oder bewegen, solange gedrückt",
        "hold_none": "Keine Aktion",
        "field_ramp_mode": "Was das Gedrückthalten ändert",
        "ramp_mode_same": "Dasselbe wie beim Drehen",
        "ramp_mode_default_button": "Helligkeit",
        "field_ramp_interval": "Zeit zwischen den Schritten",
        "field_ramp_interval_help": "Eine kürzere Zeit ändert schneller.",
        "field_ramp_notches": "Rasterstufen pro Schritt",
        "field_ramp_notches_help": (
            "Jeder Schritt entspricht so vielen Rasterstufen der Änderung pro "
            "Rasterstufe."
        ),
        "ramp_direction_alternate": "Abwechselnd hoch und runter",
        "ramp_direction_bounce": ("An den Grenzen umkehren"),
        "ramp_direction_bounce_help": (
            "Das Gedrückthalten läuft weiter, bis du loslässt: Am Maximum geht es "
            "abwärts, am Minimum aufwärts. Die Lampe geht dabei nie aus."
        ),
        "ramp_direction_up": "Immer aufwärts (heller oder öffnen)",
        "ramp_direction_down": "Immer abwärts (dunkler oder schließen)",
        "button_response_instant": "Beim ersten Drücken ausführen",
        "button_response_fast": "Nach dem ersten kurzen Loslassen ausführen",
        "button_response_multi_press": "Auf weiteres Drücken warten",
        "dual_button_response_instant": "Beim ersten Drücken ausführen",
        "dual_button_response_fast": "Nach dem ersten kurzen Loslassen ausführen",
        "dual_button_response_multi_press": "Auf weiteres Drücken warten",
        "save_binding": "Zuweisung speichern",
        "delete_binding": "Zuweisung löschen",
        "keep_binding": "Zuweisung behalten",
        "delete_binding_confirm": (
            "Diese Kanalzuweisung löschen? Das Rad steuert die zugehörigen "
            "Ziele dann nicht mehr."
        ),
        "delete_button_binding_confirm": (
            "Diese Tastenzuweisung löschen? Die Taste steuert die zugehörigen "
            "Ziele dann nicht mehr."
        ),
        "binding_saved": "Zuweisung gespeichert und aktiviert.",
        "binding_validation_failed": (
            "Behebe die markierten Felder und speichere erneut."
        ),
        "binding_conflict": (
            "Diese Zuweisung wurde an anderer Stelle geändert. Die zuletzt "
            "gespeicherten Werte werden angezeigt; prüfe sie vor dem Speichern."
        ),
        "binding_save_failed": "Zuweisung konnte nicht gespeichert werden: {error}",
        "binding_delete_failed": "Zuweisung konnte nicht gelöscht werden: {error}",
        "binding_test_failed": "Test konnte nicht ausgeführt werden: {error}",
        "binding_error_unloaded": "Die Integration ist nicht geladen.",
        "binding_error_wheel_missing": "Das Gerät ist nicht mehr verfügbar.",
        "binding_error_binding_missing": "Die Zuweisung existiert nicht mehr.",
        "binding_error_channel_occupied": (
            "Dieser Radkanal hat bereits eine andere Zuweisung."
        ),
        "binding_error_button_occupied": (
            "Diese Taste hat bereits eine andere Zuweisung."
        ),
        "binding_error_control_mismatch": (
            "Dieses Bedienelement gehört nicht zum ausgewählten BILRESA-Gerät."
        ),
        "binding_error_control_missing": (
            "Dieses Bedienelement ist nicht mehr verfügbar."
        ),
        "binding_error_binding_address_mismatch": (
            "Diese Zuweisung gehört zu einem anderen Bedienelement. Lade das "
            "Panel neu und versuche es erneut."
        ),
        "binding_error_gesture_unsupported": (
            "Dieses BILRESA-Gerät unterstützt diese Geste nicht."
        ),
        "binding_error_binding_not_configured": (
            "Konfiguriere dieses Bedienelement, bevor du es testest."
        ),
        "validation_invalid_value": "Wähle oder gib einen gültigen Wert ein.",
        "validation_value_required": ("Gib diesen Wert ein."),
        "validation_target_required": "Wähle ein Ziel.",
        "validation_rotation_or_press_required": (
            "Wähle ein Ziel für die Drehung oder richte mindestens einen "
            "Tastendruck ein."
        ),
        "validation_ramp_needs_rotation_target": (
            "Das Gedrückthalten passt das Ziel der Drehung an. Wähle "
            "eines oder eine andere Aktion."
        ),
        "validation_ramp_requires_light": (
            "Stufenloses Anpassen braucht eine Lampe oder eine Abdeckung als "
            "Ziel des Gedrückthaltens."
        ),
        "validation_ramp_mode_target_mismatch": "Das Ziel kann das nicht ändern.",
        "validation_scene_cannot_turn_off": (
            "Eine Szene kann nur ausgeführt, nicht ausgeschaltet werden. Wähle "
            "„Ziel umschalten“ oder „Ziel einschalten“."
        ),
        "validation_scenes_required": "Füge mindestens eine Szene hinzu.",
        "validation_action_not_supported": (
            "Dieses Ziel kann das nicht. Wähle eine der dafür angebotenen Aktionen."
        ),
        "validation_actions_required": (
            "Füge mindestens eine auszuführende Aktion hinzu oder wähle eine "
            "andere Aktion."
        ),
        "validation_actions_incomplete": "Wähle für jede Zeile eine Aktion.",
        "validation_actions_invalid": (
            "Was du in den Aktionen eingegeben hast, ist ungültig. Korrigiere "
            "es oder lade neu."
        ),
        "validation_scenes_replace_short_press": (
            "Das Durchschalten von Szenen ersetzt das kurze Drücken, daher kann"
            " es keine Aktionen ausführen."
        ),
        "validation_mode_target_mismatch": (
            "Der ausgewählte Drehmodus kann diese Entität nicht steuern."
        ),
        "validation_multiple_targets_require_light_mode": (
            "Mehrere Ziele gibt es nur für Lampen im Modus Dimmen, "
            "Farbtemperatur oder Farbe."
        ),
        "validation_maximum_must_exceed_minimum": (
            "Die maximale Helligkeit muss größer als die minimale Helligkeit sein."
        ),
        "validation_fast_response_conflicts_with_multi_press": (
            "Schnelles Loslassen kann nicht mit Doppel- oder Dreifachdruck "
            "kombiniert werden."
        ),
        "validation_instant_response_conflicts_with_multi_press": (
            "Sofortige Reaktion kann nicht mit Doppel- oder Dreifachdruck "
            "kombiniert werden."
        ),
        "validation_instant_response_conflicts_with_hold": (
            "Für die sofortige Reaktion muss die Halteaktion auf „Keine Aktion“"
            " gesetzt sein."
        ),
        "binding_gesture_rotation": "Nach links / rechts drehen",
        "binding_gesture_short_press": "Kurzes Drücken",
        "binding_gesture_double_press": "Doppeltes Drücken",
        "binding_gesture_triple_press": "Dreifaches Drücken",
        "binding_gesture_hold": "Gedrückthalten",
        "binding_gesture_release": "Loslassen",
        "action_toggle": "Umschalten",
        "action_turn_on": "Einschalten",
        "action_turn_off": "Ausschalten",
        "action_run": "Ausführen",
        "action_stop": "Stoppen",
        "action_none": "Keine Aktion",
        "action_run_actions": "Aktionen ausführen",
        "click_run": "Aktionen ausführen",
        "hold_run": "Aktionen ausführen",
        "actions_label": "Auszuführende Aktionen",
        "actions_help": (
            "Geschrieben wie in einer Automation. Die Geste wird ihnen in den "
            "Variablen gesture, presses, channel, endpoint und device "
            "übergeben."
        ),
        "actions_loading": "Der Aktionseditor von Home Assistant wird geladen...",
        "actions_fallback": (
            "Der Aktionseditor von Home Assistant ist hier nicht verfügbar, "
            "daher werden die Aktionen als einfache Liste bearbeitet. Es sind "
            "dieselben Daten: Nichts geht verloren."
        ),
        "actions_empty": "Noch keine Aktionen.",
        "actions_add": "Aktion hinzufügen",
        "actions_remove": "Entfernen",
        "actions_service": "Aktion",
        "actions_target_ids": "Entitäten, durch Kommas getrennt",
        "actions_data": "Daten (JSON)",
        "actions_json": "Alle Aktionen als JSON",
        "actions_json_invalid": "Das ist kein gültiges JSON der erwarteten Art.",
        "actions_choose": "Wähle eine Aktion",
        "actions_complex": "Eine komplexere Aktion; bearbeite sie im JSON unten:",
        "action_cycle_scenes": "Szenen durchschalten",
        "action_ramp": "Ziel stufenlos anpassen",
        "action_ramp_alternate": "Hoch- oder runterregeln",
        "action_ramp_bounce": ("Hoch- und runterregeln"),
        "action_ramp_up": "Heller stellen",
        "action_ramp_down": "Dunkler stellen",
        "action_stop_ramp": "Anpassung stoppen",
        "action_cover_ramp_alternate": "Öffnen oder schließen, solange gedrückt",
        "action_cover_ramp_up": "Öffnen, solange gedrückt",
        "action_cover_ramp_down": "Schließen, solange gedrückt",
        "action_stop_cover": "Abdeckung anhalten",
        "action_play_pause": "Wiedergabe / Pause",
        "action_play": "Wiedergabe",
        "action_pause": "Pause",
        "action_next": "Nächster Titel",
        "action_previous": "Vorheriger Titel",
        "action_volume_up": "Lauter",
        "action_volume_down": "Leiser",
        "action_mute_toggle": "Stumm / laut",
        "action_open": "Öffnen",
        "action_close": "Schließen",
        "action_open_tilt": "Lamellen öffnen",
        "action_close_tilt": "Lamellen schließen",
        "action_stop_tilt": "Lamellen stoppen",
        "action_lock": "Verriegeln",
        "action_start": "Starten",
        "action_return_home": "Zur Basis zurückkehren",
        "action_locate": "Orten",
        "action_press": "Taste drücken",
        "action_trigger": "Automation ausführen",
        "action_speed_up": "Schneller",
        "action_speed_down": "Langsamer",
        "action_next_option": "Nächste Option",
        "action_previous_option": "Vorherige Option",
        "action_first_option": "Erste Option",
        "action_last_option": "Letzte Option",
        "action_step_up": "Erhöhen",
        "action_step_down": "Verringern",
        "wheel_missing_title": "BILRESA-Gerät nicht mehr verfügbar",
        "wheel_missing_body": (
            "Das Gerät wurde entfernt oder die Integration neu geladen. Kehre "
            "zur Übersicht zurück."
        ),
        "live_intro": (
            "Drehe oder drücke das Rad. Zuerst wird die erkannte Geste "
            "angezeigt und bei konfigurierten Kanälen die an das Ziel gesendete"
            " Aktion."
        ),
        "live_button_intro": (
            "Drücke eine der beiden Tasten. Zuerst wird die erkannte Geste "
            "angezeigt und bei konfigurierten Tasten die an das Ziel gesendete "
            "Aktion."
        ),
        "live_result_label": "Aktionsergebnis",
        "live_event_label": "Letzte Geste",
        "live_listening": "Empfängt",
        "live_stopped": "Empfang gestoppt",
        "live_waiting_title": "Warte auf das Rad",
        "live_waiting_body": (
            "Drehe oder drücke dieses Rad. Aktivitäten werden nur angezeigt, "
            "solange diese Ansicht geöffnet ist."
        ),
        "live_button_waiting_title": "Warte auf Tastendruck",
        "live_button_waiting_body": (
            "Drücke eine Taste einfach, doppelt oder halte sie gedrückt. "
            "Aktivitäten werden nur angezeigt, solange diese Ansicht geöffnet "
            "ist."
        ),
        "live_error": (
            "Live-Aktivität gestoppt. Verlasse den Live-Test und öffne ihn "
            "erneut, um es noch einmal zu versuchen."
        ),
        "result_unavailable": "Geste erkannt",
        "result_unavailable_detail": (
            "Für dieses Ereignis ist kein detailliertes Ergebnis verfügbar."
        ),
        "result_pending_detail": "Warte auf Abschluss der konfigurierten Aktion.",
        "result_not_configured_channel_detail": (
            "Die Geste hat Home Assistant erreicht."
        ),
        "result_not_configured_button_detail": "Die Geste hat Home Assistant erreicht.",
        "result_gesture_rotate": "Drehung erkannt",
        "result_gesture_press": "Drücken erkannt",
        "result_gesture_double_press": "Doppeltes Drücken erkannt",
        "result_gesture_triple_press": "Dreifaches Drücken erkannt",
        "result_gesture_hold": "Gedrückthalten erkannt",
        "result_gesture_release": "Loslassen erkannt",
        "result_gesture_received": "Geste erkannt",
        "dispatch_success": "Aktion gesendet",
        "dispatch_accepted": "Home Assistant hat die Aktion angenommen",
        "dispatch_pending": "Aktion wird an Home Assistant gesendet",
        "dispatch_skipped": "Zuweisung hat die Aktion übersprungen",
        "dispatch_no_action": "Für diese Geste ist keine Aktion eingestellt",
        "dispatch_light_is_off": "Die Lampe ist aus, nichts wurde gesendet",
        "dispatch_target_unavailable": "Das Ziel ist nicht verfügbar",
        "dispatch_invalid_range": "Das Ziel meldet keinen gültigen Bereich",
        "dispatch_not_configured": "Dieser Kanal steuert noch nichts",
        "dispatch_not_configured_button": "Diese Taste steuert noch nichts",
        "dispatch_completed": "Zuweisungsaktion abgeschlossen",
        "dispatch_received": "Geste empfangen; warte auf Ergebnis",
        "dispatch_failed": "Aktion nicht gesendet",
        "dispatch_unknown": "Aktionsstatus nicht verfügbar",
        "result_kind_brightness": "Helligkeit",
        "result_kind_color_temperature": "Farbtemperatur",
        "result_kind_color": "Farbe",
        "result_kind_volume": "Lautstärke",
        "result_kind_position": "Position",
        "result_kind_tilt": "Neigung",
        "result_kind_temperature": "Temperatur",
        "result_kind_fan_speed": "Lüftergeschwindigkeit",
        "result_kind_value": "Wert",
        "result_scene": "Szene {position}/{total} · {target}",
        "result_entity_action": "{action} · {target}",
        "result_ramp_stopped": "Anpassung beim Halten gestoppt",
        "result_fast_press_complete": "Einfachdruck sofort gesendet",
        "service_toggle": "Umschalten",
        "service_turn_on": "Einschalten",
        "service_turn_off": "Ausschalten",
        "service_run": "Ausführen",
        "service_stop": "Stoppen",
        "source_panel_test": "Über die Panel-Teststeuerung ausgelöst",
        "test_controls_heading": "Konfigurierte Aktionen testen",
        "test_controls_intro": (
            "Diese Steuerelemente führen die echte Zuweisung ohne physisches "
            "Rad aus. Sie können Ziel-Entitäten sofort verändern."
        ),
        "test_controls_button_intro": (
            "Diese Steuerelemente führen die echte Zuweisung ohne Drücken der "
            "physischen Taste aus. Sie können Ziel-Entitäten sofort verändern."
        ),
        "test_channel": "Kanal {channel} testen",
        "test_button": "Taste {button} testen",
        "test_rotate_down": "Nach links drehen",
        "test_rotate_up": "Nach rechts drehen",
        "test_single": "Einfach drücken",
        "test_double": "Doppelt drücken",
        "test_triple": "Dreifach drücken",
        "test_hold": "Halten starten",
        "test_release": "Halten loslassen",
        "test_no_bindings": "Konfiguriere einen Kanal, um Panel-Tests zu aktivieren.",
        "test_no_button_bindings": (
            "Konfiguriere eine Taste, um Panel-Tests zu aktivieren."
        ),
        "direction_up": "nach rechts",
        "direction_down": "nach links",
        "gesture_rotate": (
            "Kanal {channel} · {direction} drehen · {delta} Rasterstufen"
        ),
        "gesture_rotate_one": (
            "Kanal {channel} · {direction} drehen · {delta} Rasterstufe"
        ),
        "gesture_press_single": "Kanal {channel} · Einfachdruck",
        "gesture_press_double": "Kanal {channel} · Doppeldruck",
        "gesture_press_triple": "Kanal {channel} · Dreifachdruck",
        "gesture_hold": "Kanal {channel} · Halten",
        "gesture_release": "Kanal {channel} · Loslassen",
        "gesture_unknown": "Kanal {channel} · Aktivität empfangen",
        "live_channels_heading": "Kanäle",
        "gesture_button_press_single": "Taste {button} · Einfachdruck",
        "gesture_button_press_double": "Taste {button} · Doppeldruck",
        "gesture_button_hold": "Taste {button} · Halten",
        "gesture_button_release": "Taste {button} · Loslassen",
        "gesture_button_unknown": "Taste {button} · Aktivität empfangen",
        "gesture_observed_duration": "{duration} s erfasst",
        "live_buttons_heading": "Tasten",
        "live_recent": "Letzte Ereignisse",
        "live_recent_note": (
            "Zeigt, was gesendet wurde. Ob das Gerät es ausgeführt hat, sieht das "
            "Panel nicht."
        ),
        "live_setup_channel": "Kanal {channel} konfigurieren",
        "live_setup_button": "Taste {button} konfigurieren",
        "diagnostics_heading": "Gerätestatus",
        "diagnostics_intro": (
            "Schreibgeschützter Status aus Home Assistant. Private "
            "Matter-Kennungen werden nicht angezeigt."
        ),
        "diagnostic_availability": "Geräteverfügbarkeit",
        "diagnostic_matter": "Matter-Verbindung",
        "diagnostic_source": "Ereignisquelle",
        "diagnostic_link": "Matter-Geräteverknüpfung",
        "diagnostic_linked": "Verknüpft",
        "diagnostic_not_linked": "Nicht verknüpft",
        "diagnostic_health_ok": "Gerät ist bereit",
        "diagnostic_health_attention": "Gerät erfordert Aufmerksamkeit",
        "diagnostic_health_ok_body": (
            "Matter und Live-Ereignisübertragung sind verbunden."
        ),
        "diagnostic_connection_heading": "Verbindung",
        "diagnostic_activity_heading": "Aktivität",
        "diagnostic_technical_details": "Technische Details",
        "trace_heading": "Drehaufzeichnung",
        "trace_intro": (
            "Zeichne die Drehbewegungen eines beliebigen eingerichteten Drehrads "
            "bis zu fünf Minuten auf. Eine neue Aufzeichnung ersetzt die vorherige. "
            "Beende sie vor Änderungen der Zuordnung."
        ),
        "trace_status": "Aufzeichnungsstatus",
        "trace_unknown": "Unbekannt — Status aktualisieren",
        "trace_recording": "Aufzeichnung läuft",
        "trace_idle": "Beendet",
        "trace_rows": "Aufgezeichnete Zeilen",
        "trace_truncated": (
            "Der Puffer ist voll. Ältere Zeilen wurden verworfen; erstelle "
            "möglichst eine kürzere Aufzeichnung."
        ),
        "trace_start": "Aufzeichnung starten",
        "trace_replace_armed": "Aufzeichnung ersetzen?",
        "trace_stop": "Aufzeichnung beenden",
        "trace_download": "Aufzeichnung herunterladen",
        "trace_refresh": "Status aktualisieren",
        "trace_error": (
            "Die Anfrage ist fehlgeschlagen. Aktualisiere den Status vor einem "
            "erneuten Versuch."
        ),
        "trace_privacy": (
            "Die Aufzeichnung bleibt in deinem Home Assistant, bis du sie "
            "herunterlädst. Die heruntergeladene JSON-Datei ersetzt Knoten- und "
            "Entitätskennungen durch Platzhalter; prüfe sie vor dem Teilen. Es "
            "wird nichts automatisch hochgeladen."
        ),
        "diagnostic_contract": "Panel-Vertrag",
        "source_core": "Home Assistant Matter-Client",
        "source_fallback": "Passiver WebSocket-Fallback",
        "source_unloaded": "Integration entladen",
        "recovery_heading": "Empfohlene Maßnahme",
        "recovery_ok": "Es ist keine Wiederherstellungsmaßnahme erforderlich.",
        "recovery_matter": (
            "Prüfe die Matter-Integration und die Verbindung zum Matter-Server."
        ),
        "recovery_unavailable": (
            "Prüfe die Batterie des Geräts und bringe es näher an das Matter-Netzwerk."
        ),
        "recovery_unknown": (
            "Prüfe, ob das Gerät in Home Assistant vorhanden ist, und lade die "
            "Integration dann neu."
        ),
        "menu": "Home Assistant-Seitenleiste öffnen",
    },
}


def resolve_language(language: str | None) -> str:
    """Pick the closest language we speak.

    `hass.config.language` can be a regional tag such as `en-GB`; match on the
    base tag before giving up, so a British install does not silently fall back
    when English exists.
    """
    if not language:
        return DEFAULT_LANGUAGE
    if language in STRINGS:
        return language
    base = language.split("-", 1)[0].lower()
    return base if base in STRINGS else DEFAULT_LANGUAGE


def panel_strings(language: str | None) -> dict[str, str]:
    """Every string the frontend renders, in the instance's language."""
    return dict(STRINGS[resolve_language(language)])


def localize(language: str | None, key: str, **placeholders: Any) -> str:
    """One string, with its placeholders filled.

    Falls back to English for a key missing from another language rather than
    rendering the raw key at a user. The alignment test should make that
    unreachable, but a user seeing `mode_brightness` is worse than a user seeing
    English.
    """
    resolved = resolve_language(language)
    template = STRINGS[resolved].get(key) or STRINGS[DEFAULT_LANGUAGE].get(key, key)
    try:
        return template.format(**placeholders)
    except (KeyError, IndexError):
        return template
