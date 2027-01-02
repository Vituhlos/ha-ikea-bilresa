# IKEA BILRESA hardware test checklist

Use this checklist for release candidates and device-facing changes. Keep the
template reusable; record dated results in the section at the end and summarize
them in `PROJECT_STATUS.md`.

## Test environment

Record before testing:

- Date and tester
- Home Assistant Core version
- Matter Server version and SDK version
- Matter Server implementation, API schema, and client version (for the current
  baseline: add-on 9.0.4, matterjs-server 1.1.7, schema 11, HA client 0.7.1)
- IKEA BILRESA firmware version
- Installation method and the full commit SHA of the installed build (a
  physical result without its exact SHA is not recorded as evidence)
- Target entity models/integrations used
- Thread border router and any notable network conditions

Enable debug logging for `custom_components.ikea_bilresa` and retain relevant,
redacted logs for failures.

## Raw event capture (independent oracle)

For any item below that asserts what the device *actually sent* — notch counts,
press classification, timing, or the dual button's past-max behaviour — capture
the raw Switch-cluster stream at the Matter Server, one layer below Home
Assistant's filtering. This is the layer the integration itself consumes, so it
is a ground-truth oracle: it proves whether a decode mismatch is ours or the
device's, and it removes the recurring "the device's physical count was not
independently instrumented" limitation from earlier runs.

Method (adapted from StephanMeijer's public gist,
`https://gist.github.com/StephanMeijer/75a26615f9b692cf7ce7cf8d6716ade4`):

- Inside the **Matter Server add-on** container, patch
  `matter_server/server/device_controller.py` to log each Switch (cluster 59)
  node event as it arrives — `received_at` (ms), `endpoint_id`, `event_id`,
  `event_number`, device timestamp and raw `data`.
- Read it live with the add-on logs, filtered to the marker, e.g.
  `grep SWITCH_EVENT`.
- Cross-check the captured `event_id`/`data` sequence against the integration's
  decoded `ikea_bilresa_event`, event entity and (where applicable) device
  trigger for the same physical gesture.

Constraints — this is instrumentation, not a test, and does **not** replace the
checklists:

- It is a manual, host-side edit performed by the owner; it is **not** something
  the assistant can do remotely.
- The patch lives in the add-on's `site-packages` and is **wiped on any add-on
  update**. Treat it as temporary and remove it after the run; never rely on it
  as a permanent fixture.
- Raw lines contain node IDs and other household identifiers. **Redact** before
  pasting into this file, `PROJECT_STATUS.md`, issues or chat, per the repo's
  privacy rules.
- It captures what the device emits only. Binding outcomes, entity/trigger/event
  agreement, lifecycle, fallback and soak still require the checklist items.

## A. Discovery and lifecycle

- [ ] Integration connects to the configured Matter Server.
- [ ] Every physical BILRESA appears once with the correct name.
- [ ] All three channels appear as event entities.
- [ ] Channel selector LEDs and reported channel agree for channels 1–3.
- [ ] Restarting Home Assistant restores wheels and bindings.
- [ ] Matter Server restart marks entities unavailable, reconnects, and recovers.
- [ ] Hot-added wheel appears without reloading the integration.
- [ ] Removed wheel entities disappear without affecting other wheels.
- [ ] System Health reports connection/version/wheel/binding values correctly.
- [ ] System Health reports `core_matter_client` as the event source on a
      compatible Home Assistant version.
- [ ] Reloading the core Matter integration reattaches the event stream within
      five seconds and wheel actions resume.
- [ ] Reloading IKEA BILRESA with Matter connected leaves Repairs clear past
      the 60-second disconnect grace period.
- [ ] On a deliberately incompatible/mocked core client API, the integration
      falls back to `dedicated_websocket` and still receives wheel actions.
- [ ] The dedicated WebSocket accepts the matter.js schema-11 ServerInfo and
      rejects incompatible schema bounds with a clear error.
- [ ] Parent reconfigure rejects an unreachable URL and applies a valid URL
      without creating a second config entry.
- [ ] Downloaded diagnostics redact the Matter URL, node IDs, serials, wheel
      names, binding titles and all target entity IDs while retaining useful
      bounded counters.

## B. Raw BILRESA gestures

Repeat on all three channels:

- [ ] Slow clockwise rotation reports the correct direction and notch count.
- [ ] Slow counter-clockwise rotation reports the correct direction/count.
- [ ] Fast rotation produces cumulative deltas without loss or double counting.
- [ ] A new gesture resets the cumulative count correctly.
- [ ] Single, double, and triple press are distinguished.
- [ ] Long press emits `hold`; releasing it emits `release` exactly once.
- [ ] Event entity, the `ikea_bilresa.*` trigger, and `ikea_bilresa_event` agree.
- [ ] Each short button release emits one `ikea_bilresa_event` with
      `type: short_release`, ahead of the completed `press` (none follows an
      overflow ending in `MultiPressComplete(0)`); a long hold emits none; a
      disabled channel emits none; the panel live feed does not list it.

## C. Binding behavior

- [ ] Brightness moves smoothly, respects min/max, and can switch off only when
      minimum brightness is zero.
- [ ] **Issue #9 — E2490 Zigbee2MQTT light group:** reproduce the reporter's
      setup with Home Assistant Core 2026.10.2, Zigbee2MQTT 2.7.2, a group of
      3–4 bulbs, wheel step 3, perceptual curve, minimum brightness 1, and
      `transition: 0.8`. Scroll through repeated small batches and confirm
      there are no stale-level brightness jumps and no steppy dimming. Record
      exact versions and observations; keep Issue #9 open until the reporter
      confirms the result.
- [ ] **Multi-light binding (0.7.0-rc.6):** bind one channel to 3–4 individual bulbs
      (not a group entity) in brightness mode, step 3, transition 0.8. Scroll
      slow and fast in both directions, pause more than 3 s between gestures,
      and confirm every bulb follows one level with no jump to a lagging
      bulb's level. Change one bulb from its own app and confirm the next
      scroll re-reads the lights. Unplug one bulb, keep scrolling, plug it
      back in and confirm it rejoins at the next command without moving the
      others. Check short press with no separate target on a mixed on/off set.
      Also: wait 30 s between gestures and confirm the lights are read again;
      scroll down, press quickly to switch them off and scroll down again (they
      must stay off); scroll up with one bulb off (it joins) and at the maximum
      (it still joins); colour temperature with two bulbs of different Kelvin
      ranges, and with ranges that do not overlap (nothing is sent); colour
      mode with bulbs at different hues and saturations. Status: pending.
- [ ] **Multi-light short press (0.7.0-rc.6):** with 3–4 individual bulbs bound to one channel
      and no separate short-press target, a short press switches all of them off
      while any is on and all on otherwise (also on a mixed on/off set); with a
      separate short-press target only that target changes. Status: pending.
