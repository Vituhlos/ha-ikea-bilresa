---
name: bilresa-agent-lab
description: >-
  Offline Agent Lab of the IKEA BILRESA Home Assistant integration (tests/lab).
  Use when you need evidence of how the production integration (coordinator,
  parser, GestureEngine, LightBinding) reacts to E2490 scroll-wheel or E2489
  button input without hardware: reproducing a suspected notch, gesture or
  binding defect; checking a fix or a new feature before and after; fuzzing,
  minimizing, corpus replay, sweeps and experiments; comparing two integration
  versions (tools/lab_diff.py); comparing the lab firmware model with the ARM
  emulation of the original firmware; reading lab reports or deciding how to
  word a lab result. Not for the panel, the config flow, the Matter transport, or
  any claim about a physical device.
---

# BILRESA Agent Lab

The lab drives virtual E2490/E2489 devices (firmware models fitted to an ARM
emulation of the original firmware) through the **real** integration code in one
Python process, with simulated time and no network, Home Assistant, Matter Server
or device. Every result is a simulation: `hardware_claim` is `none`, always.

## Start

1. Environment: run everything from the repository root
   (`git rev-parse --show-toplevel`) with a virtual environment set up as in
   `docs/DEVELOPMENT.md` ("Gate B"; on Windows "Running the suite on Windows"):
   `requirements-test.txt` brings Home Assistant and its test helpers. Check with
   `python -c "import homeassistant"`; if it fails, set that up first and say so.
2. Read `tests/lab/agentlab/README.md`, the reference for every command, option,
   schema and exit code, and run `python -m tests.lab.agentlab describe`
   (assumptions, invariants, what the lab reaches and what it never reaches).
3. Optionally read `PROJECT_STATUS.md` for open findings and branch state. Skip it
   when the task asks for an independent view; the lab works without it.

## Which tool answers the question

- Is it about what the **integration** does with a given event stream (counting,
  attribution, bindings, service calls, timers)? Use the **virtual lab**.
- Is it about what the **firmware** emits for an electrical input, and is the lab
  model's answer the thing in doubt? Use the **ARM comparison** (needs the
  external lab named by `BILRESA_ARM_LAB`; if it is unset, say so and stop there).
- Does the answer depend on the tick length in seconds, real delivery
  (latency, batching, duplicates, resubscribe), RF, the Matter Server, Home
  Assistant's event loop, what users actually do, or something marked UNKNOWN or
  LIKELY in `tests/lab/firmware/README.md`? Only a **physical experiment** can
  answer. Write the exact procedure and what each outcome would mean, and ask the
  owner; `docs/HARDWARE_TEST.md` is where results are recorded.

A lab result never becomes a hardware observation, and it cannot answer the
questions above. For everything else (what the emulated firmware sends and how
the integration acts on it) it is the evidence the proposed Gate D
(`docs/DEVELOPMENT.md`) names for that part. Gate D is **not yet accepted by the
maintainer**: until it is, do not use a lab result to waive a physical check the
current release gate requires (`docs/HARDWARE_TEST.md`).

## Method

Starting from a GitHub issue or preparing a pull request: follow "Development cycle"
at the top of [references/workflows.md](references/workflows.md) (issue analysis,
root cause, candidate fix, regression check, independent review, PR evidence).

1. Write the question and a falsifiable **prediction** (which expectation holds or
   is violated, with numbers) before running anything. Never rewrite a prediction
   after the run; record what happened next to it.
2. Pick the cheapest workflow in [references/workflows.md](references/workflows.md):
   experiment, recorded session, fuzz -> minimize -> corpus, sweep, version diff,
   ARM comparison. For a question about where entities end up, the default is
   `fuzz --v2 --effects` and reading the `judged` counts first.
3. Make every finding minimal and replayable (a recording file or a corpus entry)
   and **sweep** it. `violated_in_grid` means "violated under every tick length and
   tie order tried", nothing more.
4. Label each claim with its evidence class and word it by the rules in
   [references/evidence.md](references/evidence.md). Say what the run did **not**
   show.
5. Hand over: commands, numbers, recordings, open questions for hardware, and the
   handoff in `PROJECT_STATUS.md`.

## Non-negotiable rules

Details in [references/safety.md](references/safety.md).

- Offline and fail-closed: never weaken the lab's guards, never point it at a real
  Home Assistant, Matter Server or device, never add a network path.
- A lab finding is a *suspected* defect or a lead, never a confirmed defect.
  Production changes under `custom_components/` need the owner's decision.
- No push, pull request, merge, release or GitHub comment without the owner.
- ARM runs: only through the external lab's sandboxed orchestrator, one run at a
  time, nothing from it copied into the repository.

## Know the limits

Button gestures, durations and lab API facts (line names, ticks, decoded rows,
custom checks, faults): [references/api-notes.md](references/api-notes.md).

[references/limits.md](references/limits.md) lists what the lab assumes and cannot
reach (delivery model, unknown tick length, synchronous task queue, fuzz
generator scope, black-box invariants) and the section **Targets and modes**
(which target kinds and binding modes a run can exercise today).

## Writing checks

New invariants, experiment checks and effect oracles: follow
[references/oracles.md](references/oracles.md). Do not copy production arithmetic
into an oracle; use tolerances, bounds and metamorphic relations.
