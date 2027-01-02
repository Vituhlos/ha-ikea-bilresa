"""Compose Virtual Lab backends around one recording and a local result catalog."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter, process_time
from uuid import uuid4

from tests.lab.agentlab import arm_bridge, firmware_observations
from tests.lab.agentlab.recording import sha256_of, validate

from . import compare, thread_native
from . import run as ha_runner

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCHEMA = "bilresa-experiment/1"
REQUEST_SCHEMA = "bilresa-experiment-request/1"
EVENT_SOURCES = ("dedicated_websocket", "core_matter_client")
EVENTS = {identifier: name for name, identifier in compare.SWITCH_IDS.items()}
CAPABILITIES = {
    "fast": {
        "input": "lab_recording",
        "evidence": "simulated",
        "clock": "firmware_tick",
        "observes": ["switch_sequence", "integration_actions", "virtual_targets"],
    },
    "arm": {
        "input": "lab_recording",
        "evidence": "original_firmware_emulated",
        "clock": "firmware_tick",
        "observes": ["switch_sequence", "arm_comparison_verdict"],
    },
    "matter": {
        "input": "device_electrical_recording",
        "evidence": "protocol_level_tested",
        "clock": "matter_event_number",
        "observes": ["switch_sequence"],
    },
    "ha": {
        "input": "two_actor_playback_recording",
        "evidence": "protocol_level_tested",
        "clock": "per_phase_host_elapsed_ms",
        "observes": ["switch_sequence", "ha_targets"],
    },
    "thread_matter": {
        "input": "fixed_bilresa_matter_over_thread",
        "evidence": "protocol_level_tested",
        "clock": "packet_capture_and_ha_wall_clock",
        "observes": ["switch_sequence", "ha_targets", "cross_interface_matter_flow"],
    },
    "thread_native": {
        "input": "fixed_native_otbr_topology",
        "evidence": "open_thread_simulation",
        "clock": "simulator_host_monotonic",
        "observes": ["ipv6_udp", "srp", "mdns", "forwarding_outage", "pcap"],
    },
    "thread": {
        "input": "fixed_otns_udp_topology",
        "evidence": "open_thread_simulation",
        "clock": "otns_simulator_time",
        "observes": ["mesh_reachability", "ipv6_udp_echo", "host_push"],
    },
}


class Unsupported(ValueError):
    """The selected backend cannot represent the requested input."""


def dump(path: Path, result: object) -> None:
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


def document(path: Path, *, limit: int = 16 * 1024 * 1024) -> dict:
    if path.stat().st_size > limit:
        raise ValueError(f"{path.name} exceeds the document size limit")
    result = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return result


def launch(*args: str, timeout: int = 120, env: dict | None = None) -> str:
    result = subprocess.run(
        args,
        cwd=REPO,
        env=env,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        # Adapter logs can contain local paths or details from private tooling.
        raise RuntimeError(f"Adapter exited with code {result.returncode}")
    return result.stdout


def python(*args: str, timeout: int = 120) -> str:
    return launch(sys.executable, *args, timeout=timeout)


def projection_status(recording: dict) -> Unsupported | None:
    assumptions = recording["assumptions"]
    if (
        recording.get("targets")
        or recording.get("bindings")
        or any(row["op"] not in {"ab", "button"} for row in recording["ops"])
        or assumptions.get("faults")
        or assumptions.get("latency_ticks")
        or assumptions.get("tie_order", "input-first") != "input-first"
    ):
        return Unsupported("Wire playback accepts electrical inputs only")
    return None


def normalize(rows) -> list[list]:
    """The lowest-common projection intentionally excludes timing and payloads."""
    result = []
    for endpoint, event in rows:
        if type(endpoint) is not int or event not in compare.SWITCH_IDS:
            raise ValueError("Invalid Switch observation")
        result.append([endpoint, event])
    return result


@dataclass
class Session:
    storage: Path
    run_id: str
    recording: dict | None
    recording_path: Path | None
    wheel_channel: int
    event_source: str
    arm_lab: Path | None

    def wire_plan(self) -> Path:
        assert self.recording is not None
        problem = projection_status(self.recording)
        if problem:
            raise problem
        path = self.storage / "firmware-plan.json"
        if not path.exists():
            plan = firmware_observations.observe(self.recording, include_plan=True)
            if not all(
                row.get("protocol_template", {}).get("events")
                for row in plan["devices"].values()
            ):
                raise Unsupported(
                    "Wire actors need a supported, nonempty firmware event plan"
                )
            dump(path, plan)
        return path

    def fast(self) -> tuple[str, dict]:
        assert self.recording_path is not None
        filename = "fast.json"
        python(
            "-m",
            "tests.lab.agentlab",
            "run",
            str(self.recording_path),
            "--out",
            str(self.storage / filename),
        )
        report = document(self.storage / filename)
        actors: dict[str, list] = {}
        for step in report["timeline"]:
            if step["layer"] == "firmware_request":
                data = step["data"]
                actors.setdefault(step["device"], []).extend(
                    normalize([(data["endpoint"], data["event"])])
                )
        return filename, actors

    def arm(self, *, timeout: float = 180) -> tuple[str, dict]:
        assert self.recording_path is not None and self.recording is not None
        if not self.arm_lab:
            raise Unsupported("Set BILRESA_ARM_LAB or supply --arm-lab")
        name = f"engine-{self.run_id}"
        output = launch(
            sys.executable,
            str(self.arm_lab / "arm_compare.py"),
            str(self.recording_path),
            "--name",
            name,
            timeout=timeout,
            env={**os.environ, "BILRESA_REPO": str(REPO)},
        )
        observed = {}
        verdicts = {}
        refusals = {}
        for line in output.splitlines():
            raw = json.loads(line)
            actor = raw["device"]
            verdicts[actor] = raw["status"]
            if raw["status"] == "harness_refused" and isinstance(
                raw.get("detail"), dict
            ):
                reason = raw["detail"].get("reason")
                if reason in ("missing-return", "timeout"):
                    refusals[actor] = reason
            if raw["status"] in {"match", "mismatch"}:
                model = raw["model"]
                alias = arm_bridge.harness_id(actor)
                log = (
                    self.arm_lab
                    / "out"
                    / f"arm_{name}-{model.lower()}"
                    / f"{alias}.json"
                )
                observed[actor] = normalize(
                    (row[1], row[2]) for row in document(log)["events"]
                )
        filename = "arm.json"
        dump(
            self.storage / filename,
            {
                "schema": "bilresa-arm-adapter/1",
                "verdicts": verdicts,
                "refusal_reasons": refusals,
                "observed_switch_sequences": observed,
            },
        )
        return filename, observed

    def matter(self) -> tuple[str, dict]:
        plan = self.wire_plan()
        observed = {}
        for actor in document(plan)["devices"]:
            # Node's pinned executable, arguments and bind targets are fixed.
            output = launch(
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                *ha_runner.mount(HERE, "/app/lab"),
                *ha_runner.mount(plan, "/app/plan.json"),
                "--env",
                "MATTER_STORAGE_PATH=/tmp/virtual-lab",
                "--env",
                "MATTER_LOG_LEVEL=error",
                "--entrypoint",
                "timeout",
                ha_runner.MATTER,
                "50",
                "node",
                "/app/lab/probe.mjs",
                "/app/plan.json",
                actor,
                timeout=65,
            )
            observed[actor] = json.loads(output)
        filename = "matter.json"
        dump(
            self.storage / filename,
            {"schema": "bilresa-matter-adapter/1", "actors": observed},
        )
        return filename, {
            actor: normalize(
                (row["endpoint"], row["event"]) for row in result["events"]
            )
            for actor, result in observed.items()
        }

    def ha(self) -> tuple[str, dict]:
        assert self.recording_path is not None
        assert self.recording is not None
        if Fraction(
            self.recording["assumptions"].get("seconds_per_tick", "1/1000")
        ) != Fraction(1, 1000):
            raise Unsupported("HA playback requires a 1/1000-second tick")
        plan = document(self.wire_plan())
        models = {actor: row["model"] for actor, row in plan["devices"].items()}
        if models != {"pair": "E2489", "wheel": "E2490"}:
            raise Unsupported("The HA scenario requires pair (E2489) and wheel (E2490)")
        wheel_events = plan["devices"]["wheel"]["protocol_template"]["events"]
        if wheel_events[0]["endpoint"] != 3 * (self.wheel_channel - 1) + 1:
            raise Unsupported(
                "Select the HA binding channel to match the first rotary input"
            )
        filename = "ha.json"
        python(
            str(HERE / "run.py"),
            "--scenario",
            str(self.recording_path),
            "--out",
            str(self.storage / filename),
            "--event-source",
            self.event_source,
            "--wheel-channel",
            str(self.wheel_channel),
            timeout=1200,
        )
        phase = document(self.storage / filename)["runs"][0]
        return filename, {
            name: normalize(
                (row["endpoint_id"], EVENTS[row["event_id"]])
                for row in device["matter_events"]
            )
            for name, device in phase["devices"].items()
        }

    def thread(self) -> tuple[str, dict]:
        if self.recording is not None:
            raise Unsupported("The OTNS radio control has no Matter recording adapter")
        filename = "thread.json"
        python(
            "-m",
            "tools.virtual_matter.thread_bridge",
            "--out",
            str(self.storage / filename),
            timeout=65,
        )
        return filename, {}

    def thread_native(self) -> tuple[str, dict]:
        if self.recording is not None:
            raise Unsupported("Native OTBR accepts only its fixed topology")
        path, status = thread_native.run(self.storage)
        artifact = path.relative_to(self.storage).as_posix()
        if status:
            raise RuntimeError(f"Native Thread evidence gate did not pass: {artifact}")
        return artifact, {}

    def thread_matter(self) -> tuple[str, dict]:
        from . import thread_matter

        if self.recording is not None:
            raise Unsupported(
                "Thread Matter currently accepts only the stock two-device scenario"
            )
        folder = self.storage / "thread-matter"
        code = thread_matter.run(folder, sleepy=False)
        if code:
            raise RuntimeError(
                "Thread Matter did not pass; see thread-matter/report.json"
            )
        report = document(folder / "report.json")
        return "thread-matter/report.json", {
            name: normalize(
                (row["endpoint_id"], EVENTS[row["event_id"]])
                for row in device["matter_events"]
            )
            for name, device in report["ha"]["devices"].items()
        }


def compare_sequences(results: dict) -> list[dict]:
    rows = []
    for (a, left), (b, right) in combinations(results.items(), 2):
        before, after = (
            left.get("switch_sequences", {}),
            right.get("switch_sequences", {}),
        )
        common = sorted(before.keys() & after.keys())
        if not common:
            rows.append(
                {
                    "left": a,
                    "right": b,
                    "status": "unsupported",
                    "reason": "no shared Switch observation",
                }
            )
        for actor in common:
            seq_a, seq_b = before[actor], after[actor]
            rows.append(
                {
                    "left": a,
                    "right": b,
                    "actor": actor,
                    "status": "match" if seq_a == seq_b else "mismatch",
                    "counts": [len(seq_a), len(seq_b)],
                    "first_difference": next(
                        (
                            i
                            for i, (x, y) in enumerate(zip(seq_a, seq_b, strict=False))
                            if x != y
                        ),
                        None
                        if len(seq_a) == len(seq_b)
                        else min(len(seq_a), len(seq_b)),
                    ),
                }
            )
    return rows


def bounded_recording(recording: dict) -> None:
    if not isinstance(recording.get("ops"), list) or len(recording["ops"]) > 4096:
        raise ValueError("Recording exceeds the local engine operation budget")
    validate(recording)
    if (
        max([recording.get("end_tick", 0), *(row["at"] for row in recording["ops"])])
        > 60_000
    ):
        raise ValueError("Recording exceeds the local engine tick budget")


@dataclass(frozen=True)
class ExperimentRequest:
    backends: tuple[str, ...]
    recording: dict | None
    wheel_channel: int = 1
    event_source: str = "dedicated_websocket"

    @classmethod
    def from_document(cls, data: dict) -> ExperimentRequest:
        if data.get("schema") != REQUEST_SCHEMA or set(data) - {
            "schema",
            "backends",
            "recording",
            "wheel_channel",
            "event_source",
        }:
            raise ValueError("Unsupported experiment request schema or fields")
        backends = data.get("backends")
        if not isinstance(backends, list):
            raise ValueError("Backends must be a list")
        return cls(
            tuple(backends),
            data.get("recording"),
            data.get("wheel_channel", 1),
            data.get("event_source", "dedicated_websocket"),
        )


def validate_request(request: ExperimentRequest) -> None:
    if not 1 <= len(request.backends) <= len(CAPABILITIES) or any(
        type(item) is not str or item not in CAPABILITIES for item in request.backends
    ):
        raise ValueError("Invalid backend selection")
    if type(request.wheel_channel) is not int or request.wheel_channel not in (1, 2, 3):
        raise ValueError("Invalid wheel channel")
    if request.event_source not in EVENT_SOURCES:
        raise ValueError("Invalid Matter event source")
    recording = request.recording
    if recording is not None:
        if not isinstance(recording, dict):
            raise ValueError("Recording must be an object")
        bounded_recording(recording)


def execute(
    request: ExperimentRequest, catalog: Path, *, arm_lab: Path | None = None
) -> tuple[Path, int]:
    validate_request(request)
    recording = request.recording
    started = perf_counter()
    run_id = uuid4().hex[:16]
    storage = catalog.resolve() / run_id
    storage.mkdir(parents=True, exist_ok=False)
    recording_path = storage / "recording.json" if recording is not None else None
    if recording_path:
        dump(recording_path, recording)
    session = Session(
        storage,
        run_id,
        recording,
        recording_path,
        request.wheel_channel,
        request.event_source,
        arm_lab,
    )
    initialized = perf_counter()
    results = {}
    report = {
        "schema": SCHEMA,
        "run_id": run_id,
        "hardware_claim": "none",
        "scenario": {
            "kind": "lab_recording"
            if recording is not None
            else (
                "fixed_otns_udp_topology"
                if set(request.backends) == {"thread"}
                else "fixed_backend_topology"
            ),
            "recording_sha256": sha256_of(
                {k: v for k, v in recording.items() if k != "code"}
            )
            if recording is not None
            else None,
            "path": recording_path.name if recording_path else None,
        },
        "backends": results,
    }
    try:
        for backend in dict.fromkeys(request.backends):
            result = {"scope": CAPABILITIES[backend]}
            results[backend] = result
            start = perf_counter()
            cpu_start = process_time()
            try:
                if session.recording is None and backend not in (
                    "thread",
                    "thread_native",
                    "thread_matter",
                ):
                    raise Unsupported("This adapter requires an electrical recording")
                artifact, observations = getattr(session, backend)()
                result.update(
                    status="observed", artifact=artifact, switch_sequences=observations
                )
                if backend == "arm":
                    verdicts = document(storage / artifact)["verdicts"]
                    result["actor_verdicts"] = verdicts
                    if not observations:
                        result["status"] = (
                            "unsupported"
                            if set(verdicts.values()) == {"unsupported"}
                            else "failed"
                        )
                    elif set(verdicts) != set(observations):
                        result["status"] = "partial"
            except (Unsupported, arm_bridge.Unsupported) as error:
                result.update(status="unsupported", reason=str(error))
            except (
                ValueError,
                KeyError,
                OSError,
                RuntimeError,
                subprocess.SubprocessError,
            ) as error:
                result.update(status="failed", reason=str(error))
            finally:
                result["host_elapsed_s"] = round(perf_counter() - start, 4)
                result["orchestrator_cpu_s"] = round(process_time() - cpu_start, 4)
    finally:
        report_start = perf_counter()
        report["comparison"] = compare_sequences(results)
        report["metrics"] = {
            "initialization_s": round(initialized - started, 6),
            "report_preparation_s": round(perf_counter() - report_start, 6),
        }
        dump(storage / "report.json", report)
    return storage / "report.json", int(
        any(row["status"] != "observed" for row in results.values())
        or any(row["status"] == "mismatch" for row in report["comparison"])
    )


def read_result(catalog: Path, run_id: str) -> dict:
    if len(run_id) != 16 or any(c not in "0123456789abcdef" for c in run_id):
        raise ValueError("Invalid run ID")
    root = catalog.resolve()
    result = (root / run_id / "report.json").resolve()
    if (
        result.parent.parent != root
        or result.parent.name != run_id
        or result.name != "report.json"
    ):
        raise ValueError("Result must stay inside its catalog entry")
    report = document(result)
    if report.get("schema") != SCHEMA or report.get("run_id") != run_id:
        raise ValueError("Invalid experiment result")
    return report


def inspect_report(path: Path) -> dict:
    report = document(path)
    schema = report.get("schema")
    if schema == "bilresa-thread-matter/1":
        ha = report.get("recovery_ha") or report.get("ha", {})
        devices = ha.get("devices", {})
        state = {
            "phase": report.get("phase"),
            "status": report.get("status"),
            "endpoint_network": report.get("endpoint_network", {}),
            "subscriptions": report.get("stock_subscription", {}),
            "route_fault": report.get("route_fault", {}),
            "subscription_timeline": report.get("stock_subscription", {}).get(
                "timeline", []
            ),
            "lifecycle": report.get("lifecycle", {}),
            "ha_event_source": ha.get("event_source"),
            "targets": {alias: row.get("target", {}) for alias, row in devices.items()},
        }
    elif schema in ("bilresa-app-reset-checkpoint/2", "bilresa-reset-debug-session/1"):
        state = {
            "peripherals": report.get("peripherals", {}),
            "fault": report.get("first_invalid_access"),
            "debug_results": report.get("results", []),
            "scope": "recorded_arm_state",
            "registers": report.get("registers"),
        }
    else:
        raise ValueError("Unsupported inspection report schema")
    return {
        "schema": "bilresa-inspection/1",
        "hardware_claim": "none",
        "source": schema,
        "mode": "saved_report",
        "state": state,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("discover", help="describe the fixed backend capabilities")
    run_parser = sub.add_parser(
        "run", help="execute a bounded run and write its immutable catalog entry"
    )
    run_parser.add_argument(
        "--backend", choices=CAPABILITIES, action="append", required=True
    )
    run_parser.add_argument("--recording", type=Path)
    run_parser.add_argument("--catalog", type=Path, required=True)
    run_parser.add_argument(
        "--arm-lab",
        type=Path,
        default=Path(os.environ["BILRESA_ARM_LAB"])
        if os.getenv("BILRESA_ARM_LAB")
        else None,
    )
    run_parser.add_argument(
        "--event-source",
        choices=EVENT_SOURCES,
        default="dedicated_websocket",
    )
    run_parser.add_argument("--wheel-channel", choices=(1, 2, 3), type=int, default=1)
    inspection = sub.add_parser("inspect", help="inspect a supported diagnostic report")
    inspection.add_argument("--report", type=Path, required=True)
    validation = sub.add_parser("validate", help="check a request without running it")
    validation.add_argument("--request", type=Path, required=True)
    request_parser = sub.add_parser("submit", help="run a versioned JSON request")
    request_parser.add_argument("--request", type=Path, required=True)
    request_parser.add_argument("--catalog", type=Path, required=True)
    request_parser.add_argument("--arm-lab", type=Path)
    result_parser = sub.add_parser("result", help="read a result by run ID")
    result_parser.add_argument("--catalog", type=Path, required=True)
    result_parser.add_argument("run_id")
    args = parser.parse_args()
    if args.command == "discover":
        print(
            json.dumps(
                {
                    "schema": "bilresa-experiment-capabilities/1",
                    "backends": CAPABILITIES,
                },
                indent=2,
            )
        )
        return 0
    try:
        if args.command == "inspect":
            print(json.dumps(inspect_report(args.report), indent=2))
            return 0
        if args.command == "result":
            print(json.dumps(read_result(args.catalog, args.run_id), indent=2))
            return 0
        if args.command in ("submit", "validate"):
            request = ExperimentRequest.from_document(
                document(args.request, limit=2 * 1024 * 1024)
            )
        else:
            request = ExperimentRequest(
                tuple(args.backend),
                document(args.recording, limit=2 * 1024 * 1024)
                if args.recording
                else None,
                args.wheel_channel,
                args.event_source,
            )
        if args.command == "validate":
            validate_request(request)
            print(json.dumps({"schema": REQUEST_SCHEMA, "valid": True}))
            return 0
        path, status = execute(request, args.catalog, arm_lab=args.arm_lab)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(path)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
