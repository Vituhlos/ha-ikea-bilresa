# Writing invariants, checks and effect oracles

An oracle decides whether a run is wrong. A weak oracle hides defects; a wrong
one invents them. Most lab invariants today are black-box counts (notches,
completions, hold pairs); they do not check where a target ends up.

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
- One-off question: an experiment check in `tests/lab/agentlab/experiments.py`
  or a `checks={...}` argument to `session.report()` / `run()`.
- Do not define a second decoder, engine or binding in the lab:
  `tests/lab/test_audit.py` forbids it.
