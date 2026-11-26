"""AL-03: the virtual targets treat service data the way Home Assistant does.

Each test names the core rule it models (clamp, refusal, conversion, drop) or the
device behaviour the target adds on top (a fan's speeds, a bulb's mireds).
"""

from __future__ import annotations

import pytest

from .service_spy import TargetRejected
from .targets import (
    ClimateTarget,
    CoverTarget,
    FanTarget,
    GroupLightTarget,
    LightTarget,
    MediaPlayerTarget,
    NumberTarget,
)

# -- light ------------------------------------------------------------------


def test_a_plain_dimmer_keeps_its_old_shape() -> None:
    light = LightTarget("light.a", brightness=100)
    assert light.reported_state() == (
        "on",
        {"supported_color_modes": ["brightness"], "brightness": 100},
    )
    assert light.requested() == {"state": "on", "brightness": 100}


def test_brightness_is_clamped_and_zero_turns_the_light_off() -> None:
    light = LightTarget("light.a", brightness=100)
    light.apply("turn_on", {"brightness": 300})
    assert light.requested()["brightness"] == 255
    light.apply("turn_on", {"brightness": 0})
    assert light.requested()["state"] == "off"
    light.apply("turn_on", {"brightness": 127.9})  # vol.Coerce(int) truncates
    assert light.requested() == {"state": "on", "brightness": 127}


def test_unknown_or_conflicting_light_data_is_refused() -> None:
    light = LightTarget("light.a", color_modes=["hs"])
    with pytest.raises(TargetRejected, match="unsupported_attribute:color_temp"):
        light.apply("turn_on", {"color_temp": 300})  # mireds left the schema
    with pytest.raises(TargetRejected, match="hs_color_out_of_range"):
        light.apply("turn_on", {"hs_color": [361, 50]})
    with pytest.raises(TargetRejected, match="two_colours"):
        light.apply("turn_on", {"hs_color": [1, 50], "color_temp_kelvin": 3000})
    with pytest.raises(TargetRejected, match="unsupported_attribute:brightness"):
        light.apply("turn_off", {"brightness": 10})


def test_transition_is_clamped_or_dropped_when_unsupported() -> None:
    light = LightTarget("light.a")
    assert light.apply("turn_on", {"transition": -1})[1] == 0.0
    assert light.apply("turn_on", {"transition": 9999})[1] == 6553.0
    plain = LightTarget("light.b", transition_supported=False)
    assert plain.apply("turn_on", {"transition": 2})[1] == 0.0


def test_colour_temperature_is_clamped_by_the_bulb_and_stored_in_mireds() -> None:
    light = LightTarget(
        "light.a", color_modes=["color_temp"], min_kelvin=2200, max_kelvin=4000
    )
    light.apply("turn_on", {"color_temp_kelvin": 6500})
    assert light.requested()["color_temp_kelvin"] == 4000
    zigbee = LightTarget("light.b", color_modes=["color_temp"], kelvin_in_mireds=True)
    zigbee.apply("turn_on", {"color_temp_kelvin": 2701})
    zigbee.publish(zigbee.device_snapshot())
    state, attributes = zigbee.reported_state()
    assert attributes["color_temp_kelvin"] == 2702
    assert attributes["color_mode"] == "color_temp"
    assert attributes["hs_color"] is not None  # core derives it from the kelvin
    assert attributes["min_color_temp_kelvin"] == 2000


def test_a_colour_the_light_cannot_show_is_converted_or_dropped() -> None:
    hs_only = LightTarget("light.a", color_modes=["hs"])
    hs_only.apply("turn_on", {"color_temp_kelvin": 2700})
    assert hs_only.requested()["color_mode"] == "hs"  # kelvin -> hs
    hs_only.publish(hs_only.device_snapshot())
    assert hs_only.reported_state()[1]["color_temp_kelvin"] is None

    rgb = LightTarget("light.b", color_modes=["rgb"])
    rgb.apply("turn_on", {"hs_color": [200.3, 77.7]})
    hue, saturation = rgb.requested()["hs_color"]
    assert hue != 200.3 and abs(hue - 200.3) < 1 and saturation != 77.7  # bytes

    white = LightTarget("light.c", color_modes=["color_temp"])
    white.apply("turn_on", {"hs_color": [30, 60]})  # hs -> xy -> kelvin
    assert white.requested()["color_mode"] == "color_temp"

    dimmer = LightTarget("light.d", brightness=50)
    dimmer.apply("turn_on", {"hs_color": [30, 60], "brightness": 60})
    assert dimmer.requested() == {"state": "on", "brightness": 60}  # colour dropped


def test_an_old_two_field_outside_change_still_works_on_a_colour_light() -> None:
    light = LightTarget("light.a", color_modes=["color_temp", "hs"])
    light.set_device((True, 40))
    assert light.requested()["brightness"] == 40
    assert light.snapshot_from({"color_temp_kelvin": 3000})[2] == "color_temp"
    with pytest.raises(ValueError):
        light.snapshot_from({"volume_level": 1})


def test_a_group_reports_its_members() -> None:
    group = GroupLightTarget("light.g", members=["light.a", "light.b"])
    assert group.reported_state()[1]["entity_id"] == ["light.a", "light.b"]
    before = group.device_snapshot()
    after, _ = group.apply("turn_on", {"brightness": 100})
    assert [r[1][1] for r in group.extra_reports(before, after)] == [128, 160]


# -- cover ------------------------------------------------------------------


def test_cover_position_is_an_integer_0_to_100() -> None:
    cover = CoverTarget("cover.a", position=50)
    with pytest.raises(TargetRejected, match="position_out_of_range"):
        cover.apply("set_cover_position", {"position": 101})
    assert cover.apply("set_cover_position", {"position": 20.7})[0] == 20
    assert cover.apply("open_cover", {})[0] == 100
    no_position = CoverTarget("cover.b", set_position=False)
    with pytest.raises(TargetRejected, match="service_not_supported"):
        no_position.apply("set_cover_position", {"position": 10})


