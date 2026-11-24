# Offline firmware profiles (LAB-02a E2489, LAB-02b E2490)

Status: **offline prototype, test-only.** Nothing here is imported by the
integration, and nothing here is hardware validation. Every event comes from a
simulation of the original firmware, never from a physical device.

## What is here

| File | Purpose |
|---|---|
| `contracts.py` | Shared data contracts and refusals (profile identity, input, internal packet, event intent, driver request). Free of any rule of one device. |
| `e2489.py` | The E2489 scan state machine (two buttons, firmware 1.9.15). Electrical levels and integer ticks in, internal packets and Switch event requests out. |
| `e2490.py` | The E2490 model (scroll wheel, firmware 1.9.15): encoder sampling, direction impulses, FIFO, two direction batches with 500-tick timers and a cap of 18, group selector, centre button, indicator-driver requests. It shares no code with `e2489.py`. |
| `oracle.py`, `oracle_e2490.py` | Load a fixture and compare a run with it (also the mutants used by the tests). `oracle_e2490.py` plays a scenario's host operations and can also turn a regular scenario into electrical inputs. |
| `fixtures/e2489_f4.json`, `fixtures/e2490_f5.json` | The 47 (F4) and 53 (F5) functional cases of the research phases, observable fields only. The F5 file also carries the ticks of every request and indicator call from the emulation's own logs. |
| `fixtures/e2490_f5_decoder.json` | The decoder state (accepted phase and the two direction counts) of 48 F5 scenarios, from the RAM write records of the logs. |
| `extract_f4.py`, `extract_f5.py` | Copy those fields out of the research archives. They run no model. |

The tests are `tests/lab/test_fw_e2489_*.py`, `tests/lab/test_fw_e2490_*.py` and
`tests/lab/test_fw_e2490_engine_contract.py` (the C-open evidence, below).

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

## E2490 (LAB-02b)

* Identity: IKEA E2490, firmware 1.9.15, SoftwareVersion 17367055, VID `0x117C`,
  PID `0x8000`, Matter image SHA-256
  `2f7171fd83b90858e1149a074c25485fd8ed7d354473c1a92310c6cfdb0c65ba`.
* Source: research phase F5, archive `BILRESA-firmware-faze-5-podklady.zip`
  (SHA-256 `46b866fb…1e8`), files `scenarios.json` (`d6537d9b…0c1`),
  `expectations.json` (`bc25bdde…12a`) and `logs/<case>.json` (the hash of each log
  is in the fixture). The case id is the id used in that archive.
* The two indicator-driver calls are named `indicator_a` and `indicator_b`; the
  archive names them after code addresses of the binary. Their optical meaning
  (colour, brightness, duration) is UNKNOWN: the profile only reports the calls.
* The scenarios are lists of host operations (`ab`, `sample`, `read_queue`,
  `expire`, `work`, `buttons`, `group_packet`). The profile has a low-level
  interface that plays them in the given order, and a normal one (`apply`,
  `advance_to`) that samples every tick itself. Thirty of the 53 scenarios are
  regular enough to be replayed as electrical inputs and a clock alone; the tests
  do both.

What decides what:

* The stored expectations (events, directions, selectors, indicator order) and the
  ticks of every request and indicator call in the logs decide the 53 cases.
* The decoder rules (a counted step clears the other direction's count; a diagonal
  step leaves the accepted phase where it was) are shown by the RAM writes of the
  logs, not by the expectations: several rule sets give the same events. The
  decoder fixture carries them, and a rule broken on its own is caught only there.

Unknown, not modelled: the tick length in seconds; the relation of a mechanical
detent to an electrical cycle (one cycle gives two impulses, that is all); the
optics of the indicator; what a full FIFO does (the profile refuses past 256
pairs); the value byte of a FIFO pair; RTOS priorities and the wake-up phase.

Flagged in the results: the request carries `extrapolated=True` and the run names
the rule in `profile.assumptions` when it relied on

* a centre press held after a click (`press_held_after_click`);
* a release exactly at the hold pass, a LongRelease without a LongPress, carried
  over from the E2489 shape (`release_at_hold_boundary`);
* a press seen in the pass that closes the window joining the clicks, carried over
  from the E2489 shape; the rest of that gesture stays flagged
  (`press_in_closing_pass`);
* a centre-button request while the selector is not on group 1, because the
  endpoint then follows the selector and F5 shows the centre only on group 1
  (`centre_endpoint_follows_selector`);
* the centre and the group contact both making packets in one pass, because the
  order of the two scans is an assumption (`centre_and_group_in_one_pass`);
* the indicator requests of a group change with two active groups unless the
  selector ends on 3 (the log of `C-mask-101` shows that one), or with at most one
  active group when the selector is not 1.

A group contact used other than by one click changes nothing and is listed in
`unmodelled`. The hold of the group contact matters only for packets that
`unmodelled` lists and the model ignores. Shown by the data, so not flagged: the
decoder starting with no accepted phase (the logs record the first stable sample)
and the group-contact window of 2 passes for one click (the log of `D-group-rotary`
has the group change at tick 120). A FIFO of exactly 256 pairs is a refusal, not a
guess. None of the 53 stored cases uses an assumption.

Order at a shared tick is a policy, not a fact: a timer deadline on a tick that
also has inputs fires after them (`input-first`, what the emulation host did) or
before (`timer-first`); a scenario can fix the order itself.

### Capture v2 (LAB-01)

The table above holds for both fixtures. For the E2490 the gaps that LAB-01 has to
decide are in addition: `active_groups` (the runtime flags of the three groups), the
host operations (the input layer is a list of firmware host steps, not only
electrical edges), edges at quarter ticks (`Fraction` in the contract, a JSON float
in the file), and the indicator calls, which have no Matter counterpart.

### Regenerate

```powershell
python tests/lab/firmware/extract_f4.py <research>/Faze-4/BILRESA-firmware-faze-4-podklady/vectors.json
python tests/lab/firmware/extract_f5.py <research>/Faze-5/BILRESA-firmware-faze-5-podklady/scenarios.json <research>/Faze-5/BILRESA-firmware-faze-5-podklady/expectations.json <research>/Faze-5/BILRESA-firmware-faze-5-podklady/logs
```

`fixtures/e2490_f5_decoder.json` was derived once from the RAM write records of the
logs. The script is not kept: it names RAM addresses of the original binary. The
file records the hash of every log it came from.

### C-open

`test_fw_e2490_engine_contract.py` records a mismatch between the firmware's
accounting and the production `GestureEngine`: with the group changed while a batch
is open, 2 impulses become 3 notches and a stale credit stays on the first
endpoint, which takes a notch from the next gesture there. The first test pins what
the engine does today (evidence); the second is a strict expected failure that
states what is expected (the count is conserved). The firmware side is not edited to
make either pass. Whether the engine behaviour is a defect or intended is the
owner's decision; hardware has not shown either.
