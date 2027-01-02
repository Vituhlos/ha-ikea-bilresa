"""Run a pinned OpenThread/OTNS radio-loss control without a host network."""

import argparse
import json
from pathlib import Path
import re
import subprocess
from uuid import uuid4

IMAGE = (
    "openthread/otns-playground@sha256:"
    "6058b3f9d0b77c01651d9e189c26bfc154f44d435a0ae511423dd29ed32f62fc"
)
COMMANDS = """add br x 100 y 100
add sed x 110 y 100
go 60
partitions
node 2
state
mode
parent
exit
ping 2 1
go 10
radio 1 off
ping 2 1
go 10
radio 1 on
go 80
ping 2 1
go 10
exit
"""
PHASES = ("attached", "parent_radio_off", "radio_restored")
PING = re.compile(
    r"(?P<tx>\d+) packets transmitted, (?P<rx>\d+) packets received\. "
    r"Packet loss = (?P<loss>[\d.]+)%\."
    r"(?: Round-trip min/avg/max = [\d.]+/(?P<rtt>[\d.]+)/[\d.]+ ms\.)?"
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run_id = f"bilresa-otns-{uuid4().hex[:12]}"
    command = [
        "docker",
        "run",
        "--rm",
        "-i",
        "--name",
        run_id,
        "--network",
        "none",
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
    ]
    try:
        result = subprocess.run(
            command,
            input=COMMANDS,
            text=True,
            capture_output=True,
            timeout=45,
            check=False,
        )
    except subprocess.TimeoutExpired:
        subprocess.run(
            ["docker", "rm", "-f", run_id], capture_output=True, check=False, timeout=15
        )
        raise
    pings = [match.groupdict() for match in PING.finditer(result.stdout)]
    passed = (
        result.returncode == 0
        and not re.search(r"^Error:", result.stdout, re.M)
        and bool(re.search(r"^partition=\w+\s+nodes=1,2$", result.stdout, re.M))
        and bool(re.search(r"^child$", result.stdout, re.M))
        and bool(re.search(r"^n$", result.stdout, re.M))
        and [int(row["rx"]) for row in pings] == [1, 0, 1]
    )
    report = {
        "schema": "bilresa-thread-probe/1",
        "run_id": run_id,
        "seed": 873,
        "backend": "openthread_otns",
        "status": "passed" if passed else "failed",
        "hardware_claim": "none",
        "matter_application_attached": False,
        "pings": [
            dict(row, phase=phase) for phase, row in zip(PHASES, pings, strict=False)
        ],
        "stdout": result.stdout,
        "stderr": result.stderr,
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
