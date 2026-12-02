"""FactCG Next N7/N8 DEV-A evaluator: candidates, leakage guard and decision rule."""

from __future__ import annotations

import json
import math
import random

import pytest

from scripts.benchmarks.phase1b import factcg_next_dev_eval as ev
from scripts.benchmarks.phase1b.calibration_v2 import split_dev_a_b
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS


def _dev(per_cohort=60, seed=3, n7_signal=0.45, n8_signal=0.25):
    rng = random.Random(seed)
    ids, cohorts, gold, scores = [], [], {}, {}
    for cohort in COHORTS:
        for k in range(per_cohort):
            rid = f"{cohort}-{k:04d}"
            label = int(k % 3 != 0)
            ids.append(rid)
            cohorts.append(cohort)
            gold[rid] = label

            def noisy(signal, label=label):
                return min(max(signal * label + (1 - signal) * rng.random(), 0.0), 1.0)

            scores[rid] = {
                "factcg": noisy(0.25),
                "minicheck": noisy(n7_signal),
                "deberta_nli": noisy(n7_signal),
                "modernbert_nli": noisy(n8_signal),
            }
    split, _ = split_dev_a_b(ids, cohorts)
    records = {
        i: {"cohort": c, "scores": scores[i]}
        for i, c in zip(ids, cohorts, strict=True)
        if split[i] == "DEV-A"
    }
    return records, gold, ids, cohorts, split


def test_candidates_are_the_preregistered_fixed_functions() -> None:
    out = ev.candidate_scores(
        {"factcg": 0.8, "minicheck": 0.6, "deberta_nli": 0.3, "modernbert_nli": 0.7}
    )
    logit = lambda p: math.log(p / (1 - p))  # noqa: E731
    expected = 1 / (1 + math.exp(-(logit(0.8) + logit(0.6) + logit(0.3)) / 3))
    assert out == {"C0": 0.8, "N7": pytest.approx(expected), "N8": 0.7}
    for bad in (float("nan"), 1.2, -0.1):
        with pytest.raises(ValueError):
            ev.candidate_scores(
                {"factcg": bad, "minicheck": 0.5, "deberta_nli": 0.5, "modernbert_nli": 0.5}
            )


def test_extreme_scores_stay_finite() -> None:
    out = ev.candidate_scores(
        {"factcg": 0.0, "minicheck": 1.0, "deberta_nli": 1.0, "modernbert_nli": 0.0}
    )
    assert all(0 <= v <= 1 and math.isfinite(v) for v in out.values())


def test_leakage_guard_refuses_any_dev_b_record() -> None:
    records, gold, ids, cohorts, split = _dev()
    dev_b = next(i for i in ids if split[i] == "DEV-B")
    leaked = dict(records)
    leaked[dev_b] = {
        "cohort": dev_b.rsplit("-", 1)[0],
        "scores": records[next(iter(records))]["scores"],
    }
    with pytest.raises(SystemExit, match="leakage guard"):
        ev.evaluate(leaked, gold, ids, cohorts, replicates=50)


def test_input_must_cover_dev_a_exactly() -> None:
    records, gold, ids, cohorts, _ = _dev()
    missing = dict(records)
    missing.pop(next(iter(missing)))
    with pytest.raises(ValueError, match="every DEV-A record"):
        ev.evaluate(missing, gold, ids, cohorts, replicates=50)
    foreign = dict(records)
    foreign["not-a-dev-id"] = next(iter(records.values()))
    with pytest.raises(ValueError, match="not DEV records"):
        ev.evaluate(foreign, gold, ids, cohorts, replicates=50)


@pytest.fixture(scope="module")
def report():
    records, gold, ids, cohorts, _ = _dev()
    return ev.evaluate(records, gold, ids, cohorts, replicates=400)


def test_report_applies_holm_and_the_three_conditions(report) -> None:
    rows = report["comparisons_vs_control"]
    assert set(rows) == {"N7", "N8"}
    for row in rows.values():
        assert row["bootstrap_p_one_sided"] <= row["holm_adjusted_p"] <= 1
        expected = (
            row["delta_macro_ba"] >= 0.005
            and row["holm_adjusted_p"] <= 0.05
            and row["worst_cohort_change"] >= -0.03
        )
        assert row["qualifies"] == expected
    assert report["qualifying"] == sorted(n for n, r in rows.items() if r["qualifies"])
    assert "N7" in report["qualifying"]  # the synthetic N7 is genuinely better


def test_report_has_threshold_free_and_pooled_results_and_no_instances(report) -> None:
    for name in ("C0", "N7", "N8"):
        row = report["results"][name]
        assert 0.5 <= row["auroc_macro"] <= 1
        assert 0 <= row["pooled_threshold_macro_ba"] <= 1
        lo, hi = row["macro_ba_ci95"]
        assert lo <= hi
    serialized = json.dumps(report)
    assert "-0001" not in serialized and "record_id" not in serialized
    assert report["partition"] == "DEV-A cross-fitted"


