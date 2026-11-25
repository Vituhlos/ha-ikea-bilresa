# BILRESA Agent Lab

An offline lab in which an agent drives virtual IKEA BILRESA E2490 / E2489 devices
through the **real** integration code (coordinator, parser, `GestureEngine`,
`LightBinding`) and gets machine-readable results. It needs no Home Assistant, no
Matter Server and no device. It lives under `tests/lab/` and is not shipped.

**Every result is a simulation.** The devices are firmware models
(`tests/lab/firmware/`, from the F4/F5 ARM emulation) and the delivery to the
integration is a model too. `hardware_claim` is `"none"` in every report. A finding
that is *robust* here held under the assumptions tried, nothing more.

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
  (`bilresa-lab-run/1`): setup, assumptions and every operation with an absolute
  tick. Macros (`rotate`, `press`, `click`) are expanded to primitive operations.
* `run(recording)` replays it to the same digest. A report embeds its recording.
* `sweep(recording)` repeats a run under tick lengths 1/1024, 1/1000, 1/950 s and
  both tie orders and classifies every expectation: `held_everywhere`,
  `violated_robust` or `model_dependent`.
* `experiments.EXPERIMENTS` is the experiment pack: each one states its prediction
  before it runs, and the report compares it with the outcome.

```text
python -m tests.lab.agentlab describe
python -m tests.lab.agentlab run recording.json [--out report.json] [--tick 1/1000] [--tie timer-first]
python -m tests.lab.agentlab sweep recording.json
python -m tests.lab.agentlab experiment list
python -m tests.lab.agentlab experiment run <id|all>
```

Exit codes: 0 expectations held (or every prediction came true), 1 violated, 2 invalid
input (including a refusal by a firmware model), 3 a safety guard fired, 4 internal
error, 5 tick budget exhausted, 6 the run did not settle (no verdict is drawn from it).

`rotate(direction=1, ...)` is "down" (dims a light), 0 is "up". A recording carries
`end_tick`, so a replay stops exactly where the recorded run stopped.

## Assumptions (named in the recording and in every report)

| Assumption | Default | Status |
|---|---|---|
| seconds per tick | 1/1024 | assumed; two hardware observations fit it, neither proves it |
| tie order of events on one tick | input-first | the choice of the emulation host |
| latency | 0 ticks | assumed |
| faults: `drop`, `duplicate`, `delay`, `outage` | none | injected by the lab; no device has been seen to do them |
| every node is linked to a device registry entry | yes | lab assumption |
| `tick_basis` | assumed | the only value accepted; nothing is calibrated |

## What the lab does not reach

See `capabilities.py` (also printed by `describe`): user action sequences and scripts,
area/device/label targets and services no lab target models (cover, fan) are blocked
on purpose; event entities, device triggers, the Matter source layers, attribute
reports, the panel API and the config flow are never reached. A quiet run says
nothing about those paths.

## Safety

The session always installs its own network guard and patch-drift check, in or out of
pytest (`pytest.MonkeyPatch.context()` is only a patcher). Events sent while the
link is down (`disconnected`/`shutdown` until `connected`) are lost, not queued. The harness gives the integration
a `hass` with four attributes, and anything else it touches is refused and recorded;
a run that triggered a refusal must acknowledge it or its close fails. One session at
a time per process; sessions one after another are independent (400 in a row give one
digest, `test_harness_hardening.py`).

## Fuzz, minimize, corpus (AL-02a)

```text
python -m tests.lab.agentlab fuzz --seeds 0:200 [--faults] [--add-to-corpus]
python -m tests.lab.agentlab minimize recording.json --out minimal.json
python -m tests.lab.agentlab corpus list | replay
```

* `fuzz` builds a valid recording per seed (devices, production bindings, gestures,
  optionally lab delivery faults) and runs it against `EXTENDED_INVARIANTS`:
  notch conservation (total and per channel), stale engine state, completion
  conservation, hold pairing, no refused service call, no leak, all idle.
* `minimize` shrinks a failing recording (ddmin over macro units, setup, rotations,
  time compression); the result still violates the same expectations and replays to
  the same digest.
* The corpus (`corpus/`) keeps one minimized repro per signature, with the sweep
  classification and `lab_model_needs` (which lab delivery assumptions the finding
  depends on). A repro that only needs "events are lost while the link is down" is
  true by the lab's construction and is not stored. `corpus replay` reports
  `same | changed | gone`; a test pins that every stored repro still replays.
* Compare any recording with the ORIGINAL firmware emulation: see `ARM.md`.

A finding without `lab_model_needs` depends only on the firmware models (emulated
original code) and the production code. Nothing here is a statement about physical
devices. Known limits: the generator covers two devices and light targets only; the
invariants are black-box counts, not proofs of mechanism.
