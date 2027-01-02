"""The machine-readable result of a run."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

from .recording import sha256_of

SCHEMA = "bilresa-lab-report/1"


@dataclass(slots=True)
class Report:
    """A finished run as plain data. ``hardware_claim`` is always ``"none"``."""

    data: dict[str, Any]

    @property
    def verdict(self) -> str:
        return self.data["verdict"]

    @property
    def expectations(self) -> list[dict[str, Any]]:
        return self.data["expectations"]

    @property
    def timeline(self) -> list[dict[str, Any]]:
        return self.data["timeline"]

    @property
    def digest(self) -> str:
        return self.data["digest"]

    def expectation(self, name: str) -> dict[str, Any]:
        return next(e for e in self.expectations if e["name"] == name)

    def layer(self, layer: str) -> list[dict[str, Any]]:
        return [row for row in self.timeline if row["layer"] == layer]

    def to_json(self, indent: int | None = 1) -> str:
        return json.dumps(self.data, indent=indent, default=str, sort_keys=False)


def digest_of(timeline: list[dict], summary: dict, expectations: list[dict]) -> str:
    """A hash of what happened, not of when or with which code it was recorded."""
    return sha256_of(
        {"timeline": timeline, "summary": summary, "expectations": expectations}
    )
