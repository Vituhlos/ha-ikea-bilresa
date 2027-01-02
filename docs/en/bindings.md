# Control bindings

[README](../../README.md) · [All guides](../README.md) · **English** · [Čeština](../cs/bindings.md)

A control binding makes one wheel channel, or one button of a dual button, act on
an entity of your choice. The [panel](panel.md) and the native flow below write
the same bindings.

## GUI control bindings (turnkey control)

Prefer not to write automations? In the [panel](panel.md), or on the
**IKEA BILRESA** entry (Settings → Devices & Services) with **＋ Add → Control
binding**, pick:

- a starting profile (light, media, cover, climate, scenes, or custom), or copy
  an existing binding as a starting point,
- the **Wheel** and **Channel** to use,
- the **target entity** controlled by scrolling (several lights in a light mode,
  see [Several lights on one channel](#several-lights-on-one-channel)). Leave it
  empty to use only the button of that channel: turning then does nothing, and at
  least one press needs its own target, scenes or actions,
- **Brightness change per notch** (%), **Minimum brightness** (%, `0` lets a
  downward scroll switch the light off) and **Transition** (s),
- the **single-press action** (toggle / on / off / nothing) and an optional
  **button target entity** — so a press can act on a *different* entity than the
  dimmed light (e.g. dim a bulb, but toggle its Shelly wall switch). The target
  of a press, double press, triple press or hold may also be a **scene** or a
  **script** (see [Scenes and scripts](#scenes-and-scripts-as-targets) below),
  and each of these gestures has its own **action** on its target: toggle, turn
  on or turn off,
- the **button response**: instant initial press, fast short release, or exact
  single/double/triple recognition for multi-press bindings,
- an optional ordered list of **scenes** to cycle on single presses (this takes
  precedence over the normal single-press action),
- the **hold action**: toggle an entity, continuously ramp the scroll target,
  or do nothing. Hold-to-ramp starts upward and alternates direction after each
  completed hold because the BILRESA long-press event carries no direction. If
  the light is already at the end it would move towards, the hold goes the other
  way.

For the lowest direct-control latency, select **Instant initial press**. Because
the initial event cannot yet know whether the gesture will become a double
press or hold, Instant is accepted only when those separate actions are
disabled. **Fast release** runs after the first short release and remains safe
for a normal hold; multi-press aware waits for the BILRESA completion event.
Existing bindings without this setting retain the completion-aware behavior
until explicitly changed. A disabled channel runs no binding in any of these
modes. Public event entities and triggers keep exact
single/double/triple classification in every mode.

The integration then dims that light in real time. Add as many bindings as you
like — one per wheel channel — so this scales to any number of wheels with no
YAML. A binding sends no command while its target is missing, unknown or
unavailable (a scene or a script that reports `unknown`, such as a scene never
activated, is still run); hold-to-ramp stops safely and the next action resynchronizes from
the recovered entity's real state. Rotate-up from an off light starts at the
configured minimum (or one usable step when the minimum is zero). External HA
changes rebase the next wheel action, while direction reversal during a
transition continues from the last requested value.

For media-player volume, **Maximum volume** (%) limits wheel scrolling to the
chosen level (0–100%, default 100%). This is a per-binding limit; volume changes
from other controls or button actions are not capped. If another control raises
the volume above the limit, the next wheel rotation in either direction brings
it back to the limit or below, including small increases during an active scroll.
A limit of 0% makes wheel volume commands set zero.

### Fade of the first notch

A single notch that starts a scroll is applied at once, so the wheel reacts
immediately. Pairing the wheel directly with a bulb fades that notch too. To get
the same with a binding, set **Fade of the first notch** under *More rotation
settings*, for example to 0.4 s. It applies to lights. The default, 0 s, keeps
the immediate step.

### Saturation in the colour mode

The colour mode changes the hue and keeps the saturation the light has. After
white light that is low, so the colours look pale. Set **Colour saturation** to
*Fixed* and choose 0 to 100 % (100 % is a full rainbow): every hue then gets that
saturation, whatever the light showed before. The brightness does not change. A
hold that ramps the colour uses the same setting, on a wheel and on a dual button.

### Adaptive Lighting and other automatic control

Choose a switch in **Switch turned off while turning** and the binding turns it
off before the wheel changes the target, including while a hold ramps it. With
the switch of
[Adaptive Lighting](https://github.com/basnijholt/adaptive-lighting) the value
you set stays. To return to automatic control, turn the switch on again, for
example with a press set to *Turn on* with that switch as its target. Moving a
cover by holding a button does not touch the switch.

The value is sent only once the switch reports `off`. If it still reports `on`,
`unknown` or `unavailable` after the turn-off, the value is skipped and nothing
is retried, so an integration that updates its switch with a delay may cost you
a step; turn the wheel again. A switch entity that does not exist is treated as
not chosen.

### Tilting the slats

A wheel with the rotation mode **Cover tilt** turns the slats of a cover that
can set a tilt position. A press can also *Open tilt*, *Close tilt* or *Stop
tilt*. Holding the centre button moves the slats and stops them on release when
the cover can stop its tilt. What counts as open for a particular cover is up to its integration; the
wheel only moves the tilt position up and down.

## Several lights on one channel

A brightness, colour-temperature or colour binding can drive several lights
at once: pick them all as the **target entity**. The binding keeps **one**
level and sends that same value to every light in a single call, so the lights
cannot drift apart and a slow bulb cannot pull the others back. Other modes
(media player, cover, climate, fan, number) take a single target, and the
setup form offers one picker only in the light modes. An existing Home
Assistant or Zigbee2MQTT group entity can still be used as a single target.

- The lights are read back only when the binding has nothing tracked: the first
  scroll, a pause longer than 30 seconds, or after a change made elsewhere.
  Then they count as on if any is on, at the mean level of the lit ones, as a
  Home Assistant light group would. In colour mode the starting hue is the
  circular mean of the lit lights and the saturation their mean, and every
  light is given the same hue and saturation.
- A bulb that acknowledges late, mid-fade, is treated as catching up and never
  resets the level. A light that settles somewhere the binding did not send it
  counts as an outside change, and the next scroll re-reads the lights. So does
  every light being switched off, and any press that acts on one of the lights.
- Scrolling up or down sends the value to **every available light, including
  one that is off**, which switches it on, as a light group does. A light that
  is off also joins the others when the level sits at its maximum.
- In colour-temperature mode the value stays within the range **every**
  available light supports, lit or not. When the ranges do not overlap, nothing
  is sent and the live activity says so.
- An unavailable light is left out of commands and brought back in line by the
  next one, also when it was already unavailable as the binding started.
- **New with several lights:** without a separate short-press target, a short
  press switches all of them together: off while any of them is on, on
  otherwise. A separate short-press target still wins, and a binding with one
  target presses that one target exactly as before. Until the lights report
  it, a scroll right after such a press treats them as off.

- For both single-target and multi-light bindings, a press acting on a rotation
  target, a scene activation, or a configured action sequence cancels any
  queued rotation so it cannot override the new action later. It also cancels
  a rotation still queued by another binding that controls the same light.
- When every light is off, scrolling a brightness binding up switches them on
  and scrolling down does nothing; colour and colour temperature need lit
  lights, as for a single light.

## Actions by kind of target

What a gesture can do depends on the target you pick: the action list in the
panel shows only what that kind of target can carry out. Toggle, turn on and turn
off exist for everything switchable (light, switch, fan, humidifier, remote,
climate, input boolean); the rest:

| Target | Actions |
|---|---|
| **media player** | play / pause, play, pause, stop, next track, previous track, volume up, volume down, mute / unmute, and toggle, turn on, turn off |
| **cover** | toggle, open, close, stop |
| **lock** | lock |
| **vacuum** | start, pause, stop, return to dock, locate |
| **fan** | speed up, slow down, and toggle, turn on, turn off |
| **button, input button** | press the button |
| **automation** | run the automation |
| **input select, select** | next, previous, first, last option |
| **input number** | increase, decrease (by the number's own step) |
| **valve** | close, stop |
| **siren** | turn off |
| script, scene | see below |

Mute / unmute asks the player for the opposite of what it reports when the
button is pressed; a player that does not say whether it is muted (for example
one that is off) is skipped. A target that is unavailable is skipped, and the
live activity says why.

**What is left out on purpose:** unlocking a lock, opening it, or toggling it;
turning a siren on; opening a valve; disarming an alarm. One stray press on a
remote that anyone can pick up must not open a door, sound a siren, let water
run or disarm an alarm; use a script or an automation, where you decide how. For
a garage door or a gate the panel warns beside *Open* and *Toggle* that it opens
when the button is pressed, with nobody watching.

A device that does not support a verb (a player without *next track*, say) makes
Home Assistant write an error to its log; the live activity still says the action
was accepted, because the call is sent without waiting for the device. A binding
saved before these actions existed keeps working as it was.

## Switching a light on with set values

A light normally comes back the way it was. In the section **When a press switches
a light on** you can choose what it gets instead: a **brightness**, a **white
temperature** or a **colour** (hue and saturation), and a **fade**. Each is
optional; what you leave alone is not sent.

- It applies to every press of the binding (single, double, triple, hold) that
  toggles or turns on a light. *Toggle* on a lit light switches it off as usual.
  *Turn on* sets the values on a lit light too.
- Turning the wheel and hold-to-ramp never change these values, so after a dim
  purple evening the next switch-on gives the chosen white again.
- A light only gets what it can show: a brightness-only bulb gets the brightness,
  and a white temperature is kept within the light's range.
- The values belong to this binding. Another remote, an app or a wall switch
  switches the light on as before, and so does a **Run actions** gesture.

## Running Home Assistant actions

When one action on one target is not enough, set a gesture (short press, double
press, triple press or hold) to **Run actions**. The panel then shows the same
action editor an automation uses: any service with its data, delays, conditions,
*choose* and so on. You need no script and no automation for it.

```yaml
- action: light.toggle
  target:
    entity_id: light.example
- delay:
    seconds: 2
- action: light.turn_off
  target:
    entity_id: light.example
```

What to use when:

| You want | Use |
|---|---|
| to toggle, turn on or off, or one of the verbs of a target (play / pause, open, ...) | the target and its action |
| several things, a delay, a condition, a service with data | **Run actions** |
| the same actions from several buttons or from elsewhere | a script, run as a target |
| to react to something else as well, or to a gesture together with other triggers | an automation on the [triggers](events-and-automations.md#triggers) |

The actions are told which gesture ran them, in the variables `gesture`
(`short_press`, `double_press`, `triple_press` or `hold`), `presses`, `channel`,
`endpoint` and `device`, so they can use them in templates, for example
`{{ gesture }}`.

**How they run.** The actions of one gesture run one after the other: a second
press while the first run is still going waits for it (at most five runs at once,
the running one included; more are dropped with a warning in the log). They are
checked when you save the binding, and again when they first run, so an action of
a device or integration that is gone is reported in the live activity as failed
instead of doing nothing. Unloading the integration stops what is still running.
The actions are your own automation, so they may hold tokens or addresses: the
diagnostics download hides them.

**The editor.** The panel asks Home Assistant for its own action editor the first
time you open one. If it is not available (the frontend of some Home Assistant
versions does not allow it), you get a simple list instead: an action, its
entities and its data as JSON per row, and the whole list as JSON for anything
the rows cannot show, such as a delay or a condition. It is the same data, so
switching between the two loses nothing.

Running actions takes the place of the target for that gesture. A double or
triple press set to it rules out the fast and instant responses, like any double
or triple press; a hold set to it rules out the instant one, like any hold; a
short press set to it rules out cycling scenes.

## Scenes and scripts as targets

Every press gesture (single, double, triple press and hold) takes one action on
one target. The action means different things for different targets:

| Target | Toggle | Turn on | Turn off |
|---|---|---|---|
| light, switch | toggles | turns on | turns off |
| **script** | runs it, or stops it if it runs | **runs it** | **stops it** |
| **scene** | runs it | runs it | not possible (refused when saving) |

The panel names the choices after the target (for a script: *Run script*, *Stop
script*, *Toggle script*) and pre-selects *Run* when you pick a script or a
scene. A binding saved before this choice existed has no action stored and keeps
toggling, as it always did.

**Run script** starts the script and tells it which gesture started it, in the
variables `gesture` (`short_press`, `double_press`, `triple_press` or `hold`),
`presses`, `channel`, `endpoint` and `device`, so one script can serve several
buttons. Toggle and Stop cannot pass variables. A script that is already
running follows its own [mode](https://www.home-assistant.io/docs/script/#script-modes)
(by default a second start is ignored with a warning).

```yaml
script:
  bilresa_lights:
    mode: restart
    sequence:
      - action: light.toggle
        target:
          entity_id: >-
            {{ 'light.example_b' if gesture == 'double_press' else 'light.example_a' }}
```

Replace `light.example_a` and `light.example_b` with your own lights. Select the
script as the target of a short press and of a double press with the action *Run
script*; it then toggles the first light for one and the second for the other. A scene that was never activated reports the state
`unknown` and is run all the same.

For a dual button, the same flow first selects Button 1 or Button 2 and then
shows only supported actions: independent single/double-press targets and
hold/release. There are no rotary, scene or triple-press fields. A hold ramp can
alternate direction or stay fixed to brighten/dim, so two buttons can form a
software DIRIGERA-style pair for one light.

### What a hold changes and how fast

With the hold action **Ramp or move the target while held** (a light), these
settings are optional; left alone, a hold behaves as before.

- **What the hold changes.** A wheel ramps what it turns unless you choose
  something else: the dial can set the colour temperature while a hold dims the
  same light. A button dims unless you choose colour temperature or colour.
- **Ramp direction**, on a wheel and on a dual button. *Alternate* (the default)
  goes the other way with every hold, *Always up* and *Always down* are fixed.
  *Turn around at the limits* alternates too, and does not stop at the end: at
  the maximum the hold turns down, at the minimum up, until you let go. The limits
  are the minimum and maximum brightness, or the light's colour temperature range.
  With a minimum of 0 % it turns at 1 %, so it never switches the light off. It
  works for brightness and colour temperature; any other hold alternates.
- **Time between steps** (0.2 to 2 s, default 0.2) and **notches per step**
  (1 to 10, default 1) set the speed. More notches per step is faster, a longer
  time is slower. A hold without a release (a lost event) stops after 30 s, or
  after the time a very slow setting needs to cross the range, at most 2 min.

### A light that ignores the wheel

Some dimmers, for example a few Zigbee2MQTT ones, ignore a brightness that comes
with a transition, even one of 0 s. Set **Transition** to 0 and leave the fade of
the first notch empty: the binding then sends no transition at all. The light
applies its own default fade, if it has one.

### Blinds, shutters and other covers

A dual button runs a cover in either of two ways, per gesture:

| Gesture | Example |
|---|---|
| Single press | *Open*, *close*, *stop* or *toggle* |
| Double press | *Stop* |
| Hold | **Ramp or move the target while held**: the cover moves while you hold the button and stops when you let go |

For the hold, choose the cover as the hold target and a direction: *Always up*
on button 1 and *Always down* on button 2 make a pair, *Alternate* uses one button
for both and starts the other way when the cover is fully open or closed. The
cover must support stopping. Without a release (a lost event) the cover is told
to stop after two minutes. A hold that reaches Home Assistant late, after a
lost connection, a reload or a restart, moves nothing; hold the button again.

To move to a fixed position, set a gesture to **Run actions** and add
Home Assistant's *set cover position* action with the position you want. A wheel turns a cover's
position with the rotation mode *Cover position*, and holding its centre button
with the hold ramp moves the cover and stops it on release (a cover that cannot
stop is stepped through positions instead).

Acceleration, when enabled, is based on decoded notches per elapsed time rather
than the size of one Matter batch. It resets after idle, direction changes,
gesture completion and reconnect; the default remains disabled until physical
tuning is complete. Post-press protection likewise follows gesture boundaries,
so an old trailing batch cannot undo a button action but a deliberate new
rotation is accepted immediately.