def test_evaluation_is_deterministic() -> None:
    records, gold, ids, cohorts, _ = _dev(per_cohort=45, seed=8)
    first = ev.evaluate(records, gold, ids, cohorts, replicates=100)
    assert (
        ev.evaluate(records, gold, ids, cohorts, replicates=100)["report_sha256"]
        == first["report_sha256"]
    )


def test_dev_b_labels_cannot_influence_the_report() -> None:
    records, gold, ids, cohorts, split = _dev(per_cohort=45, seed=8)
    flipped = {i: (1 - y if split[i] == "DEV-B" else y) for i, y in gold.items()}
    a = ev.evaluate(records, gold, ids, cohorts, replicates=100)
    b = ev.evaluate(records, flipped, ids, cohorts, replicates=100)
    assert a["report_sha256"] == b["report_sha256"]


def test_gate_follows_the_status_line(tmp_path) -> None:
    text = (ev.ROOT / ev.PREREGISTRATION).read_text(encoding="utf-8")
    assert text.splitlines()[2].startswith("**Estado:** APROVADO pelo mantenedor em 2026-12-01")
    ev.require_approved_preregistration()  # the maintainer approved it on 2026-12-01
    proposed = tmp_path / ev.PREREGISTRATION
    proposed.parent.mkdir(parents=True)
    proposed.write_text(
        "**Estado:** PROPOSTA\n\nTroque por `**Estado:** APROVADO pelo mantenedor em X`.\n",
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="not approved"):
        ev.require_approved_preregistration(tmp_path)


# --- shard selection, assembly, N0 and workflow ----------------------------------------------

from pathlib import Path  # noqa: E402

import yaml  # noqa: E402

from scripts.benchmarks.phase1b import factcg_next_contamination as contamination  # noqa: E402
from scripts.benchmarks.phase1b import factcg_next_shard as shard  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _rows(per_cohort=40):
    return [
        {"record_id": f"{c}-{k:04d}", "doc": f"doc {c} {k}", "claim": "c", "dataset": c}
        for c in COHORTS
        for k in range(per_cohort)
    ]


def test_shard_selection_keeps_dev_a_only_with_the_evaluation_split() -> None:
    rows = _rows()
    selected = [(r["record_id"], r) for r in rows[:120]]
    kept, skipped, digest = shard.dev_a_selection(rows, selected)
    split, expected_digest = split_dev_a_b(
        [r["record_id"] for r in rows], [r["dataset"] for r in rows]
    )
    assert digest == expected_digest
    assert all(split[rid] == "DEV-A" for rid, _ in kept)
    assert skipped == sum(split[rid] == "DEV-B" for rid, _ in selected) > 0
    with pytest.raises(ValueError):
        shard.dev_a_selection(rows + rows[:1], selected)


def _assembly_inputs(per_cohort=40):
    rows = _rows(per_cohort)
    ids = [r["record_id"] for r in rows]
    split, digest = split_dev_a_b(ids, [r["dataset"] for r in rows])
    manifest = {"shards": [{"shard_id": f"dev-{n:04d}", "record_ids": ids[n::2]} for n in range(2)]}
    rng = random.Random(1)
    official = {
        "models": {
            name: {
                "records": [
                    {"record_id": r["record_id"], "cohort": r["dataset"], "score": rng.random()}
                    for r in rows
                ]
            }
            for name in ("factcg", "minicheck", "mdeberta")
        }
    }
    packages = []
    for item in manifest["shards"]:
        dev_a = [rid for rid in item["record_ids"] if split[rid] == "DEV-A"]
        cost = {
            "revision": "x",
            "pairs": len(dev_a),
            "latency_seconds": {"mean": 1.0, "p95": 2.0, "p99": 3.0},
            "truncated_windows": 0,
            "claims_truncated": 0,
            "peak_rss_mb_so_far": 100.0,
        }
        packages.append(
            {
                "schema_version": "phase1b-factcg-next-private-v1",
                "partition": "DEV-A only",
                "shard_id": item["shard_id"],
                "split_mapping_sha256": digest,
                "dev_b_skipped_unscored": len(item["record_ids"]) - len(dev_a),
                "costs": {"deberta_nli": cost, "modernbert_nli": cost},
                "records": [
                    {
                        "record_id": rid,
                        "cohort": rid.rsplit("-", 1)[0],
                        "deberta_nli": {"support": 0.5},
                        "modernbert_nli": {"support": 0.4},
                    }
                    for rid in dev_a
                ],
            }
        )
    return packages, official, manifest, split


