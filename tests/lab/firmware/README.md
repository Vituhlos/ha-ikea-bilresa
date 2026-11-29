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
| `fixtures/e2489_set1.json`, `fixtures/e2490_set1.json` | Held-out set 1 and the confirmatory experiments (558 E2489 and 607 E2490 cases), observable fields of the emulation host's logs. Training data now (see below). |
| `fixtures/e2490_f5_decoder.json` | The decoder state (accepted phase and the two direction counts) of 48 F5 scenarios, from the RAM write records of the logs. |
| `extract_f4.py`, `extract_f5.py`, `extract_set1.py` | Copy those fields out of the research archives and the held-out lab. They run no model. |

The tests are `tests/lab/test_fw_e2489_*.py`, `tests/lab/test_fw_e2490_*.py` and
`tests/lab/test_fw_e2490_engine_contract.py` (the C-open evidence, below) and
`tests/lab/test_fw_set1_oracle.py` (set 1, the experiments and their mutants).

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
  **not** in the repository. This fixture holds no instruction address and no
  state dump. (`e2490_f5_decoder.json` holds decoder state taken from the
  emulation's RAM write records, and `extract_set1.py` maps two driver-call names
  of the research logs that are derived from function addresses.)

## What is not known, and what is extrapolated

Never model these (UNKNOWN):

* The length of one firmware tick in seconds. A tick is not a millisecond.
* The first scan phase after the timer was stopped and restarted.
* Electrical filtering, the IRQ, and what the other packet subscribers do.
* The Matter attribute payloads of an event, `eventNumber`, transport and receive
  time. The profile emits event *requests* at the scheduler boundary only.
* Descriptor id 1 (an internal input with limits 250/500; the study thinks it drives
  indicator, reset or commissioning actions, not run). It stays released and is not
  modelled.
* A hold beyond 65535 passes (the width and overflow of the pass counter). The
  model goes on with the same rules and marks every packet and request past that
  pass `extrapolated=True`.

The rules of the hold stages and of a hold after a click come from held-out set 1
and the confirmatory experiments (below), no longer from an extrapolation: holds up
to 300 passes, click counts up to 12, a hold after one or two clicks, two buttons
held across each other. No path of the E2489 profile is flagged now except a hold
past the pass counter.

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

* a group contact held to the hold pass after a click inside its 2-pass window
  (`group_hold_after_click`): no emulated case, the centre's rule is applied;
* a group change in the same pass as a centre packet
  (`centre_and_group_in_one_pass`): set 1 shows the centre scanned before the
  group contact, not which group such a centre request lands on;
* a hold beyond 65535 passes (`hold_beyond_pass_counter`).

Shown by the data, so no longer flagged: a release exactly at a stage boundary, a
press seen in the pass that closes the window, the centre on groups 2 and 3, every
indicator pattern of a group change, a centre press held after a click, the group
contact used other than by one click (`unmodelled` is kept for callers and stays
empty). Also not flagged: the decoder starting with no accepted phase and the
group-contact window of 2 passes (the log of `D-group-rotary` has the group change
at tick 120). A 257th FIFO pair is a refusal, not a guess (256 fit). None of the 53
stored F5 cases uses an assumption.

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
file records the hash of every log it came from. A later check matched all 48 log
hashes and reproduced each column from the research logs; the check and the logs are
kept outside the repository. The repository's MIT licence covers this project's own
work only. It grants no rights to IKEA's firmware, whose code is not included, and
the publication of these experimental data has not been legally reviewed.

### C-open

`test_fw_e2490_engine_contract.py` records a mismatch between the firmware's
accounting and the production `GestureEngine`: with the group changed while a batch
is open, 2 impulses become 3 notches and a stale credit stays on the first
endpoint, which takes a notch from the next gesture there. The first test pins what
the engine does today (evidence); the second is a strict expected failure that
states what is expected (the count is conserved). The firmware side is not edited to
make either pass. Whether the engine behaviour is a defect or intended is the
owner's decision; hardware has not shown either.

