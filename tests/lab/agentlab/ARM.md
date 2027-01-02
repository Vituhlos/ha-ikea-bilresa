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

## Versioned firmware CLI

```text
python -m tests.lab.agentlab firmware tests/fixtures/virtual_lab/switch_events.json --plan --out switch-plan.json
python -m tests.lab.agentlab firmware recording.json --observations LOG_DIRECTORY
```

The first command reports the fast profile prediction, with optional ARM input
plans and a protocol input template. The second reads an externally generated
`<harness-id>.json` log per device from the given directory, with no subprocess.
The report carries the recording digest, uncalibrated firmware time, evidence
and a per-device result. Only model predictions and discrepancy indices/counts
are exported. `match` certifies equality on caller-supplied observations; record
the sandbox execution separately. Exit 0 means every requested actor was ready
or matched, 1 means at least one actor was not ready or did not match, and 2
means invalid CLI input. See the [isolated protocol probe](../../../tools/virtual_matter/README.md)
for replay of the same model input through a real Matter controller.

### macOS sandbox

Since 2026-12-29 the original images also run on Apple silicon, in a linux/arm64
container without network, with read-only inputs. It lives outside the repository
in `~/dev/BILRESA-RESEARCH/heldout-lab-mac` (see its `STATUS.md`) and keeps the
`arm_compare.py` interface:

```sh
python -m tools.virtual_matter.firmware_sweep --seed 1 --count 100 --arm-lab ~/dev/BILRESA-RESEARCH/heldout-lab-mac --catalog <directory>
```

Its default harness bounds a call by its instruction count alone. The Windows
harness also has a 0.35 s host-time limit that a stalled host can turn into a
false `missing-return`. Sweeps with separate seeds can run side by side. The
`sb.py` commands below are for the Windows sandbox.

## Reset checkpoints and headless debugging

Copy `tools/lab_reset_checkpoint.py` into a fresh path under the local
ARM sandbox's `tools_ro` directory. Run from the sandbox root, replacing the
path and digest with those of the registered image:

```text
python sb.py tools_ro/lab_reset_checkpoint.py images/E2490-Matter.bin <registered-sha256> --debug --rw stage3-reset-raw
python sb.py tools_ro/lab_reset_checkpoint.py images/E2490-Matter.bin <registered-sha256> --debug --model-sleep-flag --rw stage3-reset-flag
```

Repeat for E2489 with its digest and fresh writable sandbox names. The
first command preserves the unmapped MMIO baseline. The second models
the documented 32-bit write of zero to `APPUC_RTGTS_SW` only. Full debug
reports are local research artifacts. The default CLI retains the Stage 2
checkpoint schema and omits the detailed trace.

The Python `ResetProbe` API supports stopped-state inspection, instruction
budget or single-step resume, an instruction breakpoint, the modeled MMIO
write watchpoint and process-local snapshots of CPU, SRAM and flag state.
The trace gives instruction indices, RAM write addresses and sizes, plus
modeled writes; RAM values are not exported by the CLI. The inspection API
limits a RAM read to 256 bytes. Breakpoints pause before an instruction.
The MMIO watchpoint pauses after the accepted simulated write. Unsupported
MMIO reads do not commit a fabricated register result. There is no active
timer view, asynchronous stop API, persisted snapshot or general stack unwinder.
Use the external sandbox for proprietary input.

```text
python tools/lab_systick_probe.py --out systick.json
```

Run the synthetic SysTick control from the repository root. Renode consumes
a generated instruction fixture on an offline container, proves that the
exception handler ran, and reports the before/after sentinel.

## Stage 4 deterministic debugger plans

Copy the versioned plan `tests/fixtures/virtual_lab/reset_mailbox_plan.json`
alongside the reset script into a fresh path under the sandbox's `tools_ro`.
For each registered image, use a unique writable directory:

```text
python sb.py tools_ro/lab_reset_checkpoint.py images/E2490-Matter.bin <registered-sha256> --debug --model-sleep-flag --mailbox-irq 1 --plan tools_ro/reset_mailbox_plan.json --rw stage4-reset-wheel
```

