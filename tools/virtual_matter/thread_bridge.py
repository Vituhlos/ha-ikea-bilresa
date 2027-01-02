"""Test bidirectional application UDP through an isolated OTNS Thread BR."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from .run import docker
from .thread_probe import IMAGE

ECHO_IMAGE = (
    "python@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604"
)
TOKENS = ("separate-initial", "alternate-parent", "br-recovered")
ECHO = """import socket
sock = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
sock.bind(("::1", 45381))
print("ready", flush=True)
while True:
    payload, origin = sock.recvfrom(256)
    print(payload.decode("ascii"), flush=True)
    sock.sendto(b"reply:" + payload, origin)
    if payload == b"br-recovered":
        sock.sendto(b"push:after-bootstrap", origin)
        sock.sendto(bytes((65, 0, 66, 10)), origin)
"""
START = """add br x 100 y 100
host add "echo" "2001:db8:40::1" 45380 45381
go 60
node 1
br init 1 1
br enable
route add 2001:db8:40::/64 s med
netdata register
exit
go 30
add router x 175 y 100
go 60
add sed x 250 y 100
go 60
node 3
state
mode
parent
childtimeout 10
pollperiod 1000
udp open
udp bind :: 45382
udp send 2001:db8:40::1 45380 separate-initial
exit
go 12
"""
ALTERNATE = """go 20
add router x 185 y 100
go 75
radio 2 off
go 120
nodes
node 3
parent
udp send 2001:db8:40::1 45380 alternate-parent
exit
go 12
"""
OUTAGE = """go 20
radio 1 off
ping 3 4
node 3
udp send 2001:db8:40::1 45380 br-outage
exit
go 25
host list
"""
RECOVER = """radio 1 on
go 60
node 3
state
udp send 2001:db8:40::1 45380 br-recovered
exit
go 12
"""


def await_output(read, predicate, label, timeout=12):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        result = read()
        if predicate(result):
            return result
        time.sleep(0.2)
    raise RuntimeError(f"Timed out waiting for {label}")


def run() -> dict:
    run_id = f"bilresa-thread-udp-{uuid4().hex[:12]}"
    echo = f"{run_id}-echo"
    report = {
        "schema": "bilresa-thread-udp/1",
        "run_id": run_id,
        "hardware_claim": "none",
        "backend": "openthread_otns",
        "status": "failed",
        "seed": 873,
        "clock": "otns_simulator_time",
        "matter_application_attached": False,
    }
    try:
        docker(
            "run",
            "-d",
            "--rm",
            "--name",
            echo,
            "--network",
            "none",
            ECHO_IMAGE,
            "python",
            "-u",
            "-c",
            ECHO,
        )
        if docker("inspect", echo, "--format", "{{.HostConfig.NetworkMode}}") != "none":
            raise RuntimeError("The echo service requires a network-none namespace")

        def echo_log():
            return docker("logs", echo)

        await_output(
            echo_log, lambda output: "ready" in output.splitlines(), "IPv6 echo socket"
        )
        with TemporaryDirectory(prefix="bilresa-thread-") as directory:
            output_file = Path(directory) / "otns.log"
            with output_file.open("wb") as spool:
                process = subprocess.Popen(
                    [
                        "docker",
                        "run",
                        "--rm",
                        "-i",
                        "--name",
                        run_id,
                        "--network",
                        f"container:{echo}",
                        "--entrypoint",
                        "otns",
                        IMAGE,
                        "-autogo=false",
                        "-speed=max",
                        "-seed=873",
                        "-web=false",
                        "-no-replay",
                        "-pcap",
                        "off",
                        "-logfile",
                        "off",
                    ],
                    stdin=subprocess.PIPE,
                    stdout=spool,
                    stderr=subprocess.STDOUT,
                )
                try:

                    def send(commands):
                        assert process.stdin is not None
                        process.stdin.write(commands.encode("ascii"))
                        process.stdin.flush()

                    send(START)
                    await_output(
                        echo_log,
                        lambda output: TOKENS[0] in output.splitlines(),
                        TOKENS[0],
                    )
                    send(ALTERNATE)
                    await_output(
                        echo_log,
                        lambda output: TOKENS[1] in output.splitlines(),
                        TOKENS[1],
                    )
                    send(OUTAGE)
                    await_output(
                        lambda: output_file.read_text(
                            encoding="utf-8", errors="replace"
                        ),
                        lambda output: (
                            "RxBytes" in output and "packets received" in output
                        ),
                        "local ICMP reply and external counters during BR outage",
                    )
                    assert "br-outage" not in echo_log().splitlines()
                    send(RECOVER)
                    await_output(
                        echo_log,
                        lambda output: TOKENS[2] in output.splitlines(),
                        TOKENS[2],
                    )
                    send("go 70\nhost list\nexit\n")
                    assert process.wait(timeout=15) == 0
                finally:
                    if process.poll() is None:
                        docker("rm", "-f", run_id, check=False)
                        process.kill()
                        process.wait(timeout=10)
                    assert process.stdin is not None
                    process.stdin.close()
            output = output_file.read_text(encoding="utf-8", errors="replace")
        host_received = [line for line in echo_log().splitlines() if line != "ready"]
        replies = re.findall(r"^Node<3>.*reply:([a-z-]+)", output, re.M)
        parents = re.findall(r"^Ext Addr: ([a-f0-9]+)", output, re.M)
        assert not re.search(r"^Error:", output, re.M)
        assert host_received == list(TOKENS), host_received
        assert replies == list(TOKENS), replies
        assert len(parents) == 2 and parents[0] != parents[1], parents
        assert "push:after-bootstrap" in output
        # The mesh CLI reports the received size but renders inbound bytes as text.
        assert re.search(r"^Node<3>.*4 bytes from .*45380 A\s*$", output, re.M)
        assert "1 packets transmitted, 1 packets received" in output
        report.update(
            status="passed",
            host_received=host_received,
            mesh_replies=replies,
            mesh_icmp_survived_br_outage=True,
            parent_changed=True,
            post_bootstrap_host_push=True,
            binary_cli_nul_truncation=True,
            failed_br_external_reply=False,
            stdout=output,
        )
    except (RuntimeError, OSError, AssertionError, subprocess.SubprocessError) as error:
        report["reason"] = str(error)
    finally:
        docker("rm", "-f", run_id, check=False)
        docker("rm", "-f", echo, check=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = run()
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return int(report["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
