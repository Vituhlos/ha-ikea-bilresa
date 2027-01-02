"""Run native simulated Thread and capture packets in an internal Docker network."""

from __future__ import annotations

import argparse
import ipaddress
import json
from pathlib import Path
import subprocess
from uuid import uuid4

from .run import docker, mount

HERE = Path(__file__).resolve().parent
IMAGE = "bilresa-stage5-otbr:21e93b2"
PIN = "21e93b2dbce817655e0659313278f4a50030c897"


def run(catalog):
    identifier = uuid4().hex[:12]
    name = f"bilresa-native-{identifier}"
    subnet = ipaddress.IPv6Network(
        f"fd57:{identifier[:4]}:{identifier[4:8]}:{identifier[8:]}::/64"
    )
    client, router = f"{name}-client", f"{name}-router"
    client_ip, router_ip = str(subnet[10]), str(subnet[11])
    output = catalog.resolve() / name
    output.mkdir(parents=True, exist_ok=False)
    report = {
        "schema": "bilresa-native-thread-run/1",
        "hardware_claim": "none",
        "otbr_commit": PIN,
        "status": "failed",
    }
    try:
        report["image_id"] = docker("image", "inspect", "--format", "{{.Id}}", IMAGE)
        docker(
            "network", "create", "--internal", "--ipv6", "--subnet", str(subnet), name
        )
        common = ("--pull", "never", "--network", name, "--cap-add", "NET_ADMIN")
        docker(
            "run",
            "-d",
            "--name",
            client,
            *common,
            "--ip6",
            client_ip,
            *mount(HERE / "native_thread/probe.py", "/probe.py"),
            IMAGE,
            "sh",
            "-ec",
            'ip -6 route replace default via "$1" dev eth0; '
            "exec python -u /probe.py client",
            "client",
            router_ip,
        )
        docker(
            "run",
            "-d",
            "--name",
            router,
            *common,
            "--ip6",
            router_ip,
            "--device",
            "/dev/net/tun",
            "--sysctl",
            "net.ipv6.conf.all.forwarding=1",
            *mount(HERE / "native_thread/probe.py", "/probe.py"),
            IMAGE,
            "python",
            "-u",
            "/probe.py",
            client_ip,
        )
        code = docker("wait", router, timeout=160)
        log = docker("logs", router)
        (output / "router.log").write_text(log, encoding="utf-8")
        docker("cp", f"{router}:/tmp/evidence/.", str(output), check=False)
        report["probe"] = next(
            (
                json.loads(line)
                for line in log.splitlines()
                if line.startswith('{"schema":')
            ),
            {},
        )
        if code == "0":
            docker("wait", client, timeout=30)
        client_log = docker("logs", client)
        if client_log.startswith("{"):
            report["client"] = json.loads(client_log)
        captures = {}
        for interface in ("wpan0", "eth0", "lo"):
            capture = output / f"{interface}.pcap"
            if capture.is_file():
                data = capture.read_bytes()
                captures[interface] = {
                    "bytes": len(data),
                    "mesh_to_host": b"from-thread" in data,
                    "host_to_mesh": b"from-infra" in data,
                    "outage_packet": b"during-outage" in data,
                    "recovery_packet": b"after-recovery" in data,
                }
        report["captures"] = captures
        if (
            code == "0"
            and report["probe"].get("phase") == "finished"
            and report.get("client", {}).get("thread_source")
            == report["probe"].get("omr")
            and all(
                captures.get(interface, {}).get(direction)
                for interface in ("wpan0", "eth0")
                for direction in ("mesh_to_host", "host_to_mesh")
            )
            and captures.get("lo", {}).get("bytes", 0) > 24
        ):
            report["status"] = (
                "passed"
                if report["client"].get("mdns")
                == {"service": True, "omr_address": True}
                and report["client"].get("after_discovery") == ["after-recovery"]
                and report["probe"].get("sleepy_child_during_outage") is True
                and captures["wpan0"]["outage_packet"]
                and not captures["eth0"]["outage_packet"]
                and captures["eth0"]["recovery_packet"]
                else "partial"
            )
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as error:
        report["failure"] = str(error)
    finally:
        docker("rm", "-f", router, client, check=False)
        docker("network", "rm", name, check=False)
        try:
            report["environment_removed"] = not docker(
                "network", "ls", "--filter", f"name=^{name}$", "--format", "{{.Name}}"
            )
        except (RuntimeError, subprocess.SubprocessError, OSError):
            report["environment_removed"] = False
        (output / "report.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
    return output / "report.json", int(
        report["status"] != "passed" or not report["environment_removed"]
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    args = parser.parse_args()
    path, code = run(args.catalog)
    print(path)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
