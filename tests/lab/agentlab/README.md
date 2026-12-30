# BILRESA Agent Lab

An offline lab in which an agent drives virtual IKEA BILRESA E2490 / E2489 devices
through the **real** integration code (coordinator, parser, `GestureEngine`,
`LightBinding`) and gets machine-readable results. It needs no Home Assistant, no
Matter Server and no device. It lives under `tests/lab/` and is not shipped.

**Every result is a simulation.** The devices are firmware models
(`tests/lab/firmware/`, from the F4/F5 ARM emulation) and the delivery to the
integration is a model too. `hardware_claim` is `"none"` in every report. A finding
`violated_in_grid` here was violated under every assumption combination of the grid
tried, nothing more: it is not a claim of robustness.

## Use it

```python
from tests.lab.agentlab.session import LabSession

with LabSession(id="my-run") as lab:
    wheel = lab.add_e2490("wheel", node_id=14)
    lab.add_target("light", "light.lab", on=True, brightness=128)
    lab.add_binding({"node_id": 14, "channel": 1, "target": "light.lab",
                     "mode": "brightness", "step": 3, "step_curve": "linear",
                     "transition": 0.0})
    wheel.rotate(direction=1, impulses=6, at=3)   # 2 encoder steps per impulse
    wheel.click("center", at=800)
    lab.settle()
    report = lab.report()                         # invariants, timeline, summary
    recording = lab.recording()                   # replayable, absolute ticks
```

* `LabSession` is the one interface. Whatever you do is appended to a **recording**
  (`bilresa-lab-run/1`, or `/2` when it needs v2, see below): setup, assumptions
  and every operation with an absolute tick. Macros (`rotate`, `press`, `click`)
  are expanded to primitive operations.
* `run(recording)` replays it to the same digest. A report embeds its recording.
* `sweep(recording)` repeats a run under tick lengths 1/1000, 1/1024, 1/950 s and
  both tie orders and classifies every expectation: `held_everywhere` (applied
  and held in every cell), `violated_in_grid`, `not_applicable` (applied in no
  cell) or `model_dependent`. An empty tick or tie-order axis is refused.
* `experiments.EXPERIMENTS` is the experiment pack: each one states its prediction
  before it runs, and the report compares it with the outcome.

```text
python -m tests.lab.agentlab describe
python -m tests.lab.agentlab run recording.json --out report.json
python -m tests.lab.agentlab run recording.json --tick 1/1000 --tie timer-first
python -m tests.lab.agentlab sweep recording.json --out sweep.json
python -m tests.lab.agentlab experiment list
python -m tests.lab.agentlab experiment run reconnect_lost_events
python -m tests.lab.agentlab experiment run all --out experiments.json
python -m tests.lab.agentlab experiment run all --strict
```

Exit codes: 0 expectations held, 1 violated, 2 invalid input (including a refusal by
a firmware model), 3 a safety guard fired, 4 internal error, 5 tick budget exhausted,
6 the run did not settle (no verdict is drawn from it). `experiment run` gives 1 only
when an outcome differs from the recorded one (`as_recorded`: a refuted prediction
carries its `note`; an unsettled run is never as recorded); `fuzz` gives 1 when the
run differs from its campaign's baseline (see below), when a metamorphic relation is
violated, or when a seed was refused, ran out of budget or did not settle.
`--strict` on either gives 1 for any refuted prediction or any finding.

`rotate(direction=1, ...)` is "down" (dims a light), 0 is "up". A recording carries
`end_tick`, so a replay stops exactly where the recorded run stopped.

## Assumptions (named in the recording and in every report)

| Assumption | Default | Status |
|---|---|---|
| seconds per tick | 1/1000 | read from the SysTick set-up of both images; not measured on a device |
| tie order of events on one tick | input-first | the choice of the emulation host |
| latency | 0 ticks | assumed |
| faults: `drop`, `duplicate`, `delay`, `outage` | none | injected by the lab; no device has been seen to do them |
| fault `malformed` (v2): a multi-press count rewritten to 0, -1, 300 or left out | none | a lab MODEL of a corrupt event; no firmware path is known to send one |
| every node is linked to a device registry entry | yes | lab assumption |
| `tick_basis` | assumed | the only value accepted; nothing is calibrated |

## What the lab does not reach

See `capabilities.py` (also printed by `describe`): user action sequences and scripts,
area/device/label targets and services no lab target models (scenes, locks, ...) are
blocked on purpose; event entities, device triggers, the Matter source layers, the
panel API and the config flow are never reached. A quiet run says
nothing about those paths.

## Safety

The session always installs its own network guard and patch-drift check, in or out of
pytest (`pytest.MonkeyPatch.context()` is only a patcher). Events sent while the
link is down (`disconnected`/`shutdown` until `connected`) are lost, not queued. The harness gives the integration
a `hass` with four attributes, and anything else it touches is refused and recorded;
a run that triggered a refusal must acknowledge it or its close fails. One session at
a time per process; sessions one after another are independent (400 in a row give one
digest, `test_harness_hardening.py`).

