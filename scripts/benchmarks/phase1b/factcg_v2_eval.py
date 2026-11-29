#!/usr/bin/env python3
"""FactCG v2 candidate rules on DEV-A, aggregate-only.

Preregistration: docs/benchmarks/PREREG-FACTCG-V2-INFERENCE.md.

Inputs, all decrypted only inside the protected job: the per-window FactCG scores written by
``factcg_v2`` for every DEV record, the separately encrypted gold-label cache of the same
run and, as a correctness check, the official FactCG scores of the baseline full run.

Every candidate is a fixed function of the stored window scores, decided before any
result was seen. Each is evaluated exactly like Calibration V2 Layer 1 (DEV-A,
per-cohort thresholds, 5-fold cross-fit) and compared with the control (official
chunking, max over windows) by a paired, cohort-stratified bootstrap. DEV-B and TEST are
not read. The decision rule only nominates a candidate for a later, separately
authorized single confirmation on DEV-B.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b.calibration import calibrate_by_cohort  # noqa: E402
from scripts.benchmarks.phase1b.calibration_v2 import crossfit_folds, split_dev_a_b  # noqa: E402
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS  # noqa: E402
from scripts.benchmarks.phase1b.common import (  # noqa: E402
    atomic_write_bytes,
    canonical_json,
    sha256_bytes,
)
from scripts.benchmarks.phase1b.error_analysis import (  # noqa: E402
    MIN_CELL,
    crossfit_predictions,
)

SCHEMA_VERSION = "phase1b-factcg-v2-eval-v1"
PREREGISTRATION = Path("docs/benchmarks/PREREG-FACTCG-V2-INFERENCE.md")
APPROVAL_LINE = "**Estado:** APROVADO pelo mantenedor"
CONTROL = "C0"
EPS = 1e-6
BOOTSTRAP_REPLICATES = 10000
# Bonferroni: family-wise 5% over the comparisons of every candidate with the control.
FAMILY_ALPHA = 0.05
BOOTSTRAP_SEED = 20261129
MIN_GAIN = 0.005
MAX_COHORT_DROP = 0.03
TIE_BAND = 0.002
CONTROL_TOLERANCE = 1e-4


def _logit(p: float) -> float:
    p = min(max(p, EPS), 1 - EPS)
    return math.log(p / (1 - p))


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def _top2_mean(values: Sequence[float]) -> float:
    best = sorted(values, reverse=True)[:2]
    return sum(best) / len(best)


def _split_min(record: Mapping[str, Any], windowing: str) -> float:
    variant = record["variants"][windowing]
    if not variant["subclaims"]:
        return max(variant["claim"])
    return min(max(scores) for scores in variant["subclaims"])


def _maxes(record: Mapping[str, Any]) -> tuple[float, float, float]:
    v = record["variants"]
    return max(v["w550-o0"]["claim"]), max(v["w300-o1"]["claim"]), max(v["w150-o1"]["claim"])


# Fixed before results; costs are relative model passes, used only to break ties.
CANDIDATES: dict[str, dict[str, Any]] = {
    "C0": {"rule": "official windows (550 words), max", "cost": 1.0, "fn": lambda r: _maxes(r)[0]},
    "C1": {
        "rule": "300-word windows, 1-sentence overlap, max",
        "cost": 1.3,
        "fn": lambda r: _maxes(r)[1],
    },
    "C2": {
        "rule": "150-word windows, 1-sentence overlap, max",
        "cost": 1.6,
        "fn": lambda r: _maxes(r)[2],
    },
    "C3": {
        "rule": "official windows, mean of the two best windows",
        "cost": 1.0,
        "fn": lambda r: _top2_mean(r["variants"]["w550-o0"]["claim"]),
    },
    "C4": {
        "rule": "two best 150-word windows read together",
        "cost": 1.8,
        "fn": lambda r: r["top2_w150"],
    },
    "C5": {
        "rule": "mean probability of C0, C1, C2",
        "cost": 3.9,
        "fn": lambda r: sum(_maxes(r)) / 3,
    },
    "C6": {
        "rule": "mean logit of C0, C1, C2",
        "cost": 3.9,
        "fn": lambda r: _sigmoid(sum(_logit(x) for x in _maxes(r)) / 3),
    },
    "C7": {
        "rule": "multi-sentence claims: min over sentences of official max",
        "cost": 1.2,
        "fn": lambda r: _split_min(r, "w550-o0"),
    },
    "C8": {
        "rule": "max of C0 and C4",
        "cost": 2.8,
        "fn": lambda r: max(_maxes(r)[0], r["top2_w150"]),
    },
    "C9": {
        "rule": "mean logit of C0, C1, C2, C4",
        "cost": 5.7,
        "fn": lambda r: _sigmoid((sum(_logit(x) for x in _maxes(r)) + _logit(r["top2_w150"])) / 4),
    },
    "C10": {
        "rule": "1,000-word windows, max",
        "cost": 1.0,
        "fn": lambda r: max(r["variants"]["w1000-o0"]["claim"]),
    },
    "C11": {
        "rule": "eight sentences sharing most content words with the claim (lexical retrieval)",
        "cost": 0.3,
        "fn": lambda r: r["retrieval"],
    },
    "C12": {
        "rule": "max of C0 and C11",
        "cost": 1.3,
        "fn": lambda r: max(_maxes(r)[0], r["retrieval"]),
    },
    "C13": {
        "rule": "official windows, max, claim without citation markers",
        "cost": 1.1,
        "fn": lambda r: _normalized_max(r),
    },
    "C14": {
        "rule": "cross-fitted logistic combination of the FactCG readings (nested, L2 = 1)",
        "cost": 6.6,
        "fn": None,
        "stacked": True,
    },
    # Consensus against false positives: supported only if both the official windows and
    # the 1,000-word windows support the claim. Threshold rule: identical to every other
    # candidate (Calibration V2 Layer 1: per-cohort threshold maximizing balanced
    # accuracy on the four training folds, ties to the lower threshold, applied to the
    # held-out fold; same five folds). Fixed before any DEV result.
    "C15": {
        "rule": "consensus: min of C0 (550-word max) and C10 (1,000-word max)",
        "cost": 2.0,
        "fn": lambda r: min(_maxes(r)[0], max(r["variants"]["w1000-o0"]["claim"])),
    },
}


def _normalized_max(record: Mapping[str, Any]) -> float:
    scores = record.get("normalized_w550")
    return max(scores) if scores else _maxes(record)[0]


STACK_FEATURES: tuple[str, ...] = ("C0", "C1", "C2", "C3", "C4", "C7", "C10", "C11", "C13")
STACK_L2 = 1.0
SHRINK_PSEUDO_COUNT = 500


def _fit_logistic(x: Any, y: Any) -> Any:
    """L2-regularized logistic regression by Newton steps (intercept not penalized)."""
    import numpy as np

    design = np.hstack([np.ones((x.shape[0], 1)), x])
    weights = np.zeros(design.shape[1])
    penalty = np.eye(design.shape[1]) * STACK_L2
    penalty[0, 0] = 0.0
    for _ in range(50):
        p = 1 / (1 + np.exp(-(design @ weights)))
        gradient = design.T @ (p - y) + penalty @ weights
        hessian = (design * (p * (1 - p))[:, None]).T @ design + penalty
        step = np.linalg.solve(hessian, gradient)
        weights -= step
        if float(np.max(np.abs(step))) < 1e-8:
            break
    return weights


def _predict_logistic(weights: Any, x: Any) -> Any:
    import numpy as np

    return 1 / (1 + np.exp(-(weights[0] + x @ weights[1:])))


def stacked_crossfit(
    ids: Sequence[str],
    cohorts: Sequence[str],
    labels: Sequence[int],
    features: Any,
) -> tuple[list[float], list[int]]:
    """Nested cross-fit: each fold is scored by a model and thresholds that never saw it."""
    import numpy as np

    folds, limitations = crossfit_folds(ids, cohorts, labels)
    if limitations:
        raise ValueError("cross-fitting strata below five cases")
    fold_of = np.array([folds[i] for i in ids])
    y = np.array(labels, dtype=float)
    scores = np.zeros(len(ids))
    predictions = np.zeros(len(ids), dtype=int)
    for outer in sorted(set(folds.values())):
        train = np.where(fold_of != outer)[0]
        test = np.where(fold_of == outer)[0]
        weights = _fit_logistic(features[train], y[train])
        scores[test] = _predict_logistic(weights, features[test])
        inner_scores = np.zeros(len(ids))
        for inner in sorted(set(folds.values()) - {outer}):
            fit_on = train[fold_of[train] != inner]
            held = train[fold_of[train] == inner]
            inner_weights = _fit_logistic(features[fit_on], y[fit_on])
            inner_scores[held] = _predict_logistic(inner_weights, features[held])
        thresholds = calibrate_by_cohort(
            [float(inner_scores[i]) for i in train],
            [labels[i] for i in train],
            [cohorts[i] for i in train],
        )
        for i in test:
            predictions[i] = int(scores[i] > thresholds[cohorts[i]])
    return [float(v) for v in scores], [int(v) for v in predictions]


def shrunk_threshold_crossfit(
    ids: Sequence[str], cohorts: Sequence[str], labels: Sequence[int], scores: Sequence[float]
) -> list[int]:
    """Analysis T: per-cohort thresholds pulled toward the pooled one by cohort size."""
    folds, limitations = crossfit_folds(ids, cohorts, labels)
    if limitations:
        raise ValueError("cross-fitting strata below five cases")
    predictions = [0] * len(ids)
    for fold in sorted(set(folds.values())):
        train = [i for i, record_id in enumerate(ids) if folds[record_id] != fold]
        per_cohort = calibrate_by_cohort(
            [scores[i] for i in train], [labels[i] for i in train], [cohorts[i] for i in train]
        )
        pooled = calibrate_by_cohort(
            [scores[i] for i in train], [labels[i] for i in train], ["ALL"] * len(train)
        )["ALL"]
        counts: dict[str, int] = {}
        for i in train:
            counts[cohorts[i]] = counts.get(cohorts[i], 0) + 1
        for i, record_id in enumerate(ids):
            if folds[record_id] != fold:
                continue
            weight = counts[cohorts[i]] / (counts[cohorts[i]] + SHRINK_PSEUDO_COUNT)
            threshold = weight * per_cohort[cohorts[i]] + (1 - weight) * pooled
            predictions[i] = int(scores[i] > threshold)
    return predictions


def _auroc(labels: Sequence[int], scores: Sequence[float]) -> float | None:
    pairs = sorted(zip(scores, labels, strict=True))
    positives = sum(labels)
    negatives = len(labels) - positives
    if not positives or not negatives:
        return None
    rank_sum, index = 0.0, 0
    while index < len(pairs):
        end = index
        while end + 1 < len(pairs) and pairs[end + 1][0] == pairs[index][0]:
            end += 1
        average_rank = (index + end) / 2 + 1
        rank_sum += average_rank * sum(label for _, label in pairs[index : end + 1])
        index = end + 1
    return (rank_sum - positives * (positives + 1) / 2) / (positives * negatives)


def _cohort_ba(
    cohort_index: Mapping[str, Any], labels: Any, predictions: Any, sample: Any = None
) -> dict[str, float]:
    import numpy as np

    result = {}
    for cohort, indices in cohort_index.items():
        idx = indices if sample is None else indices[sample[cohort]]
        y, p = labels[idx], predictions[idx]
        tpr = float(np.mean(p[y == 1])) if np.any(y == 1) else float("nan")
        tnr = float(np.mean(1 - p[y == 0])) if np.any(y == 0) else float("nan")
        result[cohort] = (tpr + tnr) / 2
    return result


def _errors_by_cohort(
    cohort_index: Mapping[str, Any], labels: Any, predictions: Any
) -> dict[str, dict[str, Any]]:
    """False positives and false negatives per cohort; small counts suppressed."""
    import numpy as np

    out = {}
    for cohort, indices in cohort_index.items():
        y, p = labels[indices], predictions[indices]
        negatives, positives = int(np.sum(y == 0)), int(np.sum(y == 1))
        fp = int(np.sum((y == 0) & (p == 1)))
        fn = int(np.sum((y == 1) & (p == 0)))
        out[cohort] = {
            "not_supported": negatives,
            "supported": positives,
            "false_positive": fp if fp >= MIN_CELL else f"<{MIN_CELL}",
            "false_negative": fn if fn >= MIN_CELL else f"<{MIN_CELL}",
            "false_positive_rate": fp / negatives if negatives >= MIN_CELL else None,
            "false_negative_rate": fn / positives if positives >= MIN_CELL else None,
        }
    return out


def evaluate(
    records: Sequence[Mapping[str, Any]],
    gold: Mapping[str, int],
    official: Mapping[str, float] | None,
) -> dict[str, Any]:
    import numpy as np

    by_id = {record["record_id"]: record for record in records}
    if set(by_id) != set(gold):
        raise ValueError("v2 records and gold labels must cover the same DEV records")
    all_ids = sorted(by_id)
    cohorts_all = [by_id[i]["cohort"] for i in all_ids]
    if set(cohorts_all) != set(COHORTS):
        raise ValueError("the 11 preregistered cohorts are required")
    split, split_sha256 = split_dev_a_b(all_ids, cohorts_all)
    ids = [i for i in all_ids if split[i] == "DEV-A"]
    cohorts = [by_id[i]["cohort"] for i in ids]
    labels = [gold[i] for i in ids]

    control_check: dict[str, Any] = {"available": official is not None}
    if official is not None:
        if set(official) != set(gold):
            raise ValueError("official FactCG scores must cover the same DEV records")
        diffs = [abs(CANDIDATES[CONTROL]["fn"](by_id[i]) - official[i]) for i in all_ids]
        control_check |= {
            "max_abs_diff": max(diffs),
            "tolerance": CONTROL_TOLERANCE,
            "matches_official": max(diffs) <= CONTROL_TOLERANCE,
        }
        if not control_check["matches_official"]:
            raise SystemExit("control does not reproduce the official FactCG scores")

    y = np.array(labels)
    cohort_index = {
        cohort: np.array([k for k, c in enumerate(cohorts) if c == cohort]) for cohort in COHORTS
    }
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    samples = [
        {c: rng.integers(0, len(ix), len(ix)) for c, ix in cohort_index.items()}
        for _ in range(BOOTSTRAP_REPLICATES)
    ]

    predictions: dict[str, Any] = {}
    results: dict[str, Any] = {}
    candidate_scores: dict[str, list[float]] = {}
    for name, spec in CANDIDATES.items():
        if spec.get("stacked"):
            features = np.array(
                [[_logit(candidate_scores[f][k]) for f in STACK_FEATURES] for k in range(len(ids))]
            )
            scores, preds = stacked_crossfit(ids, cohorts, labels, features)
        else:
            scores = [spec["fn"](by_id[i]) for i in ids]
            preds, _, _ = crossfit_predictions(ids, cohorts, labels, scores)
        candidate_scores[name] = scores
        predictions[name] = np.array(preds)
        per_cohort = _cohort_ba(cohort_index, y, predictions[name])
        negatives, positives = int(np.sum(y == 0)), int(np.sum(y == 1))
        fp = int(np.sum((y == 0) & (predictions[name] == 1)))
        fn = int(np.sum((y == 1) & (predictions[name] == 0)))
        results[name] = {
            "rule": spec["rule"],
            "relative_cost": spec["cost"],
            "macro_ba": float(np.mean(list(per_cohort.values()))),
            "ba_by_cohort": per_cohort,
            "errors_by_cohort": _errors_by_cohort(cohort_index, y, predictions[name]),
            "auroc_all_cases": _auroc(labels, scores),
            "false_positive_rate": fp / negatives,
            "false_negative_rate": fn / positives,
        }

    control_cohort = results[CONTROL]["ba_by_cohort"]
    comparisons = len(CANDIDATES) - 1
    adjusted_alpha = FAMILY_ALPHA / comparisons
    control_macro = [
        float(np.mean(list(_cohort_ba(cohort_index, y, predictions[CONTROL], s).values())))
        for s in samples
    ]
    for name, result in results.items():
        if name == CONTROL:
            continue
        deltas = []
        for sample, base in zip(samples, control_macro, strict=True):
            a = _cohort_ba(cohort_index, y, predictions[name], sample)
            deltas.append(float(np.mean(list(a.values()))) - base)
        deltas.sort()
        drops = {c: result["ba_by_cohort"][c] - control_cohort[c] for c in COHORTS}
        result["paired_vs_control"] = {
            "delta_macro_ba": result["macro_ba"] - results[CONTROL]["macro_ba"],
            "ci95": [
                deltas[int(0.025 * BOOTSTRAP_REPLICATES)],
                deltas[int(0.975 * BOOTSTRAP_REPLICATES) - 1],
            ],
            "ci_bonferroni": [
                deltas[int(adjusted_alpha / 2 * BOOTSTRAP_REPLICATES)],
                deltas[int((1 - adjusted_alpha / 2) * BOOTSTRAP_REPLICATES) - 1],
            ],
            "worst_cohort_change": min(drops.values()),
            "cohort_changes": drops,
        }
        result["qualifies"] = (
            result["paired_vs_control"]["delta_macro_ba"] >= MIN_GAIN
            and result["paired_vs_control"]["ci_bonferroni"][0] > 0
            and result["paired_vs_control"]["worst_cohort_change"] >= -MAX_COHORT_DROP
        )

    qualifying = [n for n, r in results.items() if r.get("qualifies")]
    nominated = None
    if qualifying:
        best = max(results[n]["macro_ba"] for n in qualifying)
        tied = [n for n in qualifying if best - results[n]["macro_ba"] < TIE_BAND]
        nominated = min(tied, key=lambda n: (results[n]["relative_cost"], n))
    threshold_analysis = {}
    best_overall = max(results, key=lambda n: results[n]["macro_ba"])
    for name in sorted({CONTROL, best_overall}):
        shrunk = np.array(shrunk_threshold_crossfit(ids, cohorts, labels, candidate_scores[name]))
        per_cohort = _cohort_ba(cohort_index, y, shrunk)
        threshold_analysis[name] = {
            "per_cohort_thresholds_macro_ba": results[name]["macro_ba"],
            "shrunk_thresholds_macro_ba": float(np.mean(list(per_cohort.values()))),
            "shrunk_ba_by_cohort": per_cohort,
        }
    report = {
        "schema_version": SCHEMA_VERSION,
        "split": "dev",
        "partition": "DEV-A cross-fitted",
        "nature": "exploratory selection on DEV-A; confirmation requires one DEV-B run",
        "dev_a_count": len(ids),
        "split_mapping_sha256": split_sha256,
        "control": CONTROL,
        "control_check": control_check,
        "decision_rule": {
            "min_gain": MIN_GAIN,
            "ci_lower_above_zero": "Bonferroni-adjusted interval",
            "family_alpha": FAMILY_ALPHA,
            "comparisons": len(CANDIDATES) - 1,
            "adjusted_interval_level": 1 - FAMILY_ALPHA / (len(CANDIDATES) - 1),
            "max_cohort_drop": MAX_COHORT_DROP,
            "tie_band": TIE_BAND,
            "tie_break": "lower relative cost, then name",
            "bootstrap": {"replicates": BOOTSTRAP_REPLICATES, "seed": BOOTSTRAP_SEED},
        },
        "candidates": results,
        "qualifying": qualifying,
        "nominated_for_dev_b": nominated,
        "threshold_policy_analysis": {
            "nature": "analysis T: reported only; never used to nominate",
            "rule": "weight n_c/(n_c+500) on the cohort threshold, the rest on the pooled one",
            "results": threshold_analysis,
        },
        "instance_level_output_published": False,
    }
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    return report


def _require_approved_preregistration() -> None:
    text = (ROOT / PREREGISTRATION).read_text(encoding="utf-8")
    if APPROVAL_LINE not in text:
        raise SystemExit("preregistration is not approved by the maintainer; refusing to run")


def main() -> None:
    from scripts.benchmarks.phase1b.encrypt_artifact import decode_key, decrypt_bytes
    from scripts.benchmarks.phase1b.score_cache import (
        decrypt_gold_label_cache,
        decrypt_score_cache,
    )

    parser = argparse.ArgumentParser()
    parser.add_argument("--encrypted-dir", required=True, type=Path)
    parser.add_argument("--gold-labels", required=True, type=Path)
    parser.add_argument("--official-score-cache", type=Path)
    parser.add_argument("--expected-parts", required=True, type=int)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    _require_approved_preregistration()

    score_key = decode_key()
    gold_key = decode_key(os.environ["PHASE1B_GOLD_LABEL_ENCRYPTION_KEY"])
    if score_key == gold_key:
        raise ValueError("gold-label and prediction encryption keys must be distinct")
    paths = sorted(args.encrypted_dir.glob("*.json"))
    if len(paths) != args.expected_parts:
        raise ValueError(f"expected {args.expected_parts} encrypted parts, found {len(paths)}")
    records: list[dict[str, Any]] = []
    for path in paths:
        package = json.loads(decrypt_bytes(json.loads(path.read_text()), key=score_key))
        if package.get("schema_version") != "phase1b-factcg-v2-private-v1":
            raise ValueError("unexpected v2 package schema")
        records.extend(package["records"])
    labels = decrypt_gold_label_cache(json.loads(args.gold_labels.read_text()), key=gold_key)
    gold = {row["record_id"]: int(row["gold"] == "SUPPORTED") for row in labels["records"]}
    official = None
    if args.official_score_cache:
        cache = decrypt_score_cache(
            json.loads(args.official_score_cache.read_text()), key=score_key
        )
        official = {
            row["record_id"]: float(row["score"]) for row in cache["models"]["factcg"]["records"]
        }
    report = evaluate(records, gold, official)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(args.output, canonical_json(report) + b"\n")
    print(
        json.dumps(
            {
                "nominated_for_dev_b": report["nominated_for_dev_b"],
                "control_check": report["control_check"],
                "instance_level_output_published": False,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
