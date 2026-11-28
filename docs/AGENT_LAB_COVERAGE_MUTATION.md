# Agent Lab: coverage and mutation testing

Two developer tools measure how much of the production integration the Agent Lab
(`tests/lab/agentlab/`) exercises and how much of what it exercises its oracles
actually check. Both are simulations: `hardware_claim` is `none`, and neither says
anything about a physical device. Neither tool changes `custom_components/`.

## `tools/lab_coverage.py`: what a campaign runs

```text
python tools/lab_coverage.py --v1 0:200 --v2 0:300 --corpus --experiments \
    --probe-faults 0:50 --out coverage.json [--baseline old.json]
```

The campaign runs in one process under coverage.py with branch coverage of
`custom_components/ikea_bilresa`: fuzz v1 and v2 seed ranges against
`EXTENDED_INVARIANTS`, the corpus replay and the swept experiment pack. The text
output has a per-file table (statements, missing lines, branches, missing and
partial branches), the functions with gaps and their uncovered line ranges, and
the largest uncovered regions ranked by size times weight (the modules the lab's
oracles observe directly weigh twice).

Each region gets a hint. Only one is measured: `faults (observed)` means the
separate `--probe-faults` run (fuzz v1 and v2 **with** lab delivery faults)
executes the region and the campaign does not. The rest are heuristics read from
the region's source text: `function never called`, `error path`,
`faults (keyword)`, `kind/mode (keyword)`, `timing (keyword)` and
`branch never taken`. Regions that `tests/lab/agentlab/capabilities.py` puts
outside the lab on purpose (the Matter source layers, scripts, area/label targets,
the source start-up) are labelled `outside the lab by design` and not ranked; the
`in lab scope` total leaves those modules out.

`--baseline` takes an earlier `--out` and lists, per file, the lines and branches
the new campaign gained or lost.

## `tools/lab_mutate.py`: what the lab notices

```text
python tools/lab_mutate.py --sample 120 --seed 0 --jobs 6 --also-unit-tests \
    --out mutants.json
python tools/lab_mutate.py --list --modules engine.py   # the mutants only
```

Mutants are enumerated with `ast` from function bodies of the selected modules
(default `engine.py`, `binding.py`, `coordinator.py`): comparison flips, `+`/`-`
and `*`/`/` swaps, constants off by one (ints) or doubled/halved (floats),
negated conditions, a removed `not`, `and`/`or` swaps, changed return values and
removed call statements or augmented assignments. Docstrings, annotations,
decorators, f-strings, `raise`, `assert` and logging calls are never mutated. A
mutant replaces one source span and keeps every line number. `--sample N --seed S`
spreads N mutants evenly over the modules, deterministically; `--lines
module.py:a-b` restricts a module.

Each job slot is a temporary copy of the package (with `--also-unit-tests` also of
`tests/` and `pyproject.toml`). One mutant at a time is written into a slot and
the original restored afterwards; the checkout is never written. A worker process
imports the slot's integration and this checkout's lab the way
`tools/lab_diff.py` does and runs a fixed list of checks: the corpus, fuzz v1 and
v2 seeds (default `0:8` each) and one run of every experiment's recording with its
own checks. The unmutated baseline is run once, under coverage.

| status | meaning |
|---|---|
| `killed` | a check's canonical trace differs from the baseline (decoded actions, service intents, target states, verdict, any expectation), or the mutant crashed |
| `timeout` | the worker exceeded the time box; counted as killed |
| `not_reached` | no check executes the mutated line, so nothing is run: a generator or target gap |
| `survived` | the line runs and every trace is identical: an oracle gap, or an equivalent mutant |
| `equivalent-suspect` | the mutant compiles to the same bytecode; not scored |
| `invalid` | the mutant does not compile; not scored |

`lab score` is killed plus timeout over the scored mutants, `reached` is the same
over the mutants whose line ran. With `--also-unit-tests` every mutant also meets
`tests/test_<module>.py` (`pytest -x`), and the report counts `unit only`,
`lab only` and `neither`: the honest measure of the lab as an oracle.

## Baseline (AL-03, lab/al03-cov)

Measured on 2026-11-26 on the AL-03 lab (corpus of 3, experiment pack of 8).
Statements plus branches covered; "in lab scope" leaves out the modules the lab
never reaches by design.

| campaign | reached | in lab scope | engine | binding | coordinator |
|---|---|---|---|---|---|
| fuzz v1 `0:200` | 60.2 % | 63.6 % | 85.2 % | 57.4 % | 55.3 % |
| fuzz v2 `0:300` | 70.6 % | 74.9 % | 85.2 % | 77.2 % | 55.3 % |
| v1 + v2 + corpus + experiments | 72.0 % | 76.4 % | 85.2 % | 78.3 % | 61.8 % |

