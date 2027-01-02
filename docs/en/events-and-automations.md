# Events, entities and automations

[README](../../README.md) · [All guides](../README.md) · **English** · [Čeština](../cs/events-and-automations.md)

This guide documents the current integration behavior. Features ahead of the
latest release are identified in [PROJECT_STATUS.md](../../PROJECT_STATUS.md).

## Event entities

Each wheel channel becomes an `event` entity, e.g.
`event.bilresa_scroll_wheel_channel_1`. The id comes from the device's name, so
yours will differ if you renamed the device or have several wheels: find it in
**Settings → Devices & Services → Entities**, and replace the ids and the
`light.example` in the examples below with your own.

The entity's state is the timestamp of the
last action; the `event_type` attribute (and `notches` / `presses`) tells you
what happened. Use it as the primary automation trigger. These entities use
Home Assistant's button event device class; the compatibility domain event also
includes registry `device_id` when available.

## Native button automations (Home Assistant 2026.12)

From Home Assistant 2026.12 every physical button has a second event entity,
*Button N press* on the dual button and *Channel N press* for a wheel's centre
button. In an automation pick one and use Home Assistant's own triggers:

| Trigger or condition | Fires |
|---|---|
| **Button pressed** | on a completed press; set the number of presses for a double or triple press |
| **Button held** | when a hold starts; with an interval it repeats while the button is held, for at most 30 seconds |
| **Button hold ended** | when a held button is released |
| **Button is being held** (condition) | between those two, at most 30 seconds |

Rotation does not appear on these entities, so turning the wheel does not end a
hold. A release that gets lost is not invented: Home Assistant ends the hold
after 30 seconds. The same goes for a connection lost during a hold: the
repeats stop at once, but *is being held* can stay true for the rest of those
30 seconds after the connection returns. The new entity reports presses as the remote concludes them,
so a single press arrives after the double-press window.

**From Home Assistant 2027.1** the Matter integration reports these events itself
and adds its own button entity to the remote, so use that one. The *press* entities
of this integration would only repeat it: new ones start disabled, and ones you
already have keep working but move to *Diagnostic*. Otherwise an automation aimed at
the whole device would run twice for each press. Matter also adds a *Rotary* entity
for each channel of the wheel; it is independent of this integration's bindings.

Use **either** a native automation **or** a binding for one gesture; both would
act. The button triggers offer only entities that report the standard button
events: of this integration, the *press* entities (named *Button N press* or
*Channel N press* unless you renamed them). The channel and button entities
described above do not fire them.

## Dial and button entities

Besides the event entities, every wheel channel has two more, independent of any
binding:

| Entity | What it is |
|---|---|
| `number` *Dial* | A slider from 1 to 100. Turning the wheel moves it by the *Dial change per notch* set in the panel (with optional acceleration); the value is kept across restarts. Use it to read the wheel in automations and dashboards, or set it yourself. |
| `switch` *Button* | An on/off toggle that every single press of the channel's button flips. It only remembers on or off; nothing is commanded on the device. Double press, triple press and hold do not touch it, so they stay free for other uses. |

## Event reference

| `event_type` | Meaning | Extra attribute |
|--------------|---------|-----------------|
| `rotate_up` | Scrolled up by *N* notches | `notches` |
| `rotate_down` | Scrolled down by *N* notches | `notches` |
| `press` | Single button press | `presses` = 1 |
| `double_press` | Double press | `presses` = 2 |
| `triple_press` | Triple press | `presses` = 3 |
| `hold` | Button long-pressed | — |
| `release` | Button released after a hold | — |

## Triggers

The integration provides one automation trigger per gesture. In the automation
editor, pick the wheel (or one of its `Channel` entities) as the target and
choose the trigger:

| Trigger | Fires when |
|---------|------------|
| `ikea_bilresa.rotated_up` | a channel is scrolled up |
| `ikea_bilresa.rotated_down` | a channel is scrolled down |
| `ikea_bilresa.pressed` | a button is pressed once |
| `ikea_bilresa.double_pressed` | a button is pressed twice |
| `ikea_bilresa.triple_pressed` | a wheel button is pressed 3 times |
| `ikea_bilresa.held` | a button is held down |
| `ikea_bilresa.released` | a button is released after being held down |

```yaml
triggers:
  - trigger: ikea_bilresa.rotated_up
    target:
      entity_id: event.bilresa_scroll_wheel_channel_1
actions:
  - action: light.turn_on
    target:
      entity_id: light.example
    data:
      brightness_step_pct: "{{ trigger.to_state.attributes.notches * 3 }}"
      transition: 1
mode: parallel
max: 20
```

