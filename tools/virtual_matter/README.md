# Isolated Matter Switch probe

This research probe commissions a development-identity device into a temporary
Matter.js controller fabric. It reads remote Descriptor and Switch metadata and
checks that the real controller subscription receives the firmware model's event
sequence, payloads and server-assigned event numbers. Each run uses disposable
container storage. The existing Agent Lab remains offline.

## Run E2489 and E2490

Generate a plan in the repository's Python test environment. These commands use
POSIX shell syntax. On Windows, generate with the repository's Python virtual
environment and pass absolute host paths to the Docker mounts.

```sh
python -m tests.lab.agentlab firmware tests/fixtures/virtual_lab/switch_events.json --plan --out /tmp/bilresa-switch-plan.json
for device in pair wheel; do
  docker run --rm --network none \
    --mount "type=bind,source=$PWD/tools/virtual_matter,target=/app/lab,readonly" \
    --mount "type=bind,source=/tmp/bilresa-switch-plan.json,target=/app/plan.json,readonly" \
    --env MATTER_STORAGE_PATH=/tmp/virtual-lab --env MATTER_LOG_LEVEL=error \
    --entrypoint timeout \
    ghcr.io/matter-js/matterjs-server@sha256:5591f9f65926ca4b13b34cfd9c9888cb9d9ee9f147fe0b04c8e025cbeeee0eb7 \
    24 node /app/lab/probe.mjs /app/plan.json "$device"
done
```

The image provides Matter.js 0.18.1. This probe uses the SDK controller in the
image. The isolated Stage 2 deployment below adds the full Matter Server service and HA. Thread is a separate gate.
The script refuses a network namespace with a non-loopback address and uses the
SDK's standard test product credentials. To compensate for multicast being
unavailable in this container, a test-only hook supplies the already known
loopback address to the CASE connection. Secure commissioning and subscription
traffic still goes through the actual Matter stack.

The plan's layout derives from the existing reference fixtures. Payload values
are synthetic and the probe publishes in recorded order. Firmware tick intervals
are deliberately not converted to wire timing. The probe allows at most nine
Switch endpoints and 512 events. Successful output is one JSON report with
`protocol_level_tested` evidence scoped to the device/controller boundary.

[Virtual Lab audit and next gates](../../docs/VIRTUAL_LAB.md)

## Run end to end

From the repository root in the project test environment, run:

```sh
python tools/virtual_matter/run.py --out bilresa-e2e.json --resilience
```

The runner uses Docker Engine with Linux containers and an internal
IPv6-enabled bridge. It pulls the two pinned images only if they are missing,
before creating the bridge. It creates fresh controller, HA and device storage
for each invocation, with no published ports or host networking. It removes its
containers, anonymous volumes, private network and temporary files on exit,
including test failure. HA runs the stock Demo integration and the read-only
checkout of `custom_components/ikea_bilresa`. Test attestation is enabled only
within this disposable fabric.

The default fixture runs both devices concurrently. Its electrical operations
generate the firmware output; the driver never calls integration internals.
`--resilience` adds restarts of E2490, Matter Server and HA, an integration
reload, an injected publication delay, a live brightness binding change, and
stock server outages during a wheel rotation and a virtual cover hold. Supplying `--scenario` selects
another Lab recording that obeys the fixture's device names and gesture
expectations. The plan is bounded to 512 Switch events per device and 15,000
ticks. The runner accepts a recording up to 2 MiB and requires the
1/1000-second tick. The output path is supplied by the caller.

The `bilresa-virtual-lab-report/1` document has a status and ordered phase
results. A successful normal phase records the firmware input digest, model
and node identity, per-device protocol subscription data, demo target state,
and the integration's existing anonymized trace. An interrupted or failed
experiment retains completed phases and reports the phase that failed. Firmware
ticks, device playback milliseconds, Matter observer milliseconds and the HA
trace have different clock origins. The report records `hardware_claim: none`.

## Stage 3 transport, channel and Thread controls

