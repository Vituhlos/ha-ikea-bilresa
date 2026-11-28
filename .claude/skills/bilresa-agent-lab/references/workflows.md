# Workflows

Run from the repository root (`git rev-parse --show-toplevel`). The commands work
the same in PowerShell and a POSIX shell. Exit codes of the lab CLI: 0 held, 1
violated, 2 invalid input or a firmware model refusal, 3 a safety guard fired, 4
internal error, 5 tick budget exhausted, 6 the run did not settle (draw no verdict
from it).

## Development cycle: from an issue to a pull request

Use these steps around the numbered workflows below.

1. **Read the issue.** `gh issue view <n> --comments` (read only). Extract the device
   (E2490/E2489), firmware, integration version, binding configuration (mode, step,
   curve, transition, button response) and the gesture sequence from the text,
   diagnostics or log. Check which line has the reported behaviour (stable `main`, the
   development line, a tag) before reproducing; it may already be fixed. Use placeholder
   entity ids, never household names. State every detail you had to guess.
2. **Pick the evidence.** The lab covers counting, attribution, bindings and service
   calls. It does not cover the panel, the config flow, repairs and connection handling,
   or the Matter transport: use unit tests (`tests/`) or the frontend tests for those. If
   neither can express the report, stop at a hardware or reporter procedure.
3. **Reproduce and minimise** (workflows 1-3). Write the prediction first.
4. **Root cause.** From the minimal recording find the first timeline tick where
   `decoded` or `service_intent` departs from what the firmware requested. Name the
   function and the state that produced it. Confirm with a one-line change in a scratch
   copy and `tools/lab_diff.py --a HEAD --b <scratch> --minimize`; never commit the
   probe. Until then the cause is a hypothesis.
5. **Candidate fix** on its own branch from the right base (see `CONTRIBUTING.md`:
   fixes of the stable release go to `main`, features to the development line). A strict
   expected failure in `tests/lab/known_issues.py` must start passing: remove its marker
   in the same commit and keep the minimal recording as a corpus entry.
6. **Check for regressions** (workflows 6 and 7). For questions about final entity
   states run the generator with `--v2 --effects` and read the `judged` counts: an oracle
   that was never applicable proves nothing.
7. **Independent review.** Before a pull request, a fresh agent with no access to this
   conversation re-runs the minimal recording, the diff and `python tools/check.py` and
   tries to refute the claim.
8. **Pull request evidence** (opening the PR needs the owner): the issue, the minimal
   recording (path and digest), the sweep class with its grid, the `lab_diff` counts
   with their denominator, the corpus result (`same`/`changed`/`gone`), the check
   result, the evidence class, `hardware_claim: none`, and the open hardware question.

**Exit codes:** `fuzz` marks each finding `known` (the corpus has its violated set) or
`new` and returns 1 only for a new one; `experiment run` returns 1 only when an outcome
differs from the recorded one (`as_recorded`; a refuted prediction with its `note`
counts as recorded). `--strict` restores "1 on any finding / any refuted prediction".
A `known` finding can still hide a new cause with the same violated set: minimize and
compare signatures before calling it the stored one.

**Other versions:** the lab needs the development line's constants and cannot run the
stable `0.6.x` code; `lab_diff` then stops with exit 3 (`lab_unavailable`, with the
import error). Use unit tests for `main`. The `delivery` model cannot change a target's bounds during a run.

## 1. A new experiment, prediction first

Write the question, the prediction and what would refute it before the run.

```text
python -m tests.lab.agentlab experiment list
python -m tests.lab.agentlab experiment run reconnect_lost_events
python -m tests.lab.agentlab experiment run all --out experiments.json
```

A new experiment is an `Experiment` in `tests/lab/agentlab/experiments.py`: a
builder that returns a recording, `prediction` (`expectation -> "held" |
"violated"`), optional `checks` and `invariants` (pass the extended set when the
question is about counting), `needs_hardware` (the physical question it leaves
open). `experiment run` sweeps it and prints predicted against observed per
expectation. A refuted prediction stays as written; the observation goes into
`note`.

## 2. Record a session and replay it

```python
import json
from pathlib import Path

from tests.lab.agentlab.session import LabSession

with LabSession(id="channel-switch") as lab:
    wheel = lab.add_e2490("wheel", node_id=14)
    lab.add_target("light", "light.example", on=True, brightness=128)
    lab.add_binding({"node_id": 14, "channel": 1, "target": "light.example",
                     "mode": "brightness", "step": 3, "step_curve": "linear",
                     "transition": 0.0})
    wheel.rotate(direction=1, impulses=2, at=3)  # 1 = down, 0 = up
    wheel.click("group", at=40)
    lab.settle()
    report = lab.report()
    Path("recording.json").write_text(json.dumps(lab.recording(), indent=1))
print(report.verdict, [(e["name"], e["held"]) for e in report.expectations])
```

```text
python -m tests.lab.agentlab run recording.json --out report.json
python -m tests.lab.agentlab run recording.json --tick 1/1000 --tie timer-first
```

A replay reproduces the digest. Pass `invariants=EXTENDED_INVARIANTS`
(`tests/lab/agentlab/invariants.py`) to `lab.report()` or `run()` for the full set.

## 3. Fuzz -> minimize -> corpus -> replay