## Held-out set 1 and the confirmatory study (training data)

Set 1 (492 E2489 and 440 E2490 scenarios) was a blind test of the models above.
After it was scored, a confirmatory study ran experiments on the same emulation
(`a_e2490`, `b_e2489`, `bd_e2490`: host selector 0..4 times all eight activity
masks, group packets, group-contact and centre gestures, hold sweeps around
35/100/150/185/220, holds after a click, up to 12 clicks, overlapping holds).
Set 1 and these experiments are **training data now**: the rules below were fitted
to them, so passing them proves consistency, not prediction. A second sealed set is
the test. Evidence kind: `firmware_emulated` (the original image in the emulation
host), never `recorded_raw` and never hardware. The ground truth of each fixture
case is the host's own log; `extract_set1.py` copies its observable fields and the
hash of each log.

Rules added (both devices unless named):

* Hold stages: a press still held makes packet 4 at pass 35, 6 at 100, 8 at 150 and
  10 every 35 passes after 150. Its release makes 5, 7 or 9 by the last boundary
  reached; released exactly at a boundary it comes without that stage's packet
  (`B1-*-k100` gives 7 with no 6). Only 7 and 9 reach Matter, as LongRelease; 6, 8
  and 10 publish nothing. No new event type.
* Hold after a click: a press that starts while the multi-press window is open (a
  click count above zero) makes no stage packet however long it is held, and its
  release is the next click (InitialPress, MultiPressOngoing(n), ShortRelease at the
  release, then MultiPressComplete). This replaces the earlier extrapolation
  (LongPress/LongRelease). Matter-visible.
* Counts: the earlier limit of the evidence at 4 clicks is gone (cases up to 12).
* E2490 endpoint: the row whose id equals the selector (1..3), else row 0 (group 1).
  The per-row active flag is not read when publishing; requests are dropped only
  when no group is active.
* E2490 initial selector: an input, `E2490Profile(initial_selector=...)` or
  `run_e2490(..., initial_selector=...)`, default 1 (what the stock host writes).
  The experiments used 0..4; any other value is refused (`UnsupportedInputError`).
  A plan in a fixture carries it as `initial_selector`.
* E2490 group change: with at most one active group the selector stays (whatever it
  is) and the indicator requests are `indicator_a` 1, 2, 0. With two or more the
  selector moves to the next row (3 or more wraps to 1) and tries again while that
  row is inactive; the requests are `indicator_a` for the other rows ascending and
  `indicator_b` for the selected one.
* E2490 group contact: packets 5, 7, 9 and 11 change the group at any click count
  (double and triple clicks, any hold); 1/2/3/4/6/8/10 do not.

Declared UNKNOWN in set 1: `G3-fifo-257`, `G3-fifo-300` and `G3-fifo-mixed-128-129`
fill the FIFO past 256 pairs. The model refuses them (a test pins the refusal);
their logs are kept but not claimed. Left out: `R-015` (E2489), whose host run
timed out.

Likely but not modelled (static analysis only, the study did not run it): the
active flags follow live subscriptions to the Switch cluster or a wildcard and are
recomputed a second after a change; the firmware's own initialisation would move
the selector onto an active group (selector 1 with group 1 inactive is a state of
the host); with no subscriber the wheel and centre input is discarded at source. In
this profile the flags and the selector are inputs. Needs hardware: click then hold
3 s / 12 s, holds up to 30 s (this also gives the tick length), an E2490 subscribed
to endpoints 4-6 only or to none, a group-contact double click and hold.

Mutants: `oracle.SET1_MUTANTS` and `oracle_e2490.SET1_MUTANTS` break one new rule
each (a stage tier or the repeat period moved, the hold after a click as a long
press, the group change on packet 11 only or on one click only, the selector moved
with one active group, the row flag read when publishing, the fallback row, no retry
on an inactive row); each must fail set 1. The F4/F5 mutants and the 47 + 53 cases
are unchanged and still pass.

### Regenerate

```powershell
python tests/lab/firmware/extract_set1.py <arm-lab>
```
