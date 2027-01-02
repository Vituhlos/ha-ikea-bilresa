"""Evidence-labelled firmware observations from the existing ARM bridge."""

from __future__ import annotations

from typing import Any

from tests.lab.fake_matter import Wire, e2489_node, e2490_node

from . import arm_bridge
from .devices import SNAKE
from .recording import InvalidRecording, sha256_of

SCHEMA = "bilresa-firmware-observation/1"


def _compare(prediction: dict[str, Any], raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"status": "invalid_observation"}
    try:
        result = arm_bridge.compare(prediction, raw)
    except (KeyError, TypeError, IndexError, ValueError):
        return {"status": "invalid_observation"}
    row: dict[str, Any] = {"status": result["status"]}
    if result["status"] != "mismatch":
        return row
    # The original harness is external. Never return arbitrary imported fields or
    # strings, even if a harness writes private diagnostics into its output.
    differences = {}
    for key in ("events", "internal", "indicator", "button_packets", "host_selectors"):
        if key not in result["detail"]:
            continue
        expected = result["detail"][key]["model"]
        observed = result["detail"][key]["harness"]
        first = next(
            (
                i
                for i, (a, b) in enumerate(zip(expected, observed, strict=False))
                if a != b
            ),
            min(len(expected), len(observed)),
        )
        differences[key] = {
            "first_index": first,
            "model_count": len(expected),
            "observed_count": len(observed),
        }
    row["differences"] = differences
    return row


def _protocol_template(predicted: dict[str, Any]) -> dict[str, Any]:
    node = e2490_node() if predicted["model"] == "E2490" else e2489_node()
    attrs = node["attributes"]
    wire = Wire(node["node_id"])
    return {
        "layout_evidence": "sanitized_facts_with_synthetic_identity",
        "payload_evidence": "synthetic",
        "switches": [
            {
                "endpoint": ep,
                "feature_map": attrs[f"{ep}/59/65532"],
                "multi_press_max": attrs[f"{ep}/59/2"],
                "tags": attrs[f"{ep}/29/4"],
            }
            for ep in attrs["0/29/3"]
        ],
        "events": [
            {
                "tick": tick,
                "endpoint": ep,
                "event": event,
                "payload": wire.event(ep, SNAKE[event], count=count)["data"],
            }
            for tick, ep, event, count in predicted["events"]
        ],
    }


def observe(
    recording: dict[str, Any],
    *,
    observations: dict[str, Any] | None = None,
    include_plan: bool = False,
) -> dict[str, Any]:
    """Produce model predictions and optionally compare caller-supplied ARM logs.

    This API never starts another process. Scenario inputs and the ARM adapter's
    horizon are shared by both evidence kinds. An imported log's provenance is
    caller-supplied. Keep independent proof of the sandbox execution.
    """
    plans = arm_bridge.to_harness(recording)
    aliases = [arm_bridge.harness_id(name).casefold() for name in plans]
    if len(set(aliases)) != len(aliases):
        raise InvalidRecording("device names collide under the ARM harness alias")
    devices: dict[str, Any] = {}
    for name, plan in plans.items():
        predicted = arm_bridge.model_prediction(recording, name)
        state = predicted["status"]
        row: dict[str, Any] = {
            "model": predicted["model"],
            "status": state,
            "evidence": "simulated",
        }
        if state != "ok":
            row["reason"] = predicted["reason"]
        else:
            row["status"] = "ready"
            row["predicted"] = {
                k: v for k, v in predicted.items() if k not in ("model", "status")
            }
            if include_plan:
                row["plan"] = plan["scenario"]
                row["protocol_template"] = _protocol_template(predicted)
            if observations is not None:
                if name in observations:
                    row.update(_compare(predicted, observations[name]))
                    if row["status"] in ("match", "mismatch"):
                        row["evidence"] = "caller_supplied_original_firmware_log"
                else:
                    row["status"] = "missing_observation"
        devices[name] = row
    return {
        "schema": SCHEMA,
        "recording_sha256": sha256_of(
            {k: v for k, v in recording.items() if k != "code"}
        ),
        "hardware_claim": "none",
        "time_domain": "uncalibrated_firmware_ticks",
        "scope": "electrical_inputs_to_firmware_requests",
        "devices": devices,
    }
