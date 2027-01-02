# Stabilization roadmap

> **Status (2026-10-24): historical implementation contract.** This document
> records the original `0.5.x` stabilization plan. That work was later bundled
> into stable release `v0.6.0`, published on 2026-10-18; the `0.5.x` work
> packages were not separate stable releases. Publishing `v0.6.0` did not close
> every hardware-validation gate. See [PROJECT_STATUS.md](../PROJECT_STATUS.md)
> for the current snapshot and [HARDWARE_TEST.md](HARDWARE_TEST.md) for the
> checklist. Later sections preserve plans as they were written at the time and
> should not be read as a current task list.

This roadmap is the ordered implementation contract for the pre-1.0 `0.5.x`
release train. `PROJECT_STATUS.md` remains the live handoff and validation
record. A version number below is a work package, not a claim that a release or
tag exists.

Every package must keep these states separate: Implemented, Static, Unit, CI,
Hardware, and Released. No package may be tagged without the owner's explicit
request. Device-facing packages require the applicable checks in
`HARDWARE_TEST.md`.

| Work package | Scope | Current state | Exit gate still required |
|---|---|---|---|
| `0.5.1` | matter.js 1.1.7/schema-11 baseline, redacted protocol fixtures, lost-release watchdog | Implemented + Static + Unit + CI | Complete hardware RC |
| `0.5.2` | URL-aware core-client reuse and runtime dedicated-WebSocket fallback | Implemented + Static + Unit + CI | Both event sources on hardware |
| `0.5.3` | Linux HA test harness and broad integration coverage | 39 tests passed in CI; total coverage 51% | CI coverage above 95% |
| `0.5.4` | Redacted diagnostics and bounded runtime telemetry | Implemented + Static + Unit + CI | Live diagnostics privacy review |
| `0.5.5` | Measured fast-scroll optimization, only if telemetry demonstrates need | Evidence-based no-op documented | Hardware soak test without lost delta |
| `0.5.6` | Binding copy flow and mode presets | Implemented + Static + Unit + CI | Config-flow UI hardware check |
| `0.5.7` | Degraded-state System Health and actionable Repairs | Implemented + Static + Unit + CI | Live failure-injection checks in HA |

“Implemented” in this table does not close a package. These work packages were
later included in stable release `v0.6.0`, but release status and hardware
validation are separate: some hardware exit gates remain open. The current
validation record is summarized at the top of `PROJECT_STATUS.md`, with the
remaining checks in `HARDWARE_TEST.md`.

The remote is user-driven and may legitimately remain untouched for days.
Therefore absence of events alone must not create a Repair. System Health may
show the last event time, but Repairs are reserved for observable connection or
protocol failures that require user action.

## Versioning policy

During private pre-1.0 development, the third component advances for each small,
backwards-compatible and independently verifiable work package. Release
candidates use `v0.5.N-rc.K`. A larger configuration-model change or intentional
compatibility break requires a minor-version change instead.

If several sequential work packages were shipped in one snapshot, the version
used the highest included package number. In the original development snapshot,
`0.5.1` through `0.5.7` were grouped under candidate `v0.5.7-rc.1`, not
`v0.5.1-rc.1`. This describes the historical versioning decision; the stable
release is now `v0.6.0`.

## Cross-cutting compatibility rule

All Matter access stays behind an event-source abstraction. The preferred path
reuses Home Assistant's connected Matter client when it represents the same
server URL. The passive dedicated WebSocket remains the compatibility fallback.
Neither path may issue device-control commands.

The `0.5.5` measurement and no-accumulator decision is documented in
`SCROLL_PERFORMANCE.md`.

## Runtime behavior polish before the panel

`RUNTIME_POLISH_ROADMAP.md` is the ordered implementation contract for the
post-`rc.3` behavior findings: explicit button-response policy, unavailable
target safety, mode/domain validation, measured transitions, gesture-aware
trailing-scroll protection, velocity-based acceleration, predictable
resynchronization and Home Assistant-native event polish.

These items remain in the `0.5.7` release-candidate train until the runtime
baseline is stable. They take precedence over starting new panel runtime code;
panel design work may continue independently because it does not alter the
integration runtime.