- [ ] Button press followed by trailing scroll does not turn the target back on.
- [ ] **A press after a scroll, one light (0.7.0-rc.7, pull request #59):** scroll the
      brightness quickly and press at once to switch the light off, or to
      activate a scene or run actions that change it: the light stays as the
      press left it (no late brightness command switches it on). Status: pending.
- [ ] **Two bindings on one light (0.7.0-rc.7, issue #63):** bind the same light to two
      channels (or two wheels), scroll one quickly and press the other at once
      to switch the light off; the light stays off. Repeat with the press set
      to a scene and to *Run actions* that switch the light (or its area) off.
      Status: pending.
- [ ] Colour temperature clamps to the light's supported Kelvin range.
- [ ] Hue wraps correctly and preserves saturation.
- [ ] Media-player volume clamps to 0–100%.
- [ ] **Configured maximum volume:** set a volume binding's maximum to 20%
      and start below it. Slow and fast upward scrolling stop at 20%; further
      upward scrolling sends no higher volume, and downward scrolling still
      lowers it. Raise the volume above 20% from another control, then scroll
      once in each direction (reset above 20% between trials): the wheel brings
      it to 20% or below. Repeat with a small increase from 20% to 21% during
      an active scroll and immediately after a wheel command; the next turn
      still corrects it. With a 0% ceiling, rotation sets zero and further
      rotation at zero sends no command. Save/reopen the binding and restart
      Home Assistant to confirm the ceiling persists. Status: pending.
- [ ] **Default maximum volume:** an existing volume binding without
      `max_volume`, and a new binding left at the 100% default, retain the
      original 0–100% range. Verify commanded values with a muted player.
      Status: pending.
- [ ] **Other volume controls:** with the wheel binding capped at 20%, Home
      Assistant's volume slider and the player's own controls can still exceed
      20%. Configured volume-up/down button actions also retain their normal
      behavior above the wheel ceiling. Restore the original volume and binding
      settings after testing. Status: pending.
- [ ] Cover position clamps to 0–100%.
- [ ] Climate target respects min/max and target step.
- [ ] Fan percentage clamps to 0–100%.
- [ ] `number` and `input_number` respect min/max/step.
- [ ] Unavailable/unknown targets do not cause errors or runaway commands.
- [ ] Binding setup rejects one incompatible mode/target pair, preserves the
      other form values, and then saves one compatible pair successfully.
- [ ] A trailing scroll from before a button action is ignored, while a new
      deliberate rotation immediately after the press is accepted.
- [ ] With acceleration enabled, collect slow/medium/fast samples on firmware
      `1.8.7` and `1.9.15`; with acceleration zero, no decoded delta is lost.
- [ ] Rotate-up from off starts at the documented floor; an external HA
      brightness change becomes the next scroll baseline; reconnect has no jump.
- [ ] Existing event-entity and device-trigger automations still fire, and the
      compatibility domain event contains the matching registry `device_id`.
- [ ] Single/double/triple/hold targets affect only their configured entities.
- [ ] A binding explicitly set to fast response runs one single-press action on
      `ShortRelease` and does not repeat it on `MultiPressComplete`.
- [ ] On a disabled channel, a Fast release or Instant binding does nothing;
      re-enabling the channel restores its immediate response.
- [ ] A binding set to multi-press recognition preserves completion-aware
      behavior and does not fire the single action early.
- [ ] The config flow rejects fast response while a double/triple target is
      configured, without losing the other entered values.
- [ ] A number or thermostat with an unusable range (minimum equal to or above
      the maximum, or a limit that is not a finite number) receives nothing when
      the wheel turns; the live activity shows `invalid_target_range` and nothing
      in the log raises. With a valid range, including a limit of 0, rotation
      works as before.
- [ ] On a number or thermostat whose own step is larger than one notch (for
      example 0 to 100 by 5, with 1% per notch), slow single notches add up: the
      value moves one step after a few notches, in both directions.

## D. Convenience features

- [ ] Scene cycling follows the configured order and wraps to the first scene.
- [ ] Scene cycling overrides the normal single-press action only when scenes
      are configured.
- [x] Hold-to-ramp begins on `hold` and stops immediately on `release`.
- [x] A deliberately missing `release` is stopped by the 30-second watchdog.
- [ ] Disconnecting Matter or starting another gesture stops an active ramp.
- [ ] The first ramp goes upward; the next completed hold goes downward.
- [ ] Reconfiguring/unloading during a hold cancels the timer cleanly.
- [x] Hold action `toggle` preserves the legacy behavior.
- [x] Hold action `none` performs no service call.
- [ ] Each binding profile preselects the expected mode without saving the
      flow-only profile field into the subentry.
- [ ] Copying a binding prepopulates its options, can be edited independently,
      and does not modify the source binding.

## E. Soak and failure checks

- [ ] Rapid alternating rotation for at least one minute remains responsive.
- [ ] Repeated presses during/after scrolling do not produce stuck timers.
- [ ] Three channels with separate bindings do not leak actions across channels.
- [ ] Two wheels used concurrently do not leak actions across Matter nodes.
- [ ] Logs contain no recurring exceptions, task warnings, or reconnect spam.

## F. BILRESA dual button (E2489)

Separate device class from the scroll wheel: two buttons, no rotary channels.
See `docs/ROADMAP_BUTTON.md`. Sections A–E above are wheel-shaped; use this
section for the dual button and capture the raw stream (above) for every
"device actually sent" claim.

Record before testing: dual button firmware version (owner's unit was `1.8.5`),
hardware version, and the endpoint `MultiPressMax` read from diagnostics.

### F1. Discovery and presentation

- [x] The dual button is discovered from its node shape (two button endpoints,
      no channel label), not from the product string.
- [x] It is presented as a **buttons** device, not as a wheel with zero channels,
      and is excluded from any "wheel" count in System Health.
- [x] Each of the two buttons appears once as its own event entity.
- [x] Restarting Home Assistant restores the device and any button bindings.
- [x] Diagnostics redact node IDs, serials, names and target entity IDs.

### F2. Raw button gestures (capture the raw stream)

- [x] Single press on button 1 and button 2 each classify as one press.
- [x] Double press on each button classifies as a double press.
- [x] Long press emits `hold`; release emits `release` exactly once, per button.
- [x] Advertised event types match the endpoint's `MultiPressMax`: **no triple
      press** is offered for a `MultiPressMax = 2` device.
- [x] Pressing **more than max** (≥3 fast presses): capture the actual firmware
      completion contract and confirm the integration neither gets stuck nor
      emits a false action. **Real E2489 emits `MultiPressComplete(0)`; RC.3
      ignores it and accepts the next valid single exactly once.**
- [ ] Event entity, the `ikea_bilresa.*` trigger and `ikea_bilresa_event`
      agree for each gesture on each button.
- [ ] Each short release emits `short_release` with the pressed button's
      `endpoint_id` and an empty `channel`, including the releases of a
      three-tap overflow that completes with no `press`.

### F3. Button binding behaviour

- [x] Single/double/hold targets affect only their configured entities.
- [x] Hold action `toggle`/`none` behave as configured; a missing `release` is
      stopped by the watchdog.
- [ ] Paired hold-to-ramp (button 1 up / button 2 down on a shared target), if
      configured, begins on `hold` and stops on `release`.
- [ ] At a configured ramp limit, no recurring service calls continue; release
      still arms the correct next alternating direction, and a lost release is
      still cleared by the watchdog.
- [x] Unavailable/unknown targets cause no errors or runaway commands.

### F4. Reliability and no-leak

- [x] After ~15 min idle (matterjs-server #526), the next press is still
      delivered; note whether queued presses burst on resubscribe. **PASS on
      RC.3 after ~2 h 11 min: one completion, one action, no queued Switch
      burst, reconnect or fallback.**
- [x] The two buttons do not leak actions into each other. **PASS on RC.3:
      pressing endpoint 2 advanced only Button 2 and left Button 1 unchanged.**
- [x] A dual button and a scroll wheel used concurrently do not leak actions
      across Matter nodes. **PASS bounded adjacent-use check on RC.3: endpoint
      2 single followed by eight channel-3 rotate batches; only those two
      surfaces and their expected binding actions advanced.**
- [x] Logs contain no recurring integration exceptions, task warnings, or
      reconnect spam during the recorded B4 run.

## G. Eager first-notch scroll response

Use this section for any candidate that emits a rotary action on
`InitialPress`. Keep acceleration at zero for the exact-accounting checks first;
test an accelerated profile separately so multiplication cannot hide a missing
or duplicated raw notch.

Current hardware note (2026-07-18): Home Assistant's device registry confirms
that both commissioned physical scroll wheels, as well as the dual button, now
run firmware `1.9.15`. The owner selected only `wheel B` for controlled
RC.5 wheel tuning. Results below therefore apply only to that wheel; they must
not be generalized to `wheel A`. Earlier `1.8.7` observations remain
valid historical evidence, but that firmware is no longer available for this
candidate and must not be claimed as RC.5 hardware coverage.

- [ ] On each of the two firmware-1.9.15 wheels, rotate one deliberate notch in
      each direction. Confirm one immediate action follows InitialPress and the
      later completion adds no second notch.
- [ ] On each wheel, perform one continuous faster rotation. Sum the eager
      notch and every later delta; it must equal the final cumulative Matter
      count, including a sequence reaching 18.
- [ ] Confirm a duplicate/equal cumulative report produces no additional
      action, and a decreased/wrapped count starts a new baseline.
- [ ] Reverse direction during ordinary use. Up/down endpoint accounting must
      stay independent and the target must not jump in the old direction.
- [ ] Stop after a fast rotation and wait through completion. No trailing
      brightness change may appear after the exact final delta.
- [ ] Continue turning briefly after the configured brightness maximum and
      minimum is reached. The raw/action count may continue, but the binding
      must not repeat an identical light service call or create delayed target
      movement. Record the sanitized service-call count.
- [ ] Change the physical channel selector and verify no eager notch leaks to
      the preceding or adjacent channel.
- [ ] Reload the BILRESA config entry and repeat one notch. Reconnect must clear
      every eager credit and cumulative baseline.
- [ ] Compare the selected target transition only after exact accounting passes.
      Record subjective onset separately from the Home Assistant target-state
      acknowledgement; neither is proof of physical photon timing.

## H. Redesigned panel (0.7.0 candidates)

Needs a real Home Assistant; the offline preview shows only the fallback
controls. Record the Home Assistant version, browser, theme and language.

- [ ] Overview and device page on desktop: a device opens as a Home Assistant
      subpage with a back arrow, channels are compact cards, an unconfigured
      channel is one line.
- [ ] The same on a phone: no horizontal scroll, the channel switch sits on its
      card, the dial fields do not overflow.
- [ ] Light, dark and a custom theme: text is readable and no hard-coded colour
      leaks.
- [ ] Keyboard and screen-reader pass: every control reachable in order, names
      announced, focus visible.
- [ ] Switch the profile language between Czech and English with the panel
      open: labels change at once, no word of the other language remains, the
      live test feed keeps running.
- [ ] Save a binding and a dial setting from the panel and confirm they apply
      (new revision, no integration entry in the system log).
- [ ] Binding editor (0.7.0-rc.2): "Cycle scenes" and back to another
      short-press action drops the scene list; the Fast and Instant responses
      dim and clear the gestures they rule out; a save rejected for a rotation
      limit opens "More rotation settings".
- [ ] Discard: an untouched editor closes at once, one with changes asks for a
      second press, and keyboard focus stays on the button.
- [ ] The link card in the info row of a device page (0.7.0-rc.4) opens the
      community label tool in a new tab; on a phone it is a slim full-width row
      under the info text.
- [ ] Header on a phone (0.7.0-rc.3): the white bar reaches the top edge with no
      band of page colour above it, and the title sits below the status bar or
      notch, with a theme that pads the panel and with one that does not.
- [ ] The link card is outlined; hover, pressed and keyboard focus are visible;
      it says it opens in a new window (on a wide pane; on a phone the words are
      only read by a screen reader).
- [ ] Action per gesture (0.7.0-rc.5): a double press, a triple press and
      a hold each toggle, turn on or turn off their target; a script offers Run,
      Stop and Toggle and Run is pre-selected; a script run by a gesture receives
      `gesture`, `presses`, `channel`, `endpoint` and `device` (check in the
      script's trace); the live activity says Run, Stop or Toggle.
- [ ] Freeze fix (0.7.0-rc.5, GitHub #21): on an install with many Matter nodes,
      fading many lights at once does not stall Home Assistant, and the wheel
      still reports presses and rotation.
- [ ] Theme variables (0.7.0-rc.5, GitHub #22): with `bilresa-accent` and
      `bilresa-on-accent` set in a theme the primary button changes; with
      neither set the panel looks as before.
- [ ] Run actions (0.7.0-rc.6): set a double press to *Run actions* in the
      panel. Home Assistant's action editor appears (add an action, pick a
      service and a target, a delay and a condition work) without the panel
      reloading while you edit; save, reload the page, and the actions are still
      there. A hold set the same way runs them. A text that is not valid in the
      JSON box is refused; with the editor unavailable (try a Home Assistant
      version the editor does not load on) the simple list works and the data
      survives switching. The actions' variables (`{{ gesture }}`, `{{ device }}`)
      work in a template. Two quick presses run in order, one after the other;
      removing the binding or reloading the integration stops a running delay.
      The diagnostics download does not show the actions.
- [ ] Helper and cover actions (0.7.0-rc.6): an `input_boolean` turns on,
      turns off and toggles from a short press and a double press; an
      `input_button` is pressed (its state is the time of the last press, and
      a button never pressed still presses); a real cover opens, closes and
      stops, and the panel's warning shows beside *Open* and *Toggle* for a
      garage door. Status: pending.
- [ ] Verbs by kind of target (0.7.0-rc.6): in the panel, picking a media
      player offers play / pause, next / previous track, volume up / down and
      mute / unmute; a cover open / close / stop; a lock only *Lock*. A double
      press on a real media player does play / pause (Sonos, GitHub #17);
      mute / unmute flips the real mute; a player that is off is skipped with
      the reason in the live activity; a garage door shows the warning beside
      *Open* and *Toggle*; a button entity that was never pressed still presses.
- [ ] Scene and script targets (0.7.0-rc.4): a double press, triple press or hold
      aimed at a scene runs it; a short press on a script toggles, turns on or
      turns off; a second press stops a running script; "Turn target off" is
      refused for a scene; the live activity says "Run"; scene cycling runs a
      scene that was never activated.

## I. Stable 0.7.0: evidence per block and the physical checks still needed

> **Status: the evidence-based Gate D was accepted by the maintainer on
> 2026-12-04** (`docs/DEVELOPMENT.md`). The evidence classes below describe what
> each block already has; acceptance does not establish a hardware result.
> **P1 Run A was not done.** The maintainer owns no motorised blinds and nobody
> else has run it. On 2027-01-02 the maintainer decided to release stable 0.7.0
> without it, as a limitation stated in the release notes. That is a waiver, not a
> result: P1 stays open until someone with a real cover and Thread/Matter setup
> observes a passing result.

Under the accepted rule, physical tests are required only where no other
evidence class reaches. The classes are those of `.claude/skills/bilresa-agent-lab/references/evidence.md`:

* **F**: emulated original firmware 1.9.15 (ARM emulation of the original image;
  the firmware models match 640 of 640 sealed cases; `tests/lab/firmware`).
* **M**: the lab model, the real integration code driven by the firmware models
  (`tests/lab`, every run `hardware_claim: none`).
* **HA**: a real Home Assistant 2026.12.0 (and 2026.8.0, 2026.11.3 for the
  upgrade) in an isolated container with the lab's Matter Server imitation, run
  both through Home Assistant's own Matter client (`core_matter_client`, the
  production path) and through the dedicated WebSocket fallback.
* **P**: a physical BILRESA, recorded below.

The gesture decoder has one change in counting since the hardware-validated 0.6
line: a turn that ends on another wheel group keeps its count (0.7.0, from a
recording of a real wheel, not re-tested on one). Besides that, 0.7.0
adds a `counted` flag on a completed press, reads the switch feature map from
the node, drops a Matter event delivered twice (remembered across a reload and
a restart) and ignores a hold whose press was not seen live. Everything else
acts on decoded gestures.

### Blocks A to H

| Block | Covered by | What only hardware would add | Physical check for 0.7.0 |
|---|---|---|---|
| A. Discovery and lifecycle | HA on both event sources: setup, entities, restart, reload, Matter Server lost and back, hot-added and removed nodes, System Health, diagnostics, reconfigure; unit tests for schema bounds and fallback | the channel LEDs of the wheel (device UI, unchanged) | none |
| B. Raw gestures | F (both devices), M, P on 0.6.x; HA for the event entity, triggers, `ikea_bilresa_event` and `short_release` | radio timing, already recorded on 0.6.x | none: decoder unchanged |
| C. Bindings | M, HA (every call captured at the service bus, demo lights, covers, players, climates, numbers) | how a third-party target reacts (Zigbee2MQTT groups #9, real players, motors) | P1: Matter Server restart during a cover hold (see below) |
| D. Convenience | M, HA (ramps, watchdog, scene cycling, profiles, copying) | none | none |
| E. Soak and failure | M (fuzz with faults, 200 seeds), HA (lost connection during holds, two nodes, three channels) | days of RF use | none |
| F. Dual button | P on 0.6.0-rc.3 (F1, F2, F4); F, M and HA for the open F2/F3 rows | none new | none |
| G. Eager first notch | F and M (exact accounting, 640 sealed cases) | perceived onset on a real bulb | none: perception is not a gate |
| H. Panel | HA in a browser (layout, themes, languages, editors, verbs) | a real Sonos, cover or garage door answering | none for BILRESA |

### Event delivery after a restart, a reload or a lost connection

The one area no class used to reach was what the real transport delivers again.
It is now closed in code and checked in HA, through both event sources:

* matter.js 0.18.1 (inside matterjs-server 1.6.1) keeps the highest event number
  it has seen per node and resubscribes from the next one; matterjs-server
  pushes node events live and does not replay its history (source reading,
  `docs/MATTERJS_COMPATIBILITY.md`). A device re-sending its buffer therefore
  sends only events newer than the last one Home Assistant got.
* Whatever is delivered again anyway is dropped: the integration remembers the
  identities of handled events (number and timestamp) across a reload and a
  restart.
* A hold whose press did not arrive in the current connection, or that arrives
  more than ten seconds after its press, moves nothing; its release goes with it.
  A valid hold that was already accepted and is repeated later (also after more
  than ten seconds) is no second hold and not a late one: its release is kept.
  The engine forgets every press when the connection drops.
* A stop a cover still owes is kept for at most two minutes. The binding awaits
  the Home Assistant service result and retries after a reconnect if Home
  Assistant reports a failure. A position stop is retried only while the cover
  still reports movement in the hold's direction; tilt state does not expose
  slat movement. Only a newer valid Home Assistant command on the same axis
  (lift or tilt) targeting the cover cancels the owed stop, including indirect
  selectors and `entity_id: all` exclusions; a command on the other axis, or one
  the cover does not support, does not. A successful service result is not proof that the motor physically stopped.
* HA 2026.12.0, both event sources: an old hold re-sent and a hold without its
  press, each after a reconnect, a reload and a restart, move nothing and fire
  no held trigger; a real hold and a press and hold arriving in one report move
  and stop the cover (27 of 27 checks each). Standard triggers 35 of 35, #70,
  #90 and holds across a lost connection 17 of 17 through the core client.

Running the core client in HA for the first time found that it noticed a lost
Matter Server only after up to five seconds; fixed in `0.7.0-rc.8`.

The guards fail safe: a real hold whose press is lost, or that reaches Home
Assistant more than ten seconds late, does nothing and the user holds again.

### Open after stable 0.7.0: one targeted physical check

- [ ] **P1. Restart of the Matter Server during a hold.**
  **Run A — recovery without a competing command.** With the release candidate
  installed and the path clear, bind a cover to a hold that moves it. While it
  is moving, stop the Matter Server long enough for Home Assistant to detect the
  disconnect, release the hold, and issue no other cover command until the
  cover stops or the two-minute expiry passes. Restore the server and observe
  the cover through reconnection.
  **Expect:** if Home Assistant reports that the first stop failed, the owed
  stop is retried after reconnect, within its two-minute expiry, and the cover
  stops without resuming. Record separately whether Home Assistant reported a
  service failure and whether the physical cover actually stopped.
  **Outcome of Run A**, judged on the observed cover and the logged order of
  events, never on a service response:
  * **PASS**: the cover was observed to stop as expected (stopped at the release
    or, after a reported failed stop, at the retry within the two-minute expiry)
    and did not resume, with the order of events established from the logs.
  * **FAIL**: the cover kept moving, or resumed, after the release or after the
    retry window.
  * **INCONCLUSIVE**: the physical result, or the order of the events that
    decides it, cannot be established reliably (for example the stop cannot be
    told from the cover reaching its end, or the logs do not order the calls).
    Repeat the run; do not count it as a pass.
  An automated test or a successful Home Assistant service response is not a
  physical observation and never makes Run A a PASS.
  **Run B — newer-command cancellation (separate, optional if safe).** Only
  attempt this with a clear path, continuous supervision, and a known safe
  manual stop. Create a reported failed stop during a server interruption, then
  issue one deliberate, safe newer open/close command from Home Assistant once
  the cover is available. Record the order of the service calls and observed
  movement; confirm the older owed stop does not interrupt the newer movement.
  If the order cannot be established from the available logs and observation,
  mark this run inconclusive. Do not infer delivery or cancellation from a
  successful service response alone.
  *Why it is needed:* source inspection shows Home Assistant awaits the Matter
  cover service and the Matter client/server propagate reported command errors;
  local tests inject that failure and verify reconnect retry. These are not
  observations of matterjs-server 1.6.1 with a Thread cover. A successful
  service result still cannot prove the motor stopped, and an ambiguous delivery
  result could leave the integration unable to distinguish a missed stop from
  an acknowledged command. Run A is the delivery/actuation check; Run
  B is separate and must not be attempted if its ordering or safety is uncertain.
  This is one unresolved delivery/actuation gap, not a blanket hardware-testing
  requirement. Keep Run A open until observed with the real server and device.
  Releasing 0.7.0 without it (waived 2027-01-02) is not evidence that it works.

A check of quick presses after a restart of the remote (P2 in the earlier
draft) is no longer asked for: an event repeats only when both its number and
its timestamp match one already handled, and matter.js asks the device only for
numbers it has not delivered.

### Not required for the release (evidence from users welcome)

These depend on equipment outside BILRESA or were already open before 0.7.0;
none of them is a defect of 0.7.0 code that a physical remote would reveal.

- How a real blind motor answers *stop* and *stop tilt*, and a Somfy-style motor
  treating a stop at rest as a command (#37 reporters).
- Adaptive Lighting's reaction to its switch being turned off (#90 reporter).
- How a 0.4 s first-notch fade looks on KAJPLATS bulbs (#70 reporter).
- German wording (#87 contributor).
- The firmware items marked LIKELY or "needs hardware" in
  `tests/lab/firmware/README.md`; unchanged by 0.7.0. The C-open reports (a turn
  that ends on the next group) were seen on a physical wheel on 2026-12-30 and
  the engine follows them now; that fix was tried in an isolated Home Assistant
  with virtual lights, not with a physical remote or light.

## Recorded runs

A complete B4 hardware run is recorded across the RC.2, RC.3 and RC.4 sections
below. Unchecked items belong to the broader all-features matrix and are not
claims made by B4.

### 2026-07-18 — `v0.6.0-rc.6` deployment baseline

- annotated tag and GitHub prerelease `v0.6.0-rc.6` resolve to exact commit
  `dd14521d03786ea63a6bbe6cc365a8dbf0088f1c`;
- exact-revision GitHub Actions run `29647018640` passed hassfest, HACS
  validation, Ruff, mypy, frontend checks and the full Python suite;
- HACS installed exact `v0.6.0-rc.6`; configuration validation passed before
  restart and again after Home Assistant returned;
- loaded diagnostics report manifest `0.6.0-rc.6`, Matter Server add-on `9.1.0`
  / matterjs-server `1.2.6`, server schema 12, compatibility schema 11,
  `core_matter_client`, no fallback, two wheels, one dual button and six
  bindings;
- `wheel B` channel 1 retained the controlled-test settings: brightness
  mode, step 3%, acceleration 0%, bounds 1–100% and transition 0.0 seconds;
- the integration config entry is loaded at logger level `WARNING`, diagnostics
  list no integration issue, and post-restart logs contain no integration
  exception (only Home Assistant's standard custom-component warning).

This is deployment evidence only. No wheel gesture was requested after restart,
so RC.6 has no corrective Hardware result yet and no section G item is checked.

### 2026-07-18 — `v0.6.0-rc.5` deployment baseline

- annotated tag and GitHub prerelease `v0.6.0-rc.5` resolve to exact commit
  `e17797ac9be1f6183c6867738aed597824843487`;
- exact-revision GitHub Actions run `29645572829` passed hassfest, HACS
  validation, Ruff, mypy, frontend checks and the full Python suite;
- HACS installed exact `v0.6.0-rc.5`; configuration validation passed before
  restart and again after Home Assistant returned;
- loaded diagnostics report manifest `0.6.0-rc.5`, Matter Server add-on `9.1.0`
  / matterjs-server `1.2.6`, server schema 12, compatibility schema 11,
  `core_matter_client`, no fallback, two wheels, one dual button and six
  bindings;
- the integration config entry is loaded at logger level `WARNING`, diagnostics
  list no integration issues, and post-restart logs contain no integration
  error (only Home Assistant's standard custom-component warning);
- all three physical BILRESA devices are currently on firmware `1.9.15`.

Post-restart telemetry received scroll traffic, including cumulative count 18,
but those movements were not performed under one controlled instruction.
They are not credited to section G. No G checklist item is checked by this
deployment baseline.

### 2026-07-18 — E2490 RC.5 controlled response and accounting runs

Tester: owner operating only `wheel B`; Codex observing Home Assistant,
the integration diagnostics, recorder and sanitized Matter Server events
through MCP. Channel 1 targeted `light.shelly_dimmer` (Shelly Plus 0-10V Dimmer), with
step 3%, acceleration 0%, minimum 1% and maximum 100%.

- One deliberate slow upward notch produced its public action approximately
  18 ms after the raw InitialPress, with exactly one notch and no trailing
  duplicate. The owner noted that a single 3% change was too subtle for a
  useful subjective brightness judgement.
- One deliberate slow downward notch produced its public action approximately
  20 ms after InitialPress, with exactly one notch and no trailing duplicate.
  The target changed from brightness 201 to 194; this was also too subtle for a
  useful subjective latency judgement.
- In a controlled fast downward run at transition 1.0 seconds, Matter
  cumulative accounting decoded into deltas `1 + 1 + 2 + 2 + 5 = 11`.
  The public event sum matched exactly, the target changed from brightness 194
  to 110, and no trailing duplicate appeared. The owner perceived a delay.
- Channel 1 was then reconfigured through the normal Home Assistant config
  subentry flow to transition 0.0 seconds; target, mode, step, acceleration and
  bounds remained unchanged. No restart was required.
- In the controlled transition-0 run, Matter reported 18 notches and the public
  BILRESA event sum was also exactly 18. First target-state acknowledgement
  improved from approximately 906 ms in the transition-1 run to 548 ms, and the
  owner described the perceived delay as the smallest so far.
- **FAIL exact target outcome on installed RC.5:** brightness changed from 255
  to 140, equivalent to only 15 configured steps rather than all 18. A failing
  regression proved that a delayed Shelly state echo could clear the binding's
  calculated absolute target after the 250 ms zero-transition margin while the
  same Matter scroll was still active.
- The released, not-deployed RC.6 candidate tracks active rotary endpoints independently
  until their raw completion, with a two-second lost-completion safety expiry.
  The regression that previously produced brightness 239 instead of the
  required 224 now passes, including reversal and timeout coverage. Binding and
  engine tests pass locally (116 tests), and the full Python suite passes
  locally (316 tests). Static checks also pass. This is Static/Unit evidence
  only, not corrective Hardware evidence.
- A later rapid back-and-forth stress run was not performed under one bounded
  instruction and is diagnostic only. It showed irregular valid public batches
  including 14, 9, 6 and 14 notches. Transition 0.0 renders those batches as
  visible jumps, while the configured min/max legitimately suppress identical
  service calls and can create stationary periods during continuing input.

The exact-target failure keeps section G open. The target-tracking correction
must be validated and deployed before another controlled run. Perceived
smoothing is a separate A/B after exact accounting passes: retain the eager
first notch, then compare short measured transitions for later large batches.

### 2026-07-18 — E2489 B4 partial run on `v0.6.0-rc.2`

Tester: owner performing physical gestures, Codex observing Home Assistant,
recorder, integration diagnostics and sanitized Matter Server logs read-only.

Environment:

- Home Assistant Core `2026.7.2`, Home Assistant OS `18.1`, Python `3.14.6`;
- Matter Server add-on `9.1.0`, matterjs-server `1.2.6`,
  matter.js `0.17.6-alpha.0-20260715-3585d95fe`;
- WebSocket server schema `12`, minimum supported client schema `11`;
- installed custom integration `v0.6.0-rc.2`, event source
  `core_matter_client`, no fallback;
- one E2489 on firmware `1.9.15`, hardware `P2.0`, two Switch endpoints,
  `MultiPressMax = 2` on each;
- two wheels, one dual button and six configured bindings in the integration;
  household names, entity IDs, node IDs, serials and network identifiers omitted.

Observed results:

- **PASS F1:** System Health reported two wheels and one dual button; the E2489
  appeared as a buttons device with one custom event entity per physical
  button. Both bindings were restored and the diagnostic dump redacted node,
  serial and target identifiers.
- **PASS F2:** button 1 and button 2 each produced a single press, a double
  press, one hold and exactly one release. Core Matter and custom event
  entities agreed on endpoint and gesture. Both endpoints advertised only
  single/double/hold/release, never triple.
- **PASS F2 timing boundary:** deliberately slow pairs completed as two
  separate singles; fast pairs completed as doubles.
- **PASS F3:** separate single-press targets toggled only their configured
  lights. A configured button-1 hold target toggled exactly once. Button 2,
  configured with hold action `none`, still emitted hold/release and changed
  neither its single nor double target. A configured double target changed
  only on a completed double. A button-1 double with no double target changed
  nothing.
- **FAIL F2 overflow on the installed RC.2:** three rapid physical taps ended
  with the real device's Matter 1.6 `MultiPressComplete(0)`. RC.2's
  `decoded.get("count") or 1` converted zero to one, published a false single
  press and toggled the single-press target.
- **PASS recovery after the failure:** the endpoint position returned to zero;
  the next physical single press completed as count one and toggled its target
  normally. No recurring exception, task warning or reconnect spam appeared.
- **OPEN:** public `ikea_bilresa_event` and device-trigger agreement were not
  independently subscribed during this capture; only the two event-entity
  surfaces were compared.
- **OPEN:** installed-candidate overflow retest, approximately 15-minute
  idle-resume, dual-button/wheel concurrent no-leak, unavailable-target,
  watchdog/lost-release, integration/HA restore and controlled Matter Server
  reconnect remain.

The working tree already contains the G0 fix that rejects zero and counts above
the endpoint's advertised maximum, plus a deterministic regression test. That
implementation does not change this RC.2 result into a pass. It must be
published, installed and physically retested on the exact candidate.

Verdict: **FAIL on RC.2 overflow handling; otherwise the captured B4 gesture
and configured-binding subset passes. Overall B4 remains IN PROGRESS.**

### 2026-07-18 — `v0.6.0-rc.3` deployment and overflow retest

The owner authorized publication and deployment of the G0 compatibility
candidate. No physical button, wheel or controlled target was exercised during
the deployment baseline.

- exact release tag `v0.6.0-rc.3` resolves to candidate commit `e6e67eb`;
- all six GitHub Actions jobs passed for that revision;
- Home Assistant configuration validation passed before restart;
- HACS installed exactly `v0.6.0-rc.3` and Home Assistant restarted normally;
- post-restart diagnostics reported integration manifest `0.6.0-rc.3`, config
  entry `loaded`, Matter Server add-on `9.1.0` started, server schema `12`,
  minimum/client compatibility schema `11`, `core_matter_client`, no fallback,
  two wheels, one dual button and six restored bindings;
- the integration rediscovered both E2489 endpoints with
  `MultiPressMax = 2`;
- the post-start system log contained no matching `ikea_bilresa` entry.

Physical overflow follow-up:

- the owner made three rapid taps on the same E2489 side used for the RC.2
  failure;
- Matter Server logged the expected `MultiPressComplete(0)`;
- RC.3 received the ordered Switch sequence but diagnostics remained at
  `actions_dispatched = 0`;
- the public custom event entity and matching core Matter event entity did not
  advance or publish a false single;
- the configured target state did not change during the gesture;
- both integration and Home Assistant logs remained free of a matching error.
- an immediate normal single on the same endpoint completed as count one,
  advanced the custom and core event entities once, increased
  `actions_dispatched` from zero to one and changed only its configured target
  once; the other observed light remained unchanged.
- after approximately 2 hours 11 minutes without another valid Switch gesture
  on that endpoint, the next normal single completed as count one, advanced
  both event surfaces once and increased `actions_dispatched` from one to two;
  no queued Switch burst, reconnect, fallback or matching integration error
  appeared.
- the other E2489 endpoint then completed one single and only its Button 2
  surfaces advanced; its configured target toggled once while Button 1 stayed
  unchanged;
- the living-room wheel immediately followed on channel 3 with eight decoded
  rotate-up batches and exactly eight corresponding binding actions; wheel
  channels 1/2 and the observed dual-button targets stayed unchanged during
  the wheel activity;
- connection count remained one, fallback count remained zero and no matching
  integration error appeared.
- a controlled reload of only the IKEA BILRESA config entry returned `loaded`
  through `core_matter_client`, rediscovered two wheels and one dual button and
  restored all six bindings;
- the first physical single after that reload produced the expected
  InitialPress/ShortRelease/complete-one sequence, advanced both event surfaces
  once, dispatched one action and changed its intended target once; no old
  event replayed and no fallback or matching error appeared.

Verdict: **PASS deployment smoke and PASS real zero-count overflow safeguard.**
This confirms that RC.3 loads on Matter Server 9.1.0/schema 12 and correctly
ignores the real E2489 `MultiPressComplete(0)`. **PASS immediate recovery:** the
next valid single was neither lost nor duplicated. **PASS idle-resume:** a
single after ~2 hours 11 minutes was delivered once without a queued burst.
**PASS bounded no-leak:** the two dual-button endpoints and wheel channel 3
remained isolated during adjacent use. **PASS config-entry restore:** all
devices/bindings returned and the first post-reload single executed once.
Overall B4 remains **IN PROGRESS** for the Matter Server reconnect and targeted
failure-injection gates.

Controlled Matter Server restart follow-up:

- only the Matter Server add-on was restarted; no binding, target, integration
  option or automation was changed;
- the add-on returned to `started`, but RC.3 observed the temporarily unloaded
  core Matter config entry as `list index out of range`;
- after two five-second checks RC.3 selected `dedicated_websocket`, recorded one
  fallback and temporarily exposed the dual button as unavailable;
- all six stored bindings remained present, but this is a **FAIL** because the
  supported core Matter source did not recover in place;
- reloading only the IKEA BILRESA config entry restored `loaded`,
  `core_matter_client`, two wheels, one dual button, all six bindings and no
  active fallback.

Verdict amendment: **RC.3 FAILS the controlled Matter Server restart gate.**
RC.4 adds a one-minute runtime restart grace and has deterministic Unit
coverage for reattachment without fallback.

### 2026-07-18 — `v0.6.0-rc.4` restart recovery retest

- annotated tag and prerelease `v0.6.0-rc.4` resolve to exact release commit
  `90076cf`;
- exact-revision GitHub Actions run `29641472813` passed all six jobs;
- HACS installed exactly `v0.6.0-rc.4`, the pre-restart configuration check was
  valid and Home Assistant restarted normally;
- diagnostics confirmed manifest `0.6.0-rc.4`, Matter Server `9.1.0`, server
  schema 12, client compatibility schema 11, `core_matter_client`, two wheels,
  one dual button, six bindings and zero fallback;
- only the Matter Server app was then restarted. RC.4 recorded one disconnect,
  attached to the replacement core client, refreshed its node snapshot and
  stayed on `core_matter_client` for the full one-minute grace window;
- connection count advanced from one to two while fallback count remained zero;
  all three devices stayed represented and all six bindings remained present;
- no matching `ikea_bilresa` system-log entry appeared;
- the first physical Button 1 single afterward advanced both the custom and
  core Matter event entities once and dispatched exactly one binding action;
- its intended light changed from off to on once. Button 2 and the three other
  observed light targets remained unchanged.

Verdict: **PASS RC.4 controlled Matter Server restart recovery and PASS first
post-restart physical single without loss, duplication or cross-button leak.**
The targeted failure-injection follow-up below closes the two remaining B4
gates.

### 2026-07-18 — `v0.6.0-rc.4` targeted B4 failure injection

- Home Assistant Core `2026.7.2`, Home Assistant OS `18.1`, Matter Server app
  `9.1.0`, server schema 12 / client compatibility schema 11 and installed
  integration `v0.6.0-rc.4` were unchanged.
- The owner explicitly selected a safe dimmable target. Button 2 was
  temporarily changed from hold-none to hold-ramp-up while its single and
  double targets stayed unchanged. Its exact original payload and revision
  were captured before the change.
- The first bounded hold produced `long_press` at `13:30:55.975` and
  `long_release` 21.825 seconds later. It correctly stopped on release but did
  not qualify as a watchdog test. Two later physical singles affected only
  Button 2's configured single target and left the other observed targets
  unchanged.
- The deliberate lost-release run produced `long_press` at `13:32:44.658`.
  The integration logged
  `Stopping hold-to-ramp after 30 seconds without a release event` at
  `13:33:14.664`, 30.006 seconds later. The physical `long_release` arrived
  afterward at `13:34:03.490`; it did not restart the ramp or dispatch a stale
  command.
- The source stayed `core_matter_client`, connection count stayed one and
  fallback count stayed zero. The safe dimmable target remained at the prepared
  100% ceiling; the other observed targets did not change during the qualifying
  watchdog run.
- Button 2 was then restored through the revision-checked panel API. The
  original revision `73c03e349fe721d3` returned exactly, its hold action was
  again `none`, and the safe target returned to its original `off` state.
- With the existing channel-2 wheel target naturally `unavailable` while its
  power relay was off, two physical detent batches were decoded. The binding
  emitted one transition-deduplicated
  `Skipping BILRESA action while target ... is unavailable` warning, made no
  target change and produced no recurring command, integration error or
  fallback.
- Power was restored and the target recovered from `unavailable` to `on`.
  A clean clockwise detent decoded through the channel's up endpoint and moved
  brightness from 128 to 135 (the configured 3% step). This confirms normal
  operation and physical clockwise-to-brighten direction after recovery. The
  target was finally restored to its original 100% brightness.

Verdict: **B4 HARDWARE PASS on `v0.6.0-rc.4`.** The complete recorded run now
covers real E2489 discovery and grammar, both endpoints, normal and overflow
multi-press behavior, independent binding outcomes, hold toggle/none,
lost-release watchdog, idle resume, cross-endpoint/node isolation, config-entry
reload, Matter Server restart recovery, unavailable-target suppression and
normal-path recovery. The optional paired two-button hold-ramp profile was not
configured and is not claimed.

### 2026-07-15 - `v0.5.7-rc.2` run in progress

Tester: owner with Codex read-only MCP observation.

Environment recorded at start:

- Home Assistant Core `2026.7.2`, Home Assistant OS `18.1`, Python `3.14.6`;
- Matter Server add-on `9.0.4`, matterjs-server `1.1.7`, matter.js `0.17.4`,
  WebSocket schema `11`;
- custom integration `0.5.7-rc.2`, installed through HACS;
- event source `core_matter_client`, connected, no fallback reason;
- two discovered wheels and three configured bindings;
- physical wheels have mixed firmware: one `1.9.15`, one `1.8.7`, both hardware
  `P2.0`;
- exact network, registry, serial, node, entity and target identifiers omitted.

Read-only baseline results:

- **PASS:** integration config entry loaded and Matter event source connected;
- **PASS:** coordinator discovered two BILRESA nodes, each with all three channel
  role groups in diagnostics;
- **PASS:** System Health reported `core_matter_client`, two wheels, three
  bindings, matter-server `1.1.7` / matter.js `0.17.4`, and no fallback;
- **PASS:** no current `ikea_bilresa` system-log or error-log entry;
- **FAIL:** both physical wheels do not appear once with their correct user
  names in the custom integration device presentation.

Compatibility finding behind the discovery failure:

- firmware `1.9.15` exposes Basic Information Serial Number attribute
  `0/40/15`; its custom event entities merge onto the corresponding core Matter
  device and inherit the user name;
- firmware `1.8.7` does not expose `0/40/15` in the live Matter diagnostics;
- the current custom integration links to the core Matter device only through
  `matter:serial_<serial>` when that attribute exists;
- therefore the `1.8.7` wheel's three event entities are created on a separate
  default-named BILRESA device instead of the user-named Matter device;
- both Matter devices themselves are available, so this is a device-registry
  linking/presentation defect, not evidence that gesture reception is broken.

No Home Assistant state, registry entry, integration option, logger level or
device was changed during this baseline. Gesture, binding, lifecycle, fallback
and soak checks remain pending. Final verdict remains **IN PROGRESS**.

An unreleased fix candidate was subsequently implemented in the working tree.
It resolves the exact core Matter operational identifier from the matching
server's compressed fabric ID and node ID when serial is absent, refuses
ambiguous matches, migrates the custom event entities from a legacy standalone
device, and refreshes wheel metadata after a firmware update. Static checks are
recorded in `PROJECT_STATUS.md`; CI, deployment, registry migration and physical
hardware verification remain pending. The recorded discovery failure above is
not converted to a pass by implementation alone.

A later read-only MCP recheck on 2026-07-15 still reported firmware `1.8.7` for
the affected wheel and `1.9.15` for the other wheel. No Home Assistant state was
changed by that check.

`v0.5.7-rc.3` deployment/registry smoke result:

- CI passed on exact commit `6db5b5b` with 51 tests and 56% total coverage;
- HACS installed exactly `v0.5.7-rc.3`, config preflight passed and HA restarted;
- integration loaded through `core_matter_client` with two wheels, three
  bindings and no event-source fallback;
- exactly two unique BILRESA devices appeared with the correct user names;
- firmware `1.8.7` remained installed on the affected wheel, proving that the
  serial-independent registry path—not a firmware update—removed the duplicate;
- each physical wheel had both Matter and `ikea_bilresa` sources and exactly
  three custom event entities;
- no matching `ikea_bilresa` system-log or error-log entry was present.

This passes the live HA registry/presentation portion of discovery. No wheel was
pressed or rotated during this deployment, so raw gestures, bindings, lifecycle,
fallback injection and soak checks remain pending and the overall verdict stays
**IN PROGRESS**, not Hardware PASS.

Physical gesture smoke continued later on 2026-07-15 against the same installed
`v0.5.7-rc.3` and environment:

- **PASS:** firmware `1.8.7` wheel, channel 1, slow clockwise mapped to
  `rotate_up` and slow counter-clockwise mapped to `rotate_down`;
- **PASS:** a faster clockwise movement on that channel produced six ordered
  `rotate_up` entity updates with deltas `3, 2, 3, 3, 3, 1` (15 total); the
  device's physical count was not independently instrumented, so this does not
  prove absolute no-loss accuracy;
- **PASS:** the same channel produced `press`/`presses: 1`,
  `double_press`/`presses: 2`, and `triple_press`/`presses: 3`;
- **OBSERVED:** a deliberately slower first triple-press attempt exceeded the
  device's multi-press window and completed as separate single presses; a fast
  retry completed correctly as one triple press;
- **PASS:** a roughly two-second hold produced one `hold` followed by exactly
  one `release`;
- **PASS:** firmware `1.8.7` channels 2 and 3 each produced clockwise,
  counter-clockwise and single-press events only on the selected channel;
- **PASS:** firmware `1.9.15` channels 1, 2 and 3 each produced clockwise,
  counter-clockwise and single-press events only on the selected channel;
- **PASS:** throughout the batch the event source remained
  `core_matter_client`, fallback count remained zero, and no matching
  `ikea_bilresa` or Matter error-log line appeared.

This provides Hardware evidence for both firmware versions, all six channel
routes, direction decoding and the representative channel-1 gesture set. Target
binding outcomes, event-entity/device-trigger/custom-event agreement, lifecycle,
fallback injection, UI flows and soak tests were not observed. Overall verdict
remains **IN PROGRESS**; the raw-gesture smoke subset is **PASS**.

A subsequent channel-2 binding observation on the firmware `1.9.15` wheel found
that two separate physical single presses toggled the configured light. Once
the public `press` event appeared, the target state followed after 114 ms and
424 ms respectively. The larger perceived delay therefore occurred before the
binding service call while the device/integration waited for
`MultiPressComplete` to classify single/double/triple. No household identifiers
are recorded here.

The working tree now contains an explicit low-latency candidate. A binding set
to fast response reacts once to `ShortRelease`; a binding set to multi-press
recognition waits for completion. The form rejects fast response with a
configured double/triple target, and public events retain completion-based
classification. This candidate has not been deployed or physically tested and
must not be marked Hardware until a later installed build confirms response
time and exactly-once behavior.

A channel-1 brightness measurement on the same firmware `1.9.15` wheel then
used the installed `v0.5.7-rc.3` binding with step 3%, zero acceleration and a
one-second transition. Slow down/up and faster down gestures produced 3/5/6
decoded updates, total deltas 9/13/18 and event-stream durations
1.032/2.051/2.095 seconds. The first recorded light-state updates followed the
first decoded events after 1.166/1.125/1.098 seconds. The light moved from 100%
to 46%, and no matching BILRESA or Matter error appeared. This passes the live
rotation-to-binding data path; visual onset/smoothness and absolute physical
notch accuracy were not independently measured.

When a run is completed, append a dated section containing the environment,
checked/failed items, relevant redacted logs, fixes made, commit SHA, and final
verdict: `PASS`, `PASS WITH LIMITATIONS`, or `FAIL`.

### 2026-07-15 - `v0.5.7-rc.4` deployment baseline

- Release commit `36f9c1c` passed exact-revision CI run `29431669462`:
  hassfest, HACS validation, Ruff, mypy and 112 tests passed with 68% total
  coverage.
- HACS installed exactly `v0.5.7-rc.4`; the Home Assistant configuration check
  was valid before restart.
- After restart, Home Assistant Core 2026.7.2 / Python 3.14.6 loaded the
  integration through `core_matter_client` with two discovered wheels, four
  bindings and no fallback reason.
- No integration system-log entry or error was present; only Home Assistant's
  standard custom-integration loader warning matched in the raw error log.
- An existing binding's reconfigure schema exposed Button response with the
  compatibility default `multi_press`. The deployment did not recreate or
  automatically change any binding, target or automation.

This is a deployment baseline only. No physical press or rotation was performed
against RC.4 yet, so every RC.4-specific Hardware item remains open.

### 2026-07-15 - `v0.5.7-rc.5` fast-response timing

- Release commit `4ad3fd8` passed exact-revision CI run `29434960588` with
  hassfest, HACS validation, Ruff, mypy, 122 tests and 69% total coverage.
- HACS installed exactly `v0.5.7-rc.5` after a valid configuration check; Home
  Assistant Core 2026.7.2 restarted with two wheels, three current bindings,
  `core_matter_client` and no fallback reason.
- The tested firmware `1.9.15` wheel's channel-2 binding was confirmed in Fast
  response mode. DEBUG was scoped only to
  `custom_components.ikea_bilresa.binding`.
- Five normal single presses produced the following elapsed-time ranges from
  receipt of raw `ShortRelease`: service dispatch 0.1-0.4 ms,
  `MultiPressComplete` 2.9-12.0 ms, and first target-state acknowledgement
  86.9-111.2 ms.
- Mean timing was approximately 0.2 ms to dispatch, 6.0 ms to completion and
  95.5 ms to target acknowledgement. Each trace completed as one press, no
  duplicate binding action was observed, and no integration/system error was
  present.

**PASS WITH LIMITATIONS:** the fast binding path dispatches exactly once and
immediately after `ShortRelease`, but completion follows only about 6 ms later
on this firmware. The remaining perceived delay is not in the binding dispatch
path. Physical release-to-Matter delivery and actual relay actuation are not
observable from HA timestamps, and firmware `1.8.7` has not yet been measured
with the same trace.

### 2026-11-18 — Philips Hue scene recipe

[@amodig](https://github.com/amodig) tried the automation on a physical
BILRESA scroll wheel and confirmed it worked. The setup was Home Assistant
Green with Core `2026.11.2`, BILRESA `0.7.0-rc.5`, and a Hue group with one
lamp and two scenes. The automation used the Hue v2 scene selector and the
wheel's completed-press triggers, with brightness handled by its channel
binding. The published example uses generic entity IDs and checks that the lamp
reports `on` before cycling scenes. [Hue recipe](en/events-and-automations.md#recipe-cycle-philips-hue-scenes-with-a-press)

**PASS WITH LIMITATIONS**

The result covers one installation. The unavailable-state guard was checked
against the Home Assistant action schema and by inspection. Wheel firmware
and behaviour with multiple lights in the Hue group were not verified.

### 2026-11-21 — a limit of 0 on a number helper

- @Hinrixx3026 reported this run in pull request #71: one BILRESA scroll wheel
  (firmware `1.9.15`, hardware `P2.0`) on Home Assistant Core `2026.11.2` with
  Matter Server app `9.3.0`, and `v0.7.0-rc.7` **with a manual local edit** that
  treats a limit of 0 as a limit. It was not a released build, and no commit SHA
  was given, so it is kept as a contributor's report and not counted as evidence.
- Target: an `input_number` from -10 to 0 in steps of 1, 10% per notch, 1 s
  smoothing, no acceleration. Before the edit (2026-11-13) one notch up at -1
  calculated 10.
- One notch up at -1 set the helper to 0. Another notch up at 0 left it at 0. One
  notch down at 0 set it to -1.

**PASS WITH LIMITATIONS**

Not tested: a released version, a thermostat, other or unusable ranges, and whether
the notch at the limit sent a needless command.

### 2026-12-09 — filtered CurrentPosition subscriptions

- A contributor tested branch `fix/filtered-switch-position-subscriptions`
  (commit `1f64c1b`) on Home Assistant Core `2026.12.1`, which ships
  `matter-python-client` `1.6.1`, with one BILRESA scroll wheel (E2490) and
  one BILRESA dual button (E2489). The build was installed from a fork through
  the Home Assistant Marketplace. Uninstalling the previous installation there
  removed the config entry with all bindings, so the integration was set up
  again before the run. HAOS, Matter Server app, firmware and SDK versions were
  not recorded.
- Diagnostics showed `event_source` = `core_matter_client`, so the changed
  code path was in use.
- Button presses raised `event_counts.attribute_updated`: Switch
  CurrentPosition reached the coordinator through the filtered subscriptions.
- A held button reported `observed_duration_ms` = 1217 on `release`.
- Rotation and presses drove the configured bindings as expected.
- After reloading the core Matter integration, position updates arrived
  again.
- No errors in the log and no stalls were observed.

**PASS WITH LIMITATIONS**

Reported as a summary by the contributor; per-variant results were not given
separately. Not tested: a Matter Server app restart, an install with many
Matter devices under load (the case this change targets), and a re-interview
that changes a BILRESA's endpoints.

### 2026-12-09 — filtered subscriptions, review follow-up

- The same contributor repeated the checks on the review follow-up (branch
  head `31a0ece`, code from `8d0ca27`), which replaces the catch-all
  subscription with one subscription per node and server event type. The
  build was installed as an update from the fork through the Home Assistant
  Marketplace, without uninstalling. Devices and Home Assistant version were
  not restated for this run.
- Diagnostics showed `event_source` = `core_matter_client`.
- Button presses raised `event_counts.attribute_updated`.
- A held button reported `observed_duration_ms` = 2297 on `release`.
- Rotation and single and double presses drove the configured bindings, so
  gesture `node_event`s arrive through the per-event-type subscription.
- After reloading the core Matter integration, position updates arrived
  again.
- No errors in the log and no stalls were observed.

**PASS WITH LIMITATIONS**

Reported as a summary; per-variant results were not given separately. Not
tested: a Matter Server app restart and an install with many Matter devices
under load.

### 2026-11-18 — BILRESA reload and false disconnect repair

- Codex observed Home Assistant Core `2026.11.2` on HAOS `18.4` with two
  BILRESA scroll wheels and BILRESA `0.7.0-rc.5`. The Matter Server app was
  running matter.js. Its installed version, `9.3.0`, was confirmed after the
  run. The SDK, schema, and wheel firmware versions were not recorded.
- Before the fix, reloading BILRESA made “Cannot reach the Matter Server”
  reappear while diagnostics still showed Home Assistant's Matter client
  connected.
- After applying the coordinator guard locally, `ha core check` passed and
  `ha core restart` loaded the change.
  BILRESA reloaded successfully, both wheels appeared, and diagnostics showed
  live Matter event delivery connected. Repairs was clear 71 seconds after
  reload and remained clear at the subsequent version check.
  [Issue #84](https://github.com/Vituhlos/ha-ikea-bilresa/issues/84)

**PASS WITH LIMITATIONS**

Physical gestures, a forced Matter Server outage, and a live build from the
stable branch remain untested.
