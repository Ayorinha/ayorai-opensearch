"""No active lock pins a PyYAML affected by CVE-2026-142207 (6.0.4 and earlier)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]
LOCKS = (
    "docker/requirements.lock",
    "requirements-phase1b-inference.txt",
    "requirements-phase1b-protected.txt",
)
PIN = re.compile(r"^pyyaml==(\S+) \\$", re.MULTILINE | re.IGNORECASE)


@pytest.mark.parametrize("lock", LOCKS)
def test_pyyaml_is_past_the_cve_2026_142207_range(lock: str) -> None:
    pins = PIN.findall((ROOT / lock).read_text(encoding="utf-8"))
    assert len(pins) == 1, f"{lock} must pin pyyaml exactly once"
    assert Version(pins[0]) >= Version("6.0.5"), f"{lock} pins pyyaml {pins[0]}"
