# ARM comparison of a lab recording

`arm_bridge.py` turns any Agent Lab recording (`bilresa-lab-run/1`) into the
scenarios of the original-firmware emulation harness and compares the lab's
firmware model (`tests/lab/firmware`, models v2) with that harness's logs. The
module is pure: it runs no emulation and touches no file. The harness, the
firmware images and the sandbox live outside the repository, in the held-out lab
(the folder named by `BILRESA_ARM_LAB`), with a host-side orchestrator there.

## API

```python
from tests.lab.agentlab import arm_bridge

arm_bridge.to_harness(recording)
# {"wheel": {"model": "E2490", "scenario": {"flags", "buttons", "operations"}},
#  "pair":  {"model": "E2489", "scenario": {"id", "edges", "end", "expected", "gate"}},
#  "idle":  {"model": "E2489", "status": "unsupported", "reason": "..."}}
arm_bridge.model_prediction(recording, "wheel")   # the lab model's observables
arm_bridge.compare(prediction, harness_log)       # {"status", "detail"}
```

`status` is `match`, `mismatch`, `harness_refused` (the harness failed the case),
`model_refused` (the model refused the input) or `unsupported`. A recording with a
non-integer tick raises `arm_bridge.Unsupported` ("UNSUPPORTED: ...").

Host side (repository Python, one sandbox run at a time):

```text
python <arm-lab>/arm_compare.py recording.json [--name NAME]
```

It writes the scenarios to `<arm-lab>/arm_runs/NAME/`, runs
`tools_ro/run_exp.py` once per model through `sb.py` with a fresh write folder
`out/arm_NAME-<model>`, and prints one JSON verdict per device. `BILRESA_REPO`
names the repository checkout it imports the bridge from.

## Conversion (the held-out set conventions)

* **E2490** plan: an encoder edge at tick t is an `ab` op, then `sample` and
  `read_queue` at t and t+1, plus ticks 1 and 2. The lab model samples every tick;
  by its rules every other sample is a no-op (a level is stable on its second
  sample, a sample makes at most one impulse and the consumer pass right after takes
  it). With a button op, a `buttons` scan carries both contact levels on the
  20-tick grid from 0 to 1600 ticks after the device's last op. No `expire` or
  `work`: the harness fires timers itself, after the inputs of their tick.
  `selector` is left out (the stock harness writes 1, as the lab does).
* **E2489** case: edges `[tick, ep, pressed]` as recorded, `end` 33 passes after
  the last edge on the 20-tick grid, gate 1.
* The prediction runs the model's normal interface (as a lab session does) up to
  the scenario's last op and then lets the running batch timers fire, as the
  harness does after its last op. The scenario's horizon, not the recording's
  `end_tick`, bounds both sides.
* Transport ops, faults and latency act on the delivery, not on the firmware, and
  are not part of a scenario.

The tests (`tests/lab/test_agentlab_arm_bridge.py`) play every scenario through the
model's low-level interface (`oracle_e2490.run_plan`, the E2489 oracle) and require
the same observables as the dense run: the conversion loses nothing the model can
see.

**UNSUPPORTED** (reported, never guessed): a non-integer tick; an E2490 under tie
order `timer-first` (the harness fires timers input-first only); a device with no
operations. Initial selectors other than 1 cannot occur (the lab has none).

## What is compared

The decision rule of the set-2 comparison: E2489 events `[tick, ep, name, count]`
and internal packets `[tick, id, type, count]`; E2490 events, indicator calls
`[tick, indicator_a|b, index, arg]`, button packets (one subscriber) and host
selectors (always empty: the lab sends no host group packet). Every field must be
equal for a match.

## Safety model

The harness runs the original firmware images in an ARM emulator inside an
AppContainer sandbox (`sb.py` / `sandbox_run.py`): no network, read-only access to
the harness, the images and the scenarios (`arm_runs`), and write access to one
fresh, empty folder per run. Nothing from the harness enters the repository; the
bridge only reads the logs the orchestrator hands it.

## What a match shows, and what it does not

A match means that the lab's firmware model and the **emulated original code**
produce the same observables for that input **under the harness conventions**
(integer ticks, input-first timers, scans on a 20-tick grid from tick 0, the
host-written selector and active flags). It is agreement with an emulation, not
with hardware: the tick length, the electrical behaviour, the RTOS and what the
firmware does with subscriptions are not in it. `hardware_claim` stays `none`.
