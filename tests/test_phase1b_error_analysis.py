"""Error analysis (error-analysis-v1): consistent with Calibration V2, aggregate-only."""

from __future__ import annotations

import json
import random

import pytest

from scripts.benchmarks.phase1b.calibration_v2.aggregate import (
    COHORTS,
    MODEL_IDS,
    calibration_v2_report,
)
from scripts.benchmarks.phase1b.error_analysis import MIN_CELL, run_error_analysis
from scripts.benchmarks.phase1b.score_cache import EXPERIMENTS


def _cache(per_cohort: int = 80, seed: int = 7) -> dict:
    rng = random.Random(seed)
    models: dict[str, list[dict]] = {model: [] for model in MODEL_IDS}
    quality = {"factcg": 0.75, "minicheck": 0.65, "mdeberta": 0.45}
    for cohort in COHORTS:
        for index in range(per_cohort):
            record_id = f"{cohort}-{index:04d}"
            gold = "SUPPORTED" if index % 3 else "NOT_SUPPORTED"
            for model in MODEL_IDS:
                signal = 1.0 if gold == "SUPPORTED" else 0.0
                score = quality[model] * signal + (1 - quality[model]) * rng.random()
                models[model].append(
                    {"record_id": record_id, "cohort": cohort, "gold": gold, "score": score}
                )
    return {
        "source_run_id": "1",
        "manifest_sha256": "0" * 64,
        "record_count": per_cohort * len(COHORTS),
        "models": {model: {"protocol": None, "records": rows} for model, rows in models.items()},
    }


def test_macro_ba_matches_calibration_v2_layer_one() -> None:
    cache = _cache()
    report = run_error_analysis(cache)
    rows = {model: entry["records"] for model, entry in cache["models"].items()}
    calibration = calibration_v2_report(rows)
    for model in MODEL_IDS:
        expected = calibration["models"][model]["dev_a_macro_dataset_crossfit_ba"]
        assert report["models"][model]["macro_balanced_accuracy"] == pytest.approx(expected)
    assert report["dev_a_count"] == calibration["dev_a_count"]


def test_confusion_counts_add_up_and_cover_every_cohort() -> None:
    report = run_error_analysis(_cache())
    for model in MODEL_IDS:
        overall = report["models"][model]["overall"]
        assert overall["supported"] + overall["not_supported"] == report["dev_a_count"]
        assert set(report["models"][model]["by_cohort"]) == set(COHORTS)
    shares = [
        row["share_of_all_errors"]
        for row in report["reference_model_detail"]["margin_profile_all"]
        if row["share_of_all_errors"] is not None
    ]
    assert sum(shares) == pytest.approx(1.0)
    low, high = report["reference_model_detail"]["macro_ba_bootstrap"]["macro_ba_ci95"]
    assert low <= report["models"]["factcg"]["macro_balanced_accuracy"] <= high


def test_output_is_aggregate_only_and_small_cells_are_suppressed() -> None:
    report = run_error_analysis(_cache(per_cohort=40))
    serialized = json.dumps(report)
    assert "record_id" not in serialized
    assert "records" not in serialized
    assert "-0001" not in serialized  # no record identifiers leak
    assert report["instance_level_output_published"] is False
    for cohort_row in report["models"]["factcg"]["by_cohort"].values():
        for field in ("false_positive", "false_negative"):
            value = cohort_row[field]
            assert isinstance(value, str) or value >= MIN_CELL


def test_dev_b_is_not_read() -> None:
    cache = _cache()
    report = run_error_analysis(cache)
    # Changing DEV-B scores must not change anything in the report.
    from scripts.benchmarks.phase1b.calibration_v2 import split_dev_a_b

    ids = sorted({r["record_id"] for r in cache["models"]["factcg"]["records"]})
    cohorts = {r["record_id"]: r["cohort"] for r in cache["models"]["factcg"]["records"]}
    split, _ = split_dev_a_b(ids, [cohorts[i] for i in ids])
    for entry in cache["models"].values():
        for row in entry["records"]:
            if split[row["record_id"]] == "DEV-B":
                row["score"] = 1.0 - row["score"]
    assert run_error_analysis(cache)["report_sha256"] == report["report_sha256"]


def test_registered_in_the_cache_experiment_dispatcher_and_workflow() -> None:
    assert "error-analysis-v1" in EXPERIMENTS
    from pathlib import Path

    workflow = Path(".github/workflows/phase1b-dev-cache-experiment.yml").read_text()
    assert "- error-analysis-v1" in workflow
    assert 'report["nature"].startswith("diagnostic")' in workflow
