# Known limits of the lab

Name the limits a result depends on whenever you report it.

## Time and delivery (assumed, not measured)

- **Tick length not measured.** 1/1000 s per tick is read from the SysTick set-up
  of both firmware images (static analysis), never measured on a device; sweeps
  add 1/1024 and 1/950 s, a band of about 8 %. `tick_basis` can only be `assumed`.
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
  bindings and outside changes, and (its extras) attribute reports, targets
  dropping out and coming back, hold ramps on lights and, with faults, malformed
  counts; it never makes a scene, a sequence or a double/triple-press target.
  `--effects` (v2) takes out acceleration, perceptual curves, fades, echo delays,
  outside changes and drop-outs, and turns a light's hold toggle into a ramp, so
  the effect oracles judge more runs.
- **Measured strength:** `docs/AGENT_LAB_COVERAGE_MUTATION.md` (coverage and
  mutation score, headline numbers). Diagnostics counters and the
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

Check `tests/lab/targets.py`,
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
accepted by `binding_errors` (`gesture_verbs.verb_for`) and is a no-op in core
(`press_supported`); `color_temp` rotation on a light in hs mode restarts from the
middle of the range (`LightBinding._rotate_color_temp`; `effect_net_movement` does not judge
it: the start is undefined).

## Rotation benchmark and temporal targets

Use the [benchmark and capability matrix](../../../../docs/ROTATION_BENCHMARK.md)
when a finding depends on transition overlap, modeled physical brightness,
report generation and delivery, or light-member heterogeneity. The opt-in v2
profile samples physical brightness on simulated time. Run real service/task
ordering in isolated HA. P1 Run A remains a physical gate.

## Choose a Stage 3 boundary

Use the fast Lab for deterministic integration decisions and the ARM
sandbox for predictions backed by executed device instructions. To check
the actual isolated HA event source, run the disposable Matter runner
with the desired `--event-source`; use its reported source as the oracle.
Match recordings by digest and compare endpoint/event sequence only where
both backends observe it. Keep firmware ticks, protocol event numbers and
elapsed wall time separate. OTNS controls the radio of an independent
Thread mesh. Its BR ping run provides no Matter application evidence. The
local reset debugger fails at unsupported MMIO and only models the
documented ready-to-sleep clear. Keep original images and detailed local
debug dumps in the existing research sandbox.
[Virtual Lab Stage 3](../../../../docs/VIRTUAL_LAB.md#stage-3--firmware-checkpoints-and-protocol-fidelity)

## Select a Stage 4 experiment

Use the [local engine and research catalog](../../../../tools/virtual_matter/README.md#stage-4-local-engine-and-transport-experiments)
to run supported backends against the same recording. Compare only shared
observables and inspect unsupported or partial actor outcomes. Keep actual
Matter subscription priming, stock historical reads, and test-relay injection
as separate evidence. A redundant HA action after replay is a binding
observation; a counter in the relay alone says nothing about BILRESA.
Use the OTNS run for IPv6/UDP and router availability. It has no Matter
application attached. A reset experiment may advance only across named MMIO
with documented semantics and explicit scenario assumptions. Preserve the
stop address if the next access depends on unknown device state.

## Stage 5 native Thread and firmware campaigns

Use the versioned local API for bounded synchronous runs and result lookup.
Use the external ARM campaign to check physically plausible electrical boundaries.
A shared event-order match is weaker than a full original harness verdict.
Treat an unknown IRQ-route or VTOR value as unresolved unless evidence provides
the exact scenario initial state. Store any exploratory state explicitly.
Use packet captures and independent endpoints to delimit the simulated Thread
route. Matter commissioning and HA delivery need their own Thread-path evidence.
[Reproduction commands](../../../../tools/virtual_matter/README.md#stage-5-firmware-campaigns-and-native-thread)

## Stage 6 protocol and sweep evidence

Use the Thread-only backend for Matter commissioning evidence. Check
both pcap interfaces, the endpoint network inventory, and the isolated HA
event source. Record Thread dataset preattachment separately from Matter
commissioning. Use the firmware sweep catalog to distinguish a completed
match, a mismatch, a refusal and a batch timeout. Cancel at the batch
boundary and export the smallest evidenced case without raw firmware or
fabric artifacts. Treat an application handoff profile as separate from a
physical reboot. [Commands](../../../../tools/virtual_matter/README.md#stage-6-matter-over-simulated-thread)

## Stage 7 recovery and adaptive exploration

Use the two passive recovery regressions to qualify a fresh stock
subscription across a packet-confirmed cut. Require a changed subscription
ID and a resulting HA action. Keep historical Read controls outside the
cut. A route blackhole says nothing about actual RF, sleepy Matter ICD
management, or BLE provisioning. On-network discovery follows fixture
dataset attachment. ARM CPACR inspection models the supported permission
values and stops on PORD. Adaptive semantic coverage is distinct from
instruction coverage. Report initial and per-case rerun verdicts when
evaluating a batch refusal. Read the [Stage 7 evidence](../../../../docs/VIRTUAL_LAB.md#stage-7--stock-subscription-recovery-and-deeper-firmware-checkpoints).
