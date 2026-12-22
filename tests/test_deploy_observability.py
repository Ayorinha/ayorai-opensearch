"""Observability layer for a single server (deploy/observability/): consistency and hygiene."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from ayorai_attractor.api.http_metrics import HttpMetrics

ROOT = Path(__file__).resolve().parents[1]
OBS = ROOT / "deploy" / "observability"
APP_RULES = ROOT / "docker" / "observability" / "prometheus-alerts.yml"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _rules(path: Path) -> list[dict]:
    return [rule for group in _load(path)["groups"] for rule in group["rules"]]


def _compose() -> dict:
    return _load(OBS / "docker-compose.observability.yml")


def test_infra_rules_are_well_formed_unique_and_use_exposed_api_metrics() -> None:
    metrics = HttpMetrics()
    metrics.observe("/v1/check", "POST", 200, 0.1)
    exposed = {
        re.split(r"[{ ]", line, maxsplit=1)[0]
        for line in metrics.render().splitlines()
        if line and not line.startswith("#")
    }
    infra = _rules(OBS / "alerts-infra.yml")
    names = [rule["alert"] for rule in infra + _rules(APP_RULES)]
    assert len(names) == len(set(names)), "alert names must be unique across both files"
    for rule in infra:
        assert set(rule) <= {"alert", "expr", "for", "labels", "annotations"}
        assert rule["labels"]["severity"] in {"page", "ticket"}
        assert rule["annotations"]["summary"]
        for metric in re.findall(r"\b(attractor_[a-z_]+)", rule["expr"]):
            assert metric in exposed, f"{rule['alert']} uses unknown metric {metric}"


def test_every_alert_with_a_unit_test_exists() -> None:
    names = {rule["alert"] for rule in _rules(OBS / "alerts-infra.yml") + _rules(APP_RULES)}
    tests = _load(OBS / "tests" / "alerts.test.yml")
    tested = {case["alertname"] for test in tests["tests"] for case in test["alert_rule_test"]}
    assert tested and tested <= names


def test_prometheus_reads_the_mounted_rules_and_key_from_files() -> None:
    config = _load(OBS / "prometheus.yml")
    compose = _compose()["services"]["prometheus"]
    mounted = {volume.split(":")[1] for volume in compose["volumes"]}
    assert set(config["rule_files"]) <= mounted
    api_job = next(job for job in config["scrape_configs"] if job["job_name"] == "ayorai-attractor")
    assert api_job["authorization"] == {
        "type": "Bearer",
        "credentials_file": "/etc/prometheus/secrets/metrics_api_key",
    }
    assert "/etc/prometheus/secrets/metrics_api_key" in mounted
    jobs = {job["job_name"] for job in config["scrape_configs"]}
    assert "ayorai-attractor" in jobs  # the job name the application alerts use


def test_no_inline_credentials_anywhere() -> None:
    forbidden = re.compile(r"^\s*(credentials|password|auth_password|bearer_token|url):\s*\S", re.M)
    for path in OBS.rglob("*.yml"):
        text = "\n".join(
            line
            for line in path.read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith("#")
        )
        assert not forbidden.search(text), f"inline credential in {path.name}"
    for directory in (OBS / "secrets", ROOT / "deploy" / "secrets"):
        tracked = subprocess.run(
            ["git", "ls-files", str(directory.relative_to(ROOT))],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
        assert [Path(name).name for name in tracked] == [".gitignore"]
        assert (directory / ".gitignore").read_text(encoding="utf-8").splitlines()[1:] == [
            "*",
            "!.gitignore",
        ]


def test_uis_are_loopback_only_and_services_are_hardened() -> None:
    for name, service in _compose()["services"].items():
        for port in service.get("ports", []):
            assert port.startswith("127.0.0.1:"), f"{name} publishes {port} beyond loopback"
        assert service["read_only"] is True, name
        assert service["cap_drop"] == ["ALL"], name
        assert re.fullmatch(r"[a-z0-9./-]+:v[0-9.]+@sha256:[0-9a-f]{64}", service["image"]), name
    for name in ("prometheus", "alertmanager", "blackbox", "node-exporter"):
        assert _compose()["services"][name]["user"] == "65534:65534", name
    assert _compose()["services"]["cadvisor"]["profiles"] == ["containers"]


def test_monitoring_addresses_do_not_collide_with_the_production_stack() -> None:
    from tests.test_deploy_production import _prod

    prod = _prod()
    used = [s["networks"]["edge"]["ipv4_address"] for s in prod["services"].values()]
    used += [s["networks"]["edge"]["ipv4_address"] for s in _compose()["services"].values()]
    assert len(used) == len(set(used))
    assert all(ip.startswith("172.30.0.") for ip in used)


def test_synthetic_check_body_is_a_valid_request(monkeypatch: pytest.MonkeyPatch) -> None:
    from ayorai_attractor.api import app as app_module

    monkeypatch.setenv("ATTRACTOR_AUTH_MODE", "off")
    module = _load(OBS / "blackbox.yml")["modules"]["v1_check"]["http"]
    response = TestClient(app_module.app).post(
        "/v1/check",
        content=module["body"],
        headers={"content-type": module["headers"]["Content-Type"]},
    )
    assert response.status_code in module["valid_status_codes"]
    assert re.search(module["fail_if_body_not_matches_regexp"][0], response.text)
    assert json.loads(module["body"])["documents"][0]["id"] == "probe"


def test_keyfile_overlay_replaces_the_hmac_list_with_a_read_only_file() -> None:
    overlay = _load(ROOT / "deploy" / "docker-compose.keyfile.yml")["services"]["attractor"]
    assert overlay["environment"] == {"ATTRACTOR_API_KEYS_FILE": "/run/attractor/api-keys.json"}
    assert overlay["volumes"] == ["./deploy/secrets/api-keys.json:/run/attractor/api-keys.json:ro"]
