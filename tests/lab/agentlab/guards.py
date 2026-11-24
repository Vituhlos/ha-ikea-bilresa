"""Guards for a run outside pytest.

The lab's ``conftest.py`` installs a network guard and checks that no production
module stays patched around every test, but only for tests. Outside pytest nothing
does, and ``pytest.MonkeyPatch.context()`` is only a patcher, not a guard. This
context manager switches the same checks on itself, whatever the environment says.
"""

from __future__ import annotations

from types import TracebackType

from tests.lab.conftest import _drift
from tests.lab.net_guard import NetworkGuard
from tests.lab.service_spy import LabSafetyViolation


class ProcessGuards:
    """Network guard and patch-drift check, active for one session."""

    def __init__(self) -> None:
        self.attempts: list[str] = []
        self._guard: NetworkGuard | None = None
        self.installed = False

    def __enter__(self) -> ProcessGuards:
        drift = _drift()
        if drift:
            raise LabSafetyViolation(f"a production module is already patched: {drift}")
        # Always installed: under the lab's conftest it nests, and the report must
        # not rely on a guard that this process cannot vouch for.
        self._guard = NetworkGuard(self.attempts)
        self._guard.install()
        self.installed = True
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        not_restored = self._guard.uninstall() if self._guard else []
        if exc is None:
            if not_restored:
                raise LabSafetyViolation(
                    f"the network guard was not removed: {not_restored}"
                )
            if self.attempts:
                raise LabSafetyViolation(f"the lab tried to reach {self.attempts}")
            drift = _drift()
            if drift:
                raise LabSafetyViolation(f"the run left a patch behind: {drift}")

    def describe(self) -> dict[str, object]:
        return {
            "network_guard": "installed" if self.installed else "not installed",
            "drift_check": True,
            "attempts": list(self.attempts),
        }