A target that names the whole device covers every channel of that wheel. The
dual button has no rotation and no triple press, so those two triggers never
fire for it.

> **Upgrading from 0.5.x or an earlier 0.6.0 pre-release:** the former *device
> triggers* ("Channel 1 scrolled up" on the device page) were removed. Since
> Home Assistant 2026.8 a device belongs to a single integration, and a device
> trigger only works on a device its own integration owns. Automations that
> still use one are listed under **Settings → System → Repairs**; replace the
> trigger with the matching one above.

## Example automations

**Smooth dimming** — step brightness by the notch count, with a transition so
the light ramps between the wheel's ~1 s batches:

```yaml
alias: BILRESA – smooth dim up
triggers:
  - trigger: state
    entity_id: event.bilresa_scroll_wheel_channel_1
    attribute: event_type
    to: rotate_up
conditions:
  - "{{ trigger.to_state.attributes.event_type == 'rotate_up' }}"
actions:
  - action: light.turn_on
    target:
      entity_id: light.example
    data:
      brightness_step_pct: "{{ trigger.to_state.attributes.notches * 3 }}"
      transition: 1
mode: parallel
max: 20
```

Duplicate with `rotate_down` and a negative step for dimming down, and add a
`press` trigger calling `light.toggle` for the button.

## The `ikea_bilresa_event` bus event

Every action is also fired on the event bus as `ikea_bilresa_event` — handy for a
single automation that handles several wheels. Payload fields: `node_id`,
`wheel_name`, `channel`, `endpoint_id`, `type` (`rotate` / `press` / `hold` /
`release` / `short_release`), `direction` (`up` / `down`), `notches`, `presses`.

```yaml
triggers:
  - trigger: event
    event_type: ikea_bilresa_event
    event_data:
      type: rotate
```

## Immediate short-release actions

For an automation that should react as soon as a short button press is released,
listen to `ikea_bilresa_event` with `type: short_release`, filtered by your wheel's
`node_id` and `channel`. Do not filter on `presses: 1`: the final click count is
not yet known at release time.

```yaml
triggers:
  - trigger: event
    event_type: ikea_bilresa_event
    event_data:
      node_id: 12  # Replace with your wheel's Matter node ID.
      channel: 1
      type: short_release
```

This bus-only event is emitted for each short release, including releases within
a double or triple click. Completed `press` events still follow with the final
count. Replace the automation's completed single-press trigger rather than
adding a second trigger for the same action, or it will run twice. A separate
double-click action can override the early action, but the interim effect will
be visible. Long holds do not emit this event. Existing event entities,
`ikea_bilresa.*` triggers and direct light bindings keep their completed-gesture
behavior; a direct binding that should react on release uses its own
**Button response → Fast release** setting instead. A disabled channel emits no
`short_release` either.

The E2489 dual button has no channel (`channel` is empty), so filter its two
buttons by `endpoint_id` instead. Pressing it more than twice in a row still
emits a `short_release` for each reported release, but no completed `press`
follows (the device ends the sequence with a zero count).

### Recipe: change colour on release, restore white on double-click

Requires the `short_release` bus event, which exists from **0.6.2** (this recipe
was tested with v0.6.2-rc.2; 0.6.1 does not have the event). Use a light or light group supporting
both colour and colour temperature. Replace every `light.example`, and set
`node_id` and `channel` in all three triggers to match your wheel.

Each short release turns an off light on, or changes an already-on light to a
fully saturated colour. The hue advances by a random 90–270 degrees modulo
360, avoiding colours close to the reported current hue. A completed double
click restores 3000 K white; holding turns the light off. No helpers or scripts
are required.

Keep any scrolling brightness binding, but disable its button/hold actions and
any overlapping button automations. Releases inside double/triple clicks also
change colour: intermediate colours before double-click white are expected.
Queued mode preserves action order, but rapid releases can read the same stale
light state before a bulb reports its new hue; distinct colours on every rapid
release are not guaranteed. There is deliberately no `presses: 1` filter.

<details>
<summary>Complete automation YAML</summary>

