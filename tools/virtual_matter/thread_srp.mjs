/** SRP transport for the pinned Matter.js device advertiser. */
import { execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { isIPv6 } from "node:net";

import { ServerNode } from "@matter/main";
import { Advertisement, Advertiser, getOperationalDeviceQname } from "@matter/protocol";

const ctl = "/peer/src/posix/ot-ctl";

function srp(...args) {
    const result = execFileSync(ctl, ["srp", "client", ...args], { encoding: "utf8", timeout: 5000 });
    if (!result.split(/\r?\n/).includes("Done")) throw new Error(`OpenThread SRP ${args.slice(0, 2).join(" ")} failed: ${result.trim()}`);
}

function encodeTxt(values) {
    return Buffer.concat(Object.entries(values)
        .filter(([, value]) => value !== undefined)
        .map(([key, value]) => Buffer.from(`${key}=${value}`))
        .flatMap(value => {
            if (value.length > 255) throw new RangeError("SRP TXT field exceeds 255 bytes");
            return [Buffer.from([value.length]), value];
        })).toString("hex");
}

class SrpAdvertisement extends Advertisement {
    isDuplicate() {
        return false;
    }

    async onCreate() {
        const d = this.description;
        const service = this.isOperational() ? "_matter._tcp" : "_matterc._udp";
        const subtypes = this.isOperational()
            ? [`_I${this.service.split("-")[0]}`]
            : [`_L${d.discriminator}`, `_S${d.discriminator >> 8}`, `_T${d.deviceType}`, "_CM"];
        const values = this.isOperational() ? {
            SII: d.idleInterval, SAI: d.activeInterval, SAT: d.activeThreshold,
        } : {
            D: d.discriminator, DT: d.deviceType, DN: d.name, CM: d.mode,
            VP: `${d.vendorId}+${d.productId}`,
        };
        srp("service", "add", this.service, [service, ...subtypes].join(","),
            String(this.advertiser.port), "0", "0", encodeTxt(values) || "00");
        this.registeredType = service;
        console.log(JSON.stringify({ kind: "srp-add", service, instance: this.service, time_ms: Date.now() }));
    }

    async onClose() {
        if (this.registeredType) srp("service", "remove", this.service, this.registeredType);
    }

    // OpenThread handles announcements and renewal after Add.
    async run() {}
}

class SrpAdvertiser extends Advertiser {
    commissionable = randomBytes(8).toString("hex").toUpperCase();

    constructor(port) {
        super();
        this.port = port;
    }

    getAdvertisement(description) {
        const service = description.kind === "commissionable" ? this.commissionable
            : description.kind === "operational"
                ? getOperationalDeviceQname(description.fabric.globalId, description.fabric.nodeId).split(".")[0]
                : undefined;
        if (!service) return undefined;
        return [...this.advertisements].find(ad => ad.service === service)
            ?? new SrpAdvertisement(this, service, description);
    }
}

export function threadNode(address, name, port) {
    if (!isIPv6(address) || !["pair", "wheel"].includes(name)) throw new Error("Invalid Thread Lab endpoint");
    // A scoped Matter process restart keeps the same OpenThread daemon and SRP host.
    if (process.env.BILRESA_THREAD_KEEP_SRP !== "1") {
        srp("host", "name", `bilresa-${name}`);
        srp("host", "address", address);
        srp("autostart", "enable");
    }
    return class ThreadNode extends ServerNode {
        createRuntime() {
            const runtime = super.createRuntime();
            const advertiser = new SrpAdvertiser(port);
            Object.defineProperty(runtime, "mdnsAdvertiser", { get: () => advertiser });
            return runtime;
        }
    };
}