## Fuzz, minimize, corpus

```text
python -m tests.lab.agentlab fuzz --seeds 0:200 --out fuzz.json
python -m tests.lab.agentlab fuzz --seeds 0:200 --faults
python -m tests.lab.agentlab fuzz --seeds 0:200 --add-to-corpus
python -m tests.lab.agentlab fuzz --seeds 0:200 --strict
python -m tests.lab.agentlab fuzz --seeds 0:200 --update-baseline
python -m tests.lab.agentlab minimize recording.json --out minimal.json
python -m tests.lab.agentlab corpus list
python -m tests.lab.agentlab corpus replay
```

* `fuzz` builds a valid recording per seed (devices, production bindings, gestures,
  optionally lab delivery faults) and runs it against `FUZZ_INVARIANTS`:
  notch conservation (total and per channel), stale engine state (preview credit,
  counts, press starts), completion
  conservation, hold pairing, no refused service call, no leak, all idle, and the
  effect oracles (see the last section).
* `minimize` shrinks a failing recording (ddmin over macro units, setup, rotations,
  time compression); the result still violates the same expectations and replays to
  the same digest.
* The corpus (`corpus/`) keeps one minimized repro per signature, with the sweep
  classification and `lab_model_needs` (which lab delivery assumptions the finding
  depends on). A repro that only needs "events are lost while the link is down" is
  true by the lab's construction and is not stored. `corpus replay` reports
  `same | changed | gone`; a test pins that every stored repro still replays.
* The baseline (`baselines/`, one file per campaign: every option and the exact seed
  range) lists every violating seed with its violated set and a digest of the
  violation details. `fuzz` reports each seed that is `new`, `changed` (same or other
  set, other details) or `gone`, with the current details of up to ten of them; a
  finding is `known` only when all its seeds are unchanged, and a campaign without a
  baseline knows nothing. Accept an intended change with `--update-baseline` and
  review the file's diff in the commit. The corpus does not mark findings known: a
  different defect can violate the same set (`test_a_new_defect_behind_a_known_violated_set_is_reported`).
* Compare any recording with the ORIGINAL firmware emulation: see `ARM.md`.

A finding without `lab_model_needs` depends only on the firmware models (emulated
original code) and the production code. Nothing here is a statement about physical
devices. Known limits: the count invariants are black-box counts, not proofs of
mechanism; the effect on a target is judged by the effect oracles (last section).

## Every scroll mode, recording v2, generator v2

Targets (`tests/lab/targets.py`; kinds for `add_target`): `light` (`color_modes`
brightness | color_temp | hs | rgb, `min_kelvin`/`max_kelvin`, `kelvin_in_mireds`,
`transition_supported`), `group_light` (`members`), `cover` (`travel_seconds`,
`set_position`), `fan` (`speed_count`), `media_player` (`volume_step`,
`volume_steps`), `climate` (`hvac_mode`, `rounds_to_step`), `number` for
`number.*` and `input_number.*` (`rounds_to_step`). Every kind takes
`echo_delay` (`None`: never reports). Service data is treated as Home Assistant
core 2026.9 does: clamped (light brightness, transition), refused (out-of-range
position, percentage, volume, temperature, number value, hs colour; unknown keys),
converted (kelvin to hs on a colour light, hs to rgb bytes, hs to kelvin on a white
light) or dropped (a colour the light has no mode for). What a device adds (kelvin
range, mireds, fan speeds, volume steps, a step grid) is an option.
`homeassistant.turn_on/off/toggle` on a cover or number does what core does: `toggle` reaches
`cover.toggle`, the rest is a no-op (history row `unsupported`). Simplifications
are marked `SIMPLIFICATION` in the docstrings (a fade is one report; cover travel
is one half-way report; a light turned on without brightness goes to 255).

```python
lab.add_target("cover", "cover.blind", position=50, travel_seconds=4.0, echo_delay=0.2)
lab.external_change("cover.blind", {"position": 10}, at=3000, stale_echoes="deliver")
lab.attribute("wheel", "1/59/1", 0, at=6000)   # Switch.CurrentPosition report
```

**Recording `bilresa-lab-run/2`** adds the `cover` and `fan` kinds, the target
options above, `{"op": "external_change", "target", "state": {...},
"stale_echoes": "drop"|"deliver"}` and `{"op": "attribute", "device", "path":
"ep/cluster/attr", "value"}`, `{"op": "availability", "target", "available"}` and
the `malformed` fault. A recording is written as v1 whenever it uses none
of that, so every v1 recording, digest and corpus entry is unchanged; both are read,
and a v1 recording with v2 content is refused. World ops act at their tick's time.

**Generator v2** (`Options(version=2)`, CLI `fuzz --v2`): one or two wheels, zero
to two E2489, every channel on any of the 8 modes with a target of the right domain,
bindings stored exactly as `binding_config.validate_binding_data` normalizes them
(step, curve, acceleration, min/max, transition, click, response; a press the target
has no verb for becomes `none`), multi-light bindings, per-target echo delays and
outside changes with dropped or delivered stale echoes. Its seeds come from their own
namespace (`bilresa-fuzz/2:<seed>`); v1 seeds give the same recordings as before
(pinned by a hash in `test_agentlab_v2.py`).

