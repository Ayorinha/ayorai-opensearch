"""C10 frozen evaluation on the official TEST split: plan, scoring, evaluation and gates.

Everything here runs on synthetic text; no TEST row is read.
"""

from __future__ import annotations

import base64
import json
import random
from pathlib import Path

import pytest
import yaml

from scripts.benchmarks.phase1b import factcg_c10_test as t
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS
from scripts.benchmarks.phase1b.common import canonical_json, sha256_bytes, stable_record_id

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/phase1b-test-factcg-c10.yml"
PREREG = ROOT / "docs/benchmarks/PREREG-FACTCG-C10-TEST.md"


def _rows(per_cohort: int = 40, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for cohort in COHORTS:
        for k in range(per_cohort):
            label = k % 2
            rows.append(
                {
                    "doc": f"Document {cohort} {k}. " + " ".join(["word"] * rng.randint(5, 40)),
                    "claim": f"claim {cohort} {k} {'yes' if label else 'no'}",
                    "label": label,
                    "dataset": cohort,
                }
            )
    return rows


def _plan(rows: list[dict], **kwargs):
    defaults = {
        "dataset_sha256": "a" * 64,
        "dataset_revision": "b" * 40,
        "code_sha": "c" * 40,
        "expected_rows": len(rows),
        "expected_ragtruth": sum(r["dataset"] == "RAGTruth" for r in rows),
        "shard_size": 100,
    }
    return t.plan(rows, **(defaults | kwargs))


class FakeScorer:
    """Score depends only on the claim's last word, so both readings agree on order."""

    def __init__(self, c0_noise: float = 0.0) -> None:
        self.last_trace = None
        self.noise = c0_noise

    def score(self, pairs):
        out = []
        for _window, claim in pairs:
            base = 0.9 if claim.endswith("yes") else 0.1
            out.append(base)
        return out


def _sent(text: str) -> list[str]:
    return [s.strip() + "." for s in text.split(".") if s.strip()]


def _count(sentence: str) -> int:
    return len(sentence.split())


# --- plan ---------------------------------------------------------------------------


def test_plan_scores_each_input_once_and_keeps_every_row_label() -> None:
    rows = _rows()
    rows.append(dict(rows[0]))  # exact copy, same label
    conflict = dict(rows[1])
    conflict["label"] = 1 - rows[1]["label"]
    rows.append(conflict)  # copy with the other label
    manifest, inference, labels = _plan(rows)
    assert manifest["row_count"] == len(rows) == len(labels)
    assert manifest["unique_inputs"] == len(rows) - 2 == len(inference)
    assert manifest["identity_stats"] == {
        "repeated_identities": 2,
        "extra_rows": 2,
        "conflicting_identities": 1,
    }
    assert all(set(row) == {"record_id", "doc", "claim", "dataset"} for row in inference)
    assert all(stable_record_id(row) == row["record_id"] for row in inference)
    assert all("label" not in row for row in inference)
    t.verify_manifest(manifest)
    ids = [rid for shard in manifest["shards"] for rid in shard["record_ids"]]
    assert ids == sorted(ids) and len(ids) == len(set(ids)) == manifest["unique_inputs"]


@pytest.mark.parametrize(
    ("change", "kwargs"),
    [
        (lambda rows: rows.pop(), {}),
        (lambda rows: rows[0].update(label=2), {}),
        (lambda rows: rows[0].update(dataset="Other"), {}),
        (lambda rows: rows[0].update(claim="  "), {}),
    ],
)
def test_plan_fails_closed_on_unexpected_rows(change, kwargs) -> None:
    rows = _rows()
    expected = len(rows)
    ragtruth = sum(r["dataset"] == "RAGTruth" for r in rows)
    change(rows)
    with pytest.raises(SystemExit):
        t.plan(
            rows,
            dataset_sha256="a" * 64,
            dataset_revision="b" * 40,
            code_sha="c" * 40,
            expected_rows=expected,
            expected_ragtruth=ragtruth,
        )


def test_manifest_tampering_is_detected() -> None:
    manifest, _, _ = _plan(_rows())
    manifest["row_count"] += 1
    with pytest.raises(SystemExit):
        t.verify_manifest(manifest)


# --- encryption ---------------------------------------------------------------------


def test_envelopes_are_bound_to_run_kind_and_split() -> None:
    key = bytes(range(32))
    meta = {
        "run_id": "1",
        "split": "test",
        "kind": "labels",
        "shard_id": "all",
        "dataset_revision": "r",
        "code_sha": "c",
    }
    envelope = t.encrypt(b"secret", key, meta)
    assert t.decrypt(envelope, key, {"run_id": "1", "kind": "labels"}) == b"secret"
    with pytest.raises(ValueError):
        t.decrypt(envelope, key, {"run_id": "2"})
    forged = json.loads(json.dumps(envelope))
    forged["metadata"]["kind"] = "manifest"
    with pytest.raises(Exception):  # noqa: B017 - AES-GCM authentication failure
        t.decrypt(forged, key, {"kind": "manifest"})
    with pytest.raises(ValueError):
        t.encrypt(b"x", key, meta | {"split": "dev"})


# --- frozen parameters --------------------------------------------------------------


def test_committed_frozen_configuration_names_the_h1_report() -> None:
    config = t.load_frozen(ROOT)
    for name in ("C0", "C10"):
        assert set(config["candidates"][name]["thresholds"]) == set(COHORTS)
    assert config["candidates"]["C10"]["rule"] == "1,000-word windows, max"
    assert config["fixed_threshold_condition"] == 0.5


def _h1_report(config: dict) -> dict:
    frozen = {
        name: {
            "rule": config["candidates"][name]["rule"],
            "thresholds": dict(config["candidates"][name]["thresholds"]),
        }
        for name in ("C0", "C10")
    }
    report = {"candidate": "C10", "confirmed": True, "frozen_parameters": frozen}
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    return report


def test_thresholds_must_equal_the_h1_report(monkeypatch) -> None:
    config = t.load_frozen(ROOT)
    report = _h1_report(config)
    monkeypatch.setattr(t, "H1_REPORT_SHA256", report["report_sha256"])
    monkeypatch.setattr(
        t, "H1_FROZEN_SHA256", sha256_bytes(canonical_json(report["frozen_parameters"]))
    )
    t.verify_against_h1_report(config, report)

    changed = json.loads(json.dumps(config))
    changed["candidates"]["C10"]["thresholds"]["Wice"] = 0.5
    with pytest.raises(SystemExit):
        t.verify_against_h1_report(changed, report)

    unconfirmed = dict(report, confirmed=False)
    unconfirmed.pop("report_sha256")
    unconfirmed["report_sha256"] = sha256_bytes(canonical_json(unconfirmed))
    monkeypatch.setattr(t, "H1_REPORT_SHA256", unconfirmed["report_sha256"])
    with pytest.raises(SystemExit):
        t.verify_against_h1_report(config, unconfirmed)


def test_real_h1_digests_are_pinned() -> None:
    assert t.H1_REPORT_SHA256 == "a3d4ebea7e6bb7830b952bc4fb67f2f84b2cd44e134d77eaf4f8c2ba33585834"
    assert t.H1_FROZEN_SHA256 == "53009195d29dc36c456ece6dc397021b8596306d0f6a17c87c14a759b2388df6"


# --- scoring ------------------------------------------------------------------------


def test_scoring_reads_only_the_c0_and_c10_windowings() -> None:
    _, inference, _ = _plan(_rows(per_cohort=4))
    long_doc = dict(inference[0], doc=". ".join(["alpha beta gamma delta"] * 300))
    records, costs = t.score_records(
        [long_doc, *inference[1:5]], FakeScorer(), sent_tokenize=_sent, count_words=_count
    )
    assert set(records[0]) == {"record_id", "cohort", "w550-o0", "w1000-o0"}
    # 300 sentences of 4 words: 1,200 words -> 3 official windows, 2 C10 windows.
    assert len(records[0]["w550-o0"]) == 3
    assert len(records[0]["w1000-o0"]) == 2
    assert set(costs) == {"w550-o0", "w1000-o0"}


# --- evaluation ---------------------------------------------------------------------


def _scored(manifest, inference, c10_good=True):
    records = []
    for row in inference:
        yes = row["claim"].endswith("yes")
        c10 = 0.95 if yes else 0.05
        # C0 errs on a third of the cases.
        wrong = int(row["record_id"][:2], 16) % 3 == 0
        c0 = (0.05 if yes else 0.95) if wrong else c10
        if not c10_good:
            c10, c0 = c0, c10
        records.append(
            {
                "record_id": row["record_id"],
                "cohort": row["dataset"],
                "w550-o0": [c0],
                "w1000-o0": [0.01, c10],
            }
        )
    return records


def test_evaluation_confirms_a_clearly_better_c10(monkeypatch) -> None:
    monkeypatch.setattr(t, "REPLICATES", 300)
    manifest, inference, labels = _plan(_rows())
    config = t.load_frozen(ROOT)
    report = t.evaluate(_scored(manifest, inference), labels, manifest, config)
    entry = report["all_rows"]["per_dataset_dev_a_thresholds"]
    assert report["c10_better_than_c0_confirmed"] is True
    assert entry["results"]["C10"]["macro_ba"] == pytest.approx(1.0)
    assert entry["delta_one_sided_lower_95"] > 0
    assert report["primary"]["macro_ba"] == entry["results"]["C10"]["macro_ba"]
    assert "fixed_threshold_0_5" in report["all_rows"]
    assert report["sensitivity_dec034_dedup"]["rows"] == len(labels)
    text = json.dumps(report)
    assert "record_id" not in text and "claim" not in text
    body = {k: v for k, v in report.items() if k != "report_sha256"}
    assert report["report_sha256"] == sha256_bytes(canonical_json(body))


def test_evaluation_does_not_confirm_a_worse_c10(monkeypatch) -> None:
    monkeypatch.setattr(t, "REPLICATES", 300)
    manifest, inference, labels = _plan(_rows())
    report = t.evaluate(
        _scored(manifest, inference, c10_good=False), labels, manifest, t.load_frozen(ROOT)
    )
    assert report["c10_better_than_c0_confirmed"] is False


def test_evaluation_refuses_missing_or_extra_scores(monkeypatch) -> None:
    monkeypatch.setattr(t, "REPLICATES", 50)
    manifest, inference, labels = _plan(_rows())
    records = _scored(manifest, inference)
    config = t.load_frozen(ROOT)
    with pytest.raises(SystemExit):
        t.evaluate(records[:-1], labels, manifest, config)
    with pytest.raises(SystemExit):
        t.evaluate(records + records[:1], labels, manifest, config)
    bad = json.loads(json.dumps(records))
    bad[0]["w1000-o0"] = [1.5]
    with pytest.raises(SystemExit):
        t.evaluate(bad, labels, manifest, config)
    with pytest.raises(SystemExit):
        t.evaluate(records, labels[:-1], manifest, config)


def test_duplicate_rows_are_counted_as_published(monkeypatch) -> None:
    monkeypatch.setattr(t, "REPLICATES", 50)
    rows = _rows()
    rows += [dict(rows[2]) for _ in range(5)]
    manifest, inference, labels = _plan(rows)
    report = t.evaluate(_scored(manifest, inference), labels, manifest, t.load_frozen(ROOT))
    assert report["all_rows"]["rows"] == len(rows)
    assert report["sensitivity_dec034_dedup"]["rows"] == len(rows) - 5


# --- command line, end to end -------------------------------------------------------


def test_command_line_plan_score_evaluate(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(t, "REPLICATES", 100)
    rows = _rows(per_cohort=20)
    data = tmp_path / "test.jsonl"
    data.write_text("".join(json.dumps(r) + "\n" for r in rows))
    config = t.load_frozen(ROOT)
    report = _h1_report(config)
    h1 = tmp_path / "h1.json"
    h1.write_text(json.dumps(report))
    monkeypatch.setattr(t, "H1_REPORT_SHA256", report["report_sha256"])
    monkeypatch.setattr(
        t, "H1_FROZEN_SHA256", sha256_bytes(canonical_json(report["frozen_parameters"]))
    )
    monkeypatch.setattr(t, "require_approved_preregistration", lambda root=None: None)
    monkeypatch.setattr(t, "load_frozen", lambda root=None: config)
    monkeypatch.setattr(
        t, "verify_pin", lambda path, root=None: {"sha256": "a" * 64, "revision": "b" * 40}
    )
    monkeypatch.setattr(t, "EXPECTED_ROWS", len(rows))
    monkeypatch.setattr(t, "EXPECTED_RAGTRUTH_ROWS", 20)
    monkeypatch.setattr(t, "SHARD_SIZE", 100)
    original_plan = t.plan
    monkeypatch.setattr(
        t,
        "plan",
        lambda rows_, **kw: original_plan(
            rows_, **kw, expected_rows=len(rows), expected_ragtruth=20, shard_size=100
        ),
    )
    monkeypatch.setenv("PHASE1B_ARTIFACT_ENCRYPTION_KEY", base64.b64encode(bytes(32)).decode())
    monkeypatch.setenv(
        "PHASE1B_GOLD_LABEL_ENCRYPTION_KEY", base64.b64encode(bytes([1] * 32)).decode()
    )
    monkeypatch.setattr(t, "_nltk", lambda: (_sent, _count))

    import scripts.benchmarks.phase1b.factcg_v2 as v2

    monkeypatch.setattr(v2, "FactCGScorer", FakeScorer)
    common = ["--run-id", "9", "--code-sha", "c" * 40]
    plan_dir, gold_dir, parts_dir = tmp_path / "plan", tmp_path / "gold", tmp_path / "parts"
    t.main(
        [
            "plan",
            "--dataset-path",
            str(data),
            "--h1-report",
            str(h1),
            "--out-dir",
            str(plan_dir),
            "--gold-dir",
            str(gold_dir),
            *common,
        ]
    )
    shard_ids = json.loads((plan_dir / "shard_ids.json").read_text())
    assert len(shard_ids) == 3
    for shard_id in shard_ids:
        for part in range(2):
            t.main(
                [
                    "score",
                    "--plan-dir",
                    str(plan_dir),
                    "--shard-id",
                    shard_id,
                    "--part",
                    str(part),
                    "--parts",
                    "2",
                    "--output",
                    str(parts_dir / f"{shard_id}-p{part}.json.aesgcm"),
                    *common,
                ]
            )
    out = tmp_path / "report.json"
    t.main(
        [
            "evaluate",
            "--plan-dir",
            str(plan_dir),
            "--gold-dir",
            str(gold_dir),
            "--parts-dir",
            str(parts_dir),
            "--parts",
            "2",
            "--h1-report",
            str(h1),
            "--output",
            str(out),
            *common,
        ]
    )
    result = json.loads(out.read_text())
    assert result["dataset"]["rows"] == len(rows)
    assert result["cost"]["cases"] == len(rows)
    # A part from another run is refused.
    with pytest.raises(ValueError):
        t.main(
            [
                "evaluate",
                "--plan-dir",
                str(plan_dir),
                "--gold-dir",
                str(gold_dir),
                "--parts-dir",
                str(parts_dir),
                "--parts",
                "2",
                "--h1-report",
                str(h1),
                "--output",
                str(out),
                "--run-id",
                "10",
                "--code-sha",
                "c" * 40,
            ]
        )


def test_module_runs_as_a_script_from_another_directory(tmp_path) -> None:
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/benchmarks/phase1b/factcg_c10_test.py"), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


# --- gates --------------------------------------------------------------------------


def test_preregistration_gate_reads_the_status_line() -> None:
    from scripts.benchmarks.phase1b.factcg_r3_stats import preregistration_approved

    text = PREREG.read_text(encoding="utf-8")
    status = next(line for line in text.splitlines() if line.startswith("**Estado:**"))
    assert preregistration_approved(text, t.APPROVAL_LINE) == status.startswith(t.APPROVAL_LINE)


def test_workflow_is_manual_main_only_protected_and_runs_once() -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text())
    triggers = workflow.get("on", workflow.get(True))
    assert set(triggers) == {"workflow_dispatch"}
    assert workflow["permissions"] == {"contents": "read", "actions": "read"}
    text = WORKFLOW.read_text()
    assert "status=success" in text and "it runs once" in text
    for name, job in workflow["jobs"].items():
        assert job["environment"] == "international-benchmark-maintainer-approval", name
        assert "refs/heads/main" in job["if"], name
    # The gold-label key reaches only the plan and evaluate jobs.
    shard_text = yaml.safe_dump(workflow["jobs"]["shard"])
    assert "GOLD_LABEL" not in shard_text and "HF_TOKEN" not in shard_text
    # Every public artifact is encrypted except the aggregate report.
    uploads = [
        step["with"]["name"]
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if str(step.get("uses", "")).startswith("actions/upload-artifact")
    ]
    plain = [name for name in uploads if "encrypted" not in name and "scores" not in name]
    assert plain == ["phase1b-factcg-c10-test"]
