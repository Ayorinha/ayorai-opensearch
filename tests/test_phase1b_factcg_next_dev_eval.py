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


def test_dev_a_inference_scores_only_the_frozen_partition() -> None:
    from scripts.benchmarks.phase1b.common import (
        MANIFEST_SCHEMA_VERSION,
        RECORD_ID_METHOD,
        canonical_json,
        sha256_bytes,
    )
    from scripts.benchmarks.phase1b.factcg_next_infer_dev_a import score_dev_a

    rows = [
        {
            "record_id": f"{cohort}-{i:04d}",
            "doc": f"document {cohort} {i}",
            "claim": f"claim {cohort} {i}",
            "dataset": cohort,
        }
        for cohort in COHORTS
        for i in range(12)
    ]
    ordered_rows = sorted(rows, key=lambda row: row["record_id"])
    ids = [row["record_id"] for row in ordered_rows]
    cohorts = [row["dataset"] for row in ordered_rows]
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "split": "dev",
        "record_id_method": RECORD_ID_METHOD,
        "sample_count": len(rows),
        "dataset_revision": "test-revision",
        "dataset_sha256": "c" * 64,
        "code_sha": "a" * 40,
        "shards": [{"shard_id": "dev-0000", "record_ids": ids}],
    }
    manifest["manifest_sha256"] = sha256_bytes(canonical_json(manifest))

    class FakeVerifier:
        seen: list[str] = []

        def score(self, doc, claim, sent_tokenize):
            self.seen.append(doc)
            return type(
                "FakeVerdict",
                (),
                {
                    "support": 0.7,
                    "contradiction": 0.1,
                    "windows": 1,
                    "truncated_windows": 0,
                    "claim_truncated": False,
                },
            )()

    verifier = FakeVerifier()
    package = score_dev_a(
        rows,
        manifest,
        model="deberta-nli",
        source_run_id="46191173647",
        code_sha="b" * 40,
        verifier=verifier,
        sent_tokenize=lambda value: [value],
    )
    split, split_sha = split_dev_a_b(ids, cohorts)
    expected = {record_id for record_id, part in split.items() if part == "DEV-A"}
    assert {row["record_id"] for row in package["records"]} == expected
    assert package["record_count"] == len(expected)
    assert package["document_count"] == len(expected)
    assert package["model_id"] == "deberta-nli"
    assert package["shard_id"] == "deberta-nli"
    assert package["code_sha"] == "b" * 40
    assert package["split_mapping_sha256"] == split_sha
    assert len(verifier.seen) == len(expected)
    expected_docs = {row["doc"] for row in rows if row["record_id"] in expected}
    assert set(verifier.seen) == expected_docs
    assert all(
        set(row)
        == {
            "record_id",
            "cohort",
            "support",
            "contradiction",
            "windows",
            "truncated_windows",
            "claim_truncated",
        }
        for row in package["records"]
    )
    assert package["instance_level_output_published"] is False


