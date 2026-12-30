"""Run Matter.js devices on separate Thread TUNs and verify their stock HA path."""

from __future__ import annotations

import argparse
from hashlib import sha256
from ipaddress import IPv6Address, IPv6Network
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from tests.lab.agentlab.firmware_observations import observe
from tools.virtual_matter.engine import document, dump

from .run import DEFAULT_SCENARIO, HA, HERE, MATTER, REPO, docker, mount
from .subscription_recovery import (
    diagnostic_timeline,
    recovery_observer,
    successful_subscriptions,
)

ROUTER_IMAGE = "bilresa-stage5-otbr:21e93b2"
ENDPOINT_IMAGE = "bilresa-stage6-endpoint:21e93b2"
RCP = "/sim/examples/apps/ncp/ot-rcp"
BR = "/br/src/agent/otbr-agent"
BR_CTL = "/br/third_party/openthread/repo/src/posix/ot-ctl"
PEER = "/peer/src/posix/ot-daemon"
PEER_CTL = "/peer/src/posix/ot-ctl"
DATASET_ARGS = (
    "dataset init new",
    "dataset commit active",
    "ifconfig up",
    "thread start",
)


def wait_for(get, seconds, label):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if result := get():
            return result
        time.sleep(0.5)
    raise RuntimeError(f"Timed out: {label}")


def cli(name, binary, command, optional=False):
    output = docker(
        "exec", name, binary, *command.split(), check=not optional, timeout=8
    )
    if "Done" not in output.splitlines():
        if optional:
            return []
        raise RuntimeError(
            f"OpenThread command failed: {command.split()[0:2]}: {output}"
        )
    return [line for line in output.splitlines() if line != "Done"]


def ipv6_of(rows, prefix):
    for line in rows:
        try:
            address = IPv6Address(line.split()[-1])
        except (ValueError, IndexError):
            continue
        if address in prefix and address.packed[8:14] != bytes.fromhex("000000fffe00"):
            return str(address)
    return None


def packets(path):
    """Read bounded tcpdump classic pcap, with Ethernet or raw IPv6 link type."""
    data = path.read_bytes()
    if len(data) > 24 * 1024 * 1024 or len(data) < 24:
        raise ValueError("Invalid Lab capture size")
    magic = {
        b"\xd4\xc3\xb2\xa1": ("<", 1_000_000),
        b"\xa1\xb2\xc3\xd4": (">", 1_000_000),
    }
    if data[:4] not in magic:
        raise ValueError("Expected standard microsecond pcap")
    order, precision = magic[data[:4]]
    link = struct.unpack_from(order + "I", data, 20)[0] & 0xFFFF
    if link not in (1, 101, 229):
        raise ValueError("Unsupported Lab pcap link type")
    index = 24
    while index + 16 <= len(data):
        sec, frac, captured, _ = struct.unpack_from(order + "4I", data, index)
        index += 16
        frame = data[index : index + captured]
        index += captured
        if len(frame) != captured:
            raise ValueError("Truncated Lab capture")
        if link == 1:
            if frame[12:14] != b"\x86\xdd":
                continue
            frame = frame[14:]
        if len(frame) < 48 or frame[0] >> 4 != 6 or frame[6] != 17:
            continue
        src, dst = str(IPv6Address(frame[8:24])), str(IPv6Address(frame[24:40]))
        sport, dport, udp_length = struct.unpack_from("!3H", frame, 40)
        if udp_length < 8 or len(frame) < 40 + udp_length:
            continue
        yield (
            sec + frac / precision,
            src,
            dst,
            sport,
            dport,
            frame[48 : 40 + udp_length],
        )


