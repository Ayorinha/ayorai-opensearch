"""Stance backend selection for ``/v1/check`` and ``/v2/audit`` (ADR-015).

``ATTRACTOR_STANCE_BACKEND`` chooses the stance detector:

* ``rules`` (default, also when unset or empty): ``check_documents`` keeps its own
  default detector, so behavior is byte-for-byte unchanged;
* ``factcg``: the optional FactCG detector (``factcg_stance.FactCGStanceDetector``).

Any other value is a configuration error: the API refuses to start, and a request that
reaches the configuration anyway is refused with 503. The FactCG detector is built
once per process and its model is loaded on first use.
"""

from __future__ import annotations

import os
import threading
from typing import Final

from .stance import StanceDetector

STANCE_BACKEND_ENV: Final = "ATTRACTOR_STANCE_BACKEND"
RULES_BACKEND: Final = "rules"
FACTCG_BACKEND: Final = "factcg"
STANCE_BACKENDS: Final = frozenset({RULES_BACKEND, FACTCG_BACKEND})

_lock = threading.Lock()
_factcg_detector: StanceDetector | None = None


class StanceBackendConfigurationError(ValueError):
    """``ATTRACTOR_STANCE_BACKEND`` holds an unknown value."""


def stance_backend_from_env() -> str:
    value = os.getenv(STANCE_BACKEND_ENV, "").strip().casefold() or RULES_BACKEND
    if value not in STANCE_BACKENDS:
        raise StanceBackendConfigurationError(
            f"{STANCE_BACKEND_ENV} must be one of {sorted(STANCE_BACKENDS)}"
        )
    return value


def validate_stance_backend_configuration() -> None:
    """Fail closed at startup on an unknown backend; loads no model."""
    stance_backend_from_env()


def configured_stance_detector() -> StanceDetector | None:
    """``None`` for the default rules path; the shared FactCG detector otherwise."""
    global _factcg_detector
    if stance_backend_from_env() == RULES_BACKEND:
        return None
    with _lock:
        if _factcg_detector is None:
            from .factcg_stance import FactCGStanceDetector

            _factcg_detector = FactCGStanceDetector()
        return _factcg_detector


def reset_stance_detector_cache() -> None:
    """Drop the cached FactCG detector (tests and controlled reconfiguration)."""
    global _factcg_detector
    with _lock:
        _factcg_detector = None