Never reached at all: `__init__.py`, `device_link.py`, `legacy_triggers.py`,
`matter_ws.py`, the panel modules, `presentation.py`; v1 alone also never calls
`binding_config.py`.

The largest uncovered regions in lab scope, with what would reach them (for the
generator and the experiments; nothing here is implemented yet):

1. `coordinator._handle_attribute_updated` (27 lines) and
   `GestureEngine.observe_position`: never called, although recording v2 has an
   `attribute` op. Generator v2 should emit `attribute` ops (Switch
   CurrentPosition, also malformed values) between gestures.
2. `LightBinding._handle_target_state_change` (about 30 lines in four runs):
   echoes and outside changes of multi-target members, a member rejoining after
   `unavailable`. Needs a target-unavailable op and outside changes on members.
3. The hold ramp (`_start_ramp`, `_stop_ramp`, `_ramp_tick`,
   `_pause_ramp_at_limit`, about 31 lines): no generated binding ramps on a hold.
   Knob: hold actions with a ramp, long holds on both devices.
4. `_run_sequence` and `binding_config._sequence` (18 lines): action sequences
   are never generated; an experiment should show the blocked script double
   refusing them (a safety event, by design).
5. `coordinator.async_setup_settings` and `WheelSettings.from_data` errors
   (15 lines): per-device wheel settings are never set. Knob: device settings in
   the session setup, including invalid values.
6. `LightBinding._rotate_by` skips (16 lines): mode/target mismatch and target
   unavailable. Needs the unavailable op and a binding whose target changed domain.
7. `coordinator._remove_node` (7 lines): no transport op removes a node.
8. `gesture_verbs.default_verb`, the inverting branch of
   `gesture_actions.gesture_call` and `const.button_event_types`: bindings stored
   without an explicit press action, and targets with inverting verbs.
9. `LightBinding._single_press` scene cycling (6 lines): a target gap; the lab
   models no scene target and the service spy refuses scenes.
10. `_available_state` and the exception path of `_async_dispatch_service`
    (14 lines): unavailable targets and a service call that raises; a lab fault
    kind `service_error` would reach them.

The fault probe (`--probe-faults 0:50`) is what reaches
`_handle_connection_change` and `coordinator._set_connected` when the campaign
has no corpus or experiments.

Mutation baseline: `--sample 120 --seed 0 --jobs 6 --also-unit-tests`, checks =
corpus (3) + fuzz v1 `0:8` + fuzz v2 `0:8` + 8 experiments (27 checks, 19 s
for the baseline), time box 88 s; 1768 s wall clock (with a coverage campaign
running beside it for the first 12 minutes).

| module | killed | survived | not reached | lab score (reached) | unit score | unit only | lab only | neither |
|---|---|---|---|---|---|---|---|---|
| engine.py | 23 | 12 | 5 | 0.575 (0.657) | 0.800 | 10 | 1 | 7 |
| binding.py | 13 | 18 | 9 | 0.325 (0.419) | 0.650 | 13 | 0 | 14 |
| coordinator.py | 9 | 10 | 21 | 0.225 (0.474) | 0.475 | 13 | 3 | 18 |
| all | 45 | 40 | 35 | 0.375 (0.529) | 0.642 | 36 | 4 | 39 |

No timeouts, no invalid and no bytecode-equivalent mutant. Kills: 19 by a newly
violated invariant, 19 by a trace difference, 7 by a crash; the corpus and fuzz
v1 kill most (19 and 21), fuzz v2 4 and the experiments 1. What the survivors
say the lab lacks:

- **Oracle: diagnostics are not in the trace.** Counters
  (`_ignored_counts`, `_connection_count`, `_actions_dispatched`), activity
  reports (`_report_activity`), the rotation trace and `_scroll_epoch` can be
  broken without any trace change. An activity/diagnostics layer in the
  canonical trace, or invariants over the counters, would kill them.
- **Oracle: stale state is only partly inspected.** Removing
  `_press_started.pop` (engine) or the engine reset on a `nodes` event
  (coordinator) survives: `no_stale_engine_state` does not look at press starts,
  and the check set has no fault seeds.
- **Generator: boundary counts.** All three mutants of `count >= 0` in
  `GestureEngine._rotate` survive (unit tests too): the generator never sends a
  count of 0 or a negative count.
- **Effect oracles and seeds per mode.** The fan clamp (100 -> 101), the number
  default maximum, the colour-mode own-echo test and `data or None` in
  multi-target presses survive with 8 v2 seeds; an effect oracle on final
  values and more v2 seeds per mode would decide them.
- **Modelled timing.** `_observed_duration_ms` boundaries (elapsed below 0, the
  one-hour cap) cannot be reached by a clock that never goes back; probably
  equivalent under the model.
- **Not reached** (35): coordinator paths the lab never drives (settings,
  re-setup of bindings, attribute updates) dominate; unit tests kill 15 of them.