**v2 extras (`Options.extras`, on by default)** come from a stream of
their own, so the gestures, targets and outside changes of a seed stay what they
were without them: `Switch.CurrentPosition` reports (`ep/59/1`; pressed, then
released, around some E2489 presses, and released before a gesture), a
NumberOfPositions priming report (`1/59/0` = 2) and a battery report (`0/47/12`);
a target that drops out (`{"op": "availability", "target", "available"}`) and
mostly comes back; hold ramps on pair and wheel bindings that target a light; with
faults, a `malformed` count. While a target is unavailable the lab's core skips a
call to it (history `skipped_unavailable`), as core's entity service call does; the
effect oracles treat a drop-out as an outside change. `--effects` removes the
availability ops. The integration follows attribute `59/0`, not `59/1`
(`known_issues.SUSPECTED_CURRENT_POSITION`), so faithful position reports reach
only its "irrelevant attribute" path; the generator does not fake `59/0` positions.

Every report has `diagnostics` (outside the digest): the coordinator's counters
(`event_counts`, `ignored_counts`, `actions_dispatched`, `actions_suppressed`,
`connection_count`) and the binding activity feed. `tools/lab_mutate.py` compares
them; nothing else judges them.

## Effect oracles and metamorphic relations

`oracles.py` judges where the targets end up, from the lab side only (recording,
timeline, lab targets), without repeating the binding's arithmetic:
`effect_in_range`, `effect_monotone`, `effect_net_movement` (a linear reference,
only for linear, unaccelerated, unclamped, isolated runs), `effect_attribution`,
`press_supported`, `toggle_parity`, `ramp_stops_on_release`, `call_rate_bounded`,
`multi_target_aligned`. Each one reports `not_applicable` with a reason when its
preconditions fail (acceleration, perceptual curve, clamp, rounding grid, echo
delay or fade, outside change, presses); reports count it (`judged`,
`not_applicable`, outside the digest) and so does `fuzz` (`judged` per
expectation). `FUZZ_INVARIANTS` (extended + effect) is what fuzz, minimize and the
corpus judge by. Rules and the applicability table:
`.claude/skills/bilresa-agent-lab/references/oracles.md`.

`metamorphic.py` transforms a recording and compares end states: `rename`,
`shift`, `split`, `mirror`, `tick` (`variants(recording)`, `check(recording)`).

```text
python -m tests.lab.agentlab fuzz --v2 --effects --seeds 0:300
python -m tests.lab.agentlab fuzz --v2 --seeds 0:300 --metamorphic
```

`--effects` (v2) runs the same seeds without what the effect oracles cannot judge
(acceleration, perceptual curves, fades, echo delays, outside changes) and with a
light's hold toggle turned into a ramp. `--metamorphic` runs every relation per seed
(about 9 runs a seed). Every oracle and relation has a test that kills a
monkeypatched integration function (`tests/lab/test_agentlab_oracles.py`).

For a question about where targets end up, `fuzz --v2 --effects` is the default:
read `judged` per oracle first; an oracle that was never applicable proved nothing.

## Comparing two versions: `tools/lab_diff.py`

```text
python tools/lab_diff.py --a main --b . --corpus --seeds 0:200 --out diff.json
python tools/lab_diff.py --a HEAD --b . --lab invoker --corpus --seeds 0:100
python tools/lab_diff.py --a HEAD --b ../scratch-copy --corpus --seeds 0:200 --minimize
python tools/lab_diff.py --a HEAD --b . --recordings repros
```

* `--a` / `--b`: a checkout directory or any git ref (exported with `git archive` to
  a temporary directory, removed afterwards); each side runs in its own process.
* `--lab auto` (default) uses each side's own lab, `--lab invoker` this checkout's lab
  for both (rules out the lab when `labs_differ` is true).
* `--recordings DIR` reads `bilresa-lab-run/1` and `/2` recordings, reports and corpus
  entries.
* Output: identical/differing counts; per differing recording the first layer
  (`error`, `decoded`, `service_intent`, `target_state`, `final_states`, `verdict`,
  `expectations`) and tick, notch totals per channel and intents A/B; every side
  error with its kind and text (console: the first 10; report:
  `side_error_details`). `--minimize` shrinks the smallest differing recording while
  A and B still differ first in the same layer. Floats are compared to 3 decimals.
* Exit codes: 0 no difference, 1 differences or side errors, 2 invalid input, 3 a
  side cannot run
  the lab at all (`lab_unavailable` with the import error, for example the stable
  line without the constants the lab imports), 4 internal error.

## Rotation benchmark

`temporal_light` is a v2 target that adds a modeled physical brightness curve to
existing light service validation. See [the benchmark](../../../docs/ROTATION_BENCHMARK.md)
for commands, explicit model assumptions and the deterministic/isolated/physical
capability matrix.
