import assert from "node:assert/strict";
import { createServer } from "node:http";
import { setTimeout as sleep } from "node:timers/promises";
import { ServerNode } from "@matter/main";
import { PowerSourceServer } from "@matter/main/behaviors/power-source";
import { addSwitch, loadPlan, publish } from "./switch_device.mjs";

const identities = {
    pair: { model: "E2489", discriminator: 3840, passcode: 20202021 },
    wheel: { model: "E2490", discriminator: 3841, passcode: 20202022 },
};
const [path, name] = process.argv.slice(2);
assert(Object.hasOwn(identities, name), "expected pair or wheel");
const { model, discriminator, passcode } = identities[name];
const plan = loadPlan(path, name);
assert.equal(plan.model, model);
assert(plan.events.at(-1).tick <= 15_000, "playback plan exceeds 15 seconds");
const syntheticBattery = process.env.BILRESA_SYNTHETIC_BATTERY === "1";
const Battery = PowerSourceServer.with("Battery");
const root = syntheticBattery ? ServerNode.RootEndpoint.with(Battery) : ServerNode.RootEndpoint;
const threadAddress = process.env.BILRESA_THREAD_ADDRESS;
const Node = threadAddress
    ? (await import("./thread_srp.mjs")).threadNode(threadAddress, name, 5540)
    : ServerNode;
const device = await Node.create(root, {
    ...(syntheticBattery ? { powerSource: { status: 1, order: 0,
        description: "Synthetic Virtual Lab battery", batPercentRemaining: 166 } } : {}),
    id: `bilresa-lab-${model}`,
    network: threadAddress
        ? { port: 5540, ipv4: false, listeningAddressIpv6: threadAddress }
        : { port: 5547 },
    commissioning: { passcode, discriminator },
    productDescription: { name: `BILRESA ${model} (Virtual Lab)`, deviceType: 15 },
    basicInformation: {
        vendorName: "BILRESA Virtual Lab", vendorId: 0xfff1,
        productName: `BILRESA ${model} (Virtual Lab)`, productId: 0x8001,
        serialNumber: `LAB-${model}`,
    },
});
for (const row of plan.switches) await addSwitch(device, row);
await device.start();

let running = false;
const control = createServer(async (req, res) => {
    if (req.method === "GET" && req.url === "/ready-json") {
        const fabrics = threadAddress ? device.state.operationalCredentials.commissionedFabrics : undefined;
        res.writeHead(200, { "content-type": "application/json" }).end(JSON.stringify({ model, fabrics }));
        return;
    }
    if (threadAddress && process.env.BILRESA_LAB_LIFECYCLE === "1"
        && req.method === "POST" && req.url === "/factory-reset" && !running) {
        running = true;
        try {
            await device.erase();
            for (const row of plan.switches) {
                if (!device.parts.get(row.endpoint)) await addSwitch(device, row);
            }
            res.writeHead(200, { "content-type": "application/json" })
                .end(JSON.stringify({ fabrics: device.state.operationalCredentials.commissionedFabrics }));
        } catch (error) {
            process.stderr.write(`Test device reset failed: ${error.message}\n`);
            res.writeHead(500).end();
        } finally {
            running = false;
        }
        return;
    }
    if (syntheticBattery && req.method === "POST" && req.url === "/synthetic-battery") {
        await device.act(agent => { agent.get(Battery).state.batPercentRemaining = 126; });
        res.writeHead(200, { "content-type": "application/json" }).end(JSON.stringify({ value: 126 }));
        return;
    }
    const rotationPrefix = name === "wheel" && req.url === "/rotation-prefix";
    const delayed = name === "wheel" && req.url === "/play-delayed";
    const holdOnly = name === "pair" && req.url === "/hold";
    if (req.method !== "POST" || !(req.url === "/play" || delayed || holdOnly || rotationPrefix)) {
        res.writeHead(404).end();
        return;
    }
    if (running) {
        res.writeHead(409).end();
        return;
    }
    running = true;
    try {
        const started = performance.now();
        const playback = [];
        let events = plan.events;
        if (holdOnly) {
            events = events.filter(row => row.endpoint === 2
                && ["InitialPress", "LongPress"].includes(row.event));
        }
        if (rotationPrefix) events = events.slice(0, 2);
        const anchor = holdOnly ? events[0].tick : 0;
        for (const row of events) {
            const delayMs = delayed && row.event === "MultiPressComplete" ? 250 : 0;
            const dueMs = row.tick - anchor + delayMs; // one firmware tick is 1 ms
            const remainingMs = dueMs - (performance.now() - started);
            if (remainingMs > 0) await sleep(remainingMs);
            await publish(device.parts.get(row.endpoint), row);
            playback.push({ endpoint: row.endpoint, event: row.event,
                tick: row.tick, injected_delay_ms: delayMs, elapsed_ms: Math.round(performance.now() - started) });
        }
        res.writeHead(200, { "content-type": "application/json" }).end(JSON.stringify(playback));
    } catch (error) {
        process.stderr.write(`Playback failed: ${error.message}\n`);
        res.writeHead(500).end();
    } finally {
        running = false;
    }
});
if (threadAddress) {
    control.listen(`/lab-controls/${name}.sock`);
} else {
    control.listen(8787);
}
for (const signal of ["SIGTERM", "SIGINT"]) {
    process.once(signal, () => {
        control.close();
        void device.close().then(() => process.exit(0), () => process.exit(1));
    });
}
