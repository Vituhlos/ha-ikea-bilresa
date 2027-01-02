# Matter.js Server compatibility

## Runtime baseline and audited target

The owner's current environment uses Home Assistant Core 2026.7.2, Matter
Server add-on 9.0.4, matterjs-server 1.1.7, matter.js 0.17.4, WebSocket schema
11, and matter-python-client 0.7.1. `DEVICE_REFERENCE.md` contains the canonical
BILRESA endpoint and event facts captured from that environment.

Matter Server add-on 9.1.0 was statically audited on 2026-07-18 against its
official add-on changelog and the matterjs-server 1.2.6 tag. It uses WebSocket
server schema 12 but deliberately keeps schema 11 as the minimum supported
client schema. The matching official Python client also still advertises
schema 11. IKEA BILRESA therefore gains no device behavior from claiming client
schema 12; doing so unconditionally would only reject older schema-11 servers.

The integration consequently implements a **schema-11 compatibility profile**:
it accepts schema-11 servers and newer servers whose
`min_supported_schema_version` is at most 11. System Health reports the server
schema and client compatibility schema separately.

matterjs-server intentionally provides a Python Matter Server-compatible
WebSocket interface. The integration relies only on this passive subset:

- the initial `ServerInfo` message and its schema bounds;
- `start_listening` and its initial node list;
- `node_added`, `node_updated`, `node_removed`, `attribute_updated`,
  `node_event`, and `server_shutdown` events;
- node attribute paths in `<endpoint>/<cluster>/<attribute>` form;
- `MatterNodeEvent` fields `node_id`, `endpoint_id`, `cluster_id`, `event_id`,
  `event_number`, `priority`, `timestamp`, `timestamp_type`, and `data`.

## Matter Server 9.1.0 compatibility decisions

- `node_updated` is a full node snapshot and may be coalesced per node. It
  refreshes BILRESA metadata but is never interpreted as a physical gesture.
- `attribute_updated` uses
  `[node_id, "endpoint/cluster/attribute", value]`. Switch
  `CurrentPosition` (`*/59/1`; `*/59/0` is NumberOfPositions) is consumed only as a button release/stuck-state
  safety hint. A rotary endpoint returns to zero for an individual notch while
  its cumulative multi-press sequence may still be active, so the attribute
  never clears rotary counts. Attribute updates may be coalesced under
  backpressure, so clicks, chords, sequences and press counts remain derived
  exclusively from ordered `node_event` messages.
- `node_event` messages use the ordered server queue. A severely stalled
  consumer can still be disconnected or lose old queued entries at the
  server's safety cap; the integration callback therefore remains synchronous,
  bounded and non-blocking.
- Matter 1.6 permits `MultiPressComplete.TotalNumberOfPressesCounted == 0` when
  `MultiPressMax` is exceeded. Zero and counts above the endpoint's advertised
  maximum are ignored; they are never converted to a single press.
- Schema-12 Thread diagnostics and WebRTC callbacks are request-scoped. This
  passive listener does not request those APIs. Unknown future event types are
  ignored safely.
- Time synchronization and experimental ICD battery-saving support are owned by
  Matter Server. The integration sends no device commands and requires no
  special code path for either feature.

These decisions have static and unit-test evidence. A real add-on 9.1.0
upgrade, reconnect and physical BILRESA gesture run are still required before
claiming Hardware compatibility.

## Controlled 9.1.0 restart finding

A controlled restart of the installed Matter Server add-on on 2026-07-18
exposed a lifecycle defect in `v0.6.0-rc.3`. Home Assistant temporarily
unloaded its core Matter config entry while the server restarted. RC.3 indexed
the resulting empty loaded-entry list and, after only two five-second monitor
checks, permanently selected the dedicated compatibility WebSocket for that
integration load. The BILRESA config entry was reloaded afterward and returned
to the supported core Matter client with all devices and bindings restored.

Released `v0.6.0-rc.4` treats an absent loaded Matter entry as a temporary
runtime outage. It keeps the core source preferred for twelve
five-second checks and reattaches when Home Assistant supplies the replacement
client. Initial setup with a genuinely unsupported client still falls back
immediately; persistent runtime incompatibility still falls back after the
one-minute grace period. Automated coverage reproduces the temporary empty
entry and verifies reattachment without fallback.

The exact released candidate was installed through HACS on 2026-07-18. A
controlled Matter Server 9.1.0 restart then produced one disconnect and one
reattach to the replacement core client, with two connection snapshots, zero
fallbacks, all three BILRESA devices and all six bindings restored. The source
remained `core_matter_client` after the full grace window and no matching
integration error was logged. The first physical E2489 single afterward
advanced both event surfaces once, dispatched one binding action, toggled only
its intended target once, and left the other button and observed targets
unchanged. This lifecycle path is therefore Hardware-verified on RC.4.

