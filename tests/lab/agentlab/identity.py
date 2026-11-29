"""Which code a run was made against."""

from __future__ import annotations

import hashlib
from pathlib import Path

from tests.lab.firmware.e2489 import E2489_PROFILE
from tests.lab.firmware.e2490 import E2490_PROFILE

INTEGRATION = Path(__file__).parents[3] / "custom_components" / "ikea_bilresa"
LAB = Path(__file__).parents[1]


def _hash(paths: list[tuple[str, Path]]) -> str:
    digest = hashlib.sha256()
    for name, path in paths:
        digest.update(name.encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def code_identity() -> dict[str, str]:
    """Hashes of what a run exercised: the integration, and the lab that drives it.

    The lab hash covers the harness, the doubles, the firmware models, their fixtures
    and this package (not the test files), so a change to any of them shows as a
    changed identity. Line endings are ignored.
    """
    integration = [
        (path.relative_to(INTEGRATION).as_posix(), path)
        for path in sorted(INTEGRATION.rglob("*.py"))
    ]
    lab = [
        (path.relative_to(LAB).as_posix(), path)
        for path in sorted(LAB.rglob("*"))
        if path.is_file()
        and path.suffix in {".py", ".json"}
        and "__pycache__" not in path.parts
        and not path.name.startswith("test_")
    ]
    return {"integration_sha256": _hash(integration), "lab_sha256": _hash(lab)}


def device_identities() -> dict[str, dict[str, object]]:
    return {
        profile.model: {
            "vid": profile.vid,
            "pid": profile.pid,
            "firmware_version": profile.firmware_version,
            "sw_version": profile.sw_version,
            "image_sha256": profile.image_sha256,
        }
        for profile in (E2489_PROFILE, E2490_PROFILE)
    }
