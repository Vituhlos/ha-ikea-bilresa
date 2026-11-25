# Known limits of the lab

Name the limits a result depends on whenever you report it.

## Time and delivery (assumed, not measured)

- **Tick length unknown.** 1/1024 s per tick is assumed (it fits two hardware
  observations, neither proves it); sweeps add 1/1000 and 1/950 s, a band of about
  8 %. `tick_basis` can only be `assumed`.
- **Delivery model assumed:** events arrive one by one, in order, with latency 0,
  no batching, no replay after a resubscribe, no `event_number` deduplication.
  Faults (`drop`, `duplicate`, `delay`, `outage`) are injected by the lab; no
  device has been seen to do them. While the link is down events are lost, not
  queued: true by the lab's construction.
- **Tie order** of an input and a timer on one tick is a policy (`input-first` by
  default); most runs never exercise it.
- **Synchronous task queue and fake timers:** coroutines are driven step by step;
  asyncio interleavings, service-call latency and real Home Assistant scheduling
  are invisible.
- Every node is assumed to be linked to a device registry entry.

## Firmware models

- Fitted to the ARM emulation of the original firmware 1.9.15 (sealed set 2
  matched 640 of 640 cases), under the harness conventions: integer ticks,
  input-first timers, scans on a 20-tick grid. Agreement with an emulation, not
  with hardware.
- UNKNOWN, refused or flagged: a FIFO past 256 pairs (refused), holds past 65535
  passes (`extrapolated`), descriptor id 1, the optics of the indicator calls,
  electrical filtering, RTOS priorities.
- LIKELY only (static analysis): the E2490 group active flags follow live
  subscriptions and the firmware moves the selector onto an active group. In the
  lab `active_groups` and the selector are inputs, so some states (selector 1 with
  group 1 inactive) are harness states a real device may never reach.

## Reach

- Never reached: event entities and device triggers, the Matter source layers
  (events enter at `coordinator._on_event`), `Switch.CurrentPosition` attribute
  reports, the panel API, the config flow.
- Blocked on purpose: user scripts and sequences, area/device/label targets, any
  service no lab target models. See `tests/lab/agentlab/capabilities.py` or
  `python -m tests.lab.agentlab describe`.
- The fuzz generator covers one E2490 (node 14) and one E2489 (node 9001), light
  targets, brightness bindings with linear/perceptual curves, toggle/none clicks,
  `multi_press`/`fast` button responses, transitions 0 or 0.5 s. A quiet campaign
  says nothing about other modes, targets, external state changes or multiple
  wheels.
- Invariants are black-box counts plus a few white-box state checks; no
  general effect oracle on final target values yet.
- `corpus replay` `gone` can mean a fix, or a changed generator, model or
  invariant.
- The ARM bridge compares only the firmware model, never the integration; it
  cannot convert non-integer ticks or an E2490 under `timer-first`.
- `tools/lab_diff.py`: compares traces at 3 decimals; when the two sides' labs
  differ a difference may come from the lab (use `--lab invoker`); with
  `--lab invoker` the lab may use integration internals that changed between the
  versions (shown as a side error, not as a behavioural difference).

## Targets and modes

<!-- WP-A updates this section when its new targets and modes land. -->

Status of the `lab/al02a` line; check `tests/lab/targets.py`,
`TARGET_KINDS` in `tests/lab/agentlab/recording.py` and `ALLOWED_SERVICES` in
`tests/lab/service_spy.py` for the current truth.

| Target kind | Lab class | Binding modes it can exercise |
|---|---|---|
| `light` | `LightTarget` | `brightness` (brightness and transition only) |
| `group_light` | `GroupLightTarget` | `brightness` on a light group |
| `number` | `NumberTarget` | `number` (`number`/`input_number` `set_value`) |
| `climate` | `ClimateTarget` | `temperature` (`climate.set_temperature`) |
| `media_player` | `MediaPlayerTarget` | `volume` (`volume_set`; clicks may call `volume_mute`, `media_play_pause`) |

Integration modes with no lab target yet: `color_temp`, `color`,
`cover_position`, `fan_speed`. A binding in one of those modes is refused by the
service spy (recorded as a blocked access), so those paths cannot be explored.
Toggle/on/off clicks go through `homeassistant.*` and `light.*`; `scene.turn_on`
is allowed.
