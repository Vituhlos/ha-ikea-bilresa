"""Run inside the disposable OTBR container. The peer uses only its radio."""

import ipaddress
import json
from pathlib import Path
from queue import Empty, Queue
import socket
import struct
import subprocess as sp
from threading import Thread
import time

AGENT = "/br/src/agent/otbr-agent"
CTL = "/br/third_party/openthread/repo/src/posix/ot-ctl"
SIM = "/sim/examples/apps"
PORT = 61616
REPORT = {"schema": "bilresa-native-thread/1", "hardware_claim": "none"}


def cmd(*args):
    return sp.check_output(args, text=True, timeout=5).strip()


def eventually(test, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if value := test():
                return value
        except (OSError, sp.CalledProcessError):
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Timed out: {test.__name__}")


class Peer:
    def __init__(self):
        self.proc = sp.Popen(
            [f"{SIM}/cli/ot-cli-mtd", "2"],
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            stderr=sp.STDOUT,
            text=True,
            bufsize=1,
        )
        self.lines = Queue()
        Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.proc.stdout:
            self.lines.put(line.removeprefix("> ").strip())

    def call(self, command):
        self.proc.stdin.write(command + "\n")
        self.proc.stdin.flush()
        result = []
        end = time.monotonic() + 5
        while time.monotonic() < end:
            line = self.lines.get(timeout=max(0.01, end - time.monotonic()))
            if line == "Done":
                return result
            if line.startswith("Error "):
                raise RuntimeError(
                    f"Thread CLI command failed: {command.split()[0:2]} {line}"
                )
            result.append(line)
        raise TimeoutError("Thread CLI did not acknowledge a command")

    def payload(self, expected, timeout=12):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                line = self.lines.get(timeout=max(0.01, end - time.monotonic()))
            except Empty:
                break
            if line.endswith(expected):
                return line
        raise TimeoutError("Thread peer did not receive expected UDP payload")


def ctl(*args):
    lines = cmd(CTL, *args).splitlines()
    if any(line.startswith("Error ") for line in lines):
        raise RuntimeError(f"ot-ctl command failed: {args[:2]}: {lines[-1]}")
    return lines


def dataset_text():
    return next(
        (line for line in ctl("dataset", "active", "-x") if len(line) > 20), None
    )


def peer_omr(peer):
    prefixes = [
        ipaddress.IPv6Network(line.split()[0])
        for line in ctl("br", "omrprefix", "local")
        if line.split() and "/" in line.split()[0]
    ]
    for row in peer.call("ipaddr"):
        try:
            addr = ipaddress.IPv6Address(row)
        except ValueError:
            continue
        # Skip locator IIDs even if the favored prefix is transient at attach.
        is_locator = addr.packed[8:14] == bytes.fromhex("000000fffe00")
        if not is_locator and any(
            prefix.prefixlen == 64 and addr in prefix for prefix in prefixes
        ):
            return str(addr)
    return None


def has_address(row, expected):
    try:
        return ipaddress.IPv6Address(row.split()[-1]) == ipaddress.IPv6Address(expected)
    except (ValueError, IndexError):
        return False


def experiment(client_address):
    processes = []
    output = Path("/tmp/evidence")
    output.mkdir()
    with (output / "otbr.log").open("w") as log:
        try:
            REPORT["phase"] = "spinelforkpty"
            agent = sp.Popen(
                [
                    AGENT,
                    "-I",
                    "wpan0",
                    "-B",
                    "eth0",
                    "-v",
                    "-d",
                    "6",
                    "-s",
                    "--vendor-name",
                    "Virtual Lab",
                    "--model-name",
                    "Thread simulation",
                    "--data-path",
                    "/tmp/otbr-data",
                    f"spinel+hdlc+forkpty://{SIM}/ncp/ot-rcp?forkpty-arg=1",
                ],
                stdout=log,
                stderr=sp.STDOUT,
            )
            processes.append(agent)
            eventually(lambda: "Done" in ctl("version"))
            REPORT["spinelforkpty"] = "Done" in ctl("rcp", "version")
            for command in (
                ("dataset", "init", "new"),
                ("dataset", "commit", "active"),
                ("ifconfig", "up"),
                ("thread", "start"),
            ):
                ctl(*command)
            eventually(lambda: any(x in ctl("state") for x in ("leader", "router")))
            infra_prefix = ipaddress.IPv6Network(f"{client_address}/64", strict=False)
            ctl("route", "add", str(infra_prefix), "s", "med")
            ctl("netdata", "register")
            dataset = dataset_text()
            if dataset is None:
                raise RuntimeError("BR did not expose a generated lab dataset")
            for interface in ("eth0", "wpan0", "lo"):
                path = output / f"{interface}.pcap"
                filter_ = ["ip6", "and", "udp"] if interface != "lo" else ["udp"]
                processes.append(
                    sp.Popen(
                        [
                            "tcpdump",
                            "-U",
                            "-s",
                            "512",
                            "-i",
                            interface,
                            "-c",
                            "100",
                            "-w",
                            str(path),
                            *filter_,
                        ],
                        stdout=sp.DEVNULL,
                        stderr=sp.DEVNULL,
                    )
                )
            REPORT["phase"] = "sleepy_attach"
            peer = Peer()
            processes.append(peer.proc)
            for command in (
                f"dataset set active {dataset}",
                "mode -",
                "ifconfig up",
                "thread start",
                "pollperiod 1000",
            ):
                peer.call(command)
            eventually(lambda: "child" in peer.call("state"))
            REPORT["sleepy_child"] = "-" in peer.call("mode")
            REPORT["phase"] = "routing"
            address = eventually(lambda: peer_omr(peer), 40)
            REPORT["omr"] = address
            peer.call("udp open")
            peer.call(f"udp bind {address} {PORT}")
            eventually(
                lambda: any(
                    str(infra_prefix) in row for row in peer.call("netdata show")
                )
            )
            # A sleepy child can select its SLAAC address before the parent has
            # processed address registration. Wait before sending the first reply.
            eventually(lambda: any(has_address(row, address) for row in ctl("childip")))
            # Reverse and forward directions are distinct application operations.
            peer.call(f"udp send {client_address} {PORT} from-thread")
            peer.payload("from-infra")
            REPORT["bidirectional_udp"] = True
            REPORT["phase"] = "srp"
            ctl("srp", "server", "enable")
            for command in (
                "srp client host name bilresa-sim",
                f"srp client host address {address}",
                f"srp client service add bilresa-sim _bilresa-lab._udp {PORT}",
                "srp client autostart enable",
            ):
                peer.call(command)
            eventually(
                lambda: any(
                    "bilresa-sim" in line for line in ctl("srp", "server", "service")
                ),
                35,
            )
            REPORT["srp_registration"] = True
            peer.payload("discovery-done", timeout=30)
            REPORT["phase"] = "forwarding_outage"
            outage_route = ("ip", "-6", "route")
            cmd(*outage_route, "add", "blackhole", client_address + "/128")
            try:
                peer.call(f"udp send {client_address} {PORT} during-outage")
                time.sleep(2)
                REPORT["sleepy_child_during_outage"] = "child" in peer.call("state")
            finally:
                cmd(*outage_route, "del", "blackhole", client_address + "/128")
            peer.call(f"udp send {client_address} {PORT} after-recovery")
            peer.payload("after-recovery-ack")
            REPORT["phase"] = "finished"
        finally:
            # SIGINT flushes tcpdump captures before the container is removed.
            for process in reversed(processes):
                if process.poll() is None:
                    process.send_signal(2)
                    try:
                        process.wait(timeout=2)
                    except sp.TimeoutExpired:
                        process.kill()
                        process.wait()


def browse(omr):
    """Check that the infrastructure hears the SRP service and its IPv6 address."""
    iface = socket.if_nametoindex("eth0")
    name = b"\x0c_bilresa-lab\x04_udp\x05local\0"
    query = struct.pack("!6H", 0x1234, 0, 1, 0, 0, 0) + name + struct.pack("!2H", 12, 1)
    addr = ipaddress.IPv6Address(omr).packed
    seen_service = seen_address = False
    with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_IF, iface)
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_HOPS, 255)
        sock.settimeout(1)
        for _ in range(25):
            sock.sendto(query, ("ff02::fb", 5353, 0, iface))
            try:
                reply, _origin = sock.recvfrom(4096)
            except TimeoutError:
                continue
            if len(reply) >= 12 and reply[2] & 0x80:
                seen_service |= b"bilresa-sim" in reply and name[:-1] in reply
                seen_address |= addr in reply
                if seen_service and seen_address:
                    break
    return {"service": seen_service, "omr_address": seen_address}


def client():
    sock = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
    sock.bind(("::", PORT))
    sock.settimeout(100)
    payload, origin = sock.recvfrom(1024)
    if payload != b"from-thread":
        raise RuntimeError("Unexpected Thread payload")
    sock.sendto(b"from-infra", origin)
    mdns = browse(origin[0])
    sock.sendto(b"discovery-done", origin)
    sock.settimeout(20)
    received = []
    for _ in range(2):
        data, address = sock.recvfrom(1024)
        if address == origin:
            received.append(data.decode())
            if data == b"after-recovery":
                sock.sendto(b"after-recovery-ack", origin)
                break
    print(
        json.dumps(
            {
                "thread_source": origin[0],
                "payload": payload.decode(),
                "mdns": mdns,
                "after_discovery": received,
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    import sys

    if sys.argv[1] == "client":
        client()
    else:
        try:
            experiment(str(ipaddress.IPv6Address(sys.argv[1])))
        except (RuntimeError, ValueError, OSError, sp.SubprocessError, Empty) as error:
            REPORT["failure"] = str(error)
            raise
        finally:
            print(json.dumps(REPORT), flush=True)
