"""Production layer for a single server (deploy/): consistency with the API and hardening."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy"


class _ComposeLoader(yaml.SafeLoader):
    """Safe loader that accepts Compose's ``!reset`` tag."""


_ComposeLoader.add_constructor("!reset", lambda loader, node: {"__reset__": True})


def _prod() -> dict:
    return yaml.load(  # noqa: S506 - SafeLoader subclass with one extra tag
        (DEPLOY / "docker-compose.prod.yml").read_text(encoding="utf-8"), Loader=_ComposeLoader
    )


def test_only_caddy_is_published_and_the_api_trusts_only_caddy() -> None:
    services = _prod()["services"]
    api, caddy = services["attractor"], services["caddy"]
    assert api["ports"] == {"__reset__": True}
    caddy_ip = caddy["networks"]["edge"]["ipv4_address"]
    assert api["environment"]["FORWARDED_ALLOW_IPS"] == caddy_ip
    assert caddy["ports"] == ["80:80", "443:443", "443:443/udp"]
    assert caddy["depends_on"]["attractor"]["condition"] == "service_healthy"


def test_caddy_is_pinned_by_digest_and_hardened() -> None:
    caddy = _prod()["services"]["caddy"]
    assert re.fullmatch(r"caddy:[0-9.]+-alpine@sha256:[0-9a-f]{64}", caddy["image"])
    assert caddy["read_only"] is True
    assert caddy["cap_drop"] == ["ALL"] and caddy["cap_add"] == ["NET_BIND_SERVICE"]
    assert caddy["security_opt"] == ["no-new-privileges:true"]
    for service in _prod()["services"].values():
        assert service["restart"] == "unless-stopped"
        assert service["logging"]["options"] == {"max-size": "20m", "max-file": "5"}


def test_domain_and_acme_email_are_required() -> None:
    env = _prod()["services"]["caddy"]["environment"]
    assert env["ATTRACTOR_DOMAIN"].startswith("${ATTRACTOR_DOMAIN:?")
    assert env["ATTRACTOR_ACME_EMAIL"].startswith("${ATTRACTOR_ACME_EMAIL:?")


def test_caddyfile_matches_the_api_body_limit_and_logs_no_uris() -> None:
    from ayorai_attractor.api.app import _DEFAULT_MAX_BODY_BYTES

    text = (DEPLOY / "Caddyfile").read_text(encoding="utf-8")
    (size,) = re.findall(r"max_size (\d+)MiB", text)
    assert int(size) * 1024 * 1024 == _DEFAULT_MAX_BODY_BYTES
    assert "reverse_proxy attractor:8000" in text
    assert 'Strict-Transport-Security "max-age=31536000"' in text
    directives = [line.strip() for line in text.splitlines() if not line.strip().startswith("#")]
    assert not any(line.startswith("log") for line in directives)  # no access log


def test_backup_and_restore_scripts_are_strict_and_checked() -> None:
    for name in ("backup.sh", "restore.sh"):
        path = DEPLOY / name
        text = path.read_text(encoding="utf-8")
        assert text.startswith("#!/usr/bin/env bash\n") and "set -euo pipefail" in text
        assert path.stat().st_mode & 0o111, f"{name} must be executable"
        assert "integrity_check" in text
        subprocess.run(["bash", "-n", str(path)], check=True)
    restore = (DEPLOY / "restore.sh").read_text(encoding="utf-8")
    assert "--cap-add CHOWN --cap-add DAC_OVERRIDE --cap-add FOWNER" in restore
    assert "chown attractor:attractor" in restore


def test_env_example_documents_the_production_variables_commented_out() -> None:
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    for name in ("COMPOSE_FILE", "ATTRACTOR_DOMAIN", "ATTRACTOR_ACME_EMAIL"):
        assert any(line.startswith(f"# {name}=") for line in lines)
        assert not any(line.startswith(f"{name}=") for line in lines)


def test_deploy_rehearsal_runs_in_ci_without_secrets() -> None:
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/deploy-rehearsal.yml").read_text(encoding="utf-8")
    )
    assert workflow["permissions"] == {"contents": "read"}
    steps = workflow["jobs"]["deploy-rehearsal"]["steps"]
    assert steps[-1]["run"] == "bash scripts/deploy_rehearsal.sh HEAD"
    assert "secrets." not in (ROOT / ".github/workflows/deploy-rehearsal.yml").read_text()
    # PyYAML reads the "on" key as True.
    for trigger in ("pull_request", "push"):
        paths = workflow[True][trigger]["paths"]
        required = {"deploy/**", "docker/Dockerfile", "src/**", "scripts/deploy_rehearsal.sh"}
        assert required <= set(paths)


def test_deploy_rehearsal_covers_the_documented_checks() -> None:
    script = (ROOT / "scripts/deploy_rehearsal.sh").read_text(encoding="utf-8")
    for needle in (
        "deploy/docker-compose.prod.yml",
        "--cacert",
        "308 https://localhost/health",
        "413",
        "strict-transport-security",
        "bash deploy/backup.sh",
        "bash deploy/restore.sh",
        "verify_all()",
        'docker volume rm "${project}_attractor-audit"',
        "host ports 80/443 are in use",
    ):
        assert needle in script, needle
    # Secrets are generated per run and never echoed.
    assert "secrets.token_hex(32)" in script
    assert not re.search(r"echo[^\n]*api_key", script)
