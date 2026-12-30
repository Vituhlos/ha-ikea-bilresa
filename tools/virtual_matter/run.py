"""Run the BILRESA virtual device experiment on a disposable Docker network."""

from __future__ import annotations

import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from uuid import uuid4

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MATTER = (
    "ghcr.io/matter-js/matterjs-server@sha256:"
    "5591f9f65926ca4b13b34cfd9c9888cb9d9ee9f147fe0b04c8e025cbeeee0eb7"
)
HA = (
    "ghcr.io/home-assistant/home-assistant@sha256:"
    "c9919da0a62f34530d1c640e15c4ec145e86360e22c30d6c55fb59304824f6b6"
)
DEFAULT_SCENARIO = REPO / "tests/fixtures/virtual_lab/switch_events.json"
RESTARTS = (
    "restart-device",
    "restart-matter",
    "restart-ha",
    "reload",
    "delay",
    "rotation-start",
    "rotation-outage",
    "rotation-recovery",
    "binding-change",
    "cover-start",
    "cover-outage",
)


def docker(*args: str, timeout: int = 45, check: bool = True) -> str:
    result = subprocess.run(
        ["docker", *args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if check and result.returncode:
        raise RuntimeError(
            f"Docker {args[0]} failed: {result.stderr.strip() or result.stdout.strip()}"
        )
    return (
        result.stdout + result.stderr if args[0] == "logs" else result.stdout
    ).strip()


def mount(source: Path, target: str) -> tuple[str, str]:
    return "--mount", f"type=bind,source={source},target={target},readonly"


def experiment(scenario: Path, report: dict, resilience: bool) -> None:
    if scenario.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Scenario exceeds 2 MiB")
    recording = json.loads(scenario.read_text(encoding="utf-8"))
    if not isinstance(recording, dict) or not isinstance(
        recording.get("assumptions", {}), dict
    ):
        raise ValueError("Scenario and its assumptions must be JSON objects")
    assumptions = recording.get("assumptions", {})
    try:
        tick = Fraction(assumptions.get("seconds_per_tick", "1/1000"))
    except (TypeError, ValueError, ZeroDivisionError) as error:
        raise ValueError("Invalid scenario tick") from error
    if tick != Fraction(1, 1000):
        raise ValueError("Matter playback requires a 1/1000-second tick")
    network = f"bilresa-lab-{uuid4().hex[:12]}"
    report["run_id"] = network
    containers: dict[str, str] = {}

    def service(alias: str, *args: str) -> None:
        name = f"{network}-{alias}"
        containers[alias] = name
        docker(
            "run",
            "-d",
            "--pull",
            "never",
            "--name",
            name,
            "--network",
            network,
            "--network-alias",
            alias,
            "--no-healthcheck",
            *args,
        )

    with tempfile.TemporaryDirectory(prefix="bilresa-lab-") as directory:
        path = Path(directory)
        plan = path / "plan.json"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "tests.lab.agentlab",
                "firmware",
                str(scenario),
                "--plan",
                "--out",
                str(plan),
            ],
            cwd=REPO,
            check=True,
            timeout=60,
        )
        config = path / "configuration.yaml"
        config.write_text(
            "homeassistant:\n  name: BILRESA Virtual Lab\nhttp:\napi:\nconfig:\n"
            "frontend:\nwebsocket_api:\ndemo:\n",
            encoding="utf-8",
        )
        if report["synthetic_replay"]:
            with config.open("a", encoding="utf-8") as file:
                file.write("diagnostics:\n")
        for image in (MATTER, HA):
            if not docker(
                "image", "inspect", image, "--format", "{{.Id}}", check=False
            ):
                print(f"Fetching pinned image {image}", file=sys.stderr, flush=True)
                docker("pull", image, timeout=900)
        docker("network", "create", "--internal", "--ipv6", network)
        try:
            if (
                docker(
                    "network",
                    "inspect",
                    network,
                    "--format",
                    "{{.Internal}} {{.EnableIPv6}}",
                )
                != "true true"
            ):
                raise RuntimeError(
                    "Experiment requires an internal IPv6-enabled network"
                )
            service(
                "matter",
                MATTER,
                "--enable-test-net-dcl",
                "--dcl-offline",
                "--disable-ota",
                "--disable-thread-diagnostics",
                "--disable-dashboard",
            )
            for alias in ("pair", "wheel"):
                service(
                    alias,
                    "--env",
                    "MATTER_STORAGE_PATH=/tmp/device",
                    "--env",
                    "MATTER_LOG_LEVEL=error",
                    "--env",
                    f"BILRESA_SYNTHETIC_BATTERY={int(report['synthetic_battery'])}",
                    *mount(HERE, "/app/lab"),
                    *mount(plan, "/app/plan.json"),
                    "--entrypoint",
                    "node",
                    MATTER,
                    "/app/lab/device.mjs",
                    "/app/plan.json",
                    alias,
                )
            service(
                "ha",
                "--env",
                f"BILRESA_EVENT_SOURCE={report['requested_event_source']}",
                "--env",
                f"BILRESA_SYNTHETIC_REPLAY={int(report['synthetic_replay'])}",
                "--env",
                f"BILRESA_WHEEL_CHANNEL={report['wheel_channel']}",
                "--env",
                f"BILRESA_SYNTHETIC_BATTERY={int(report['synthetic_battery'])}",
                *mount(config, "/config/configuration.yaml"),
                *mount(
                    REPO / "custom_components/ikea_bilresa",
                    "/config/custom_components/ikea_bilresa",
                ),
                *mount(HERE, "/lab"),
                *mount(plan, "/tmp/bilresa-plan.json"),
                HA,
            )

            actions = {
                "restart-device": "wheel",
                "restart-matter": "matter",
                "restart-ha": "ha",
            }
            previous_nodes: dict[str, tuple[int, int]] = {}
            for phase in ("initial", *(RESTARTS if resilience else ())):
                report["active_phase"] = phase
                print(f"Virtual Lab phase {phase}", file=sys.stderr, flush=True)
                if phase in actions:
                    docker("restart", "--time", "12", containers[actions[phase]])
                if report["synthetic_replay"] and phase in ("initial", "restart-ha"):
                    docker(
                        "exec", "-d", containers["ha"], "python", "/lab/event_relay.py"
                    )
                if phase in ("cover-outage", "rotation-outage"):
                    docker("stop", "--time", "12", containers["matter"])
                if phase == "rotation-recovery":
                    docker("start", containers["matter"])
                result = docker(
                    "exec",
                    containers["ha"],
                    "python",
                    "/lab/ha_experiment.py",
                    phase,
                    timeout=240,
                )
                run = json.loads(result)
                for alias, device in run.get("devices", {}).items():
                    first_event, *_, last_event = device["matter_events"]
                    node, last_number = previous_nodes.get(
                        alias, (device["node_id"], -1)
                    )
                    if (
                        device["node_id"] != node
                        or int(first_event["event_number"]) <= last_number
                    ):
                        raise RuntimeError(
                            f"{alias} Matter identity or event counter changed"
                        )
                    previous_nodes[alias] = (node, int(last_event["event_number"]))
                report["runs"].append(run)
                report["evidence"] = "protocol_level_tested"
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            for alias, name in containers.items():
                logs = docker("logs", "--tail", "12", name, check=False)
                if logs:
                    print(f"{alias} recent output\n{logs}", file=sys.stderr)
            raise RuntimeError(
                f"Phase {report.get('active_phase', 'startup')} failed: {exc}"
            ) from exc
        finally:
            for name in reversed(tuple(containers.values())):
                if docker(
                    "container", "inspect", name, "--format", "{{.Name}}", check=False
                ):
                    docker("rm", "-f", "-v", name)
            docker("network", "rm", network)
            report["environment_removed"] = True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=DEFAULT_SCENARIO)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--resilience",
        action="store_true",
        help="repeat after service restarts and integration reload",
    )
    parser.add_argument(
        "--event-source",
        choices=("dedicated_websocket", "core_matter_client"),
        default="dedicated_websocket",
    )
    parser.add_argument("--synthetic-battery", action="store_true")
    parser.add_argument("--wheel-channel", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--synthetic-replay", action="store_true")
    args = parser.parse_args()
    report = {
        "schema": "bilresa-virtual-lab-report/1",
        "backend": "matter-over-isolated-ip",
        "hardware_claim": "none",
        "synthetic_replay": args.synthetic_replay,
        "requested_event_source": args.event_source,
        "synthetic_battery": args.synthetic_battery,
        "wheel_channel": args.wheel_channel,
        "runs": [],
        "environment_removed": False,
    }
    try:
        if args.resilience and args.wheel_channel != 1:
            raise ValueError("The fixed resilience suite requires wheel channel 1")
        experiment(args.scenario.resolve(), report, args.resilience)
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        print(exc, file=sys.stderr)
        return 1
    else:
        report["status"] = "passed"
        return 0
    finally:
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
