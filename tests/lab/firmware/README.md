# Offline firmware profiles (LAB-02a)

Status: **offline prototype, test-only.** Nothing here is imported by the
integration, and nothing here is hardware validation. Every event comes from a
simulation of the original firmware, never from a physical device.

## What is here

| File | Purpose |
|---|---|
| `contracts.py` | Shared data contracts and refusals (profile identity, input, internal packet, event intent). Free of any E2489 rule, so an E2490 profile can reuse it. |
| `e2489.py` | The E2489 scan state machine (two buttons, firmware 1.9.15). Electrical levels and integer ticks in, internal packets and Switch event requests out. |
| `oracle.py` | Loads the fixture and compares a run with it (also the mutants used by the tests). |
| `fixtures/e2489_f4.json` | The 47 functional cases of research phase F4, observable fields only. |
| `extract_f4.py` | Copies those fields out of the research archive. It runs no model. |

The tests are `tests/lab/test_fw_e2489_oracle.py` and `tests/lab/test_fw_e2489_model.py`.

## Provenance

* Evidence kind: `firmware_emulated`, never `recorded_raw`. The original firmware
  ran in an ARM emulator with the host supplying time and electrical levels.
* Identity: IKEA E2489, firmware 1.9.15, SoftwareVersion 17367055, VID `0x117C`,
  PID `0x8001`, Matter image SHA-256
  `e3fba53993e0c19dd5860e1f0a34c5473094b72478e5ebe06803593c2339d421`. The PID is
  stated in the research phase 1 report (`REPORT.md`: "E2489 | 0x117C / 0x8001"),
  not in the F4 report; the owner confirmed it for LAB-02a.
* Source: research phase F4, archive `BILRESA-firmware-faze-4-podklady.zip`
  (SHA-256 `dd07c0ef…c9b`), file `vectors.json` (SHA-256 `3b100364…148`). The case
  id of each fixture entry is the id used in that archive. The hashes and the
  canonical hash of the fixture itself are pinned in
  `tests/lab/test_fw_e2489_model.py`.
* The proprietary firmware, the instruction traces and the research archive are
  **not** in the repository. The fixture holds no instruction address and no state
  dump.

## What is not known, and what is extrapolated

Never model these (UNKNOWN):

* The length of one firmware tick in seconds. A tick is not a millisecond.
* The first scan phase after the timer was stopped and restarted.
* Electrical filtering, the IRQ, and what the other packet subscribers do.
* The Matter attribute payloads of an event, `eventNumber`, transport and receive
  time. The profile emits event *requests* at the scheduler boundary only.

Extrapolated: the model applies its rules beyond what an emulated case showed.
Packets and requests on a single path carry `extrapolated=True`; the other items
are limits of the evidence.

* A press **held after a click** inside an open multi-press window (LongPress or
  LongRelease with a click count above zero). The earlier click then produces no
  Complete in this model. This path is flagged.
* The range of the evidence: holds up to 38 passes and click counts up to 4.
* The descriptors carry two more limits (`+0x18/+0x1A`, 100/150 for the buttons)
  that the report leaves open. A hold beyond them may behave differently.
* The width and overflow of the pass counter.

Conventions of the emulation host that the model copies (they are not facts about
the firmware): the first scan is at tick 0, an input at a scan tick is applied
before that scan, and scans stay on the common grid while the timer is stopped.
`EP2` is scanned before `EP1` in one tick; that is the order of the descriptor
list in the emulation, not a delivery-time guarantee. Descriptor id 1 (an internal
input that stays released) is not modelled. The operating gate is the report's
operating-condition byte, static for a run; the second condition byte is assumed
to be 0. In the fixture a pressed line is `1` in `edges`; in the contract a pressed
line is electrical level `0`.

## Relation to LAB-01 / Capture v2

`fixtures/e2489_f4.json` is `lab-firmware-vectors/0`, a **provisional precursor**,
not the public Capture v2 contract. The comparison with Docs #56 section 5 and
BILRESA-43:

| Capture v2 (planned, Docs #56 section 5 / BILRESA-43) | This fixture | Gap for LAB-01 |
|---|---|---|
| `id` | `case_id` | rename |
| `model`, `firmware_profile` | `provenance.firmware` (once, not per case) | per-case copy or a profile reference |
| `provenance` (four classes) plus an independent evidence origin | `capture_class_proposed: synthetic_spec`, `evidence_source.kind: firmware_emulated` | LAB-01 decides the class value and the key name; the plan names `evidence_source.kind` as one option |
| `capture_id` | none; it can be composed from `evidence_source.archive` and `case_id` | define it |
| `schema_version` | `format: lab-firmware-vectors/0` | one version field |
| `fixture_sha256` | not inside the file; pinned in a test | an external manifest |
| `sanitized` | true by construction (no serial, address or entity name) | state it explicitly |
| `clock_mode` | `firmware_ticks` | none |
| ordered rows with `t_ms` | integer ticks | **ticks are not milliseconds**; Capture v2 needs a tick time base or a null `t_ms` |
| `oracle.expected_actions` | `events` (Switch requests) and `internal` | the `WheelAction` expectations belong to the later delivery and engine stage |
| input layer | electrical edges | Capture v2 rows are Matter events; the delivery adapter will produce them from these requests |

Version 1 captures (`capture_version` 1, read by `tests/replay.py`) are untouched.

## Regenerate the fixture

```powershell
python tests/lab/firmware/extract_f4.py <research>/Faze-4/BILRESA-firmware-faze-4-podklady/vectors.json
```