def correlate(output, addresses, ha=None):
    interfaces = {}
    for interface in ("eth0", "wpan0"):
        by_packet = {}
        for stamp, src, dst, sport, dport, payload in packets(
            output / f"{interface}.pcap"
        ):
            if 5540 not in (sport, dport) or not ({src, dst} & set(addresses.values())):
                continue
            key = (src, dst, sport, dport, sha256(payload).hexdigest())
            by_packet.setdefault(key, []).append(stamp)
        interfaces[interface] = by_packet
    common = interfaces["eth0"].keys() & interfaces["wpan0"].keys()
    rows = {}
    for actor, address in addresses.items():
        relevant = [key for key in common if address in key[:2]]
        peers = sorted({key[1] if key[0] == address else key[0] for key in relevant})
        rows[actor] = {
            "endpoint_omr": address,
            "infrastructure_peers": peers,
            "to_device": sum(key[1] == address for key in relevant),
            "from_device": sum(key[0] == address for key in relevant),
            "max_capture_delta_ms": round(
                max(
                    (
                        min(
                            abs(a - b)
                            for a in interfaces["eth0"][key]
                            for b in interfaces["wpan0"][key]
                        )
                        for key in relevant
                    ),
                    default=0,
                )
                * 1000,
                3,
            ),
            "first_packet_unix_s": min(
                (min(interfaces["eth0"][k]) for k in relevant), default=None
            ),
            "last_packet_unix_s": max(
                (max(interfaces["eth0"][k]) for k in relevant), default=None
            ),
        }
        original = (ha or {}).get("devices", {}).get(actor, {})
        packet_times = sorted(
            t for key in relevant if key[0] == address for t in interfaces["eth0"][key]
        )
        events = []
        for event in original.get("matter_events", []):
            received = event.get("received_unix_ms")
            if received is None:
                continue
            prior = max((t for t in packet_times if t * 1000 <= received), default=None)
            events.append(
                {
                    "event_number": str(event["event_number"]),
                    "server_observed_unix_ms": received,
                    "preceding_endpoint_datagram_gap_ms": round(
                        received - prior * 1000, 3
                    )
                    if prior is not None
                    else None,
                }
            )
        if events:
            rows[actor]["event_clock_correlation"] = events
            rows[actor]["target_updated"] = original["target"]["last_updated"]
    return rows


def fault_packets(output, fault):
    counts = {}
    for interface in ("eth0", "wpan0"):
        counts[interface] = sum(
            fault["started_unix_s"] <= time <= fault["restored_unix_s"]
            and dst == fault["target"]
            and dport == 5540
            for time, _src, dst, _sport, dport, _payload in packets(
                output / f"{interface}.pcap"
            )
        )
    return counts


def reverse_fault_packets(output, fault):
    return {
        interface: sum(
            fault["started_unix_s"] <= stamp <= fault["restored_unix_s"]
            and src == fault["target"]
            and sport == 5540
            for stamp, src, _dst, sport, _dport, _payload in packets(
                output / f"{interface}.pcap"
            )
        )
        for interface in ("eth0", "wpan0")
    }


def endpoint_read(ha, node):
    script = """
import asyncio
import json
import sys
import aiohttp
from ha_experiment import matter_command, wait_matter

async def read():
    async with aiohttp.ClientSession() as session:
        async with await wait_matter(session) as ws:
            await ws.receive_json(timeout=4)
            try:
                async with asyncio.timeout(8):
                    result = await matter_command(
                        ws, "read", node_id=int(sys.argv[1]),
                        event_paths=[{"path": "*/59/*"}],
                    )
            except TimeoutError:
                return {"status": "timeout"}
            except RuntimeError as error:
                return {"status": "server_error", "detail": str(error)}
            return {"status": "read", "event_numbers": [
                str(event["event_number"]) for event in result["events"]
            ]}

print(json.dumps(asyncio.run(read())))
"""
    return json.loads(
        docker(
            "exec",
            "--workdir",
            "/lab",
            ha,
            "python",
            "-c",
            script,
            str(node),
            timeout=28,
        )
    )


