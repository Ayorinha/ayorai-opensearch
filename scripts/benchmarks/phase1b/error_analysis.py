"""Aggregate-only error analysis on the encrypted DEV score cache (FactCG v2 diagnosis).

Answers where the selected verifier fails, before any change to it is designed:

- confusion counts per model and cohort at the Calibration V2 Layer 1 operating point
  (cross-fitted per-cohort thresholds on DEV-A, identical folds and threshold rule);
- errors by distance to the threshold (near-threshold vs confident errors);
- agreement between models (which errors FactCG alone makes, which no model fixes);
- stability of the measurement: per-cohort spread of the five fold thresholds and a
  cohort-stratified bootstrap interval of the macro balanced accuracy.

Scope and safeguards:

- DEV-A only. DEV-B stays untouched for later confirmation; TEST is never read.
- Output is counts and rates only: no record identifiers, scores, texts or labels of
  individual records. Cells with fewer than ``MIN_CELL`` records are suppressed.
- Diagnostic, not confirmatory: nothing here selects or tunes a model.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from scripts.benchmarks.phase1b.calibration import balanced_accuracy, calibrate_by_cohort
from scripts.benchmarks.phase1b.calibration_v2 import crossfit_folds, split_dev_a_b
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS, MODEL_IDS
from scripts.benchmarks.phase1b.common import canonical_json, sha256_bytes

SCHEMA_VERSION = "phase1b-dev-error-analysis-v1"
REFERENCE_MODEL = "factcg"
MIN_CELL = 5
BOOTSTRAP_REPLICATES = 1000
BOOTSTRAP_SEED = 20261129
# Distance between the score and the record's cross-fitted threshold.
MARGIN_BANDS = ((0.0, 0.05), (0.05, 0.15), (0.15, 0.30), (0.30, 0.50), (0.50, 1.01))


def _label(value: Any) -> int:
    if value in (1, "1", "SUPPORTED"):
        return 1
    if value in (0, "0", "NOT_SUPPORTED"):
        return 0
    raise ValueError("invalid gold label")


def _suppress(count: int) -> int | str:
    return count if count >= MIN_CELL else f"<{MIN_CELL}"


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator < MIN_CELL:
        return None
    return numerator / denominator


def _dev_a_table(cache: Mapping[str, Any]) -> dict[str, Any]:
    """Join the three models on DEV-A: ids, cohorts, labels and scores by model."""
    models = cache["models"]
    if set(models) != set(MODEL_IDS):
        raise ValueError("error analysis needs the three preregistered models")
    reference: dict[str, tuple[str, int]] = {}
    scores: dict[str, dict[str, float]] = {}
    for model in MODEL_IDS:
        scores[model] = {}
        for row in models[model]["records"]:
            identity = (row["cohort"], _label(row["gold"]))
            if reference.setdefault(row["record_id"], identity) != identity:
                raise ValueError("models disagree on cohort or label")
            scores[model][row["record_id"]] = float(row["score"])
    if any(set(values) != set(reference) for values in scores.values()):
        raise ValueError("models must cover the same records")
    if {cohort for cohort, _ in reference.values()} != set(COHORTS):
        raise ValueError("the 11 preregistered cohorts are required")
    all_ids = sorted(reference)
    split, split_sha256 = split_dev_a_b(all_ids, [reference[i][0] for i in all_ids])
    ids = [record_id for record_id in all_ids if split[record_id] == "DEV-A"]
    return {
        "ids": ids,
        "cohorts": [reference[i][0] for i in ids],
        "labels": [reference[i][1] for i in ids],
        "scores": {model: [scores[model][i] for i in ids] for model in MODEL_IDS},
        "split_sha256": split_sha256,
    }


def crossfit_predictions(
    ids: Sequence[str], cohorts: Sequence[str], labels: Sequence[int], scores: Sequence[float]
) -> tuple[list[int], list[float], dict[str, list[float]]]:
    """Out-of-fold predictions and thresholds, exactly as Calibration V2 Layer 1."""
    folds, limitations = crossfit_folds(ids, cohorts, labels)
    if limitations:
        raise ValueError("cross-fitting strata below five cases")
    position = {record_id: index for index, record_id in enumerate(ids)}
    predictions = [0] * len(ids)
    thresholds = [0.0] * len(ids)
    fold_thresholds: dict[str, list[float]] = defaultdict(list)
    for fold in sorted(set(folds.values())):
        train = [i for i, record_id in enumerate(ids) if folds[record_id] != fold]
        fitted = calibrate_by_cohort(
            [scores[i] for i in train], [labels[i] for i in train], [cohorts[i] for i in train]
        )
        for cohort in sorted(fitted):
            fold_thresholds[cohort].append(fitted[cohort])
        for record_id, record_fold in folds.items():
            if record_fold != fold:
                continue
            index = position[record_id]
            threshold = fitted[cohorts[index]]
            thresholds[index] = threshold
            predictions[index] = int(scores[index] > threshold)
    return predictions, thresholds, dict(fold_thresholds)


def _confusion(labels: Sequence[int], predictions: Sequence[int]) -> dict[str, Any]:
    tp = sum(y == 1 and p == 1 for y, p in zip(labels, predictions, strict=True))
    tn = sum(y == 0 and p == 0 for y, p in zip(labels, predictions, strict=True))
    fp = sum(y == 0 and p == 1 for y, p in zip(labels, predictions, strict=True))
    fn = sum(y == 1 and p == 0 for y, p in zip(labels, predictions, strict=True))
    positives, negatives = tp + fn, tn + fp
    return {
        "n": len(labels),
        "supported": positives,
        "not_supported": negatives,
        "true_positive": _suppress(tp),
        "true_negative": _suppress(tn),
        "false_positive": _suppress(fp),
        "false_negative": _suppress(fn),
        # FP: an unsupported claim accepted as supported (the costly error for audit).
        "false_positive_rate": _rate(fp, negatives),
        "false_negative_rate": _rate(fn, positives),
        "balanced_accuracy": balanced_accuracy(list(labels), list(predictions))
        if positives and negatives
        else None,
        "error_share_false_positive": _rate(fp, fp + fn),
    }


def _by_cohort(cohorts: Sequence[str], *columns: Sequence[Any]) -> dict[str, list[tuple]]:
    grouped: dict[str, list[tuple]] = defaultdict(list)
    for index, cohort in enumerate(cohorts):
        grouped[cohort].append(tuple(column[index] for column in columns))
    return grouped


def _margin_profile(
    labels: Sequence[int],
    predictions: Sequence[int],
    scores: Sequence[float],
    thresholds: Sequence[float],
) -> list[dict[str, Any]]:
    rows = []
    for low, high in MARGIN_BANDS:
        members = [i for i in range(len(labels)) if low <= abs(scores[i] - thresholds[i]) < high]
        errors = [i for i in members if labels[i] != predictions[i]]
        fp = sum(labels[i] == 0 for i in errors)
        rows.append(
            {
                "margin_band": [low, min(high, 1.0)],
                "n": _suppress(len(members)),
                "errors": _suppress(len(errors)),
                "error_rate": _rate(len(errors), len(members)),
                "false_positive": _suppress(fp),
                "false_negative": _suppress(len(errors) - fp),
                "share_of_all_errors": None,
            }
        )
    total = sum(labels[i] != predictions[i] for i in range(len(labels)))
    for row, (low, high) in zip(rows, MARGIN_BANDS, strict=True):
        count = sum(
            labels[i] != predictions[i] and low <= abs(scores[i] - thresholds[i]) < high
            for i in range(len(labels))
        )
        row["share_of_all_errors"] = _rate(count, total) if total else None
    return rows


def _agreement(labels: Sequence[int], correct: Mapping[str, Sequence[bool]]) -> dict[str, Any]:
    reference = correct[REFERENCE_MODEL]
    minicheck, mdeberta = correct["minicheck"], correct["mdeberta"]
    n = len(labels)
    pattern = Counter()
    for i in range(n):
        pattern[(reference[i], minicheck[i], mdeberta[i])] += 1
    factcg_errors = sum(not value for value in reference)
    fixed_by_other = sum((not reference[i]) and (minicheck[i] or mdeberta[i]) for i in range(n))
    return {
        "n": n,
        "all_correct": _suppress(pattern[(True, True, True)]),
        "all_wrong": _suppress(pattern[(False, False, False)]),
        "only_factcg_wrong": _suppress(pattern[(False, True, True)]),
        "factcg_wrong_minicheck_right": _suppress(
            sum((not reference[i]) and minicheck[i] for i in range(n))
        ),
        "factcg_right_minicheck_wrong": _suppress(
            sum(reference[i] and not minicheck[i] for i in range(n))
        ),
        "factcg_error_rate": _rate(factcg_errors, n),
        # Errors no model fixes: label noise, under-specified claims or shared blind spots.
        "share_of_factcg_errors_all_models_miss": _rate(
            pattern[(False, False, False)], factcg_errors
        ),
        "share_of_factcg_errors_some_other_model_fixes": _rate(fixed_by_other, factcg_errors),
    }


def _stratified_bootstrap_macro_ba(
    cohorts: Sequence[str], labels: Sequence[int], predictions: Sequence[int]
) -> dict[str, Any]:
    groups = _by_cohort(cohorts, labels, predictions)
    rng = random.Random(BOOTSTRAP_SEED)
    estimates = []
    for _ in range(BOOTSTRAP_REPLICATES):
        values = []
        for cohort in sorted(groups):
            rows = groups[cohort]
            sample = [rows[rng.randrange(len(rows))] for _ in rows]
            ys = [row[0] for row in sample]
            if 0 < sum(ys) < len(ys):
                values.append(balanced_accuracy(ys, [row[1] for row in sample]))
        estimates.append(sum(values) / len(values))
    estimates.sort()
    low = estimates[int(0.025 * BOOTSTRAP_REPLICATES)]
    high = estimates[int(0.975 * BOOTSTRAP_REPLICATES) - 1]
    return {
        "replicates": BOOTSTRAP_REPLICATES,
        "seed": BOOTSTRAP_SEED,
        "method": "cases resampled with replacement within each cohort; percentile 95%",
        "macro_ba_ci95": [low, high],
    }


def run_error_analysis(cache: Mapping[str, Any]) -> dict[str, Any]:
    table = _dev_a_table(cache)
    ids, cohorts, labels = table["ids"], table["cohorts"], table["labels"]
    per_model: dict[str, Any] = {}
    correct: dict[str, list[bool]] = {}
    reference_detail: dict[str, Any] = {}
    for model in MODEL_IDS:
        scores = table["scores"][model]
        predictions, thresholds, fold_thresholds = crossfit_predictions(
            ids, cohorts, labels, scores
        )
        correct[model] = [p == y for p, y in zip(predictions, labels, strict=True)]
        grouped = _by_cohort(cohorts, labels, predictions)
        by_cohort = {
            cohort: _confusion([r[0] for r in rows], [r[1] for r in rows])
            for cohort, rows in sorted(grouped.items())
        }
        ba_values = [v["balanced_accuracy"] for v in by_cohort.values()]
        per_model[model] = {
            "overall": _confusion(labels, predictions),
            "macro_balanced_accuracy": sum(ba_values) / len(ba_values),
            "by_cohort": by_cohort,
        }
        if model == REFERENCE_MODEL:
            reference_detail = {
                "margin_profile_all": _margin_profile(labels, predictions, scores, thresholds),
                "margin_profile_by_cohort": {
                    cohort: _margin_profile(
                        [r[0] for r in rows],
                        [r[1] for r in rows],
                        [r[2] for r in rows],
                        [r[3] for r in rows],
                    )
                    for cohort, rows in sorted(
                        _by_cohort(cohorts, labels, predictions, scores, thresholds).items()
                    )
                },
                "fold_threshold_spread": {
                    cohort: {
                        "min": min(values),
                        "max": max(values),
                        "range": max(values) - min(values),
                    }
                    for cohort, values in sorted(fold_thresholds.items())
                },
                "macro_ba_bootstrap": _stratified_bootstrap_macro_ba(cohorts, labels, predictions),
            }
    agreement_groups = _by_cohort(cohorts, labels, *(correct[model] for model in MODEL_IDS))
    order = {model: position for position, model in enumerate(MODEL_IDS)}
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "split": "dev",
        "partition": "DEV-A cross-fitted",
        "experiment": "error-analysis-v1",
        "nature": "diagnostic; not confirmatory; selects or tunes nothing",
        "source_run_id": cache["source_run_id"],
        "manifest_sha256": cache["manifest_sha256"],
        "record_count": cache["record_count"],
        "dev_a_count": len(ids),
        "split_mapping_sha256": table["split_sha256"],
        "operating_point": "Calibration V2 Layer 1: per-cohort thresholds, 5-fold cross-fit",
        "min_cell": MIN_CELL,
        "models": per_model,
        "reference_model": REFERENCE_MODEL,
        "reference_model_detail": reference_detail,
        "agreement_overall": _agreement(labels, {model: correct[model] for model in MODEL_IDS}),
        "agreement_by_cohort": {
            cohort: _agreement(
                [r[0] for r in rows],
                {model: [r[1 + order[model]] for r in rows] for model in MODEL_IDS},
            )
            for cohort, rows in sorted(agreement_groups.items())
        },
        "instance_level_output_published": False,
    }
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    return report
