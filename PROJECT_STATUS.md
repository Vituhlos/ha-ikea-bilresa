# Project status and agent handoff

Last updated: **2027-01-02 by Claude Code** (stable 0.7.0 released, analysis of Home Assistant 2027.1); before that **2026-12-30 by Claude Code** (0.7.0-rc.9 prepared locally, never released); before that **2026-12-04 by ChatGPT** (maintainer accepts Gate D; P1 remains open); before that **2026-12-04 by ChatGPT** (PR #93 hold adoption evidence follow-up); before that **2026-12-04 by Copilot** (PR #93 CodeRabbit follow-up); before that **2026-12-03 by Copilot** (PR #93 last rc.8 stabilization round, 12 findings, see the first section); before that **2026-12-03 by Copilot** (PR #93 final rc.8 stabilization); before that **2026-12-03 by Copilot** (PR #93 second review round); before that **2026-12-03 by Copilot** (PR #93 CodeRabbit full-review fixes, see the first section); before that **2026-12-03 by Copilot** (PR #93 retry and switch-order review follow-up; see the first section); before that **2026-12-03 by Copilot** (PR #93 release-readiness follow-up); before that **2026-12-03 by Claude Code** (stable 0.7.0 work branch); before that **2026-11-16 by Claude Code** (branch `agent/panel-0.6.1`: PR #11 merged; `0.7.0-rc.2` released and deployed; `0.7.0-rc.3` released and deployed; PR #19 merged: scene and script gesture targets; `0.7.0-rc.4` released and deployed; PR #25 and PR #20 merged on 2026-10-29: the theme variables and an action per gesture, BILRESA-21; `0.7.0-rc.5` released and deployed on 2026-10-29; AI-BOOT-00 (BILRESA-61): pull request #78 is open, see `## Done`).
The dated log up to the first handoff, and the entries `main` wrote on 2026-10-25
(PR #16, Issue #9 / PRs #14 and #15, PR #13, the 0.6.1 language release), are in
[docs/archive/PROJECT_STATUS_HISTORY_2026-10-25.md](docs/archive/PROJECT_STATUS_HISTORY_2026-10-25.md).

## 2027-01-02 — panel improvements after 0.7.0, package 2 (Claude Code)

Branch `feat/panel-0.7.1-package-2` from `main` at `170b47a`, worktree
`ha-ikea-bilresa-panel`. Owner's decisions: directions are "left / right" everywhere in
the panel (right is `up`, checked on a real wheel, `docs/HARDWARE_TEST.md`), and a channel
without a binding offers "Add binding". The automation triggers keep "rotated up / down".

- Live test: each recent gesture shows its result and state; a note says that the panel
  knows what was sent, not what the device did.
- "Handled outside this panel" is smaller; on a phone actions line up under the gesture.
- "Technical details" and "Test configured actions" have an arrow.
- Rotation trace: with a kept recording "Download" is the main button and a new start asks
  first (two presses more than 0.5 s apart, the question expires after 4 s).

Seen in the local lab (HA 2026.12.0, Czech, English, German, light and dark, 400 and
1440 px). Not checked: HA 2026.8 and 2027.1 in a browser, VoiceOver, a real phone, a
physical wheel.

**Next action:** checks and review of the pull request, then the owner decides on the merge.
Package 3 is not approved.

## 2027-01-02 — panel fixes after 0.7.0, package 1 (Claude Code)

**Approved by the owner (2027-01-02):** package 1 of the panel review: A1, A2, A3
(switches), A6, A8, A9 of Codex and C1, C2, C7 of Claude Code. Packages 2 and 3 are not.

**Done (branch `fix/panel-0.7.1`, `hardware_claim: none`):** see
`CHANGELOG.md`. Worth knowing: `ha-switch` is used directly with its words as content,
because a label outside `ha-selector` reaches neither its input nor its name. It throws
when focused before it has drawn; `_focusById` waits for it.

**Checked:** 14 new panel tests; Virtual Lab with Home Assistant 2026.12.0 in Chromium
(cs, en, de; 400 and 1440 px): switch names, label clicks, keyboard, Back from every tab,
saving. Missing target and field errors in the offline preview only.

**Not checked:** Home Assistant 2026.8 and 2027.1 in a browser, VoiceOver, a phone, the
owner's theme.

**Known, not done:** `ha-selector-number` gives its slider and box no accessible name; that
is Home Assistant's to fix (report not sent).

The first review of PR #110 found lost focus after Back, a Back pressed during a save that
went nowhere, and a skipped turn replaced by its release; fixed with tests.
Merged on 2 January 2027 (`170b47a`).

## 2027-01-02 — a short outside change during a turn (Claude Code)

PRs #108 (`02a812e`) and #109 (`d5d3821`) are merged, not released. CodeRabbit's last
finding on #108 was real: a value that was only kept, not sent, made a small outside change (50, 51, 50 with
step 5) look like our own echo, so the kept part survived and the next notch moved the
value early. The turn now goes on from the reported value, unless the report repeats the
last one, answers a value we sent (`_unanswered`, once each, up to 30 s), or lies on the
way to a command from the last 3 s. Reviews of the first two versions (PR #109) found four
more corner cases, all covered. Branch `fix/coarse-step-outside-change`, 14 new test cases.

**Verified locally:** full suite, offline lab, ruff. **CI:** see PR #109 (mypy runs only
there). **Not verified:** a physical wheel or a real slow target (`hardware_claim: none`).
**Limit:** a small outside change within those 3 s still passes as an answer.
CodeRabbit did not review the last version of PR #109 (limit reached); Sourcery did.

## 2027-01-02 — small steps on coarse targets, PRs #71 and #75 compared (Claude Code)

**Done (PR #108, `hardware_claim: none`):** `_stepped_target` in `binding.py`
keeps the part of a turn that rounding to the entity's step leaves out, for numbers and
thermostats. It is stored with the value it belongs to, so a value changed elsewhere drops
it without a reset. A rotation too small to send returns "moved", or a hold would stop as
if at a limit. 14 new test cases in `tests/test_binding.py` fail on `v0.7.0` and pass now.

**After the review of PR #108:** three findings, all confirmed and
fixed. An alternating hold did not turn around at a limit reached by rounding; a remainder
was kept at such a limit; and it outlived a value changed elsewhere and set back. The
remainder is cleared only for a turn *towards* the limit: cleared always, a slow turn away
from it would never start. 10 more test cases, 7 of them fail without the fix.

CodeRabbit added that a range which shrinks could turn a value against the turn, and that
the trace called a kept notch `dispatched`; both are fixed, with 3 more test cases.

**Compared with 0.7.0:** PR #75 is taken in completely. Of PR #71 the fix is in (its 16
tests pass on `v0.7.0`), the sub-step part is this change, and its hardware run is now in
`docs/HARDWARE_TEST.md` (a limit of 0 on an `input_number`, on a hand-edited rc.7; neither
small steps nor a thermostat). Both can be closed on the owner's word.

**Known, not done:** two bindings turning the same light at once can still send an older
queued brightness (read from the code, not reproduced); #106 invites a separate issue.

## 2027-01-02 — stable 0.7.0 released, Home Assistant 2027.1 (Claude Code)

**Owner's decisions (2027-01-02):** no further release candidate, go to stable
**0.7.0**; P1 Run A (stopping a real cover) is waived as a condition and stated as a
limitation. It was **not done** and stays open. `hardware_claim: none`.

**Released 2027-01-02** (owner's word): tag `v0.7.0` on `d759a5a`, marked latest. CI run
53313183764 and Devcontainer smoke 53313186563 on that commit: all green.

**Done:**

- `0.7.0-rc.9` became `0.7.0` in the manifest, CHANGELOG (with a summary since 0.6.1),
  both READMEs and guides. The waiver is in `AGENTS.md`, `CONTRIBUTING.md`,
  `docs/DEVELOPMENT.md`, `docs/HARDWARE_TEST.md`, `docs/MATTERJS_COMPATIBILITY.md`.
- `origin/main` merged in. Its code was already here (#84, the habluetooth cap); new is
  `actions/github-script` 9 and the reload record in `docs/HARDWARE_TEST.md`.
- Home Assistant 2027.1: see `docs/HA_2027_1_PLAN.md`. Core now has its own button and
  *Rotary* entities for the remotes. Ours for the standard button events start disabled
  and are diagnostic there, because an automation aimed at the device ran twice.
  Deprecated constants removed, `connectivity` added to the manifest.
- Found in core, not reported: its *Rotary* entity counts a turn again when the group
  is switched right after it (18 and 18 more, core's own handler run on the sequence
  recorded from a real wheel).

**Verified on this Mac:** full pytest (2891 passed, 5 skipped, 8 xfailed), node 141, ruff
lint; the suite without the lab on Home Assistant 2026.8.0 (1792), 2026.12.4 and
2027.1.0b0 (1796 each), all green. mypy is not installed here and was not run.

**Not verified:** a physical remote, lamp or cover; 2027.1 with the real core Matter
integration and our entities side by side; the panel in a browser on 2027.1; the final
2027.1.

**Later the same day:** `main` is on 0.7.0 (PR #107, merge commit `3073d28`). The *Rotary*
fault is reported as home-assistant/core issue 201163. Replies posted to #87, #89, #95, #96,
#97, #99, #100, #104, #105 and PRs #98, #103, #106. PRs #98 and #103 are closed (taken in).

**Remaining, each needs the owner's word:** close the issues done; PR #106 waits for its
author (offered: reduce it to the test, or we add the test with credit); brand, README and panel review by Codex in its own branch; then `docs/HA_2027_1_PLAN.md`.

## 2026-12-30 — 0.7.0-rc.9 prepared locally (Claude Code)

**Goal:** everything open on GitHub in one candidate (owner's request). The manifest
says `0.7.0-rc.9`. **Not tagged or released**, reporters not answered; each of
those needs the owner's word.

**Done**, each in its own commit:

- CI run 52832489171 on `d4569cb` (2026-12-31): everything passed except mypy, one error
  in the fixed saturation (#96), corrected since. mypy is not installed on this Mac and
  `tools/check.py` counted that as green; it now fails.
- 2027-01-02: `Switch.CurrentPosition` is attribute 1, the integration followed 0
  (NumberOfPositions), so the PR 98 subscriptions never reported anything. Checked in
  matter.js, the client library of Home Assistant and the Matter data model. An
  overflowed fast press (`MultiPressComplete(0)`) no longer swallows the next press.
  Both shown before and after in isolated Home Assistant 2026.12.0 with the stock
  Matter Server and a virtual wheel; not on a physical remote.
- CI run 53308313612 and Devcontainer smoke 53308316415 on `2341366`: all green.
- PR 103 (sidebar option, #104) and PR 98 (switch-position subscriptions) taken in.
- #99, #89, #87 (details in the next section).
- #100: a wheel channel without a rotation target. #96: fixed saturation. #95: the
  ramp direction `bounce` (brightness and colour temperature, never below 1 %), and a
  ramp direction for the wheel. #97: `on_*` values for a press that switches a light
  on (`turn_on.py`). All optional; a stored binding without them acts as before.
- `habluetooth` stays below 10 where the tests use `pytest-homeassistant-custom-component`
  (newest 0.13.375 does not work with 10). PR 102 is closed. Home Assistant 2026.12.4
  pins 7.2.1, 2027.1.0b0 pins 10.0.1, so the pre-release CI job has no cap.

**Verified:** pytest, node and ruff green. The full pytest suite also on Home
Assistant 2026.8.0, 2026.12.4 and 2027.1.0b0 (temporary environments on the Mac). Isolated Home Assistant 2026.12.0
(disposable Docker, virtual Matter wheel, Demo lights), once per event source: #100,
#96, #95 and #97 acted as described, the native form opens without a required target,
and the sidebar option hides the entry while the panel stays registered. The panel
form was looked at in `tools/panel_preview` (Czech, light, wide).

**Not verified:** a physical remote or lamp; the new fields through Home Assistant's
own `ha-selector` in a browser; GitHub CI for the two fixes of 2027-01-02;
Home Assistant 2026.12.3 with matter.js 1.6.2 (#77).

**Remaining:** green CI and the owner's yes for the pre-release; then replies to the
reporters (drafts for approval first). #89: ask @peter-simon for a trace. **P1 Run A
on hardware stays required before stable 0.7.0.**

**Git:** branch `stabilize/0.7.0-final`, pushed to `origin` on 2026-12-30 (owner's word).

## 2026-12-29 — handoff: Virtual Lab on macOS (Claude Code, Sonnet 5.6)

### Goal

Continue the Virtual Lab (committed locally 2026-12-30, not pushed) on the owner's Mac (M5 MacBook Air, 10
cores, 16 GB, macOS 27) and use the machine well. The owner wants a stronger
model in a new session to **audit this state and then carry on the work**. The
owner communicates in Czech.

### Done

- Read-only survey and three local runs. This section is the only file change.
- The emulator port has **not** been started or approved.

### Verified (2026-12-29, this Mac, repo `.venv` with CPython 3.14, Docker 29.10.2 linux/arm64, 10 CPUs, ~8 GB VM memory)

- `.venv/bin/python -m pytest -p no:cacheprovider -q -n 8 tests/lab
  tools/test_virtual_lab_*.py tools/test_lab_reset_checkpoint.py`:
  1121 passed, 1 failed, 2 skipped, 21 xfailed, 13 s.
- `.venv/bin/python tools/virtual_matter/run.py --resilience --out <dir>/e2e.json`
  (default event source): report `passed`, 55 s.
- `.venv/bin/python -m tools.virtual_matter.thread_matter --out-directory
  <dir>/thread` (no flags): report `passed`, `environment_removed: true`, 26 s.
- Output went to a session scratchpad and is **not kept**; rerun to inspect.
  Only the statuses above were read, not the per-phase evidence or logs.

### Audit and fixes (2026-12-29, later the same day, Claude Code)

- Restored four tests that `tools/lab_mutate.py --reference` names but this tree
  lacked (`tests/test_binding.py`, `test_coordinator.py`, `test_engine.py`), from
  `../_backup-rotation-trace-2026-12-09/tracked.patch`. That patch also holds
  two unrelated radio-preset tests and one panel-strings test
  (`test_shared_diagnostics_labels_describe_a_device`); not restored.
- `--reference` now refuses missing tests and a focused baseline that is not
  green (`tests/test_lab_mutate.py`). Current scores, and the reproduction of the
  documented ones on the old snapshot: `docs/AGENT_LAB_COVERAGE_MUTATION.md`.
- The safety audit failure below is fixed: the word was only in a docstring.
- Stored verdicts of the 100-seed ARM campaign match the documented count
  (74 E2490, 26 E2489, all `match`).
- **Firmware sandbox ported to macOS** (owner approved the downloads): linux/arm64
  container, no network, `~/dev/BILRESA-RESEARCH/heldout-lab-mac` (`STATUS.md`
  there). `heldout-lab` is byte-identical before and after. Of 206 comparable Windows
  logs, 202 are identical; the other 4 are the seed-411 batch and explained.
- Seed 411: a 0.35 s host-time limit per `emu_start` causes false
  `missing-return` when the host stalls (48/48 under forced freezes, 0/48 with the
  instruction limit alone, the default here).
- The reset probe stops at the same PORD read (`0x41024024`) as in Stage 7.
- **The tick is 1 ms, not the assumed 1/1024 s**: both images program SysTick
  LOAD 0x7CFF and the public SDK 2.0.2 states 32 MHz and 1000 Hz. Static evidence.
  **The lab default is now 1/1000 s** (plan step 1): `recording.py`, protocol
  playback, sweeps and both `tests/fixtures/virtual_lab/switch_*.json`. Playback now
  refuses a 1/1024 recording. Fuzz (700 seeds), experiments and the corpus give the
  same findings as before; the corpus files keep their recorded tick.
- Open: hardware observations do not settle the tick. LongPress came 716-722 ms
  after InitialPress (the model gives 700 ms at 1 ms, 684 ms at 1/1024 s), while
  500 ticks at the 25th percentile were 488 ms, which is 1/1024 s. Needs a measurement.
- Found on the way, older than this change and **not fixed**: both stored fuzz
  baselines already differ at `2adbccd` (plain: seed 18 gone; faults: seeds 151, 162,
  166), and `fuzz --v2 --metamorphic` without `--effects` stops with
  `KeyError('cover_tilt')`.
- 8,800 fresh sweep cases (2,204 E2489, 6,596 E2490) all matched the fast model.
  Six minutes of sustained load cost about a quarter of the throughput, probably
  heat. The run logs take 2.4 GB in `heldout-lab-mac/out`.
- **Chip start works in emulation (plan step 3)**: both original images go from reset
  through `main` to a running FreeRTOS scheduler with the CHIP, THREAD, BLE, APP and
  (E2490) rotaryServerTask tasks. 5 s of virtual time without an assert or a reset;
  repeated 1.5 s runs end in the same state hash; chip revisions 1-6 pass 0.4 s. The radio
  core runs its own original firmware, found inside both images at `0x1001F800`.
  Emulation only, `hardware_claim: none`. Not covered: boot loader, radio analogue part, instruction timing. The model and
  its list of hypotheses are outside the repo: `heldout-lab-mac/STATUS.md`,
  `tools_ro/soc.py`; run `sh soc.sh --ms 1500` there.
- **Live pins and sleep (plan step 4), with limits**: pin edge -> GPIO interrupt -> driver -> app
  tasks -> Switch event request runs in both original images. Agreement with the harness cases:
  E2489 47/47 with the main core kept awake, 39/47 sleeping; E2490 48/53 and 46/53. So the
  step's goal (all cases) is met for E2489 awake only. Causes and tables are in step 4 of
  `docs/VIRTUAL_LAB_FIDELITY.cs.md`; the sleep differences were not proven case by case.
  - Emulated finding: a second notch whose last edge lands in a narrow band around the end
    of the 500 ms window is lost (Complete reports 1, not 2), awake and sleeping.
  - Emulated finding: the first notch after idle counts in light sleep. Out of deep sleep a fast
    turn loses 2 of 10 notches at an assumed 3 ms wake-up (4 ms edges) and at 8 ms (edges up
    to 10 ms). The real wake-up time is unknown, so this is a question for a measurement.
  - A press released in the last 20 ms sample before the long-press limit gives LongRelease
    without LongPress, as the tests already record. The integration then emits only `release`.
  - Two gaps in the lab model were fixed on the way: battery scaling (it had blocked all events
    after 2.07 s) and the oscillator measurement (the chip had never slept before).
  - No integration code changed. Only documents changed in the repo; the lab tests
    pass afterwards (1122 passed, 2 skipped, 21 xfailed). The full test suite was not rerun.
- **Direct receiver on the Mac, without HA (2026-12-30, owner approved)**: outside the repo in
  `~/dev/BILRESA-RESEARCH/bilresa-prijimac` (`README.md` there), installed as
  `~/Applications/BILRESA Přijímač.app`. A native SwiftUI app around a Matter.js 0.18.2 controller that
  pairs as one more fabric and records Switch events with receive and device time. It draws both remotes
  to IKEA's dimensions and moves them with the events.
  - Verified: the bundled receiver against a virtual wheel in an isolated Docker network, the core unit
    tests, and the window with made-up data (light, dark, empty, blocked network, failed pairing).
  - **A real scroll wheel is paired since 2026-12-30 18:08** (firmware `1.9.15`, paired by the owner). The first
    session recorded 105 Switch events on endpoints 1, 2, 4 and 5 with receive and device time. This is raw
    data only: no measurement was designed or evaluated, `hardware_claim` stays `none`, P1 Run A stays open.
    The dual button is not paired. Earlier attempts failed while macOS blocked the local network (EHOSTUNREACH).
  - To follow it without the screen, read `~/Library/Application Support/BILRESA Přijímač/`: `stav.json` is the
    present state, `zaznamy/*.jsonl` every step and event. Do not read or copy `matter/` (pairing keys).
  - First measurements (scripts in the app's `mereni/`, interim, one wheel): after 11.5 and 12.9 min of rest all three
    movements of each trial arrived, the first not later than the others. 18 small movements gave 14 counts of 1 and
    4 of 2. The owner reports that the wheel often counts without a felt click, so clicks are not ground truth; one
    movement felt as two clicks was reported as 1, another as 4, both unexplained. Later notches of a gesture are
    reported on a 0.5 s grid, so their own time is unknown.
    Full turns against a mark: three at about 4 s each gave 18, 18 and 17 + 1 counts (54), so 18 per turn (20 degrees);
    one at about 11 s gave 17. A gesture never exceeds 18, so only the third turn is free of that limit. Then
    three slow turns gave 18, 14 and 16 (48 of 54). With the first slow one: the turn made in a single gesture lost
    nothing, the three split into 8-10 gestures lost 1, 4 and 2. Event numbers have no gaps, so nothing was lost on the
    way to the Mac. **Open:** the turns were judged by hand against a mark, one wheel, one direction, no video. The lab's
    loss bands are under 1 ms wide, far too narrow to explain this many, so the cause is unknown.
    Left turns: three fast gave 17, 18, 18 with three event numbers (66228-66230) missing right after the 17, which fits
    one undelivered single-notch gesture but is not proven (the app skipped non-Switch events then; it records them and
    every number gap now). Three slow left turns made in steps with pauses gave 18, 18 and 18 in 12 gestures, so splitting
    alone does not lose notches. Three steady slow left turns gave
    17, 19 and 18 (54, 8 gestures, no gap), so the mark is good to about one notch per turn. Repeating
    the slow right series gave 16, 18 and 16 (50 of 54, no number gap); both 16s were one unbroken gesture, so the loss
    is not tied to gesture ends. Slow turns in total: right 115 of 126 (7 turns), left 108 of 108 (6 turns); fast: right
    54 of 54, left 53 of 54. **A right-only shortfall was reproduced once, cause unknown.** Limits: one wheel, one
    person, turns judged by hand against a mark, no video, so a hand effect (regrip, slipping back) is not excluded.
  - **Lab follow-up on the original E2490 firmware (24 runs, both directions).** If the wheel passes one sensor position
    in 1 ms or less, the firmware misses it, reads the next step as a step back and loses exactly two notches (2 of 4
    counted, split into two gestures); from 1.5 ms on it counts all 4
    (one phase against the 1 ms sampling tried). Right and left behave the same, so the firmware
    alone does not explain the right-only shortfall. It fits a detent that snaps over one position faster one way:
    **a hypothesis**, the real sensor timing was never measured. The real shortfalls (1, 0, 4, 2, 2, 0, 2) are mostly
    even, as this fault predicts, but the mark is only good to about one notch. The integration cannot recover these
    notches, the wheel sends nothing about them.
  - Public data checked: PR 8 (cassus, 180 gestures) and issue 70 (trace, already a fixture) give report timing but no
    physical angle, so they can validate the batching and not the loss. The owner wants no more manual measuring.
  - **Lab against the real wheel (2026-12-30, device clock of the receiver recordings).** 19 count sequences from 73 real
    gestures were turned on the original firmware: report order, counts and endpoint pattern match in 18. The 19th
    recording starts in mid-gesture (the subscription had just begun, event numbers missing), so its first two reports
    are absent. Median grid 500 ms in both. The counts were the input, so they prove nothing about lost notches.
    Not reproduced: the real wheel logs the next report about 60-70 ms after `InitialPress`, the lab after about 1 ms
    (probably the Matter and radio work the lab leaves out, not verified). Issue 70 (10 gestures, host receive time, no
    counts) shows the same report patterns; only its order was compared, by hand.
  - **C-open fixed in the engine (2026-12-30, committed locally, not pushed).** Changing the wheel group within 500 ms after a turn makes
    the firmware send the final `MultiPressComplete` on the *new* group. The lab had this as a suspected defect since
    2026-11-24; now the real wheel sent it too (events 65808-65822: turn on endpoint 7, `Complete` 18 on endpoint 1).
    `GestureEngine` counted per endpoint and emitted 18 extra notches. It now moves the open count of a node and
    direction to the endpoint that reports the rest (`_follow_group_change`, 10 s limit). The recordings give 626
    notches, as reported by the wheel (644 before).
    Checked: `tools/check.py --full` (pytest, node, mypy) and ruff 0.17.8 through `uvx` (not installed on this Mac): lint
    passes; format passes for all Python files and only wants the example code in `tests/lab/agentlab/ARM.md` and
    `README.md` changed, the same as at `2adbccd` (left alone; CI runs lint only). Fuzz 0:200 without faults: 19 seeds gone, none new.
    **Isolated Home Assistant 2026.12.0** (disposable Docker, stock Matter Server, virtual Matter wheel, Demo lights): the
    15 real reports with the wheel's own times, step 3, both lights at 50. Turn on group 3: 50 to 188. The light of
    group 1 then jumped to 188 with the code of `2adbccd` and stayed at 50 with the fix, on both event sources; a later
    turn of 5 on group 1 moved it 50 to 88. Not checked with a physical remote or a physical light.
    Known limit: if a completion is lost in an outage and another group is turned the same way within 10 s, that turn
    can lose notches (fuzz seed 27 with faults); a lost completion was never seen on hardware.
    Lab changes: the marker is gone, detection tests switch the fix off (`group_change_ignored`), notches are attributed
    to the endpoint that first reported them, two fixed corpus entries removed, both baselines updated.
  - **Issues #99, #89 and #87 (2026-12-30).** #99: a binding with no fades sends no `transition`. #89: an
    alternating hold that starts at its end turns around (lab: 64 of 1024 simulated holds sent nothing before, none
    after); the panel asks for a reload after an update, because the reporter's screenshot shows the 0.6.1 script
    running with rc.8. #87: "device" instead of "wheel" where a dual button shows the text. From the German files
    of #87 the "device" wording was taken; `Drehregler` (the dial entity), "up to this long" and the triple press
    of the wheel button stay, they match the English text. Not explained: #89 also reports the direction changing
    within one hold (never in the simulation, one light with 0 to 3 s of lag) and a hold taken as a click (the
    remote sends LongPress only after about 0.72 s). Ask the reporter for a trace. Not tried on real devices; the
    reload notice was tested in Node only, not in a browser.
  - Not checked: VoiceOver, keyboard-only use, resizing by hand. The owner starts the pairing in Apple Home.
  - The Mac's own Thread radio is not usable for this: Apple offers no app access, and the unofficial
    `pythreadradio` states it does not work on the N1 chip of the M5 MacBook Air. The Mac reaches
    Thread through the Apple border router (11 Matter devices resolve to that route).
- Review brief for Codex (read-only): `docs/VIRTUAL_LAB_REVIEW.cs.md`.
- Next, proposed and awaiting the owner: steps 2 and 5-7 of `docs/VIRTUAL_LAB_FIDELITY.cs.md`.
- Ruff and mypy are not installed on this Mac and were not run.

### Failed

- **Fixed, see above.** `tests/lab/test_audit.py::test_the_lab_requests_no_real_home_assistant_socket_or_clock_fixture`:
  the untracked `tests/lab/agentlab/firmware_observations.py` contains
  `subprocess`, which the lab safety audit forbids. Not fixed; decide whether
  the module or the exemption list is wrong.

### Remaining

1. **Done, see above.** Audit (requested by the owner): the uncommitted diff, the claims in
   `docs/VIRTUAL_LAB.md` against the code and evidence, the failing audit test.
2. **Done, see above.** Port the original-firmware sandbox. It lives outside the repo in
   `~/dev/BILRESA-RESEARCH/heldout-lab` (`BILRESA_ARM_LAB`, unset):
   `sandbox_run.py` is a Windows AppContainer + Job Object, `sb.py` calls
   `pyruntime/python.exe`, `.venv` is a Windows venv. Proposal, untested: a
   linux/arm64 container with no network, read-only inputs, one fresh write
   folder per run, memory/CPU/process limits. Read its `STATUS.md` first: keep
   the frozen models, tags and sealed evidence untouched.
3. **Done, see above** (six at a time is the best measured). Run several sandboxes in parallel. The Air is
   fanless and Docker has ~8 GB. The Neural Engine does not fit this workload
   (instruction emulation and network simulation).
4. Not run on macOS: Stage 7 outage runs, `--event-source core_matter_client`,
   `--negative`/`--sleepy`, `thread_bridge`, `thread_probe`, the Renode probe
   (`tools/lab_systick_probe.py`), image rebuilds, `tools/check.py`, lint, mypy,
   frontend tests.
5. P1 Run A (physical cover stop) stays open. Nothing here is hardware evidence.

Risks and gaps:

- The whole Virtual Lab is committed locally, not pushed, on `stabilize/0.7.0-final`, a stable
  stabilization branch, while `AGENTS.md` sends new features to the development
  line. Ask the owner before committing or moving it.
- The stage notes say results are recorded in `PROJECT_STATUS.md`, but this
  working tree's file had no Virtual Lab entry before this one.
- `bilresa-stage5-otbr:21e93b2` and `bilresa-stage6-endpoint:21e93b2` were built
  locally on 2026-12-29 around 21:05 by someone else (origin not established).
  Codex also works on this repo: keep one writer per working tree.

### Git / build / test

Branch `stabilize/0.7.0-final` at `2adbccd`. Before this entry: 20 modified
tracked files (lab code, lab docs, the `bilresa-agent-lab` skill) and 19
untracked entries (including `tools/virtual_matter/`, `docs/VIRTUAL_LAB*.md`,
`tests/fixtures/virtual_lab/`). Now also `PROJECT_STATUS.md`. Nothing committed
or pushed. Commands: see Verified and `tools/virtual_matter/README.md`.

## 2026-12-04 — maintainer decision: Gate D accepted

The maintainer accepted the evidence-based Gate D rule in the project
conversation on 2026-12-04. Firmware emulation, Agent Lab and isolated HA
evidence are sufficient where they reach the behaviour; physical checks
remain required for gaps they cannot close. This decision is not hardware
validation and does not waive P1 Run A before stable 0.7.0. P1 remains open;
the maintainer has no motorised blinds. A clearly labelled rc.8 pre-release
may be used to collect community hardware evidence, subject to a separate
release authorization. No merge, tag or release authorized by this decision.

CI #469 on `9399b3fdcfe61d7820ba7d08b31aa9c70b48aeb8`: eight successful
jobs, newest HA pre-release job skipped. This is software evidence only.
The replay Minor remains deferred. Earlier dated handoff entries below
retain their historical status; this decision supersedes their Gate D
proposal wording.

## Stable 0.7.0 work branch — 2026-12-04, hold adoption evidence follow-up

CodeRabbit review of `b16ca01`: a same-endpoint hold could leave its
node-level press evidence available to a second endpoint. Consume only
the matching node-level evidence when admitting a hold, retaining the
endpoint's start for release duration and preserving another endpoint's
newer press. Added regression tests for both endpoint orders and the
independent newer-press case. Isolated Python harness using the fetched
engine button logic: 2 expected failures and 13 passes before the fix;
15 passes after. Full repository suite and HA matrix left to CI (local
GitHub clone unavailable). Updated the handoff header; replay Minor
remains deferred. No hardware validation, Gate D or P1 status change.

## Stable 0.7.0 work branch — 2026-12-04, CodeRabbit follow-up (2 Major, 1 Minor)

Incremental review of `9a90eba`. Fixed: same-endpoint repeated hold after 10 s
no longer drops its release (admitted holds are tracked until release, initial
press or reset; late holds are still dropped); `channel_enabled` is tracked per
channel (`_enabledDirty`) like `_externalDirty`; CHANGELOG and HARDWARE_TEST.md
distinguish a late hold from a repeat of an accepted one. Not done on purpose:
the `tests/replay.py` Minor. Tests: `tests/test_engine.py` 55 passed, frontend
140 passed; both new tests failed before and pass after. Full matrix left to CI.
Hardware validation: none; Gate D and P1 unchanged.

## Stable 0.7.0 work branch — 2026-12-03, last rc.8 round (12 findings)

Codex review 6178350214 and CodeRabbit review 6178468733 of `15c7045`, 12 unique
findings, all justified. Hardware validation: none. Gate D stays an unaccepted
proposal; the cover-stop check (P1, Run A) stays required and undone (the
maintainer owns no motorised blinds).

| # | Cause | Fix | Test |
|---|---|---|---|
| 1 | A repeated cross-endpoint LongPress after 10 s was classed stale, so its release was dropped | A repeat of a key in `_cross_holds` returns at once; adoption pops the press | `test_a_repeated_cross_group_hold_keeps_its_release` (3 s, 15 s) |
| 2 | An unsupported command cancelled the owed stop | `_cover_accepts` (feature flags, available, axis) shared by the external and the binding's own path | `test_a_command_the_cover_cannot_run_keeps_the_owed_stop` |
| 3 | A ramp value queued by the rate limit outlived its hold | The pending tuple carries `ramp`; `_stop_ramp` drops it (other gestures' values stay) | `test_a_value_a_hold_left_waiting_goes_when_the_hold_is_released` and two more |
| 4 | `unknown`/`unavailable` counted as switched off | `_switch_blocks`: only an existing state that is not `off` blocks; a missing entity is "not configured"; no retry or wait | `test_only_a_switch_that_reports_off_lets_a_value_through` and four more |
| 5 | A queued value marked a newer scroll as served | Pending and queued rotations keep their origin epoch | `test_a_waiting_value_keeps_the_scroll_it_was_made_in`, `test_a_rotation_waiting_for_the_switch_keeps_its_scroll` |
| 6 | A reload failure after a confirmed save showed the old value | The draft keeps the confirmed values, a message says so (`settings_saved_refresh_failed`, EN/CS/DE) and the next save reloads first | three tests in `tests/panel_frontend.test.mjs` |
| 7 | The whole external map was written back | `_externalDirty` per channel; only those are laid over the latest server map | two tests in `tests/panel_frontend.test.mjs` |
| 8 | Focus lost on the disabled switch | The focused id is remembered and restored after the save unless focus moved | focus test in `tests/panel_frontend.test.mjs` |
| 9 | The panel ignored the end position in an alternating hold | `_cover_hold_direction` follows the runtime (at 100 close, at 0 open, a hold toward its end is No action) | parity test extended with positions None/0/50/100 |
| 10 | Replay took a volume baseline from a later report | Only a state report before the first non-state row counts | `test_volume_replay_ignores_a_report_that_comes_after_the_first_rotation` |
| 11 | A paused handler was not released on a failed assertion | Test body in `_releasing(fail_first)` | the test itself |
| 12 | HARDWARE_TEST.md said any newer command cancels | Same axis, valid, supported (matches CHANGELOG and runtime) | `tests/test_docs.py` |

Each new test failed on the old code and passes now. Validation (Python 3.14.10,
real runs): HA 2026.8 2706 passed, 3 skipped, 21 xfailed; HA 2026.10.4 2706
passed, 3 skipped, 21 xfailed; HA 2026.12 2708 passed, 1 skipped, 21 xfailed,
8 warnings; frontend 139 passed; `tests/lab` and replay inside those suites;
ruff check clean; mypy (CI-like) clean, 30 files; `git diff --check` clean.
`ruff format --check` flags only the two known Markdown files.
Docs: EN/CS `bindings.md` say a switch that updates late may cost a step.
Old threads: two outdated Codex threads resolved (fixed earlier); the Agent Lab
`fuzz.py` cover_tilt thread was handled in the previous round and is left to
the reviewer. Next action: read the incremental Codex and CodeRabbit reviews of
the final SHA; do not start another fix round.

## Stable 0.7.0 work branch — 2026-12-03, final rc.8 stabilization

CodeRabbit reviews 6177049697 (incremental, 11 Minor) and 6177616289 (full,
2 Major, 14 Minor, 1 Low) of `a140241`, merged by cause. Codex found nothing.
Hardware validation: none; nothing here was observed on a physical BILRESA.
Gate D stays an unaccepted proposal; the cover-stop check (P1, Run A) stays
required. The maintainer owns no motorised blinds: recorded only, P1 stays open.

| Cause | Fix | Test |
|---|---|---|
| AL: a queued value lost its gesture (`binding.py` pending command) | Pending command is `(…, mode, action)`; `_dispatch_call(action=)` reports it against the original gesture | `test_a_queued_value_is_reported_against_its_own_gesture` |
| AL: keeping/merging a value of another quantity depended on the interval edge | `_send_pending` sends an older value of another mode before the new one, inside or after the interval; same quantity still coalesces | `test_a_value_of_another_quantity_is_never_replaced`, `test_a_value_kept_through_a_timer_during_switch_off_is_sent_once` |
| AL: a completed `switch.turn_off` is not a switch that is off | After the blocking call the state is checked; still `on` → warn, stop ramp, drop pending, send nothing (no retry, no wait) | `test_a_switch_that_stays_on_after_turning_off_blocks_every_value` |
| Engine: an unrelated completion on another endpoint cleared a live press; a finished cross-endpoint press authorised another hold | `_node_press_started` keeps `(endpoint, start)`; a fallback hold uses the press up (`_cross_holds`); completions only clear their own endpoint | `tests/test_engine.py` (each completion event separately, unrelated completion, cross hold uses up its press) |
| Panel save: unsaved edits lost or stale fields kept | `_settingsDirty` per field; after a save only submitted-and-unchanged fields are cleared; after the refresh the draft is server state plus dirty fields | five tests in `tests/panel_frontend.test.mjs` with a revision-aware fake backend |
| Panel cover hold differed from runtime (Tilt label, unsupported direction, lost missing-target health) | Effective mode from the target (a button hold on a cover is always cover); direction from STOP plus OPEN/CLOSE; "No action" rows keep the target | `tests/test_panel_models.py`, `test_the_panel_describes_what_a_button_cover_hold_really_does` (compares with the real services) |
| `color(srgb … / a)` read as opaque | `luminance` reads the alpha after `/` or as 4th rgb component, also percentages; docs (EN/CS) say translucent colours are left alone | colour test in `tests/panel_frontend.test.mjs` |
| Agent Lab test could pass without the effect oracle | Test isolates a really tilted binding and requires the position oracles to hold (position coverage, not tilt) | `test_a_tilt_binding_is_judged_as_a_cover_position_by_the_effect_oracles` |
| Replay default 255 used as a volume | `initial_value` defaults to 255 only for brightness; volume uses the captured first report or needs 0..1 | `test_volume_replay_never_defaults_to_a_brightness` |
| Coverage ledger said OUT OF SCOPE for runtime features | Six entries now `LAB-01b/c/d (deferred)`, unit-test references kept; `channel_external` stays out of scope | `tests/lab` ledger test |
| Test robustness | Bounded start waits and `finally` release of paused handlers; controlled timers instead of 0.2–0.3 s sleeps; the timer is asserted armed, fired during the switch-off, value not sent early | `tests/test_binding.py` |
| Docs | `HARDWARE_TEST.md`: Gate D proposal note, Run A PASS / FAIL / INCONCLUSIVE, exact commit SHA in the record, maintainer has no blinds; CHANGELOG same-axis cancellation | `tests/test_docs.py` |

The engine fix resolved the seed-18 `no_stale_engine_state` fuzz finding; the
fuzz tests now use seeds 112 (known finding) and 113 (clean).
Not reproduced or not applicable: none rejected. Open: P1 Run A, hardware.
Known caveats unchanged: `ruff format --check` flags only
`tests/lab/agentlab/ARM.md` and `README.md`; the combined mypy/HA environment
is noisy (mypy is clean in the CI-like environment).
Next action: read the incremental Codex and CodeRabbit reviews of the final SHA.

## Stable 0.7.0 work branch — 2026-12-03, second review round (10 findings)

Codex review 6176066815 and CodeRabbit review 6176139732 of `7d791ad`.
Hardware validation: none; nothing here was observed on a physical BILRESA.
Gate D stays an unaccepted proposal; the cover-stop check stays required.

| # | Finding | Verdict and fix | Test |
|---|---|---|---|
| 1 | Queued AL turns lose their mode | Justified. Pending rotations and the pending value carry their `mode`; replay uses `_use_mode`; a value of another quantity is sent, not coalesced. | `test_turns_waiting_for_the_switch_off_keep_their_own_mode` (4 cases) |
| 2 | `_tracked` keeps an unsent value | Justified. `_cancel_pending_command` forgets the target. | `test_a_dropped_value_is_not_the_base_of_the_next_step` |
| 3 | Switch on again before the flush | Justified. The flush drops the value when the switch is on (bounded; the next turn switches it off again). | `test_a_value_is_not_sent_once_the_switch_is_on_again` |
| 4 | Imprecise order test | Justified. Exact `[138, 159]`. | `test_a_rate_limited_value_waits_for_the_switch_off_to_finish` |
| 5 | Node fallback admits a stale hold | Justified. A finished press (short_release, multi_press_complete, long_release) clears the node's press marker; only an unfinished press admits a hold on another endpoint. Limit: a lost InitialPress after an unfinished press on another endpoint cannot be told apart. | `test_a_finished_press_does_not_admit_a_hold_on_another_endpoint` |
| 6 | Reversed tilt end positions | Not justified. HA documents `current_tilt_position` as 0 closed, 100 open for every cover and exposes no inversion attribute (`cover/__init__.py`, 2026.8, 2026.10, 2026.12). No change. | existing tilt tests |
| 7 | Panel hold on a cover without STOP | Justified. Hold and release show "No action", like the runtime skip. | `test_a_button_hold_on_a_cover_that_cannot_stop_does_nothing` |
| 8 | RGB blue read as alpha | Justified. Alpha is only the 4th component or after `/`. | `a label the theme leaves unreadable...` |
| 9 | Refresh drops unsaved values | Justified. The draft stays (saved part plus unsaved part) during the refresh; fields edited meanwhile win. | `an edit made during the reload keeps the unsaved values...` |
| 10 | Changelog placement | Justified. Entries moved into rc.8 `### Fixed`. | none |

Older threads: the order test no longer depends on timing (exact values, real
timer); the lab effects campaign maps `cover_tilt` to `cover_position` and says
so, tilt is covered by the binding tests only.

Validation (Python 3.14.10): HA 2026.10.4 2476 passed, 3 skipped, 21 xfailed;
HA min 2476 passed, 3 skipped, 21 xfailed; HA 2026.12 2478 passed, 1 skipped,
21 xfailed; frontend 128 passed; ruff check and mypy clean. `ruff format
--check` still flags only `tests/lab/agentlab/ARM.md` and `README.md`.
Next action: read the incremental Codex and CodeRabbit reviews of the final SHA.

## Stable 0.7.0 work branch — 2026-12-03, CodeRabbit full-review fixes (14 findings)

Review 6173505229 on PR #93 (3 Major, 11 Minor) was checked finding by finding;
all 14 were justified. Each new test was confirmed to fail on the previous code
(except finding 9, which pins existing behaviour through the real path).

| # | Sev. | Cause | Fix | Regression test |
|---|------|-------|-----|-----------------|
| 1 | Major | The reconnect signal reaches the binding before HA's cover state reflects the movement, so a stale state dropped the owed STOP | `_cover_state_fresh` (cleared on reconnect, set by a state report of the target); a mismatching state ends the stop only when fresh | `test_a_reconnect_does_not_decide_...`, `test_a_report_after_a_reconnect_...` |
| 2 | Major | Any cover command cancelled the owed STOP, either axis | Cancelled only by a command on the same axis (lift/tilt), external and internal path | `test_an_external_command_replaces_...`, `test_a_command_of_the_binding_replaces_...` |
| 3 | Major | Effects fuzz generated `cover_tilt`, which the lab cover cannot judge (`KeyError`) | `_for_effects` judges it as `cover_position`; no tilt model added | `test_an_effects_campaign_never_judges_a_cover_tilt_binding` |
| 4 | Minor | Panel overwrote edits made while the saved settings reloaded | Edit made during `_refreshSnapshot` is merged over the refreshed state | `an edit made while the saved settings reload is not overwritten` |
| 5 | Minor | Contrast treated rgba as opaque | Translucent colours skip the automatic correction (backdrop unknown) | `a label the theme leaves unreadable...` (extended) |
| 6 | Minor | Button hold labels ignored `ramp_mode` | Label names the ramped quantity; cover/brightness unchanged | `test_a_button_ledger_says_what_its_hold_changes` |
| 7 | Minor | The rate-limit timer sent a queued value during the async switch-off | Flush waits for the switch-off, resumes after success, drops the value on failure; direct dispatch discards an older queued value | `test_a_rate_limited_value_waits_...`, `test_a_queued_value_is_dropped_...` |
| 8 | Minor | Wheel hold needed OPEN/CLOSE to use move-and-stop | Wheel steps via SET_POSITION when move-and-stop is unsupported; buttons keep requiring stop | extended `test_a_wheel_hold_moves_a_cover_that_can_stop` |
| 9 | Minor | Test called `_clear_owed_stop()` directly | Uses the real unsubscribe (listener and timer removed) | `test_unloading_the_binding_removes_...` |
| 10 | Minor | Replay returned empty runs for unsupported modes | `NotImplementedError` outside `REPLAY_MODES` (brightness, volume), documented in `tests/replay.py` | `test_a_capture_in_an_unsupported_mode_is_refused` |
| 11 | Minor | A stale `_press_started` of another endpoint beat a fresh cross-group press | A start older than the guard yields to the node's newest press | `test_an_old_press_start_does_not_override_a_new_group_change` (both directions) |
| 12 | Minor | An accepted hold left the stale marker, so its LongRelease was dropped | `_stale_holds.discard(key)` on an accepted hold | `test_an_accepted_hold_clears_the_stale_marker_of_its_endpoint` |
| 13 | Minor | Repairs read a missing `hold_action` as none | Uses `DEFAULT_HOLD_ACTION`, as runtime (no migration) | `test_only_targets_in_use_are_checked` (new case) |
| 14 | Minor | Gate D wording inconsistent | AGENTS.md, CONTRIBUTING.md, bilresa-agent-lab SKILL.md say proposed, not accepted | `tests/test_docs.py` |

Also: `CHANGELOG.md` `[Unreleased]` entry.

Validation on this working tree (Python 3.14.10, not hardware):

- `pytest -q`: pinned HA 2026.10.4: 2466 passed, 0 failed, 3 skipped,
  21 xfailed. Minimum HA (`pytest-homeassistant-custom-component==0.13.354`):
  2466 passed, 0 failed, 3 skipped, 21 xfailed. HA 2026.12: 2468 passed,
  0 failed, 1 skipped, 21 xfailed.
- `ruff check .`: pass. `ruff format --check` flags only the two known Markdown
  files (`tests/lab/agentlab/ARM.md`, `README.md`), unchanged. `mypy` in the clean
  venv: no issues. Frontend `node --test` (3 files): 126 passed.
- Not run: hassfest and the HACS validator (CI only; Docker not used locally),
  `tools/check.py` (its combined venv reports the known mypy noise).
- Hardware: none. The maintainer has no motorised blinds; the section I cover-stop
  check stays required and Gate D stays a proposal.
- Risks: finding 1 relies on a state report of the target arriving after a
  reconnect; if none arrives the owed stop is bounded by the watchdog.
- **Next action:** read CI and the reviews on the pushed head.

## Earlier: stable 0.7.0 work branch — 2026-12-03, CI regression fix

Branch `release/0.7.0-work`; PR #93 remains open; no tag or release exists.
Manifest `0.7.0-rc.8`; stored bindings are unchanged. Head `37edee11` failed
four tests plus a `RecursionError` and a lingering `_flush_pending_command`
timer in all three Python CI jobs.

Causes and fixes (`custom_components/ikea_bilresa/binding.py`,
`tests/test_binding.py`, `docs/DEVELOPMENT.md`, this file):

- **Production, cover stop:** Home Assistant starts `async_create_task` tasks
  eagerly, so a service that fails at once re-entered `_cover_stop_failed` before
  `_retry_owed_cover_stop` had marked the retry budget used: unbounded
  recursion. The budget is now spent before dispatch and restored only when
  `_call_entity` refuses the dispatch.
- **Production, Adaptive Lighting:** the same eager start let a failed
  `_switch_off_then_rotate` clear `_switch_off_task` before it was assigned,
  leaving a finished task recorded as waiting and blocking later rotation. The
  task is recorded only if still running and clears itself in `finally`. Unload
  now cancels it. A press, disconnect, unavailable target or unload now drops
  rotations still queued behind the switch (`_cancel_pending_command`), so an
  older value cannot re-light a light a press turned off (CodeRabbit minor).
- **Test bugs:** the budget test refused only the first dispatch although the
  movement retry is the second (now the first two); the ordering test did not
  set `_min_command_interval = 0.0` like its siblings, so rate limiting
  coalesced the second value into a timer (the lingering timer).
- **Docs:** `docs/DEVELOPMENT.md` Gate D is marked proposed / not accepted; the
  physical cover-stop check stays required for stable.
- Added tests: press discards rotations waiting for the switch; unload cancels
  the waiting task.

## Verified

Python 3.14.10 venvs, as in CI (not hardware):

- Pinned `requirements-test.txt` (HA 2026.10.4): `pytest -q --cov` 2438 passed,
  4 skipped, 21 xfailed. Minimum (`pytest-homeassistant-custom-component==0.13.354`):
  2439 passed, 3 skipped, 21 xfailed. HA 2026.12 (`pytest-homeassistant==2026.12.0`,
  `-p no:respx`): 2441 passed, 1 skipped, 21 xfailed.
- `mypy` in a venv with only mypy (as CI): no issues. `ruff check`: pass.
  `ruff format --check` (ruff 0.17.6) flags only `tests/lab/agentlab/ARM.md` and
  `tests/lab/agentlab/README.md` code blocks, unchanged by this work.
- Frontend `node --test` (3 files): 125 passed.
- No physical test was performed; no hardware delivery or actuation result is
  claimed.

## Remaining

- Verify CI and fresh Codex and CodeRabbit reviews on the pushed commit.
- **Stable 0.7.0 P1:** Run A in `docs/HARDWARE_TEST.md` section I remains
  required until the maintainer decides the Gate D proposal: observe a real
  Matter Server restart during a cover hold, with no competing command, and
  verify physical stopping. Run B is separate and optional. No physical result
  exists.
- The maintainer has not accepted the evidence-based Gate D proposal. Do not
  claim approval.
- The PR description still says the physical check is only recommended;
  maintainer correction remains needed.
- Issue #37 reply and the volunteer request are drafts only; do not post them.
- **Next action:** read CI and the review results for the pushed head.

## Maximum volume for wheel bindings — 2026-11-13

Local feature branch `feat/maximum-volume`, based on `origin/agent/panel-0.6.1`.
Adds `max_volume` (0–100%, default 100%) to the shared binding schema, native
create/reconfigure form and panel's More rotation settings in volume mode.
Wheel volume commands clamp to this ceiling; existing bindings retain 100%.
Other controls and button actions are not capped. No migration or Matter
protocol changes.

Files: `binding.py`, `binding_config.py`, `config_flow.py`, `const.py`,
`panel_schema.py`, `panel_strings.py`, panel JavaScript, EN/CS JSON strings,
`tests/test_binding.py`, `tests/test_config_flow.py`, `tests/test_panel_schema.py`,
`tests/panel_frontend.test.mjs`, EN/CS binding guides and `CHANGELOG.md`.

Validation: `PATH="$PWD/.venv/bin:$PATH" .venv/bin/python tools/check.py` passed:
1,073 Python tests, 103 Node tests, JSON, compile, JavaScript syntax, diff,
Ruff formatting/lint. Mypy reports only the two known baseline errors, no new
errors. Dependencies installed from `requirements-test.txt` in ignored `.venv`
with Python 3.14.8 / Home Assistant 2026.9.4. No CI run, live Home Assistant,
browser or physical BILRESA validation was performed; these need an external
instance or PR. Hardware status: unverified.

Review follow-up: `docs/HARDWARE_TEST.md` section C now has pending checks
for a configured ceiling (slow/fast scrolling, downward control and persistence),
the 100% default on existing/new bindings, and unaffected external volume
controls and volume-up/down button actions. Documentation-only change;
`git diff --check` passed. Runtime tests were not rerun because no code changed.
Physical checks remain unperformed; this prescribes validation, not a hardware
pass. No new runtime risks or assumptions.

Trace/replay review follow-up: verified that `binding.py`'s `trace_config()`
omitted the ceiling and `tests/replay.py` restored the default. The trace now
captures `max_volume` as a percentage and replay restores it, defaulting to 100%
for older captures. `tests/test_replay.py` records and replays a 40% ceiling and
asserts that the volume command remains 0.4.

Validation: `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_replay.py
 tests/test_trace.py` passed (23 tests). Full
`PATH="$PWD/.venv/bin:$PATH" .venv/bin/python tools/check.py` passed: 1,074 Python
and 103 Node tests, formatting, lint, JSON, compilation, syntax and diff checks;
mypy only the two known baseline errors. CodeRabbit CLI was not run because
`command -v coderabbit` found no installed executable. No live Home Assistant
or hardware validation was performed (no instance available); hardware remains
pending. Older captures retain the default because they contain no ceiling.
These review fixes are already in PR #73 at `cc3da2c`.

Assumption: this is a per-binding wheel limit, not a player-wide volume limit.

### PR #73 conflict resolution — 2026-11-19, Codex

Merged development tip `ec9d198` into the local `feat/maximum-volume` working
tree with `git merge --no-commit --no-ff FETCH_HEAD`. The sole conflict was
`CHANGELOG.md`: retained the maximum-volume Added entry alongside upstream's
Fixed and Changed entries. `binding.py` merged automatically; review against
the development tip confirms both the volume ceiling/trace support and the
upstream zero-range-limit fix remain. All other incoming files are upstream
changes, including the Lab tests and repository tooling. Updated this file with
the handoff. The maintainer authorized committing and pushing this merge to
`GnussonNet/ha-ikea-bilresa:feat/maximum-volume` for the existing PR #73.

Validation: `PATH="$PWD/.venv/bin:$PATH" .venv/bin/python tools/check.py`
passed JSON, compile, syntax, diff, Ruff format/lint, 103 frontend tests and
1,367 Python tests (2 skipped, 15 xfailed). Mypy reports only the two known
baseline errors. `node --check tools/agent_handoff.mjs && node --test
tests/agent_handoff.test.mjs` passed (12 tests). `git diff --cached --check`
reports three existing Markdown hard-break lines with trailing spaces in the
incoming `docs/architecture/ai-development-automation.md` (lines 3–5); these
upstream lines were preserved. `git diff FETCH_HEAD --check` passes for the
PR changes relative to the fetched development tip. No new regression test was needed for a
changelog-only manual resolution; the existing runtime and Lab tests ran.

Not run before publication: CI and fresh Codex/CodeRabbit reviews; these must
be checked on the updated PR. Not run: live Home Assistant/browser and physical hardware checks, because
no test instance or device is available in this session. Hardware remains
unverified; Lab results are simulated tests. No new runtime behavior was added
by the manual resolution. Assumption: merge upstream history rather than
rewrite the contributor's commits. Next action: check CI and fresh
Codex/CodeRabbit reviews on the updated PR before any merge. The maximum-volume
hardware checklist stays pending.

### PR #73 replay snapshot follow-up — 2026-11-19, Codex

Confirmed CodeRabbit's finding: `tests/replay.py` exposed only `brightness`, so
volume replay fell back to 50% and masked a wrong baseline at the ceiling.
Snapshots now expose `volume_level` for volume mode; brightness remains the
default. `tests/test_replay.py` adds two below-ceiling cases for the initial
level and a captured state report (10% plus one 3% step must send 13%). Both
failed before the fix with 40%, then passed after it.

Validation: `.venv/bin/python -m pytest -q -p no:cacheprovider
tests/test_replay.py -k volume_replay_uses_observed` reproduced both failures.
`PATH="$PWD/.venv/bin:$PATH" .venv/bin/python tools/check.py` then passed 1,369
Python tests (2 skipped, 15 xfailed) and 103 frontend tests; only formatting and
one line-length check failed. After `.venv/bin/ruff format tests/replay.py
tests/test_replay.py`, `PATH="$PWD/.venv/bin:$PATH" .venv/bin/python
tools/check.py --fast` passed all gates, with only the two known mypy errors.
The Python suite was not repeated after formatting only. `git diff --check`
passed. Changes are local and uncommitted. CI/review bots were not rerun because
these changes have not been pushed. No runtime or user-facing behavior changes;
no live Home Assistant or hardware test needed for this test-helper fix, and
the feature's hardware checks remain pending. Next action: commit and push this
follow-up to PR #73 when authorized, then check CI and reviews.

### PR #73 full review — 2026-11-19, Codex

Reviewed the full contributor diff against development tip `ec9d198`, including
the uncommitted replay fix, with an independent read-only review. Shared
validation, constants, selectors, serialization and translations follow the
surrounding code. Fixed one further edge case in `binding.py`: rounding a
40.06% ceiling could send 40.1%; the rounded payload is now capped too, without
changing tracking or duplicate suppression. Its regression failed before the
fix (0.401 instead of 0.4006). Final independent review: no findings.

Expanded `test_binding.py`, `test_config_flow.py`, `test_panel_api.py`,
`test_replay.py` and `panel_frontend.test.mjs` for fractional/zero/default limits,
repeat-at-limit suppression, uncapped volume button actions, invalid numeric
inputs, native create/reconfigure/copy defaults, panel save/response, selector
visibility/editing and older captures. Preserved the original light API case.
EN/CS binding guides, `CHANGELOG.md` and `HARDWARE_TEST.md` now explain/check
the existing above-ceiling clamp and zero ceiling; physical checks stay open.

Validation: `PATH="$PWD/.venv/bin:$PATH" .venv/bin/python tools/check.py --fast`
passed all gates (105 frontend tests; mypy only the two known baseline errors).
`.venv/bin/python -m pytest -q -p no:cacheprovider
--cov=custom_components/ikea_bilresa --cov-report=json:/tmp/pr73-coverage.json
--cov-report=term` passed: 1,396 tests, 2 skipped, 15 xfailed; coverage 87% overall
and 96% in `binding.py`. Coverage is not complete repository coverage; existing
gaps and expected failures remain. `node --check tools/agent_handoff.mjs &&
node --test tests/agent_handoff.test.mjs` passed (12 tests). `git diff --check`
passed. The full non-coverage gates also passed before the last API test case.

Changes remain local and uncommitted. CI run `44559149789` on published head
`5873509` is `action_required` (fork workflow approval), not a CI pass. No bot
review covers these local changes; Codex's required GitHub review remains
missing on the published head. Not run: live Home Assistant, real browser and
physical BILRESA checks (no instance/device available). No Matter or gesture
changes. Hardware remains unverified and bot approval cannot be guaranteed.
Next action: commit/push the reviewed follow-up when authorized, then have the
maintainer approve fork CI and obtain fresh reviews before merging PR #73.

### PR #73 volume state-report review — 2026-11-19, Codex

The contributor pushed `849079c`; PR #73 has that head and no merge conflict.
CodeRabbit's new findings concern above-ceiling reports hidden by echo/command
authority and rounded comparisons, rather than the already-fixed replay.
`binding.py` now rebases above-limit reports when tracking could suppress the
correction, while retaining recognized descending echoes below the ceiling.
Volume dispatch forces a correction when an above-limit baseline rounds equal
to the cap. Reports send no services; queued capped commands remain intact.
Other modes and Matter/gesture handling are unchanged.

`tests/test_binding.py` covers both authority windows/directions, small and
large external increases, fractional/zero comparisons, in-range echoes,
preserved queued corrections and delayed descending reports. Eight targeted
cases failed before the fix; two additional delayed-report cases exposed a
regression in the first draft and now pass. Final independent review found no
remaining defect. EN/CS guides, `CHANGELOG.md` and the pending hardware checklist
clarify corrections during active scrolling.

Validation: `PATH="$PWD/.venv/bin:$PATH" .venv/bin/python tools/check.py`
passed (1,413 Python tests, 2 skipped, 15 xfailed; 105 frontend tests; all static
gates; only the two known mypy errors). `.venv/bin/python -m pytest -q -p
no:cacheprovider tests/test_docs.py tests/test_version_consistency.py` passed
(79 tests). `git diff --check` passed. These corrections are local/uncommitted;
CI and fresh bot reviews have not run on them. Live Home Assistant and hardware
remain unverified (no instance/device available). A delayed or quantized report
above the cap may require another bounded correction on the next wheel input;
it never triggers one by itself. Next action: commit/push this follow-up to
PR #73, then complete maintainer-approved CI and fresh reviews before merging.

## Goal

- **Stable line:** `v0.7.0` is the latest stable release (2027-01-02), on `main`.
- **Development line:** branch `agent/panel-0.6.1` carries the redesigned panel, the binding editor, actions by kind of target, action sequences with the panel editor, one binding for several lights and everything on `main` up to the Issue #21 fix. It becomes **0.7.0**. The newest pre-release is `v0.7.0-rc.7` (2026-11-09; the tag is recorded in the next entry once it exists); the earlier candidates are `v0.7.0-rc.1` to `rc.6` and, on `main`, `v0.6.2-rc.1` and `rc.2`.
- **Nearest step:** the owner tries `v0.7.0-rc.7` in the owner's Home Assistant (2026.11, installed through the Marketplace, where HACS has moved) and reports what the panel, the action editor and the new actions do; the hardware checks stay open and postponed by the owner (tracker BILRESA-12, `docs/HARDWARE_TEST.md`).
- **Do not** install `0.6.2-rc.*` or `0.6.1` on the owner's instance: they have the old panel layout. Do not deploy, tag or release without the owner's explicit word.
- **Reading rule:** at the start of a session read this header and every section except `## Done`; `grep` `## Done` and `docs/archive/` for the item at hand (`AGENTS.md`).

## Done

- 2026-11-29, PR #83 third round verified and pushed (`lab/al03` to `lab/feature-catalog`). The round below was checked independently (the new tests fail on `a41d503`); the declined per-binding rate limit was then closed in `55494ca`: with several movers, a rate over one binding's limit but within the sum is `not_applicable`, never a pass. So 21 of 23 findings are fixed and 2 declined. The firmware README now states where the decoder data come from and that the MIT licence grants no rights to IKEA firmware (owner approved the text; not legally reviewed). All 6 corpus entries carry `sweep` notes older than the current oracles (never replayed; every stored violation still `violated_in_grid`). Checks on `55494ca` (Windows, local): `check.py --full` all gates ok, pytest 2213 passed, 1 skipped, 38 xfailed; fuzz 0:200 with and without `--faults`, `experiment run all`, `corpus replay` exit 0; no `custom_components/` change. **Not run:** Home Assistant, hardware. Open suspected defect worth a raw capture before `0.7.0`: `SUSPECTED_CURRENT_POSITION` (`tests/lab/known_issues.py`). **Single best next action:** the owner decides the merge of #83.
- 2026-11-29, third CodeRabbit round of PR #83 (review 6099566875, 23 comments), `lab/al03`, local only when written. Fixed 20: experiments record the class of each refuted expectation (`as_recorded` no longer true when a control fails) and the overflow control checks which gesture toggled; a sweep classes a check that applied nowhere `not_applicable` and refuses an empty grid; outages refuse selectors; `rotate` refuses a start before the previous rotation; fuzz option errors; `_mirror` skips non-AB `rotate#` groups; `arm_bridge` with `ops: null`; tick-0 plans are not electrically replayed; `lab_diff` compares endpoint and hold duration and does not count failed pairs as identical; `lab_coverage` validates `--baseline` and labels `fault probe (observed)`; `lab_mutate` skips nested logging calls and stops on an unrestorable slot; skill tests compile snippets and parse the coverage/mutation commands; FIFO boundary text (256 fit, the 257th is refused). Declined with docs: per-binding rate limit (calls carry no binding), per-site reach in `lab_mutate` (line coverage only), idle tick for v2 attribute reports (attribute 1 is ignored; changing the draw reshuffles v2 seeds). Stored corpus `sweep.classification` notes predate `not_applicable` and were left as they are (re-adding re-minimizes and changes digests). `check.py --full` green (2209 passed), fuzz 0:200 / `--faults`, `experiment run all`, `corpus replay` exit 0, baselines unchanged.
- 2026-11-28, the Agent Lab goes to review in pull request #83 (owner approved: one push, history kept). `lab/al03` is pushed to `lab/feature-catalog`; it contains the development line after pull request #91 (`2e438bb`). Entries below that say "local only" or "not pushed" describe the state when they were written. Checks on `af3185d` (Windows, local): `python tools/check.py --full` all gates ok, pytest 2165 passed, 1 skipped, 38 expected failures; a scan of every added line and commit message in the pushed range found no secret, private address, binary or firmware image. No file under `custom_components/` differs from the development line. **Not run:** Home Assistant, hardware. **Single best next action:** CI and review on #83; the merge is the owner's decision.
- 2026-11-28, fuzz baseline and PR #83 preparation, branch `lab/al03`, local only, nothing pushed, nothing posted. (1) `fuzz` no longer calls a finding `known` because its violated set matches a corpus entry: an injected different defect (engine counts never cleared at a completion) turned 25 of 40 v1 seeds into `no_stale_engine_state` findings, all `known` with exit 0. Each violating seed is now compared with `tests/lab/agentlab/baselines/<campaign>.json` (violated set + digest of the violated expectations' details; one file per option set and exact seed range); new, changed or gone seeds fail, `--update-baseline` accepts a run; baselines for v1 `0:200` with and without `--faults` committed; 200 seeds take 1.5-2 min as before. (2) `lab/feature-catalog` (PR #83, `d57d6ff`) merged into `lab/al03` with a merge commit, so pushing `lab/al03` there is a fast-forward; the 9 open review threads were checked: all real, fixed in the catalogue (see the coverage guard entry below); colour, colour temperature, cover and fan modes are now covered by a lab test. Drafts of the thread replies and of the new PR text are kept outside the repository, not posted. `tools/check.py --full`: pytest 2140 passed, 1 skipped, 38 xfailed in 9 min 21 s. **Not run:** GitHub CI, Home Assistant, hardware. **Single best next action:** the owner reviews the drafts and decides the push of `lab/al03` to `lab/feature-catalog`.
- 2026-11-28, consolidation step 1 and lab maintenance (owner approved local preparation), local only, nothing pushed. Branch `fix/dev-step1` (on the development line `ec9d198`): backport of PR #85 (issue #84) with its author, and a guard so an unusable number or thermostat range sends nothing (co-authored with the PR #71 author); `check.py` green there, 19 new tests fail without the fix; lab diff 206/206 identical (the lab does not exercise either fix). Branch `lab/al03`: tests marked `slow` (`check.py` skips them, `--full` before a PR; about 4.5 min against 9), `fuzz` and `experiment run` fail only on new results (`--strict` for the old behaviour), `lab_diff` shows side errors, reads v2 recordings and exits 3 for a side that cannot run the lab, documentation deduplicated; `check.py --full` 2119 passed, 38 xfailed. A backup of all refs and uncommitted worktree files is in the research folder outside the repository. Proposed (not decided): merge #85 and #76, one PR for `fix/dev-step1`, #73 and #86 into the development line, the lab through the reused PR #83 as a merge commit before `0.7.0-rc.8`, then the hardware checks and one release PR to `main`. **Not run:** GitHub CI, Home Assistant, hardware. **Single best next action:** the owner approves the order and the first pushes.
- 2026-11-28, repository audit and lab review (owner request; Zigbee work postponed, Z0 stopped without a result), `lab/al03`, local only; GitHub read only. Findings: #84 reproduced on `main` and on the development line, PR #85 fixes it and its code and test apply to the development line (separate backport); PR #71 fixes a real bug on `main`, the development line has the fix through #82 but dispatches on reversed or collapsed ranges; #37 latest comment not reproducible on rc.7 code (hypothesis: a stale panel script in the client); PR #73 works in the lab (cap 0 allowed; a stepped speaker can exceed the cap by about 1.7 points); PR #73 and #75 have not had the project's CI. Lab review: reliable for counting, attribution and version diffs, not a general regression net; `tools/check.py` takes about 8 minutes, most of it lab tests; landing needs the development line on `main` first or a PR into it, in four reviewable pieces; mutation and coverage tools stay out. The skill got the development cycle from issue to PR evidence (`49a3aad`). **Not run:** CI, Home Assistant, hardware. **Single best next action:** the owner decides on the proposed order (fix PRs first).
- 2026-11-28, skill validation (BILRESA-44), branch `lab/al03`, local: a new agent with only `.claude/skills/bilresa-agent-lab` and two tasks in a detached worktree (no project history). It judged a seeded one-line limit change (`count < multi_press_max`) unsafe with a targeted 18-impulse recording, `lab_diff` and the test suite, and answered a long-hold-duration question with predictions, a sweep and a hardware procedure, keeping the evidence classes apart. Its feedback went into the skill (`references/api-notes.md`, environment discovery, optional status file). **Not verified:** the skill with a different model or on another machine. **Single best next action:** the Zigbee research (Z0-Z3).
- 2026-11-28, AL-03 WP-F, **Agent Lab v1 frozen** (BILRESA-44), branch `lab/al03`, **local commit, not pushed, no PR; no change under `custom_components/`**: generator v2 extras from their own seed stream (gestures unchanged; `Options(extras=False)` gives the old recording): `Switch` attribute reports (`ep/59/1`, `1/59/0` priming, battery), a new `availability` op (target drops out and comes back; the lab's core skips calls to an unavailable entity, history `skipped_unavailable`; effect oracles treat a drop-out as an outside change, `--effects` removes it), hold ramps on light bindings, with faults a `malformed` count fault (0, -1, 300, absent; a lab model, labelled so); `no_stale_engine_state` also judges press starts (the fast-press flag is not judged: it expires after 2 s by design); reports carry `diagnostics` (counters, activity feed) outside the digest; `tools/lab_mutate.py` judges by `FUZZ_INVARIANTS`, adds fault, effect and relation checks (`--v1f --v2f --v2e --meta`) and diagnostics to the trace. **Numbers** (same 120-mutant sample, seed 0): lab score 0.375 -> **0.492** (reached 0.529 -> 0.634); engine 0.575 -> 0.600, binding 0.325 -> 0.400, coordinator 0.225 -> 0.475; lab-only kills 4 -> 11; unit score 0.642 unchanged. Coverage (v1 0:200 + v2 0:300 + corpus + experiments): 72.0 % -> 75.8 % reached, 76.4 % -> 80.5 % in lab scope (binding 78.3 -> 84.6 %, coordinator 61.8 -> 68.1 %). Survivors by reason and what the frozen lab still does not judge: `docs/AGENT_LAB_COVERAGE_MUTATION.md`. **Campaigns** v1 0:200, v2 0:300 and `--effects` (both with relations): same C-open seeds (17+1 / 39 / 39), `press_supported` 17/19 (two v2 seeds now not applicable through a drop-out); relations: no violation (the WP-B `mirror` seed 188 under `--effects` no longer violates); **new class** `no_stale_engine_state` alone (v1 18, 112; v2 161, 199): an E2490 centre press whose InitialPress and release land on different channels' endpoints (group contact moved, the firmware model re-reads the endpoint per request, as in C-open) leaves a press start keyed by endpoint; low impact, firmware-model dependent, corpus `no_stale_engine_state-00cb3855`; the WP-B entry `press_supported-65819870` (group hold, then centre press) shows it too and is now `no_stale_engine_state+press_supported-2b40ae99` (re-swept). Other corpus digests refreshed (same violated sets). Observation: `observe_position` is unreachable by faithful reports while `ATTR_SWITCH_CURRENT_POSITION` is 0 (`known_issues.SUSPECTED_CURRENT_POSITION`). **Validation:** `python tools/check.py`: json, compile, syntax, format, lint, mypy (2 known), node 102 passed, pytest **2109 passed, 1 skipped, 38 xfailed**. **Not run:** CI, Home Assistant, hardware.- 2026-11-27, AL-03 WP-B (effect oracles, BILRESA-44), branch `lab/al03`, **local commit, not pushed, no PR; no change under `custom_components/`**: `tests/lab/agentlab/oracles.py` with 9 effect oracles judged from the lab side only (`effect_in_range`, `effect_monotone`, `effect_net_movement` (linear reference only for linear, unaccelerated, unclamped, isolated, lag-free runs; tolerance batches x grain), `effect_attribution`, `press_supported`, `toggle_parity`, `ramp_stops_on_release`, `call_rate_bounded`, `multi_target_aligned`); each reports `not_applicable` with a reason, counted in the report (`judged`, outside the digest), the sweep and the fuzz summary; `FUZZ_INVARIANTS` (extended + effect) is what fuzz, minimize and the corpus judge by. `metamorphic.py` (`rename`, `shift`, `split`, `mirror`, `tick`; `fuzz --metamorphic`), `fuzz --effects` (v2 seeds without acceleration, perceptual curves, fades, echo delays, outside changes; a light's hold toggle becomes a ramp); `describe` lists both. Every oracle and relation has a passing, a not-applicable and a killed-mutant test (`tests/lab/test_agentlab_oracles.py`, monkeypatch only). Minimizer fix: v2 bindings with numeric fields crashed `drop_unused_setup`. Corpus: digests of the 3 entries refreshed (more expectations, same violated sets); new `press_supported-65819870` and `effect_net_movement+…-a030bc66`. **Campaign v2 0:300 (plain and `--effects`, with relations):** C-open 39 seeds (known, integration); `press_supported` 19 seeds (WP-A integration observation: `homeassistant.turn_on/off/toggle` on number, input_number and cover is a no-op, accepted via `gesture_verbs.py:161-187`); v1 0:300 seed 150: `effect_net_movement` shows the C-open effect on the light (14 notches applied for 5 completed on that channel); `mirror` seed 188 (`--effects`): C-open stale credit on another channel. Every other relation held; the violations met on the way were oracle or relation bugs and are fixed (fast-response attribution, coalesced sends of both directions, stored field names, unlit colour start, clamp at rest, several bindings on one target, a press after the rotation, spread shorter than the resync window). Applicability in plain v2 is low for `effect_net_movement` (2/300), `multi_target_aligned` (3/300), `ramp_stops_on_release` (0/300); with `--effects` 22, 4, 12. **Validation:** `python tools/check.py`: format, lint, mypy (2 known), node 102 passed, pytest **2091 passed, 1 skipped, 38 xfailed**. **Not run:** CI, Home Assistant, hardware.

- 2026-11-25, AL-03 WP-A (Agent Lab v1 completion, BILRESA-44), branch `lab/al03` on top of `lab/al02a`, **local commit, not pushed, no PR; no change under `custom_components/`**: virtual targets for all 8 scroll modes in `tests/lab/targets.py` (light with brightness / colour temperature incl. mireds / hs / rgb, light group with members, cover with travel, fan with speeds, media player with volume steps and up/down, climate with hvac mode, number and input_number) that treat service data as Home Assistant core 2026.9 does (clamp, refuse, convert, drop; `homeassistant.turn_on/off` on a cover or number is a no-op as in core); the service spy allows exactly their services; recording `bilresa-lab-run/2` (written only when needed, v1 recordings and digests unchanged) with cover/fan kinds, target options, `external_change` and `attribute` ops; `LabSession.external_change` / `attribute`; generator v2 (`Options(version=2)`, `fuzz --v2`, own seed namespace; v1 seeds pinned unchanged by hash) with all modes, several wheels and pairs, multi-light bindings stored as `validate_binding_data` normalizes them, echo delays and outside changes; sweep class `violated_robust` renamed `violated_in_grid` (code, tests, corpus, README, this file; it never meant robustness). 240 v2 seeds: no lab refusal, no rejected service call; the only invariant finding is the known C-open. Observations for the owner (not fixed): a wheel or button press with `toggle`/`on`/`off` on a `number`/`input_number` target, or `on`/`off` on a cover, passes `binding_errors` (`gesture_verbs._SWITCHABLE_BEFORE`) but is a no-op in core (`homeassistant.turn_*` "does not support entities"); `color_temp`/`color` modes send kelvin/hs to lights without that colour mode (core converts or drops it). Effect oracles are WP-B. **Validation (Windows, `.venv`):** `python tools/check.py`: json, compile, syntax, format, lint, mypy (2 known, 0 unknown), node 102 passed, pytest **2040 passed, 1 skipped, 38 xfailed**. **Not run:** CI, Home Assistant, hardware.
- 2026-11-25, AL-02a (BILRESA-44), branch `lab/al02a` on top of `lab/fw-models-v2`, **local commits, not pushed, no PR; no change under `custom_components/`**: `tests/lab/agentlab/fuzz.py` (seeded generator and campaign), `minimize.py` (deterministic shrinker), `corpus.py` + `corpus/` (minimized repros with signature, sweep class, `lab_model_needs`), four new invariants (`notch_conservation_by_channel`, `completion_conservation`, `hold_pairing`, `no_rejected_intent`), CLI `fuzz | minimize | corpus`, and the ARM bridge (`arm_bridge.py`, `ARM.md`; commit `b5266d3`) that converts any recording to scenarios for the original-firmware emulation (outside the repository, sandboxed) and compares it with the lab model. **Results:** 200 fault-free seeds: one finding class, the group switch inside an open rotation batch (C-open; with models v2 a group-contact HOLD triggers it as well as a click); the minimal repro needs no binding and no target, so the mis-accounting is in the coordinator/GestureEngine. 200 seeds with lab faults: further classes, all depending on lab delivery assumptions (duplicate, drop, outage); an event sent while the link is down is lost by the lab by construction and is not stored. Completion and hold conservation hold on fault-free runs. ARM bridge: 8 experiment recordings and 30 random ones matched the emulation (E2489 22, E2490 29, 3 unsupported, 0 mismatch); the comparison is sensitive (rule mutants are detected). **Opportunities report** (kept outside the repository): most advanced control already ships; long-hold tiers, flick and instant feedback need only HA automations; integration gaps independent of firmware are listed with file:line. **Hypotheses not acted on:** E2490 active groups following live Matter subscriptions. **Validation:** `python tools/check.py`: pytest 2017 passed, 1 skipped, 38 xfailed; mypy 2 known. **Not run:** CI, Home Assistant, hardware. **Single best next action:** owner decision whether to fix the group-switch credit (key the scroll credit by direction role), which needs hardware confirmation of the firmware behaviour first.
- 2026-11-24, held-out verification against the original ARM firmware emulation and firmware models v2 (BILRESA-44), branch `lab/fw-models-v2` (commit `1dd9e91`, on top of AL-01f `a9d8b11`), **local, not pushed, no PR; no change under `custom_components/`**. Method: the models of `a9d8b11` were frozen (tag `lab-models-frozen-2026-11-24`); 932 new inputs (held-out set 1: 492 E2489, 440 E2490, seeded random plus targeted) ran through the unmodified phase-4/5 emulation harness in an isolated research environment outside the repository (Unicorn 2.1.4, pinned wheels, Windows AppContainer + Job Object instead of seccomp, verified by probes; the original F4/F5 results reproduce exactly there). **Result for the frozen models:** 360/492 and 339/437 matched; every match was a case the model did not flag as extrapolated; the mismatches were attributed (not replayed) to: hold after click (a press started inside an open multi-press window is never a long press; it counts as the next click on release), the long-hold stage packets 6-10 (internal only; Matter sees LongRelease for 7/9 and nothing for 6/8/10), the E2490 selector/active-group rules (endpoint from the row whose id equals the selector, else row 0; events dropped only when no group is active; group contact changes the group on any gesture) and E2490 indicator order. **Models v2** implement these rules; the old 47 + 53 cases and mutants still pass; set 1 and the experiments are now training fixtures (`fixtures/e2489_set1.json`, `e2490_set1.json`). **Sealed set 2** (330 E2489 + 310 E2490, new seeds, generated blind to the patch, patch written blind to the set, sealed by hash before any run, pre-registered decision rule) ran once: **640/640 matched** on events, internal packets, indicator calls, button packets and host selectors; every rule mutant fails it (7-120 cases each). **Limits:** this is agreement with the emulated original code under the research harness' conventions (host-supplied scheduling, tick units, stubs), not with hardware; the tick length in seconds is still UNKNOWN; FIFO above 256 pairs, holds above 65535 passes and E2489 descriptor id 1 are UNKNOWN; selector/subscription behaviour (active groups follow live Matter subscriptions, recomputed about 1 s after a change; with no subscriber E2490 wheel input is discarded at the source) is static-analysis only (LIKELY) and **no change to the production integration is made on it**; hardware tests to confirm are listed in the research report. **Validation:** `python tools/check.py` on `1dd9e91`: pytest 1988 passed, 1 skipped, 38 xfailed. **Not run:** CI, Home Assistant, hardware. **Single best next action:** owner decision on AL-02 (fuzz and minimize) and on the optional hardware checks (click+hold, very long hold, E2490 with no or partial subscription).
- 2026-11-24, AL-01 a-e (BILRESA-44), branch `lab/agent-lab` on top of LAB-02c (`74a62ed`), **local commits, not pushed, no PR; depends on LAB-02a/b/c**: the headless BILRESA Agent Lab in `tests/lab/agentlab/` (README there) plus hardening of the harness in `tests/lab/`. No change under `custom_components/`. Commits: AL-01a `a154152` (harness hardening: fail-closed hass, issue-registry and device-link doubles, drift guard), AL-01b `d78ee82` (LabSession, recording `bilresa-lab-run/1`, devices, delivery model, report, CLI), AL-01c `765fa51` (sweep over tick length x tie order, classes held_everywhere / violated_in_grid / model_dependent), AL-01d `c0ed7d1` (experiment pack, 8 experiments with predictions written before the run), AL-01e `b796b55` (fixes from an independent Opus review: replay stops at the recorded `end_tick`, production timers bound the fast-forward, ticks capped at 600000, `start()` rolls back, stricter validation, `tick_basis` only `assumed`, network guard always installed, identity hashes the lab as well, unsettled runs report `unsettled`, events while the link is down are lost, CLI exit codes 5 budget and 6 unsettled). **Real production code, simulated devices and delivery:** every result is a simulation (`hardware_claim: none`, `physical_confirmation: none`); the tick length is only assumed (1/1024 s fits two hardware observations, proves neither). **Findings (robust against the assumptions tried, not confirmed on hardware):** C-open (2 impulses give 3 notches and a stale credit); reports lost in an outage leave a stale credit (next gesture 3 gives 2); a duplicated InitialPress doubles a 1-notch gesture; a duplicated MultiPressComplete toggles twice; the `fast` button response swallows a single press after an overflow (2 s timeout). Outage and duplicate are faults of the lab's delivery model; no device has been seen to do them. Refuted predictions, recorded as results: rotation across a centre press, a late own echo. Each defect has a strict xfail contract in `tests/lab/known_issues.py`. **Validation (Windows, `.venv`, `-p bilresa_windows_local`):** `python tools/check.py` on AL-01e: json, compile, syntax, format, lint, mypy (2 known, 0 unknown), node 102 passed, pytest **1944 passed, 1 skipped, 38 xfailed**. **Not run:** CI on GitHub, Home Assistant, a Matter Server, hardware, a mutation run over the agentlab package. UNKNOWN: tick length, real outage/duplicate behaviour of the transport, indicator optics. Whether the findings are defects of the integration is the owner's decision. **Gate-2 review (Opus, read-only) and its fixes (AL-01f):** a run with production timers still pending was reported as `violated` instead of `unsettled` (now `_quiescent` includes the scheduler); experiments ignored unsettled runs (now `all_predictions_met` needs them settled); fast-forward could stamp one tick late through float rounding (fixed, digest equals stepping); the tie order changed no run of any experiment, so the sweeps varied only the tick length (the sweep now reports `tie_order_exercised`, wording corrected); `rotation_across_centre_press` is marked as probably not exercising its branch; "pre-registered" is a convention in this repository, not evidence from git history. Not fixed: the black-box checks do not prove the causal mechanisms named in `known_issues.py`; the outage fault and a transport link-down are two separate switches kept in step by hand. Pytest now 1947 passed, 1 skipped, 38 xfailed. **Single best next action:** owner's decision on the held-out ARM verification (needs consent to install unicorn and capstone into an isolated venv), then fuzz/minimize (AL-02).
- 2026-11-24, LAB-02c (BILRESA-44), branch `lab/fw-e2490-oracle` on top of LAB-02b (`ae944c7`), **local commit, not pushed, no PR; it depends on LAB-02b (and through it on LAB-02a)**: the C-open evidence and a failing regression contract, `tests/lab/test_fw_e2490_engine_contract.py`, one new marker in `tests/lab/known_issues.py` (`SUSPECTED_CHANNEL_SWITCH_ACCOUNTING`) and a C-open section in `tests/lab/firmware/README.md`. No change under `custom_components/`; the production engine and the firmware expectations are untouched. **Finding:** the E2490 firmware counts a batch per direction and looks the endpoint up again at every request, so with the group changed while a batch is open it starts on one endpoint and ends on another (F5 case `C-open`: group change at tick 7 between the impulses at 6 and 10). The production `GestureEngine` keys its eager InitialPress credit by `(node, endpoint)`. Reproduced through the production coordinator with the stored `C-open` case and with an electrical variant (a group click completing at tick 120): 2 impulses give 3 notches, a stale credit of 1 stays on EP2, and the next clean gesture of 6 on EP2 (the stored `B-1-6`) gives 5. Two tests per scenario: one pins today's behaviour as evidence (it must be deleted when the engine is fixed), one is a strict expected failure that states what is expected (the count is conserved, nothing is left over). **Checked:** with the marker removed (`pytest --runxfail`) the two contract tests fail on the current engine with `assert 3 == 2`, the two evidence tests pass. The claim does not depend on the tick length: the rotation accounting uses neither a clock nor `event_number`/`timestamp`; it assumes the requests arrive one by one in order. Whether the engine behaviour is a defect or intended is the owner's decision; no hardware capture shows either. **Validation (Windows, `.venv`, `-p bilresa_windows_local`):** `python tools/check.py`: format, lint, mypy (2 known errors, 0 unknown), node (102 passed), pytest **1866 passed**, 1 skipped, **34 xfailed** (32 existing + 2 new strict contracts, one per scenario; the 33 seen once earlier was the same contract before it was split into two scenarios). **Not run:** CI on GitHub, anything on Home Assistant, hardware. **Single best next action:** the headless Agent Lab runner (AL-01), which will also carry this experiment as a scenario.
- 2026-11-24, LAB-02b (BILRESA-44), branch `lab/fw-e2490-oracle` on top of LAB-02a (`f0d3b02`), **local commit, not pushed, no PR; it depends on LAB-02a**: an offline firmware profile of the E2490 (scroll wheel, firmware 1.9.15) in `tests/lab/firmware/` (`e2490.py`, `oracle_e2490.py`, `extract_f5.py`, `fixtures/e2490_f5.json`, `fixtures/e2490_f5_decoder.json`, an E2490 section in `README.md`) and `tests/lab/test_fw_e2490_oracle.py`, `tests/lab/test_fw_e2490_model.py`. One shared file changed: `contracts.py` (a tick may be a `Fraction`; new `DriverRequest`). No change under `custom_components/`, no binary. The model turns electrical encoder levels, button levels and integer ticks into direction impulses, a FIFO, two direction batches (500-tick timers, cap 18), the group selector, the centre button, Switch event requests and indicator-driver requests; it imports nothing from the integration or from `e2489.py`. LED is only the documented driver calls (neutral names, optics UNKNOWN). No mechanical-detent calibration and no tick length. **Evidence:** all 53 F5 cases are reproduced (stored expectations plus the tick of every request and indicator call from the emulation's own logs, whose hashes are in the fixture); 30 regular scenarios are also reproduced as electrical inputs and a clock alone; the decoder state (accepted phase and the two direction counts) of 48 scenarios follows the RAM writes of the logs. **Independent review** (read-only Opus agent) found two decoder errors that every golden case missed (a counted step must clear the other direction's count; a diagonal step must leave the accepted phase alone): fixed, and guarded by the decoder fixture. **Extrapolations are flagged in the results**, not only here: requests carry `extrapolated=True` and the profile names the rule in `assumptions` (a centre press held after a click, a release exactly at the hold pass, a press in the closing pass, a centre request off group 1, the centre and the group contact in one pass, some indicator orders); no stored F5 case uses one. **Validation (Windows, `.venv`, `-p bilresa_windows_local`):** `python tools/check.py`: json, compile, syntax, diff, format (109 files), lint, mypy (2 known errors, 0 unknown), node (102 passed), pytest **1864 passed, 1 skipped, 32 xfailed** (the 32 are the existing expected failures; this commit adds none). **Mutation testing, as it really stands:** a source-level run over `e2490.py` (831 mutants, on the state before the last six gap tests and before the assumption flags) killed 755, left 76 alive and had 2 timeouts. The survivors were looked at by hand, not proven equivalent one by one: most are initial values, comparisons that an earlier branch makes equivalent, dataclass flags or a deleted assert; six were real gaps, for which tests were added and each checked to kill exactly its mutant, and four more for the new flags. The complete run was not repeated after that. **Not run:** CI on GitHub, anything on Home Assistant or a Matter Server. **Hardware: not tested;** this is a simulation, not a recording. UNKNOWN: the tick length in seconds, the mechanical detent, the indicator optics, a full FIFO (refused past 256 pairs), the RTOS order and wake-up phase, the value byte of a FIFO pair. Risk: the model was written against the F5 results, so it matches them by construction; its independence is from the production code, and the decoder rules rest on the RAM writes of the logs, not on the expectations. **Single best next action:** LAB-02c (the C-open contract against the production engine, on top of this commit), then the headless Agent Lab runner.
- 2026-11-23, LAB-02a (BILRESA-44), branch `lab/fw-e2489-oracle` from `origin/agent/panel-0.6.1` (`ec9d198`), local commit, **not pushed, no PR**: an offline firmware profile of the E2489 (firmware 1.9.15) in `tests/lab/firmware/` (`contracts.py`, `e2489.py`, `oracle.py`, `extract_f4.py`, `README.md`, `fixtures/e2489_f4.json`) and `tests/lab/test_fw_e2489_oracle.py`, `tests/lab/test_fw_e2489_model.py`; one line of `tests/lab/test_audit.py` (`glob` to `rglob`, so the lab audit also reads sub-packages). No change under `custom_components/`. The profile turns electrical button levels and integer ticks into internal packets and Switch event requests with its own scan state machine; it imports nothing from the integration (import scan and run-time check). Every request carries `evidence_kind` (`firmware_emulated`, never `recorded_raw`) and `extrapolated`. The fixture holds the 47 functional cases of research phase F4 (observable fields only, no instruction address, no binary), with the archive, source-file and canonical fixture hashes pinned in a test; it is a provisional precursor of Capture v2 (LAB-01), mapping in the README. PID `0x8001` is from the phase 1 report and confirmed by the owner. **Independent review** (read-only Opus agent, 2026-11-23) confirmed 47/47 against the original `vectors.json`, no over-fitting (20,000 random sequences against a second implementation), and found the gaps that this commit closes: audit blind spot, untested event ids, undocumented extrapolations, unpinned hashes, six boundary tests. **Validation (Windows, `.venv`, `-p bilresa_windows_local`):** `python tools/check.py`: json, compile, syntax, diff, format (104 files), lint, mypy (2 known errors, 0 unknown), node (102 passed), pytest **1506 passed, 1 skipped, 32 xfailed**; `tests/lab` alone: 433 passed, 1 skipped, 32 xfailed (172 new: 47 reproduce the emulation; the report's hold, window, overflow and two-button cases as literals; 9 hand-derived sequences outside the fixture, two of them labelled EXTRAPOLATION; 13 rule mutants that the golden cases must fail and 9 that the new sequences must fail; refusals for identity, input kind, malformed input and inconsistent time; determinism, stepping invariance, isolation). Source-level mutation of `e2489.py` and `contracts.py` (411 mutants): 374 killed; the 37 survivors are equivalent (dataclass flags, an unreachable `raise`, initial values, comparisons that an earlier branch makes equivalent). **Not run:** CI on GitHub, anything on Home Assistant or a Matter Server, E2490. **Hardware: not tested;** this is a simulation, not a recording. Limits: the tick length in seconds, the scan phase after a timer restart and the second limits of the descriptors (100/150) are UNKNOWN; a press held after a click in an open window, holds beyond 38 passes and counts beyond 4 are extrapolated (the first is flagged on the request). Risk: the model was written against the F4 results, so it matches them by construction; its independence is from the production code, not from the F4 data. **Single best next action:** LAB-02b (E2490) on top of this commit, then the headless Agent Lab runner.
- 2026-10-18: stable `v0.6.0`; layout A of the panel; `v0.6.1-rc.1` and `v0.6.1-rc.2` released and deployed (details in the archive).
- 2026-10-24: language fix (PR #10) and stable `v0.6.1` on `main`; the owner chose 0.7.0 for this branch.
- 2026-10-25 on `main`, by the owner and another agent: PR #13 repository professionalization, PR #14 Issue #9 fix, PR #15 `v0.6.2-rc.1`, PR #16 `short_release` port and disabled-channel fix, PR #18 `v0.6.2-rc.2`.
- 2026-10-25: `main` merged into this branch (`a303ea3`); `tests/test_version_consistency.py` and two `AGENTS.md` rules (`f94f0f3`); `0.7.0-rc.1` prepared (`9eadbdf`), tagged, published as a pre-release and deployed on the owner's instance after backup `e65e76e3` (Synology agent only, 1.15 GB, unprotected like the 2026-10-18 one). The instance had stable `0.6.1` loaded, not `0.6.1-rc.2` as noted before. Read back: manifest `0.7.0-rc.1`, entry `loaded`, 3 devices, no system-log entry from the integration.
- 2026-10-25: tracker in itsaplan, project `BILRESA`, initiative "0.7.0: redesigned panel on top of the 0.6.2 fixes": BILRESA-9 to 14, and the older BILRESA-1 to 8 (Reddit feedback audit, untouched). Keep issue states in step with this file; a Done needs recorded evidence.
- 2026-10-25: optional Buy Me a Coffee link (`d3f436e`, `.github/FUNDING.yml` is only on this branch until it reaches `main`); `.coderabbit.yaml` so CodeRabbit reviews every base branch, and the note on fork-run approval in `docs/DEVELOPMENT.md` (`5d1474d`, BILRESA-13).
- 2026-10-25: PR #11 (binding editor rework) read in full, checked, and reviewed by CI (owner-approved fork run `40157201995`), Devin and CodeRabbit. Integration branch `agent/pr11-integration`: merge `1ab4b1f`, the three review findings fixed with tests (`678675e`), Czech wording (`16d7fdf`, `02f25da`), README link to a community label tool (`4c5c499`, BILRESA-5), and the footer card (`2c91006`). CI run `40226247370` on `2c91006`: all 7 jobs success. The branch was then fast-forwarded into `agent/panel-0.6.1` and pushed; GitHub marked PR #11 as merged (merge commit `1ab4b1f`, author kept in the history). The Codex review of PR #11 failed once and then never finished, so the rule in `AGENTS.md` to wait for requested reviews was not fully met; recorded here and in BILRESA-14. Nothing was posted to the PR after the merge.
- 2026-10-25: `0.7.0-rc.2` released and deployed. Release commit `1e18bde` (`manifest.json`, `CHANGELOG.md` section and links, both READMEs' testing status, new open items in `docs/HARDWARE_TEST.md` section H); GitHub CI run `40226815670` on it: all 7 jobs success. Tag `v0.7.0-rc.2` on `1e18bde` and a GitHub pre-release (`isPrerelease` true, not marked latest; the repository's latest release is still `v0.6.1`). Backup `8c49bc67` `pred-bilresa-0.7.0-rc.2-2026-10-25` on the Synology agent only (1.15 GB, no failed agents, unprotected like the earlier ones). HACS `update_information` and `download v0.7.0-rc.2`, restart. Read back: manifest `0.7.0-rc.2`, HACS `installed_version v0.7.0-rc.2`, entry `loaded`, overview contract 6, `matter_connected` true, 3 devices, no system-log entry from the integration; error log only the standard custom-integration warnings. Tracker: BILRESA-19 (Done), BILRESA-11 (Done), BILRESA-14 (In Progress). Not verified: the panel, the new editor, the link card and the Czech texts in a browser on the owner's instance; any hardware check.
- 2026-10-25: an audit found four items missing from the rc.2 changelog section and release notes (the support link and `FUNDING.yml`; the fix for internal keys in editor error messages; the concrete Czech wording; what left the channel card). They were added to `CHANGELOG.md` and to the GitHub release notes in a later docs commit; the tag was not moved, so `CHANGELOG.md` at the tag lacks those four items. Left out on purpose as not visible to users: `.coderabbit.yaml`, the fork-approval note in `docs/DEVELOPMENT.md`, the new `HARDWARE_TEST.md` items.
- 2026-10-25: from the owner's phone screenshot of rc.2: the page colour showed above the white header bar (the strip over the theme's inset was painted in the page colour and the notch clearance was added on top of the inset), and he wanted the link card kept but better. Fixed in `79cc154` (strip in the header's colour, only the missing clearance added) and `38ba26d` (outlined card, 32 px above it, round tinted icon, arrow out, hover, pressed and focus states, the words "opens in a new window" visible). Both seen only in the offline preview. `0.7.0-rc.3` was prepared on top (manifest, CHANGELOG section and links, READMEs, new `HARDWARE_TEST.md` items).
- 2026-10-25: `0.7.0-rc.3` released and deployed. Release commit `42ad6c5`; GitHub CI run `40232050390` on it: all 7 jobs success. Tag `v0.7.0-rc.3` on `42ad6c5` and a GitHub pre-release (`isPrerelease` true, not marked latest; the repository's latest release is still `v0.6.1`); the notes were checked phrase by phrase against the CHANGELOG section. Backup `073e3415` `pred-bilresa-0.7.0-rc.3-2026-10-25` on the Synology agent only (1.15 GB, no failed agents, unprotected like the earlier ones). HACS `update_information` and `download v0.7.0-rc.3`, restart. Read back: manifest `0.7.0-rc.3`, HACS `installed_version v0.7.0-rc.3`, entry `loaded`, overview contract 6, `matter_connected` true, 3 devices, no system-log entry from the integration; error log only the standard custom-integration warnings. Not verified: the header on a phone, the card, the new editor and the Czech texts in a browser on the owner's instance; any hardware check.
- 2026-10-25: thank-you comment on PR #11 posted on the owner's go (https://github.com/Vituhlos/ha-ikea-bilresa/pull/11#issuecomment-6403023635), written by Claude and saying so; the sentence about the raw keys was corrected from the draft, because that fix was the author's.
- 2026-10-25, after rc.3, pushed to `agent/panel-0.6.1` (not released): the community-tool card moved into the device info row (`8b10f0c`); a compatibility table and a "connected, but no events" guide in both READMEs (`4784830`, BILRESA-4, BILRESA-6, BILRESA-15).
- 2026-10-25: BILRESA-2, step one, in **PR #19** (branch `feat/run-targets`, base `agent/panel-0.6.1`), merged with merge commit `711b3cc` after Devin's review was clear and CI was green (CodeRabbit hit its free review limit on the last commits; its findings were fixed). A press, double press, triple press or hold may target a `scene` or a `script` (`PRESS_TARGET_DOMAINS` now in `const.py`, shared by the panel and the native flow). A scene is run with `scene.turn_on` whatever the gesture asked for and "Turn target off" is refused for it (`scene_cannot_turn_off`); a script goes through the script domain with `toggle`, `turn_on` or `turn_off`. The ledger says "Run" for a scene, the live activity says "Run" too. Also fixed: a scene never activated reports `unknown` and used to be skipped, scene cycling included; a light or a switch reporting `unknown` is still skipped. Gates on `ec774cb`, all run locally: `ruff format --check custom_components tests tools` clean; `ruff check custom_components tests tools` clean; `.venv\Scripts\python.exe -m mypy custom_components/ikea_bilresa` only the 2 known errors; `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -p bilresa_windows_local` 553 passed; `node --test tests/panel_frontend.test.mjs tests/iconset_frontend.test.mjs` 57 passed. Devin and CodeRabbit findings (handoff file, activity label, README unknown rule, native form wording) were fixed; the finding about the native hold picker offering scenes with Ramp was left on purpose, because `ramp_requires_light` already refuses it with a message. **Not run, and why:** a real Home Assistant (the agent cannot sign in to the owner's instance, and the unit tests use stand-ins for `hass`); any hardware check (postponed by the owner, BILRESA-12); a script that is already running when its button is pressed (needs a real Home Assistant). Unit and CI results say nothing about the hardware. Single next action: the owner tries the scene and script targets on rc.4.
- 2026-10-25: `0.7.0-rc.4` released and deployed. Release commit `a28c384` (manifest, CHANGELOG section and links, both READMEs' testing status, `docs/HARDWARE_TEST.md` items); GitHub CI run `40238452952` on it: all 7 jobs success. Tag `v0.7.0-rc.4` on `a28c384` and a GitHub pre-release (`isPrerelease` true, not marked latest; the repository's latest release is still `v0.6.1`); the notes were checked bullet by bullet against the CHANGELOG section (8 of 8 present). Backup `8c136eb8` `pred-bilresa-0.7.0-rc.4-2026-10-25` on the Synology agent only (1.16 GB, no failed agents, unprotected like the earlier ones). HACS `update_information` and `download v0.7.0-rc.4`, restart. Read back: manifest `0.7.0-rc.4`, HACS `installed_version v0.7.0-rc.4`, entry `loaded`, overview contract 6, `matter_connected` true, 3 wheels listed, no system-log entry from the integration; error log only the standard custom-integration warnings. Not verified: scene and script targets, the card in the info row, the editor and the Czech texts in a browser on the owner's instance; any hardware check.
- 2026-10-25: BILRESA-21 (an action per gesture), in **PR #20** (branch `feat/gesture-actions`, base `agent/panel-0.6.1`; merged on 2026-10-29 after PR #25, with the conflicts in `CHANGELOG.md` and `PROJECT_STATUS.md` resolved by keeping both sides; not released). Owner's decisions: a script runs by default, one model for all gestures, hold gets a start and a release action (the release action is BILRESA-22, not done). In the code the model is one table, `gesture_actions.py`, used by the runtime, the validation and the ledger; the stored data stays flat and only gained optional fields beside the targets (`double_press_action`, `triple_press_action`, `hold_target_action`; a missing value toggles, so old bindings are unchanged and need no migration). Scene: toggle and on run it, off is refused on every gesture. Script: `script.toggle`, `script.turn_on` (with `variables`: `gesture`, `presses`, `channel`, `endpoint`, `device`) or `script.turn_off`. Checked in the Home Assistant docs through Context7: `script.turn_on` accepts `variables`, `script.toggle` cannot pass any, a scene has no off and its state is the last activation (`unknown` before). Panel: the choices are named after the target and Run is pre-selected for a script or a scene; seen in the offline preview in English and Czech, not in a real Home Assistant. The native form has the same selects. Review of PR #20 by Devin, Codex and CodeRabbit (all completed on `d78ca4c`) found six real points, fixed in the next commit: a script started by a Fast or Instant short press got an empty `device` (the early action has no wheel name; the binding now asks the coordinator for it); the new hold effect select was empty and blocked saving a new wheel binding; the native form left a new script on toggle, which cannot pass variables (an empty action on a new binding now means Run for a script or a scene, and toggle for anything else; an edited binding keeps what it has); the native error for a scene named the single press only; the short press in the native form still defaulted to toggle for a new script (it is now optional like the others); a copied binding would have run a script its source toggled (a copy now writes out what a missing action meant); the creation path had no test through the real submit (four added, one of them fails without the fill); the CHANGELOG did not name the two gestures without an action of their own; this entry mixed the verification levels. **Verification, by level.** Local (Windows stand-ins): `ruff format --check custom_components tests tools` clean; `ruff check custom_components tests tools` clean; `.venv\Scripts\python.exe -m mypy custom_components/ikea_bilresa` only the 2 known errors; `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -p bilresa_windows_local` 648 passed; `node --test tests/panel_frontend.test.mjs tests/iconset_frontend.test.mjs` 67 passed. CI: on `d78ca4c` six jobs passed (hassfest, HACS, ruff, mypy, unit tests, frontend; the pre-release-HA job was skipped); it is re-run on the fix commit and must be green before the merge. Real Home Assistant: **not run**, the agent cannot sign in to the owner's instance; the panel was seen only in the offline preview, English and Czech. Hardware: **not run**, postponed by the owner (BILRESA-12). Not known: what a script that is already running does when its button is pressed again (it follows its own `mode`; needs a real Home Assistant).
- 2026-10-29: new items on GitHub triaged into the tracker. Issue #21 (the Core event loop freezes for one to two minutes on Matter attribute updates; reporter diwaniec) is BILRESA-26; issue #22 (panel buttons unreadable when a theme sets the icon and the text colour to one colour; reporter tzitzaki) is BILRESA-27; issue #17 (a single press should allow any action, wanted for Sonos play/pause) is the same need as BILRESA-8 and is answered in part by scripts as targets; PR #23 (a short-release colour automation recipe in the READMEs, by amodig, agent-written, CI green, Devin and CodeRabbit comments addressed by the author) waits for the owner's decision and is not merged. Tracker items BILRESA-20 to 27 exist now; BILRESA-21 to 25 and 8 are the gesture-action work, BILRESA-26 and 27 the two reports.
- 2026-10-29: PR #24 (Issue #21, BILRESA-26) merged into `main` (merge commit `6176206`) at the owner's request, **with administrator rights**: `main` requires one approving review (`required_approving_review_count` 1, `enforce_admins` off) and the author's account cannot approve its own PR. CI green, Devin no issues, Codex no findings, CodeRabbit at its review limit. What changed: `matter_core.py` `CoreMatterEventSource` converted every node with `dataclasses.asdict` and walked every attribute of every node on each attribute update; the `CurrentPosition` paths are now found once per node and cached with the attribute table they came from and its length, and each update reads only those values from the live tables. Measured on synthetic data of the reported size (63 nodes, 15,089 attributes), on the developer's Windows machine: about 79 ms per update before, 0.4 ms after; for the report's 568 updates 45 s projected before, 0.14 s measured after; the reporter measured 94.8 s under a profiler on a Home Assistant VM, so the gain on a real install is not known. Six tests in `tests/test_matter_core.py`, three of which fail on the old code. Devin's review of the merge into this line pointed at the one change the cache cannot see (a table changed in place without changing its size, which swaps one position path for another); the paths are now also looked up again every 30 to 60 seconds, with two more tests, one of which fails without it. Codex then pointed out that a removed node's whole attribute table stayed in the cache until a later attribute update; the `node_removed` event now drops it at once (two more tests, one failing without it). Both changes are on this line only so far; `main` still has the version without them. Local on `main`: pytest 522 passed, node 47 passed, ruff clean, mypy the 2 known errors. Not released. **Not run:** a real Home Assistant with many Matter nodes (the freeze cannot be reproduced here); any hardware check. Single next action: the reporter or the owner tries a release candidate with this fix on an install with many Matter devices and a light fade.
- 2026-10-29: GitHub #22 (BILRESA-27), in a pull request from `feat/theme-accent-variables` to `agent/panel-0.6.1` (PR #25, merged on 2026-10-29; not released). A theme that sets `state-icon-color` and `text-primary-color` to one colour left the label of a primary button as bright as its fill. The panel now has `--bilresa-accent` (default `--state-icon-color`, then `#44739e`) and `--bilresa-on-accent` (default `--text-primary-color`, then `#fff`); the primary button's label uses the second. Nothing changes for a theme that does not set them. On this line the only control with a label on the accent fill is the primary button (the selected channel is now a row of dots with no label); a test fails for any rule that fills with the accent and writes on it without the new variable. README (English and Czech) and CHANGELOG say how to set the variables. **Local:** `ruff format --check custom_components tests tools` clean; `ruff check custom_components tests tools` clean; `.venv\Scripts\python.exe -m mypy custom_components/ikea_bilresa` only the 2 known errors; `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -p bilresa_windows_local` 555 passed (two new tests fail on the old CSS); `node --test tests/panel_frontend.test.mjs tests/iconset_frontend.test.mjs` 57 passed. **Offline preview:** the computed colours of the primary button with the default theme (white on `#44739e`), with icon and text colour equal (the bug: `rgb(250,250,250)` on the same), with `--bilresa-on-accent` set (dark label), and with `--bilresa-accent` set. **CI:** six jobs passed on `75b111a` (hassfest, HACS, ruff, mypy, unit tests, frontend; the pre-release-HA job is skipped). **Reviews:** Codex found nothing; Devin found that my Czech README edit had dropped the "Špatný kanál" troubleshooting bullet (a real mistake, restored in the next commit, and both lists now have the same four bullets in the same order); CodeRabbit hit its free review limit. **Real Home Assistant:** not run, the agent cannot sign in; the reporter's theme (visionOS) has not been tried. **Hardware:** not applicable. Not done: choosing the label colour by contrast when no variable is set (the reporter's optional idea; CSS has no widely supported way yet).
- 2026-10-29: PR #25 (theme variables, BILRESA-27) merged into `agent/panel-0.6.1` (merge commit `2fc0cbe`), then PR #20 (an action per gesture, BILRESA-21) after resolving its conflicts with it: `CHANGELOG.md` and `PROJECT_STATUS.md` both gained an entry at the same place in each branch, and both entries were kept. CI was green on both heads; Devin clean; CodeRabbit reviewed #20 and its points were fixed. Not released.
- 2026-10-29: README overhaul (English and Czech), in PR #26 from `docs/readme-overhaul` (it was stacked on the branches of PR #20 and PR #25 and was retargeted to `agent/panel-0.6.1` once both were merged), merged as `4656bf2` after green CI and a clean Devin review; not released. A review of the README against the code found the panel, the `number` (dial) and `switch` (button) entities and the smooth-dimming blueprint undocumented, the claim that the integration "never sends commands to devices" misleading (a binding calls Home Assistant services), a table of contents that missed sections, and a roadmap that stopped at 0.5. Added: a panel section, a dial and button entities section, a blueprint section with the import button, a rewritten feature list, diagram, roadmap and limitations, and a matching table of contents. The two languages have the same 29 headings at the same levels; every in-page link and file link resolves. **No screenshots**: the old ones under `docs/images/panel/` show the superseded layout and are not used; the owner decided not to make new ones. **Local, on the PR branch** (README-only, but run in full): `ruff format --check custom_components tests tools` clean; `ruff check custom_components tests tools` clean; `.venv\Scripts\python.exe -m mypy custom_components/ikea_bilresa` only the 2 known errors; `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -p bilresa_windows_local` 650 passed; `node --test tests/panel_frontend.test.mjs tests/iconset_frontend.test.mjs` 67 passed; a throwaway script that compares the two READMEs (29 headings at the same levels) and resolves every in-page and file link. **Not run, and why:** the panel descriptions against a real Home Assistant (the agent cannot sign in; they were checked against the panel's own strings and code); a read of the Czech text by a native speaker. **Hardware:** not applicable to a README. **Single next action:** the owner reads the Czech README and the panel section against his own Home Assistant; then the pull request is retargeted to `agent/panel-0.6.1` once PR #20 and PR #25 are merged.
- 2026-10-29: `main` merged into this line in PR #27 (branch `chore/merge-main-into-panel`): the Issue #21 fix (PR #24) with its tests, and `main`'s full `.github/FUNDING.yml`. Three files conflicted and were resolved: `FUNDING.yml` takes `main`'s file (the same `buy_me_a_coffee` user); `CHANGELOG.md` gets `main`'s *Fixed* entry in *Unreleased*; this file keeps its compact form, with the Issue #21 section's content in the PR #24 entry above. Devin's review found the one change the position-path cache could not see; the 30 to 60 second lookup was added (see the PR #24 entry). Local: pytest 660 passed, node 67 passed, ruff clean, mypy the 2 known errors. Not released. **Not run:** a real Home Assistant with many Matter nodes; any hardware check.
- 2026-10-29: documentation split (branch `docs/readme-restructure`): the README, which had grown to 639 lines, is now a short overview (about 115 lines: title, status, highlights, three-step quick start, what works with what, a table of the guides, community tools, contributing, licence) in `README.md` and `README.cs.md`, and the manual moved, unchanged apart from its links, into six guides per language under `docs/en/` and `docs/cs/` (getting started, the panel, control bindings, events and automations, troubleshooting, how it works with limits and roadmap). `docs/README.md` indexes the guides and the developer notes. `tests/test_docs.py` (30 tests) fails on a broken relative link or heading anchor in the READMEs, the index or the guides, on a guide present in one language only or structured differently in the other, on a README past 160 lines, on a README that does not point at every guide, and on a guide that does not link back and to its twin (its link pattern reads titles, angle brackets and one level of parentheses; Devin pointed out it did not); the link, anchor and structure checks were each shown to fail on a deliberately broken copy. `CONTRIBUTING.md` and `AGENTS.md` name the new places. The status block of the READMEs keeps the wording `tests/test_version_consistency.py` looks for. **Local:** `ruff format --check custom_components tests tools` clean; `ruff check custom_components tests tools` clean; `.venv\Scripts\python.exe -m mypy custom_components/ikea_bilresa` only the 2 known errors; `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -p bilresa_windows_local` 690 passed; `node --test tests/panel_frontend.test.mjs tests/iconset_frontend.test.mjs` 67 passed. **Not run, and why:** the guides read as a whole by a native Czech speaker; the panel and entity descriptions against a real Home Assistant (the agent cannot sign in; they were checked against the panel's own strings and code); there are still no screenshots (the owner decided against them). **Single next action:** the owner reads the README and the Czech guides on GitHub.
- 2026-10-29: the documents were made generic (same branch, PR #28). The owner's entity ids, device nicknames, NAS backup agent id and a local path were replaced by placeholders (`light.example`, `light.shelly_dimmer`, `light.matter_bulb`, "wheel A"/"wheel B") in the READMEs' guides, `PROJECT_STATUS.md`, `docs/` and one test fixture; the guides say an entity id comes from the device's name. `tests/test_docs.py` gained a per-document check that fails on an entity id outside a short allow-list of placeholders, services and file names, and on a Windows user path, a NAS agent id or an IPv4 address (shown to fail on a deliberately added id). **Local:** ruff format/check clean; mypy only the 2 known errors; pytest 728 passed; node 67 passed. **Git history still contains the old names**; removing them would need a history rewrite, which was not done. **Not run:** real Home Assistant, hardware.
- 2026-10-29: PR #29 (the short-release colour recipe by @amodig, moved from the closed PR #23 into the events-and-automations guide, English and Czech, authorship kept) merged. The smooth-dimming blueprint was removed in a following PR (`blueprints/` deleted, its section dropped from both guides, CHANGELOG *Removed*): the panel's control bindings do the same and more, and a blueprint already imported keeps working because Home Assistant stores its own copy. `main` (0.6.x) still has the file. Local: ruff clean, pytest 728 passed. Not run: real Home Assistant, hardware.
- 2026-10-29: `0.7.0-rc.5` released and deployed. Release commit `a201b93` (manifest, CHANGELOG section and links, both READMEs' testing status, the how-it-works guides, `docs/HARDWARE_TEST.md` items); GitHub CI run `40859710445` on it: all 7 jobs success. Tag `v0.7.0-rc.5` on `a201b93` and a GitHub pre-release (`isPrerelease` true, not marked latest; the latest release is still `v0.6.1`). Backup `f0e473c1` `pred-bilresa-0.7.0-rc.5-2026-10-29` on the Synology agent only (1.18 GB, no failed agents, 12 apps, database included, unprotected like the earlier ones). The first HACS `download` got a 502 from the Cloudflare tunnel (the instance was briefly unreachable after the backup) and installed nothing; after the instance answered again the second `download v0.7.0-rc.5` succeeded, then restart. Read back: diagnostics manifest `0.7.0-rc.5`, HACS `installed_version v0.7.0-rc.5`, entry `loaded`, overview contract 6, `matter_connected` true, 3 wheels listed, 8 bindings. The error log shows the standard custom-integration warning and, right after the restart, the dedicated WebSocket reconnecting for about 40 s while the Matter Server was still starting; it connected afterwards. Not verified: an action per gesture, script variables, the theme variables and the Issue #21 fix in use on the owner's instance; the panel and Czech texts in a browser; any hardware check. Tracker items BILRESA-26 and 27 wait for the reporters' feedback.
- 2026-10-29: BILRESA-35 (verbs by kind of target; layer 1 of BILRESA-8, GitHub #17), branch `feat/gesture-verbs`, not released. After owner decisions on 2026-10-29: two layers (verbs now, action sequences next), HA's action editor embedded in the panel with our own form as fallback (BILRESA-37), hold gets a release action (BILRESA-22), a run that arrives while one is running is queued; Switch Manager was evaluated and dropped (BILRESA-18). New `gesture_verbs.py` is the one table (domain, verb id, service, data, optional state), read by `gesture_actions.py`, validation, the panel (`schema.gesture_verbs`), the native form and the ledger. Media player (play / pause, next, previous, volume, mute / unmute), cover, lock (lock only), vacuum, valve (close, stop), siren (off), button, input button, automation (run), fan, select, input select, input number; unlock, siren on, valve open and alarm disarm are left out on purpose. Mute reads the player's `is_volume_muted` at press time and is skipped when it is not a boolean. Toggle, turn on and turn off still work on anything else, as before, except for scenes and the kinds that must not take them (lock, siren, valve). A never-pressed button is pressed. Panel warns for garage doors and gates. **Local:** `ruff format --check`, `ruff check` clean; mypy only the 2 known errors; pytest 925 passed; node 74 passed; mutation checks (mute inversion, lock allowed the switchable words) are caught. **Not run:** a real Home Assistant (the media player, mute, the warning), any hardware; some players ignore verbs they advertise. The service call is sent without waiting, so an unsupported verb is logged by Home Assistant and not shown as failed in the live activity. Next: BILRESA-36 (sequences, backend).
- 2026-11-06: compatibility watch (PR #41, branch `chore/compat-watch`): `tools/compat_watch.py` and `.github/workflows/compat-watch.yml` compare the newest stable Home Assistant Core, Matter Server app and matterjs-server with `.github/compat-baseline.json` (2026.11.0, 9.3.0, v1.5.5) every week and keep one issue "Compatibility watch" open while any is newer; pre-releases and older versions are ignored, ticking a checklist task does not notify again. It reports only. Tested with a stand-in for `gh`; the workflow itself has not run on GitHub and scheduled workflows run only from `main`, so it must be backported to `main` to take effect. Next: after checking a new version, update the baseline in the PR that records the result.
- 2026-11-06: CI and tests for Home Assistant 2026.11 (PR #40, branch `chore/ci-ha-2611`): the weekly pre-release job in `ci.yml` installs the new official test package `pytest-homeassistant` (the old `pytest-homeassistant-custom-component` is no longer published for 2026.11); `tests/ha_common.py` and `tests/ha_typing.py` hide the import moves between the two; the suite passes on 2026.9.4 (old package) and on 2026.11.0 (new package, `-p no:respx`): 953 passed each. Audit of 2026.11 and Matter Server 9.2.0/9.3.0 is in `docs/MATTERJS_COMPATIBILITY.md`: from sources and tests only, not run on a real instance. Open: the real-instance checks, `async_entity_id_changed` before 2027.11, the HACS built-in Marketplace. The pre-release job runs only from `main`; backport pending. Reproduce: in a separate venv (not the project one, whose `requirements-test.txt` pins Home Assistant 2026.9.4) run `pip install --pre pytest-homeassistant`, which brings the matching Home Assistant, then `python -m pytest -q -p no:respx` (on Windows with the stand-ins of docs/DEVELOPMENT.md on `PYTHONPATH`); this is what the pre-release job of `ci.yml` does.
- 2026-11-01: BILRESA-36 (action sequences, backend; layer 2 of BILRESA-8), branch `feat/gesture-sequences`, not released. A gesture set to *run* (`click_action`, `double_press_action`, `triple_press_action`, `hold_action` = `run`) runs the list of actions stored in `click_sequence`, `double_press_sequence`, `triple_press_sequence` or `hold_sequence`, in the format of an automation's actions. Checked with `cv.SCRIPT_SCHEMA` and JSON-serialisable when saved (at most 50 actions, the stored data is the plain list, templates stay text, `service` is accepted), validated again with `async_validate_actions_config` the first time a gesture runs, then built once as a `Script` (guarded by a lock, so two quick first presses share it) in `queued` mode with at most 5 runs at once (one running, four waiting, as Home Assistant counts `max_runs`); run variables `gesture`, `presses`, `channel`, `endpoint`, `device`. A failed validation is `failed` / `invalid_actions` in the live activity; no sequence is `skipped` / `actions_missing`; `accepted` means scheduled, like a service call. Unload stops the running scripts. A sequence is dropped when its gesture is not set to run. `run` with no actions is `actions_required`; *run* on a short press with scene cycling is `scenes_replace_short_press`; a double or triple press set to run rules out the fast and instant responses. The native form keeps sequences on reconfigure and copy; diagnostics redact them. The panel has no editor yet (BILRESA-37), so nothing sets a sequence from the UI, and the existing panel would drop one it cannot show when it saves that binding: **BILRESA-36 and BILRESA-37 must be released together, never one without the other (both are on the line once BILRESA-37 is merged).** The ledger already says *Run actions* for such a gesture. **Local:** ruff and mypy as before (2 known errors); pytest and node counts in the Verified list; mutation checks (queue mode, unload stop, dropping a stale sequence) are caught. **Not run:** a real Home Assistant (a real `Script`, device actions, the queue under real timing); the tests use a stand-in `Script`. Next: BILRESA-37 (panel editor).
- 2026-11-01: BILRESA-37 (the editor of the actions a gesture runs, in the panel), branch `feat/panel-action-editor`, not released. *Run actions* is a choice for a short press, double press, triple press and hold (`hold_run` in the hold effect select). It shows no target, only the editor. The panel asks Home Assistant for its own action editor the first time one is opened (`loadActionEditor`: `ha-selector` if already defined, else the private route loaders `partial-panel-resolver._getRoutes` and the automation route of `ha-panel-config`, with an 8 s limit per step, then the backend translations; memoised; failure returns false and logs a warning) and puts `ha-selector` with `{action: {}}` in the form; the editor gets a copy of the list and a change is stored as a copy, with no re-render (it would be rebuilt under the person's hands). If the editor cannot be loaded the same data is edited as a simple list (an action, its entities, its data as JSON; areas, devices and labels in a target are kept) and as a JSON box for the whole list (a delay, a condition); a mistake in either is refused and changes nothing. A gesture set to run with no actions cannot be saved (`actions_required`, also checked on the server). A stored `run` is shown, not turned into no action. Strings in both languages; the bindings guide has a section on it (when to use a verb, actions, a script or an automation; how they run). **Local:** all gates green (python tools/check.py from the developer-tools branch: json, compileall, node --check, git diff --check, ruff format and check, mypy 2 known errors, node 101 passed, pytest 954 passed); mutation checks (the copy given to the editor, the empty-actions check) are caught; a new test fails when the panel asks for a label that does not exist. **Not run:** a real Home Assistant, so whether the editor actually appears (the loader depends on private frontend internals and may not work on every version), the add-action dialog, translations of services and targets, drag and drop, and the layout on a phone. The owner checks these on a release candidate (listed in `docs/HARDWARE_TEST.md`); the simple list is the answer if it does not appear. BILRESA-36 and BILRESA-37 are now both on this branch, so a release can include them. Next: BILRESA-22 (a release action for a hold), BILRESA-38 (native flow, release candidate).
- 2026-11-06: compat-watch fix (PR #44): the issue is rewritten, and the owner notified again, only when the news changes (a hidden signature of tested and newest version per component in the body); ticking tasks or a version that is not news does nothing. Validated: `python -m pytest tests/test_compat_watch.py -q -p no:cacheprovider` (12 passed), ruff. Not validated on GitHub. Risk: an issue created by an earlier version of the script has no signature and is rewritten once. Next: run `gh workflow run compat-watch.yml` once from `main` after the backport (PR #43).
- 2026-11-09: replies to contributors (branch `docs/reply-style`): `AGENTS.md` has a section "Replying on GitHub" with the style the owner liked in the replies to @amodig (italic assistance line, bold lead sentences, a few emoji markers, small tables, a paragraph on what is not verified, numbered questions, signature line). Five replies were posted in this style on 2026-11-09 to issues #38, #37, #17, #22 and #3 (nothing in them is verified on hardware); PR #39 was closed with thanks. Validated: `python -m pytest tests/test_docs.py -q -p no:cacheprovider` (68 passed) and the CI checks of PR #48 (all green). Not validated: how the tables and `<details>` render on GitHub; nothing in the replies was tried on hardware. Risk: the replies promise a candidate without a date, so the reporters will wait for it. Hardware status: not applicable to this change. Next: watch for answers from the reporters; the issues stay open until the change is in a release.
- 2026-11-09: a binding can dim several lights (BILRESA-41; the idea of community PR #45 by cdegut, ported onto this line; branch `feat/multi-light-binding`, base `agent/panel-0.6.1`, not released). Commit 1 is cdegut's commit cherry-picked with his authorship, conflicts resolved: a brightness, colour-temperature or colour binding takes several lights, keeps ONE tracked level, sends it to all of them in one service call, treats a bulb's late report on its own path to the newest command as catching up, leaves an unavailable light out and realigns it, and a short press with no target of its own acts on all of them (rewritten on `_press_target` / `gesture_actions`; press gestures were not the point of the PR). Commit 2 fixes the findings of an independent review plus the bots' threads on PR #45: (1) the tracked level of a multi-light binding now ends after 30 s idle (`_MULTI_RESYNC_AFTER`), when every light reports off (also inside the scroll-authority window), after a press that acts on one of the lights, and after a rejected service call; (2) the settling check in colour mode accepts a hue on the shorter arc between the last report and the newest command; (3) the Kelvin range is the intersection over every available light, lit or not, and an empty intersection sends nothing (activity reason `kelvin_ranges_do_not_overlap`); the start hue is the circular mean and the saturation the mean of the lit lights, and every light gets the same hue and saturation (per-light saturation would need one call per light and was not done); (4) scrolling relights a light that is off, as a light group does (documented), and at the maximum the value is still sent while a light is off; (5) lights that are unavailable at attach or after a reconnect are marked as rejoining; (6) the setup form offers the several-entity picker only in a light mode (the profile sets the mode); (7) re-checked: every `_last_reported` write is guarded, mypy shows no new error; (8) the downgrade note is in `CHANGELOG.md`; (9) `tests/replay.py` refuses a multi-light capture. Also: only the explicit click target's reports time the latency trace; the gesture validation checks every light of a list. Not fixed on purpose: the panel's fallback checklist (used only when Home Assistant's own picker cannot be loaded) loses keyboard focus and scroll position on each selection (CodeRabbit thread on `ikea_bilresa_panel.js`); a member light that is switched off from outside while the others are on is an outside change (cdegut's design). Commit 3 (PR #49 review: Devin and Codex): colour temperature at a limit forces dispatch while a light is off; the colour saturation is kept while tracking; a light without Kelvin bounds counts with the fallback range; the native form redraws the target picker when the mode changes to or from a light mode; the overview names a multi-light short press. CodeRabbit hit its free review limit on this PR (not a pass). Commit 4 (Sourcery review): a press or run of actions cancels a queued rotation and invalidates the level; a press-off is remembered for 5 s so a quick scroll does not relight the lights; a failed older call only forgets the level when it is still the newest call; per-light misalignment (not only off) forces the value at a limit; an off-path report of one light takes over mid-scroll; a hue exactly half way round counts on the path. Left as is, with reasons: an unavailable light does not stop the all-off reset (the tracked level concerns the reachable lights); scroll down on all-off lights stays a no-op (as for one light). **Owner decision, 2026-11-09:** a multi-light binding without its own short-press target presses all its lights (off while any is on, otherwise on) and an explicit short-press target still wins. Reason: the multi-light feature did not exist before, so no existing gesture semantics change (a single-target binding presses its one target as before); the design is cdegut's. Documented in the bindings guides and the changelog; the hardware item 'Multi-light short press' in `docs/HARDWARE_TEST.md` is pending. Nothing in this was tried on real lights; the hardware item in `docs/HARDWARE_TEST.md` is pending.
- 2026-11-09: Devin is no longer a required review bot (branch `chore/drop-devin`): the owner reports it is running out of credits. `tools/pr_watch.py` requires Codex and CodeRabbit only (Devin stays a recognised commenter whose open threads still count), `docs/DEVELOPMENT.md` says so, and `AGENTS.md` already named Codex and CodeRabbit. Validated: `python -m pytest tests/test_tools.py tests/test_docs.py -q -p no:cacheprovider` (81 passed), `ruff format --check tools tests` and `ruff check tools tests` (clean), and the CI checks of this pull request. Hardware status: not applicable to this change. Not done by the agent: removing the Devin GitHub App from the repository (needs the owner, Settings > Integrations); until then a "Devin Review" check can stay pending and make `pr_watch` exit 1. GitHub Copilot code review was looked up: not part of the Free plan, so not adopted. Next: owner uninstalls Devin.
- 2026-11-09: every agent comment on GitHub now says an agent wrote it (branch `docs/comments-disclosure`): `AGENTS.md` section "Replying on GitHub" requires the italic assistance line and the signature on short comments too (review requests, status notes, thread replies), with bot commands such as `@codex review` kept first. Six earlier agent comments on PR #35, #36 and #49 were edited to carry the line. Validated: `python -m pytest tests/test_docs.py -q -p no:cacheprovider`. Not applicable: hardware. Risk: bots that read the comment may react to the extra text; none seen so far. Next: keep the rule in every session.
- 2026-11-09: `0.7.0-rc.6` prepared (branch `release/prepare-v0.7.0-rc.6`; the owner said "vydej rc.6"): manifest, CHANGELOG section and links, both READMEs, the how-it-works guides and the `docs/HARDWARE_TEST.md` headings. Contents: actions by kind of target (BILRESA-35), action sequences and the panel editor (BILRESA-36, -37), one binding for several lights (PR #49, BILRESA-41; short press of such a binding presses all lights, owner decision), the compatibility test setup for Home Assistant 2026.11. Validated locally: `.venv\Scripts\python.exe tools/check.py` (format, lint, mypy with the 2 known errors, node 102 passed, pytest 1038 passed). NOT validated: a real Home Assistant (2026.11 included), the action editor rendering, real lights; every item is pending in `docs/HARDWARE_TEST.md`. Tag, GitHub pre-release and deployment are recorded in the next entry once done. Not deployed to the owner's instance unless stated below.
- 2026-11-09: `v0.7.0-rc.6` released as a GitHub **pre-release** (not latest) at the owner's request ("vydej rc.6"): annotated tag `v0.7.0-rc.6` (tag object `585ac2f`) on the merge commit `3e95790` of PR #52 (release commit `24d80e7`), https://github.com/Vituhlos/ha-ikea-bilresa/releases/tag/v0.7.0-rc.6 with the notes of the CHANGELOG section. GitHub CI on `3e95790` (`gh workflow run ci.yml --ref agent/panel-0.6.1`, run `42598799905`): all 7 jobs succeeded, the newest-pre-release job included. The release was created by hand (`gh release create --verify-tag --prerelease --latest=false`); the new release workflow lives on `main` only. NOT deployed to the owner's Home Assistant (no backup, no restart): the owner installs it through HACS (beta versions on). Not verified: installation through HACS, a real Home Assistant (2026.11 included), the action editor rendering, real lights; all pending in `docs/HARDWARE_TEST.md`. Next: the owner tests; answers from the reporters of #38, #37, #17, #22, #3 and from cdegut.
- 2026-11-09: installation documented for the Marketplace (branch `docs/marketplace-install`): from Home Assistant 2026.11 HACS is the built-in Marketplace; `docs/en|cs/getting-started.md` and both READMEs describe the Marketplace and keep the HACS steps for older versions, with how to choose a version (screenshots from the owner's 2026.11 showed the page of the integration with the menu "Reinstall", "Install another version" and "Exclude pre-releases", and rc.6 installed). Validated: `pytest tests/test_docs.py tests/test_version_consistency.py` (75 passed). Verified from sources: `my.home-assistant.io` has the redirect `marketplace_repository` (introduced 2026.11, parameters owner, repository, category; `legacy_redirect: hacs_repository`) and its badge SVG answers 200, so the docs and READMEs use that badge for 2026.11 and keep the HACS badge for older versions; a user who already had the integration in HACS finds it in the Marketplace without adding it. NOT verified: what the redirect page offers a new user (an install button or a form to add the repository), and the label names when adding by hand (written from public descriptions). Next: the owner checks the wording; fix the labels if they differ.
- 2026-11-09: the install block of the READMEs was tidied (branch `docs/readme-install-block`): the owner saw two identical "Open Marketplace repository" badges (the `hacs_repository` badge image now carries the Marketplace label). Now one Marketplace badge and a plain "open it in HACS" link for older versions, in both READMEs and both getting started guides. Validated: `pytest tests/test_docs.py tests/test_version_consistency.py` (75 passed). NOT verified: how the page looks on GitHub after the change (checked from the markdown only).
- 2026-11-09: contribution branches (branch `docs/contribution-branches`): `CONTRIBUTING.md` and `AGENTS.md` say that features go to `agent/panel-0.6.1` and `main` takes only bug fixes. Cause: PR #60 (input_boolean to `main`) was written after our own invitation in the closing comment of PR #39; it was closed with an apology and an invitation to send any other change to the development line. Validated: `python -m pytest tests/test_docs.py tests/test_version_consistency.py -q -p no:cacheprovider` (75 passed) and the CI checks of the pull request. Still to do: the same paragraph in `CONTRIBUTING.md` and a base-branch reminder in the pull request template on `main`, because contributors read the default branch (a separate pull request to `main`). Not applicable: hardware.
- 2026-11-09: issue #63, case 2 (branch `fix/cross-binding-queued-dimming`, base `agent/panel-0.6.1`, not released): a press, a scene or a run of actions of one binding no longer loses to a rotation another binding still has queued for the same light (reproduced in a test first: binding A queued a dim, binding B turned the light off, A's flush relit it). `binding.py` sends the dispatcher signal `SIGNAL_TARGETS_COMMANDED` (`const.py`) from `_call_entity` (after the availability checks) and from `_async_run_sequence` (before the run starts) with the sender and the changed entities (scene/group members from the `entity_id` attribute, nested groups too; the script's `referenced_entities` plus the lights of its areas, devices, floors and labels through `homeassistant.helpers.target`); every other binding rotating one of them, or a group holding one, runs `_invalidate_tracking("other_binding_changed_target")`. PR #64. The sender ignores itself, rotations send nothing, a mute/playback press keeps a queued volume (`_keeps_volume`, shared with the #59 check). Connected in `async_attach`, released by its unsubscribe. Case 1 of #63 (ramp) stays disproved. Validated: `python tools/check.py` all green (format, lint, mypy 2 known errors, node 102 passed, pytest 1057 passed); mutation check: each of the 12 new/changed test cases in `tests/test_binding.py` fails when its part of the fix is disabled (signal, disconnect, self-check, target filter, volume exception, group expansion on either side, area resolution). Not verified: real lights, real Home Assistant, hardware (item in `docs/HARDWARE_TEST.md` section C pending). Risks: an entity a template picks at run time is not known (documented shortcut); pressing a `script.*` entity names only the script, as for the binding's own press since #59; actions that only read a light in a condition also cancel another binding's queue (the cost is one dropped coalesced value); a hold ramp running on the other binding keeps ramping. Next: CI and review bots on the pull request, then the maintainer's merge decision.
- 2026-11-09: `0.7.0-rc.7` prepared (branch `release/prepare-v0.7.0-rc.7`; the owner said "udělej tedy rc.7"): manifest, CHANGELOG section and links, both READMEs, the how-it-works guides and the `docs/HARDWARE_TEST.md` headings. Contents beyond rc.6: the fix of a rotation still queued after a press on a binding with one light (PR #59, by @Hinrixx3026), the fix for two bindings on one light (PR #64, issue #63), and the Marketplace installation guides (PR #56, #57). Validated locally: `.venv\Scripts\python.exe tools/check.py` (format, lint, mypy with the 2 known errors, node, pytest; see the pull request for the numbers). NOT validated: a real Home Assistant, real lights; both fixes are pending in `docs/HARDWARE_TEST.md`. Tag, GitHub pre-release and the record of the release come in the next entry once done. Not deployed to the owner's instance.
- 2026-11-09: `v0.7.0-rc.7` released as a GitHub **pre-release** (not latest) at the owner's request ("udělej tedy rc.7"): annotated tag `v0.7.0-rc.7` (tag object `748dc2d`) on the merge commit `67639e1` of PR #65, https://github.com/Vituhlos/ha-ikea-bilresa/releases/tag/v0.7.0-rc.7 with the notes of the CHANGELOG section. GitHub CI on `67639e1` (`gh workflow run ci.yml --ref agent/panel-0.6.1`, run `42656481640`): all 7 jobs succeeded, the newest-pre-release job included. Created by hand (`gh release create --verify-tag --prerelease --latest=false`); the release workflow lives on `main` only. NOT deployed to the owner's Home Assistant (no backup, no restart); the owner installs it through the Marketplace. Not verified: installation through the Marketplace, a real Home Assistant, real lights; all pending in `docs/HARDWARE_TEST.md`. Next: the owner tests rc.7; answers from the reporters.
- 2026-11-16: AI-BOOT-00 (BILRESA-61), branch `chore/ai-boot-config` from `28c1035`, pull request #78 to `agent/panel-0.6.1`: (1) start-up reading rule in `AGENTS.md`, `CLAUDE.md` and `docs/DEVELOPMENT.md`: a main session reads this file except `## Done`, a subagent reads the files its prompt names and what it finds inside the scope the prompt sets, the guardrails of `AGENTS.md` apply to every agent; (2) `.claude/settings.json` denies the write and control tools of Home Assistant MCP servers (51 of 85 tools; the 34 read-only tools stay) and `Read` of `.env*`, `secrets.yaml`, the project-local `settings.local.json` and private Claude and SSH files (tool rules, not a sandbox: a shell can still read what `Read` denies); (3) two read-only subagents, `repo-scout` (Haiku, optional) and `critical-reviewer` (Opus, for critical changes), and a Delegation section in `CLAUDE.md`. Nothing was removed from this file or from the archive; the open risks and decisions that were only in `## Done` are now Remaining 10 and 11. **Local (Windows stand-ins):** `python tools/check.py` all gates ok (mypy 2 known errors and none new, node 102 passed, pytest 1057 passed); `tests/test_docs.py` and `tests/test_version_consistency.py` pass. **Headless pilot S5 (6 runs, Claude Code 2.1.325, not a Desktop session):** the Opus reviewer found the seeded defect with more complete evidence than Sonnet alone at about twice the tokens; the Haiku scout showed no saving for the whole workflow. A profile of plugins and connectors to cut the start-up context was only an experiment and is not deployed; no global Claude configuration was changed. **Not verified:** a real Claude Desktop session (`/context`, `/agents`, `/tasks`); the deny rules protect sessions started in the root of a checkout that contains the file. **Hardware:** not applicable.

## Verified

- **Philips Hue recipe (2026-11-18).** Added the English example and its Czech
  companion next to the KAJPLATS recipe. [Recipe](docs/en/events-and-automations.md#recipe-cycle-philips-hue-scenes-with-a-press)
  [Hardware record](docs/HARDWARE_TEST.md#2026-11-18--philips-hue-scene-recipe)
  @amodig tested the setup with a physical wheel on Core `2026.11.2` and
  BILRESA `0.7.0-rc.5`. The shared YAML uses generic entity IDs and checks
  that the lamp reports `on` before cycling. Home Assistant's action schema
  and a smoke check of the three gesture branches validated the YAML.
  `python tools/check.py --fast` passed with Node 22 and mypy isolated from
  Home Assistant. `python -m pytest -q -p no:cacheprovider` reported 1,334
  passed, one skipped and 32 expected failures. A live unavailable-state or
  multi-lamp test was outside the contributor's one-lamp smoke test.
  PR #86 review clarified how to remove overlapping binding actions and
  documented slow Hue state updates. The example uses Home Assistant's
  default 10-run queue. `git diff --check` and
  `python -m pytest -q -p no:cacheprovider tests/test_docs.py` passed
  (72 documentation tests).

`agent/panel-0.6.1` after merging PR #25 and PR #20, local Windows stand-ins, 2026-10-29:

- `ruff format --check custom_components tests tools` and `ruff check custom_components tests tools` clean; `.venv\Scripts\python.exe -m mypy custom_components/ikea_bilresa` only the 2 known errors (`device_link.py:256`, `legacy_triggers.py:68`).
- `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -p bilresa_windows_local` **954 passed**; `node --test tests/panel_frontend.test.mjs tests/iconset_frontend.test.mjs` **101 passed**.
- GitHub CI: all jobs green on the heads of PR #20, #25 and #26 (hassfest, HACS, ruff, mypy, unit tests, frontend; the newest-HA-pre-release job is skipped on a pull request). The release `v0.7.0-rc.4` was checked on `a28c384` (run `40238452952`, all 7 jobs), deployed after backup `8c136eb8` and read back: manifest `0.7.0-rc.4`, HACS `v0.7.0-rc.4`, entry `loaded`, contract 6.
- The panel was looked at only in the offline preview (`tools/panel_preview`), which shows layout and copy, not the owner's theme, fonts or Home Assistant's own components.
- Multi-light binding (BILRESA-41), local Windows stand-ins, 2026-11-09: `python tools/check.py` all gates ok (json, compile, syntax, diff, ruff format, ruff lint, mypy 2 known errors and none new, node 102 passed, pytest 1021 passed). The new tests were run against the pre-fix `binding.py` and `tests/replay.py` and 14 of them failed there (the others guard behaviour that was already right). **Not verified:** real lights (no Zigbee, Matter, Wi-Fi or Zigbee2MQTT bulb was driven), the panel editor with several lights in a real Home Assistant, the Czech texts, the 30 s expiry and the 'off' handling against real bulbs' reporting delays.
- **Not verified:** any hardware check; the editor with an action per gesture, scenes and scripts as targets, the link card, the theme variables and the Czech texts in a real Home Assistant; a script that is already running when its button is pressed; the freeze fix on an install with many Matter nodes.

## Failed

- `ha_get_dashboard_screenshot` (Puppet) cannot render the panel; it only renders Lovelace dashboards.
- Side-loading a script from `localhost` into the owner's HA tab is blocked by the browser pane. Fetching a pushed commit from `raw.githubusercontent.com` and importing it from a Blob URL works.
- The in-app browser's HA sign-in has expired; the agent must not enter passwords. Reddit is blocked in the browser pane and in `WebFetch`.
- 2026-10-18: PRs #1/#2 were merged before the Codex review finished. Wait for reviews before merging.
- CodeRabbit's free tier allows about one review per hour; Codex failed on PR #11 ("unknown error", then stuck "Running").
- `ruff check ... | tail -1` in a `&&` chain hides a failing lint; run ruff without the pipe.
- Bash heredocs containing `'''` fail in this tool; write scripts to the scratchpad. A PowerShell here-string passed to `git commit -F -` was read as a pathspec; write the message to a file and use `-F <file>`.
- `ha_manage_backup create` times out and `ha_restart` drops the MCP transport; use `backup/generate` over the WebSocket (`ha_manage_custom_tool`) with the Synology agent, poll `backup/info`, and read the manifest version after a restart. Agents with the project deny rules (`.claude/settings.json`) cannot run this: the owner does the backup, the update and the restart in Home Assistant.
- Reading `backup/config/info` returns the backup encryption password; never print it.
- The global `mypy` (Python 3.13) cannot parse Home Assistant's Python 3.14 syntax; use the one in `.venv`.
- The preview server needs a `.claude/launch.json` in the repository folder; it is not git-ignored, so delete it after use.

## Remaining

- Review the Philips Hue recipe documentation PR on the development branch.

1. **Owner:** try `v0.7.0-rc.7` in Home Assistant 2026.11 (the same checks as rc.6, plus a press right after a scroll on one light and on two bindings of one light): the panel, *Run actions* (does Home Assistant's own action editor load, or the fallback form), the actions by kind of target (media player, cover, `input_boolean`, `input_button`), a binding with several lights and the short press of such a binding; every item is pending in `docs/HARDWARE_TEST.md`. Also the checks of the earlier candidates (B/F `short_release`, C disabled channels, Issue #9 on a Zigbee2MQTT group).
2. **Answers owed on GitHub:** the reporters of #38, #37, #17, #3 and cdegut (PR #45) were told what the candidate would carry; short "rc.6 is out" notes are drafted in `DRAFT_ODPOVEDI.md` (untracked) and are posted only with the owner's approval. Issue #22 waits for the reporter's check of the theme variables (rc.5); #9 waits for the reporter's check.
3. **Open pull requests:** none on the development line except this record; Dependabot PRs go to `main`.
4. **Next work (owner's word needed for a release):** BILRESA-38 (native flow with `ActionSelector`, docs, from the feedback on rc.6), BILRESA-22 (hold with a start action and a release action), BILRESA-39 follow-ups (`async_entity_id_changed` before 2027.11, the HACS Marketplace behaviour), BILRESA-28 (type check without Home Assistant installed), BILRESA-29 (split the largest files).
5. **Owner's decision, old:** "krátký stisk" versus "jednoduchý stisk" in the Czech texts (the editor's response label no longer uses "jednoduchý"; the config flow, README, live test and activity feed still do).
6. **Not done by PR #11 (author's list):** navigation over unsaved changes (back arrow, switching devices, "Configure" from the live test) still discards silently.
7. **Still owed from `docs/V0.6.0_CHECKLIST.md`:** keyboard and screen-reader pass, dark and custom theme check, Section G, smoothing A/B. The room-lights profile (discussion #7) is still planned for 0.7.0.
8. **Repository:** the Devin GitHub App is removed (the owner says so); Sourcery reviews pull requests as an optional commentator; Codex and CodeRabbit are the required review bots. `main` needs one approving review and the author of a pull request cannot approve it, so changes to `main` go in with an administrator merge and the owner's explicit yes.
9. Enable Sponsorships in the repository settings (owner); `FUNDING.yml` must be on `main` for the Sponsor button.
10. **Open risks carried from `## Done`:** (a) the Git history still contains the owner's old entity names, device nicknames, a NAS backup agent id and a local path (the files were made generic on 2026-10-29, PR #28); removing them needs a history rewrite, which was not done, so it is the owner's decision; (b) BILRESA-36 (action sequences, backend) and BILRESA-37 (their editor in the panel) must be released together, never one without the other, also in a backport or a cherry-pick; (c) the two follow-ups to the Issue #21 fix (PR #24: the position paths are looked up again every 30 to 60 seconds, and `node_removed` drops the cache) are on this line only, and `main` shows no sign of them (a search of its `matter_core.py` on 2026-11-16, not a test); (d) known limits of the cross-binding fix for issue #63 (in `0.7.0-rc.7`, hardware check pending): an entity that a template picks at run time is not known to the other bindings; pressing a `script.*` entity names only the script; actions that only read a light in a condition also cancel another binding's queued dim (one coalesced value is dropped); a hold ramp running on the other binding keeps ramping.
11. **Decisions in force, details in `## Done`:** gesture verbs by kind of target (BILRESA-35, 2026-10-29): unlock, siren on, valve open and alarm disarm are left out on purpose, and a lock, a siren and a valve take no toggle, turn on or turn off; a scene is run and never turned off; a multi-light binding without its own short-press target presses all its lights (owner, 2026-11-09). Keep the tracker states in step with this file: a Done needs recorded evidence.
12. **AI-BOOT (BILRESA-61):** pull request #78 is merged into `agent/panel-0.6.1` (merge commit `57c819b`). Six required checks and CodeRabbit passed, Sourcery and Copilot findings are answered and all 11 threads are resolved. The Codex review did not run (usage limit); the owner waived it for this pull request in a public comment, so it is **not** a pass. Not verified: a real Claude Desktop session (only CLI runs). No CI ran on the merge commit itself (`ci.yml` runs on pull requests and on pushes to `main` only).
13. **Branch `fix/dev-step1` (from `ec9d198`, 2026-11-28; pull request to `agent/panel-0.6.1`, merge is the owner's decision):** `6a15763` backports PR #85 (issue #84, author Arttu kept): a stopping coordinator no longer starts the disconnect timer, so a reload with a healthy Matter connection raises no false repair. `2ba6b71` (co-author Hinrixx3026, test cases adapted from PR #71): `_rotate_number` and `_rotate_temperature` read the range through `_value_range`; an empty, reversed or non-finite range sends nothing, forgets the tracked value and cancels a queued command, and `_flush_pending_command` drops a queued value when the range has become invalid (the Sourcery thread on PR #71). Tests: the PR #85 test and 18 of the 24 new range tests fail on `ec9d198` (the other 6 guard valid ranges) and all pass on the branch; `python tools/check.py` all gates ok (pytest 1359 passed, mypy 2 known errors). A differential run of the local Agent Lab (branch not yet in the repository) over its corpus and 200 seeded recordings found 206 of 206 identical; the lab exercises neither fix (it does not reach reloads and refuses a target with an invalid range). **Not verified:** hardware, a real reload in Home Assistant, a real entity with an invalid range. Colour temperature (`min/max_color_temp_kelvin`) has no such guard yet. Pull request #91: the Sourcery finding about a queued value for an unavailable target is not a defect (`_handle_target_state_change` cancels the queued command when a single target goes unavailable; `test_a_queued_command_is_dropped_when_the_target_goes_away`); its finding about missing hardware cases is addressed with two unchecked items in `docs/HARDWARE_TEST.md`. The Codex review did not run (usage limit): not a pass. Next: remaining review and CI, then the owner decides about the merge.

## Git / build / test

- Repo: the `ha-ikea-bilresa` working copy, GitHub `Vituhlos/ha-ikea-bilresa`.
- Branches: only `main` and `agent/panel-0.6.1` are kept on GitHub; merged branches are deleted when their pull request is merged. `agent/panel-0.6.1` carries the 0.7 line: the newest pre-release is `v0.7.0-rc.7` (tag on `67639e1`, merge of PR #65), the earlier ones are `v0.7.0-rc.1` to `rc.6` (see the entries above for their commits). `main` is the stable 0.6.x line: newest stable `v0.6.1`, newest pre-release `v0.6.2-rc.2`; it takes bug fixes of the stable release and Dependabot updates, and `main` is protected (one approving review; the author of a pull request cannot approve it, so changes go in with an administrator merge and the owner's explicit yes). Features go to `agent/panel-0.6.1` (`CONTRIBUTING.md`).
- Gates (Windows, stand-ins in `.venv`; `ruff` is the global one):
  - `ruff format --check custom_components tests tools`
  - `ruff check custom_components tests tools`
  - `.venv\Scripts\python.exe -m mypy custom_components/ikea_bilresa`
  - `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -p bilresa_windows_local`
  - `node --test tests/panel_frontend.test.mjs tests/iconset_frontend.test.mjs`
- CI runs on PRs and pushes to `main`. For another branch use `gh workflow run ci.yml --ref <branch>`. A first-time contributor's fork run waits for maintainer approval.
- Preview: `python tools/panel_preview/build.py`, then a `bilresa-panel-preview` entry in `.claude/launch.json` (port 8765). Query: `lang`, `instance`, `theme=warm`, `inset=16`, `narrow=1`, `open`, `view`, `edit`.
- Deploy: backup first (the NAS backup agent, whose id `backup/info` lists, via `backup/generate`), HACS `update_information` then `download` with the tag, restart, read back manifest and log. This is the owner's procedure: agents with the project deny rules do not run the backup, the update or the restart.

## Merged from `main` (synced 2026-11-17, branch `chore/sync-main-into-dev-070`)

`origin/main` (`3060507`, manifest `0.6.2-rc.2`, stable `v0.6.1`) was merged into the development line. `main` changes nothing under `custom_components/`; the merge brings repository tooling, CI and documentation only. The long entries `main` wrote on 2026-11-06 to 2026-11-10 are in [docs/archive/PROJECT_STATUS_MAIN_2026-11-10.md](docs/archive/PROJECT_STATUS_MAIN_2026-11-10.md).

- **New from `main`:** quiet CodeRabbit profile (all base branches and the path instructions are kept), weekly Dependabot (ignores `homeassistant`, which `pytest-homeassistant-custom-component` pins), CodeQL, `release.yml` (a `v*-*` tag publishes a GitHub pre-release only if the tag, `manifest.json` and a `CHANGELOG.md` section that names the pending hardware checks agree; `tools/release_notes.py`), a stale-issue workflow, `CODEOWNERS`, a Codespaces devcontainer with its CI job, staged rulesets in `docs/architecture/`, an owner-only AI issue handoff (`ai-issue-handoff.yml`, `tools/agent_handoff.mjs`, Node tests; Phase 2A, PR #69) and a newer `tools/compat_watch.py` (comment first, then edit; one run at a time).
- **Open risks:** (a) the AI issue handoff posts comments on issues from the owner's `/agent prepare` comment; it was written before the AI-BOOT rules, so its prompts must not contradict `AGENTS.md` (one AI signature, no full reading of this file); the prompt built by `tools/agent_handoff.mjs` still says "Read AGENTS.md, PROJECT_STATUS.md and docs/DEVELOPMENT.md" without the `## Done` exception, left as it is in this merge; (b) `ci.yml` does not run on a push to this branch, only on pull requests, so a merge commit has no CI of its own; (c) the 39 mypy errors of the full-environment run on `main` are outside this change; (d) `docs/architecture/ruleset-*.json` are the importable definitions; the rulesets that are active are set on GitHub, and this merge does not change them.
- **Fixed after the merge (PR #71 reported it):** a valid range limit of `0` of a `number`, `input_number` or `climate` target was read as missing (`binding.py` `_rotate_number`, `_rotate_temperature`); `_bound()` now falls back only for a missing limit. Only that part of PR #71 is ported; its sub-step tracking (`_set_target(tracked=...)`, quantized `before` values) is not and stays with PR #71 for a separate decision. The Lab tests of the defect are ordinary tests now.
- **Coverage guard (branch `lab/feature-catalog`, PR #83, tests only, 2026-11-17; review fixes 2026-11-28 on `lab/al03`):** `tests/lab/catalog.py` reads every feature the integration offers from the production code (125 ids: binding settings, the offered modes `const.MODES`, hold actions, ramp directions, step curves, button responses, gestures, press verbs per kind of entity, the press actions that are not verbs); a lab test names what it checks with `@covers("mode:volume")`; `tests/lab/coverage_gaps.py` is the ledger of what is not tested yet, one exact feature id per entry (no patterns) with its reason and planned package. `test_catalog.py` fails when a feature is neither covered nor on the ledger, when a ledger entry is no longer uncovered, when a ledger entry is a pattern, and when a test names a feature that does not exist; only collected tests (`test*` in `test_*.py` / `*_test.py` anywhere under `tests/lab`) count. Today 34 features are covered and 91 are on the ledger (63 press verbs). Covered means a lab test checks the behaviour through the production objects; it is not evidence about real hardware. States: **Implemented** yes; **Static** ruff and mypy through `tools/check.py`; **Unit** `tools/check.py --full` green on `lab/al03` (2026-11-28); **CI** not run (the branch has no PR run since the review fixes); **Hardware** not applicable (tests only); **Released** no.
- **Open pull requests:** #71, #75 and #76 target `main`, #73 targets this branch; none was changed by this merge.
