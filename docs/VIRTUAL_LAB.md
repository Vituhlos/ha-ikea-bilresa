# BILRESA Virtual Lab

Research and engineering plan, 2026-12-07. The input snapshot is the dirty
`agent/panel-0.6.1` worktree at `2d79009`, including the existing rc.8 follow-up.
Stage results and timings below were measured on Windows on that snapshot, before
the later product commits up to `2adbccd`; the 2026-12-29 macOS rechecks are in
[PROJECT_STATUS.md](../PROJECT_STATUS.md). The path from here to a calibrated
emulation is in [VIRTUAL_LAB_FIDELITY.cs.md](VIRTUAL_LAB_FIDELITY.cs.md) (Czech).
The lab is independent of product changes and the stable release. [Gate D](DEVELOPMENT.md#gate-d-evidence-for-device-facing-behaviour) still requires a real cover-stop run (P1 Run A).

## Existing layers and trust boundaries

1. `recording.py` validates `bilresa-lab-run/1` and `/2`. Electrical operations
   use integer ticks with explicit tick scale and tie order. The E2489 and
   E2490 profiles model different devices. `FirmwareEventIntent` describes a
   firmware request and has no real Matter event number or wall clock.
2. `session.py` schedules the profiles, `delivery.py` injects modeled delays,
   drops, duplication, outages and malformed counts, and `harness.py` feeds the
   real coordinator at its event entry point. Production parser, engine and
   bindings operate on an offline HA facade. Its clock/scheduler explicitly
   order same-tick operations. The task queue drains coroutines synchronously.
3. Service spies, timeline and target registry separate requests from state
   reports. The temporal light adds synthetic physical brightness. Native light
   groups and heterogeneous multi-target bindings exercise different behavior.
   Covers/tilt, media, fans, climate and number models exist. Scripts, scenes,
   automations, the real area/device registry and network paths require isolated
   HA or additional explicitly modeled scope. A fake device service acceptance
   is not an actuator result.
4. Fuzz, minimizer, sweeps, metamorphic relations and `lab_diff.py` already share
   the recording. Trace replay uses captured reports and enters the binding
   layer. It cannot infer electrical operations or reconstruct packets or
   multi-target brightness trajectories. The previous rc.8 timing benchmark
   exercises decoded rotation while modeling target physics.
5. The existing external `arm_compare.py` orchestrates original instructions in
   AppContainer. Harness time, GPIO/encoder samples, timers and selected driver
   calls are host controlled. Firmware binaries, provisioning, raw logs and
   research archives stay outside the workspace. A held-out match is scoped to
   the exact image and experiment convention. The simulator is not the ARM CPU.
6. Existing isolated HA tests exercise real registry/service/script behavior.
   At the baseline the fast Lab has no Matter Server or Thread radio. Stage 2
   runs its networked layer outside the fail-closed fast harness.

## Fresh baseline

Host Windows, existing Python 3.14 test environment. Reuse the same workload
and seeds before and after each change. These small audits do not supersede
historical large campaigns or represent production code coverage.

| Measure | Fresh input and result |
| --- | --- |
| Coverage | `tools/lab_coverage.py --v1 0:12 --v2 0:12 --corpus --experiments --probe-faults 0:8` in 47.1 s. Reached files 1,977/2,928 statements, 479/976 branches. In Lab scope 1,907/2,721 statements and 476/912 branches (65.6% combined). |
| Mutation | `tools/lab_mutate.py --sample 8 --seed 0 --jobs 3` in 109.0 s, 54 checks, 3 killed, 2 reached survivors, 3 not reached, no timeout. Score 0.375 overall, 0.60 reached. |
| Behavioral oracle gaps | Reached survivors include initial command authority and volume rounding. Key uncovered functions in this campaign include cover stop retry, adaptive-light switch sequencing and hold/ramp startup. Target effect checks have preconditions and mark nonapplicability. Real transport, UI, config-flow and admin trace exports need higher layers. |
| Reproducibility | 6/6 existing corpus signatures reproduced. Three runs of v2 effects seeds 0–3 produced identical four digests. |
| CPU and memory | Four-case medians 1.792 s wall, 1.766 s Python CPU, 4,720,865 peak traced Python bytes in a separate run. Thirty source-identity scans took 2.588 s. cProfile on the batch attributed 2.102 of 6.629 instrumented seconds to 12 source identity scans, and 1.083 s to recomputing decoded actions from bus history. Peak Python allocations exclude native RSS and process launch. |
| Original firmware | One dual-device input, E2490 four encoder impulses and E2489 endpoint-1 click. Both matched in the local sandbox through the existing orchestrator. |

## Firmware and emulator evidence

The locally held first-stage research analyzed both 1.9.15 production OTA
bundles. Its recorded inventory includes full Matter and secondary Zigbee
application images, an application bootloader and a Secure Element update.
A fresh sandbox run used the local E2489 and E2490 Matter application images,
748,544 and 757,248 bytes. The E2490 teardown identifies QPG6200L on the
examined unit. The E2489 image has QPG6200-family evidence; exact package suffix
on a physical E2489 and other revisions are unverified. Qorvo documents an
application Cortex-M4F and separate RF real-time processor and Secure Element.
[Qorvo product data](https://www.qorvo.com/products/p/QPG6200L) · [Qorvo architecture](https://www.qorvo.com/design-hub/white-papers/secure-trust-in-iot-with-qorvos-qpg6200#page=3) · [E2490 teardown](https://lightofshadow.bearblog.dev/failing-to-hack-an-ikea-smart-remote/)

The published flash map separates SEC, application and provisioning; the local
OTA analysis found separate vector tables and a Thumb reset handler in each
application. The current harness executes selected handlers using modeled I/O.
Both local images matched the registered SHA-256 values. A fresh string scan
found FreeRTOS, QPG6200 and OpenThread markers in both images. Together with
the vendor SDK, this supports a FreeRTOS lineage. The exact scheduler version,
build configuration and production execution paths remain unverified. Boot ROM, trusted
startup, actual hardware mapping, interrupt sources, sleep/restart timing, NVM
layouts and production provisioning are open. [Published flash map](https://kb.segger.com/Qorvo_QPG6200) · [SDK example applications](https://qorvo_sdk.gitlab.io/public/devkits/qpg6200-iot-sdk/QPG6200-IoT-SDK/2.0.0/sphinx/docs/EXAMPLE_APPLICATIONS.html)

| Tool | Decision and qualifying experiment |
| --- | --- |
| Unicorn | A fresh synthetic Cortex-M4 Thumb probe produced the expected MMIO write and rejected the same address once unmapped. Continue the existing bounded original-instruction harness and compare interrupt traces before expanding I/O scope. [Unicorn hooks](https://github.com/unicorn-engine/unicorn/blob/master/docs/Hooks.md) |
| Renode | Candidate for board/peripheral architecture. Its published Silicon Labs models describe a different SoC. Require synthetic reset/SysTick parity, a Qorvo board memory description, then first unmapped-access inventory before proprietary application experiments in a sandbox. [Renode platform descriptions](https://renode.readthedocs.io/en/latest/basic/describing_platforms.html) |
| QEMU | QEMU 10.0.13 on MPS2 AN386 entered the synthetic Thumb reset vector and exited through semihosting with status 0. This qualifies the reference core/reset probe. The QPG6200 board, boot ROM and MMIO remain separate. [QEMU board reference](https://www.qemu.org/docs/master/system/arm/mps2.html) |
| Ghidra | Static inspection sidecar for vectors, call graph and candidate scheduler/peripheral routines. Compare against LLVM disassembly and sandbox observations. Any workspace created with vendor binaries remains external. [Ghidra import documentation](https://github.com/NationalSecurityAgency/ghidra/blob/master/Ghidra/Features/Base/src/main/help/help/topics/ImporterPlugin/importer.htm) |
| Matter.js and connectedhomeip | Use pinned Matter.js already present in the Matter Server image for an isolated Switch experiment. Keep connectedhomeip/chip-tool as an independent interoperability check. Require test credentials, actual commissioning and controller-observed events before declaring a protocol result. [Matter.js examples](https://github.com/matter-js/matter.js/tree/main/examples) · [connectedhomeip simulator guide](https://github.com/project-chip/connectedhomeip/blob/master/examples/all-devices-app/docs/testing.md) |
| OpenThread and OTNS | Prototype a POSIX simulated RCP and a border router on a local internal network. Qualify packet transport and rejoin separately. Simulated RF requires explicit oscillator, propagation and loss assumptions. [OpenThread POSIX simulation](https://github.com/openthread/openthread/blob/main/src/posix/README.md) |

## Capability matrix and stages

| Priority and layer | Evidence today | Completion criterion |
| --- | --- | --- |
| 0. Audit | Historical and fresh simulated evidence, original firmware recheck | Record scope, digest, coverage, mutation and performance inputs. Preserve integration and release state. |
| 1. Firmware comparison and performance | Simulated fast profile and sandboxed original handler results | One validated recording, versioned firmware observation report, explicit input horizon and unsupported operations. Compare observables and identify mismatches. Faster replay keeps digests and meaningful oracle results. |
| 2. Protocol virtual device | Device descriptor/events historically hardware-observed, protocol experiment separate | Commission both test identities locally, observe Switch events and monotonic server-assigned event numbers through real subscriptions. Verify Descriptor, feature maps, counts and clean reconnect. Then verify Matter Server and isolated HA ingest. |
| 3. Thread and lifecycle | Simulated delivery faults in the fast backend | Bring up a POSIX mesh and OTBR/RCP, verify isolated subscriptions through reconnect and border-router/server restarts. Distinguish injected IP faults from simulated mesh/radio conditions. |
| 4. Original boot and peripherals | Bounded original instruction execution; full boot unsupported | Establish a reset-to-main timeline, document MMIO writes and IRQ state, add independently checked peripheral models for GPIO/encoder, timers, indicators, power and NVM. Keep unsupported accesses visible. |
| 5. Hybrid and virtual home | Simulated targets, actual isolated HA registry and actions | Feed verified firmware intents to Layer 2, then exercise asynchronous service acceptance, execution and reporting in isolated HA. Cover grouped heterogeneous lights, covers/tilt, media and helpers plus scene/script/automation behavior. |
| 6. Debugger and interfaces | Existing trace/run/sweep, programmatic virtual tick advance | Publish stable versioned observation API with time domain per row. Each backend declares pause, step, breakpoints, watchpoints, registers, snapshots and restore individually. Prove restored replay equality. Use the same CLI/API for visualization and typed, resource-bounded MCP. |

Architecture: one recording and immutable input digest feed adapters. Adapters
return typed stage observations, per-device capabilities and an outcome. Keep
firmware request tick, protocol event number, controller receive time, decode
and HA lifecycle in separate fields and compare only shared observables. Keep
original-CPU execution behind its existing sandbox and protocol execution in
an independent offline/isolated process. A networked adapter must not run inside
the existing process guards. The WebUI/MCP can use the same validated contracts
without doing simulation or accepting shell commands.

## Falsifiable next experiments

- **Firmware:** both devices should match the existing held-out adapter on the
  dual-device scenario. The comparison must refuse histories for which the
  selected adapter cannot justify its time/order conventions.
- **Performance:** eliminating repeated scans should reduce profiler counts and
  improve median wall and CPU time with matching digests. Keep source identity
  fresh between reports and test unrelated bus events between decoded actions.
- **Protocol:** the controller should subscribe before the first gesture and
  observe pressed/released events from the Switch, on the expected endpoint,
  after commissioning with only test credentials. Matter-over-IP evidence is
  independent of Thread, RF and scale of real firmware ticks.
- **Coverage and quality:** add oracle stimuli for a reached survivor and check
  the mutant actually changes a checked behavior. A bounded property-based or
  coverage-guided pilot must beat seeded fuzz on matched budgets without
  changing evidence. Hypothesis and extra worker dependencies are deferred until
  that experiment has a precise failure oracle.
- **Physical boundary:** covers and light models can substantiate sequencing,
  target decisions and command lifecycle. Optical flicker, timing calibration,
  actual RF conditions and physical motion after transport loss still need the
  corresponding observations. P1 Run A remains open.

## Stage 1 results and reproduction

The new [firmware CLI](../tests/lab/agentlab/ARM.md) exports versioned model
observations and existing ARM plans, and compares caller-supplied logs. It
reports missing and invalid observations, rejects colliding aliases, and omits
raw harness fields from comparison diagnostics. A second sandbox run executed
the published synthetic `tests/fixtures/virtual_lab/switch_events.json` scenario.
Both original firmware models matched the expected harness observables. The
private logs remain in their normal external run locations.

The [Matter probe](../tools/virtual_matter/README.md) commissioned each virtual
identity in a loopback-only container with test credentials. Descriptor types,
semantic tags, Switch feature map and MultiPressMax matched the fixture-derived
layout (two E2489 endpoints, nine E2490 endpoints). Each controller subscription
received nine Switch events in order, covering the six gesture event types.
The numbers were 4 through 12 per isolated device. Protocol outputs used
synthetic payloads produced from the modeled firmware requests. Operational mDNS
in the loopback/container probes did not resolve the CASE peer, so the passing
configuration explicitly supplies the known loopback address to the SDK's peer.
This evidence covers secure device/controller interaction and subscription.
Matter Server service ingestion, HA discovery, battery, restart/resubscribe,
Thread, RF and conversion of firmware ticks to protocol wall time remain open.

`python -m tests.lab.agentlab.runtime_baseline --out runtime.json --profile runtime.txt`
repeats the four-seed workload. After reading each decoded event from its bus
slice and sharing one source identity per report, the observed median was
1.235 s wall, 1.219 s CPU and 4,706,970 peak traced Python bytes, versus 1.792 s,
1.766 s and 4,720,865 in the initial run. The same four digests and six corpus
signatures stayed equal. The profiler went from 12 to 8 source identity scans
and from 2.47 million to 1.71 million calls. Local load varied across runs, so
these times are indicative. The fixed coverage campaign stayed at 62.9% across
reached files and the same 951 missed statements and 497 missed branches. The
eight-mutant campaign still killed the same three mutants, with two reached
survivors and three not reached.

The emulator experiments ran outside the project runtime. The Unicorn test
used two synthetic Thumb instructions, `movs` and `str`, for MMIO. The QEMU
test used a zero-filled 64-byte vector table with stack `0x20001000`, reset PC
`0x41`, a Thumb `SYS_EXIT_EXTENDED` semihosting stub at `0x40` and an exit status
of zero. Neither test used an IKEA image. The original image work ran only
through the existing AppContainer harness. Renode and Ghidra were assessed from
source and existing research, without a new runtime experiment in this stage.

**Next stage.** Connect the same plan to a separately launched Matter Server
with a test-only identity and validate acceptance in isolated HA. Keep the
successful direct controller probe as a control for that integration.

## Stage 2 results and evidence

The Stage 2 runner launches two Matter.js nodes, stock Matter Server 1.6.1 and
standalone Home Assistant 2026.12.0. Docker gives the four containers a fresh,
internal IPv6-enabled bridge with no published ports. The stock server
commissions by mDNS discriminator. PASE, CASE, the interview and Switch reports
use Matter over IP. The isolated HA config flow loads the existing BILRESA
integration. The driver discovers controls and saves bindings through the
integration's public panel WebSocket commands, then reads actual HA entity states
through the HA WebSocket API. The integration uses its dedicated passive
WebSocket to the stock server in this experiment.

| Capability | Evidence and result | Limit |
| --- | --- | --- |
| Electrical inputs and timing | **Simulated.** Existing A/B and button operations feed the fast firmware backend. Both predictions also matched the original instruction harness on the same fixture. | Replay uses the 1 ms tick read from the firmware (1/1024 s before 2026-12-29); not measured on a device. Delivery timing and battery discharge remain uncalibrated. |
| Identity and firmware startup | **Protocol-level tested** for SDK development VID 0xfff1, separate serials and separate node storage. Reboot retained the wheel's node ID and event counter. **Static analysis** for the original boot chain. | Development attestation is scoped to the isolated server. No production attestation, provisioning or reset-to-main claim. |
| Switch surface | **Protocol-level tested.** Root PartsList, Generic Switch device type 0x000f, Switch cluster 0x003b, Descriptor tags, feature maps, MultiPressMax, all six event types and monotonically increasing event numbers. | Battery Power Source, channel switching on the wire and all triple-click/overflow boundary cases still need separate evidence. |
| Real HA effects | **Protocol-level tested.** Concurrent E2489 double-click and E2490 rotation progressed through subscriptions and saved bindings. Demo lights changed off to on and brightness 100 to 202. Changing step 10 to 5 live yielded 151. | Only demo lights and one demo cover were exercised. HA core Matter client reuse and production entity linking are separate tests. |
| Lifecycle | **Protocol-level tested.** E2490 restart, stock Matter Server restart, HA restart and integration reload each recovered both gesture paths with the existing nodes and bindings. An injected 250 ms delay of MultiPressComplete preserved the event stream and both target outcomes. | Thread topology changes and genuine same-event-number replay remain open. |
| Rotation interruption | **Protocol-level tested.** The server stopped after a credited notch but before batch completion. Brightness stayed at 126 during the outage. With the server started, the next whole batch reached 202 from 100. | The fixture withholds the rest of the first batch. Packet loss and retransmission inside a Matter exchange are separate phenomena. |
| Cover interruption | **Protocol-level tested** for the isolated transport and HA state, **simulated** for actuator behavior. The virtual button emitted InitialPress and LongPress. The cover entered opening, the stock server was stopped, and the cover left opening at 70%, below its travel endpoint. The reported position stayed stable for two seconds. | The fixture withholds LongRelease. It establishes release-independent behavior against the HA demo entity. Gate D and physical P1 Run A remain open. |

The default experiment and optional resilience phases are documented in the
[runner README](../tools/virtual_matter/README.md). Every run uses the fixture
digest and model ID. The report keeps firmware tick, playback elapsed time,
Matter event number and observer elapsed time, HA trace time and target-state
observation in their own fields. They have separate origins. HA's target poll
gives an upper bound on when the observer saw both effects. The timestamps
cannot establish physical end-to-end latency. The existing offline Agent Lab
scenario is reusable by the ARM adapter and the Matter playback adapter.

### Original firmware and emulator checks

| Layer | Evidence from Stage 2 | Next experiment |
| --- | --- | --- |
| Cortex-M4 reset | Renode 1.16.1 stepped the same synthetic flash binary used by the Stage 1 QEMU MPS2 AN386 test. Renode loaded SP 0x20001000 and PC 0x41 from the vector table, advanced to 0x46, and read R0=0 and R1=0x48 after three instructions. QEMU previously verified the semihosting exit. | Compare exception entry, vector relocation and SysTick against a synthetic program with a known IRQ outcome. |
| Executed BILRESA code | The local AppContainer ARM harness matched the switch-events scenario for both original Matter application images. This covers selected firmware handlers under modeled GPIO, timer and driver contracts. The Stage 1 standalone Unicorn control verified a Thumb MMIO write and unmapped access handling. | Identify the first unsupported register and its reset context. Build a peripheral model when repeatable accesses and required read values are known. |
| Boot and memory | Local OTA analysis shows a bootloader at 0x10013000, Matter application mapping at 0x1001F400 and separate Zigbee application mapping at 0x10189800. Application vector tables point inside their images and start with initial SP 0x20048000. The images use Thumb. The bootloader and SE update are distinct segments. | Determine handoff from the SEC region and ROM services before assuming a boot path. Inventory clock/reset, interrupt, timer and NVM access separately. Radio coprocessor and SE behavior require independent models and evidence. [Published flash map](https://kb.segger.com/Qorvo_QPG6200) |

Reproduce the two-device original-code comparison in the existing local ARM
sandbox with `arm_compare.py tests/fixtures/virtual_lab/switch_events.json
--name stage2-unique` and `BILRESA_REPO` set to this worktree. The sandbox
inputs and output stay local. The Renode experiment used the pinned
`antmicro/renode@sha256:7905c3295be5b35a934ddb353e43e47e64c073b97da248d378b13c664b9fb061`
image with `--network none`, mapped synthetic flash at 0 and RAM at
0x20000000, and used an NVIC at 0xE000E000. Monitor commands were
`sysbus LoadBinary`, `cpu Step 3`, `cpu GetRegister 0` and
`cpu GetRegister 1`. QPG6200 reset, SysTick parity and boot-ROM flows remain
unverified by that control. [Renode platform descriptions](https://renode.readthedocs.io/en/latest/basic/describing_platforms.html)


The separate [reset checkpoint probe](../tools/lab_reset_checkpoint.py) starts
from each genuine application reset vector with zeroed SRAM and unmapped
peripherals. Unicorn 2.1.4 reached the seventh instruction in both images
and stopped on a 32-bit write to `0x4100001c`. E2490 stopped at
`0x1005fdb0` and E2489 at `0x1005e774`. The register purpose, expected reset
state and side effects remain unknown. The probe never bypasses the access
or substitutes a zero read. This is a bounded **original firmware emulated**
checkpoint. It does not go through ROM, SEC or the application bootloader.

To reproduce, copy `tools/lab_reset_checkpoint.py` into a fresh path under the
existing external sandbox's `tools_ro` directory. From a host with that sandbox,
run `python sb.py tools_ro/lab_reset_checkpoint.py images/E2490-Matter.bin
<registered-sha256> --rw stage2_reset_wheel` and repeat for E2489 with its pinned
digest and a separate empty output directory. The digests are exposed by the
existing firmware profiles. The script emits addresses and status, with no
firmware bytes, values written to MMIO, or provisioning data. The AppContainer
provides process isolation. Use the same sandbox boundary as `arm_compare.py`.

### Test quality and performance

| Stage 1 miss | Stage 2 classification |
| --- | --- |
| `engine.py:323`, position zero guard | Outside the faithful fast-campaign path because of the recorded current-position attribute mismatch. Existing focused tests kill it. Probe the actual attribute path with wire traffic and keep the open attribute question explicit. |
| `binding.py:514`, initial command authority | Effectively equivalent for service effects under normal monotonic uptime. A fresh binding has no tracked target to retain, and accepted commands replace the deadline. The mutated initializer survived both suites. |
| `binding.py:958`, volume ceiling precision | Real oracle gap. A 40.6% ceiling can have a 41% acknowledgement. A later downward notch must issue 38% from this observation. Stock code issued 38% and the mutant issued 37.6%. The new service-output assertion kills it. |
| `binding.py:1933`, failed cover-stop callback guard | The fast campaign never fails a real service call after requesting a stop. Existing isolated unit cases kill it. The Stage 2 demo cover exercises a successful stop after transport loss. |
| `coordinator.py:245`, settings notification | Observer gap. The real HA dispatcher test verifies that listeners immediately see a disabled channel after the settings change. Removing the dispatch leaves the observed list empty. |

On the 54-check campaign the original eight mutants yielded 3/8 killed by the
fast Lab alone and 5/8 by the combined existing fast and unit suites. The two
new focused HA tests independently killed two more of those same eight.
The expanded 16-mutant seed-0 fast campaign stayed at 7 killed, 4 reached
survivors and 5 not reached. That gives 43.8% overall and 63.6% among reached
mutants. Fast coverage stayed at 1,977/2,928 statements and 479/976 branches
across reached files, or 65.6% combined in Lab scope. E2E scenario checks are
reported separately from these offline coverage figures.

A cProfile run put the hot path in virtual-time advancement, firmware timers,
fraction conversion and source identity. The bounded tick-fraction cache
candidate preserved all four digests. An interleaved comparison measured
0.804 to 0.864 s wall and 0.805 to 0.844 s CPU for the four-case batch, so the
candidate was removed. Next isolate scheduler and timer costs with the same
deterministic input and measure wall, CPU and peak allocations. Repeat with
`python -m tests.lab.agentlab.runtime_baseline --out runtime.json --profile runtime.txt`.

### Next gates

1. Obtain verified Power Source and channel-selection fixtures for both device
   layouts and check the matching subscription reports through the stock server.
2. Test duplicate Matter event identity through a documented retransmission
   or replay mechanism. Include both short and persistent subscription loss.
3. Validate HA core Matter reuse and registry linking, then add a production-free
   Thread/RCP and border-router gate with its own evidence matrix.
4. Identify the semantics of the first QPG6200 MMIO access and model only
   independently verified side effects. Keep the known-good synthetic reset
   control, the original handler comparison and true QPG6200 startup as
   separately reproducible experiments.
5. Formalize the record, simulator action and observation envelopes before
   exposing run control through WebUI or resource-bounded MCP.

## Stage 3 — firmware checkpoints and protocol fidelity

### QPG6200 reset and peripherals

The Qorvo SDK 2.0.2 identifies `0x4100001c` as `APPUC_RTGTS_SW`, bit 0.
The SDK's inlined `hal_reset_always()` clears it at application reset
to clear the software-ready-to-sleep flag. In both original images, the
seventh instruction from the application reset vector is
`str r3, [r1, #0x1c]` with `r1=0x41000000`, `r3=0` and no return address
in LR. The instruction is in the reset-entry path. The four recorded
prior RAM writes are stack stores from instruction 4.
[Register definition](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/2.0.2/Components/ThirdParty/mera/sw/sys_regmap/halprop_basic.h)
· [Reset setup](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/2.0.2/Components/Qorvo/HAL_PLATFORM/halCortexM4/xp4002/src/hal_defs.h)

The bounded peripheral model accepts only that observed 32-bit clear and
records the new flag. It models no sleep transition. Both images then
reached instruction 10, `ldr r2, [r3, #0x58]`, and stopped on the
32-bit read at `0x50000058`. The same public headers place Secure Element
mailbox RX/TX interrupt-enable fields in this word. The boot-dependent
read value, hardware state and downstream mailbox side effects remain
unknown. Unsupported MMIO still stops execution. Neither branch entered
(or bypassed) ROM, provisioning, SEC or a full bootloader.
[Startup sequence](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/2.0.2/Components/Qorvo/HAL_PLATFORM/halCortexM4/xp4002/src/default_handlers.c)

| System | Stage 3 evidence | Boundary |
| --- | --- | --- |
| Flash and RAM | **Original firmware emulated.** Verified read-only application flash, synthetic zeroed SRAM and original stack writes. Debugger can restore its CPU, RAM and modeled register state in process. | Erase/program, bootloader handoff, retention and persistent storage contents remain outside reset probe. |
| GPIO, encoder, buttons, LED | **Original firmware emulated** within the existing sandbox harness. The new group-contact fixture changes E2490 to channel 2. Both original handler runs match the fast model, including its selector-dependent Switch endpoints and indicator prediction. | The original peripheral registers and electrical waveforms are outside the handler harness. |
| NVIC and SysTick | **Simulated control.** Renode ran synthetic flash for 2 ms and delivered vector 15. The ISR changed a RAM sentinel from zero to 0x5a. | No QPG6200 board interrupt routing, clock tree or real-time scheduling conclusion. |
| Timers and RTOS | **Partial model.** Existing handler harness supplies selected timer/task contracts. | Active production timer queue, preemption, watchdog and RTOS startup remain unsupported in the debugger. |
| Sleep, wake, reset | **Original firmware emulated** up to the mailbox read with an explicitly modeled ready-to-sleep clear. | No wake or watchdog reset path, mailbox state model, or power consumption measurement. |
| Battery | **Protocol-level tested** for a synthetic Matter Power Source attribute, **synthetic** for the reported values. | Physical cluster placement, reported values, discharge and low-battery transitions await a sanitized observation. |

Local debugger use and synthetic controls are documented under
[Reset checkpoints and headless debugging](../tests/lab/agentlab/ARM.md#reset-checkpoints-and-headless-debugging).

### Two HA transports and a cross-backend recording

Both the dedicated passive WebSocket and HA's native Matter client passed
all 12 Stage 2 resilience phases on HA 2026.12.0 and Matter Server 1.6.1.
The runner creates a real `matter` config entry for the native path and
checks the active event source before crediting full phases. Matter Server
reported the same endpoint and event-ID order in all eight comparable
phases. Both light states matched across paths. No duplicate event number
was observed within these samples. Device/server/HA restarts reused nodes
and continued monotonically increasing event numbering. This leaves
controlled same-number replay and packet retransmission as separate tests.
The median time to poll both expected target states was about 1.02 s on
both paths, using separate batches of eight full-playback phases. That
interval includes firmware playback and HA polling. It is not a native
client delivery latency measurement.

The `switch_channel.json` recording asks the wheel to press and release
its group contact before its first rotation. The matching original and
fast firmware predictions change the rotation endpoint to 4 and the
center-hold endpoint to 6. The separate Matter Server and native HA client
observed the route for channel 2. Brightness changed from 100 to 202 and
the pair's double click switched on its own demo light. The report
comparator joins by recording digest and actor, compares observable
endpoint and event-ID sequences, and keeps imported original firmware
status separate. A common time base for ARM instruction indices, model
ticks, protocol event numbers and wall time would be misleading.

The opt-in `--synthetic-battery` experiment reported 166 → 126 half-percent
units for both nodes through the stock Matter Server. The runner also
checks Switch NumberOfPositions and CurrentPosition through the stock
server independently of the gesture stream. For the cover trial the pair
remains at CurrentPosition 1 while held. It still stops upon server loss;
the demo outcome is a Gate D laboratory observation. P1 Run A remains open.
[Commands and report formats](../tools/virtual_matter/README.md)

### Thread and RF

The pinned OTNS playground runs genuine OpenThread FTD and MTD stacks
using simulated radio transport. With Docker networking disabled, the
SED joined the virtual BR in the same partition and reported child mode
with RX-off. Its ICMPv6 probe reached the BR in 25 simulated ms, got no
reply when the parent's radio was off, and reached it again in 10 simulated
ms after radio recovery. The outage is explicit RF model manipulation.
Latency depends on the simulator settings and seed. The test addresses the
BR from within the mesh. It does not verify its infrastructure forwarding,
Matter commissioning over Thread, or physical RF. The next practical gate
is bidirectional IPv6 forwarding to a test application, then Matter
discovery and CASE through that same simulated link.
[OTNS radio and host commands](https://github.com/openthread/ot-ns/blob/main/cli/README.md)

### Test strength and runtime

The seeded 16-mutant fast campaign yielded 7 killed, 4 reached survivors
and 5 unreached. Stage 2 already supplied a direct oracle for the volume
ceiling mutant. Initialization of command authority remains without a
demonstrated service effect before any command. The existing fallback
unit test observes the counter missed by the fast campaign. The new
stuck-button release test checks the one-hour cap on the emitted duration:
the exact 3,600,001 ms mutant fails against the 3,600,000 ms expectation.
The covers and connection repairs still require targeted coverage;
one real transport outage does not exercise every retry branch.

Fast-scope coverage stayed at 65.6% combined, with 1,977/2,928 statements
and 479/976 branches reached across reached files. Source identity scanning
now filters excluded paths before querying the filesystem. The four-case
batch preserved all behavior digests and changed from 1.489 to 1.228 s
median wall time and 1.359 to 1.203 s CPU in the two local samples. Thirty
identity scans took 2.616 and 2.252 s. Peak traced allocations stayed at
about 4.71 MB. Loads varied; these are workstation measurements.

## Stage 4 — unified experiments and evidence

The local engine runs existing Lab adapters under a shared catalog entry and
compares only their common observables. For the two-device Switch recording,
Fast Lab, the original-instruction ARM harness, the secure Matter.js device
probe and isolated HA all observed nine events per device. All 12 pairwise
actor comparisons matched endpoint and event-name order. The original harness
also returned its own stricter verdict for both devices. Full timelines,
payloads, timing and side effects stay in their respective backend artifacts.

| Capability | Stage 4 observation | Boundary |
| --- | --- | --- |
| Original boot path | Both pinned images ran through 16 application instructions and reached instruction 17, the first unsupported access with the explicit mailbox IRQ model. Snapshot restore and re-stepping returned the same checkpoint and register state. | The scoped probe starts at the application vector. Boot ROM, provisioning, SEC authentication and application verification are outside this run. |
| IRQ configuration | **Original instructions + modeled register.** Both images read the supplied value at `0x50000058`, set RX enable, read it back, then set TX enable. All four initial 2-bit patterns reached the same next read at `0x4100115c`. | Power-on register value is unverified. Only the documented IRQ enable fields use the supplied scenario state. The local interrupt mask, mailbox payload, command and status registers remain unsupported. |
| Thread application path | **OpenThread simulation.** A sleepy child exchanged real IPv6/UDP datagrams with a separate loopback process via the modeled BR route. The child changed parent and continued external traffic. Disabling only the BR preserved a local ICMPv6 exchange while external UDP stopped. External UDP recovered when the BR returned. | OTNS host forwarding requires an outbound tuple. Host-initiated packets worked on that tuple. The Thread CLI stopped displaying binary text at NUL even though the receive count was four bytes. This path does not provide general IPv6 ingress, multicast Matter discovery or binary-safe delivery to a Matter application. |
| Protocol replay | Two deliberate secure unfiltered subscriptions returned the same nine retained Switch identities. Applying the next event number as `EventMin` yielded none. The controller event bus emitted the repeated numbers when explicitly instructed to emit the priming report. | Default stock sustained subscriptions apply their existing event watermark. Explicit priming reports are a different observation from normal client reconnect. |
| Stock server retention | Both nodes reported numbers 4–12 in explicit reads. After server restart and new playback, explicit reads returned 4–21 with identical number and timestamp across reads. Filter 22 returned zero. The normal observer saw only 13–21 during that playback. | The stock explicit read replies are request-scoped. The evidence does not require the server to synthesize or broadcast a historical event. |
| Client deduplication | **Synthetic injection at the WebSocket boundary.** A test relay replayed genuine captured frames, including a previous event after reconnect/reload and across Matter Server and HA restarts. On each HA path all 12 phases passed. Each path counted 15 more `repeated_event` rejections in BILRESA and zero additional actions. | Identity includes node, endpoint, cluster, event ID, event number and timestamp. The same number with a new timestamp is a separate case. This test preserves identity and exercises the bounded BILRESA seen-event tracker. |
| Discover, execute, catalogue | `engine` declares input types, clock and observable scopes, and writes each invocation to a separate local run directory. `research` generated a known violation at seed 107 and reduced it from 14 operations to 4 while retaining the same oracles. It also reran a previously minimized corpus entry. | The wire adapters use fixed target/binding fixtures or electrical playback. Thread runs its own topology scenario. Current automatic minimization uses Fast Lab oracles. Original ARM verdicts can be catalogued, but a separate external mismatch reducer is pending. |

### QPG6200 register evidence

The public Qorvo SDK 2.0.2 defines `0x50000058` as
`ESEC_MB_CONFIGURATION`, bit 0 `TXINTEN` and bit 1 `RXINTEN`. It enables
the two flags by read-modify-write in `hal_reset_always()`. In both pinned
images the model produces IRQ-config read, write, read and write at
instructions 10, 12, 13 and 15. With the explicit seed 1 these are 1, 3,
3 and 3. The next `ldr.w` addresses the local RX interrupt route mask group
at `0x4100115c`. The named mask includes RX, TX and tamper routing bits and
the SDK writes RX via a 32-bit RMW. Current evidence does not determine the
word's real initial contents, so execution stops there. SDK code later
references VTOR, FPU setup and a POR/wake decision. The existing bounded
handler harness remains the direct path for original gesture code.
[Generated register definitions](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/d5fa7e989398dbed609554458645850c629529b5/Components/ThirdParty/mera/sw/sys_regmap/halprop_basic.h)
· [SDK reset handler](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/d5fa7e989398dbed609554458645850c629529b5/Components/Qorvo/HAL_PLATFORM/halCortexM4/xp4002/src/default_handlers.c)
· [Application bootloader handoff](https://qorvo_sdk.gitlab.io/public/devkits/qpg6200-iot-sdk/QPG6200-IoT-SDK/2.0.2/Applications/Bootloader/README.html#application-launch-process)

The debugger accepts a bounded versioned plan with instruction budgets,
breakpoint/watchpoint updates, snapshots, restore, state diff and stopped
inspection. Reports embed the plan and initial model config. Snapshots
are in-process CPU, RAM, peripheral config, fault/stop state and debugger
controls. PC, SP and LR traces aid call-site inspection; a generic
firmware call-stack unwinder and a real interrupt/timer controller remain
unsupported. See [Stage 4 debugger plan](../tests/lab/agentlab/ARM.md#stage-4-deterministic-debugger-plans).

### Protocol boundaries and next gate

The UDP bridge runs the pinned OTNS simulator and a loopback-only echo service
in the same Docker namespace with networking disabled. Two distinct faults
are tested: disabling the original parent, then disabling the BR while the new
parent remains available. The host only saw the initial, alternate-parent and
recovery probes. After a successful mesh-originated flow the host sent an
extra downlink without a second request, which the sleepy child read after
virtual time advanced. The binary control demonstrates the CLI presentation
limit; it does not imply the radio or UDP corrupted the bytes. A native
simulated RCP and OTBR with real IPv6 routing and Matter discovery constitute
the next gate for commissioning over Thread.
[OTNS host mapping implementation](https://github.com/openthread/ot-ns/blob/633ca278371f58dbc68984e56c7c9a867e53d7b4/simulation/sim_hosts.go#L130)
· [Connected Home over IP OpenThread CLI integration](https://project-chip.github.io/connectedhomeip-doc/examples/shell/README_OTCLI.html)

For replay, the secure probe, stock read, and synthetic WebSocket tests
distinguish three boundaries. The stock client watermark can exclude older
events before emission. The controlled controller can emit those events
when deliberately resubscribed without the filter. The unchanged native HA
client and dedicated WebSocket both let the explicit relay frames reach
BILRESA, whose diagnostics recorded the rejects. The paired replay test
depends on the exact retained double-press frame rather than copying an
event number onto a freshly generated event.
[Stock read command](https://github.com/matter-js/matterjs-server/blob/v1.6.1/docs/websockets_api.md#read)
· [Matter.js subscription APIs](https://github.com/matter-js/matter.js/blob/v0.18.1/docs/MIGRATION_CONTROLLER_018.md)

### Runtime and regression evidence

An exact integer-time conversion and per-assumption tick parsing cache was
tested against the unchanged clock. With four reference seeds, ABBA order,
the same scratch checkout and the same Python environment, all four behavior
digests stayed equal. Median wall went from 1.110 s to 1.234 s and CPU from
1.078 s to 1.156 s. Peak process working set measured from inside the
benchmark process went from 154,617,856 to 154,400,768 bytes. Traced Python
allocations stayed around 4.77 MB. The candidate was removed after measurement.

The same 16-mutant, 54-check campaign captured 7 mutants, with 4 reached
survivors and 5 unreached. Targeted pinned Linux HA tests separately killed
the unreached ramp-unsubscribe and failed-cover-stop-retry mutations. The
eight event-deduplication tests separately killed three controlled mutations
covering duplicate admission, timestamp identity, and shutdown persistence.
The fast campaign did not distinguish four reached mutations. The duration
cap needs input near the one-hour boundary, already covered separately by
the Stage 3 focused HA regression. The fallback counter needs a diagnostic
assertion before the first fallback. The volume rounding change needs an
externally reported fractional value near the configured ceiling. The
initial command-authority deadline needs a fresh target report near clock
startup to discriminate 0 from 1 second. That last behavior is still
an unconfirmed test hypothesis. The other unreached paths were
`observe_position(0)`, settings-dispatch notification and the connectivity
repair. None of those was established as equivalent.

These cross-layer checks do not change the fast campaign score. The
synthetic cover and replay experiments remain separate from physical evidence.
**P1 Run A remains open.**

[Stage 4 reproduction commands](../tools/virtual_matter/README.md#stage-4-local-engine-and-transport-experiments)

## Stage 5 — native Thread transport and firmware campaigns

| Capability | Evidence and result | Boundary |
| --- | --- | --- |
| QPG6200 interrupt routing | **Original instructions and an explicit peripheral model.** Seeds 0 and 7 produced 1 and 7 in both images. All four runs stopped at instruction 21, reading SCB VTOR (`0xe000ed08`). | No reset-word assumption by default. The IRQ-route mask has no CPU interrupt delivery model. |
| E2490 center/group boundary | **Original firmware emulated.** At center offsets -20, 0 and +20 ticks around the group scan, original output endpoints were `3/3/6`, `3/6/6`, and `6/6/6`. The external stricter verdict also matched each case. | A scan-grid experiment with assumed firmware ticks. |
| Firmware campaign | **Simulated and original evidence retained separately.** Explicit provenance, bounded differential rechecks, a first-divergence catalog and a reproducer reducer. | Real boundary cases matched. Reduction was exercised with controlled differences in the test suite. Confirmation and regression promotion remain operator decisions. |
| Local API | **Local execution.** Versioned JSON submission, allowlisted adapters, immutable run directories, run-ID lookup and host timing for initialization and adapter execution. | Short-lived synchronous runs. Container CPU/peak RSS, live debugger, persisted snapshots and remote sessions require separate contracts. |
| Virtual Thread | **Simulated transport.** Native POSIX virtual radio and OTBR build from pinned public source, with isolated infrastructure client, packet-capture and SRP controls. See the run result below. | Native Matter commissioning and HA events over this path require a separate Thread-only Matter application and service registration. |

A Thread-only Matter endpoint has to route its UDP packets via its own TUN
interface, with a separate radio transport, and register lifecycle-appropriate
commissionable and operational DNS-SD records. The existing Matter.js test
can bind an IPv6 listener to a single interface address, but its normal
advertiser is mDNS. The generic connectedhomeip Linux backend uses the system
OTBR through D-Bus. Running it in the current infrastructure container would
not prove that its application packets crossed the virtual Thread mesh. An
isolated second OT daemon and TUN makes the route testable by comparing the
Matter flow on the controller LAN and BR TUN. A direct-address handshake should
precede DNS-SD commissioning and should be recorded as its own gate.
[OpenThread POSIX simulated RCP](https://github.com/openthread/openthread/blob/c48b28891cc2e40daf83578847f52ec7b8401056/src/posix/README.md)
· [OTBR upstream simulation](https://github.com/openthread/ot-br-posix/blob/21e93b2dbce817655e0659313278f4a50030c897/tests/scripts/rcp-simulation)
· [Matter.js network configuration](https://github.com/matter-js/matter.js/blob/d9f6f07727326a56ee1dceddabc59df007049611/packages/node/src/behavior/system/network/NetworkServer.ts)
· [connectedhomeip Linux Thread backend](https://github.com/project-chip/connectedhomeip/blob/06523c22640ceb8b89f9a11ff2325a4481a178a3/src/platform/Linux/ThreadStackManagerImpl.cpp)

### Quality and reproducibility

The 54-check campaign reproduced **7/16 killed, four reached survivors and
five unreached** at seed 0. A separate seed 5 sample yielded **15/24 killed,
six reached survivors and three unreached**. Both use the same check list.
Fast-scope statement-plus-branch coverage remained **65.6%**. The principal
survivor dispositions are covered in the Stage 4 evidence. A new focused
test exercises the distinction between reading an initial device value and
granting authority to an outgoing command. All three stimulus times passed in
the current integration. All three failed with the exact authority-deadline
mutation mounted in an offline Linux container. That focused kill remains
outside the fast score.

In the 24-mutant sample, the reachable hue-wrap mutant needs a boundary
oracle across 359/0 degrees. The shared-temperature aggregation needs
heterogeneous active targets and a combined-state oracle. The scroll epoch
needs overlapping input and a delayed task. The rate-limit arithmetic
mutation touched a diagnostic field, so the oracle needs the reported wait
and service-timing trace. Attribute update validation needs malformed rows,
and the stale position cache needs a public post-reset state transition.
These are unverified hypotheses for the expanded sample. No surviving mutant
was established as equivalent.

Profiling the same four Fast Lab seeds identified time advancement and code
identity scans as major costs. Filtering by suffix and excluded paths before
the filesystem check removes redundant stats without caching a previous
checkout identity. Medians in the paired same-process test were 1.889 to
1.193 s wall and 1.711 to 1.109 s CPU. All four behavior digests were equal.
The 12-scan isolation measured 1.730 to 1.321 s wall. The initial cProfile run
measured 4.71 MB peak Python allocations, which is not whole-process RSS.
Docker sharing and timer changes remain unverified performance ideas.

A clean archive of the release commit at `2d79009` showed the same three
mypy errors as the active tree using the project Python environment. The
global Python 3.13 tool environment passed both trees but is a different
type-check environment. Keep the two results distinct. A possible future
checkpoint sequence is (1) prior product fixes and captures (2) offline
Lab tooling and test fixtures (3) isolated Matter and HA harness (4) native
Thread build and probes (5) reset catalog and debugger (6) research API and
validation. Stage each only after reviewing its exact file or hunk set and
excluding captures and external firmware data.

[Commands](../tools/virtual_matter/README.md#stage-5-firmware-campaigns-and-native-thread)
· [Register catalog](../tests/lab/agentlab/ARM.md#stage-5--qpg6200-application-reset-register-catalog)
· [Project status](../PROJECT_STATUS.md)

The native OTBR runtime directly verified forkpty/Spinel, an MTD sleepy child,
IPv6 UDP in both directions and SRP-to-mDNS discovery on the infrastructure
interface. The two payloads appear on the BR's Thread TUN and Ethernet
captures. The isolated Matter over IP run separately matched all six shared
Switch comparisons. Its Fast, Matter and HA adapter wall times were
5.683, 15.233 and 47.853 s. Controller and container resource totals were not
inferred from orchestrator-only CPU. No physical test was recorded.

The native failure stimulus is a temporary blackhole route to the
infrastructure client's IPv6 /128. The sleepy child stayed attached.
The outage token arrived on wpan0 and was absent on eth0. Removing the
route restored the second UDP exchange. This isolates a forwarding
failure. The earlier OTNS controls exercise parent changes and BR loss.

## Stage 6 — Matter over simulated Thread and automated discovery

| Capability | Observed evidence | Remaining boundary |
| --- | --- | --- |
| Real Thread application route | Separate network-none endpoints use OpenThread POSIX TUN and a simulated RCP over Unix Spinel. Both development devices registered SRP. Stock Matter Server found them by mDNS and commissioned both with their actual device storage and PASE/CASE sessions. | Thread was provisioned first with the disposable dataset. The experiment does not cover Matter handing off Thread credentials during onboarding. |
| End-to-end HA | Native HA Matter client and the production integration resolved both Switch layouts, subscribed, received nine real events per device and applied the electronic-input playback. Pair demo light went off→on and wheel brightness went 100→202. | Simulated targets and application inputs. Gate D physical P1 Run A remains open. |
| Packet proof | One run captured E2489 52 requests / 42 replies and E2490 57 requests / 49 replies as distinct matched IPv6 tuples and exact UDP payloads on both `eth0` and `wpan0`. The two endpoint containers had only loopback and Thread TUN. | Matching the opaque payload tracks the datagram across interfaces. It does not decode a Matter event inside that datagram. |
| Sleepy nodes and route fault | Both sleepy nodes commissioned and ran the initial HA scenario. Under an injected router blackhole a previously successful Matter read timed out. The same historical events could be read again after restoring the route. An immediate second scenario once did not finish its subscription event stream within 25 seconds. | Full Thread reparenting, BR-process failover and long-running subscription recovery remain separate checks. |
| Application reset | Both registered original images provide a VPP encoding of `0x1001f600`. The SDK handoff profile reads that value and writes the vector mirror. Original execution stops reading CPACR at instruction 28. A separately labeled watchdog-zero hypothesis reaches CPACR at instruction 24 without the mirror write. | Initial physical VTOR under each reset class remains unmeasured. Full boot and Secure Element decisions stay outside the model. |
| Research campaigns | Deterministic bounded electrical programs cover dual contacts, release timing, reversal, channel changes during rotation and hold, irregular rotation, batching and intersecting timers. The trusted external ARM sandbox compares independent batched actors and the catalog stores seed, provenance and verdict. | Matching the current harness operation grid does not establish hardware tick duration or scheduling. |
| Quality and performance | Fast campaign 7/16, focused behavioral reference 10/16 and union 15/16 on the same mutation sample. Combined fast-scope coverage 65.6%. Five same-workload model-plan digests were identical. Median batch wall 3.539→2.140 s, CPU 2.914→1.859 s, wall standard deviation 0.480→0.762 s and peak traced Python allocations 577,612→134,892 bytes. | Full process-tree RSS remains unmeasured. These timings isolate the model planning stage and exclude original sandbox execution. |

The initial radio experiment with separate Docker IPv4 multicast interfaces
showed emitted packets without reception in the other namespace. Moving the
simulated transceivers into one loopback radio domain and using separate
Unix Spinel channels preserved the separate endpoint TUN and avoided the
bridge multicast behavior. Using the BR's on-link prefix for the
infrastructure source kept return traffic within the routing policy. The
readiness/playback socket volume is distinct from the radio volume. It
carries input controls and readiness only. Neither socket volume gives
the endpoint an IP path to the controller.

The local API offers request validation, launch, result lookup, comparison,
campaign status, cancellation at the batch boundary, signature lookup,
and a selected-case reproduction bundle. Raw ARM firmware, scratch PCAPs
and disposable fabric identity material stay outside version control.
No physical result was recorded.

[Commands](../tools/virtual_matter/README.md#stage-6-matter-over-simulated-thread)
· [Reset profiles](../tests/lab/agentlab/ARM.md#stage-6--application-handoff-profiles)
· [Behavioral mutation reference](AGENT_LAB_COVERAGE_MUTATION.md#stage-6-behavioral-mutation-reference)
· [OpenThread POSIX API](https://github.com/openthread/openthread/blob/c48b28891cc2e40daf83578847f52ec7b8401056/src/posix/README.md)
· [Matter.js 0.18.1 advertiser lifecycle](https://github.com/matter-js/matter.js/blob/v0.18.1/packages/node/src/behavior/system/network/ServerNetworkRuntime.ts#L253-L290)
· [Connected Home IP Linux example platform](https://github.com/project-chip/connectedhomeip/tree/master/examples/platform/linux)

The 100-seed campaign ultimately returned 100 strict original-harness
matches, 26 E2489 and 74 E2490. The first run completed 80 comparisons and
timed out for seeds 40–59 in one batch. Repeating precisely those inputs
in two batches of 10 completed all 20. No scenario was refused or left
incomplete after the retry. No newly observed difference required a
minimized reproducer. The retryable starter batch consumed 713 s and the
two recovery batches 173 s total on this workstation.

A complete sleepy negative-control run blocked five infrastructure
datagrams with zero matching destination datagrams at the TUN during the
controlled outage. Explicit history reads returned the same nine event
numbers after route recovery. Immediate action playback did not reach both
HA target states within 15 seconds. A stock Matter Server restart restored
end-to-end playback with nine events per node and both target actions. The
initial sleepy event-to-capture time correlation put the nearest preceding
endpoint transmission 2.7–15.4 ms before the Matter Server observer's
timestamp. It is an upper-layer timing correlation, not a radio latency.

## Stage 7 — stock subscription recovery and deeper firmware checkpoints

Two isolated experiments commissioned E2489 and E2490 with stock on-network
discovery. Both endpoints used the simulated Thread transport and a 300 ms
OpenThread poll period. The runner installed a bidirectional host-route
blackhole for E2490 and made no Matter reads during the cut. In each trial
11 UDP datagrams reached the router on Ethernet and zero reached the outbound
Thread TUN. In the reverse direction 10 datagrams reached the TUN and zero
passed to Ethernet. The stock Matter Server created a new subscription for
the same node after routing returned. HA then observed new Switch events
and exercised both virtual targets.

| HA source | Stock subscription before → after | Initial interval / timeout | Time from route restore to new subscription |
| --- | --- | --- | ---: |
| Dedicated passive WebSocket | `9851ab26 → 9851ab27` | 69 s / 107 s | 10.66 s |
| HA Core Matter | `4fc0cc59 → 4fc0cc5a` | 67 s / 105 s | 9.44 s |

The Stage 6 trace shows that an active Read launched into the cut stayed
in flight after the test WebSocket timed out. A separate Read succeeded on
the same CASE session after restore, then the original exchange exhausted
MRP retries and the controller recorded the node offline and ended the
session. The original subscription had a 99 s timeout and the offline
entry came about 31 s after subscription establishment. The Stage 7
regression waits beyond the negotiated interval with stock autonomous
traffic. An explicit historical Read is a separate control before and
after recovery. It helps establish retained event numbers; the fresh
subscription ID and HA action are the recovery oracles. These runs
observe monotonic fresh event numbers after recovery. They did not elicit
a passive retransmission of an already delivered event number. Stage 4
same-number WebSocket replay evidence continues to describe injected
traffic. [Pinned Matter.js exchange code](https://github.com/matter-js/matter.js/blob/v0.18.1/packages/protocol/src/protocol/MessageExchange.ts#L647-L676)
[Subscription timeout code](https://github.com/matter-js/matter.js/blob/v0.18.1/packages/protocol/src/action/client/subscription/PeerSubscription.ts#L43-L60)
[Stock WebSocket Read](https://github.com/matter-js/matterjs-server/blob/v1.6.1/docs/websockets_api.md#subscriptions-and-generic-read)

The scoped lifecycle experiment checks for an empty active Thread dataset
before preattachment. The Thread dataset is still loaded by the fixture.
Matter commissioning then uses on-network discovery. A scoped restart must
preserve the Thread daemon, its SRP registration and the device's Matter
storage. E2489 retained its fabric and was readable as the same node.
Its nine historical Switch events were absent after restart. Stock
RemoveFabric took E2490 to zero fabrics. It commissioned again as node 3
after removal of node 2. Lab-only Matter erase returned it to zero
fabrics and reopened its commissioning advertisement. The Thread dataset
remained active.
BLE rendezvous, transfer of Thread credentials during Matter onboarding,
active-gesture failure under forced parent change, and border-router
failover in the combined HA topology remain future experiments.

### Firmware evidence and adaptive exploration

With the optional CPACR model, the two originals write `0x00f00000`
to `0xe000ed88` and reach a 32-bit read of PORD at `0x41024024`. Both
stop there at instruction 30 under the SDK application handoff and
instruction 26 under the alternative watchdog hypothesis. The model
records CP10/CP11 permissions in snapshots. Evidence covers architectural
register semantics and the public SDK's FPU disable on its main handoff
path. There is no measured reset word for PORD and the alternate profile
remains a hypothesis. [ARM register semantics](https://documentation-service.arm.com/static/5f2ac4ab60a93e65927bbdbf#page=264)
[Qorvo SDK bootloader](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/d5fa7e989398dbed609554458645850c629529b5/Applications/Bootloader/src/userModeBootloaderV2.c#L211)
[Qorvo application startup](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/d5fa7e989398dbed609554458645850c629529b5/Components/Qorvo/HAL_PLATFORM/halCortexM4/xp4002/src/default_handlers.c#L231)

Adaptive prioritization scores new and rare semantic bins from model
outputs. It checks endpoint domains and chronological output order. At
seed 0, 1,000 distinct electrical input programs passed both model
properties and contributed 594 semantic bins. The 16 selected cases
covered 186 bins and returned 15 strict firmware matches and one
initial sandbox refusal (seed 411, `missing-return`). Its isolated rerun
matched. This outcome left a batch sensitivity to investigate. On macOS on
2026-12-29 the mechanism was reproduced: the harness gives each `emu_start` call
0.35 s of host time, and freezing the sandbox for 0.5 s at a time turned 48 of 48
cases into `missing-return`, against 0 of 48 with the instruction limit alone.
That the original run met such a stall is very likely, not provable. The
budgeted reducer requires an individually reproducible refusal and
records the attempts. Semantic bins are distinct observable behaviors.
They are independent of firmware instruction coverage.

| Scope | Stage 7 evidence | Physical work still required |
| --- | --- | --- |
| Electrical inputs, gestures, timing | Simulated fast properties and selected original ARM handlers | Switch bounce, actual wheel timing, sleep and LED response |
| Transport and subscription | Real Matter over OpenThread POSIX and OTBR. Injected route fault with packet controls | RF conditions, provisioning, field roaming and sleep current |
| Bindings and target actions | Stock isolated HA with both event sources and simulated targets | Physical actuator motion, delays, calibration and loss recovery |
| Cover safety / Gate D | Earlier isolated virtual cover checks | Physical P1 Run A, including stopping the real shutter |
| Boot and peripherals | Original instruction checkpoints plus public SDK static evidence | Secure startup, PORD wake state, complete IRQ/RTOS, vendor peripheral behavior |
| Debug and snapshots | Headless inspection of saved reports and supported ARM register state | Live full-network state, transaction queues, and time-coherent network restore remain unsupported |

### Proposed local checkpoint

The portable delta belongs in separately reviewable groups. Preserve the
product/RotationTrace group independently from Fast Lab extensions, original
firmware adapters, virtual Matter endpoint fixtures, Thread infrastructure,
unified API and campaigns, and linked tests and documentation. Review shared
files such as `PROJECT_STATUS.md` and the skills by hunk. Keep original
firmware, private archives, raw sandbox outputs, pcaps, credentials,
controller storage and commissioning dataset contents in the local evidence
area. The worktree audit checks changed paths for binary extensions, NULs
and selected secret patterns. Manual review remains necessary before a future
publication. See [Stage 7 commands](../tools/virtual_matter/README.md#stage-7-stock-recovery-and-adaptive-discovery).