def test_n0_uses_only_dev_a_documents_and_publishes_aggregates() -> None:
    from scripts.benchmarks.phase1b.common import (
        MANIFEST_SCHEMA_VERSION,
        RECORD_ID_METHOD,
        canonical_json,
        sha256_bytes,
    )
    from scripts.benchmarks.phase1b.factcg_next_contamination import build_index
    from scripts.benchmarks.phase1b.factcg_next_n0 import build_n0_report

    rows = [
        {
            "record_id": f"{cohort}-{i:04d}",
            "doc": f"doc {cohort} record {i} unique evidence",
            "claim": f"claim {cohort} {i}",
            "dataset": cohort,
        }
        for cohort in COHORTS
        for i in range(12)
    ]
    ordered_rows = sorted(rows, key=lambda row: row["record_id"])
    ids = [row["record_id"] for row in ordered_rows]
    cohorts = [row["dataset"] for row in ordered_rows]
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "split": "dev",
        "record_id_method": RECORD_ID_METHOD,
        "sample_count": len(rows),
        "dataset_revision": "test-revision",
        "code_sha": "a" * 40,
        "shards": [{"shard_id": "dev-0000", "record_ids": ids}],
    }
    manifest["manifest_sha256"] = sha256_bytes(canonical_json(manifest))
    split, _ = split_dev_a_b(ids, cohorts)
    dev_a_doc = next(row["doc"] for row in ordered_rows if split[row["record_id"]] == "DEV-A")
    dev_b_doc = next(row["doc"] for row in ordered_rows if split[row["record_id"]] == "DEV-B")

    def run(training_doc):
        return build_n0_report(
            rows,
            manifest,
            build_index([training_doc]),
            training_examples=1,
            unique_training_premises=1,
            training_files=[],
            source_run_id="46191173647",
        )

    positive = run(dev_a_doc)
    negative = run(dev_b_doc)
    assert sum(x["flagged"] for x in positive["overlap"]["groups"].values()) == 1
    assert sum(x["flagged"] for x in negative["overlap"]["groups"].values()) == 0
    assert sum(x["texts"] for x in positive["overlap"]["groups"].values()) == sum(
        part == "DEV-A" for part in split.values()
    )
    serialized = json.dumps(positive)
    assert "record_id" not in serialized
    assert dev_a_doc not in serialized
    assert positive["partition"] == "DEV-A only"