## Additional compatibility evidence

These items remain evidence needed before claiming full hardware compatibility
with real Matter Server 9.1.0 deployments. The conclusion that they are not
independent release blockers for stable 0.7.0 applies only if the maintainer
accepts the proposed evidence-based Gate D; that decision is still pending.
Until then, do not use this conclusion to waive checks required by the current
release gate. Under the proposal, firmware emulation, the Agent Lab and isolated
Home Assistant cover the behaviors they can reach, with only specific physical
checks retained for gaps those methods cannot answer. For 0.7.0, the remaining
delivery/actuation gap is the targeted cover check in
`docs/HARDWARE_TEST.md` section I, not a blanket requirement to repeat every
historical compatibility scenario. These items are not completed validation:

1. Capture sanitized runtime fixtures from both the core-client subscription
   and dedicated-WebSocket paths on add-on 9.1.0.
2. Verify `MultiPressOngoing`, `MultiPressComplete`, long-press, and long-release
   ordering on physical BILRESA firmware 1.9.15.
3. Exercise both event sources against add-on 9.1.0 without duplicate delivery.
4. Verify fallback after initial incompatibility and verify core-client
   reattachment after a core Matter reload or Matter Server restart.
5. Verify that a configured URL different from the core Matter entry never
   reuses the wrong client.
6. Validate reconnect, node add/remove, and server shutdown behavior.
7. Repeat the compatibility matrix after relevant HA Core, Matter add-on, or
   BILRESA firmware upgrades.

The integration now validates schema bounds, accepts the schema-12/schema-11
minimum contract, restricts core-client reuse to the same configured URL,
handles node/attribute updates and server shutdown, and implements
initial/runtime fallback. Those are implemented safeguards, not evidence that
items 1–7 have passed.

Passing static checks or fake-client tests does not satisfy these gates.

## Audit of Home Assistant 2026.11 and Matter Server 9.2.0 / 9.3.0 (2026-11-06)

Read from the sources and changelogs, and the test suite run against Home
Assistant 2026.11.0 in a separate environment (953 passed on the development line, re-run on 2026-11-06; 532 on `main`). **Not run on a real
instance, a real Matter Server or a physical wheel**, so items 1–7 above are
still open for these versions.

- Add-on 9.2.0 runs matterjs-server 1.4.0 (WebSocket schema 13) and 9.3.0 runs
  1.5.5 (schema 14). Both keep 11 as the minimum supported client schema, so the
  schema-11 profile above holds. Claiming a newer client schema would give BILRESA
  nothing and would only turn away older servers; the number is the oldest server
  the integration accepts, not the newest it knows.
- Core's Matter integration moved to matter-python-client 1.5.5. What this
  integration reads from it (the client of the loaded entry, `subscribe_events`,
  `get_nodes`, `node_removed`, `attribute_updated`) is unchanged. A node's
  availability follows its connection, without the former three-minute grace; an
  attribute a device removes arrives as `attribute_updated` with `null` (read as an
  invalid switch position); node data gains `endpoint_parents`, which the parser
  ignores. The Switch cluster events are unchanged in the changelogs, but no
  runtime capture from 1.4.0 or 1.5.5 exists yet.
- Through the core client, `Switch.CurrentPosition` is received through
  `subscribe_events(callback, event_filter, node_filter, attr_path_filter)`, with
  one subscription per BILRESA node and switch endpoint (path
  `<endpoint>/59/1`). The callback is called only with `(event, new_value)`, so
  node and path are bound to it when it is registered. Node and server events
  (`node_added`, `node_updated`, `node_removed`, `node_event`,
  `server_shutdown`) are subscribed one by one with an event filter each, so no
  subscription receives the `attribute_updated` events of other devices.
- matter-python-client 1.3.0 (Home Assistant 2026.8), 1.4.0 (2026.10), 1.5.5
  (2026.11) and 1.6.1 (2026.12.1) have the same signature and the same
  exact-match key lookup, and read only `event_filter.value`. Checked against
  their wheel sources on 2026-12-09.
- Hardware: the first version of this change (commit `1f64c1b`, which still
  kept a catch-all subscription for node and server events) was tested on Home
  Assistant 2026.12.1 with a scroll wheel and a dual button. The
  per-event-type subscriptions (`8d0ca27`) were tested afterwards by the same
  contributor, including rotation and presses. Both followed `*/59/0`, which
  never changes; the path `*/59/1` (2027-01-02) has run with the stock server and a
  virtual wheel only. See the
  two 2026-12-09 entries in `docs/HARDWARE_TEST.md`.
- The tests run against 2026.11 need Home Assistant's own test package
  (`pytest-homeassistant`); the community package stopped at 2026.10.4. The tests
  import the helpers through `tests/ha_common.py` and `tests/ha_typing.py`.