The `--mailbox-irq` value selects a hypothetical initial configuration
value from 0 to 3. It enables only the documented 32-bit IRQ-enable
read/write model at `0x50000058`. Unknown MMIO still stops the probe.
The output shows instruction 17 attempting the named RX interrupt-mask
read at `0x4100115c`. A snapshot before the mailbox read restores the
initial IRQ bits and all supported local CPU/RAM/debug state. The
same input and plan return the same checkpoint on replay. The report
contains the plan and the image digest, so a later agent can rerun it
locally using the same research image. [Register evidence and execution
boundary](../../../docs/VIRTUAL_LAB.md#qpg6200-register-evidence)

## Stage 5 — QPG6200 application reset register catalog

Addresses below are corroborated by the Qorvo SDK 2.0.2 at commit
`d5fa7e989398dbed609554458645850c629529b5`. Firmware reads or writes are
called out separately. A value supplied to an experiment is a scenario
assumption. The source register masks do not establish device reset values.

| Register | Documented fields or dependency | Evidence and model boundary |
| --- | --- | --- |
| `0x4100001c` APPUC_RTGTS_SW | Ready-to-sleep clear at reset entry | Both binaries write 0 at instruction 7. Only the clear is modeled. Initial readback is unknown. |
| `0x50000058` ESEC_MB_CONFIGURATION | TX and RX interrupt enable bits 0 and 1 | Original read/modify/write at instructions 10–15. Explicit two-bit state. |
| `0x4100115c` APPUC mailbox IRQ route mask | RX, TX and tamper bits 0–2. Reset uses a 32-bit RMW that sets RX and preserves other fields. | Original sequence with `--irq-route 0` produces 1 and with 7 preserves 7. Default stays unmapped. No known POR word. |
| `0x41001018` APPUC interrupt aggregate route | Bit 28 connects the mailbox leaf to the IRQ controller | Static analysis. The modeled leaf does not deliver interrupts. |
| `0x41001098` Masked mailbox leaf status | Bits 0–2 report selected mailbox interrupts | Static analysis. No initial values or delivery model. |
| `0xe000ed08` SCB VTOR and `0x41000000` APPUC vector mirror | Bootloader handoff sets an application vector. SDK reset handler also handles a watchdog case with zero VTOR. | First unsupported read at instruction 21 for both original images in the explicit IRQ-route experiment. Initial register provenance depends on reset path. |
| `0xe000ed88` SCB CPACR | Reset handler grants CP10/CP11 access for the FPU | Static SDK reset sequence. Original access not reached. |
| `0x41024024` standby POR latch | Bit 3 selects the SDK POR or wake path. Wake uses Secure Element services. | Static analysis. No captured original value and no injected POR or wake response. |
| `0x50000040/44`, `0x50000050/54` | Secure Element TX/RX status and headers | Static analysis. No message exchange, status mock, authentication assumption or boot-success signal. |
| `0x41003008`, `0x41035004/0c/74` | GPIO input and event-scheduler first-cycle, busy/valid and buffer fields | Static names and dependencies only. No reset observation or model added. |

Run the Stage 4 reset probe with an absolute sandbox-allowed image path
and add `--irq-route 0` or `--irq-route 7`. Test with a separate `--rw`
name per invocation. Both ends of the modeled bit space reach the same
next read. Bare application reset and watchdog reset remain separate
hypotheses for any future VTOR experiment.
[SDK register maps](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/d5fa7e989398dbed609554458645850c629529b5/Components/ThirdParty/mera/sw/sys_regmap/halprop_basic.h#L6005)
· [SDK reset handler](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/d5fa7e989398dbed609554458645850c629529b5/Components/Qorvo/HAL_PLATFORM/halCortexM4/xp4002/src/default_handlers.c#L232)
· [Independent PAC fields](https://docs.rs/qpg6200-pac/latest/src/qpg6200_pac/int_ctrl/mask_appuc_secure_element_interrupts.rs.html#63-73)

## Stage 6 — application handoff profiles

The optional `--reset-profile sdk-application-handoff` checks the public
VPP field at offset `0x140` in the registered image. The Switch linker and
bootloader define the field as the address of the interrupt vector table
shifted right by eight. Both BILRESA image fields resolve to `0x1001f600`,
the already validated application vector at image offset `0x200`. The
profile supplies only the resulting 32-bit VTOR read and accepts the exact
SDK vector mirror write `0x1001f6` to `0x41000000`. Both images next stop
reading CPACR at instruction 28. With `--reset-profile
watchdog-zero-hypothesis`, both skip the mirror write and stop reading
CPACR at instruction 24. Without either profile the stop stays on VTOR at
instruction 21. The core's system-reset value of zero and the SDK comment
about a possible watchdog-zero path do not establish the device state after
a particular reset. Application handoff here starts at the application
vector and does not model any earlier bootloader validation.

```text
python sb.py tools_ro/stage6_vtor.py <absolute-registered-image> <sha256> --debug --model-sleep-flag --mailbox-irq 1 --irq-route 0 --reset-profile sdk-application-handoff --rw stage6-handoff-model
```

[ARM Cortex-M4 Generic User Guide](https://documentation-service.arm.com/static/5f2ac4ab60a93e65927bbdbf#page=232)
· [Qorvo Switch linker](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/d5fa7e989398dbed609554458645850c629529b5/Applications/Matter/Switch/gen/qpg6200_development_thread_certified/switch_qpg6200_development_thread_certified.ld#L32)
· [Qorvo bootloader handoff](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/d5fa7e989398dbed609554458645850c629529b5/Applications/Bootloader/src/userModeBootloaderV2.c#L238)
· [Qorvo application reset routine](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/d5fa7e989398dbed609554458645850c629529b5/Components/Qorvo/HAL_PLATFORM/halCortexM4/xp4002/src/default_handlers.c#L245)

## Stage 7 — CPACR and application handler boundaries

Within the trusted offline AppContainer, copy a fresh probe under
`tools_ro/` and run the registered-image check for each original and
each profile:

```sh
python sb.py tools_ro/lab_reset_checkpoint.py <absolute-registered-image> <sha256> --model-sleep-flag --mailbox-irq 1 --irq-route 0 --reset-profile sdk-application-handoff --model-cpacr --debug --rw stage7-sdk-wheel
python sb.py tools_ro/lab_reset_checkpoint.py <absolute-registered-image> <sha256> --model-sleep-flag --mailbox-irq 1 --irq-route 0 --reset-profile watchdog-zero-hypothesis --model-cpacr --debug --rw stage7-watchdog-wheel
```

Both images read CPACR and write full CP10/CP11 permission before the
unmodeled PORD read. Snapshot diff can compare tracked CPACR state.
Full FPU state, SysTick, wake, real NVIC delivery and RTOS scheduling
remain outside that snapshot. The SDK main reset handoff clears NVIC
enable and pending state. There is no evidence to project this across all
reset classes.

| Original handlers | Sandbox input | Observed boundary and dependencies |
| --- | --- | --- |
| E2489 dual button edge and tick | GPIO transitions, button identity, bounded elapsed ticks | Switch packet/event checkpoint. Timer sampling and external dispatch are harness boundaries. |
| E2490 encoder and batch | A/B edges with timestamps and timer advance | Direction, buffered steps and event batch. Ring buffer and batching handlers run original instructions. Clock and GPIO state are supplied. |
| E2490 center and selector | Button edges and channel state | Selected endpoints and gesture emission. Indicator, storage and radio hardware effects remain outside the observed Switch boundary. |

These entry points exercise bounded application slices in isolation.
The native radio, cryptographic boot, generic IRQ delivery and vendor task
scheduler are outside the comparison. [Stage 7 observations](../../../docs/VIRTUAL_LAB.md#stage-7--stock-subscription-recovery-and-deeper-firmware-checkpoints)

## Chip start with two cores (macOS lab, 2026-12-29)

This replaces the stop at PORD described in Stages 4 to 7 for whole-image
runs. The bounded function harness above is unchanged and stays the source of
the gesture comparisons.

`soc.py` in the private macOS lab models both cores of the QPG6200. Each runs
its original firmware: the application image from its vector table and the
radio core from `0x1001f800`, which both images contain byte for byte. Both
images reach `main`, start FreeRTOS and create the CHIP, THREAD, BLE, APP and
(E2490) `rotaryServerTask` tasks. They run 5 s of virtual time without an
assert or a reset, and repeated runs end in the same state.

| Part | Basis |
| --- | --- |
| Core mailboxes, wait timers, ADC conversions, calibration pointer | Public SDK 2.0.2, confirmed by the firmware's own accesses |
| NVIC with 3 priority bits | Checked by the firmware's FreeRTOS port at start |
| Secure Element `0x03010400` = SHA-256 compression | Standard initial state and padding in the captured input |
| Calibration values, 25 °C, 3.0 V, pins high, chip revision 5, update marker `0x58` | Inputs chosen by us |
| Radio analogue results, Secure Element delays and one unknown command | Hypotheses |
| Over 100 other registers | Read as 0, listed by `--full` |

Level: original firmware emulated. It says nothing about instruction timing
or a physical device.

### Pins and sleep

The model also delivers GPIO edges as interrupts, so a pin change reaches the
Switch event request through the original driver, tasks and timers. Fabric
count, groups and the selected group are supplied by the host.

With the main core kept awake, 47 of 47 E2489 cases and 48 of 53 E2490 cases
give the same events as the bounded harness. With the core sleeping it is 39
and 46. Harness conventions that do not hold in the live image: a fixed 20 ms
sampling grid, a chosen order of work in the same tick, and a group selection
that changes at once.

Deep sleep is optional and off by default. The original power-down and restart
path runs, but the wake-up latency, the 1 ms entry threshold and register
retention are assumptions. Results out of deep sleep depend on that latency;
see step 4 of the [fidelity plan](../../../docs/VIRTUAL_LAB_FIDELITY.cs.md).
