"""Which code a run was made against."""

from __future__ import annotations

import hashlib
from pathlib import Path

from tests.lab.firmware.e2489 import E2489_PROFILE
from tests.lab.firmware.e2490 import E2490_PROFILE

INTEGRATION = Path(__file__).parents[3] / "custom_components" / "ikea_bilresa"
# Bump when a profile's rules change, so an old recording is not read as a new one.
PROFILE_REVISION = "lab02b"


def code_identity() -> dict[str, str]:
    """A hash of the integration sources the run exercised (line endings ignored)."""
    digest = hashlib.sha256()
    for path in sorted(INTEGRATION.rglob("*.py")):
        digest.update(path.relative_to(INTEGRATION).as_posix().encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return {"integration_sha256": digest.hexdigest(), "profiles": PROFILE_REVISION}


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