## BILRESA dual button (E2489) program

Support for the button-only BILRESA variant is specified in its own
`ROADMAP_BUTTON.md`, kept separate from this wheel roadmap because it is a
different device class. It is scoped to a `0.6.x` minor train and does not change
or close any `0.5.1`-`0.5.7` wheel gate. The integration already half-discovers
the device today (see that file's "current defect"), so its first package is a
discovery-correctness fix, not a feature.

## Future BILRESA panel program

The optional first-party panel is specified in `PANEL_DESIGN.md` and governed
by the gated implementation plan in `PANEL_ROADMAP.md`. It does not change or
close any `0.5.1`-`0.5.7` stabilization gate.

Panel work begins only after the current physical release-candidate baseline is
recorded. Its first package is additive and read-only: no Matter protocol,
gesture, binding or stored-config changes. Binding writes and guided workflows
remain later packages with independent Unit, CI, HA UI and Hardware gates.

## Virtual Lab research stages

Stage 2 provides isolated Matter-over-IP end-to-end commissioning of both
virtual devices and actual HA light and cover scenarios. Its evidence and
reproduction instructions live in the [Virtual Lab](VIRTUAL_LAB.md#stage-2-results-and-evidence).
Next qualify Power Source and channel-selection reports, then actual
subscription replay and a controlled Thread/OTBR topology. In parallel,
compare synthetic Cortex-M4 interrupt behavior before a QPG6200 application
reset checkpoint. Gate D and physical P1 Run A remain independent prerequisites
for stable 0.7.0. [Hardware test plan](HARDWARE_TEST.md)

Stage 3 verified both HA Matter paths, an E2490 channel switch across
original firmware, the model and HA, and a synthetic battery update.
The first documented QPG6200 MMIO clear reaches the next Secure Element
mailbox read. A separate OTNS radio outage control passed with a virtual
BR and sleepy child. Next verify unsupported mailbox reset state using
trusted evidence and establish bidirectional IPv6 across the simulated
BR before connecting a Matter endpoint. [Stage 3 evidence](VIRTUAL_LAB.md#stage-3--firmware-checkpoints-and-protocol-fidelity)

Stage 4 tests bidirectional IPv6/UDP and separate parent/BR outages in
OTNS, genuine retained Matter event reads, and same-identity WebSocket
replay through both isolated HA clients. Four backends share one recording
and catalogue their common Switch observations. Next qualify a simulated
RCP/OTBR path with multicast discovery and native IPv6 reachability before
attempting Matter commissioning over Thread.
[Stage 4 capability matrix](VIRTUAL_LAB.md#stage-4--unified-experiments-and-evidence)

Stage 5 advances the default fail-closed reset investigation with a bounded,
explicit IRQ-route model. The next original checkpoint is SCB VTOR. The
native Thread scaffold adds a pinned simulated RCP and OTBR, packet capture
and a distinct infrastructure client. The next protocol gate is a Matter
application with a Thread-only TUN and verified SRP/DNS-SD handoff to an
isolated controller. [Stage 5 evidence](VIRTUAL_LAB.md#stage-5--native-thread-transport-and-firmware-campaigns)

Stage 6 reached commissioning and HA action over a Thread-only Matter device
path. The next protocol gates are forced parent handoff, BR-process failover,
and unattended subscription recovery in the same topology. For firmware,
the next reset checkpoint is CPACR under the separately labeled SDK handoff
and watchdog scenarios. [Stage 6 evidence](VIRTUAL_LAB.md#stage-6--matter-over-simulated-thread-and-automated-discovery)

Stage 7 verified unattended subscription recovery for both isolated HA
event sources after a packet-confirmed route outage. Both original
firmwares advance from CPACR to PORD with the opt-in register model.
The next experiment is to distinguish dataset commissioning from fixture
preattachment and test forced parent handoff while HA tracks an active
gesture. Seek evidence for the PORD wake-status word before modeling it.
[Stage 7 evidence](VIRTUAL_LAB.md#stage-7--stock-subscription-recovery-and-deeper-firmware-checkpoints)
