# API notes (what a first-time user had to dig out)

* Lines: E2489 `ep1`, `ep2`; E2490 `center`, `group`. `press(line, at, hold)` and
  every `at`/`hold`/`gap` are **ticks**. One button scan ("pass") is 20 ticks.
* `wheel.rotate(direction, impulses, at, step)`: direction 1 is "down". A fast spin
  arrives as one cumulative `MultiPressOngoing(n)` (batch cap 18).
* The public action dictionary (type, channel, endpoint, notches, presses,
  `observed_duration_ms`) is in the report timeline rows with layer `decoded`.
  Firmware requests are layer `firmware_request`, service calls `service_intent`,
  entity states `target_state`.
* A numeric claim across tick lengths: `sweep` judges invariants and checks only. Either
  pass your own `checks={name: callable(session) -> {"held": bool, "detail": ...}}`
  to `run`/`sweep`, or loop `run(recording, assumptions=Assumptions(
  seconds_per_tick="1/950"))` yourself.
* Fault rules (lab delivery model only): `{"kind": "drop"|"duplicate"|"delay"|
  "outage"|..., "event": "initial_press" (snake_case), "endpoint": n, "nth": n,
  "ticks": n}`; an `outage` is global and takes only `from`/`to` (a selector is
  refused); see `tests/lab/agentlab/recording.py` for the accepted keys.
* `tools/lab_diff.py --recordings <dir>` diffs your own repro files between two
  versions, often the quickest way to judge a change.
* Fuzz generators cap rotations well below the batch cap: silence from fuzz does not
  cover limit values. Write a targeted recording for every boundary a change touches.
* `python -m pytest tests/lab` takes several minutes and catches regressions that the
  unit tests outside `tests/lab` miss; `-m "not slow"` halves it (run all before a PR).
* Firmware timing facts (hold at 35 passes, stages at 100 and 150, click window) are
  in `tests/lab/firmware/README.md`; stages 6 to 10 publish nothing on Matter.