def forwarding_control(
    router, ha, destination, node, *, hold=0, controller=None, passive=False
):
    baseline = endpoint_read(ha, node)
    if baseline["status"] != "read" or not baseline["event_numbers"]:
        raise RuntimeError("Matter read control did not reach the baseline endpoint")
    route = ("exec", router, "ip", "-6", "route")
    docker(*route, "add", "blackhole", f"{destination}/128")
    start = time.time()
    source_rule = False
    source_route = False
    try:
        if controller:
            # Block the reverse direction using an isolated Linux policy route.
            docker(*route, "add", "blackhole", f"{controller}/128", "table", "717")
            source_route = True
            docker(
                "exec",
                router,
                "ip",
                "-6",
                "rule",
                "add",
                "pref",
                "717",
                "from",
                f"{destination}/128",
                "lookup",
                "717",
            )
            source_rule = True
        blocked = {"status": "not_requested"} if passive else endpoint_read(ha, node)
        time.sleep(max(0, hold - (time.time() - start)))
    finally:
        if source_rule:
            docker("exec", router, "ip", "-6", "rule", "del", "pref", "717")
        if source_route:
            docker(*route, "del", "blackhole", f"{controller}/128", "table", "717")
        docker(*route, "del", "blackhole", f"{destination}/128")
    restored_at = time.time()
    recovered = {"status": "deferred"} if hold else endpoint_read(ha, node)
    return {
        "type": "injected_router_blackhole",
        "reverse_direction_blocked": bool(controller),
        "target": destination,
        "started_unix_s": start,
        "restored_unix_s": restored_at,
        "baseline": baseline,
        "during": blocked,
        "after": recovered,
        "passed": passive
        or (blocked["status"] != "read" and (bool(hold) or recovered == baseline)),
    }