def test_assembly_joins_scores_and_checks_coverage() -> None:
    packages, official, manifest, split = _assembly_inputs()
    records, all_ids, cohorts, provenance = ev.assemble(packages, official, manifest)
    assert set(records) == {i for i, p in split.items() if p == "DEV-A"}
    assert provenance["dev_b_skipped_unscored"] == sum(p == "DEV-B" for p in split.values())
    first = next(iter(records.values()))["scores"]
    assert set(first) == set(ev.INPUT_SCORES)


def test_assembly_refuses_leaks_gaps_duplicates_and_foreign_splits() -> None:
    packages, official, manifest, split = _assembly_inputs()
    dev_b = next(i for i, p in split.items() if p == "DEV-B")
    leak = json.loads(json.dumps(packages))
    leak[0]["records"].append(
        {
            "record_id": dev_b,
            "cohort": dev_b.rsplit("-", 1)[0],
            "deberta_nli": {"support": 0.5},
            "modernbert_nli": {"support": 0.5},
        }
    )
    with pytest.raises(SystemExit, match="leakage guard"):
        ev.assemble(leak, official, manifest)
    gap = json.loads(json.dumps(packages))
    gap[0]["records"].pop()
    with pytest.raises(ValueError, match="exactly once"):
        ev.assemble(gap, official, manifest)
    dup = json.loads(json.dumps(packages))
    dup[1]["records"].append(dup[0]["records"][0])
    with pytest.raises(ValueError):
        ev.assemble(dup, official, manifest)
    other = json.loads(json.dumps(packages))
    other[0]["split_mapping_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="different DEV-A/DEV-B split"):
        ev.assemble(other, official, manifest)
    missing_shard = json.loads(json.dumps(packages))[:1]
    with pytest.raises(ValueError, match="one package per manifest shard"):
        ev.assemble(missing_shard, official, manifest)
    no_minicheck = json.loads(json.dumps(official))
    del no_minicheck["models"]["minicheck"]
    with pytest.raises(ValueError, match="minicheck"):
        ev.assemble(packages, no_minicheck, manifest)


def test_streamed_contamination_detects_a_copied_document() -> None:
    copied = " ".join(f"w{i}" for i in range(200))
    evaluation = {
        "CNN": [copied, "short unrelated document here"],
        "Other": ["completely different text " * 5],
    }
    training = ["intro " + copied + " outro", "nothing in common at all " * 10]
    report = contamination.overlap_by_stream(evaluation, training, n=13, stride=10)
    assert report["groups"]["CNN"]["flagged"] == 1
    assert report["groups"]["Other"]["flagged"] == 0
    assert report["training_texts_streamed"] == 2
    assert "w17" not in json.dumps(report)
    with pytest.raises(ValueError):
        contamination.overlap_by_stream(evaluation, training, stride=0)


def test_dev_a_documents_are_unique_and_dev_a_only() -> None:
    rows = _rows()
    rows.append(
        {"record_id": "extra", "doc": rows[0]["doc"], "claim": "x", "dataset": rows[0]["dataset"]}
    )
    docs = contamination.dev_a_documents(rows)
    split, _ = split_dev_a_b([r["record_id"] for r in rows], [r["dataset"] for r in rows])
    allowed = {r["doc"] for r in rows if split[r["record_id"]] == "DEV-A"}
    assert all(len(v) == len(set(v)) and set(v) <= allowed for v in docs.values())


def test_docnli_files_are_pinned() -> None:
    assert len(contamination.DOCNLI["revision"]) == 40
    assert len(contamination.DOCNLI["train_files"]) == 4
    assert all(len(h) == 64 for h in contamination.DOCNLI["train_files"].values())


def test_n7_n8_workflow_contract() -> None:
    text = (ROOT / ".github/workflows/phase1b-dev-factcg-next-n7n8.yml").read_text(encoding="utf-8")
    workflow = yaml.load(text, Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_dispatch"}
    assert set(workflow["jobs"]) == {"plan", "shard", "evaluate"}
    for job in workflow["jobs"].values():
        assert job["environment"] == "international-benchmark-maintainer-approval"
        assert "refs/heads/main" in job["if"]
    shard_job = json.dumps(workflow["jobs"]["shard"])
    assert "PHASE1B_GOLD_LABEL_ENCRYPTION_KEY" not in shard_job  # shards never see gold
    assert "factcg_next_shard.py" in shard_job and "--require-hashes" in shard_job
    assert text.count("require_approved_preregistration") == 2  # plan and evaluate
    evaluate = text.split("  evaluate:")[1]
    n0_module_invocation = (
        "python -m scripts.benchmarks.phase1b.factcg_next_contamination"
    )
    assert evaluate.index(n0_module_invocation) < evaluate.index(
        "PHASE1B_GOLD_LABEL_ENCRYPTION_KEY"
    )
    assert "python scripts/benchmarks/phase1b/factcg_next_contamination.py" not in evaluate
    assert "actions/download-artifact" not in evaluate  # sequential downloads only
    assert "split: test" not in text.lower() and "--split test" not in text.lower()
    assert "phase1b-factcg-v2-" not in text
