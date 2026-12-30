"""The ledger of what the lab does not test yet, and why.

Every entry is one feature id of ``catalog`` plus the reason and the planned
work. ``test_catalog.py`` keeps this honest:

* a feature that is neither covered by a test (``@covers``) nor listed here
  fails the build, so nothing new can slip in unnoticed;
* an entry that is no longer an uncovered feature fails too, so the ledger
  shrinks as the lab grows and cannot keep a gap nobody has.

Ids are written out one by one on purpose, never as patterns and never made
from the production code: either would accept every new feature as a gap.

The planned work names (LAB-01a ... d) are the packages of the lab plan: 01a
colour, 01b cover/fan/unavailable, 01c press verbs, scenes and response modes,
01d acceleration and soak. "OUT OF SCOPE" is for what is not runtime behaviour
of the wheel or the button and is tested elsewhere.
"""

from __future__ import annotations

NEEDS_SCRIPT_SPY = (
    "LAB-01c: a press that runs an action sequence needs a recording stand-in"
    " for scripts; the lab refuses to run user actions (test_safety)"
)
PRESS_VERBS = "LAB-01c: the verb of this kind of entity is not exercised yet"

GAPS: dict[str, str] = {
    # -- settings ------------------------------------------------------------
    "conf:channel_external": (
        "OUT OF SCOPE: a note the panel shows, no runtime behaviour; tests/"
    ),
    "conf:first_notch_transition": (
        "LAB-01d (deferred): runtime behaviour the lab does not exercise yet"
        " (the first-notch transition); unit tested in tests/test_binding.py"
    ),
    "conf:rotate_off_switch": (
        "LAB-01d (deferred): runtime behaviour the lab does not exercise yet"
        " (the Adaptive Lighting switch-off before a rotation);"
        " unit tested in tests/test_binding.py"
    ),
    "mode:cover_tilt": (
        "LAB-01b (deferred): runtime behaviour the lab does not exercise yet"
        " (the lab cover has no tilt model); unit tested in tests/test_binding.py"
    ),
    "conf:ramp_interval": (
        "LAB-01c (deferred): runtime behaviour the lab does not exercise yet"
        " (the hold ramp step interval); unit tested in tests/test_binding.py"
    ),
    "conf:ramp_notches": (
        "LAB-01c (deferred): runtime behaviour the lab does not exercise yet"
        " (the hold ramp step size); unit tested in tests/test_binding.py"
    ),
    "conf:ramp_mode": (
        "LAB-01b (deferred): runtime behaviour the lab does not exercise yet"
        " (the cover/tilt ramp mode); unit tested in tests/test_binding.py"
    ),
    "conf:saturation": (
        "LAB-01b (deferred): runtime behaviour the lab does not exercise yet"
        " (the lab light has no colour model); unit tested in tests/test_binding.py"
    ),
    "conf:on_brightness": (
        "LAB-01c (deferred): runtime behaviour the lab does not exercise yet"
        " (values of a press that switches on); unit tested in tests/test_turn_on.py"
    ),
    "conf:on_color_mode": (
        "LAB-01c (deferred): runtime behaviour the lab does not exercise yet"
        " (values of a press that switches on); unit tested in tests/test_turn_on.py"
    ),
    "conf:on_kelvin": (
        "LAB-01c (deferred): runtime behaviour the lab does not exercise yet"
        " (values of a press that switches on); unit tested in tests/test_turn_on.py"
    ),
    "conf:on_hue": (
        "LAB-01c (deferred): runtime behaviour the lab does not exercise yet"
        " (values of a press that switches on); unit tested in tests/test_turn_on.py"
    ),
    "conf:on_saturation": (
        "LAB-01c (deferred): runtime behaviour the lab does not exercise yet"
        " (values of a press that switches on); unit tested in tests/test_turn_on.py"
    ),
    "conf:on_transition": (
        "LAB-01c (deferred): runtime behaviour the lab does not exercise yet"
        " (values of a press that switches on); unit tested in tests/test_turn_on.py"
    ),
    "conf:acceleration": (
        "LAB-01d: the v2 generator varies it, but no test asserts its effect"
        " (the effect oracles skip accelerated runs)"
    ),
    "conf:binding_profile": "OUT OF SCOPE: config-flow only, belongs in tests/",
    "conf:copy_from": "OUT OF SCOPE: config-flow only, belongs in tests/",
    "conf:show_in_sidebar": (
        "OUT OF SCOPE: integration option for panel sidebar visibility, no"
        " runtime gesture behaviour; tested in tests/test_panel.py,"
        " tests/test_config_flow.py and tests/test_init.py"
    ),
    "conf:button_response": "LAB-01c: instant / fast / multi-press timing",
    "conf:channel_enabled": "LAB-01c: a disabled channel must send nothing",
    "conf:double_press_action": "LAB-01c: double-press verb",
    "conf:double_press_target": "LAB-01c: double-press target",
    "conf:triple_press_action": "LAB-01c: triple-press verb",
    "conf:triple_press_target": "LAB-01c: triple-press target",
    "conf:hold_target": "LAB-01c: the ramp target of a button binding's hold",
    "conf:hold_target_action": "LAB-01c: verb used by the hold toggle",
    "conf:click_sequence": NEEDS_SCRIPT_SPY,
    "conf:double_press_sequence": NEEDS_SCRIPT_SPY,
    "conf:triple_press_sequence": NEEDS_SCRIPT_SPY,
    "conf:hold_sequence": NEEDS_SCRIPT_SPY,
    "conf:max_brightness": "LAB-01a: the brightness ceiling below 100 %",
    "conf:ramp_direction": "LAB-01c: hold ramp direction of both controllers",
    "conf:scenes": "LAB-01c: scene cycling (order, wrap); rc7 only uses a scene",
    # -- values of a setting -------------------------------------------------
    "curve:perceptual": "LAB-01a: the values of the perceptual brightness curve",
    "hold:toggle": "LAB-01c: the default hold action",
    "hold:none": "LAB-01c: a hold that does nothing",
    "hold:run": NEEDS_SCRIPT_SPY,
    "press:run": NEEDS_SCRIPT_SPY,
    "press:none": "LAB-01c: a press set to do nothing must send nothing",
    "ramp:alternate": "LAB-01c: ramp direction alternate",
    "ramp:bounce": (
        "LAB-01c: ramp direction bounce; unit tested in tests/test_binding.py"
    ),
    "ramp:up": "LAB-01c: ramp direction up",
    "ramp:down": "LAB-01c: ramp direction down",
    "response:instant": "LAB-01c: a single press that acts at once",
    "response:fast": "LAB-01c: a single press acting before the multi-press window",
}

