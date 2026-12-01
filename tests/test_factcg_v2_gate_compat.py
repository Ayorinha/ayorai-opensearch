from __future__ import annotations

import pytest

from scripts.benchmarks.phase1b.factcg_v2_gate_compat import verify_gate_only_change

SOURCE = '''\
APPROVAL_LINE = "**Estado:** APROVADO pelo mantenedor"

def _require_approved_preregistration() -> None:
    text = (ROOT / PREREGISTRATION).read_text(encoding="utf-8")
    if APPROVAL_LINE not in text:
        raise SystemExit("preregistration is not approved by the maintainer; refusing to run")

def evaluate(value):
    return value + 1
"""

HARDENED = '''\
APPROVAL_LINE = "**Estado:** APROVADO pelo mantenedor"

def preregistration_approved(text):
    """Accept one dated status line outside quotes and fences."""
    from datetime import date
    status_lines = []
    in_fence = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith(\x60\x60\x60) or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence or stripped.startswith(">"):
            continue
        if stripped.startswith("**Estado:**"):
            status_lines.append(stripped)
    if len(status_lines) != 1:
        return False
    prefix = f"{APPROVAL_LINE} em "
    line = status_lines[0]
    if not line.startswith(prefix) or not line.endswith("."):
        return False
    try:
        date.fromisoformat(line[len(prefix) : -1])
    except ValueError:
        return False
    return True

def _require_approved_preregistration() -> None:
    text = (ROOT / PREREGISTRATION).read_text(encoding="utf-8")
    if not preregistration_approved(text):
        raise SystemExit("preregistration is not approved by the maintainer; refusing to run")

def evaluate(value):
    return value + 1
"""


def test_allows_only_the_hardened_maintainer_gate_change() -> None:
    verify_gate_only_change(SOURCE, HARDENED)


def test_refuses_any_change_to_v2_evaluation_logic() -> None:
    changed = HARDENED.replace("return value + 1", "return value + 2")
    with pytest.raises(ValueError, match="outside the maintainer-approval gate"):
        verify_gate_only_change(SOURCE, changed)


def test_refuses_a_weakened_or_removed_approval_gate() -> None:
    weakened = HARDENED.replace(
        "date.fromisoformat(line[len(prefix) : -1])",
        "line",
    )
    with pytest.raises(ValueError, match="not the tested explicit-status gate"):
        verify_gate_only_change(SOURCE, weakened)
    removed = HARDENED.replace(
        "def preregistration_approved(text):",
        "def approval_check(text):",
    )
    with pytest.raises(ValueError, match="outside the maintainer-approval gate"):
        verify_gate_only_change(SOURCE, removed)


def test_rejects_a_gate_helper_that_calls_the_checker_but_bypasses_it() -> None:
    bypassed = HARDENED.replace(
        "if not preregistration_approved(text):",
        "if False and not preregistration_approved(text):",
    )
    with pytest.raises(ValueError, match="exact hardened implementation"):
        verify_gate_only_change(SOURCE, bypassed)


def test_allows_the_original_v2_file_when_it_is_unchanged() -> None:
    verify_gate_only_change(SOURCE, SOURCE)
