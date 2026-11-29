# Writing invariants, checks and effect oracles

An oracle decides whether a run is wrong. A weak oracle hides defects; a wrong
one invents them. The count invariants (notches, completions, hold pairs) say
nothing about where a target ends up; the **effect oracles** below
(`tests/lab/agentlab/oracles.py`) and the **metamorphic relations**
(`tests/lab/agentlab/metamorphic.py`) do.

## Effect oracles and when they apply

Each returns `{"held", "applicable", "detail"}`. When its preconditions are not
met it returns `applicable: False` with a `reason` (and `skipped` counts per
reason): held for the verdict, but counted as `not_applicable` in the report
(`judged`, `not_applicable`) and in the fuzz summary (`judged`). Read those
counts before calling a campaign quiet.

| Oracle | Kind | Judged when | Tolerance |
|---|---|---|---|
| `effect_in_range` | bound | every value call | none: target range, brightness limits loosened to whole units, `turn_off` only with min 0 % |
| `effect_monotone` | sign, per call | one single-target wheel binding moves the entity; no outside change before; no echo delay, fade, travelling cover or group; not hue; start strictly inside the brightness limits; rotations since the previous call all one way | none (device value before vs after) |
| `effect_net_movement` | linear reference | one binding alone on its target; no acceleration; linear curve; no press on the target or the channel (trailing-rotation suppression); no outside change; no lag; lit start; the reference path stays a tolerance away from every limit | batches x (half the request grid + the device grid) |
| `effect_attribution` | frame | every call | none: a value call needs a decoded rotation (or ramp hold) on a binding of that mode and entity; a press call needs firmware input on a binding's press endpoint |
| `press_supported` | target fact | a press call was made | none: a history `unsupported` row is a violation |
| `toggle_parity` | input-side fold | a target only presses switch (no outside change, no rotation that can switch it), every presser `multi_press`, switch verbs only, not a multi-light press | none: final on/off and one call per completed press |
| `ramp_stops_on_release` | timing | a binding ramps on hold and a release was decoded | one coalesced send within 0.25 s |
| `call_rate_bounded` | rate | an entity got two value calls | 1 + floor(1 / 0.18 s) per moving binding in any second, summed over the entity's movers (calls carry no binding, so one binding over its own limit can hide behind another's quiet) |
| `multi_target_aligned` | relation | a multi-light binding made a value call; no outside change; no light pressed or moved alone; every light has the mode | each light's own storage grid |

Every oracle is killed by a monkeypatched integration function in
`tests/lab/test_agentlab_oracles.py` (sign flip, doubled step, limits off by 40,
swapped channel signal, wrong press service, double press dispatch, release
ignored, call burst, one light commanded) and shown `not_applicable` where it must
be (echo, acceleration, perceptual, clamp, fast response, no on/off state).

## Metamorphic relations

`metamorphic.variants(recording)` returns the transformed recordings,
`metamorphic.check(recording)` runs them; `fuzz --metamorphic` runs them per seed.
`GAP` is 5000 ticks (past the 3 s resync and every timeout).

- `rename`: entity ids, node ids, device names renamed: same end state, same
  number of calls (exact).
- `shift`: every op 3000 ticks later: same (exact).
- `split`: one rotation cut at an impulse boundary, second half `GAP` later, against
  a control with the same later ops shifted: same within 2 x grain. Not applicable
  with acceleration, a perceptual curve, a silent target (`echo_delay None`), another
  op inside the rotation, or firmware notches that differ (cap, batching).
  Clamping is allowed: both halves turn one way.
- `mirror`: the last rotation followed `GAP` later by its reverse ends where the run
  before it ended, within 2 x grain. Not applicable as `split`, and when a value call
  hits a limit or the firmware notches do not cancel.
- `tick`: the run spread to 4500 ticks between units ends the same at 1/1024 and
  1/950 s per tick (exact). Not applicable with faults or transport ops.

A relation that cannot run (budget, refusal) is `not_run`, not a pass.

## Rules

1. **Do not copy production arithmetic.** An oracle that recomputes brightness
   with the binding's own formula agrees with every bug in it. Derive the
   expectation from the input side (firmware completes per channel, binding
   config) and compare with bounds, signs and relations instead of equal values.
2. **Know what does not hold universally.** Before writing "X always":
   - acceleration: a fast spin is batched (one batch per direction, a 500-tick
     publish timer, a cap of 18 impulses); impulses past the cap are lost in the
     firmware, so "every impulse becomes a notch" is false by design;
   - non-linear step curves (`perceptual`): equal notch counts give unequal
     brightness changes depending on where they start;
   - clamping at 0/1/255, min/max of number and climate targets, volume 0..1:
     "n down then n up returns to the start" fails at a bound;
   - rounding to integer brightness or to a target's step: allow one unit per
     call, accumulated over the calls;
   - transitions and delayed state echoes: the target's reported state lags the
     request; compare requested states or wait for the echo;
   - turning a light off and on, toggles, and an `on=False` start change the
     starting point of a brightness walk.
3. **Prefer metamorphic relations** over absolute expectations:
   - splitting one rotation into two batches far apart gives the same final state
     (away from bounds, linear curve);
   - renaming entity ids or node ids changes nothing but the names;
   - shifting every op by a constant gives the same trace shifted;
   - widely spaced gestures give the same trace under every tick length;
   - more notches in one direction never move a target the other way;
   - swapping the order of two independent devices' gestures far apart changes
     nothing.
4. **Use tolerances that are stated and justified**: one brightness unit per
   service call for rounding, the curve's maximum slope for `perceptual`, none for
   counts. Put the tolerance in the check's `detail`.
5. **Attribute per gesture and per channel**, not only per device: a stale credit
   on one channel can cancel a lost notch on another and keep the totals equal
   (`notch_conservation` passed on such a run; `notch_conservation_by_channel`
   exists for that reason).
6. **Make the check falsifiable and test it.** Show that it fails on a seeded
   mutant (for example with `tools/lab_diff.py` against a checkout with a one-line
   change, never committed) and holds on the corpus. An oracle that never fails
   proves nothing.
7. **Return detail, not only a boolean**: `{"held": bool, "detail": {...}}` with
   the numbers that decided it, so a sweep can show whether the detail varies.
8. **Mark white-box checks** (`white_box=True`) when they read internal state of
   the engine or the bindings; they break on refactors and say less about
   behaviour.

## Where checks go

- Reusable invariant: `tests/lab/agentlab/invariants.py` (then decide whether it
  joins `EXTENDED_INVARIANTS`; the corpus and the fuzz tests will re-run).
- Effect oracle: `tests/lab/agentlab/oracles.py` (`ORACLES`, joins
  `EFFECT_INVARIANTS` and so `FUZZ_INVARIANTS`, which fuzz, minimize and the
  corpus judge by). Read only the lab side (`world_of`: recording, timeline,
  lab targets); return `_na(reason)` rather than guess; add a passing, a
  not-applicable and a mutant test.
- Metamorphic relation: `tests/lab/agentlab/metamorphic.py` (`variants`, `judge`).
- One-off question: an experiment check in `tests/lab/agentlab/experiments.py`
  or a `checks={...}` argument to `session.report()` / `run()`.
- Do not define a second decoder, engine or binding in the lab:
  `tests/lab/test_audit.py` forbids it.
