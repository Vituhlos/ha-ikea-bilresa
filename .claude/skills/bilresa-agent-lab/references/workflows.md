# Workflows

The method for each kind of question. Every command, option, schema and exit code
is in the lab's reference, [`tests/lab/agentlab/README.md`](../../../../tests/lab/agentlab/README.md);
`tools/lab_diff.py` is documented there too. Run from the repository root
(`git rev-parse --show-toplevel`).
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
   conversation re-runs the minimal recording, the diff and `python tools/check.py --full` and
   tries to refute the claim.
8. **Pull request evidence** (opening the PR needs the owner): the issue, the minimal
   recording (path and digest), the sweep class with its grid, the `lab_diff` counts
   with their denominator, the corpus result (`same`/`changed`/`gone`), the check
   result, the evidence class, `hardware_claim: none`, and the open hardware question.

**Exit codes** (full list in the lab README): `fuzz` fails when a seed differs from
the campaign's baseline (`new`, `changed`, `gone`) and `experiment run` only on an
outcome that is not the recorded one, so a red exit code means something changed.
`--strict` fails on every finding or refuted prediction. A campaign with no baseline
file knows nothing; `--update-baseline` accepts a run, and its diff is reviewed in
the commit like any other expectation change.

**Other versions:** the lab needs the development line's constants and cannot run the
stable `0.6.x` code; `lab_diff` then stops with exit 3 (`lab_unavailable`, with the
import error). Use unit tests for `main`. The `delivery` model cannot change a target's bounds
during a run.

## 1. A new experiment, prediction first

Write the question, the prediction and what would refute it before the run. A new
experiment is an `Experiment` in `tests/lab/agentlab/experiments.py`: a builder that
returns a recording, `prediction` (`expectation -> "held" | "violated"`), optional
`checks` and `invariants` (pass the extended set when the question is about
counting), `needs_hardware` (the physical question it leaves open). A refuted
prediction stays as written; the observation goes into `note`.

## 2. Record a session and replay it

Build the case with `LabSession` (README, "Use it"), save `lab.recording()` and
replay it with `run`: a replay reproduces the digest. Pass
`invariants=EXTENDED_INVARIANTS` for the full set.

## 3. Fuzz -> minimize -> corpus -> replay

- **Question about where entities end up** (brightness, position, volume, any final
  state): run the generator with `--v2 --effects` and read `judged` per oracle
  before anything else. An effect oracle that was `not_applicable` in every run
  proved nothing; widen the seeds or write a targeted recording.
- Report `not_a_finding` (refused, unsettled, budget) next to the findings.
- `--add-to-corpus` stores one minimized entry per signature with
  `lab_model_needs`; a repro that needs only "events are lost while the link is
  down" is not stored. Faulted findings (`--faults`) rest on the lab's delivery
  model; say so.
- `corpus replay`: `same`, `changed` or `gone` per entry; a deliberate change to an
  entry is a reviewed commit.

## 4. Sweep classification

Sweep every finding. `held_everywhere`, `violated_in_grid` ("violated under every
grid point tried"), `not_applicable` (the check judged nothing in any cell) or
`model_dependent` (report under which assumption). When
`tie_order_exercised` is false only the tick length (about 8 %) varied.

## 5. ARM comparison of the firmware model

Only when the lab firmware model's output is in doubt; see
`tests/lab/agentlab/ARM.md`. It needs the external lab named by
`BILRESA_ARM_LAB`; if the variable is unset, report that the comparison was not run.
A `match` says the model agrees with the emulated original firmware under the
harness conventions, nothing about the integration or hardware. Use it as a gate
before believing a fault-free finding.

## 6. Verify a fix or a feature, before and after

1. Before: corpus replay (all `same`), `experiment run all --out before.json`, and a
   strict xfail in `tests/lab/known_issues.py` when the change targets a known finding.
2. Make the change (production code only with the owner's decision).
3. After: corpus replay again. The target entry turns `gone` or `changed`, every
   other entry stays `same`. Check `code_changed_since_recording` and that the lab
   identity did not change before reading `gone` as fixed.
4. Experiments again; compare predicted/observed with the before run.
5. Version diff (workflow 7) between the commit before and the working tree; every
   differing recording must be explained by the change.
6. `python tools/check.py` while working, `python tools/check.py --full` before a PR.

## 7. Differential testing between versions

`tools/lab_diff.py --a <ref|dir> --b <ref|dir>` with the corpus, fuzz seeds or your
own recordings. Use `--lab invoker` when `labs_differ` is true and you want to rule
out the lab. A difference says the versions behave differently in the lab, not which
one is right; read every side error's text before trusting the counts.

## 8. Reading a report and its timeline

Timeline layers in causal order: `stimulus`, `firmware_request` /
`firmware_driver_request`, `delivery`, `decoded`, `service_intent`, `target_state`,
`transport`. To explain a violation: find the first tick where the decoded notches
part from the firmware completes, then follow intents and states from there.

## Rotation transition comparison

Run `python -m tests.lab.agentlab.rotation_benchmark --out rotation-benchmark.json`
for normalized rc.8 transition lengths, the community policy and candidate
strategies. Keep captured state-report replay separate from generated feedback.
See [metrics, assumptions and expected scope](../../../../docs/ROTATION_BENCHMARK.md).

## Firmware observation and protocol experiment

Use `python -m tests.lab.agentlab firmware recording.json --plan` to export the
existing ARM plans and a protocol input template. Import external observations
with `--observations` after running the original firmware in its existing
sandbox. For real controller subscription use the [separate isolated probe](../../../../tools/virtual_matter/README.md),
whose synthetic payload and time assumptions are independent of ARM agreement.
The offline harness never opens that transport.