def test_a_moving_cover_reports_half_way_and_toggle_stops_it() -> None:
    cover = CoverTarget("cover.a", position=0, travel_seconds=10.0, echo_delay=0.5)
    snapshot, delay = cover.apply("set_cover_position", {"position": 80})
    assert (snapshot, delay) == (80, 8.0)
    assert cover.extra_reports(0, 80) == [(4.5, 40)]
    assert cover.reported_state()[0] == "opening"
    assert cover.apply("toggle", {})[0] == 0  # stops at the reported position
    cover.publish(0)
    assert cover.reported_state()[0] == "closed"
    assert cover.apply("toggle", {})[0] == 100  # closed: open


# -- fan --------------------------------------------------------------------


def test_a_fan_runs_at_whole_speeds_and_zero_turns_it_off() -> None:
    fan = FanTarget("fan.a", percentage=33, speed_count=3)
    assert fan.apply("set_percentage", {"percentage": 50})[0] == (True, 66)
    with pytest.raises(TargetRejected, match="percentage_out_of_range"):
        fan.apply("set_percentage", {"percentage": 101})
    assert fan.apply("set_percentage", {"percentage": 0})[0] == (False, 66)
    fan.publish(fan.device_snapshot())
    assert fan.reported_state() == (
        "off",
        {"percentage": 0, "percentage_step": 100 / 3, "preset_mode": None},
    )
    assert fan.apply("turn_on", {})[0] == (True, 66)  # resumes its speed
    assert fan.apply("increase_speed", {})[0] == (True, 100)
    assert fan.apply("decrease_speed", {"percentage_step": 50})[0] == (True, 66)


# -- number, climate, media player -------------------------------------------


def test_number_refuses_out_of_range_and_input_number_steps() -> None:
    number = NumberTarget("number.a", minimum=0, maximum=10, step=0.5, value=5)
    with pytest.raises(TargetRejected, match="value_out_of_range"):
        number.apply("set_value", {"value": 10.5})
    assert number.apply("set_value", {"value": 3.3})[0] == 3.3  # no step check
    grid = NumberTarget(
        "input_number.a",
        minimum=0,
        maximum=10,
        step=0.5,
        value=9.5,
        rounds_to_step=True,
    )
    assert grid.apply("set_value", {"value": 3.3})[0] == 3.5
    grid.publish(9.5)
    assert grid.apply("increment", {})[0] == 10.0
    grid.publish(10.0)
    assert grid.apply("increment", {})[0] == 10.0  # clamped
    assert ("input_number", "increment") in grid.services()
    assert ("number", "increment") not in number.services()


def test_climate_refuses_out_of_range_and_switches_its_mode() -> None:
    climate = ClimateTarget(
        "climate.a", min_temp=7, max_temp=35, temperature=20, rounds_to_step=True
    )
    with pytest.raises(TargetRejected, match="temperature_out_of_range"):
        climate.apply("set_temperature", {"temperature": 36})
    assert climate.apply("set_temperature", {"temperature": 21.3})[0] == 21.5
    climate.apply("turn_off", {})
    assert climate.reported_state()[0] == "off"
    climate.apply("set_hvac_mode", {"hvac_mode": "heat"})
    with pytest.raises(TargetRejected, match="hvac_mode_not_supported"):
        climate.apply("set_hvac_mode", {"hvac_mode": "cool"})
    assert climate.requested() == {"temperature": 21.5}


def test_a_speaker_steps_volume_and_quantizes_it() -> None:
    speaker = MediaPlayerTarget("media_player.a", volume=0.95, volume_steps=30)
    with pytest.raises(TargetRejected, match="volume_out_of_range"):
        speaker.apply("volume_set", {"volume_level": 1.2})
    assert speaker.apply("volume_up", {})[0] == 1.0  # from the reported 0.95, clamped
    assert speaker.apply("volume_set", {"volume_level": 0.5})[0] == 15 / 30
    assert speaker.apply("volume_set", {"volume_level": 0.51})[0] == 15 / 30


# -- through the registry and the spy ------------------------------------------


def test_homeassistant_on_off_reaches_nothing_on_a_number_or_cover(lab) -> None:
    """Core: "homeassistant.turn_off does not support entities": a no-op."""
    lab.add_target(NumberTarget("number.a", minimum=0, maximum=1, step=1, value=0))
    lab.add_target(CoverTarget("cover.a", position=30))
    for entity in ("number.a", "cover.a"):
        lab.tasks.run_now(
            lab.hass.services.async_call(
                "homeassistant", "turn_off", {"entity_id": entity}
            )
        )
    lab.tasks.run_now(
        lab.hass.services.async_call(
            "homeassistant", "toggle", {"entity_id": "cover.a"}
        )
    )
    assert [r["event"] for r in lab.registry.history] == [
        "unsupported",
        "unsupported",
        "requested",
    ]
    assert lab.registry.target("cover.a").requested() == {"position": 0}
    assert lab.safety.events == []


def test_one_call_to_several_targets_reaches_each(lab) -> None:
    for entity in ("light.a", "light.b"):
        lab.add_target(LightTarget(entity, color_modes=["color_temp"], echo_delay=None))
    lab.tasks.run_now(
        lab.hass.services.async_call(
            "light",
            "turn_on",
            {"entity_id": ["light.a", "light.b"], "color_temp_kelvin": 3000},
        )
    )
    assert [
        lab.registry.target(e).requested()["color_temp_kelvin"]
        for e in ("light.a", "light.b")
    ] == [3000, 3000]
