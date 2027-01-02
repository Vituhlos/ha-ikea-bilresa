# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- **Panel, Live test: the recent gestures show what came of them**, such as
  "Brightness 40 → 52 %", and whether the action was sent, skipped or failed. A note
  says that the panel knows what was sent, not what the device then did.
- Panel: the Live test and the test buttons call the directions "right" and "left",
  as the channel card does, instead of "up" and "down". Turning right is what the
  automation triggers call "rotated up"; the triggers themselves are unchanged.
- Panel: a channel without a binding offers "Add binding" instead of "Edit binding",
  and its note "handled outside this panel" is smaller.
- Panel: when a recorded rotation trace is waiting, "Download trace" is the main
  button and starting a new recording asks "Replace recording?" first.
- Panel: "Technical details" and "Test configured actions" have an arrow that shows
  they open, and on a phone a channel's actions line up under the gesture's name.

### Fixed
- **Panel, Live test: it says why nothing happened.** A gesture without an action
  reads "This gesture has no action set" instead of "Binding skipped the action";
  a light that is off or a target that is not available is named too. Letting go of
  the wheel no longer replaces the result of the turn before it.
- **Panel: unsaved changes are no longer lost without a question** when you press the
  back arrow or set up another channel from the Live test. The editor asks
  "Discard?" first, as it does between channels. Leaving through Home Assistant's own
  sidebar is still not covered.
- **Panel: a switch and its label are one control.** They sit on one line, pressing
  the words works, and a screen reader hears the name with the channel's number.
- Panel: the keyboard focus moves into the editor when it opens, stays on "More
  rotation settings", and returns to "Edit binding" when the editor closes.
- Panel: errors, a missing target, "Delete binding" and "Discard?" use the normal
  text colour with a red mark. Red text was hard to read in both default themes.
- Panel: "1 notch" instead of "1 steps" in the Live test, in German "1 Rasterstufe";
  a shorter German option no longer makes its field wider than the card on a phone.