def test_protected_evaluator_validates_envelopes_and_publishes_aggregate_only() -> None:
    from scripts.benchmarks.phase1b.common import (
        MANIFEST_SCHEMA_VERSION,
        RECORD_ID_METHOD,
        canonical_json,
        sha256_bytes,
    )
    from scripts.benchmarks.phase1b.encrypt_artifact import encrypt_bytes
    from scripts.benchmarks.phase1b.factcg_next_n0 import (
        DOCNLI_REPO,
        DOCNLI_REVISION,
        DOCNLI_TRAIN_EXAMPLES,
    )
    from scripts.benchmarks.phase1b.factcg_next_scorers import NLI_MODELS
    from scripts.benchmarks.phase1b.score_cache import (
        build_gold_label_cache,
        build_score_cache,
        encrypt_gold_label_cache,
        encrypt_score_cache,
    )

    ids = []
    cohorts = []
    gold = {}
    for cohort in COHORTS:
        for index in range(60):
            record_id = f"{cohort}-{index:04d}"
            ids.append(record_id)
            cohorts.append(cohort)
            gold[record_id] = int(index % 3 != 0)
    ordered = sorted(zip(ids, cohorts, strict=True))
    ids = [record_id for record_id, _ in ordered]
    cohorts = [cohort for _, cohort in ordered]
    split, split_sha = split_dev_a_b(ids, cohorts)
    dev_a = {record_id for record_id, part in split.items() if part == "DEV-A"}
    dataset_revision = "immutable-dev-revision"
    source_run_id = "46191173647"
    workflow_run_id = "90001"
    source_code_sha = "a" * 40
    workflow_code_sha = "d" * 40
    score_key = b"s" * 32
    gold_key = b"g" * 32

    manifest = {
        "split": "dev",
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "record_id_method": RECORD_ID_METHOD,
        "sample_count": len(ids),
        "dataset_revision": dataset_revision,
        "dataset_sha256": "c" * 64,
        "code_sha": source_code_sha,
        "shards": [{"shard_id": "dev-0000", "record_ids": ids}],
    }
    manifest["manifest_sha256"] = sha256_bytes(canonical_json(manifest))

    score_rows = {
        model: [
            {
                "record_id": record_id,
                "cohort": cohort,
                "score": (0.8 if gold[record_id] else 0.2)
                if model == "factcg"
                else (0.75 if gold[record_id] else 0.25),
            }
            for record_id, cohort in zip(ids, cohorts, strict=True)
        ]
        for model in ("factcg", "minicheck")
    }
    score_cache = build_score_cache(
        score_rows,
        protocols={},
        manifest_sha256=manifest["manifest_sha256"],
        source_run_id=source_run_id,
        source_code_sha=source_code_sha,
        calibration_v2=None,
    )
    score_envelope = encrypt_score_cache(
        score_cache,
        key=score_key,
        dataset_revision=dataset_revision,
        code_sha=source_code_sha,
    )
    gold_cache = build_gold_label_cache(
        [
            {
                "record_id": record_id,
                "cohort": cohort,
                "gold": "SUPPORTED" if gold[record_id] else "NOT_SUPPORTED",
            }
            for record_id, cohort in zip(ids, cohorts, strict=True)
        ],
        manifest_sha256=manifest["manifest_sha256"],
        source_run_id=source_run_id,
    )
    gold_envelope = encrypt_gold_label_cache(
        gold_cache,
        key=gold_key,
        dataset_revision=dataset_revision,
        code_sha=source_code_sha,
    )

    nli_envelopes = {}
    for model in ("deberta-nli", "modernbert-nli"):
        private = {
            "schema_version": "phase1b-factcg-next-nli-dev-a-v1",
            "split": "dev",
            "partition": "DEV-A only",
            "model": model,
            "model_repo": NLI_MODELS[model]["repo"],
            "model_id": model,
            "shard_id": model,
            "model_revision": NLI_MODELS[model]["revision"],
            "dataset_revision": dataset_revision,
            "dataset_sha256": manifest["dataset_sha256"],
            "source_run_id": source_run_id,
            "source_code_sha": source_code_sha,
            "code_sha": workflow_code_sha,
            "document_count": len(dev_a),
            "dev_a_count": len(dev_a),
            "record_count": len(dev_a),
            "split_mapping_sha256": split_sha,
            "all_dev_ids": ids,
            "all_dev_cohorts": cohorts,
            "instance_level_output_published": False,
            "records": [
                {
                    "record_id": record_id,
                    "cohort": cohorts[ids.index(record_id)],
                    "support": 0.85 if gold[record_id] else 0.15,
                    "contradiction": 0.1,
                    "windows": 1,
                    "truncated_windows": 0,
                    "claim_truncated": False,
                }
                for record_id in sorted(dev_a)
            ],
        }
        metadata = {
            "run_id": workflow_run_id,
            "split": "dev",
            "model_revision": NLI_MODELS[model]["revision"],
            "shard_id": model,
            "dataset_revision": dataset_revision,
            "code_sha": workflow_code_sha,
        }
        nli_envelopes[model] = encrypt_bytes(
            canonical_json(private), key=score_key, metadata=metadata
        )

    n0 = {
        "schema_version": "phase1b-factcg-next-n0-docnli-overlap-v1",
        "source_run_id": source_run_id,
        "source_code_sha": source_code_sha,
        "dataset_revision": dataset_revision,
        "split_mapping_sha256": split_sha,
        "partition": "DEV-A only",
        "training_source": {
            "repo": DOCNLI_REPO,
            "revision": DOCNLI_REVISION,
            "snapshot_status": (
                "reproducible public dataset snapshot; the model card identifies DocNLI as "
                "training data but does not disclose the exact checkpoint training commit"
            ),
            "model_training_snapshot_disclosed": False,
            "split": "train",
            "examples": DOCNLI_TRAIN_EXAMPLES,
            "unique_premises": 1,
            "premise_ngram_count": 1,
            "files": [{"name": f"train-{index}.parquet", "sha256": "b" * 64} for index in range(4)],
        },
        "instance_level_output_published": False,
        "overlap": {"n": 13, "min_shared": 1, "groups": {}},
    }
    n0["report_sha256"] = sha256_bytes(canonical_json(n0))
    report = ev.evaluate_protected_artifacts(
        manifest,
        score_envelope,
        gold_envelope,
        nli_envelopes,
        n0,
        source_run_id=source_run_id,
        workflow_run_id=workflow_run_id,
        workflow_code_sha=workflow_code_sha,
        score_key=score_key,
        gold_key=gold_key,
        replicates=100,
    )
    serialized = json.dumps(report, sort_keys=True)
    assert report["dev_a_count"] == len(dev_a)
    assert report["contamination_n0"]["split_mapping_sha256"] == split_sha
    assert report["instance_level_output_published"] is False
    assert "record_id" not in serialized
    assert '"records"' not in serialized
    assert '"gold"' not in serialized

    flipped_gold = {
        record_id: (1 - value if split[record_id] == "DEV-B" else value)
        for record_id, value in gold.items()
    }
    flipped_rows = {
        model: [
            {
                "record_id": row["record_id"],
                "cohort": row["cohort"],
                "score": (
                    1.0 - row["score"] if split[row["record_id"]] == "DEV-B" else row["score"]
                ),
            }
            for row in score_rows[model]
        ]
        for model in ("factcg", "minicheck")
    }
    flipped_score_cache = build_score_cache(
        flipped_rows,
        protocols={},
        manifest_sha256=manifest["manifest_sha256"],
        source_run_id=source_run_id,
        source_code_sha=source_code_sha,
        calibration_v2=None,
    )
    flipped_score_envelope = encrypt_score_cache(
        flipped_score_cache,
        key=score_key,
        dataset_revision=dataset_revision,
        code_sha=source_code_sha,
    )
    flipped_gold_cache = build_gold_label_cache(
        [
            {
                "record_id": record_id,
                "cohort": cohort,
                "gold": "SUPPORTED" if flipped_gold[record_id] else "NOT_SUPPORTED",
            }
            for record_id, cohort in zip(ids, cohorts, strict=True)
        ],
        manifest_sha256=manifest["manifest_sha256"],
        source_run_id=source_run_id,
    )
    flipped_gold_envelope = encrypt_gold_label_cache(
        flipped_gold_cache,
        key=gold_key,
        dataset_revision=dataset_revision,
        code_sha=source_code_sha,
    )
    flipped_report = ev.evaluate_protected_artifacts(
        manifest,
        flipped_score_envelope,
        flipped_gold_envelope,
        nli_envelopes,
        n0,
        source_run_id=source_run_id,
        workflow_run_id=workflow_run_id,
        workflow_code_sha=workflow_code_sha,
        score_key=score_key,
        gold_key=gold_key,
        replicates=100,
    )
    assert flipped_report["report_sha256"] == report["report_sha256"]