The four lab-only kills (`count <= multi_press_max`, the binding attach, the
empty `nodes` event, the connection signal) are paths the unit tests leave open.

## Agent Lab v1 frozen (AL-03 WP-F, 2026-11-28)

Changes behind the numbers: generator v2 extras (`Switch` attribute reports, a
target dropping out and coming back, hold ramps on lights, with faults a
`malformed` count; drawn from their own stream, gestures unchanged),
`no_stale_engine_state` also judges press starts, every report carries
`diagnostics` (counters and activity feed, outside the digest), and the mutation
check set judges by `FUZZ_INVARIANTS` with fault seeds (`--v1f 0:6 --v2f 0:6`),
effect seeds (`--v2e 0:8`) and relation checks (`--meta 0:4`), diagnostics in the
trace: 54 checks, baseline 43 s, time box 159 s.

Coverage (v1 `0:200` + v2 `0:300` + corpus + experiments): reached 72.0 % ->
**75.8 %**, in lab scope 76.4 % -> **80.5 %**; engine 85.2 % -> 85.2 %, binding
78.3 % -> 84.6 %, coordinator 61.8 % -> 68.1 %.

Same sample (`--sample 120 --seed 0 --jobs 6 --also-unit-tests`), 1436 s:

| module | killed | survived | not reached | lab score before -> after (reached) | unit score | unit only | lab only | neither |
|---|---|---|---|---|---|---|---|---|
| engine.py | 24 | 11 | 5 | 0.575 -> **0.600** (0.686) | 0.800 | 10 | 2 | 6 |
| binding.py | 16 | 15 | 9 | 0.325 -> **0.400** (0.516) | 0.650 | 11 | 1 | 13 |
| coordinator.py | 19 | 8 | 13 | 0.225 -> **0.475** (0.704) | 0.475 | 8 | 8 | 13 |
| all | 59 | 34 | 27 | 0.375 -> **0.492** (0.634) | 0.642 | 29 | 11 | 32 |

Kills: 31 by a trace difference, 20 crashes, 8 by an invariant; by check: corpus
34, import 12, v1 8, v2 2, v2e 1, v2f 1, experiments 1.

The 34 survivors, by reason:

- **Equivalent** (in the code or under the lab model): `engine._rotate`
  `count >= 0` -> `> 0` and `>= 1` (a count of 0 is handled just after);
  `async_setup_bindings` `if self._binding_unsubs` (debug log only);
  `_call` `self._trace.record` (the rotation trace is off in the lab).
- **Unreachable by design**: `_observed_duration_ms` `elapsed <= 0`, `< -1` and
  the one-hour cap (the lab clock never goes back, runs are minutes);
  `_handle_attribute_updated` `(0, 1)` -> `(0, 0)` (a position at attribute 0
  exists only under `known_issues.SUSPECTED_CURRENT_POSITION`; real reports are
  `59/1`); `_scene_index` (no scene target, by design); `_recent_events` maxlen
  and `_fallback_count` (not in the kept counters; the fallback is a source layer).
- **Still missing** (no oracle or seed decides them; the lab is frozen with these
  open): `count >= -1` (a `malformed` -1 is generated but not in the six fault
  check seeds); the multi-press maximum on a button (`engine._button`, two: no
  press count above the maximum is generated); `reset()` clearing the preview and
  the engine reset on a `nodes` event (no outage cuts a gesture in the check
  seeds); observed duration arithmetic (`< 1`, `* 1001`: the duration is in no
  trace); the device name lookup (`_device_name_for`, three: names are in no
  trace); binding: own-echo test in colour mode, `_scroll_epoch`, hue rounding of
  the activity result, the fan clamp 100 -> 101, the number default maximum,
  `data or None` in multi-target presses, `_handle_target_state_change`
  `and`/`or`, the ramp stop in `_run_early_single`, `_call_value_if_changed`,
  the off-light start in `_rotate_brightness`, `_members_aligned` (two),
  `_command_seq`. 18 of the 34 die under the unit tests.

New finding class (fault-free, v1 seeds 18, 112, v2 seeds 161, 199; corpus
`no_stale_engine_state-00cb3855`; also `no_stale_engine_state+press_supported-2b40ae99`, formerly `press_supported-65819870`): an E2490 centre press whose InitialPress the
firmware model sends on one channel's button endpoint and whose release on
another (the group contact moved in between; the model looks the endpoint up per
request, as in C-open) leaves a press start the engine keys by endpoint and never
clears. Low impact (the next InitialPress there overwrites it); same root as
C-open; depends on the firmware model, not on a lab fault.

Still not judged by the frozen lab: per-wheel settings, node removal, binding
re-setup, action sequences and scenes (blocked), the Matter source layers and
`observe_position` (known issue above), diagnostics counters outside
`tools/lab_mutate.py`, observed durations and names, the fast-press flag.
