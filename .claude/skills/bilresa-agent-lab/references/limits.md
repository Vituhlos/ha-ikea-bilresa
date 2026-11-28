# Known limits of the lab

Name the limits a result depends on whenever you report it.

## Time and delivery (assumed, not measured)

- **Tick length unknown.** 1/1024 s per tick is assumed (it fits two hardware
  observations, neither proves it); sweeps add 1/1000 and 1/950 s, a band of about
  8 %. `tick_basis` can only be `assumed`.
- **Delivery model assumed:** events arrive one by one, in order, with latency 0,
  no batching, no replay after a resubscribe, no `event_number` deduplication.
  Faults (`drop`, `duplicate`, `delay`, `outage`) are injected by the lab; no
  device has been seen to do them. `malformed` (v2) rewrites a multi-press count
  to 0, -1, 300 or leaves it out: a model of a corrupt event, not a firmware path.
  While the link is down events are lost, not queued: true by the lab's
  construction.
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
  (events enter at `coordinator._on_event`), the panel API, the config flow, per-
  wheel settings (disabled channels, dial step), node removal, re-setup of
  bindings. `Switch.CurrentPosition` reports (`ep/59/1`) are generated but the
  integration follows `59/0` (`known_issues.SUSPECTED_CURRENT_POSITION`), so
  `GestureEngine.observe_position` is never called by a faithful report.
- Blocked on purpose: user scripts and sequences, area/device/label targets, any
  service no lab target models. See `tests/lab/agentlab/capabilities.py` or
  `python -m tests.lab.agentlab describe`.
- Fuzz generator v1 covers one E2490 (node 14) and one E2489 (node 9001), light
  targets, brightness bindings with linear/perceptual curves, toggle/none clicks,
  `multi_press`/`fast` button responses, transitions 0 or 0.5 s. Generator v2
  (`--v2`) covers every mode and target kind, two wheels and two pairs, multi-light
  bindings and outside changes, and (extras, WP-F) attribute reports, targets
  dropping out and coming back, hold ramps on lights and, with faults, malformed
  counts; it never makes a scene, a sequence or a double/triple-press target.
  `--effects` (v2) takes out acceleration, perceptual curves, fades, echo delays,
  outside changes and drop-outs, and turns a light's hold toggle into a ramp, so
  the effect oracles judge more runs.
- **Agent Lab v1 is frozen (AL-03 WP-F).** Measured strength and what it still
  does not judge: `docs/AGENT_LAB_COVERAGE_MUTATION.md` (mutation score per
  module, the remaining survivors by reason). Diagnostics counters and the
  activity feed are in every report but only `tools/lab_mutate.py` compares them;
  no invariant judges them. `no_stale_engine_state` judges press starts but not a
  binding's fast-press flag (it expires after 2 s by design, every run ends with a
  longer tail).
- Effect oracles (`oracles.py`) judge final values only under stated
  preconditions; in plain v2 campaigns most runs are `not_applicable` for
  `effect_net_movement`, `effect_monotone` and `multi_target_aligned` (acceleration,
  echo delays, outside changes, several bindings on one target). Read the `judged`
  counts. Their tolerances are bounds, not exact references, and the linear
  reference exists only for linear, unaccelerated, unclamped runs.
- Not judged by any oracle: perceptual and accelerated end values (only bounds,
  attribution and rate apply), a target moved by several bindings at once, the
  `fast`/`instant` press paths' parity, scenes and sequences, the light group's
  wandering reports.
- `corpus replay` `gone` can mean a fix, or a changed generator, model or
  invariant.
- The ARM bridge compares only the firmware model, never the integration; it
  cannot convert non-integer ticks or an E2490 under `timer-first`.
- `tools/lab_diff.py`: compares traces at 3 decimals; when the two sides' labs
  differ a difference may come from the lab (use `--lab invoker`); with
  `--lab invoker` the lab may use integration internals that changed between the
  versions (shown as a side error, not as a behavioural difference).

## Targets and modes

Status of `lab/al03` (AL-03 WP-A/WP-B); check `tests/lab/targets.py`,
`TARGET_KINDS_V2` in `tests/lab/agentlab/recording.py` and `ALLOWED_SERVICES` in
`tests/lab/service_spy.py` for the current truth.

| Target kind | Lab class | Binding modes | Effect oracles that can judge it |
|---|---|---|---|
| `light` | `LightTarget` (`color_modes`, kelvin range, mireds, rgb bytes) | `brightness`, `color_temp`, `color` (also multi-light) | all; hue is never judged for monotonicity |
| `group_light` | `GroupLightTarget` | `brightness` | range, attribution, rate, parity (never monotone or net: its reports wander) |
| `cover` | `CoverTarget` (`travel_seconds`) | `cover_position` | all with `travel_seconds` 0; no toggle parity (cover toggle moves it) |
| `fan` | `FanTarget` (`speed_count`) | `fan_speed` | all; the device grid (100 / speeds) widens the tolerance |
| `media_player` | `MediaPlayerTarget` (`volume_steps`) | `volume` | all; parity reads its power |
| `climate` | `ClimateTarget` (`rounds_to_step`) | `temperature` | all; parity reads `hvac_mode` |
| `number` | `NumberTarget` (`number.*`, `input_number.*`) | `number` | all but parity (no on/off state) |

Every scroll mode has a target. Presses go through `homeassistant.*` (and the
entity's own verbs); `scene.turn_on` is allowed but no lab target is a scene.
Known integration observations the oracles show (not lab artefacts): a press
`toggle`/`on`/`off` on a `number`/`input_number`, or `on`/`off` on a cover, is
accepted by `binding_errors` (`gesture_verbs.py:161-187`) and is a no-op in core
(`press_supported`); `color_temp` rotation on a light in hs mode restarts from the
middle of the range (`binding.py:1569-1571`; `effect_net_movement` does not judge
it: the start is undefined).