```text
python -m tests.lab.agentlab fuzz --seeds 0:200 --out fuzz.json
python -m tests.lab.agentlab fuzz --seeds 0:200 --faults
python -m tests.lab.agentlab fuzz --seeds 0:200 --add-to-corpus
python -m tests.lab.agentlab minimize recording.json --out minimal.json
python -m tests.lab.agentlab corpus list
python -m tests.lab.agentlab corpus replay
```

- Findings are grouped by the set of violated invariants; `not_a_finding` counts
  refused, unsettled and budget runs (report those numbers too).
- A seed's recording for `minimize`:

```python
import json
from pathlib import Path

from tests.lab.agentlab.fuzz import generate

Path("recording.json").write_text(json.dumps(generate(17), indent=1))
```

- `--add-to-corpus` minimizes, sweeps and stores one entry per signature, with
  `lab_model_needs` (the lab delivery assumptions it depends on). A repro that
  needs only "events are lost while the link is down" is not stored.
- `corpus replay` says `same`, `changed` or `gone` per entry. A test pins that every
  stored entry still replays; a deliberate change to an entry is a reviewed commit.
- Faulted findings (`--faults`) rest on the lab's delivery model; say so.

## 4. Sweep classification

```text
python -m tests.lab.agentlab sweep recording.json --out sweep.json
```

Per expectation: `held_everywhere`, `violated_in_grid` ("violated under every
grid point tried") or
`model_dependent` (held under some points: the finding depends on an assumption;
report under which). Read `tie_order_exercised`: when false the tie order changed
nothing and only the tick length (1/1024, 1/1000, 1/950 s, within about 8 %)
varied.

## 5. ARM comparison of the firmware model

Only when the lab firmware model's output is what is in doubt (see `tests/lab/agentlab/ARM.md`).
`BILRESA_ARM_LAB` names the external held-out lab: the ARM emulation harness of
the original firmware images, its sandbox runner and the `arm_compare.py`
orchestrator. It is not in the repository and not on every machine; if the
variable is unset, report that the comparison was not run.

```powershell
$env:BILRESA_REPO = (git rev-parse --show-toplevel)
python "$env:BILRESA_ARM_LAB/arm_compare.py" minimal.json --name my-case
```

Status per device: `match`, `mismatch`, `harness_refused`, `model_refused`,
`unsupported` (non-integer ticks, an E2490 under `timer-first`, a device without
operations). A match says the model agrees with the emulated original firmware
under the harness conventions; it says nothing about the integration or hardware.
Use it as a gate before believing a fault-free finding.

## 6. Verify a fix or a feature, before and after

1. Before the change: `python -m tests.lab.agentlab corpus replay` (all `same`),
   `python -m tests.lab.agentlab experiment run all --out before.json`, and a
   pinned failing test (strict xfail in `tests/lab/known_issues.py`) when the
   change targets a known finding.
2. Make the change (production code only with the owner's decision).
3. After: corpus replay again. The target entry should turn `gone` or `changed`,
   every other entry stay `same`. Check `code_changed_since_recording` and that the
   lab identity did not change before reading `gone` as fixed.
4. Experiments again; compare predicted/observed with the before run.
5. Version diff (workflow 7) between the commit before and the working tree;
   every differing recording must be explained by the change.
6. `python tools/check.py` until green.

## 7. Differential testing between versions

```text
python tools/lab_diff.py --a main --b . --corpus --seeds 0:200 --out diff.json
python tools/lab_diff.py --a HEAD --b . --lab invoker --corpus --seeds 0:100
python tools/lab_diff.py --a lab/al02a --b lab/c-open-candidate --corpus --seeds 0:200 --minimize
```

- `--a` / `--b`: a checkout directory or any git ref (exported with `git archive`
  to a temporary directory, removed afterwards). Each side runs in its own process.
- `--lab auto` (default) uses each side's own lab, `--lab invoker` this checkout's
  lab for both (isolates integration changes; use it when `labs_differ` is true and
  you want to rule out the lab).
- Output: identical/differing counts, per differing recording the first layer
  (`decoded`, `service_intent`, `target_state`, `final_states`, `verdict`,
  `expectations`, `error`) and tick, notch totals per channel A/B, intents A/B.
  `--minimize` shrinks the smallest differing recording while A and B still differ
  first in the same layer. Floats are compared to 3 decimals.
- A difference says the versions behave differently in the lab, not which one is
  right. Exit 0 no difference, 1 differences, 2 invalid input, 3 a side cannot run the
  lab at all, 4 internal error. Side errors are listed with their text (console:
  the first 10; report: `side_error_details`). `--recordings` reads
  `bilresa-lab-run/1` and `/2` recordings, reports and corpus entries.

## 8. Reading a report and its timeline

- `verdict`, `hardware_claim`, `assumptions`, `summary` (`settled`,
  `firmware_completed`, `production_notches`, `blocked`, `unmodelled`,
  `extrapolated_requests`), `expectations` (`held`, `detail`, `white_box`),
  `digest`, the embedded `recording`, and `code_changed_since_recording` on a replay.
- Timeline layers in causal order: `stimulus` (an input op), `firmware_request`
  and `firmware_driver_request` (what the model emitted, `extrapolated` flag),
  `delivery` (with fault `notes`), `decoded` (the engine's action), `service_intent`
  (what the binding called, with `status`), `target_state` (requested and echoed
  states), `transport`.
- To explain a violation: find the first tick where the decoded notches part from
  the firmware completes, then follow intents and states from there.