# What a press can do to a kind of entity, written out from gesture_verbs.VERBS
# (2026-11-28) without the verbs a lab test covers (light.toggle, light.off).
_UNTESTED_VERBS: dict[str, tuple[str, ...]] = {
    "light": ("on",),
    "switch": ("toggle", "on", "off"),
    "input_boolean": ("toggle", "on", "off"),
    "humidifier": ("toggle", "on", "off"),
    "remote": ("toggle", "on", "off"),
    "climate": ("toggle", "on", "off"),
    "fan": ("toggle", "on", "off", "speed_up", "speed_down"),
    "media_player": (
        "toggle",
        "on",
        "off",
        "play_pause",
        "play",
        "pause",
        "stop",
        "next",
        "previous",
        "volume_up",
        "volume_down",
        "mute_toggle",
    ),
    "cover": (
        "toggle",
        "open",
        "close",
        "stop",
        "open_tilt",
        "close_tilt",
        "stop_tilt",
    ),
    "lock": ("lock",),
    "vacuum": ("start", "pause", "stop", "return_home", "locate"),
    "valve": ("close", "stop"),
    "siren": ("off",),
    "button": ("press",),
    "input_button": ("press",),
    "automation": ("trigger",),
    "input_select": ("next_option", "previous_option", "first_option", "last_option"),
    "select": ("next_option", "previous_option", "first_option", "last_option"),
    "input_number": ("step_up", "step_down"),
    "script": ("on", "off", "toggle"),
    "scene": ("on",),
}
GAPS.update(
    {
        f"verb:{domain}.{verb}": PRESS_VERBS
        for domain, verbs in _UNTESTED_VERBS.items()
        for verb in verbs
    }
)
