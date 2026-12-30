# Rotation benchmark

Run in the existing test environment from the repository root.

```text
python -m tests.lab.agentlab.rotation_benchmark --out rotation-benchmark.json
python tools/plot_rotation_benchmark.py rotation-benchmark.json rotation-benchmark.png
```

The plot command uses Matplotlib. The JSON includes every service intent and
sample, model settings, phase-independent ideal target, three brightness curves
and per-case metrics. It contains no wall-clock timestamp or real entity ID.

## Comparison design

All strategies receive the same signed notch batches at the same times. The
included issue #70 case also gives the production binding its captured raw
scroll boundaries. The synthetic cases start distinct binding runs and exercise
short, long, irregular, reversal, burst and off-start cases. All start with the
same level within a case, use a 5% step, linear curve and zero acceleration.
The fixture's recorded state reports are retained for offline replay. The
benchmark generates state reports from each strategy's simulated commands.

- **Duration comparison.** The rc.8 binding logic uses 0.4 or 1.0 seconds of
  smoothing with a common first-notch fade of 0.4 seconds. Both runs use the
  same implementation, including its initial batch rule and coalescing. A
  differential run compares the diagnostic-only working tree against rc.8.
- **Automation comparison.** The community model implements the supplied YAML's
  integer-percent arithmetic, rounded timestamp and two-second memory,
  reported-off reset, limit skip and batch-based duration. It runs each decoded
  batch in order with immediate helper writes. Queue pressure, Adaptive Lighting
  and service schemas outside the light model require isolated HA. In the
  two-light profile the reference policy runs separately for each light.
- **Candidate comparison.** The other runs override only the production
  binding's transition selector. They use batch size, cadence, or their mean,
  with the original first response after a one-second pause. Parameters are
  exploratory. The engine, coalescing and default transition settings are
  unchanged.

The `temporal_light` target opts into version-2 Lab recordings. The old light
and `group_light` profiles keep their original meaning. The new target
interpolates linearly in brightness units from the actual simulated level,
including from zero when off. Device command delay, duration scale, report
resolution, intermediate sample fractions and delivery delays are explicit
assumptions. Reports sampled before interruption can still arrive late. The
uneven profile puts two independent light members behind a single multi-target
binding. It does not predict actual Zigbee group aggregation or bulb startup
behavior.

## Metrics and tolerances

- Reaction is time until output first changes by at least 1 brightness unit.
  The 10 ms sampling grid bounds the observation precision. An immediate
  un-faded command is an instantaneous jump; interpolation slope is separate.
- Settling is the first sample after the last excursion from the final ideal
  target. Tolerance is the larger of 1 brightness unit and half a report
  quantum. `null` means the path did not stay within tolerance during the
  three-second tail. Final error is reported separately.
- Mean absolute tracking error includes the tail; the ideal path is the
  uncluttered cumulative 5%-per-notch target, clamped to 0–255. The idle metric
  counts the longest consecutive 10 ms samples with less than 0.01 brightness
  units of movement while the output is outside tolerance before the last turn.
- Reversal response is measured until the next input. `null` indicates no
  movement in the new direction within that interval. Off-start drop measures
  a decrease of more than 1 unit before the second input and is only a model
  check for an abrupt reversal of output during startup.
- The report counts accepted service intents, peak intents per one second and
  interrupted simulated transitions. Input notch accounting compares decoded
  batches with binding rotation rows. It cannot count lost physical detents
  before decoding. Coalescing and endpoint clamping need no one-to-one call.

## Observed trade-offs

For the single-light profile, the issue #70 schedule produced 32 service calls
with either rc.8 duration, 35 with the community policy and 32 with each
candidate. Mean tracking error was 8.48 and 18.78 brightness units respectively
for 0.4 and 1.0 s, 13.16 for the community policy, and 13.95, 6.85 and 10.71 for
batch, cadence and combined. Both rc.8 settings ended 2.75 units from the ideal
path in this generated feedback profile. In the actual captured-report replay
rc.8 ends at 242. The simulated and captured report paths have different input
state feedback and are separate evidence.

Cadence shortened settling in the synthetic burst from 0.56 to 0.39 s, while
mean absolute error rose from 13.77 to 15.01 units. In the long sequence it
lowered both settling time (0.42 to 0.32 s) and mean error (7.41 to 5.09).
The off-start burst exposed final shortfall in this model for every strategy.
None of these results establishes perceived smoothness or a general benefit
across profiles, so no change to default smoothing was selected.

## Capability matrix

| Question | Deterministic Lab | Isolated HA | Still needs physical evidence |
| --- | --- | --- | --- |
| Irregular, batched and delayed events | Timed decoded batches, firmware model, delivery delays | Feed a known stream through the real integration and scheduler | Timing and batching distribution from real firmware and transport |
| Duplicate or late event after reconnect | Delivery faults and coordinator lifecycle; synthetic input can be replayed | Real websocket/client reconnect and scheduling with a fixture server | Replay behavior of specific Matter Server and device combinations |
| Service order, cancellation and HA state echo | Deterministic intent and report order, model time | Real service registry and asynchronous tasks, including acceptance before state report | Device execution and physical actuation |
| Heterogeneous light output | One multi-target binding, per-member fade/delivery and quantized reports | Demo or fixture entity behavior and state registration | Actual group return policy, brightness curve and visible flicker |
| Motorized cover stop during Matter Server outage | Simulated stop intent/retry | Scheduling and service handling with a non-moving fixture | P1 Run A, movement stop on a real cover |

Prioritize the offline reconnect/fault corpus and real HA service acceptance
checks alongside the brightness model. Adding more target types will not close
the principal hardware gaps. [Gate D](DEVELOPMENT.md#gate-d-evidence-for-device-facing-behaviour)
applies to all results.