```sh
python tools/virtual_matter/run.py --resilience --out dedicated.json
python tools/virtual_matter/run.py --event-source core_matter_client --resilience --out core.json
python -m tests.lab.agentlab firmware tests/fixtures/virtual_lab/switch_events.json --plan --out firmware.json
python tools/virtual_matter/compare.py --firmware firmware.json --out comparison.json dedicated.json core.json
python tools/virtual_matter/run.py --event-source core_matter_client --scenario tests/fixtures/virtual_lab/switch_channel.json --wheel-channel 2 --out channel.json
python tools/virtual_matter/run.py --event-source core_matter_client --synthetic-battery --out battery.json
python tools/virtual_matter/thread_probe.py --out thread.json
```

`core_matter_client` requires the real matching HA Matter integration to be
active before startup is credited. The default still verifies the dedicated
path. The channel-2 fixture uses the default non-resilience phase because
the fixed rotation outage checks are defined for channel 1. The battery
flag is a development-identity Power Source experiment. Use the existing
`firmware --observations` option to attach comparison status from local
ARM logs. The report comparator omits unmatched partial and outage phases
from full-playback comparisons, with explicit reasons. Use the phase
records directly for outage effects. The OTNS control is a separate
scenario whose Matter application is explicitly unattached.

## Stage 4 local engine and transport experiments

From the repository root, with the project Python environment:

```sh
python -m tools.virtual_matter.engine discover
python -m tools.virtual_matter.engine run --backend fast --backend arm --backend matter --backend ha --recording tests/fixtures/virtual_lab/switch_events.json --event-source core_matter_client --arm-lab <trusted-offline-arm-lab> --catalog lab-results
python -m tools.virtual_matter.engine run --backend thread --catalog lab-results
python -m tools.virtual_matter.research --seed 107 --count 1 --minimize-budget 48 --catalog lab-results
python -m tools.virtual_matter.research --recording tests/lab/agentlab/corpus/no_stale_engine_state-00cb3855.json --minimize-budget 25 --catalog lab-results
python tools/virtual_matter/run.py --resilience --synthetic-replay --out dedicated-replay.json
python tools/virtual_matter/run.py --resilience --synthetic-replay --event-source core_matter_client --out core-replay.json
python -m tools.virtual_matter.thread_bridge --out thread-udp.json
```

The catalog receives a unique run directory containing `recording.json`,
adapter artifacts and `report.json`. The engine reports unsupported
projections and exits nonzero for a requested backend that could not observe
the scenario or a mismatched common sequence. Reports compare actor,
endpoint and Switch event name. Firmware ticks, protocol event numbers and
wall-clock means retain their own origins. The ARM adapter requires the opted-in
trusted external sandbox and stores only validated Switch endpoints and names
plus its verdict here. The original sandbox keeps its own raw logs locally.
Do not run two launches of the same external AppContainer harness at once.
The Thread backend accepts its own fixed topology scenario without a device
recording. This is a local CLI with bounded inputs and fixed adapter commands.

To opt into genuine unfiltered re-subscription, add
`--env BILRESA_SUBSCRIBE_REPLAY=1` to the loopback-only probe command above.
The output adds priming reports, next-number-filter result and the events
observed when the controller explicitly emits the priming report. The HA
`--synthetic-replay` option adds a test-only loopback relay and diagnostics.
It reuses the captured stock frames and checks both the ignored-event counter
and absence of extra actions. Stock history reads through the original
server are reported separately at initial playback and after Matter restart.

For the Thread bridge, Docker supplies the pinned OTNS image and Python echo
image. No host ports are published. The echo receives only over IPv6 loopback
inside the simulator namespace. The JSON names the separate parent and BR
effects and the established-flow downlink observation.

## Stage 5 firmware campaigns and native Thread

Use the versioned local API without starting a service:

```sh
python -m tools.virtual_matter.engine submit --request request.json --catalog lab-results
python -m tools.virtual_matter.engine result --catalog lab-results <run-id>
python -m tools.virtual_matter.firmware_research --boundary center-group-scan/1 --arm-lab <trusted-offline-arm-lab> --reduce-budget 3 --catalog lab-results
```

