"""Virtual devices: a firmware profile plus the node the integration will see."""

from __future__ import annotations

from typing import Any

from tests.lab.fake_matter import Wire, e2489_node, e2490_node
from tests.lab.firmware.contracts import FirmwareEventIntent, FirmwareInput
from tests.lab.firmware.e2489 import E2489Profile
from tests.lab.firmware.e2490 import E2490Profile, E2490Rules

SNAKE = {
    "InitialPress": "initial_press",
    "LongPress": "long_press",
    "ShortRelease": "short_release",
    "LongRelease": "long_release",
    "MultiPressOngoing": "multi_press_ongoing",
    "MultiPressComplete": "multi_press_complete",
}


class VirtualDevice:
    """One E2489 or E2490: firmware model, Matter node description and a wire."""

    def __init__(
        self,
        name: str,
        model: str,
        node_id: int,
        *,
        tie_order: str,
        active_groups: tuple[bool, bool, bool] = (True, True, True),
    ) -> None:
        self.name, self.model, self.node_id = name, model, node_id
        self.wire = Wire(node_id)
        self.profile: E2489Profile | E2490Profile
        if model == "E2490":
            self.profile = E2490Profile(
                active_groups=active_groups,
                rules=E2490Rules(tie_order=tie_order),  # type: ignore[arg-type]
            )
            self.node = e2490_node(node_id)
        else:
            self.profile = E2489Profile()
            self.node = e2489_node(node_id)

    def apply(self, op: dict[str, Any]) -> None:
        """Hand one recorded operation to the firmware model."""
        if op["op"] == "ab":
            item = FirmwareInput("electrical_ab", op["at"], "ab", op["level"])
        else:
            line = op["line"]
            level = 0 if op["pressed"] else 1  # electrical: pressed is level 0
            item = FirmwareInput("gpio_button", op["at"], line, level)
        self.profile.apply(item)

    def advance_to(self, tick: int) -> list[FirmwareEventIntent]:
        return self.profile.advance_to(tick)

    @property
    def idle(self) -> bool:
        if isinstance(self.profile, E2490Profile):
            return self.profile.is_idle() and self.profile.buttons_idle()
        return all(scan.state == 0 for scan in self.profile._scans.values())

    @property
    def assumptions(self) -> list[str]:
        return list(getattr(self.profile, "assumptions", []))

    def message(self, intent: FirmwareEventIntent) -> dict[str, Any]:
        """The Matter ``node_event`` the integration would receive for a request."""
        return self.wire.event(
            intent.endpoint, SNAKE[intent.event_name], count=intent.count
        )
