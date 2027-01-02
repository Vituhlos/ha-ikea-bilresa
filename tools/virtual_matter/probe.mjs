/**
 * Protocol probe for one exported firmware plan. Run in a disposable, loopback-only
 * container with the pinned Matter.js packages, not on the host network.
 */
import assert from "node:assert/strict";
import { networkInterfaces } from "node:os";
import { setTimeout as sleep } from "node:timers/promises";

import { ChangeNotificationService, ControllerBehavior, ServerNode } from "@matter/main";
import { SwitchBehavior } from "@matter/main/behaviors/switch";
import { FabricAuthority, PeerSet, Read, Subscribe } from "@matter/protocol";
import { Descriptor } from "@matter/types/clusters/descriptor";

import { addSwitch, loadPlan, publish } from "./switch_device.mjs";

const PORT = 5547;
const ADDRESS = { ip: "127.0.0.1", port: PORT, type: "udp" };
const PASSCODE = 20202021;

async function probe(plan) {
    const device = await ServerNode.create({
        id: "bilresa-test-device", network: { port: PORT },
        commissioning: { passcode: PASSCODE, discriminator: 3840 },
        productDescription: { name: `Virtual ${plan.model}`, deviceType: 15 },
        basicInformation: {
            vendorName: "BILRESA Virtual Lab", vendorId: 0xfff1,
            productName: `Virtual ${plan.model}`, productId: 0x8001,
            nodeLabel: `Virtual ${plan.model}`, serialNumber: `LAB-${plan.model}`,
        },
    });
    try {
        const controller = await ServerNode.create(ServerNode.RootEndpointWithoutGroupcast.with(ControllerBehavior), {
            id: "bilresa-test-controller", network: { port: PORT + 1 }, commissioning: { enabled: false },
        });
        try {
            for (const row of plan.switches) await addSwitch(device, row);
            await controller.start();
            await device.start();
            const client = await controller.peers.forDescriptor({ addresses: [ADDRESS] });
            const authority = await controller.env.load(FabricAuthority);
            const fabric = await authority.defaultFabric({ adminFabricLabel: "BILRESA Virtual Lab" });
            const nodeId = 55n;
            const peers = controller.env.get(PeerSet);
            const findPeer = peers.for.bind(peers);
            // Docker's loopback-only namespace has no multicast interface for
            // operational mDNS. Give the commissioning CASE connection its
            // known test address after Matter.js allocates the real peer.
            peers.for = address => {
                const candidate = findPeer(address);
                if (address.nodeId === nodeId) candidate.descriptor.operationalAddress = ADDRESS;
                return candidate;
            };
            try {
                await client.commission({ passcode: PASSCODE, nodeId, fabric, caseConnectionTimeout: 8000 });
            } finally {
                delete peers.for;
            }
            assert(client.lifecycle.isCommissioned);
            assert.deepEqual([...client.parts].map(endpoint => endpoint.number).sort((a, b) => a - b), plan.switches.map(row => row.endpoint));
            const descriptorReads = plan.switches.map(row => Read.Attribute({
                endpoint: row.endpoint, cluster: Descriptor, attributes: ["deviceTypeList", "tagList"],
            }));
            const descriptors = new Map();
            for await (const chunk of client.interaction.read(Read({}, ...descriptorReads))) {
                for await (const response of chunk) {
                    assert.equal(response.kind, "attr-value");
                    const { endpointId, attributeId } = response.path;
                    descriptors.set(`${endpointId}/${attributeId}`, response.value);
                }
            }
            for (const row of plan.switches) {
                const remote = client.parts.get(row.endpoint);
                const sw = remote.stateOf(SwitchBehavior);
                assert.equal(sw.numberOfPositions, 2);
                assert.equal(sw.multiPressMax, row.multi_press_max);
                assert.equal(sw.featureMap.momentarySwitch, true);
                assert.equal(sw.featureMap.momentarySwitchRelease, true);
                assert.equal(sw.featureMap.momentarySwitchMultiPress, true);
                assert.equal(Boolean(sw.featureMap.momentarySwitchLongPress), Boolean(row.feature_map & 8));
                assert(descriptors.get(`${row.endpoint}/0`).some(entry => entry.deviceType === 15));
                assert.deepEqual(descriptors.get(`${row.endpoint}/4`).map(tag => [tag.namespaceId, tag.tag, tag.label ?? null]),
                    row.tags.map(tag => [tag["1"], tag["2"], tag["3"] ?? null]));
            }
            const seen = [];
            controller.env.get(ChangeNotificationService).change.on(change => {
                if (change.kind !== "event" || !change.endpoint.number ||
                    client.parts.get(change.endpoint.number) !== change.endpoint) return;
                seen.push({
                    endpoint: change.endpoint.number, event: change.event.name,
                    payload: change.payload, number: String(change.number),
                });
            });
            for (const row of plan.events) await publish(device.parts.get(row.endpoint), row);
            for (let n = 0; n < 80 && seen.length < plan.events.length; n++) await sleep(100);
            await sleep(200); // Observe the next pending report too, if there is one.
            assert.deepEqual(seen.map(({ endpoint, event, payload }) => ({ endpoint, event, payload })),
                plan.events.map(({ endpoint, event, payload }) => ({ endpoint, event, payload })));
            assert(seen.every((row, i) => i === 0 || BigInt(row.number) > BigInt(seen[i - 1].number)));
            async function primeAgain(eventMin, emitEvents = false) {
                const reportRows = [];
                const request = Subscribe({
                    events: [{ clusterId: 59 }],
                    keepSubscriptions: true,
                    ...(eventMin === undefined ? {} : { eventFilters: [{ eventMin }] }),
                });
                const subscription = await client.interaction.subscribe({
                    ...request,
                    emitEvents,
                    updated: async data => {
                        for await (const chunk of data) {
                            for await (const report of chunk) {
                                if (report.kind !== "event-value") continue;
                                const { endpointId, clusterId, eventId } = report.path;
                                reportRows.push({ endpointId, clusterId, eventId, number: String(report.number) });
                            }
                        }
                    },
                });
                subscription.close();
                return reportRows;
            }
            const beforeResubscribe = seen.map(row => row.number);
            let controlledSubscribe;
            if (process.env.BILRESA_SUBSCRIBE_REPLAY === "1") {
                const firstPrime = await primeAgain();
                const secondPrime = await primeAgain();
                const filteredPrime = await primeAgain(BigInt(seen.at(-1).number) + 1n);
                const explicitlyEmittedPrime = await primeAgain(undefined, true);
                assert.deepEqual(firstPrime, secondPrime);
                assert.deepEqual(firstPrime.map(row => row.number), beforeResubscribe);
                assert.deepEqual(filteredPrime, []);
                const busNumbersAfterExplicitEmit = seen.slice(beforeResubscribe.length).map(row => row.number);
                assert.deepEqual(explicitlyEmittedPrime, firstPrime);
                assert.deepEqual(busNumbersAfterExplicitEmit, beforeResubscribe);
                controlledSubscribe = { firstPrime, secondPrime, filteredPrime,
                    explicitlyEmittedPrime, busNumbersAfterExplicitEmit };
            }
            return {
                ...(controlledSubscribe ? { controlledSubscribe } : {}),
                schema: "bilresa-matter-probe/1", model: plan.model,
                recording_sha256: plan.digest, evidence: "protocol_level_tested",
                hardware_claim: "none", time_domain: "controller_event_order",
                event_source: "simulated_firmware_requests",
                endpoints: plan.switches.map(row => row.endpoint), events: seen.slice(0, beforeResubscribe.length),
            };
        } finally {
            await controller.close();
        }
    } finally {
        await device.close();
    }
}

assert(Object.values(networkInterfaces()).flat().every(address => address.internal), "loopback-only network required");
const [path, name] = process.argv.slice(2);
assert(path && name, "usage: node probe.mjs <firmware-plan.json> <device-name>");
process.stdout.write(JSON.stringify(await probe(loadPlan(path, name))) + "\n");