A request has schema `bilresa-experiment-request/1`, a `backends` array,
an optional inline Lab `recording`, and optional `wheel_channel` /
`event_source` values. Place operator configuration such as `--arm-lab`
outside the document. Scenario limits are 2 MiB for a CLI JSON document,
4,096 operations and 60,000 input ticks. One invocation owns one catalog
directory. Result lookup only accepts a run ID. Interrupting the engine
can leave a partial report. Docker experiments own and remove their own
containers. ARM invocations must be serialized within the same external
sandbox. Live sessions, shared job scheduling, arbitrary faults on wire
backends and persisted debugger snapshots remain separate capabilities.

The firmware campaign stores generated electrical recordings, code evidence
returned by each adapter, ordered Switch observations and the external
harness verdict. A mismatch fingerprint covers the first divergent endpoint
and event pair for that actor. Supply `--known <prior-report.json>` to mark
previously seen signatures. Supply `--recording <file>` to confirm or rerun a
catalog input. The reducer removes whole electrical groups and re-runs both
sides to retain the fingerprint. It does not modify the source models or
promote findings to test fixtures on its own.

### Build the native OTBR smoke image

From the repository root, clone only public sources to a fresh scratch
directory. Verify the recursive submodule pins before building. Git runs on
the host so its normal trusted certificate store is used.

```powershell
$build = New-Item -ItemType Directory -Path "$env:TEMP/bilresa-otbr-build"
git clone --no-checkout https://github.com/openthread/ot-br-posix.git "$build/src"
git -C "$build/src" checkout --detach 21e93b2dbce817655e0659313278f4a50030c897
git -C "$build/src" submodule update --init --recursive --depth 1
git -C "$build/src" submodule status --recursive
'**/.git' | Set-Content -Encoding ascii "$build/.dockerignore"
docker build -t bilresa-stage5-otbr:21e93b2 -f tools/virtual_matter/native_thread/Dockerfile "$build"
python -m tools.virtual_matter.thread_native --catalog lab-results
```

The OpenThread submodule must be `c48b28891cc2e40daf83578847f52ec7b8401056`.
The image uses a pinned base digest. Debian package installations use the
active distribution repositories. Runtime is an internal IPv6 Docker network
with no published ports. The BR needs `/dev/net/tun` and network administration
inside its container. The simulated peer only uses the RCP simulation media.
The report and bounded pcaps identify `eth0`, `wpan0` and loopback. Keep the
capture directory local. It contains only the newly generated experiment
network, but captures can retain temporary transport identifiers.

The native smoke also runs as `engine run --backend thread_native --catalog
lab-results` and only supports its built-in topology. For the outage
control, the BR temporarily installs a blackhole route to the infrastructure
test client. The pcap oracle requires the outage payload at the TUN
ingress and its absence at Ethernet, followed by delivery after removing
the route.

## Stage 6 Matter over simulated Thread

Build the pinned Stage 5 image first. The endpoint build reuses its checked-out
OpenThread source tree and copies the runtime from the pinned Matter Server
image. Build from the repository root with an empty scratch context:

```powershell
$context = New-Item -ItemType Directory -Path "$env:TEMP/bilresa-thread-endpoint-build"
docker build -t bilresa-stage6-endpoint:21e93b2 -f tools/virtual_matter/native_thread/endpoint.Dockerfile $context
python -m tools.virtual_matter.thread_matter --out-directory lab-results/thread-initial
python -m tools.virtual_matter.thread_matter --sleepy --negative --out-directory lab-results/thread-negative
python -m tools.virtual_matter.engine run --backend thread_matter --catalog lab-results
```

Each Matter device runs in a Docker network-none namespace. It has a Linux
TUN interface from its own POSIX ot-daemon. The simulated radio transceivers
share the router's loopback media. The daemons reach their transceivers using
HDLC over Unix sockets and a PTY byte relay, with unique socket paths in an
ephemeral Docker volume. The relay carries Spinel bytes only. Gesture
playback and readiness use a different local socket volume. The Matter
listener binds port 5540 to the device's OMR IPv6 address. Matter.js's
commissionable and operational advertisement lifecycle drives actual
OpenThread SRP and OTBR mDNS proxying. The stock controller commissions by
long discriminator with no explicit IP hint. The lab attaches the simulated
Thread nodes to a fresh dataset before Matter commissioning.