- **A slow turn no longer gets lost on a number or thermostat with coarse steps.**
  When one notch was less than half a step of the entity (for example 1% per notch
  on a value from 0 to 100 that changes by 5), every notch was rounded back to the
  old value and nothing ever happened; a slightly larger notch moved the value
  further than the turn. What rounding leaves out is now added to the next notch,
  also during a hold. A limit that is not on a step can be reached, and a value
  between two steps no longer moves against the turn. A hold that alternates still
  turns around when rounding has already brought the value to its limit. When the value
  is changed from elsewhere, the turn goes on from the new value; only a small change
  within three seconds of a command may still pass as the answer to it. (The idea comes from pull
  request #71 by @Hinrixx3026.)

## [0.7.0] - 2027-01-02

The first stable release since 0.6.1. The sections `0.6.2-rc.1` to `0.7.0-rc.8`
below keep the detail; the part *Since 0.7.0-rc.8* here is new in this release.

### Before you upgrade
- **Reload the browser page once** after updating, or the panel may still run its
  old script. From this version on the panel asks for it itself.
- **Take a backup.** Your bindings, settings, entities and automations stay as they
  are, but going back to 0.6.1 is not safe once a binding uses something 0.6.1 does
  not know (several lights, *Run actions*, a cover or helper action, the new hold
  and turn-on settings). Restore the backup instead of downgrading.
- **What behaves differently:** holding a wheel's centre button on a cover moves the
  cover and stops it on release instead of stepping its position; the
  `ikea_bilresa_event` bus also carries `short_release`; the smooth-dimming
  blueprint is no longer shipped (automations made from it keep working).

### Not verified on hardware
- **Stopping a real cover when the Matter Server restarts during a hold.** The
  integration retries the stop after the connection returns, for at most two
  minutes. This was tested in an isolated Home Assistant only. Until somebody has
  seen it work, do not rely on a hold as the only way to stop a motor: keep another
  way at hand.
- The additions under *Since 0.7.0-rc.8* were tested with a virtual remote and demo
  lights, not with a physical remote or lamp, unless an entry says otherwise. The
  open checks are in `docs/HARDWARE_TEST.md`.

### Highlights since 0.6.1
- **A redesigned panel and binding editor** that show what each gesture will do, in
  English, Czech and German.
- **An action for every gesture.** A double press, a triple press and a hold each
  have their own action and target: lights, covers (also tilt), media players,
  helpers, scenes, scripts, or any Home Assistant actions set in the panel.
- **One binding for several lights**, which keep following the wheel together.
- **Holds that do more:** move a cover and stop it on release, change the colour
  temperature or colour, with an adjustable speed.
- **Home Assistant's own button triggers** for both remotes from 2026.12.
- **Far less work on installations with many Matter devices**, where updates of other
  devices could freeze Home Assistant. (Issue #21.)
- **Fixes for scrolling** with Zigbee2MQTT light groups, slow fades and Adaptive
  Lighting, and for a press right after a scroll.
- **Ready for Home Assistant 2027.1**; the minimum stays 2026.8.

### Since 0.7.0-rc.8

#### Added

- **Rotation trace in the panel.** Start, stop and download a bounded,
  pseudonymized diagnostic capture from wheel Diagnostics. Panel recordings
  expire after five minutes. The capture records requested transitions and
  correlates when Home Assistant is called and accepts the service. State
  reports appear as separate observations. Nothing is uploaded automatically.
- **Configurable sidebar visibility for the BILRESA panel.** An integration
  option (**Settings → Devices & Services → IKEA BILRESA → Configure**) lets
  you turn off the **IKEA BILRESA** sidebar entry while keeping the panel
  accessible directly at `/ikea-bilresa`. Added by @mattyway
  ([#103](https://github.com/Vituhlos/ha-ikea-bilresa/pull/103)), asked for by @csandke
  ([#104](https://github.com/Vituhlos/ha-ikea-bilresa/issues/104)).
- **A wheel channel for its button alone.** The rotation target is now optional:
  leave it empty and set at least one press (single, double, triple, hold or
  scenes). Turning such a channel does nothing. Asked for by @mkoester
  ([#100](https://github.com/Vituhlos/ha-ikea-bilresa/issues/100)).
- **A fixed saturation for the colour mode.** Turning or holding through the
  colours used to keep the light's own saturation, which is low after white light
  and makes the colours pale. Set *Colour saturation* to *Fixed* (0 to 100 %) for
  the same colours every time; without it nothing changes. Asked for by @cnrd
  ([#96](https://github.com/Vituhlos/ha-ikea-bilresa/issues/96)).
- **A hold that turns around at the limits.** The new ramp direction *Turn around
  at the limits* keeps one hold going: at the maximum it dims, at the minimum it
  brightens, until you let go. It is for the brightness and the colour
  temperature of lights, on a dual button and on a wheel, and never switches the
  light off. A wheel now has the ramp direction setting too; bindings you do not
  change keep alternating. Asked for by @cnrd
  ([#95](https://github.com/Vituhlos/ha-ikea-bilresa/issues/95)).
- **What a press sets a light to when it switches it on.** Optional brightness,
  white temperature or colour, and fade, per binding, on both controllers. A press
  that toggles a lit light still switches it off, turning and holding never change
  the values, and a light only gets what it can show. Without them nothing
  changes. Asked for by @cnrd
  ([#97](https://github.com/Vituhlos/ha-ikea-bilresa/issues/97)).

#### Changed

- **Home Assistant 2027.1 reports button presses of Matter remotes itself.** The
  *press* entities of this integration would repeat them, and an automation aimed at
  the whole device would run twice. On 2027.1 new ones therefore start disabled;
  existing ones keep working and move to *Diagnostic*. Nothing changes on older
  versions.

#### Fixed

- No more warnings about deprecated constants in the log of Home Assistant 2027.1.
- Switching the wheel to another group right after turning it no longer moves the
  new group as well. The wheel reports the end of that turn on the new group, and
  the integration counted the whole turn again there (18 notches instead of 0 in a
  recording of a real wheel). A turn that goes on across the switch keeps its count.
- A binding with no fades (*Transition* 0 and no fade of the first notch) sends no
  `transition` at all. Some Zigbee2MQTT dimmers ignore a brightness that comes
  with one, even with 0. A light with a default fade of its own now uses it for
  such a binding. Reported by @mkoester ([#99](https://github.com/Vituhlos/ha-ikea-bilresa/issues/99)).
- Hold with *Alternate up and down*: a hold that starts at the end it would move
  towards, for example on a light just switched on at full brightness, goes the
  other way instead of doing nothing until the next hold. One hold still never
  turns around once it moves. Reported by @peter-simon
  ([#89](https://github.com/Vituhlos/ha-ikea-bilresa/issues/89)).
- Panel: a page left open across an update asks you to reload it. The old script
  showed raw names such as `field_hold_target` and missed the new settings
  ([#89](https://github.com/Vituhlos/ha-ikea-bilresa/issues/89)).
- Panel: Diagnostics and a few messages say "device" instead of "wheel", because a
  dual button shows them too; in English, Czech and German. Reported by
  @clemenszwerg, German wording by @chrisr79
  ([#87](https://github.com/Vituhlos/ha-ikea-bilresa/issues/87)).
- With Home Assistant's own Matter client, the integration subscribes only to the
  switch positions of its own remotes. Updates of other Matter devices cause no
  work in it any more, however many there are. By @ThomasRitter75
  ([#98](https://github.com/Vituhlos/ha-ikea-bilresa/pull/98)), a follow-up to
  [#21](https://github.com/Vituhlos/ha-ikea-bilresa/issues/21).
- The integration now reads the remote's real switch position. It followed the
  wrong attribute of the Matter Switch cluster (the number of positions) and never
  saw one. The position only ends the observed duration of a press; no action
  depends on it.
- Fast button response: a press right after more quick presses than the remote
  counts (for example four on a wheel) is no longer ignored for up to two seconds.
- A new light binding made in Home Assistant's own form (Settings, Devices &
  services) shows the target picker again instead of failing with "Value should
  be a list". The form no longer sends an empty default for the target; the
  panel was not affected. Reported by @cnrd ([#94](https://github.com/Vituhlos/ha-ikea-bilresa/issues/94)).
- Panel: the switch that turns a channel on and off is labelled, and "Mark as
  handled outside this panel" is a separate setting with its explanation right
  under it. Below about 700 px the switch and Edit binding sit at the card's edge
  instead of the middle. Wording and layout only. Suggested by @cassus
  ([#67](https://github.com/Vituhlos/ha-ikea-bilresa/issues/67)).
- Czech: the dual-button wording in the binding form no longer reads "u tlačítka
  dvoutlačítka"; it now says what the control is ("u dvoutlačítka").

## [0.7.0-rc.8] - 2026-12-03

Last release candidate before stable 0.7.0, for the hardware tests of
`docs/HARDWARE_TEST.md` section I. Not hardware-validated. The Matter Server
restart-during-hold check in section I remains open and is required before a
stable release.

### Upgrading from 0.6.1
- **Reload the browser page** (or clear the app's cache) after updating. Until
  then the panel may still run its old script and miss new actions, such as the
  cover choices.
- **Existing bindings, settings, entities and automations stay as they are.**
  New things appear beside them: on Home Assistant 2026.12 one *press* event
  entity per physical button for the standard button triggers.
- **What behaves differently:** holding a wheel's centre button on a cover now
  moves the cover and stops it on release instead of stepping its position;
  the `ikea_bilresa_event` bus also carries `short_release`; the smooth-dimming
  blueprint is no longer shipped (automations made from it keep working).
- **Going back to 0.6.1 is not safe** once a binding uses something 0.6.1 does
  not know (several lights, *Run actions*, a cover or helper action, the new
  hold settings): 0.6.1 may fail to set up, or turn such a press into a toggle.
  Take a backup before updating and restore it rather than downgrading; a
  downgrade also leaves the new *press* entities behind, unavailable.

### Added
- **An icon of its own.** An original drawing of the remote, shown on the
  integration and Marketplace pages instead of the empty placeholder. The name
  and the domain stay as they are. (Issue #4.)
- **German.** The panel and the setup forms speak German, from the translation
  contributed by @chrisr79; texts added since 0.6.1 were translated for this
  release and wait for a native speaker's review. (Issue #87.)
- **A Repairs notice for a binding whose target no longer exists**, cleared once
  the target exists again or the binding changes. A target that is only
  unavailable raises nothing. (Issue #92.)
- **Cover tilt.** A wheel can turn the tilt of a cover's slats, and a press can
  open, close or stop the tilt. (Issue #92.)
- **Fade of the first notch.** A wheel binding can fade the single notch that
  starts a scroll (0 to 2 s), like a direct pairing does. Without the setting it
  is applied at once, as before. (Issue #70.)
- **A switch turned off while turning**, for example Adaptive Lighting, so that
  it does not take the value set on the wheel back. (Issue #90.)
- **Native button automations of Home Assistant 2026.12** for every physical
  button of both remotes: *button pressed* (with the number of presses),
  *held* with repeats, *hold ended* and the *is being held* condition. Each
  button gets a second event entity, *Button N press* or *Channel N press*,
  that reports only the standard events; the existing entities, event types,
  triggers and bindings are unchanged. Older versions of Home Assistant do not
  get the new entities. (Issue #92.)
- **A hold can change something else than turning does.** A wheel channel can
  turn the colour temperature and dim the same light while held; a button can
  ramp colour temperature or colour. (Issue #89.)
- **The speed of a hold ramp is adjustable:** the time between steps (0.2 to
  2 s) and the notches per step (1 to 10). Without the settings a hold ramps as
  before. (Issue #88.)
- **Hold a dual button to move a cover, let go to stop it.** The hold action
  *Ramp or move the target while held* now takes a cover as well as a light:
  up, down or alternating, with an alternating hold leaving a fully open or
  closed cover the only way it can go. The cover must support stopping. Holding
  a wheel's centre button on a cover moves and stops it the same way, instead of
  sending positions that a slow cover is still travelling to after the release.
  (Issue #37.)
- **A wheel channel can be marked as handled outside the panel**, for a channel
  that an automation or a script drives. The panel then stops presenting it as
  waiting for a binding. A note only; no events or bindings change. (Issue #67.)
- Configurable maximum volume (0–100%, default 100%) for wheel volume bindings,
  available in the panel and native binding form. Other volume controls and
  button actions are unaffected; if they raise the volume above the limit, the
  next wheel rotation clamps it back to the limit or below, including small
  increases during an active scroll.

### Documentation
- Add a recipe for cycling scenes from the Philips Hue app with the BILRESA
  wheel, with warm white on double-press and off on hold.

### Fixed
- **Cover stop and reconnect.** A stop still owed when the Matter connection
  returns is no longer dropped because Home Assistant still shows the cover as
  it was before it moved; a command on the other axis (lift or tilt) no longer
  cancels it.
- **Wheel hold on covers without an open command** keeps stepping the position.
- **Adaptive Lighting.** A rate-limited value waits until the switch has been
  switched off, and is dropped if that fails.
- **Held-button gestures.** A press left unfinished on one button no longer
  makes the next hold on another button of the same remote count as stale.
- **Panel.** Edits made while saved settings reload are kept; hold labels name
  the quantity the hold changes; text colour is not corrected for translucent
  accents.
- **Repairs** for bindings stored before the hold action existed.
- **Adaptive Lighting.** A turn waiting for the switch-off keeps the quantity it
  was made for, a value that is never sent is not the base of the next step, and
  a value is not sent once the switch is on again.
- **Held-button gestures.** A press that has finished no longer lets a hold on
  another endpoint of the same remote count as live.
- **Panel.** A button hold on a cover that cannot stop is shown as doing
  nothing; text colour is no longer corrected for a colour whose blue component
  was read as translucency; unsaved values outside the saved scope survive a
  settings reload.
- **A hold delivered late does nothing.** A hold whose press did not arrive in
  the current Matter connection, or that arrives more than ten seconds after its
  press, no longer starts a ramp, moves a cover or fires a held trigger; its
  release is ignored with it. Events Home Assistant has already handled are
  remembered across a reload and a restart, so the same events delivered again
  are dropped. A press and its hold arriving together still work, and a new hold
  works at once. If a press is lost on the way, hold again.
- **A lost Matter Server is noticed within a second through Home Assistant's
  own Matter client.** The integration looked every five seconds, so a hold
  could keep a lamp ramping or a cover moving that long after the server went
  away, and the button entities stayed available meanwhile.
- **A stop reported as failed is retried after Matter reconnects.** The binding
  awaits Home Assistant's stop-service result and retains the owed stop for at
  most two minutes. A position stop is retried only while the cover still
  reports movement in the hold's direction; tilt state does not expose slat
  movement. Any newer valid Home Assistant command on the same axis targeting
  the cover cancels it, including indirect selectors and `entity_id: all`
  exclusions; a command on the other axis does not. A successful
  service result does not prove physical actuation; the targeted Matter Server
  restart check in `docs/HARDWARE_TEST.md` remains required before stable 0.7.0.
  One movement report received during an in-flight stop preserves at most one
  additional retry if that stop fails.
- **Adaptive Lighting: a queued value keeps its own gesture and quantity.** A
  value waiting out the rate limit is reported against the gesture that made it,
  a value of another quantity (brightness, colour temperature) is sent before the
  new one instead of being replaced, whether the new one arrives just before or
  just after the interval ends, and a switch that still reports `on` after
  `turn_off` completes blocks the value instead of sending it.
- **A press that finishes on another remote endpoint no longer cancels a live
  hold.** A completion event of an earlier gesture on a different endpoint leaves
  the open press alone, and a hold that borrowed another endpoint's press uses it
  up, so a later hold needs a new press.
- **A repeated hold keeps its release.** A hold that was really late (not seen
  starting live) is still dropped with its release, but a valid hold that was
  already accepted and is repeated more than ten seconds in, on its own or
  another endpoint, is not treated as stale, so the release still ends the ramp
  or movement.
- **A command the cover does not support no longer cancels an owed stop.** One
  check (the cover's feature flags, an available cover, the same axis) decides
  it for the binding's own and for external service calls.
- **A ramp value left waiting is dropped when its hold ends.** A value of
  another gesture waiting beside it is still sent.
- **Adaptive Lighting needs a switch that reports `off`.** `unknown` and
  `unavailable` no longer count as switched off, so the value is not sent; a
  switch entity that does not exist is treated as not configured. Nothing waits
  or retries for it.
- **A value that waited keeps the scroll it was made in**, so a newer scroll's
  first batch keeps the first-notch transition.
- **Panel: a save the server confirmed stays shown when the reload after it
  fails.** The panel says so and loads the stored settings before the next save.
  Channel and external-channel switches are tracked per channel, so saving one channel does
  not overwrite another client's change to the other, and the keyboard focus
  returns to the switch after its save.
- **Panel: a button hold at the end of a cover's travel** is described as the
  runtime performs it (the only way left, or no action).
- **Panel: unsaved settings survive a save.** Only the fields actually saved are
  cleared; an edit made while the save or the refresh was running stays unsaved,
  and fields you did not touch take the value from the server.
- **Panel: a button's cover hold is described as the runtime performs it.** It
  never says Tilt (a button hold moves the position), shows a direction only when
  the cover supports it with a stop, and keeps the missing or unavailable target
  warning. Translucent CSS colours, including `color(srgb … / alpha)`, are no
  longer corrected as if opaque.
- **A cover hold does not issue an unsupported direction.** It checks the
  cover's open/close or tilt-open/tilt-close feature before starting movement,
  as well as the matching stop feature.
- **Damaged event-history storage does not prevent startup.** Missing storage
  envelope fields are ignored, and histories for removed Matter nodes are
  pruned without clearing the deduplication history of other live remotes.
- **Primary buttons stay readable in themes that give the accent and its text one
  colour:** the panel writes on them in black or white instead. A theme's own
  `bilresa-on-accent` still wins. (Issue #22.)
- **A Matter event delivered twice acts once.** An event that arrives again with
  the same number and timestamp is ignored. (Issue #92.)
- **No false "cannot connect to Matter Server" repair after a reload.** Reloading
  the integration while the Matter connection was healthy raised that repair 60
  seconds later, because the instance being unloaded still started its
  disconnect timer. A real disconnect still raises the repair after the grace
  period. (Issue #84, pull request #85 by @amodig.)
- **A range limit of `0` is a real limit.** A `number` or `input_number` that stops
  at 0 (for example -10 to 0), or a thermostat whose `min_temp` or `max_temp` is 0,
  was rotated as if that limit were missing: the maximum 0 became 100 and the
  minimum 0 became 7. One notch up on a -10 to 0 number asked for 10, which the
  entity refuses, and one notch down on a thermostat at 1 degree with a minimum of
  0 raised the setpoint to 7. Only a limit that the entity does not report
  falls back to the default now. (Reported in pull request #71.)
- **A number or thermostat with an unusable range is left alone.** When the
  entity reports a range with no room in it (minimum equal to or above the
  maximum, also when one missing limit takes its default, such as a maximum of
  0 with no minimum) or a limit that is not a finite number, turning the wheel
  now sends nothing instead of a value the entity refuses, and a value still
  waiting to be sent is dropped when the range becomes unusable before it goes
  out. Valid ranges, including a limit of 0, behave as before. (Reported in
  pull request #71 by @Hinrixx3026.)

### Changed
- **Compatibility watch and test setup (repository tooling, no change to the
  integration).** A weekly compatibility watch (`tools/compat_watch.py`) keeps one issue open while Home Assistant Core,
  the Matter Server app or matterjs-server has a newer stable release than the one
  last checked, and the weekly pre-release test job uses the test package that Home
  Assistant publishes itself from 2026.11.
- **Repository tooling only, no change to the integration.** Quieter CodeRabbit
  reviews, weekly Dependabot updates, CodeQL code scanning, a release workflow
  that publishes the GitHub pre-release from the matching changelog section of
  a pre-release tag, and a stale-issue workflow for issues waiting for information.

## [0.7.0-rc.7] - 2026-11-09

Pre-release candidate for testing, not a stable release. It fixes two cases in
which a rotation still waiting to be sent switched a light back on after a press
(one binding on one light, and two bindings on one light), and has the
installation guides for the Marketplace of Home Assistant 2026.11. Everything
else is as in `0.7.0-rc.6`.

### Hardware validation pending

This candidate has **not** been validated on physical hardware and has not been
seen in a real Home Assistant. The checks of the earlier candidates remain open,
and these are new:

- **A press after a scroll, one light:** scroll the brightness quickly and press
  at once to switch the light off, or to activate a scene or run actions that
  change it: the light stays as the press left it.
- **Two bindings on one light:** a press of one binding right after a scroll of
  the other keeps the light off (details in `docs/HARDWARE_TEST.md`).

### Documentation
- **Installation through the Marketplace.** From Home Assistant 2026.11 HACS is part
  of Home Assistant and is called the Marketplace. The getting started guides and
  both READMEs describe the Marketplace and keep the HACS steps for older
  versions, including how to pick a pre-release or an earlier version.

### Fixed
- **A press no longer loses to a rotation still waiting to be sent, on a binding
  with one light.** A fast scroll can leave a brightness command queued for a
  moment; a press that switched the light off, a scene or a run of actions could
  be followed by that command, which switched the light on again. A press that is
  really sent, a scene or a configured sequence now cancels the queued rotation;
  a press that cannot run leaves it alone, and a mute or playback press keeps a
  queued volume. Thanks to @Hinrixx3026 (pull request #59).
- **A press no longer loses to another binding's queued scroll.** When two
  bindings control the same light (two channels of one wheel, or two wheels), a
  press, a scene or a run of actions of one of them right after a scroll of the
  other could be followed by the other's last queued brightness, which switched
  the light back on (GitHub issue #63). Such a press now also cancels a rotation
  another binding still has queued for that light; a mute or playback press
  keeps a queued volume, and two bindings scrolling one light behave as before.

## [0.7.0-rc.6] - 2026-11-09

Pre-release candidate for testing, not a stable release. It adds actions by kind
of target (helpers, covers, media players, locks, vacuums and more), a gesture
that runs a whole list of Home Assistant actions set in the panel with Home
Assistant's own action editor, and one binding that dims several lights from one
tracked level (based on a proposal by @cdegut). Everything else is as in
`0.7.0-rc.5`.

### Hardware validation pending

This candidate has **not** been validated on physical hardware and has not been
seen in a real Home Assistant 2026.11 (the automated tests pass on 2026.9.4 and
2026.11.0). The checks of the earlier candidates remain open, and these are new:

- **Run actions:** a double press set to *Run actions* shows Home Assistant's
  action editor in the panel (or the simple list when it cannot load), the
  actions survive a page reload, and a hold set the same way runs them.
- **Actions by kind of target:** a media player offers play / pause, next /
  previous, volume and mute; a cover open, close and stop; an `input_boolean` on,
  off and toggle; an `input_button` press. Try them on the real devices.
- **One binding, several lights:** 3-4 individual bulbs on one channel follow one
  level without jumping to a lagging bulb's level (details in
  `docs/HARDWARE_TEST.md`).
- **Short press of a multi-light binding:** with no short-press target of its
  own, a short press switches all the lights together.
- **Cover and helper actions:** a cover opens, closes and stops, an
  `input_boolean` turns on, off and toggles, an `input_button` is pressed.

**Downgrade note.** A binding that runs actions (or one with several lights)
is stored in a form that `0.7.0-rc.5` and earlier do not read in full: if you
go back to `rc.5` and save such a binding there, its list of actions is
dropped and cannot be restored by upgrading again. Write the actions down (or
keep a backup) before going back, and do not edit those bindings on `rc.5`.

### Added
- **One binding can dim several lights.** In a brightness, colour-temperature or
  colour binding the rotation target accepts several lights, in the panel and in
  the setup form (which offers the several-entity picker only in a light mode).
  The binding keeps one level and sends that same value to every light in one
  call; the lights are read back only when nothing is tracked, as a light group
  would read them (on while any is on, the mean level of the lit ones). A bulb
  that reports late, mid-fade, is treated as catching up, so a slow bulb no
  longer makes the next scroll jump to its level; a light that settles somewhere
  else is an outside change. The tracked level also ends after 30 seconds
  idle, when every light is switched off, after a press that acts on one of the
  lights and when the lights rejected a command. Scrolling also switches on a
  light of the set that is off (as a light group does), colour temperature stays
  within the range every available light supports (nothing is sent when no
  value suits them all), and in colour mode every light gets the same hue and
  saturation, starting from the mean of the lit ones. An unavailable light is
  left out and realigned by the next command, also when it was already
  unavailable at start. **New behaviour of multi-light bindings:** without a
  separate short-press target a short press switches all the lights together
  (off while any is on, otherwise on); a separate target still wins and a
  binding with one target is unchanged. A binding with one target is stored and
  behaves as before. Based on a proposal by @cdegut (pull request #45); related
  to GitHub #9, but a group entity as a single target is untouched. **Downgrade
  note:** a binding with several lights is stored as a list, which `0.6.1` and
  earlier do not read; remove or edit such a binding before going back.
  Colour temperature at its limit also switches on a light that is off, a light
  without Kelvin bounds counts with the fallback range, colour mode keeps the
  saturation it started with while the lights acknowledge, the setup form
  redraws its target picker when the mode changes to or from a light mode, and
  the overview names the short press of such a binding instead of "No action".
  A press or a run of actions cancels a rotation still queued and, after a
  press that switches the lights off, a quick scroll no longer relights them; a
  failed older call no longer discards a newer level, a light at another level
  still gets the value at a limit, one light off its path takes over even in the
  middle of a scroll, and a hue half way round counts on the path either way.
- **A gesture can run Home Assistant actions, set in the panel.** *Run actions*
  is a choice for a short press, double press, triple press and hold. The panel
  shows Home Assistant's own action editor (the one automations use) when it can
  load it, the first time one is opened, and otherwise a simple list (an action, its
  entities, its data as JSON, and the whole list as JSON) that edits the same
  data. A gesture set to run with no actions cannot be saved. See the bindings
  guide. Below is how they run. A short press, double press, triple press or hold set
  to *Run actions* runs a list of actions written the way an automation writes
  them. They are checked with Home Assistant's own schema when the binding is
  saved (a mistake is refused with a field error) and again when they are built,
  so a device action or condition is resolved too; a sequence that no longer
  validates is reported in the live activity, not raised. Runs of one gesture are
  queued in order (at most 5 runs at once: one running, four waiting) so two quick presses do not interleave, and
  each run is told `gesture`, `presses`, `channel`, `endpoint` and `device` as
  variables. Running ones are stopped when the binding is unloaded. The native
  form keeps the sequences of a binding it edits or copies. Diagnostics hide them
  (they may hold tokens). A sequence belongs to its gesture: it is dropped when
  the gesture is set to something else, and *Run actions* on a short press rules
  out scene cycling and the fast and instant responses like any double press.
  Bindings saved before are unchanged. Addresses GitHub #17 and BILRESA-8.
- **A gesture can do more than toggle, turn on and turn off.** The action list now
  depends on the target: a media player has play / pause, next and previous track,
  volume up and down and mute / unmute; a cover open, close and stop; a vacuum
  start, pause, stop, return to dock and locate; a lock *lock*; a button *press*;
  an automation *run*; a select or input select next, previous, first and last
  option; an input number increase and decrease; a fan speed up and slow down; a
  valve close and stop; a siren turn off. The panel, the native form, the live
  activity and the gesture ledger use the same table, and the panel warns beside
  *Open* and *Toggle* for a garage door or a gate. Mute asks for the opposite of
  what the player reports and is skipped when it does not say. **Left out on
  purpose:** unlocking, opening or toggling a lock, turning a siren on, opening a
  valve and disarming an alarm (see the bindings guide). A button that was never
  pressed (state `unknown`) is pressed all the same. Bindings saved before keep
  working as they were: a lock, a siren, a valve, a button or an automation
  could not be the target of a gesture until now. Addresses GitHub #17.

### Documentation
- **A weekly compatibility watch** (`tools/compat_watch.py`, workflow `compat-watch.yml`,
  `.github/compat-baseline.json`): one issue, "Compatibility watch", is kept open
  while Home Assistant Core, the Matter Server app or matterjs-server has a newer
  stable release than the one last checked, with a checklist. It only reports.
- **Two developer tools** (`tools/check.py`, `tools/pr_watch.py`) and a "Working
  method" section in `AGENTS.md`: all local gates in one command with one line
  each, and a pull request's checks and review comments in one command.
- **The scroll limitation is explained plainly** (how-it-works guide, English and
  Czech): the wheel sends a running total about every 0.5–1 s, what the
  transition does and does not hide, and that the cap of 8 notches belongs to
  Home Assistant's own Matter integration, not to this one.

## [0.7.0-rc.5] - 2026-10-29

Pre-release candidate for testing, not a stable release. It adds an action for
every press gesture (scripts are told which gesture started them), the panel
theme variables, the fix for the Home Assistant freeze on Matter attribute
updates (GitHub #21), and the split documentation with a recipe for the
`short_release` event. The smooth-dimming blueprint is removed. Everything else
is as in `0.7.0-rc.4`.

### Hardware validation pending

This candidate has **not** been validated on physical hardware and has not been
seen in a real Home Assistant. The checks of the earlier candidates remain open
(listed under those versions), and these are new:

- **An action per gesture:** a double press, triple press and hold each toggle,
  turn on or turn off their target; a script offers Run, Stop and Toggle with Run
  pre-selected; a script run by a gesture receives `gesture`, `presses`,
  `channel`, `endpoint` and `device` (read them in the script's trace).
- **The freeze fix (GitHub #21):** on an install with many Matter nodes, fading
  many lights at once no longer stalls Home Assistant; only a real install shows
  this, the unit tests do not.
- **Theme variables (GitHub #22):** `bilresa-accent` and `bilresa-on-accent` change
  the panel's accent and the label on it, and a theme that sets neither looks as
  before.

### Added
- **Each press gesture has its own action on its target.** A double press, a
  triple press and a hold can now toggle, turn on or turn off their target, as
  the short press always could. For a script the choices are named *Run script*,
  *Stop script* and *Toggle script*; for a scene only *Run scene* exists. The
  panel pre-selects *Run* when a script or a scene is chosen, and the native flow
  has the same selects (the short press's too), which leave a new script or
  scene on *Run* when you do not choose; a copied binding keeps what its source
  does. A binding saved before this has no action stored and keeps toggling. Two gestures have no action of their own: scene cycling replaces
  the short press's action, and a hold set to ramp the light acts on the
  rotation target.
- **A script run by a gesture is told which gesture started it**, in the
  variables `gesture`, `presses`, `channel`, `endpoint` and `device`. Toggle and
  Stop cannot pass variables (`script.toggle` has none).
- A README section "Scenes and scripts as targets" with the table of what each
  action does and an example script.
- **The panel has two variables a theme can set**, `bilresa-accent` and
  `bilresa-on-accent` (GitHub #22). A theme that sets Home Assistant's
  `state-icon-color` and `text-primary-color` to one colour, as some
  light-on-dark themes do, left the label of a primary button ("Save binding",
  "Add a control binding") as bright as its fill. The accent still defaults to
  `state-icon-color` and the label to `text-primary-color`, so nothing changes
  for a theme that does not set them. The README says how.

### Documentation
- **A recipe for `short_release`** (events-and-automations guide, English and
  Czech): a short release turns a light on or shifts its colour, a double click
  restores warm white and a hold turns it off. Contributed by @amodig in
  [#23](https://github.com/Vituhlos/ha-ikea-bilresa/pull/23), tested on an E2490
  with `v0.6.2-rc.2`; the missed clicks he saw are not fixed by it.
- **The README is now a short overview, and the manual is six guides per
  language.** `README.md` and `README.cs.md` keep the title, the status, the
  highlights, a three-step quick start, what works with what, and a table of the
  guides. The text that was in one long README moved, unchanged apart from its
  links, to `docs/en/` and `docs/cs/`: getting started, the panel, control
  bindings, events and automations, troubleshooting, and how it works with the
  limits and the roadmap. `docs/README.md` indexes the guides and the developer
  notes. `tests/test_docs.py` fails on a broken link or heading, on a guide that
  exists in one language only or has a different structure in the other, and on
  a README that grows past 160 lines.
- **The documents name nothing from one household.** Examples use placeholders
  (`light.example`) and measurements say what kind of device they were taken
  on instead of naming one; the guides tell the reader that an entity id comes
  from the device's name and will differ. A test fails when a document names an
  entity id that is not a known placeholder, a local Windows path, a NAS backup
  agent id or an IP address.
- **The README (English and Czech) describes the panel and the entities.** New
  sections: the BILRESA panel (overview, a device's tabs, the editor, the dial,
  language and themes), the dial and button entities of every wheel channel, and
  the smooth-dimming blueprint with an import button. The feature list, the
  "how it works" diagram and the table of contents match what the integration
  does now, the roadmap says what is stable, what is in pre-release and what is
  planned, and the limitations name the two things people ask about (one entity
  or one script per gesture; the panel is for administrators).
- The claim that the integration "never sends commands to devices" is
  replaced by what is true: nothing is written to the Matter network, and a
  binding acts through Home Assistant services on the entities you choose.

### Changed
- The gesture ledger and the live activity say *Run*, *Stop* or *Toggle* for a
  script, and *Run* for a scene. "Turn target off" is refused for a scene on
  every gesture, not only the short press.

### Removed
- **The smooth-dimming blueprint** (`blueprints/automation/ikea_bilresa/`).
  The control bindings in the panel do the same and more (acceleration, a
  brightness range, scenes and scripts, every gesture); the YAML example in the
  events-and-automations guide shows the automation form. An automation already
  created from the blueprint keeps working, because Home Assistant keeps its own
  copy of the file.

### Fixed
- **A Matter attribute update no longer scans every node.** With Home Assistant's
  core Matter client as the event source, every attribute update from any Matter
  device converted every node to a mapping and walked every attribute of every
  node, on the Home Assistant event loop, to find the BILRESA switch positions.
  On an install with 63 nodes and about 15,000 attributes, fading a dozen lights
  at once stalled Home Assistant for one to two minutes and the Supervisor
  watchdog restarted Core (GitHub issue #21). The attribute paths are now found
  once per node and read again when a node's attribute table is replaced or
  changes size, and in any case every 30 to 60 seconds; an update reads the few
  position values it needs; a node that is removed is dropped from the cache at
  once. The same events are forwarded as before. The dedicated WebSocket source was not
  affected.

## [0.7.0-rc.4] - 2026-10-25

Pre-release candidate for testing, not a stable release. It adds scenes and
scripts as gesture targets and fixes scene cycling, moves the link card for the
community label tool into the info row, and adds a compatibility table and a
"no events" guide to the READMEs. Everything else is as in `0.7.0-rc.3`.

### Hardware validation pending

This candidate has **not** been validated on physical hardware, and the panel
changes have been seen only in the offline panel preview, not yet in a real Home
Assistant. The checks of `0.7.0-rc.2` and `0.7.0-rc.3` remain open (listed under
those versions), and these are new:

- **Scene and script targets:** a double press, triple press or hold aimed at a
  scene runs it; a short press on a script toggles, turns on or turns off; a
  second press on a running script stops it; "Turn target off" is refused for a
  scene; the live activity says "Run" for a scene.
- **Scene cycling** now runs a scene that was never activated.
- **Link card in the info row** on a wide pane and on a phone.

### Added
- **A scene or a script can be the target of a press, double press, triple
  press or hold.** A scene is run with `scene.turn_on`, whatever the gesture
  asked for, because it has no `toggle` or `turn_off` service; a short press set
  to "Turn target off" is therefore refused for a scene, in the panel and in the
  native flow, and the gesture ledger and the live activity say "Run". The
  native form no longer calls the double and triple press "toggle entity", and
  the hold option reads "Toggle target (a scene is run)". A script is toggled,
  turned on or turned off like any other target, so a second press can stop one
  that is still running.
- **A compatibility table in both READMEs.** It says, path by path, what is
  Supported, Unsupported or Not verified, with the evidence for each: the
  remote works through Home Assistant's Matter integration; ZHA and
  Zigbee2MQTT cannot be the way the remote reaches Home Assistant, but their
  lights can be targets. A line about the Thread network joins the
  requirements.
- **A step-by-step guide for "connected, but no events"** in the
  troubleshooting section of both READMEs: the core Matter event entities,
  the panel's Live test and Diagnostics, the selected and the switched-off
  channel, and what to put in a bug report.

### Fixed
- **A scene that was never activated is no longer skipped.** A fresh scene
  reports the state `unknown`, which the binding treated as unavailable, so
  scene cycling skipped it with a warning until it had been run once by other
  means. A scene or a script is now unreachable only when it is missing or
  `unavailable`; a light or a switch reporting `unknown` is still skipped, as
  before.

### Changed
- **The link card for the community label tool moved to the top.** It was at
  the foot of a device's page; it is now in the info row under the title, above
  the tabs, on both the wheel's and the dual button's page. On a wide pane it
  sits at the right end of that row; on a narrow one, such as a phone, it is a
  slim full-width row under the info text, and "opens in a new window" is no
  longer drawn there but is still read by a screen reader. The bottom of the
  page has no card any more.

## [0.7.0-rc.3] - 2026-10-25

Pre-release candidate for testing, not a stable release. It changes two things
in `0.7.0-rc.2`, both found on the owner's phone: the page colour showing above
the header bar, and the link card for the community label tool. Everything else
is as in `0.7.0-rc.2`.

### Hardware validation pending

This candidate has **not** been validated on physical hardware, and the two
changes below have been seen only in the offline panel preview, not yet in a real
Home Assistant. The checks of `0.7.0-rc.2` remain open (listed under that
version), and these are new:

- **Header on a phone:** the white bar reaches the top edge with no band of page
  colour above it, and the title sits below the status bar or notch, with a
  theme that pads the panel and with one that does not.
- **Link card:** outlined, with room above it, a round tinted icon and an arrow
  out; hover, pressed and keyboard focus are visible; it opens the tool in a new
  window.

### Changed
- **The link card for the community label tool is lighter.** It is only
  outlined, so it no longer looks like one more control beside the channel
  cards, and it sits further below them. A tinted round icon, an arrow out,
  a clear hover, pressed and keyboard-focus state, and the words "opens in a
  new window" in the link itself instead of hidden text.

### Fixed
- **No band of page colour above the header.** With a theme that pads the
  panel (the usual case on a phone), the page colour showed above the white
  header bar. The strip is now painted in the header's own colour, so the bar
  reaches the top edge, and the space the theme's inset already leaves for the
  status bar or notch is no longer added a second time.

## [0.7.0-rc.2] - 2026-10-25

Pre-release candidate for testing, not a stable release. It adds to
`0.7.0-rc.1` the binding editor rework by Liquidmasl (pull request #11), three
fixes to it that review turned up, Czech wording fixes and a link to a
community tool for labels. Everything else is as in `0.7.0-rc.1`, which in turn
is the redesigned panel together with everything in `0.6.2-rc.2`.

### Hardware validation pending

This candidate has **not** been validated on physical hardware, or in more than
the offline panel preview. The checks of `0.7.0-rc.1` remain open (the
redesigned panel, `short_release`, disabled channels, the Issue #9 light group),
and the new editor adds these:

- **Binding editor:** save a binding for a wheel channel and for a dual-button
  button through the new editor and confirm it applies; choose "Cycle scenes",
  then another short-press action, and confirm the scene list goes with it;
  choose the Fast and Instant responses and confirm the gestures they rule out
  are dimmed and cleared; reject a save on purpose (a rotation limit out of
  range) and confirm "More rotation settings" opens.
- **Discard:** an untouched editor closes at once, one with changes asks for a
  second press, and keyboard focus stays on the button.
- **Phone width and themes:** the editor and the new card at about 400 px, in a
  light, a dark and a custom theme.
- **Czech wording:** read the new editor texts as a native speaker.
- **Community link:** the card at the bottom of a device page opens the tool in
  a new tab.

### Changed
- **The binding editor shows what will run.** Rotation and every press
  gesture are their own section, in the order and with the icons of the
  channel's summary. Each gesture has an Action and a Target.
  - "Cycle scenes" is a short-press action with its scene list as the target;
    the list no longer sits beside a short-press action that it silently
    replaced.
  - Double and triple press choose between toggle and no action.
  - A wheel's hold ramp no longer offers a hold target it never used.
  - The short-press response sits with the short press. A response that rules
    gestures out (fast release: double and triple press; instant: those and
    hold) dims them with a note instead of failing on save.
  - The rotation limits sit behind "More rotation settings" in Rotation; the
    "Advanced options" group is gone.
- **Editing no longer shifts the page.** Labels sit above every field, as in
  Home Assistant's own pickers. While editing, Save and Discard take the place
  of Edit at the same width. Discard closes an untouched editor at once and
  asks for a second press when there are unsaved changes.
- **Reading a channel is quicker.** Each row reads "action · target", and
  the dots line up across every card. A switched-off channel fades and says
  so in its header without growing. Wheel channels show the three channel
  LEDs; dual-button cards show which half of the button they are.
- **Three things are gone from a channel card.** The "Active" label beside
  the on/off switch, the "Saved" text that appeared next to it, and the
  "Add an action" row under the gesture rows. The switch shows its own
  state, and Edit is the way to add an action.
- **Czech wording of the editor.** "Procházet scény" for cycling scenes, as
  the channel summary already says; "Pro plynulou změnu musí být cílem
  podržení světlo." for the ramp error; and "Počkat, jestli nepřijde další
  stisk" for the response that waits for a second press, so the short-press
  section no longer offers a "jednoduchý stisk".

Stored bindings and runtime behaviour are unchanged.

### Added
- **A quiet link to a community tool for labels.** The bottom of a wheel's or
  a dual button's page has one card, "Design labels for your switches",
  naming a web tool by Liquidmasl (<https://bilresa.marcel1.com/>). It
  opens in a new tab and nothing is sent to it: no query string, nothing about
  your devices or entities, and nothing is embedded in the panel. Both
  READMEs have a short "Community tools" section with the same link.
- **An optional way to support the project.** The READMEs have a short note
  with a Buy Me a Coffee button, and `.github/FUNDING.yml` lets GitHub show
  its Sponsor button once Sponsorships is enabled for the repository. It is
  entirely optional and the integration is not affected.

### Fixed
- **A short-press target that nothing uses no longer shows as missing.** A
  channel that cycles scenes, or whose short press does nothing, ignores its
  stored short-press target, and the editor shows no field for it. If that
  entity was deleted, the channel still reported a missing target that could
  not be seen or cleared. The channel's health now leaves such a target out,
  and the editor drops it from the draft, so the next save removes it.
- **A rejected save that marks a rotation limit opens "More rotation
  settings"**, so the field named in the message can be seen.
- **Keyboard focus stays on the Discard button** when the editor redraws after
  the first press.
- **Internal keys in error messages.** The editor showed
  `validation_target_required` and `validation_ramp_requires_light` instead
  of their messages; it now shows the texts, in English and Czech.

## [0.7.0-rc.1] - 2026-10-25

Pre-release candidate for testing, not a stable release. It joins the
redesigned panel from `0.6.1-rc.1` and `0.6.1-rc.2` (not in any stable
release) with everything in `0.6.2-rc.2`: the Issue #9 brightness-group fixes,
the `short_release` bus event and the disabled-channel fix. The binding editor
rework proposed in pull request #11 is **not** included.

Anyone on `0.6.1-rc.2` who updates to `0.6.2-rc.2` goes back to the old panel
layout; this candidate keeps the new one.

### Hardware validation pending

This candidate has **not** been validated on physical hardware. The checks of
`0.6.2-rc.2` remain open, and the redesigned panel adds one:

- **Redesigned panel:** open it on desktop and on a phone, in a light, a dark
  and a custom theme, and switch the profile language (the layout is described
  under `0.6.1-rc.1` and `0.6.1-rc.2`).
- **B/F — short_release:** verify the bus event on the E2490 wheel and the
  E2489 dual button, including normal short releases and releases within
  multi-press sequences.
- **C — disabled channels:** confirm Fast release and Instant bindings do
  nothing while a wheel channel is disabled, then respond immediately again
  after that channel is re-enabled.
- **Issue #9 — Zigbee2MQTT light group:** reproduce the reporter's setup
  (Home Assistant 2026.10.2, Zigbee2MQTT 2.7.2, 3–4 bulbs, step 3, perceptual
  curve, minimum 1, transition 0.8) and check for stale-level jumps and
  steppy dimming on small batches. Keep Issue #9 open until the reporter
  confirms the result.

### Changed
- Panel layout, language handling and the compact cards: see `0.6.1-rc.1`,
  `0.6.1-rc.2` and `0.6.1`.
- Everything else from `0.6.2-rc.1` and `0.6.2-rc.2` is part of this candidate.

## [0.6.2-rc.2] - 2026-10-25

Pre-release candidate for testing, not a stable release. Includes the Issue #9
brightness-group fixes from RC1 plus the button-event and disabled-channel
fixes below.

### Hardware validation pending

This candidate has **not** been validated on physical hardware. The following
checks remain open:

- **B/F — short_release:** verify the bus event on the E2490 wheel and the
  E2489 dual button, including normal short releases and releases within
  multi-press sequences.
- **C — disabled channels:** confirm Fast release and Instant bindings do
  nothing while a wheel channel is disabled, then respond immediately again
  after that channel is re-enabled.
- **Issue #9 — Zigbee2MQTT light group:** reproduce the reporter's setup
  (Home Assistant 2026.10.2, Zigbee2MQTT 2.7.2, 3–4 bulbs, step 3, perceptual
  curve, minimum 1, transition 0.8) and check for stale-level jumps and
  steppy dimming on small batches. Keep Issue #9 open until the reporter
  confirms the result.

### Added
- **`short_release` on the `ikea_bilresa_event` bus.** An automation can now
  react the moment a short button press is released instead of waiting for
  the multi-press window to close. It is opt-in and bus-only: it fires for
  every short release (also inside a double or triple press), the completed
  `press` event still follows, and event entities, `ikea_bilresa.*` triggers,
  direct bindings and the panel live feed are unchanged. A disabled channel
  stays silent. Ported from PR #5 by @amodig.

### Fixed
- **A disabled channel no longer runs Fast release or Instant bindings.** The
  internal button signal behind those modes was sent before the
  channel-enabled check, so a binding on a disabled channel could still run
  its single-press action. Enabled channels and the dual button respond as
  before.

## [0.6.2-rc.1] - 2026-10-25

Pre-release candidate for hardware validation of Issue #9. This is not a stable release.

### Fixed
- **Brightness no longer jumps to a stale level while scrolling a light
  group.** A group entity has no single true brightness — a Zigbee2MQTT
  group republishes whichever member bulb answered last, so during a fade
  its state wanders to values nobody sent. Each of those reports used to
  reset the tracked target mid-scroll, and the next notch restarted from a
  stale member level. Mid-scroll reports are now recorded and ignored
  instead. A later report after the scroll quiets down re-syncs the
  target, but there is a known limitation: if a real external change is
  reported only during the active scroll and never reported again, it can
  be ignored; a new gesture within the freshness window may briefly start
  from the previous tracked target. (Issue #9)
- **Slow scrolling fades smoothly again.** The configured transition was
  scaled by batch size, so the one-to-three notch batches a slow scroll
  produces were spread over a fraction of the configured value and each
  step landed as a visible jump. Batches after the first of a continuous
  scroll now travel the whole configured transition; the first batch of a
  scroll stays immediate. (Issue #9)

## [0.6.1] - 2026-10-24

A fix release on top of 0.6.0. The redesigned panel that was published as
`0.6.1-rc.1` and `0.6.1-rc.2` is not in it: that work continues as 0.7.0.

### Fixed
- The editor showed the raw keys `validation_target_required` and
  `validation_ramp_requires_light` instead of their messages.
- **The panel speaks the language of the user looking at it.** It used the
  Home Assistant instance's language, so a user who had chosen English in
  their profile on a Czech instance saw a Czech panel inside an English
  interface. Every language now ships with the panel, which picks the user's
  own (falling back from a regional tag such as `en-GB` to `en`, and to the
  instance's language when the panel does not speak the user's). The gesture
  and action names the server builds follow the same choice, and switching
  language in the profile takes effect without a reload.
- Durations in the live test use the user's number format (`2,25 s` in Czech);
  they were always formatted in English.

## [0.6.1-rc.2] - 2026-10-18

### Changed
- **The device page is more compact.** Content is at most 880 px wide instead
  of 1100 px. A channel without a binding is one line ("Channel 2 · Not
  configured" with its switch and "Add a binding") instead of a large card
  with a paragraph. Each channel's on/off switch sits on its own card, so the
  separate "Active channels" card is gone. The dial's two values are stacked
  in a bounded column, and its description is shorter.

## [0.6.1-rc.1] - 2026-10-18

### Changed
- **An opened wheel or dual button is now a Home Assistant subpage.** The
  header shows a back arrow and the device's name, the second sidebar listing
  every BILRESA device is gone, and every channel or button is its own card on
  one page instead of being picked from the 1 / 2 / 3 circles. This is how
  HACS, the KNX panel and Home Assistant's own device pages are built.
- Overview rows lead with the target ("Kitchen counter") instead of the mode,
  which was the same on every row.
- "Connected" is shown only when a device is not connected; the overview's
  title and "N connected" line are gone.
- A switched-off channel says so on its card.
- "Add an action" is a button with a plus instead of underlined text.

## [0.6.0] - 2026-10-18

The first stable release since 0.5.0. Everything below this section was
published as pre-releases `0.5.7-rc.4` to `0.6.0-rc.17`; their entries keep
the detail. This section is the summary for anyone coming from 0.5.0.

**Before upgrading:** it needs Home Assistant **2026.8 or newer**, and its
first start removes duplicate BILRESA devices from the device registry, which
cannot be undone without a backup. Take a backup first.

### Breaking
- **Device triggers were removed** ("Channel 1 scrolled up" on the device
  page). Since Home Assistant 2026.8 a device belongs to one integration, and
  the wheel's device belongs to core Matter. Replace them with the new
  automation triggers below; **Settings → System → Repairs** lists the
  automations that still use one. Automations on the event entities, on the
  blueprint or on the `ikea_bilresa_event` bus event are unaffected.
- `device_id` in the `ikea_bilresa_event` bus event names the core Matter
  device. Filtering by `node_id` is unaffected.

### Added
- **The BILRESA dual button (E2489):** both buttons get events, automation
  triggers and bindings.
- **The BILRESA panel** in the sidebar: an overview of every wheel and button,
  a binding editor that uses Home Assistant's own entity picker, sliders and
  switches, a live test of every gesture, and diagnostics.
- **More binding targets and gestures:** a wheel can also control a media
  player's volume, a cover, a thermostat, a fan, or a number; double and
  triple press can toggle their own targets; a scene list cycles on a short
  press.
- **Automation triggers for every gesture** (`ikea_bilresa.rotated_up`,
  `rotated_down`, `pressed`, `double_pressed`, `triple_pressed`, `held`,
  `released`), targeting the wheel's channel or the button's entities.
- **Per-channel dials and switches**, and a per-wheel switch to ignore a
  selector position entirely.
- Optional perceptual step placement for brightness.
- Czech translation of the integration and the panel; entity names are
  translated.

### Fixed
- **Every wheel and dual button appeared twice on Home Assistant 2026.8 and
  newer.** Entities now attach to the core Matter device, and the duplicates
  are removed on the first start.
- The first notch of a rotation acts immediately, without waiting for the
  device's first count (about half a second).
- Scrolling no longer loses steps against a light that reports its state late
  or dims gradually, and bursts of commands are coalesced.
- The dual button's overflowing press count is no longer read as a single
  press.

### Changed
- Minimum Home Assistant is 2026.8.0 (was 2026.6.0).

## [0.6.0-rc.17] - 2026-10-04

### Fixed
- In the panel, the number beside a slider now follows the slider. In rc.16
  the slider moved and the number kept showing the old value until the form
  was saved or redrawn; the value that was saved was the slider's.

## [0.6.0-rc.16] - 2026-10-04

### Changed
- **The binding editor in the panel uses Home Assistant's own controls.**
  Entities are chosen with the entity picker (search, icon, area), numbers
  with a slider that shows the unit, choices with Home Assistant's dropdown.
  When a frontend does not provide these, the panel falls back to its own
  controls.
- **Scenes are an ordered list.** Add, remove and move scenes up or down; a
  short press cycles through them in that order. The previous multi-select
  could not show or change the order.
- **Editing replaces the summary** instead of opening below it. Gestures with
  no action are one "add an action" row, and hold and release are one row.
- **"Channel behaviour" is now two cards.** "Active channels": a switch
  applies at once. "Dial": explains what the dial is and has its own Save.
- The binding's and the dial's step and acceleration have different names,
  and acceleration says what 0 % means.
- "Delete binding" sits apart from Save and Cancel.

### Fixed
- The panel header no longer moves on scroll in a theme that adds padding
  around the panel.
- The advanced options no longer close each time a field in them changes.
- Turning a wheel while a field is in use no longer rebuilds the form under
  it.

## [0.6.0-rc.15] - 2026-10-04

### Fixed
- **The panel no longer raises a false alarm for a target that is only
  unavailable.** A bulb switched off at the wall used to put a permanent
  "repair the binding" banner on the overview. The panel now tells an entity
  that is unavailable (shown as plain text beside its name) from one that no
  longer exists in Home Assistant (banner and warning, as before). A target
  whose state is `unknown`, such as a scene that was never activated, is no
  longer flagged at all.
- A channel or button with several targets now names the target that has
  the problem instead of marking its first target or "2 targets".

### Changed
- **Czech wording is unified.** Every Czech text now addresses the reader
  formally, as Home Assistant's own Czech translation mostly does; the
  integration's settings used the informal form while the panel used the formal
  one. A wheel detent is "cvaknutí" everywhere (it was also "zub" and "zářez"),
  double and triple press are "dvojitý stisk" and "trojitý stisk", acceleration
  is "zrychlení", and leftover English words ("scroll", "dual button") are
  gone. Covers, media players and the Matter Server app use the names Home
  Assistant gives them in Czech. English texts are unchanged.

## [0.6.0-rc.14] - 2026-10-03

### Added
- **Optional perceptual step placement for brightness bindings.** A notch that
  is a fixed percentage of the 0-255 range is not a fixed size to the eye: it
  looks larger near the bottom of the range, which is part of why fast
  scrolling can read as stepped. A binding can now place its steps on the
  perceptual (CIE L*) scale instead. It changes only where this integration
  puts its own steps and lands on the same final value. Linear stays the
  default and existing bindings are untouched; leave it linear if the lamp
  already evens out its own dimming. Brightness only.
- **Automation triggers for every gesture.** Seven triggers
  (`ikea_bilresa.rotated_up`, `rotated_down`, `pressed`, `double_pressed`,
  `triple_pressed`, `held`, `released`) that target the wheel's `Channel`
  entities or the dual button's `Button` entities. Home Assistant offers them
  in the automation editor wherever those entities are, including on the core
  Matter device. A target naming the whole device reacts to this integration's
  entities only, not to core Matter's own event entities on the same device.
- **Entity names and gesture names are translated.** `Channel 1`, `Dial 1` and
  `Button 1` were English text written into the code, so they stayed English
  on every instance. They now come from the translations, as do the names of
  the seven gestures and of the `notches`, `presses` and observed-duration
  attributes. Czech follows the wording Home Assistant itself uses.
- A Repairs notice that lists the automations still using a removed device
  trigger and says what to replace it with. It clears by itself.

### Removed
- **Device triggers** ("Channel 1 scrolled up" on the device page). Since Home
  Assistant 2026.8 a device trigger works only on a device its own integration
  owns, and the wheel's device belongs to core Matter. **Automations that use
  one stop working and must be switched to the new triggers above**; Repairs
  names them. Automations built on the event entities, on the bundled
  blueprint or on the `ikea_bilresa_event` bus event are unaffected.

### Fixed
- **Every wheel and dual button appeared twice in Home Assistant 2026.8 and
  newer.** Home Assistant 2026.8 made each device belong to a single
  integration. This integration used to add itself to the core Matter device;
  the new registry answered that by forking a second device of the same name,
  and scattered the BILRESA entities across the two. The entities now attach
  to the Matter device by reference, which is the pattern Home Assistant
  prescribes, so there is one device per wheel again. Existing installations
  are repaired on the first start: entities are moved onto the Matter device,
  keeping their entity IDs, and the empty duplicate is removed. A duplicate
  that still carries an entity from somewhere else, such as a helper you
  attached to it, is left in place and reported in the log.
- The integration no longer calls device registry functions that Home
  Assistant has scheduled for removal in 2027.8 to 2027.10, and no longer logs
  the corresponding warnings.

### Changed
- `device_id` in the `ikea_bilresa_event` bus event now names the core Matter
  device when the wheel is linked to one. On Home Assistant 2026.8 and newer it
  previously named the duplicate. An automation that filters this event by
  `device_id` needs the new ID; filtering by `node_id` is unaffected.
- The integration no longer writes its own identifier onto the core Matter
  device, and removes the one earlier releases wrote.
- A wheel commissioned while Home Assistant is running is moved onto its
  Matter device as soon as core Matter creates it, without a reload.
- Displayed entity names follow the instance language. Existing entity IDs are
  kept. On a new installation Home Assistant derives entity IDs from the
  translated name where it does so for the language, for example
  `event.<wheel>_kanal_1` on a Czech instance.
- **Minimum Home Assistant is now 2026.8.0** (was 2026.6.0). Home Assistant
  2026.8 changed the device registry so that each device belongs to one
  integration; the upcoming device-link rework targets that model only. The
  test suite now runs against Home Assistant 2026.9.4.

## [0.6.0-rc.13] - 2026-08-02

### Fixed
- **Saving a wheel's channel settings failed on the first attempt for every
  wheel.** A wheel with nothing stored yet has no revision token, and the panel
  sent it as `null` rather than leaving it out, which the command's schema
  rejected. The panel now omits the token when there is none; a missing token
  still means "I expect no stored settings", so a settings entry created from
  another panel meanwhile is reported as a conflict rather than overwritten.

## [0.6.0-rc.12] - 2026-08-02

### Fixed
- The panel's channel-behaviour settings rendered as a bare form on the page
  background with default browser controls. It is now a card beside the channel
  workbench, using the panel's own field shell, action button and theme tokens,
  as `docs/PANEL_DESIGN.md` requires.

## [0.6.0-rc.11] - 2026-08-02

### Added

- **Per-channel dials** — every selector channel gets a `number` entity with a
  **1–100 range** that scrolling moves in real time. It survives restarts and
  can also be set from the UI or `number.set_value`, so a channel is useful on
  its own without configuring a binding.
- **Per-channel button switches** — each channel's centre button flips its own
  `switch` entity on a single press. Double press, triple press and hold keep
  firing their own events.
- **Per-wheel channel settings** — a channel can be switched off entirely. A
  disabled channel is ignored completely: no bus event, no automation trigger,
  no binding and no entity movement, so an accidental flip of the selector does
  nothing at all. Each wheel also carries its own dial step and acceleration.

### Changed

- The scroll accelerator moved out of `binding.py` into
  `channel_controls.ScrollAccelerator`, shared with the new dials so one
  `Acceleration` setting means one thing across a wheel. Behaviour is
  unchanged.

## [0.6.0-rc.10] - 2026-07-29

### Changed
- **Bursts of rotation commands are now coalesced.** A fast scroll could
  calculate a new absolute value every ~110 ms. Captured on hardware, fourteen
  service calls in 4.3 seconds left a Shelly Plus 0-10V silent for seventeen
  seconds and stopped 68 brightness units short of the value it was last sent —
  the commands never landed. Because these values are absolute, intermediate
  ones are redundant: the first command of a burst is still sent immediately,
  and further ones within a short interval replace a queued send instead of
  adding to it. A queued send always fires, so the final target of a gesture is
  never the one dropped. On the recorded hardware sequence this is 13 calls
  instead of 21, ending on the identical value.
  This is a mitigation, not a proven fix: seventeen seconds of silence may have
  a cause beyond command volume.

## [0.6.0-rc.9] - 2026-07-29

### Fixed
- **Scrolling no longer loses steps against a target that dims gradually.**
  A dimmer with its own fade — and a Zigbee bulb with a default transition, and
  a cover motor mid-travel — reports values *between* the ones we sent. Those
  were read as somebody else changing the target, so the calculated value was
  thrown away and the next notch restarted from wherever the device had got to.
  Captured on the owner's hardware, one such rebase discarded nine notches at
  once, and because the device lags, scrolling down made the brightness jump
  back up.
  A report is now recognized by the path the target is travelling — from where
  it last reported towards the newest value we sent — instead of by matching a
  value we sent. A report off that path is still treated as an outside change
  and still takes effect immediately.
  Known limitation: a light *group* reports the average brightness of its
  members, which no such path describes; a group target can still rebase
  unexpectedly.

### Added
- The rotation trace records arriving actions before any filter, so a notch
  dropped on the way in is visible in a capture rather than simply absent, and
  a capture now carries the binding settings and relative timing needed to
  replay it offline.

## [0.6.0-rc.8] - 2026-07-29

### Added
- **Rotation trace** — an opt-in, bounded record of how each rotation step
  reached its value, served through the existing diagnostics download and
  through the `ikea_bilresa/trace` WebSocket command. Each row states whether
  the step continued the binding's own calculated target or restarted from
  whatever the entity was reporting, and every discarded target is recorded
  with the reason and the value that triggered it. Nothing is recorded until
  it is switched on. It exists because absolute-value scrolling defects are
  invisible in a text log: the interesting lines rotate out of a busy log
  before they can be read, and they do not say why a step started where it did.

### Fixed
- A wheel's `Short-press target` no longer offers "No target configured" as its
  empty option. Leaving it empty makes the short press act on the rotation
  target, which the gesture list already reported, so the placeholder now says
  `Same as the rotation target`. Hold and multi-press targets keep the plain
  wording, because those genuinely do nothing when left empty.

## [0.6.0-rc.7] - 2026-07-29

### Changed
- **The binding editor is grouped by what fields belong to, not by how advanced
  they are.** Double press and triple press were filed under "advanced options"
  while short press and hold sat in the main body, contradicting the gesture
  list shown directly above them. All five gestures are now edited together, in
  the order that list uses, and one row carries one gesture — its action beside
  its target. Double and triple press take a full row and say what they do
  (`Double press toggles`), because they choose a target but never an action.
  What is left under the disclosure is set-once: the recognition policy and the
  rotation limits, with minimum and maximum brightness finally on one row
  instead of split across two by an unrelated field.
- The rotation row in a channel's gesture list now names what the rotation
  changes — `Brightness · Kitchen` — instead of the infinitive `Adjust target`,
  which read as a button and repeated nothing useful. The line above it already
  names the mode, so the two no longer say the same thing twice.
- **The `Transition` binding field is now `Smoothing of large jumps` and only
  applies to batched rotation.** Fast rotation reaches Home Assistant as
  batches of notches; a single notch — including the eager first notch of a
  gesture and every hold-to-ramp step — is now always applied immediately, so
  the wheel stays responsive whatever this is set to. A larger batch is spread
  over up to the configured duration, in proportion to its size. Setting it to
  0 keeps the previous instant behavior. Anyone who relied on the old field
  slowing down single notches will notice the difference; the value itself is
  unchanged and needs no migration.

### Fixed
- A long physical rotation reaches Home Assistant as several Matter gestures,
  and a target-state report arriving in the gap between two of them could
  rebase the next notch from a value the target had not finished applying —
  losing steps from an otherwise exactly decoded scroll. The calculated target
  now stays authoritative across that gap.
- A state report is only treated as this binding's own echo when its value
  matches one of the recently dispatched targets, allowing for the target's own
  quantization. A genuine change made from elsewhere is now honored
  immediately, including in the middle of a scroll.

## [0.6.0-rc.6] - 2026-07-18

### Fixed
- A delayed target-state report can no longer rebase an absolute wheel target
  while the same raw Matter scroll is still active. Active scrolls are tracked
  independently by endpoint, so a quick direction reversal cannot let the old
  direction's completion erase confirmed steps from the new direction. Lost
  completion events expire after a bounded safety window.

## [0.6.0-rc.5] - 2026-07-18

### Changed
- Scroll-wheel bindings now react to every confirmed Matter `InitialPress`
  immediately, then subtract those eager notches from later cumulative counts.
  This removes the firmware's batching wait without applying a step twice.
- Switch `CurrentPosition = 0` no longer clears an active rotary cumulative
  sequence; it remains a release/stuck-state hint for physical buttons.
- Missing, malformed, zero-overflow and above-`MultiPressMax` rotary completion
  counts now end local accounting safely instead of leaking stale state into the
  next gesture.
- Bounded rotation modes no longer repeat an identical Home Assistant service
  call after brightness, color temperature, volume, cover position, climate
  temperature, fan speed or number value reaches its effective limit. The live
  test records the gesture as completed with an unchanged value; cyclic hue
  rotation continues to wrap normally.
- Hold-to-ramp pauses its recurring interval at a target limit while retaining
  release-direction handling and the lost-release watchdog.

## [0.6.0-rc.4] - 2026-07-18

### Fixed
- A controlled Matter Server restart no longer makes the integration abandon
  Home Assistant's supported core Matter client during the temporary
  config-entry unload. Runtime monitoring now allows a one-minute restart
  grace period and reattaches to the replacement core client when it returns.
  Initial incompatibility still falls back immediately, while a persistent
  runtime incompatibility still falls back after the grace period.

## [0.6.0-rc.3] - 2026-07-18

### Changed
- Live test now treats an unconfigured physical gesture as a successful
  hardware-recognition state instead of showing the internal fallback
  "calculated result not reported". It explains that the control does not
  operate a target yet and offers a direct action to configure that exact
  channel or button.
- The live-test introduction and status text now distinguish gesture
  recognition from a configured target action. The side summary is titled
  simply "Channels" or "Buttons" because it includes configured and
  unconfigured controls.
- Recent live events use a bounded, keyboard-focusable scroll region, so an
  event burst no longer keeps extending the page.
- Matter Server add-on 9.1.0 / matterjs-server 1.2.6 is accepted through its
  supported schema-11 compatibility profile while System Health distinguishes
  the server's schema 12 from the client compatibility schema.
- `node_updated`, `attribute_updated` and `server_shutdown` now have explicit
  passive handling. Switch `CurrentPosition` is used only to clear stale
  gesture state, never to manufacture a click.
- Button response now has three truthful policies: Instant initial press, Fast
  release and Multi-press aware. Instant is accepted only for an unambiguous
  single action with hold disabled, and completion is suppressed from executing
  that direct binding twice while public gesture events remain unchanged.
- Hold/release actions carry `observed_duration_ms` when one uninterrupted
  monotonic press observation exists. Live test labels it as integration-
  observed duration; reconnect or a release safety hint clears it rather than
  inventing a value.

### Fixed
- A Matter 1.6 multi-press completion with count `0` (overflow past
  `MultiPressMax`) is no longer misread as a single press. Positive counts
  above the endpoint's advertised maximum are ignored as invalid as well.

## [0.6.0-rc.2] - 2026-07-18

### Fixed
- The real E2489's two physical buttons carry Matter semantic `up` / `down`
  tags even though neither endpoint has a numeric wheel channel. RC.1 treated
  those tags as rotary evidence, so the already discovered device still showed
  the wheel icon, an empty three-channel view and no button-binding controls.
- Variant discovery now uses the stable live endpoint shape: exactly two Switch
  endpoints without numeric channel labels identify the dual button. Their
  semantic roles are normalized to buttons before the gesture engine, event
  entities, device triggers, config flow and panel consume them.
- Downloadable diagnostics now expose the sanitized device variant and each
  endpoint's `MultiPressMax`, making future hardware-shape regressions visible
  without leaking household identifiers.

## [0.6.0-rc.1] - 2026-07-17

### Added
- BILRESA devices are now classified from their Matter endpoint shape as either
  a scroll wheel or an E2489 dual button, so a button-only device is no longer
  presented as an empty wheel.
- Each physical dual-button control gets its own event entity and device
  triggers for single press, double press, hold and release. Rotation and
  triple press are never advertised for `MultiPressMax = 2`.
- Dual-button bindings are stored and dispatched by Matter endpoint, so both
  buttons on each device — and any number of dual-button devices — can keep
  independent single-press, double-press and hold targets without colliding on
  their shared `channel = None` signal.
- Dual-button hold-to-ramp supports fixed brighten/dim roles for a
  two-button "software DIRIGERA" pair, or the existing alternating direction,
  with the same release, reconnect, new-gesture and watchdog safety stops.
- The native config flow now builds a hardware-specific form after the device
  is selected. Dual buttons never show rotary, scene or triple-press options;
  wheel profiles and their existing rotary options are unchanged.
- A bundled `bilresa:dual-button` two-path glyph now identifies dual-button
  event entities through both supported Home Assistant custom-icon contracts.
- The existing BILRESA panel now includes every dual-button device alongside
  the wheels. Its unchanged detail workbench adapts the numbered channel spine
  from `1 / 2 / 3` to independently configurable buttons `1 / 2`, while
  omitting only rotation, triple-press and detent controls the hardware does
  not have. The existing Live test reports which button was pressed and the
  resulting action outcome. Matter endpoint ids remain server-side.

## [0.5.9-rc.12] - 2026-07-17

### Changed
- The panel's wheel detail now navigates by the wheel's three physical selector
  positions: a spine of three channels, one open at a time, with the open
  channel's gestures shown as a hairline-separated ledger. Comparing every
  channel of every wheel stays the job of the overview grid, which is why the
  grid is the landing layer.
- The switcher rail was misaligned and grew a stray second row: it declared
  three grid columns but rendered four children, so wheel names were pushed to
  the right edge and the open wheel's tick wrapped onto its own line. The tick
  is removed; the open wheel is now marked the way Home Assistant's own sidebar
  marks its active entry -- an accent icon and heavier text alongside the tint,
  because the tint alone measures only 1.22:1 against the rail.
- Unconfigured channels are compact invitations naming what they wait for,
  instead of blank boxes stretched to a configured channel's height.
- The wheel detail is capped at the overview's width so a wide window no longer
  drags a label and its value to opposite ends of the screen.
- Diagnostics fact groups are sections with hairline rows rather than nested
  bordered cards, and the tab already naming a view no longer repeats itself as
  an inner heading.
- Live test leads with the calculated result at hero scale and shows a detent
  strip scaled to the highest rotary count the hardware has been observed to
  emit.
- Times that are read at a glance (last activity) are now relative -- "2 hours
  ago" -- with the exact timestamp kept on hover. Diagnostics keeps the absolute
  stamp.
- Buttons acknowledge a press, hover states are gated to real pointers so touch
  users do not get stuck states, and an unavailable-target banner now names the
  affected wheel and channel instead of reporting a count.

### Fixed
- The view tab strip no longer shows a scrollbar or clips its own focus ring:
  `overflow-x: auto` silently makes the other axis scroll too, and an underline
  and a focus ring that overhung the strip were caught by it.

### Notes
- This is a visual and interaction rework only. Matter event decoding, binding
  storage, the WebSocket API and gesture processing are unchanged.

## [0.5.9-rc.11] - 2026-07-16

### Changed
- The approved optical V2 BILRESA glyph is now the integration's shared visual
  identity: a bundled `bilresa:scroll-wheel` provider supplies the Home
  Assistant sidebar icon, and the panel uses the same primary and secondary
  paths for wheel cards and the switcher rail.
- Channel actions now use distinct Material Symbols Rounded gestures for both
  rotation directions and single, double and triple press. Hold and release are
  rendered as one long-press sequence instead of inventing a separate release
  logo.

### Notes
- The icon provider and gesture paths are bundled with the integration. They do
  not depend on the Material Symbols custom integration being installed.

## [0.5.9-rc.10] - 2026-07-16

### Changed
- The wheel glyph is now a bespoke icon of the BILRESA itself -- the upright
  rounded body, the scroll wheel and the three channel dots -- drawn from the
  device's real shape, instead of a generic dial. Gesture icons unchanged.

## [0.5.9-rc.9] - 2026-07-16

### Changed
- The panel's icons are now the Material Symbols (MD3) rounded set, bundled
  directly into the integration rather than depending on the Material Symbols
  HACS integration being installed. So the panel has the MD3 look for everyone,
  with no runtime dependency and no blank icons. The wheel is a filled dial.

## [0.5.9-rc.8] - 2026-07-16

### Fixed
- Panel icons render again. rc.6/rc.7 switched to ha-icon to use Material
  Symbols, but ha-icon does not reliably upgrade inside a custom panel's shadow
  root, so every icon went blank. Reverted to inline SVG, which always renders.
  The wheel glyph is now a rotary dial (record-circle-outline) instead of the
  volume-knob icon.

## [0.5.9-rc.7] - 2026-07-16

### Changed
- Panel icons now use Material Symbols (MD3) when that HACS integration is
  installed, and fall back to Material Design Icons otherwise, with no hard
  dependency. The wheel glyph is a concentric dial rather than the volume-knob
  icon. (rc.6 shipped the Material Symbols names with underscores; the set uses
  hyphens, so this corrects them.)

## [0.5.9-rc.6] - 2026-07-16 (superseded)

### Changed
- Panel icons now use Material Symbols (MD3) when that HACS integration is
  installed, and fall back to Material Design Icons otherwise. No hard
  dependency: users without Material Symbols still see MDI, so the panel stays
  portable. The wheel glyph is no longer the volume-knob icon.

## [0.5.9-rc.5] - 2026-07-16

### Changed
- The channel behaviour rows now carry a gesture icon (rotation, press, hold),
  continuing the visual pass toward the design mockup. Real Material Design
  Icons, keyed off the stable gesture type, in Home Assistant's entity-icon
  colour; no coloured text.

## [0.5.9-rc.4] - 2026-07-16

### Changed
- The panel's wheel cards and rail now carry the BILRESA wheel icon, the first
  step of a visual pass bringing the panel closer to the agreed design mockup.
  Icons are real Material Design Icons and carry Home Assistant's own entity-icon
  colour; no coloured text was introduced.

## [0.5.9-rc.3] - 2026-07-16

### Fixed
- The wheel detail no longer shows two "Back to all wheels" controls on desktop.
  The rail keeps the desktop back action; the in-pane back action is only shown
  when the rail collapses on mobile.

### Changed
- Channel detail is now a compact card grid instead of a table-like full-width
  gesture matrix. Each channel shows its behavior and target first, then a short
  scan-friendly gesture list, with edit/add actions in the card footer.

### Notes
- This is a frontend polish release based on real Home Assistant screenshots.
  Matter event decoding, binding storage, WebSocket contracts and dispatch
  behavior are unchanged from `0.5.9-rc.2`.

## [0.5.9-rc.2] - 2026-07-16

### Changed
- Refined the BILRESA panel visual hierarchy from the first real Home Assistant
  screenshots: the overview is centered and wider, the desktop back action lives
  inside the wheel rail, channel detail reads as one continuous surface, Live
  test makes the calculated result dominant, explicit target-changing tests are
  collapsed by default, and Diagnostics now hides internal contract data behind
  technical details.

### Notes
- This is a frontend and copy polish release. Matter event decoding, binding
  storage, WebSocket contracts and dispatch behavior are unchanged from
  `0.5.9-rc.1`.

## [0.5.9-rc.1] - 2026-07-16

### Added
- The panel now opens a full wheel detail with the measured 256 px
  wheel switcher, channel behavior cards, an opt-in Live test and a simple
  privacy-safe diagnostics view. The rail drops below 620 px and the detail
  columns respond to the pane's own width.
- Channel detail shows the stored behavior for rotation, short/double/triple
  press, hold and release, including their separate targets and unavailable
  target warnings. The panel contract is now version 3.
- Administrators can create, edit and delete binding subentries directly from
  the panel. The write API is limited to bindings, shares validation with the
  native config flow and requires an optimistic-concurrency revision for update
  and deletion.
- Live test correlates each gesture with the binding's structured calculated
  result and reports whether Home Assistant accepted, rejected or skipped the
  exact service action.
- Explicit panel test controls run rotation, single/double/triple press,
  hold and release through the real binding runtime without requiring physical
  access to a wheel.
- A dependency-free Node frontend test gate verifies that live activity is
  filtered to the opened wheel, bounded to eight entries and unsubscribed even
  when a subscription finishes after the user leaves the view.

### Notes
- `accepted` means Home Assistant validated and scheduled the service call. It
  does not claim that the physical target device changed.
- Matter decoding and device batching are unchanged. Binding dispatch remains
  non-blocking; the new reporting observes the existing call rather than waiting
  for a target-device round trip.
- Physical BILRESA verification is intentionally deferred. Panel-driven tests
  cover the binding and Home Assistant service path, not Matter radio delivery.

## [0.5.7-rc.11] - 2026-07-16

### Added
- **The panel speaks Czech.** It follows the language configured in Home
  Assistant's own settings.

### Fixed
- The panel no longer draws a second menu button beside Home Assistant's sidebar
  control on desktop. This shipped in rc.10 but could not take effect until a
  browser loaded the new panel module — the rc.10 fix that *was* visible
  (channels showing what they control) is served by Home Assistant, not the
  browser.

### Notes
- The panel's language is the instance's, from Settings → System → General, not
  each user's own. Home Assistant does not offer a custom panel a per-user
  language.
- No Matter event decoding, gesture timing, binding behaviour or stored
  configuration changed.

## [0.5.7-rc.10] - 2026-07-16

### Fixed
- **The panel's grid reported every configured channel as "Not configured".**
  Bindings store their wheel and channel as text, and the grid compared them as
  numbers, so it matched none of them. It also read the behaviour from a field
  that only exists while the binding is being created and is never saved.
  Channels now show what they actually do — "Smooth dimming", "Volume",
  "Cover position" — and the entity they control.
- The panel no longer draws its own menu button beside Home Assistant's sidebar
  control on desktop. It appears only when the sidebar is collapsed or hidden,
  matching Home Assistant's own behaviour, and now follows a window resize.

### Notes
- No Matter event decoding, gesture timing, binding behaviour or stored
  configuration changed. Bindings themselves always worked; only the panel's
  description of them was wrong.

## [0.5.7-rc.9] - 2026-07-16

### Added
- The panel's **overview grid**: one card per physical wheel with its name, area,
  status, last activity and all three channel summaries, over a new read-only
  WebSocket API. Built from Home Assistant's own design tokens.
- Read-only `ikea_bilresa/overview`, `.../overview/subscribe` and
  `.../activity/subscribe` WebSocket commands. Admin-only. No write path.

### Changed
- The Phase 0 spike's diagnostic table and its `.../spike/*` commands are gone.
  **An already-open panel tab from rc.8 will not work against this release**;
  reload the page. Those commands were never a contract.

### Fixed
- The panel header no longer sits under an iPhone's notch. Home Assistant's
  frontend runs the companion app's WebView under the status bar, and the header
  did not take the safe-area inset, so the menu button — the only way out of the
  panel — was covered.

### Notes
- The panel still cannot affect wheels, bindings or events, and this was now
  verified on a running Home Assistant rather than only asserted: with the panel
  asset removed, the integration sets up normally with a warning and no sidebar
  entry.
- No Matter event decoding, gesture timing, binding behaviour or stored
  configuration changed.

## [0.5.7-rc.8] - 2026-07-15

### Fixed
- Panel module registration is now idempotent when Home Assistant imports a
  cache-busted upgrade into a browser tab that still has the previous custom
  element registered. This prevents the sidebar panel from raising a duplicate
  `CustomElementRegistry` error after an integration upgrade or reload.

### Notes
- A full browser or companion-app page reload is still required to replace an
  already registered panel class with the new release's implementation; web
  platform custom elements cannot be redefined in place.
- No Matter event, gesture, binding or stored configuration behavior changed.

## [0.5.7-rc.7] - 2026-07-15

### Fixed
- The Phase 0 custom panel now owns a Home Assistant-style app header with a
  keyboard- and touch-accessible menu button, so companion-app users can reopen
  the sidebar and leave the panel.

### Notes
- The header uses Home Assistant theme tokens and a 48 px touch target with a
  dedicated keyboard focus indicator. No Matter, gesture, binding or stored
  configuration behavior changed.

## [0.5.7-rc.6] - 2026-07-15

### Added
- A **technical spike** for the future BILRESA panel, behind an admin-only
  sidebar entry. This is not the panel and not a feature: it renders a
  diagnostic table and exists to prove that the integration can serve, cache-bust
  and remove a frontend asset through HACS. It will be replaced wholesale.
- Two read-only WebSocket commands used only by that spike. They return three
  non-identifying scalars and have no write path.

### Notes
- The panel cannot affect wheels, bindings or events. If its asset is missing or
  registration fails, the integration sets up normally without a sidebar entry.
- No event decoding, gesture timing, binding behaviour or stored configuration
  changed in this release candidate.

## [0.5.7-rc.5] - 2026-07-15

### Added
- Per-wheel availability and core-Matter-link status in redacted diagnostics,
  derived read-only from the linked core Matter device.
- Privacy-safe DEBUG timing stages for fast single presses: `ShortRelease`,
  service dispatch, `MultiPressComplete`, and the first target-state change.
  Traces contain only a sequence number, channel, stage and elapsed time.

## [0.5.7-rc.4] - 2026-07-15

### Added
- Runtime **hot add / remove of wheels** — a newly commissioned BILRESA appears
  (and a removed one disappears) without restarting Home Assistant.
- Wheel entities become unavailable while the Matter Server connection is down.
- A **repair issue** is raised when the Matter Server stays unreachable.
- **Connection test** when setting up the integration (a bad URL is rejected).
- Binding **scroll modes**: a rotation can control **brightness**, **colour
  temperature** or **colour** (`step` becomes a percentage of the mode's range).
- **Universal control target**: a binding can also scroll a **media player's
  volume**, a **cover's position**, a **climate target temperature**, a **fan's
  speed** or a **number's value** — not just lights.
- Binding options **Maximum brightness** and **Acceleration** (faster scrolling
  takes bigger steps).
- Binding **double-press / triple-press / hold** actions — each optionally
  toggles its own entity.
- **Device triggers** — build automations from the wheel's device page
  ("Channel 1 scrolled up", "Channel 2 held", …) without writing YAML.
- A **smooth-dimming blueprint** (`blueprints/automation/ikea_bilresa/`) for
  automation-based setups.
- **Strict typing**: a `py.typed` marker plus a **mypy** type-check job in CI.
- Optional **scene cycling**: each single press activates the next configured
  scene for that channel.
- Optional **hold-to-ramp**: holding the wheel button repeatedly steps the
  configured scroll target until release; the direction alternates per hold.
- **System Health** information for Matter Server connectivity and version,
  discovered wheels and configured bindings.
- **Parent reconfiguration** for changing and validating the Matter Server URL
  without removing the integration.
- Reuse of Home Assistant's existing core **MatterClient event stream**, with a
  feature-detected fallback to the dedicated passive WebSocket on incompatible
  Home Assistant versions.
- Strict matterjs-server **schema-11 compatibility validation** and a sanitized
  protocol fixture for the add-on 9.0.4 / server 1.1.7 baseline.
- Binding creation **profiles** and the option to copy an existing binding as a
  starting point.
- Bounded, privacy-redacted runtime telemetry in diagnostics, including event,
  fallback and connection counters without node or entity identifiers.
- Expanded Linux CI test harness and authored tests for Matter sources, hold
  safety, binding presets, diagnostics, telemetry and System Health failures.

### Changed
- Each binding now has an explicit **button response** policy. New profiles
  recommend a fast single press on `ShortRelease`; existing bindings retain the
  completion-aware default until changed. Multi-press targets require exact
  recognition, while public event entities and device triggers always retain
  exact single/double/triple classification.
- Binding setup now rejects a scroll mode paired with an incompatible entity
  domain, while legacy incompatible bindings fail closed at runtime.
- Acceleration now uses decoded notches over monotonic elapsed time instead of
  treating a large Matter batch as proof of fast rotation. It resets on idle,
  direction changes, gesture boundaries and reconnects; the default remains
  disabled pending physical tuning.
- Channel event entities now use Home Assistant's button event device class.
  The legacy domain event keeps its existing payload and adds `device_id` when
  the wheel has a matching registry device.
- Editing a light binding now updates in place instead of reloading the config
  entry — no reconnect.
- The integration name and generated binding titles are shorter and clearer in
  Home Assistant's integration overview.
- The declared minimum Home Assistant version is now 2026.6, matching the
  config-subentry and current reconfigure APIs used by the integration.
- Core Matter-client reuse is restricted to a matching configured server URL;
  repeated runtime incompatibility switches one-way to the passive WebSocket.
- Fast-scroll handling remains direct and delta-based: evidence shows an extra
  software accumulator would add latency without defeating device-side batching.

### Fixed
- Bindings now fail closed while any scroll or button target is missing,
  `unknown` or `unavailable`. Hold-to-ramp stops, repeated events do not spam
  commands or logs, and recovery discards stale tracked values before resuming.
- Post-press protection now suppresses only scroll updates belonging to the
  preceding gesture. A deliberate new rotation is accepted immediately, with
  a bounded timeout retained only for lost gesture boundaries.
- Target state changes from Home Assistant now invalidate stale binding state
  after a bounded own-command echo window. Rotate-up from off starts
  predictably at the configured floor/first step, while direction reversal
  continues from the last requested target instead of a transition midpoint.
- Hold-to-ramp now stops on a lost-release watchdog, connection transition, new
  gesture and unload, preventing a target from changing indefinitely.
- BILRESA wheels that omit the optional Matter serial-number attribute now link
  to the correct core Matter device through its fabric-scoped operational node
  identifier. Existing standalone duplicates are reconciled conservatively,
  and changed node metadata is refreshed after firmware updates.

### Removed
- The redundant Matter Server connection service device and binary sensor. The
  same integration-wide state remains available through System Health, config
  entry status, Repairs and diagnostics without appearing as a fake device.

### Planned
- Validate the CI-green post-`v0.5.7-rc.3` runtime polish in the Home Assistant
  UI and through applicable physical-device gates before publishing the next
  candidate or stable release.
- Submission to the HACS default store and a brand icon remain the final phase.

## [0.5.0] - 2026-07-14

### Added
- Config-entry **diagnostics** download (with sensitive fields redacted).
- Developer tooling for a professional repo: GitHub Actions CI running
  **hassfest**, **HACS validation** and **ruff**, unit tests for the gesture
  engine and node parsing, and ruff/pytest configuration.

## [0.4.0] - 2026-07-14

### Added
- Binding option **Minimum brightness**: scrolling down eases to this floor and
  stays on; set it to `0` to let a downward scroll switch the light off.
- Binding option **Button target entity**: a single press can act on a different
  entity than the dimmed light (e.g. dim a bulb but toggle its Shelly wall
  switch). Uses the universal `homeassistant` service, so it works on switches,
  lights, input booleans, etc.

### Fixed
- Dimming now tracks an absolute brightness target instead of issuing percentage
  steps, fixing the abrupt "hold near the bottom then snap off" behaviour and a
  mid-transition read race during fast scrolls.

## [0.3.0] - 2026-07-14

### Added
- **GUI light bindings** via config subentries. Add a binding in the UI that
  maps a wheel channel to a light; the integration then dims it directly
  (per-notch delta × step, with a transition for a smooth ramp) and runs a
  configurable action (`toggle` / `on` / `off` / none) on a single button press.
  Works for any number of wheels and bindings.
- Czech and English translations for the binding flow.

### Changed
- The config entry now supports subentries; adding, editing or removing a
  binding reloads the entry.

## [0.2.0] - 2026-07-14

### Added
- **Gesture engine** that converts the wheel's cumulative, batched
  `multi_press_ongoing` counter into per-event **notch deltas**, so a light can
  be moved by the correct amount in real time during a scroll.
- **`event` entities** — one per wheel channel — emitting clean event types:
  `rotate_up`, `rotate_down` (with a `notches` attribute), `press`,
  `double_press`, `triple_press`, `hold`, `release`.
- **Per-wheel devices**, attached to the existing core-Matter device when a
  serial number is available.
- High-level `ikea_bilresa_event` bus event now carries decoded actions
  (`type`, `direction`, `notches`, `presses`) instead of raw Matter payloads.

### Changed
- Reworked internals into a `BilresaCoordinator` + `GestureEngine` + event
  platform, replacing the phase-1 log-only listener.

## [0.1.0] - 2026-07-14

### Added
- Initial release: a passive **Matter Server WebSocket listener** (no extra
  dependencies) that auto-discovers IKEA BILRESA scroll wheels from their Matter
  descriptors and fires a raw `ikea_bilresa_event` for every switch action —
  including the real-time `multi_press_ongoing` scroll events that the core
  Matter integration drops.
- Single-instance config flow with automatic Matter Server URL detection.
- English and Czech translations.

[Unreleased]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.7.0...HEAD
[0.7.0]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.6.1...v0.7.0
[0.7.0-rc.8]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.7.0-rc.7...v0.7.0-rc.8
[0.7.0-rc.7]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.7.0-rc.6...v0.7.0-rc.7
[0.7.0-rc.6]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.7.0-rc.5...v0.7.0-rc.6
[0.7.0-rc.5]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.7.0-rc.4...v0.7.0-rc.5
[0.7.0-rc.4]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.7.0-rc.3...v0.7.0-rc.4
[0.7.0-rc.3]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.7.0-rc.2...v0.7.0-rc.3
[0.7.0-rc.2]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.7.0-rc.1...v0.7.0-rc.2
[0.7.0-rc.1]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.6.2-rc.2...v0.7.0-rc.1
[0.6.2-rc.2]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.6.2-rc.1...v0.6.2-rc.2
[0.6.2-rc.1]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.6.1...v0.6.2-rc.1
[0.6.1]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.6.0...v0.6.1
[0.6.1-rc.2]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.6.1-rc.1...v0.6.1-rc.2
[0.6.1-rc.1]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.6.0...v0.6.1-rc.1
[0.6.0]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.5.0...v0.6.0
[0.6.0-rc.6]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.6.0-rc.5...v0.6.0-rc.6
[0.6.0-rc.5]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.6.0-rc.4...v0.6.0-rc.5
[0.6.0-rc.4]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.6.0-rc.3...v0.6.0-rc.4
[0.6.0-rc.3]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.6.0-rc.2...v0.6.0-rc.3
[0.6.0-rc.2]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.6.0-rc.1...v0.6.0-rc.2
[0.6.0-rc.1]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.5.9-rc.12...v0.6.0-rc.1
[0.5.7-rc.8]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.5.7-rc.7...v0.5.7-rc.8
[0.5.7-rc.7]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.5.7-rc.6...v0.5.7-rc.7
[0.5.7-rc.6]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.5.7-rc.5...v0.5.7-rc.6
[0.5.7-rc.5]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.5.7-rc.4...v0.5.7-rc.5
[0.5.7-rc.4]: https://github.com/Vituhlos/ha-ikea-bilresa/compare/v0.5.0...v0.5.7-rc.4
[0.5.0]: https://github.com/Vituhlos/ha-ikea-bilresa/releases/tag/v0.5.0
[0.4.0]: https://github.com/Vituhlos/ha-ikea-bilresa/releases/tag/v0.4.0
[0.3.0]: https://github.com/Vituhlos/ha-ikea-bilresa/releases/tag/v0.3.0
[0.2.0]: https://github.com/Vituhlos/ha-ikea-bilresa/releases/tag/v0.2.0
[0.1.0]: https://github.com/Vituhlos/ha-ikea-bilresa/releases/tag/v0.1.0
