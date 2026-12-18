"""Static contract of the optional FactCG image (ADR-015). The image itself is built and
exercised by .github/workflows/docker-factcg.yml; these checks need no Docker."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE_DOCKERFILE = ROOT / "docker" / "Dockerfile"
FACTCG_DOCKERFILE = ROOT / "docker" / "Dockerfile.factcg"
BASE_LOCK = ROOT / "docker" / "requirements.lock"
FACTCG_LOCK = ROOT / "docker" / "requirements-factcg.lock"
INFERENCE_LOCK = ROOT / "requirements-phase1b-inference.txt"
COMPOSE_OVERRIDE = ROOT / "docker-compose.factcg.yml"
SMOKE_WORKFLOW = ROOT / ".github" / "workflows" / "docker-factcg.yml"

FACTCG_RUNTIME_PATHS = {
    "src/ayorai_attractor/verification/factcg_stance.py",
    "src/ayorai_attractor/verification/stance_backend.py",
    "src/ayorai_attractor/verification/stance.py",
    "src/ayorai_attractor/verification/document_check.py",
    "src/ayorai_attractor/verification/extraction.py",
    "src/ayorai_attractor/verification/models.py",
    "src/ayorai_attractor/api/**",
}


def _lock_entries(path: Path) -> dict[str, str]:
    """Package name -> its full requirement block (version line plus hash lines)."""
    entries: dict[str, list[str]] = {}
    current: str | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Za-z0-9_.\-]+)==", line)
        if match:
            current = match.group(1).lower().replace("_", "-")
            entries[current] = [line]
        elif current and line.strip().startswith("--hash=sha256:"):
            entries[current].append(line)
        else:
            current = None
    return {name: "\n".join(lines) for name, lines in entries.items()}


def _from_line(path: Path) -> str:
    return next(
        line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("FROM ")
    )


def test_same_pinned_base_image_as_the_default_image() -> None:
    assert _from_line(FACTCG_DOCKERFILE) == _from_line(BASE_DOCKERFILE)
    assert "@sha256:" in _from_line(FACTCG_DOCKERFILE)


def test_factcg_lock_is_hash_pinned_copy_of_the_inference_lock() -> None:
    factcg = _lock_entries(FACTCG_LOCK)
    inference = _lock_entries(INFERENCE_LOCK)
    assert factcg
    for name, block in factcg.items():
        assert "--hash=sha256:" in block, name
        assert block == inference[name], f"{name} differs from the Phase 1b inference lock"


def test_factcg_lock_never_overrides_the_image_lock() -> None:
    assert not set(_lock_entries(FACTCG_LOCK)) & set(_lock_entries(BASE_LOCK))
    assert {"transformers", "tokenizers", "safetensors", "huggingface-hub"} <= set(
        _lock_entries(FACTCG_LOCK)
    )


def test_dependencies_install_only_hash_locked_wheels_and_are_checked() -> None:
    text = FACTCG_DOCKERFILE.read_text(encoding="utf-8")
    installs = re.findall(r"pip install [^&]*", text)
    locked = [item for item in installs if " -r " in item]
    assert len(locked) == 2
    assert all("--require-hashes" in item and "--only-binary=:all:" in item for item in locked)
    assert "--index-url https://download.pytorch.org/whl/cpu" in text
    assert "pip check" in text


def test_model_files_are_pinned_restricted_and_verified() -> None:
    text = FACTCG_DOCKERFILE.read_text(encoding="utf-8")
    assert "revision=FACTCG_REVISION" in text
    assert "allow_patterns=list(FACTCG_ALLOW_PATTERNS)" in text
    assert "verify_factcg_files(" in text
    assert "ATTRACTOR_FACTCG_MODEL_DIR=/opt/models/factcg" in text
    assert "HF_HUB_OFFLINE=1" in text
    assert "TRANSFORMERS_OFFLINE=1" in text


def test_image_does_not_turn_factcg_on_by_itself() -> None:
    text = FACTCG_DOCKERFILE.read_text(encoding="utf-8")
    env_lines = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
    assert not any("ATTRACTOR_STANCE_BACKEND" in line for line in env_lines)


def test_image_runs_as_unprivileged_user_without_pip() -> None:
    text = FACTCG_DOCKERFILE.read_text(encoding="utf-8")
    assert "USER attractor" in text
    assert "pip uninstall --yes pip" in text
    assert "chmod a-s" in text


def test_compose_override_turns_factcg_on_without_weakening_hardening() -> None:
    override = yaml.safe_load(COMPOSE_OVERRIDE.read_text(encoding="utf-8"))
    service = override["services"]["attractor"]
    assert service["build"]["dockerfile"] == "docker/Dockerfile.factcg"
    assert service["environment"]["ATTRACTOR_STANCE_BACKEND"] == "factcg"
    weakening = {"ports", "read_only", "cap_add", "privileged", "security_opt", "user", "tmpfs"}
    assert not weakening & set(service)


def test_smoke_workflow_proves_offline_hardened_and_fail_closed_runs() -> None:
    workflow = yaml.safe_load(SMOKE_WORKFLOW.read_text(encoding="utf-8"))
    triggers = workflow.get("on", workflow.get(True, {}))
    paths = set(triggers["pull_request"]["paths"])
    assert FACTCG_RUNTIME_PATHS <= paths
    script = "\n".join(
        step.get("run", "") for step in workflow["jobs"]["factcg-image-smoke"]["steps"]
    )
    # Offline: a container with no network at all still loads the model and answers
    # exactly like the networked one.
    assert "--network none" in script
    assert "offline == first" in script
    # Fail closed: without the model files the API answers 503, never a rule-only verdict.
    assert "ATTRACTOR_FACTCG_MODEL_DIR=/tmp/no-model" in script
    assert '= "HTTP 503"' in script
    for flag in ("--read-only", "--cap-drop ALL", "no-new-privileges:true", "--memory 4g"):
        assert script.count(flag) >= 2, flag
    assert 'id -u)" != "0"' in script
    assert "not an accuracy measurement" in script