The capture oracle matches IPv6 source, destination, UDP ports and exact
payload SHA-256 across the router's infrastructure Ethernet and Thread TUN.
It records the nearest preceding matched device datagram to the Matter
Server event by wall clock. The association is temporal because encrypted
packet content remains opaque to the pcap reader. The negative control
inserts a host route blackhole for one node, issues a stock Matter read,
removes that route, and repeats the read and HA scenario. If automatic
subscription recovery does not finish in the observation window, the runner
records the failure and tries a normal Matter Server restart separately.

### Firmware campaigns and catalog

```sh
python -m tools.virtual_matter.firmware_sweep --seed 0 --count 100 --batch-size 20 --arm-lab <trusted-offline-arm-lab> --reduce-budget 3 --catalog lab-results
python -m tools.virtual_matter.campaign_catalog --catalog lab-results status <run-id>
python -m tools.virtual_matter.campaign_catalog --catalog lab-results cancel <run-id>
python -m tools.virtual_matter.campaign_catalog --catalog lab-results findings <run-id>
python -m tools.virtual_matter.campaign_catalog --catalog lab-results export <run-id> 40 repro.zip
python -m tools.virtual_matter.campaign_catalog --catalog lab-results compare <left-id> <right-id> fast
python -m tools.virtual_matter.engine validate --request request.json
```

Each generated case is a standalone electrical recording. Batches pack
independent actors into one invocation of the existing trusted ARM
orchestrator. A cancellation request takes effect between sandbox batches.
Reports track failed or incomplete batches independently of comparisons, and
reproducible records stay available by seed. The zip contains the selected
recording, model provenance and case verdict.

## Stage 7 stock recovery and adaptive discovery

Use the pinned endpoint image above and fresh output directories. Both
recovery commands require an autonomous fresh stock subscription and omit
any restart fallback. A 145-second route hold is followed by up to 125
seconds of passive observation. The explicit historical Read runs outside
the outage and after the subscription observer.

```sh
python -m tools.virtual_matter.thread_matter --sleepy --outage-seconds 145 --observe-recovery 125 --passive-outage --out-directory lab-results/stage7-core
python -m tools.virtual_matter.thread_matter --sleepy --outage-seconds 145 --observe-recovery 125 --passive-outage --event-source dedicated_websocket --out-directory lab-results/stage7-ws
python -m tools.virtual_matter.thread_matter --sleepy --lifecycle --out-directory lab-results/stage7-lifecycle
python -m tools.virtual_matter.engine inspect --report lab-results/stage7-core/report.json
python -m tools.virtual_matter.firmware_adaptive --seed 0 --count 1000 --out lab-results/adaptive-model.json
python -m tools.virtual_matter.firmware_adaptive --seed 0 --count 1000 --profile-memory --arm-count 16 --batch-size 4 --wall-budget 1000 --catalog lab-results --arm-lab <trusted-offline-arm-lab> --out lab-results/adaptive-arm.json
python -m tools.virtual_matter.reduce_harness_refusal --recording <single-actor-recording.json> --arm-lab <trusted-offline-arm-lab> --out-directory lab-results/reduction --budget 3
```

Thread RCP traffic uses a duplex Unix descriptor passed to the simulator
UART, replacing the PTY byte relay described for Stage 6. The test packet
logs and raw capture belong in local result storage. See [Virtual Lab
evidence](../../docs/VIRTUAL_LAB.md#stage-7--stock-subscription-recovery-and-deeper-firmware-checkpoints).

The directed Stage 7 regression command on the Windows development host
uses the project venv and its existing Windows pytest plugin:

```powershell
python -m pytest -c pyproject.toml -q -p no:cacheprovider -p bilresa_windows_local tools/test_virtual_lab_stage7.py tools/test_virtual_lab_stage6.py tools/test_virtual_lab_stage5.py tools/test_virtual_lab_engine.py tools/test_lab_reset_checkpoint.py tests/lab/test_firmware_observations.py tests/lab/test_agentlab_arm_bridge.py tests/lab/test_agentlab_core.py tests/test_agent_lab_skill.py -m 'not slow'
```

The run passed 130 tests. The synthetic reset module skipped on this
interpreter because Unicorn is missing. The registered original
checkpoints ran separately in the trusted offline AppContainer.