def run(
    output,
    sleepy,
    negative=False,
    *,
    event_source="core_matter_client",
    outage=0,
    observe_recovery=0,
    passive_outage=False,
    lifecycle=False,
):
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    ident = uuid4().hex[:12]
    tag = f"bilresa-thread-matter-{ident}"
    infra = f"{tag}-infra"
    volume = f"{tag}-spinel"
    controls = f"{tag}-controls"
    control_mount = f"type=volume,source={controls},target=/lab-controls"
    transport_mount = f"type=volume,source={volume},target=/lab-spinel"
    prefix = IPv6Network(f"fd58:{ident[:4]}:{ident[4:8]}:{ident[8:]}::/64")
    router_ip = str(prefix[11])
    router = f"{tag}-router"
    report = {
        "schema": "bilresa-thread-matter/1",
        "hardware_claim": "none",
        "status": "failed",
        "requested_event_source": event_source,
    }
    containers = []
    networks = []
    addresses = {}

    def service(name, *args):
        container = f"{tag}-{name}"
        containers.append(container)
        docker("run", "-d", "--pull", "never", "--name", container, *args)
        return container

    def netns_ip(name, *args):
        return docker(
            "run",
            "--rm",
            "--pull",
            "never",
            "--network",
            f"container:{name}",
            "--cap-add",
            "NET_ADMIN",
            ROUTER_IMAGE,
            "ip",
            "-6",
            *args,
        )

    def routed(name, subnet, via, source):
        netns_ip(name, "addr", "replace", f"{source}/64", "dev", "eth0", "nodad")
        netns_ip(
            name,
            "route",
            "replace",
            str(subnet),
            "via",
            via,
            "dev",
            "eth0",
            "src",
            str(source),
        )

    def start_device(peer, address, actor, *, keep_srp=False):
        docker(
            "exec",
            "-d",
            "--env",
            f"BILRESA_THREAD_ADDRESS={address}",
            "--env",
            "MATTER_STORAGE_PATH=/tmp/device",
            "--env",
            "MATTER_LOG_LEVEL=warn",
            "--env",
            f"BILRESA_LAB_LIFECYCLE={int(lifecycle)}",
            "--env",
            f"BILRESA_THREAD_KEEP_SRP={int(keep_srp)}",
            peer,
            "sh",
            "-ec",
            "echo $$ >/tmp/device.pid; exec node /app/lab/device.mjs "
            '/app/plan.json "$1" >>/tmp/device.log 2>&1',
            "device",
            actor,
        )

    def lifecycle_call(ha, action, actor, node=None):
        args = (str(node),) if node is not None else ()
        return json.loads(
            docker(
                "exec",
                ha,
                "python",
                "/lab/ha_lifecycle.py",
                action,
                actor,
                *args,
                timeout=115,
            )
        )

    def start_thread_daemon(peer, actor, index):
        socket_path = f"/lab-spinel/radio-{index}.sock"
        for attempt in (1, 2):
            docker(
                "exec",
                "-d",
                router,
                "sh",
                "-ec",
                'exec python /relay.py "$1" >>"/tmp/relay-$1.log" 2>&1',
                "relay",
                str(index),
            )
            wait_for(
                lambda: (
                    docker(
                        "exec",
                        router,
                        "sh",
                        "-ec",
                        '[ -S "$1" ] && echo ready',
                        "socket",
                        socket_path,
                        check=False,
                    )
                    == "ready"
                ),
                20,
                f"{actor} Spinel socket",
            )
            docker(
                "exec",
                "-d",
                peer,
                "sh",
                "-ec",
                'exec "$@" >>/tmp/ot.log 2>&1',
                "ot-peer",
                PEER,
                "-I",
                "wpan0",
                "--data-path",
                "/tmp/ot-peer",
                f"spinel+hdlc+unix://{socket_path}",
            )
            try:
                wait_for(
                    lambda: cli(peer, PEER_CTL, "version", optional=True),
                    18,
                    f"{actor} ot-daemon",
                )
                report.setdefault("thread_daemon_attempts", {})[actor] = attempt
                return
            except RuntimeError:
                if attempt == 2:
                    raise
                docker("exec", peer, "pkill", "-TERM", "-x", "ot-daemon", check=False)
                # The transport volume belongs only to this lab run.
                docker("exec", router, "rm", "-f", "--", socket_path)
                time.sleep(1)

    with TemporaryDirectory(prefix="bilresa-thread-matter-") as temp:
        scratch = Path(temp)
        scenario = scratch / "plan.json"
        dump(scenario, observe(document(DEFAULT_SCENARIO), include_plan=True))
        config = scratch / "configuration.yaml"
        config.write_text(
            "homeassistant:\n  name: BILRESA Thread Lab\nhttp:\napi:\nconfig:\n"
            "frontend:\nwebsocket_api:\ndemo:\n",
            encoding="utf-8",
        )
        try:
            report["phase"] = "isolated_networks"
            docker(
                "network",
                "create",
                "--internal",
                "--ipv6",
                "--subnet",
                str(prefix),
                infra,
            )
            networks.append(infra)
            docker("volume", "create", volume)
            docker("volume", "create", controls)
            service(
                "router",
                "--network",
                infra,
                "--ip6",
                router_ip,
                "--cap-add",
                "NET_ADMIN",
                "--device",
                "/dev/net/tun",
                "--sysctl",
                "net.ipv6.conf.all.forwarding=1",
                "--mount",
                transport_mount,
                *mount(HERE / "native_thread/spinel_relay.py", "/relay.py"),
                ROUTER_IMAGE,
                "sleep",
                "600",
            )
            docker(
                "exec",
                "-d",
                router,
                "sh",
                "-ec",
                'exec "$@" >/tmp/otbr.log 2>&1',
                "otbr",
                BR,
                "-I",
                "wpan0",
                "-B",
                "eth0",
                "-s",
                "-v",
                "-d",
                "6",
                "--vendor-name",
                "Virtual Lab",
                "--model-name",
                "Thread simulation",
                "--data-path",
                "/tmp/otbr",
                f"spinel+hdlc+forkpty://{RCP}?forkpty-arg=1",
            )
            report["phase"] = "spinel_and_dataset"
            wait_for(lambda: cli(router, BR_CTL, "version", optional=True), 25, "OTBR")
            for command in DATASET_ARGS:
                cli(router, BR_CTL, command)
            wait_for(
                lambda: set(cli(router, BR_CTL, "state")) & {"leader", "router"},
                35,
                "Thread leader",
            )
            dataset, *_ = cli(router, BR_CTL, "dataset active -x")
            cli(router, BR_CTL, "srp server enable")

            def find_prefix(kind):
                for row in cli(router, BR_CTL, f"br {kind} local"):
                    try:
                        net = IPv6Network(row.split()[0])
                    except (ValueError, IndexError):
                        continue
                    if net.prefixlen == 64:
                        return net
                return None

            omr = wait_for(lambda: find_prefix("omrprefix"), 35, "OTBR OMR prefix")
            on_link = wait_for(
                lambda: find_prefix("onlinkprefix"), 35, "OTBR on-link prefix"
            )
            docker(
                "exec",
                router,
                "ip",
                "-6",
                "addr",
                "replace",
                f"{on_link[11]}/64",
                "dev",
                "eth0",
                "nodad",
            )
            cli(router, BR_CTL, f"route add {on_link} s med")
            cli(router, BR_CTL, "netdata register")
            report["prefixes"] = {"omr": str(omr), "on_link": str(on_link)}
            for interface in ("eth0", "wpan0"):
                docker(
                    "exec",
                    "-d",
                    router,
                    "tcpdump",
                    "-U",
                    "-s",
                    "1536",
                    "-c",
                    "10000",
                    "-i",
                    interface,
                    "-w",
                    f"/tmp/{interface}.pcap",
                    "ip6",
                    "and",
                    "udp",
                    "and",
                    "(",
                    "port",
                    "5540",
                    "or",
                    "port",
                    "5353",
                    ")",
                )
            report["phase"] = "endpoint_thread_tun"
            for index, actor in enumerate(("pair", "wheel"), 2):
                peer = service(
                    actor,
                    "--network",
                    "none",
                    "--cap-add",
                    "NET_ADMIN",
                    "--device",
                    "/dev/net/tun",
                    "--mount",
                    transport_mount,
                    "--mount",
                    control_mount,
                    *mount(HERE, "/app/lab"),
                    *mount(scenario, "/app/plan.json"),
                    ENDPOINT_IMAGE,
                    "sleep",
                    "600",
                )
                start_thread_daemon(peer, actor, index)
                if lifecycle:
                    no_dataset = not cli(
                        peer, PEER_CTL, "dataset active -x", optional=True
                    )
                    report.setdefault("initial_thread_dataset_absent", {})[actor] = (
                        no_dataset
                    )
                    if not no_dataset:
                        raise RuntimeError(
                            "Fresh peer unexpectedly retains a Thread dataset"
                        )
                for command in (
                    f"dataset set active {dataset}",
                    f"mode {'-' if sleepy else 'rn'}",
                    "ifconfig up",
                    "thread start",
                ):
                    cli(peer, PEER_CTL, command)
                if sleepy:
                    cli(peer, PEER_CTL, "pollperiod 300")
                wait_for(
                    lambda peer=peer: "child" in cli(peer, PEER_CTL, "state"),
                    45,
                    f"{actor} attach",
                )
                address = wait_for(
                    lambda peer=peer: ipv6_of(cli(peer, PEER_CTL, "ipaddr"), omr),
                    45,
                    f"{actor} OMR",
                )
                wait_for(
                    lambda address=address: (
                        ipv6_of(cli(router, BR_CTL, "childip"), omr) == address
                        or any(
                            row.endswith(address)
                            for row in cli(router, BR_CTL, "childip")
                        )
                    ),
                    35,
                    f"{actor} parent registration",
                )
                docker(
                    "exec",
                    peer,
                    "ip",
                    "-6",
                    "route",
                    "replace",
                    str(on_link),
                    "dev",
                    "wpan0",
                    "src",
                    address,
                )
                networks_of_peer = docker(
                    "inspect", peer, "--format", "{{json .NetworkSettings.Networks}}"
                )
                if set(json.loads(networks_of_peer)) != {"none"}:
                    raise RuntimeError(
                        "Matter peer was attached to an infrastructure network"
                    )
                linux_addrs = json.loads(
                    docker("exec", peer, "ip", "-j", "-6", "address", "show")
                )
                if {row["ifname"] for row in linux_addrs if row.get("addr_info")} - {
                    "lo",
                    "wpan0",
                }:
                    raise RuntimeError("Non-Thread IPv6 path exists")
                report.setdefault("endpoint_network", {})[actor] = {
                    "network_mode": "none",
                    "ipv6_interfaces": [
                        row["ifname"] for row in linux_addrs if row.get("addr_info")
                    ],
                    "thread_mode": cli(peer, PEER_CTL, "mode"),
                    "parent": cli(peer, PEER_CTL, "parent"),
                    "poll_period_ms": cli(peer, PEER_CTL, "pollperiod")
                    if sleepy
                    else None,
                }
                addresses[actor] = address
                start_device(peer, address, actor)

            report["phase"] = "srp_to_mdns"
            wait_for(
                lambda: (
                    sum(
                        "_matterc._udp" in row
                        for row in cli(router, BR_CTL, "srp server service")
                    )
                    >= 2
                ),
                45,
                "two commissionable SRP services",
            )
            matter = service(
                "matter",
                "--network",
                infra,
                "--network-alias",
                "matter",
                MATTER,
                "--enable-test-net-dcl",
                "--dcl-offline",
                "--disable-ota",
                "--disable-thread-diagnostics",
                "--disable-dashboard",
            )
            routed(matter, omr, router_ip, on_link[21])
            ha = service(
                "ha",
                "--network",
                infra,
                "--env",
                f"BILRESA_EVENT_SOURCE={event_source}",
                "--env",
                "BILRESA_THREAD_CONTROLS=1",
                "--mount",
                control_mount,
                *mount(config, "/config/configuration.yaml"),
                *mount(
                    REPO / "custom_components/ikea_bilresa",
                    "/config/custom_components/ikea_bilresa",
                ),
                *mount(HERE, "/lab"),
                *mount(scenario, "/tmp/bilresa-plan.json"),
                HA,
            )
            routed(ha, omr, router_ip, on_link[22])
            report["phase"] = "home_assistant"
            report["ha_started_unix_s"] = time.time()
            report["ha"] = json.loads(
                docker(
                    "exec",
                    ha,
                    "python",
                    "/lab/ha_experiment.py",
                    "initial",
                    timeout=240,
                )
            )
            report["ha_completed_unix_s"] = time.time()
            report["commissioning"] = "on_network_discovery_on_pre_attached_thread"
            report["endpoint_addresses"] = addresses
            if lifecycle:
                report["phase"] = "persistence_and_fabric"
                life = report["lifecycle"] = {}
                pair = f"{tag}-pair"
                pair_id = report["ha"]["devices"]["pair"]["node_id"]
                wheel_id = report["ha"]["devices"]["wheel"]["node_id"]
                life["pair_before"] = lifecycle_call(ha, "state", "pair")
                life["pair_history_before"] = endpoint_read(ha, pair_id)
                docker("exec", pair, "sh", "-ec", 'kill -TERM "$(cat /tmp/device.pid)"')
                wait_for(
                    lambda: (
                        docker(
                            "exec",
                            pair,
                            "sh",
                            "-ec",
                            "[ ! -S /lab-controls/pair.sock ] && echo stopped",
                            check=False,
                        )
                        == "stopped"
                    ),
                    30,
                    "pair process shutdown",
                )
                start_device(pair, addresses["pair"], "pair", keep_srp=True)
                life["pair_after_process_restart"] = lifecycle_call(ha, "state", "pair")
                if life["pair_after_process_restart"].get("fabrics") != 1:
                    raise RuntimeError("Pair fabric did not survive process restart")
                life["pair_history_after_restart"] = wait_for(
                    lambda: (
                        result
                        if (result := endpoint_read(ha, pair_id))["status"] == "read"
                        else None
                    ),
                    75,
                    "same pair node after scoped restart",
                )
                life["wheel_removed"] = lifecycle_call(ha, "remove", "wheel", wheel_id)
                life["wheel_after_remove"] = lifecycle_call(ha, "state", "wheel")
                if life["wheel_after_remove"].get("fabrics") != 0:
                    raise RuntimeError("Wheel kept its fabric after stock removal")
                life["wheel_recommissioned"] = lifecycle_call(ha, "commission", "wheel")
                life["wheel_after_erase"] = lifecycle_call(ha, "erase", "wheel")
                if life["wheel_after_erase"].get("fabrics") != 0:
                    raise RuntimeError("Wheel retained a fabric after Matter erase")
            if negative:
                report["phase"] = "negative_control"
                node = report["ha"]["devices"]["wheel"]["node_id"]
                if observe_recovery:
                    before = list(
                        successful_subscriptions(
                            docker("logs", "--tail", "500", matter), node
                        )
                    )
                    if not before:
                        raise RuntimeError(
                            "Missing stock subscription log for the wheel"
                        )
                    report["stock_subscription"] = {"before": before[-1], "node": node}
                    report["pre_fault_unix_s"] = time.time()
                    dump(output / "progress.json", report)
                report["route_fault"] = forwarding_control(
                    router,
                    ha,
                    addresses["wheel"],
                    node,
                    hold=outage,
                    controller=str(on_link[21]) if outage else None,
                    passive=passive_outage,
                )
                if not report["route_fault"]["passed"]:
                    raise RuntimeError("Matter negative path control did not pass")
                if observe_recovery:
                    report["phase"] = "awaiting_stock_subscription"
                    dump(output / "progress.json", report)
                    stock = report["stock_subscription"]
                    stock["after"] = recovery_observer(
                        matter,
                        node,
                        report["route_fault"]["started_unix_s"],
                        stock["before"]["id"],
                        observe_recovery,
                    )
                    report["subscription_recovery"] = (
                        "fresh_subscription"
                        if stock["after"]
                        else "not_observed_within_budget"
                    )
                    if stock["after"]:
                        if outage:
                            report["route_fault"]["after"] = endpoint_read(ha, node)
                        report["recovery_ha"] = json.loads(
                            docker(
                                "exec",
                                ha,
                                "python",
                                "/lab/ha_experiment.py",
                                "thread-recovery",
                                timeout=125,
                            )
                        )
                else:
                    try:
                        report["recovery_ha"] = json.loads(
                            docker(
                                "exec",
                                ha,
                                "python",
                                "/lab/ha_experiment.py",
                                "thread-recovery",
                                timeout=125,
                            )
                        )
                        report["subscription_recovery"] = "automatic"
                    except (RuntimeError, subprocess.SubprocessError) as error:
                        report["automatic_recovery_error"] = str(error)[-2000:]
                        docker("restart", "--time", "12", matter)
                        routed(matter, omr, router_ip, on_link[21])
                        report["recovery_ha"] = json.loads(
                            docker(
                                "exec",
                                ha,
                                "python",
                                "/lab/ha_experiment.py",
                                "restart-matter",
                                timeout=170,
                            )
                        )
                        report["subscription_recovery"] = (
                            "observed_after_matter_server_restart"
                        )
            report["phase"] = "capture"
            report["status"] = "observed"
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            report["error"] = str(error)
        finally:
            docker("exec", router, "pkill", "-INT", "-x", "tcpdump", check=False)
            for filename in (
                "eth0.pcap",
                "wpan0.pcap",
                "otbr.log",
                "relay-2.log",
                "relay-3.log",
            ):
                docker("cp", f"{router}:/tmp/{filename}", str(output), check=False)
            for name in containers:
                if name.endswith(("-pair", "-wheel")):
                    for filename in ("device.log", "ot.log"):
                        docker(
                            "cp",
                            f"{name}:/tmp/{filename}",
                            str(output / f"{name.rsplit('-', 1)[-1]}-{filename}"),
                            check=False,
                        )
                else:
                    log = docker(
                        "logs",
                        "--tail",
                        "1500" if observe_recovery else "100",
                        name,
                        check=False,
                    )
                    if (
                        log
                        and name.endswith("-matter")
                        and "stock_subscription" in report
                    ):
                        stock = report["stock_subscription"]
                        stock["timeline"] = diagnostic_timeline(log, stock["node"])
                    if log:
                        (output / f"{name.rsplit('-', 1)[-1]}.log").write_text(
                            log, encoding="utf-8"
                        )
            for name in reversed(containers):
                docker("rm", "-f", "-v", name, check=False)
            docker("volume", "rm", volume, controls, check=False)
            for name in reversed(networks):
                docker("network", "rm", name, check=False)
            report["environment_removed"] = not docker(
                "ps", "-aq", "--filter", f"name=^{tag}-"
            ) and not docker("network", "ls", "-q", "--filter", f"name=^{tag}-")
            if all((output / f"{i}.pcap").is_file() for i in ("eth0", "wpan0")):
                report["packet_correlation"] = correlate(
                    output, addresses, report.get("ha")
                )
                if "route_fault" in report:
                    report["route_fault"]["packets_during"] = fault_packets(
                        output, report["route_fault"]
                    )
                    counts = report["route_fault"]["packets_during"]
                    reverse = reverse_fault_packets(output, report["route_fault"])
                    report["route_fault"]["reverse_packets_during"] = reverse
                    report["route_fault"]["packet_path_blocked"] = (
                        counts["eth0"] > 0 and counts["wpan0"] == 0
                    ) or (
                        report["route_fault"]["reverse_direction_blocked"]
                        and reverse["wpan0"] > 0
                        and reverse["eth0"] == 0
                    )
            if (
                report["status"] == "observed"
                and report["environment_removed"]
                and all(
                    row["to_device"] > 0 and row["from_device"] > 0
                    for row in report.get("packet_correlation", {}).values()
                )
                and set(report.get("packet_correlation", {})) == {"pair", "wheel"}
                and (not negative or report["route_fault"].get("packet_path_blocked"))
                and (not observe_recovery or "recovery_ha" in report)
            ):
                report["status"] = "passed"
            dump(output / "report.json", report)
    return int(report["status"] != "passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-directory", type=Path, required=True)
    parser.add_argument("--sleepy", action="store_true")
    parser.add_argument("--negative", action="store_true")
    parser.add_argument(
        "--event-source",
        choices=("core_matter_client", "dedicated_websocket"),
        default="core_matter_client",
    )
    parser.add_argument("--outage-seconds", type=int, default=0)
    parser.add_argument("--observe-recovery", type=int, default=0)
    parser.add_argument("--passive-outage", action="store_true")
    parser.add_argument("--lifecycle", action="store_true")
    args = parser.parse_args()
    if not (
        0 <= args.outage_seconds <= 180
        and 0 <= args.observe_recovery <= 180
        and (not args.outage_seconds or args.observe_recovery)
        and (not args.passive_outage or args.outage_seconds)
        and not (args.lifecycle and (args.negative or args.observe_recovery))
    ):
        parser.error("Outage and no-restart observation budgets must be within 0–180 s")
    return run(
        args.out_directory,
        args.sleepy,
        args.negative or bool(args.observe_recovery),
        event_source=args.event_source,
        outage=args.outage_seconds,
        observe_recovery=args.observe_recovery,
        passive_outage=args.passive_outage,
        lifecycle=args.lifecycle,
    )


if __name__ == "__main__":
    raise SystemExit(main())
