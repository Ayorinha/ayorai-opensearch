"""Served path of /v1/check with FactCG on DEV-A: shard, assembly, decision rule, workflow."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest
import yaml

from scripts.benchmarks.phase1b import served_path_eval as ev
from scripts.benchmarks.phase1b import served_path_shard as sh
from scripts.benchmarks.phase1b.calibration_v2 import split_dev_a_b
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/phase1b-dev-served-path-factcg.yml"
RULES = "stance_detector.conservative/2(min_coverage=0.8;inner=stance_detector.rule/16)"
FACTCG = "stance_detector.factcg/1(rev=x)"


def _ok(verdict, detector):
    return 200, {"results": [{"verdict": verdict}], "engine": {"stance_detector": detector}}


# --- shard ---------------------------------------------------------------------------------


def test_request_body_is_one_claim_and_one_client_document() -> None:
    body = sh.request_body({"claim": "c", "doc": "d", "dataset": "x", "record_id": "r"})
    assert body == {"claims": ["c"], "documents": [{"id": "d", "text": "d"}]}


def test_served_outcome_keeps_refusals_and_fails_on_anything_else() -> None:
    for status in (413, 422):
        assert sh.served_outcome("F", status, {}) == {
            "status_code": status,
            "verdict": None,
            "refused": True,
            "detector": None,
        }
    assert sh.served_outcome("R", *_ok("supported", RULES))["verdict"] == "supported"
    assert sh.served_outcome("F", *_ok(None, FACTCG))["verdict"] is None
    for status in (429, 500, 503):
        with pytest.raises(sh.TechnicalFailure):
            sh.served_outcome("F", status, {})
    with pytest.raises(sh.TechnicalFailure, match="exactly one"):
        sh.served_outcome("R", 200, {"results": [], "engine": {"stance_detector": RULES}})
    with pytest.raises(sh.TechnicalFailure, match="stance detector"):
        sh.served_outcome("F", *_ok("supported", RULES))  # arm F served by the rules
    with pytest.raises(sh.TechnicalFailure, match="stance detector"):
        sh.served_outcome("R", *_ok("supported", FACTCG))


def test_score_records_sends_both_arms_with_their_backend() -> None:
    state = {"backend": None}
    calls = []

    def set_backend(name):
        state["backend"] = name

    def post(path, body):
        calls.append((path, state["backend"], body["claims"][0]))
        if body["claims"][0] == "refused":
            return 422, {}
        return _ok(
            "supported" if state["backend"] == "factcg" else None,
            FACTCG if state["backend"] == "factcg" else RULES,
        )

    rows = [
        ("a-1", {"claim": "x", "doc": "d", "dataset": "A"}),
        ("a-2", {"claim": "refused", "doc": "d", "dataset": "A"}),
    ]
    out, costs = sh.score_records(rows, post, set_backend)
    assert [c[1] for c in calls] == ["rules", "factcg", "rules", "factcg"]
    assert all(c[0] == "/v1/check" for c in calls)
    assert out[0] == {
        "record_id": "a-1",
        "cohort": "A",
        "R": {"status_code": 200, "verdict": None, "refused": False},
        "F": {"status_code": 200, "verdict": "supported", "refused": False},
    }
    assert out[1]["R"]["refused"] and out[1]["F"]["refused"]
    assert costs["R"]["requests"] == costs["F"]["requests"] == 2
    assert costs["R"]["stance_detector"] == RULES and costs["F"]["stance_detector"] == FACTCG
    assert set(costs["F"]["latency_seconds"]) == {"mean", "p50", "p95", "p99"}


def test_score_records_refuses_a_detector_change_within_a_shard() -> None:
    versions = iter([FACTCG, "stance_detector.factcg/2(rev=y)"])
    state = {"backend": None}

    def post(path, body):
        if state["backend"] == "factcg":
            return _ok("supported", next(versions))
        return _ok(None, RULES)

    rows = [(f"a-{k}", {"claim": "x", "doc": "d", "dataset": "A"}) for k in range(2)]
    with pytest.raises(sh.TechnicalFailure, match="changed during the shard"):
        sh.score_records(rows, post, lambda name: state.update(backend=name))


def test_shard_environment_keeps_the_public_log_silent() -> None:
    assert sh.APP_ENVIRONMENT["ATTRACTOR_LOG_LEVEL"] == "CRITICAL"
    assert sh.APP_ENVIRONMENT["ATTRACTOR_AUTH_MODE"] == "off"
    assert sh.APP_ENVIRONMENT["ATTRACTOR_AUDIT_DB"].startswith("/tmp/")


def test_served_outcome_matches_the_real_application_rules_arm(monkeypatch, tmp_path) -> None:
    """The response shape the shard relies on, from the real app (arm R needs no model)."""
    from fastapi.testclient import TestClient

    from ayorai_attractor.api.app import app

    monkeypatch.setenv("ATTRACTOR_AUTH_MODE", "off")
    monkeypatch.setenv("ATTRACTOR_STANCE_BACKEND", "rules")
    monkeypatch.setenv("ATTRACTOR_AUDIT_DB", str(tmp_path / "audit.sqlite3"))
    with TestClient(app, raise_server_exceptions=False) as client:
        body = sh.request_body(
            {"claim": "Atlas has 120 employees.", "doc": "Atlas has 120 employees in Lisbon."}
        )
        response = client.post("/v1/check", json=body)
        outcome = sh.served_outcome("R", response.status_code, response.json())
        assert outcome["detector"].startswith(sh.EXPECTED_DETECTORS["R"])
        blank = client.post("/v1/check", json=sh.request_body({"claim": " ", "doc": "x"}))
        assert sh.served_outcome("R", blank.status_code, blank.json())["refused"] is True


# --- assembly ------------------------------------------------------------------------------


def _rows(per_cohort):
    return [
        {"record_id": f"{c}-{k:04d}", "doc": f"doc {c} {k}", "claim": "c", "dataset": c}
        for c in COHORTS
        for k in range(per_cohort)
    ]


def _outcome(rng, label, signal):
    if rng.random() < 0.02:
        return {"status_code": 422, "verdict": None, "refused": True}
    positive = rng.random() < (signal if label else 1 - signal)
    verdict = (
        rng.choice(["supported", "partially_supported"])
        if positive
        else rng.choice([None, None, "refuted"])
    )
    return {"status_code": 200, "verdict": verdict, "refused": False}


def _assembly_inputs(per_cohort=40, r_signal=0.6, f_signal=0.8, seed=1):
    rows = _rows(per_cohort)
    ids = [r["record_id"] for r in rows]
    split, digest = split_dev_a_b(ids, [r["dataset"] for r in rows])
    gold = {rid: int(int(rid.rsplit("-", 1)[1]) % 3 != 0) for rid in ids}
    manifest = {"shards": [{"shard_id": f"dev-{n:04d}", "record_ids": ids[n::2]} for n in range(2)]}
    rng = random.Random(seed)
    official = {
        "models": {
            "factcg": {
                "records": [
                    {
                        "record_id": r["record_id"],
                        "cohort": r["dataset"],
                        "score": min(max(0.3 * gold[r["record_id"]] + 0.7 * rng.random(), 0), 1),
                    }
                    for r in rows
                ]
            }
        }
    }
    cost = {"requests": 0, "latency_seconds": {"mean": 1.0, "p50": 1.0, "p95": 2.0, "p99": 3.0}}
    packages = []
    for item in manifest["shards"]:
        dev_a = [rid for rid in item["record_ids"] if split[rid] == "DEV-A"]
        costs = {
            "R": dict(cost, requests=len(dev_a), stance_detector=RULES),
            "F": dict(cost, requests=len(dev_a), stance_detector=FACTCG, model_load_seconds=9.0),
            "peak_rss_mb": 2048.0,
        }
        packages.append(
            {
                "schema_version": "phase1b-served-path-private-v1",
                "partition": "DEV-A only",
                "shard_id": item["shard_id"],
                "split_mapping_sha256": digest,
                "dev_b_skipped_unsent": len(item["record_ids"]) - len(dev_a),
                "costs": costs,
                "records": [
                    {
                        "record_id": rid,
                        "cohort": rid.rsplit("-", 1)[0],
                        "R": _outcome(rng, gold[rid], r_signal),
                        "F": _outcome(rng, gold[rid], f_signal),
                    }
                    for rid in dev_a
                ],
            }
        )
    return packages, official, manifest, split, gold


def test_assembly_joins_c0_and_checks_coverage() -> None:
    packages, official, manifest, split, _ = _assembly_inputs()
    records, provenance = ev.assemble(packages, official, manifest)
    assert set(records) == {i for i, p in split.items() if p == "DEV-A"}
    assert provenance["dev_b_skipped_unsent"] == sum(p == "DEV-B" for p in split.values())
    first = next(iter(records.values()))
    assert set(first) == {"cohort", "R", "F", "c0_score"}
    costs = provenance["costs"]
    assert costs["stance_detector"] == {"R": RULES, "F": FACTCG}
    assert costs["F"]["max_model_load_seconds"] == 9.0 and costs["max_peak_rss_mb"] == 2048.0


def test_assembly_refuses_leaks_gaps_duplicates_splits_and_mixed_detectors() -> None:
    packages, official, manifest, split, _ = _assembly_inputs()
    copy = lambda: json.loads(json.dumps(packages))  # noqa: E731
    dev_b = next(i for i, p in split.items() if p == "DEV-B")
    leak = copy()
    leak[0]["records"].append(
        dict(leak[0]["records"][0], record_id=dev_b, cohort=dev_b.rsplit("-", 1)[0])
    )
    with pytest.raises(SystemExit, match="leakage guard"):
        ev.assemble(leak, official, manifest)
    gap = copy()
    gap[0]["records"].pop()
    with pytest.raises(ValueError, match="exactly once"):
        ev.assemble(gap, official, manifest)
    dup = copy()
    dup[1]["records"].append(dup[0]["records"][0])
    with pytest.raises(ValueError, match="served twice"):
        ev.assemble(dup, official, manifest)
    other = copy()
    other[0]["split_mapping_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="different DEV-A/DEV-B split"):
        ev.assemble(other, official, manifest)
    with pytest.raises(ValueError, match="one package per manifest shard"):
        ev.assemble(copy()[:1], official, manifest)
    mixed = copy()
    mixed[1]["costs"]["F"]["stance_detector"] = "stance_detector.factcg/2(rev=y)"
    with pytest.raises(ValueError, match="one stance detector"):
        ev.assemble(mixed, official, manifest)
    schema = copy()
    schema[0]["schema_version"] = "phase1b-factcg-next-private-v1"
    with pytest.raises(ValueError, match="schema"):
        ev.assemble(schema, official, manifest)
    with pytest.raises(ValueError, match="factcg"):
        ev.assemble(packages, {"models": {}}, manifest)
    skipped = copy()
    skipped[0]["dev_b_skipped_unsent"] += 1
    with pytest.raises(ValueError, match="skip count"):
        ev.assemble(skipped, official, manifest)


# --- decision rule -------------------------------------------------------------------------


def test_served_class_follows_the_preregistered_mapping() -> None:
    for verdict in ("verified", "supported", "partially_supported"):
        assert ev.served_class({"verdict": verdict, "refused": False}) == 1
    for verdict in ("refuted", "conflicting", None, "unverified"):
        assert ev.served_class({"verdict": verdict, "refused": False}) == 0
    assert ev.served_class({"verdict": "supported", "refused": True}) == 0


@pytest.fixture(scope="module")
def evaluated():
    packages, official, manifest, _, gold = _assembly_inputs(per_cohort=150)
    records, _ = ev.assemble(packages, official, manifest)
    return (
        records,
        {i: gold[i] for i in records},
        ev.evaluate(records, {i: gold[i] for i in records}, replicates=300),
    )


def test_report_applies_the_single_comparison_rule(evaluated) -> None:
    _, _, report = evaluated
    primary = report["primary_comparison"]
    delta = report["arms"]["F"]["macro_ba"] - report["arms"]["R"]["macro_ba"]
    assert primary["delta_macro_ba_F_minus_R"] == pytest.approx(delta)
    assert primary["F_superior_to_R"] == (primary["interval"]["lower_one_sided_95"] > 0)
    assert primary["F_superior_to_R"] is True  # the synthetic F is genuinely better
    interval = primary["interval"]
    assert interval["lower_2_5"] <= interval["lower_one_sided_95"] <= interval["upper_97_5"]
    safeguard = report["lexical_waiver_safeguard"]
    assert safeguard["alert_threshold"] == 0.10
    assert safeguard["false_support_alert"] == (safeguard["interval"]["lower_one_sided_95"] > 0.10)
    assert report["rule"]["bootstrap"]["seed"] == 20261218
    assert report["rule"]["c0_threshold"] == 0.5


def test_report_metrics_are_consistent_and_aggregate_only(evaluated) -> None:
    records, gold, report = evaluated
    for arm in ("R", "F", "C0"):
        row = report["arms"][arm]
        assert len(row["by_cohort"]) == 11
        assert row["false_support_rate_macro"] == pytest.approx(1 - row["macro_specificity"])
        assert row["macro_ba"] == pytest.approx(
            (row["macro_sensitivity"] + row["macro_specificity"]) / 2
        )
    for arm in ("R", "F"):
        row = report["arms"][arm]
        refused = sum(1 for r in records.values() if r[arm]["refused"])
        assert row["refused_requests"] == refused == sum(row["refused_by_cohort"].values())
        assert sum(row["verdicts"].values()) + refused == len(records)
    assert report["dev_a_count"] == len(records)
    assert report["class_1_count"] == sum(gold.values())
    serialized = json.dumps(report)
    assert "record_id" not in serialized and "-0001" not in serialized
    assert report["instance_level_output_published"] is False


def test_evaluation_is_deterministic_and_needs_exact_gold(evaluated) -> None:
    records, gold, report = evaluated
    again = ev.evaluate(records, gold, replicates=300)
    assert again["report_sha256"] == report["report_sha256"]
    partial = dict(gold)
    partial.pop(next(iter(partial)))
    with pytest.raises(ValueError, match="exactly the DEV-A records"):
        ev.evaluate(records, partial, replicates=10)


def test_refusals_count_as_not_supported() -> None:
    packages, official, manifest, _, gold = _assembly_inputs(per_cohort=150, seed=4)
    records, _ = ev.assemble(packages, official, manifest)
    labels = {i: gold[i] for i in records}
    base = ev.evaluate(records, labels, replicates=50)
    refused = json.loads(json.dumps(records))
    for row in refused.values():
        row["F"] = {"status_code": 422, "verdict": None, "refused": True}
    worse = ev.evaluate(refused, labels, replicates=50)
    assert worse["arms"]["F"]["macro_sensitivity"] == 0
    assert worse["arms"]["F"]["macro_specificity"] == 1
    assert worse["arms"]["F"]["macro_ba"] == pytest.approx(0.5)
    assert base["arms"]["R"] == worse["arms"]["R"]


# --- gates ---------------------------------------------------------------------------------


def test_approval_gate_follows_the_status_line(tmp_path) -> None:
    text = (ev.ROOT / ev.PREREGISTRATION).read_text(encoding="utf-8")
    assert text.splitlines()[2].startswith("**Estado:** APROVADO pelo mantenedor em 2026-12-18")
    ev.require_approved_preregistration()
    proposed = tmp_path / ev.PREREGISTRATION
    proposed.parent.mkdir(parents=True)
    proposed.write_text("**Estado:** PROPOSTA\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="not approved"):
        ev.require_approved_preregistration(tmp_path)


def test_frozen_served_code_gate() -> None:
    tree = ev.FROZEN_SERVED_TREE["src/ayorai_attractor"]
    assert len(tree) == 40
    ev.require_frozen_served_code({"src/ayorai_attractor": tree})
    with pytest.raises(SystemExit, match="served code changed"):
        ev.require_frozen_served_code({"src/ayorai_attractor": "0" * 40})
    with pytest.raises(SystemExit, match="served code changed"):
        ev.require_frozen_served_code({})


# --- workflow ------------------------------------------------------------------------------


def test_served_path_workflow_contract() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    workflow = yaml.load(text, Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_dispatch"}
    assert set(workflow["jobs"]) == {"plan", "shard", "evaluate"}
    for job in workflow["jobs"].values():
        assert job["environment"] == "international-benchmark-maintainer-approval"
        assert "refs/heads/main" in job["if"]
    plan = json.dumps(workflow["jobs"]["plan"])
    assert "require_frozen_served_code" in plan and "status=success" in plan
    shard_job = json.dumps(workflow["jobs"]["shard"])
    assert "PHASE1B_GOLD_LABEL_ENCRYPTION_KEY" not in shard_job  # shards never see gold
    assert "served_path_shard.py" in shard_job
    assert "docker/requirements.lock -r docker/requirements-factcg.lock" in shard_job
    assert "requirements-phase1b-torch-cpu.txt" in shard_job
    assert "--require-hashes" in shard_job and "verify_factcg_files" in shard_job
    # The served code is the checkout itself (no unhashed build of the package).
    assert workflow["jobs"]["shard"]["env"]["PYTHONPATH"] == "${{ github.workspace }}/src"
    assert "install --no-deps --no-build-isolation ." not in shard_job
    serve = next(
        s for s in workflow["jobs"]["shard"]["steps"] if "served_path_shard.py" in s.get("run", "")
    )
    assert serve["env"]["HF_HUB_OFFLINE"] == serve["env"]["TRANSFORMERS_OFFLINE"] == "1"
    assert text.count("require_approved_preregistration") == 2  # plan and evaluate
    evaluate = text.split("  evaluate:")[1]
    assert "actions/download-artifact" not in evaluate  # sequential downloads only
    assert "--served-tree" in evaluate and "phase1b-dev-score-cache" in evaluate
    assert "retention-days: 90" in evaluate and "name: served-path-factcg-deva" in evaluate
    assert "split: test" not in text.lower() and "--split test" not in text.lower()
    assert "phase1b-factcg-next-" not in text


def test_served_path_scripts_run_as_scripts(tmp_path) -> None:
    import subprocess
    import sys

    for name in ("served_path_shard", "served_path_eval"):
        script = ROOT / f"scripts/benchmarks/phase1b/{name}.py"
        code = (
            "import runpy, sys; sys.argv=[sys.argv[0]]; "
            f"g = runpy.run_path({str(script)!r}, run_name='not_main'); "
            "assert 'main' in g"
        )
        result = subprocess.run(
            [sys.executable, "-I", "-c", code],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr[-1500:]


def test_evaluation_cli_end_to_end_on_encrypted_synthetic_inputs(tmp_path) -> None:
    """Runs served_path_eval.py as the workflow does (as a script, other cwd, real
    encryption), so import, decryption and assembly errors surface before a protected run."""
    import base64
    import os
    import subprocess
    import sys

    from scripts.benchmarks.phase1b.common import canonical_json, sha256_bytes
    from scripts.benchmarks.phase1b.encrypt_artifact import encrypt_bytes
    from scripts.benchmarks.phase1b.score_cache import (
        build_gold_label_cache,
        build_score_cache,
        encrypt_gold_label_cache,
        encrypt_score_cache,
    )

    score_key, gold_key = os.urandom(32), os.urandom(32)
    packages, official, manifest, _, gold = _assembly_inputs(per_cohort=150)
    enc_dir = tmp_path / "enc"
    enc_dir.mkdir()
    for package in packages:
        meta = {
            "run_id": "1",
            "split": "dev",
            "model_revision": "r",
            "shard_id": package["shard_id"],
            "dataset_revision": "d",
            "code_sha": "c",
        }
        envelope = encrypt_bytes(json.dumps(package).encode(), key=score_key, metadata=meta)
        (enc_dir / f"served-path-{package['shard_id']}.json").write_text(json.dumps(envelope))
    cache = build_score_cache(
        {"factcg": official["models"]["factcg"]["records"]},
        protocols={},
        manifest_sha256="m",
        source_run_id="9",
        source_code_sha="c",
        calibration_v2=None,
    )
    (tmp_path / "cache.json").write_text(
        json.dumps(encrypt_score_cache(cache, key=score_key, dataset_revision="d", code_sha="c"))
    )
    gold_rows = [
        {
            "record_id": rid,
            "cohort": rid.rsplit("-", 1)[0],
            "gold": "SUPPORTED" if label else "NOT_SUPPORTED",
        }
        for rid, label in gold.items()
    ]
    labels = build_gold_label_cache(gold_rows, manifest_sha256="m", source_run_id="1")
    (tmp_path / "gold.json").write_text(
        json.dumps(
            encrypt_gold_label_cache(labels, key=gold_key, dataset_revision="d", code_sha="c")
        )
    )
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    env = os.environ | {
        "PHASE1B_ARTIFACT_ENCRYPTION_KEY": base64.b64encode(score_key).decode(),
        "PHASE1B_GOLD_LABEL_ENCRYPTION_KEY": base64.b64encode(gold_key).decode(),
    }
    tree = ev.FROZEN_SERVED_TREE["src/ayorai_attractor"]

    def run(served_tree):
        return subprocess.run(
            [
                sys.executable,
                "-I",
                str(ROOT / "scripts/benchmarks/phase1b/served_path_eval.py"),
                "--encrypted-dir",
                str(enc_dir),
                "--gold-labels",
                str(tmp_path / "gold.json"),
                "--official-score-cache",
                str(tmp_path / "cache.json"),
                "--manifest",
                str(tmp_path / "manifest.json"),
                "--served-tree",
                served_tree,
                "--output",
                str(tmp_path / "out" / "report.json"),
            ],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    refused = run("0" * 40)
    assert refused.returncode != 0 and "served code changed" in refused.stderr
    result = run(tree)
    assert result.returncode == 0, result.stderr[-2000:]
    # Public logs: completion only, no number from the report.
    assert json.loads(result.stdout) == {"status": "served_path_evaluation_complete"}
    report = json.loads((tmp_path / "out" / "report.json").read_text())
    assert report["provenance"]["packages"] == 2
    assert report["provenance"]["served_tree"] == tree
    body = {k: v for k, v in report.items() if k != "report_sha256"}
    assert report["report_sha256"] == sha256_bytes(canonical_json(body))
    serialized = json.dumps(report)
    assert "record_id" not in serialized and "records" not in serialized
