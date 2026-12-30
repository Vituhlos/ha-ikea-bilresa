# Evidence classes and how to word them

Every statement in a lab report, a status entry, a commit message or a reply
carries one of these classes. Never let a weaker class borrow the words of a
stronger one.

| Class | What it is | Typical source | Say | Never say |
|---|---|---|---|---|
| hardware-observed | Seen on a physical BILRESA and recorded in `PROJECT_STATUS.md` and `docs/HARDWARE_TEST.md` | owner's hardware session, captures | "observed on hardware (date, setup)" | anything beyond what was recorded |
| emulated original firmware | The original firmware image ran in the ARM emulator with host-supplied time and electrical levels | the external ARM lab, fixtures in `tests/lab/firmware/fixtures` | "the emulated original firmware does X under the harness conventions" | "the device does X" |
| static analysis | Read from disassembly or code, not run | research notes marked LIKELY | "static analysis suggests" | "confirmed" |
| lab-model assumption | A choice the lab had to make: tick length, tie order, latency 0, delivery in order, link-down loses events, every node linked to a device | `recording.Assumptions`, `capabilities.py` | "under the lab's assumption that ..." | as a fact about the transport or the device |
| hypothesis | An explanation not yet tested, or tested only by a hand trace | your reasoning | "hypothesis:", with the test that would refute it | as a result |
| extrapolation | The model applied a rule outside its evidence (`extrapolated: true` in the timeline, `unmodelled`, `summary.extrapolated_requests`) | firmware model flags | "extrapolated by the model" | as emulated or observed behaviour |

A lab run itself is "simulated against the firmware models and the production
integration". Its strength is the weakest class it depends on: a finding that
needs a delivery fault (`lab_model_needs` not empty) rests on a lab-model
assumption, not on the integration alone.

## Wording rules

- Say "in the lab", "simulated", "suspected", "reproduced in the lab, real hardware
  not tested". Never "confirmed", "proven", "the device sends", "users will see".
- Quote the classification and the grid: "violated under every tick length
  (1/1000, 1/1024, 1/950 s) and both tie orders tried". Do not say "robust" alone.
- State the assumptions used (report `assumptions`) and whether the tie order was
  exercised (`tie_order_exercised` in a sweep; usually false, then only the tick
  length varied).
- Give counts with their denominator: "19 of 203 recordings differ", "0 of 100
  seeds", plus refused/unsettled/budget counts (`not_a_finding`).
- Every report has `hardware_claim: none`; keep it that way in anything derived.
- A predicted outcome that did not happen is reported as refuted, with the
  observed numbers; the prediction text is not edited.

## What a clean run does not show

- Correct effects: most invariants count events, they do not check final target
  values (unless you added an effect oracle).
- Absence of async races: the task queue is synchronous and timers are fake.
- Behaviour under real Matter delivery: assumed one by one, in order, no batching,
  no replay after a resubscribe, no `event_number` deduplication.
- Anything on a path the run could not reach: scripts, area/device/label targets,
  services no lab target models, event entities, device triggers, the Matter source
  layers, attribute reports, the panel, the config flow (`capabilities.py`).
- Hardware fidelity: the models agree with an emulation under harness
  conventions; the tick length is unknown.
- A fixed bug when the corpus says `gone`: the generator, a model or an invariant
  may have changed instead. Check `code_changed_since_recording` and the lab
  identity (`code.lab_sha256`) before reading `gone` as "fixed".
- Coverage: a quiet fuzz campaign says nothing about modes, targets or gestures
  the generator never produces.

## Example

> Reproduced in the lab (simulation, `hardware_claim` none): with the group changed
> while a scroll batch is open, 2 firmware impulses became 3 decoded notches and
> the next gesture on the first channel lost one (`no_stale_engine_state` and
> `notch_conservation` violated under every tick length and tie order tried; the
> tie order was not exercised). The firmware behaviour it relies on (a batch moves
> to the new endpoint) is emulated original firmware, not observed on hardware.
> Needs a hardware check: rotate, press the group contact within 0.5 s, rotate
> again.

## Stock Thread recovery evidence

Classify a route blackhole as fault injection. Classify the observed stock
subscription and HA action as protocol evidence. To claim autonomous
recovery, establish the stock old and new IDs for the same node, verify
the lost forwarding in the pcap, and record the HA event source and target
state. Use a separate label for a successful explicit historical read.
For a virtual lifecycle experiment, report configuration preattachment,
retained fabric and retained event history as independent observations.
An original firmware reset checkpoint can mix architectural register
semantics, SDK evidence and model hypotheses. Supply the profile and
the first unanswered access. Treat semantic campaign bins as observed
outputs, separately from code coverage.
