import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";
import { Endpoint } from "@matter/main";
import { DescriptorServer } from "@matter/main/behaviors/descriptor";
import { SwitchBehavior } from "@matter/main/behaviors/switch";
import { GenericSwitchDevice } from "@matter/main/devices/generic-switch";

export { addSwitch, loadPlan, publish };

const SCHEMA = "bilresa-firmware-observation/1";
const EVENTS = {
    InitialPress: "initialPress", ShortRelease: "shortRelease",
    LongPress: "longPress", LongRelease: "longRelease",
    MultiPressOngoing: "multiPressOngoing", MultiPressComplete: "multiPressComplete",
};

function loadPlan(path, name) {
    assert(statSync(path).size <= 16 * 1024 * 1024, "plan exceeds 16 MiB");
    const report = JSON.parse(readFileSync(path, "utf8"));
    assert.equal(report.schema, SCHEMA);
    const actor = report.devices[name];
    assert(["ready", "match"].includes(actor?.status), "device must have a supported firmware prediction");
    assert(["E2489", "E2490"].includes(actor.model));
    const template = actor.protocol_template;
    assert(template?.switches.length > 0 && template.switches.length <= 9);
    assert(template.events.length > 0 && template.events.length <= 512);
    const ids = new Set(template.switches.map(row => row.endpoint));
    assert.equal(ids.size, template.switches.length);
    for (const row of template.switches) {
        assert(Number.isInteger(row.endpoint) && row.endpoint > 0 && row.endpoint <= 9);
        assert([22, 30].includes(row.feature_map));
        assert([2, 3, 18].includes(row.multi_press_max));
        assert(Array.isArray(row.tags) && row.tags.length <= 4);
    }
    let lastTick = 0;
    for (const row of template.events) {
        assert(Number.isInteger(row.tick) && row.tick >= lastTick);
        assert(ids.has(row.endpoint) && Object.hasOwn(EVENTS, row.event));
        lastTick = row.tick;
    }
    return { model: actor.model, digest: report.recording_sha256, ...template };
}

function addSwitch(device, row) {
    const features = ["MomentarySwitch", "MomentarySwitchRelease", "MomentarySwitchMultiPress"];
    if (row.feature_map & 8) features.push("MomentarySwitchLongPress");
    const definition = GenericSwitchDevice.with(SwitchBehavior.with(...features), DescriptorServer.with("TagList"));
    const tagList = row.tags.map(tag => ({
        mfgCode: tag["0"] ?? null,
        namespaceId: tag["1"],
        tag: tag["2"],
        ...(tag["3"] === undefined ? {} : { label: tag["3"] }),
    }));
    return device.add(new Endpoint(definition, {
        id: `switch-${row.endpoint}`,
        number: row.endpoint,
        switch: { numberOfPositions: 2, currentPosition: 0, multiPressMax: row.multi_press_max },
        descriptor: { tagList },
    }));
}

async function publish(endpoint, row) {
    await endpoint.act(agent => {
        const sw = agent.get(SwitchBehavior);
        if (row.event === "InitialPress") sw.state.currentPosition = 1;
        if (row.event === "ShortRelease" || row.event === "LongRelease") sw.state.currentPosition = 0;
        sw.events[EVENTS[row.event]].emit(row.payload, sw.context);
    });
}