def test_holm_and_bootstrap_helpers_are_deterministic() -> None:
    result = ev.holm({"N8": 0.02, "N7": 0.01})
    assert result["N7"] == {"p": 0.01, "adjusted_p": 0.02, "rejected": True}
    assert result["N8"] == {"p": 0.02, "adjusted_p": 0.02, "rejected": True}
    assert ev.bootstrap_p_one_sided([-1.0, 0.5, 1.0]) == 0.5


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


def test_refuses_without_maintainer_approval(tmp_path) -> None:
    proposal = tmp_path / ev.PREREGISTRATION
    proposal.parent.mkdir(parents=True)
    proposal.write_text(
        "**Estado:** PROPOSTA.\n"
        "Troque por `**Estado:** APROVADO pelo mantenedor em AAAA-MM-DD.`.\n",
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="not approved"):
        ev.require_approved_preregistration(tmp_path)

    approved = "**Estado:** APROVADO pelo mantenedor em 2026-12-01.\n"
    assert ev.preregistration_approved(approved) is True
    quoted = "> **Estado:** APROVADO pelo mantenedor em 2026-12-01.\n"
    assert ev.preregistration_approved(quoted) is False
    fenced = "```markdown\n**Estado:** APROVADO pelo mantenedor em 2026-12-01.\n```\n"
    assert ev.preregistration_approved(fenced) is False
    duplicate = approved + "**Estado:** PROPOSTA.\n"
    assert ev.preregistration_approved(duplicate) is False
    proposal.write_text(approved, encoding="utf-8")
    ev.require_approved_preregistration(tmp_path)