## Audit of Home Assistant 2026.11.3, 2026.12.0b3 and matterjs-server 1.6.1 (2026-12-03)

Run in isolated containers with no internet access and no real Matter Server
or remote. **Not run on a real instance or with a physical wheel or button**, so
items 1–7 above stay open for these versions. 2026.12.0 was not out yet; repeat
everything on the stable release.

- **Test suite:** 2379 passed, 1 skipped, 21 xfailed on each of Home Assistant
  2026.8.0 (the minimum in `hacs.json`, community `pytest-homeassistant-custom-component`
  0.13.354), 2026.11.3 and 2026.12.0b3 (`pytest-homeassistant` of the same
  version). CI gets a matrix job for 2026.8 and 2026.12.
- **Home Assistant 2026.12.0b3 with the lab's Matter Server imitation:** the
  standard button triggers *pressed* (1, 2 and 3 presses), *held* with repeats,
  *hold ended* and the condition *is being held* fire once per gesture beside
  the existing entities, bus events and bindings; events delivered twice act
  once, quick presses are all kept, a reused event number with a new timestamp
  counts; a lost connection or a lost release stops repeats and ramps, nothing
  invents a release; reload and restart fire nothing. *Is being held* can stay
  true for up to 30 s after a reconnect, as Home Assistant designs it.
- **Upgrade from 0.6.1** (entry, wheel and button bindings and wheel settings
  made by 0.6.1, then the new code, then the 0.6.1 storage again as a backup
  restore would give it) on 2026.8.0, 2026.11.3 and 2026.12.0b3: stored data
  and entity ids unchanged, the panel shows the old bindings, a press acts once;
  on 2026.12 only the new *press* entities are added.
- **matterjs-server 1.6.1** (Docker image, no nodes): the integration's
  dedicated listener connects (schema 15, minimum 11), receives the empty node
  list and stays connected while the server pings. Core's Matter integration
  moved to matter-python-client 1.6.1; `subscribe_events` and `get_nodes` keep
  the signatures the integration uses.

### Repeated on Home Assistant 2026.12.0 stable (2026-12-03)

Same isolation, image `ghcr.io/home-assistant/home-assistant:2026.12.0`
(`sha256:c9919da0…`), `pytest-homeassistant` 2026.12.0, matter-python-client
1.6.1. Compared with 2026.12.0b3 the button trigger and condition code is
unchanged; the stable release only filters the trigger pickers to entities that
declare the standard event types, so the older channel and button entities are
no longer offered there.

- Test suite: 2379 passed, 1 skipped, 21 xfailed.
- Standard button triggers and condition: 34 of 34 checks as on the beta.
- First-notch fade (#70), switch turned off while turning (#90), and a light
  ramp and a cover hold across a lost connection: 17 of 17. *Is being held*
  was true 4.6 s after the hold began, right after the reconnect, and false
  after 30 s; meanwhile nothing repeated, the light kept its level and the
  cover was not moved again. Upstream bounds the condition by the time the
  event was received plus 30 s (`HOLD_TIMEOUT`), and the integration's own
  ramps and cover moves never read it.
- Upgrade from 0.6.1 and restore of its storage: 21 of 21.

### Events delivered again, and the core Matter client in isolation (2026-12-03)

From source, not observed on a device: matterjs-server 1.6.1 pushes node
events to clients only as they arrive; the 25 events it keeps per node are used
only in its `diagnostics` answer. matter.js 0.18.1 (`NetworkClient`) stores the
highest event number it has seen per node and opens every new subscription with
`eventFilters: [{eventMin: max + 1}]`, so after a resubscribe a device sends
only newer events. A restart of Home Assistant, a reload or a new WebSocket
therefore does not bring old events back; a crash of the server before it
stored the number, or a device delivering what it buffered during an outage,
still could. The integration does not rely on this: it drops events it has
handled (number and timestamp, remembered across a reload and a restart) and a
hold whose press it did not see live (`docs/HARDWARE_TEST.md`, section I).

Home Assistant 2026.12.0 was run for the first time with its own Matter
integration set up on the lab's imitation, so the integration used
`core_matter_client` as in production: standard triggers 35 of 35, #70, #90 and
holds across a lost connection 17 of 17, events delivered again 27 of 27. The
run found that a lost server was noticed only after up to five seconds (the
core entry leaves the loaded state within a second, the integration looked
every five); since `0.7.0-rc.8` it looks every second. The server stays an
imitation. The targeted Matter Server restart-during-hold check is still open;
the maintainer waived it for stable 0.7.0 (P1 in `docs/HARDWARE_TEST.md`): source inspection
and the isolated run do not establish how a real server and Thread device
deliver or act on a cover stop during an outage.