```yaml
alias: BILRESA – colours, white and off
triggers:
  - trigger: event
    event_type: ikea_bilresa_event
    event_data:
      node_id: 12
      channel: 1
      type: short_release
    id: single
  - trigger: event
    event_type: ikea_bilresa_event
    event_data:
      node_id: 12
      channel: 1
      type: press
      presses: 2
    id: double
  - trigger: event
    event_type: ikea_bilresa_event
    event_data:
      node_id: 12
      channel: 1
      type: hold
    id: hold
conditions: []
actions:
  - choose:
      - conditions: "{{ trigger.id == 'hold' }}"
        sequence:
          - action: light.turn_off
            target:
              entity_id: light.example
            data:
              transition: 0
      - conditions: "{{ trigger.id == 'double' }}"
        sequence:
          - action: light.turn_on
            target:
              entity_id: light.example
            data:
              color_temp_kelvin: 3000
              transition: 0
      - conditions: "{{ trigger.id == 'single' }}"
        sequence:
          - if:
              - condition: state
                entity_id: light.example
                state: "off"
            then:
              - action: light.turn_on
                target:
                  entity_id: light.example
                data:
                  transition: 0
            else:
              - action: light.turn_on
                target:
                  entity_id: light.example
                data:
                  hs_color: >-
                    {% set hs = state_attr('light.example', 'hs_color') %}
                    {{ [((hs[0] if hs else 0) + (range(90, 271) | random)) % 360, 100] }}
                  transition: 0
mode: queued
max: 10
```

</details>

Recipe and testing by [@amodig](https://github.com/amodig), contributed in
[#23](https://github.com/Vituhlos/ha-ikea-bilresa/pull/23). Based on a working
automation tested on Home Assistant Green, HA 2026.10.4,
an E2490 wheel (P2.0, firmware 1.9.15), and three KAJPLATS lamps over
Matter/Thread. Short-release events were observed before completed single,
double and triple clicks. Existing intermittent missed clicks remained;
this recipe does not recover events the integration never receives.
See the [hardware observations in PR #5](https://github.com/Vituhlos/ha-ikea-bilresa/pull/5#issuecomment-6452179129).

### Recipe: cycle Philips Hue scenes with a press

Use a Hue Bridge v2 and a Hue room or zone with a **Scene** selector in Home
Assistant. A single press turns an off lamp on or advances to the next Hue
scene when the lamp is on. Double-press for 3000 K white and hold to turn the
lamp off. The selector uses the scenes saved in the Hue app and wraps after the
last option. [Philips Hue scene selection](https://www.home-assistant.io/integrations/hue/#scene-selection)

Replace `event.bilresa_scroll_wheel_channel_1` with your BILRESA channel,
`light.example` with the Hue light, and `select.example`
with its room or zone's Scene entity. A scene can change every light in that
Hue group. Use a zone containing just that lamp if the wheel should control
one light. The lamp must support 3000 K.

Keep the brightness binding for rotation. In the BILRESA panel, remove any
entries from **Cycle scenes** and set **Short press**, **Double press**,
**Triple press** and **Hold** to **No action** for this channel. Set any other
automation for these gestures to skip this channel.

The press triggers wait for the completed click count. If Hue is slow to
report the lamp or scene state, a quick follow-up press can read the old lamp
state or repeat the same scene. Give Hue a moment to update between gestures.

<details>
<summary>Complete automation YAML</summary>

```yaml
alias: BILRESA – Hue scenes, white and off
triggers:
  - trigger: ikea_bilresa.pressed
    target:
      entity_id: event.bilresa_scroll_wheel_channel_1
    id: single
  - trigger: ikea_bilresa.double_pressed
    target:
      entity_id: event.bilresa_scroll_wheel_channel_1
    id: double
  - trigger: ikea_bilresa.held
    target:
      entity_id: event.bilresa_scroll_wheel_channel_1
    id: hold
conditions: []
actions:
  - choose:
      - conditions:
          - condition: trigger
            id: single
        sequence:
          - if:
              - condition: state
                entity_id: light.example
                state: "off"
            then:
              - action: light.turn_on
                target:
                  entity_id: light.example
                data:
                  transition: 0
            else:
              - condition: state
                entity_id: light.example
                state: "on"
              - action: select.select_next
                target:
                  entity_id: select.example
                data:
                  cycle: true
      - conditions:
          - condition: trigger
            id: double
        sequence:
          - action: light.turn_on
            target:
              entity_id: light.example
            data:
              color_temp_kelvin: 3000
              transition: 0
      - conditions:
          - condition: trigger
            id: hold
        sequence:
          - action: light.turn_off
            target:
              entity_id: light.example
            data:
              transition: 0
mode: queued
max: 10
```

</details>

[@amodig](https://github.com/amodig) tested this setup on a physical BILRESA
scroll wheel using Home Assistant Core `2026.11.2`, BILRESA `0.7.0-rc.5` and a
Hue group with one lamp and two scenes.

## Multiple wheels

Everything is keyed by Matter node and endpoint, so **any number of wheels** work
at once with no configuration — each is discovered and gets its own device,
entities and events. The `node_id` / `wheel_name` / `channel` fields let you tell
them apart in automations.
