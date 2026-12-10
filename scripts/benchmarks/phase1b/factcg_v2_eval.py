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
authorized single confirmation on DEV-B (``factcg_v2_confirm``), whose thresholds and
coefficients are frozen here, on the whole of DEV-A.

Reported besides the decision metric, never used to decide: accuracy, precision, recall
and F1 of both classes, AUROC, ECE of cross-fitted IVAP probabilities, per-dataset
results with bootstrap intervals, and the measured latency and memory of each reading.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b.calibration import calibrate_by_cohort  # noqa: E402
from scripts.benchmarks.phase1b.calibration_v2 import crossfit_folds, split_dev_a_b  # noqa: E402
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS  # noqa: E402
from scripts.benchmarks.phase1b.calibration_v2.prob_metrics import (  # noqa: E402
    probabilistic_metrics,
)
from scripts.benchmarks.phase1b.common import (  # noqa: E402
    atomic_write_bytes,
    canonical_json,
    sha256_bytes,
)
from scripts.benchmarks.phase1b.error_analysis import (  # noqa: E402
    MIN_CELL,
    crossfit_predictions,
)

SCHEMA_VERSION = "phase1b-factcg-v2-eval-v2"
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

# Readings (see factcg_v2.run_records) each candidate needs; used only to report cost.
_W550, _W300, _W150, _W1000 = "w550-o0", "w300-o1", "w150-o1", "w1000-o0"
READINGS: dict[str, tuple[str, ...]] = {
    "C0": (_W550,),
    "C1": (_W300,),
    "C2": (_W150,),
    "C3": (_W550,),
    "C4": (_W150, "top2_w150"),
    "C5": (_W550, _W300, _W150),
    "C6": (_W550, _W300, _W150),
    "C7": (_W550, f"{_W550}+subclaims"),
    "C8": (_W550, _W150, "top2_w150"),
    "C9": (_W550, _W300, _W150, "top2_w150"),
    "C10": (_W1000,),
    "C11": ("retrieval",),
    "C12": (_W550, "retrieval"),
    "C13": (_W550, "normalized_w550"),
    "C14": (
        _W550,
        _W300,
        _W150,
        _W1000,
        f"{_W550}+subclaims",
        "top2_w150",
        "retrieval",
        "normalized_w550",
    ),
    "C15": (_W550, _W1000),
}

# The baseline the control must match: Calibration V2 Layer 1 macro balanced accuracy
# of FactCG on DEV-A in the full DEV run, as reported (percent, two decimals).
BASELINE_SOURCE = "full DEV run 46191173647, Calibration V2 Layer 1, FactCG, DEV-A"
BASELINE_DEV_A_MACRO_BA = 0.7562

METRIC_DEFINITIONS = {
    "macro_ba": "mean over the 11 datasets of balanced accuracy (decision metric)",
    "accuracy": "share of correct decisions (conventional accuracy)",
    "supported": "precision, recall and F1 with SUPPORTED as the positive class",
    "not_supported": "precision, recall and F1 with NOT SUPPORTED as the positive class",
    "auroc": "area under the ROC curve of the raw candidate score (no threshold)",
    "ece_ivap": (
        "adaptive expected calibration error (15 equal-count bins, as Calibration V2) of "
        "cross-fitted IVAP probabilities; raw candidate scores are not probabilities"
    ),
    "false_positive": "NOT SUPPORTED claim accepted; counts below 5 are suppressed",
    "false_negative": "SUPPORTED claim rejected; counts below 5 are suppressed",
    "intervals": (
        "percentile intervals of the paired cohort-stratified bootstrap "
        "(10,000 replicates); per-dataset intervals are descriptive, not decision rules"
    ),
}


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
) -> tuple[list[float], list[int], list[float]]:
    """Nested cross-fit: each fold is scored by a model and thresholds that never saw it.

    Returns the out-of-fold scores, the out-of-fold predictions and the out-of-fold IVAP
    probabilities. The IVAP calibrator of a fold is fitted, like its thresholds, on the
    inner out-of-fold scores of the other four folds only.
    """
    import numpy as np

    folds, limitations = crossfit_folds(ids, cohorts, labels)
    if limitations:
        raise ValueError("cross-fitting strata below five cases")
    fold_of = np.array([folds[i] for i in ids])
    y = np.array(labels, dtype=float)
    scores = np.zeros(len(ids))
    predictions = np.zeros(len(ids), dtype=int)
    calibrated = np.zeros(len(ids))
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
        calibrated[test] = ivap_fast(inner_scores[train], y[train].astype(int), scores[test])["p"]
    return (
        [float(v) for v in scores],
        [int(v) for v in predictions],
        [float(v) for v in calibrated],
    )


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


def ivap_fast(
    calibration_scores: Sequence[float],
    calibration_labels: Sequence[int],
    query_scores: Sequence[float],
) -> dict[str, Any]:
    """Exact IVAP (same result as ``venn_abers_reference``), without one PAVA per query.

    PAVA only ever merges blocks, so the isotonic fit of the calibration scores plus one
    query keeps the blocks of the prefix fit to its left and of the suffix fit to its
    right; only the block holding the query grows by absorbing adjacent violating
    blocks. Prefix and suffix fits are kept as persistent stacks, so each query costs
    the merges it causes. Ties pool with the calibration score, as in the reference.
    """
    import numpy as np

    scores = np.asarray(calibration_scores, dtype=np.float64)
    labels = np.asarray(calibration_labels, dtype=np.float64)
    queries = np.asarray(query_scores, dtype=np.float64)
    unique, inverse = np.unique(scores, return_inverse=True)
    weights = np.bincount(inverse).astype(np.float64).tolist()
    sums = np.bincount(inverse, weights=labels).astype(np.float64).tolist()
    m = len(unique)

    def stacks(order: Sequence[int], violates: Callable[[float, float], bool]) -> tuple:
        node_w: list[float] = []
        node_s: list[float] = []
        node_prev: list[int] = []
        tops = [-1]
        top = -1
        for k in order:
            w, t = weights[k], sums[k]
            while top >= 0 and violates(node_s[top] / node_w[top], t / w):
                w += node_w[top]
                t += node_s[top]
                top = node_prev[top]
            node_w.append(w)
            node_s.append(t)
            node_prev.append(top)
            top = len(node_w) - 1
            tops.append(top)
        return node_w, node_s, node_prev, tops

    lw, ls, lp, left_tops = stacks(range(m), lambda block, new: block > new)
    rw, rs, rp, right_tops = stacks(range(m - 1, -1, -1), lambda block, new: block < new)

    def right_top(start: int) -> int:  # suffix fit of unique points start..m-1
        return right_tops[m - start]

    def fitted(query: float, pseudo: float) -> float:
        position = int(np.searchsorted(unique, query))
        if position < m and unique[position] == query:
            w, t = weights[position] + 1.0, sums[position] + pseudo
            left, right = left_tops[position], right_top(position + 1)
        else:
            w, t = 1.0, pseudo
            left, right = left_tops[position], right_top(position)
        changed = True
        while changed:
            changed = False
            while left >= 0 and ls[left] / lw[left] > t / w:
                w, t, left, changed = w + lw[left], t + ls[left], lp[left], True
            while right >= 0 and rs[right] / rw[right] < t / w:
                w, t, right, changed = w + rw[right], t + rs[right], rp[right], True
        return t / w

    p0 = np.array([fitted(float(q), 0.0) for q in queries])
    p1 = np.array([fitted(float(q), 1.0) for q in queries])
    return {"p0": p0, "p1": p1, "p": p1 / (1.0 - p0 + p1)}


def ivap_fast_crossfit(
    scores: Sequence[float], labels: Sequence[int], folds: Sequence[int]
) -> list[float]:
    """Out-of-fold IVAP probabilities; each fold is calibrated on the other folds only."""
    import numpy as np

    s, y, f = np.asarray(scores, dtype=float), np.asarray(labels), np.asarray(folds)
    out = np.full(len(s), np.nan)
    for fold in np.unique(f):
        held = f == fold
        out[held] = ivap_fast(s[~held], y[~held], s[held])["p"]
    if np.isnan(out).any():
        raise ArithmeticError("IVAP cross-fit did not cover every case")
    return [float(v) for v in out]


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


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _f1(precision: float | None, recall: float | None) -> float | None:
    if precision is None or recall is None:
        return None
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def classification_metrics(labels: Any, predictions: Any) -> dict[str, Any]:
    """Accuracy, balanced accuracy and precision, recall and F1 of both classes.

    "supported" treats SUPPORTED as the positive class; "not_supported" treats NOT
    SUPPORTED (the hallucination) as the positive class.
    """
    import numpy as np

    y, p = np.asarray(labels), np.asarray(predictions)
    tp = int(np.sum((y == 1) & (p == 1)))
    tn = int(np.sum((y == 0) & (p == 0)))
    fp = int(np.sum((y == 0) & (p == 1)))
    fn = int(np.sum((y == 1) & (p == 0)))
    out: dict[str, Any] = {"n": int(len(y)), "accuracy": _ratio(tp + tn, len(y))}
    for name, hit, false_alarm, miss in (
        ("supported", tp, fp, fn),
        ("not_supported", tn, fn, fp),
    ):
        precision = _ratio(hit, hit + false_alarm)
        recall = _ratio(hit, hit + miss)
        out[name] = {"precision": precision, "recall": recall, "f1": _f1(precision, recall)}
    recalls = [out["supported"]["recall"], out["not_supported"]["recall"]]
    out["balanced_accuracy"] = None if None in recalls else (recalls[0] + recalls[1]) / 2
    f1s = [out["supported"]["f1"], out["not_supported"]["f1"]]
    out["macro_f1"] = None if None in f1s else (f1s[0] + f1s[1]) / 2
    return out


def probability_metrics(probabilities: Sequence[float], labels: Sequence[int]) -> dict[str, Any]:
    """ECE (adaptive, 15 bins, as Calibration V2), Brier, log-loss and AUPRC; no bins."""
    metrics = probabilistic_metrics(probabilities, labels)
    keys = ("ece", "brier_score", "log_loss", "auprc", "auroc", "ece_bins_empty")
    return {key: metrics[key] for key in keys}


def _mean_defined(values: Sequence[float | None]) -> float | None:
    defined = [v for v in values if v is not None and not math.isnan(v)]
    return sum(defined) / len(defined) if len(defined) == len(values) else None


def _interval(values: Any, alpha: float) -> list[float]:
    """Percentile interval of bootstrap replicates (same index rule for every interval)."""
    import numpy as np

    ordered = np.sort(np.asarray(values, dtype=float))
    n = len(ordered)
    return [float(ordered[int(alpha / 2 * n)]), float(ordered[int((1 - alpha / 2) * n) - 1])]


def stratified_bootstrap(
    cohort_index: Mapping[str, Any], labels: Any, prediction_matrix: Any, replicates: int, seed: int
) -> tuple[Any, Any]:
    """Balanced accuracy and accuracy per replicate, candidate and cohort.

    Every candidate is evaluated on the same cohort-stratified resamples (paired). The
    random stream is drawn replicate by replicate and cohort by cohort in ``COHORTS``
    order.
    """
    import numpy as np

    ba = np.empty((replicates, prediction_matrix.shape[0], len(cohort_index)))
    accuracy = np.empty_like(ba)
    rng = np.random.default_rng(seed)
    for r in range(replicates):
        for c, indices in enumerate(cohort_index.values()):
            idx = indices[rng.integers(0, len(indices), len(indices))]
            y = labels[idx]
            p = prediction_matrix[:, idx]
            positive = y == 1
            tpr = p[:, positive].mean(axis=1) if positive.any() else np.nan
            tnr = 1 - p[:, ~positive].mean(axis=1) if (~positive).any() else np.nan
            ba[r, :, c] = (tpr + tnr) / 2
            accuracy[r, :, c] = (p == y).mean(axis=1)
    return ba, accuracy


def _stack_matrix(by_id: Mapping[str, Mapping[str, Any]], ids: Sequence[str]) -> Any:
    import numpy as np

    return np.array([[_logit(CANDIDATES[f]["fn"](by_id[i])) for f in STACK_FEATURES] for i in ids])


def candidate_scores_for(
    name: str, by_id: Mapping[str, Mapping[str, Any]], ids: Sequence[str], frozen: Any = None
) -> list[float]:
    """Raw candidate scores; the stacked candidate needs its frozen weights."""
    if CANDIDATES[name].get("stacked"):
        import numpy as np

        weights = np.asarray(frozen["stack_weights"], dtype=float)
        return [float(v) for v in _predict_logistic(weights, _stack_matrix(by_id, ids))]
    return [float(CANDIDATES[name]["fn"](by_id[i])) for i in ids]


def freeze_candidate(
    name: str,
    by_id: Mapping[str, Mapping[str, Any]],
    ids: Sequence[str],
    cohorts: Sequence[str],
    labels: Sequence[int],
    out_of_fold_scores: Sequence[float],
) -> dict[str, Any]:
    """Every parameter the DEV-B confirmation applies, fitted once on the whole of DEV-A.

    Thresholds: Calibration V2 Layer 1 rule on all DEV-A cases. For the stacked
    candidate the coefficients are fitted on all DEV-A cases and the thresholds on its
    nested out-of-fold DEV-A scores (the score distribution of unseen cases).
    """
    import numpy as np

    frozen: dict[str, Any] = {"candidate": name, "rule": CANDIDATES[name]["rule"]}
    if CANDIDATES[name].get("stacked"):
        weights = _fit_logistic(_stack_matrix(by_id, ids), np.array(labels, dtype=float))
        frozen["stack_features"] = list(STACK_FEATURES)
        frozen["stack_l2"] = STACK_L2
        frozen["stack_weights"] = [float(w) for w in weights]
        threshold_scores = list(out_of_fold_scores)
        frozen["threshold_scores"] = "nested out-of-fold DEV-A scores"
    else:
        frozen["stack_weights"] = None
        threshold_scores = candidate_scores_for(name, by_id, ids)
        frozen["threshold_scores"] = "DEV-A scores"
    frozen["thresholds"] = calibrate_by_cohort(threshold_scores, labels, cohorts)
    frozen["ivap_calibration"] = "fitted on the same DEV-A scores and gold labels"
    return frozen


def calibration_scores_for(
    frozen: Mapping[str, Any],
    by_id: Mapping[str, Mapping[str, Any]],
    ids: Sequence[str],
    cohorts: Sequence[str],
    labels: Sequence[int],
) -> list[float]:
    """The DEV-A scores the frozen thresholds and the IVAP calibrator are fitted on."""
    if CANDIDATES[frozen["candidate"]].get("stacked"):
        scores, _, _ = stacked_crossfit(ids, cohorts, labels, _stack_matrix(by_id, ids))
        return scores
    return candidate_scores_for(frozen["candidate"], by_id, ids)


def latency_and_memory(cost_packages: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Measured cost per reading and per candidate (all DEV cases; no labels involved)."""
    from scripts.benchmarks.phase1b.factcg_v2 import merge_costs

    readings: dict[str, dict[str, Any]] = {}
    for package in cost_packages:
        merge_costs(readings, package["reading_costs"])
    cases = sum(int(package["case_count"]) for package in cost_packages)

    def peak(field: str) -> float | None:
        values = [package.get(field) for package in cost_packages]
        defined = [v for v in values if v is not None]
        return max(defined) if defined else None

    per_reading = {
        name: {
            "pairs": row["pairs"],
            "pairs_per_case": row["pairs"] / cases,
            "model_ms_per_case": 1000 * row["model_seconds"] / cases,
            "input_tokens_per_pair": row["input_tokens_total"] / row["pairs"],
            "input_tokens_max": row["input_tokens_max"],
            "peak_rss_mb": row["peak_rss_mb"],
        }
        for name, row in sorted(readings.items())
    }
    control_seconds = sum(readings[r]["model_seconds"] for r in READINGS[CONTROL] if r in readings)
    per_candidate = {}
    for name, needed in READINGS.items():
        used = [readings[r] for r in needed if r in readings]
        seconds = sum(row["model_seconds"] for row in used)
        peaks = [row["peak_rss_mb"] for row in used if row["peak_rss_mb"] is not None]
        per_candidate[name] = {
            "readings": list(needed),
            "model_ms_per_case": 1000 * seconds / cases,
            "pairs_per_case": sum(row["pairs"] for row in used) / cases,
            "measured_cost_relative_to_control": seconds / control_seconds
            if control_seconds
            else None,
            "preregistered_relative_cost": CANDIDATES[name]["cost"],
            "peak_rss_mb": max(peaks) if peaks else None,
        }
    return {
        "nature": (
            "measured on the GitHub-hosted CPU runners of the inference jobs, batch size 4, "
            "fp32; a pair's time is its share of its length-sorted batch; peak resident "
            "memory is the largest process resident set after a batch holding the reading "
            "and includes the model weights; the preregistered cost alone breaks ties"
        ),
        "cases": cases,
        "parts": len(cost_packages),
        "wall_seconds_total": sum(float(p.get("total_seconds", 0.0)) for p in cost_packages),
        "model_loaded_rss_mb_max": peak("model_loaded_rss_mb"),
        "process_peak_rss_mb_max": peak("peak_rss_mb"),
        "by_reading": per_reading,
        "by_candidate": per_candidate,
    }


def candidate_metrics(
    cohort_index: Mapping[str, Any],
    labels: Any,
    predictions: Any,
    scores: Sequence[float],
    probabilities: Sequence[float],
) -> dict[str, Any]:
    """Every point metric of one candidate on one partition."""
    import numpy as np

    y = np.asarray(labels)
    p = np.asarray(predictions)
    per_cohort = _cohort_ba(cohort_index, y, p)
    by_dataset = {}
    for cohort, indices in cohort_index.items():
        idx = [int(i) for i in indices]
        cohort_labels = [int(y[i]) for i in idx]
        row = classification_metrics(y[indices], p[indices])
        row["auroc"] = _auroc(cohort_labels, [scores[i] for i in idx])
        row["ivap"] = probability_metrics([probabilities[i] for i in idx], cohort_labels)
        by_dataset[cohort] = row
    negatives, positives = int(np.sum(y == 0)), int(np.sum(y == 1))
    fp = int(np.sum((y == 0) & (p == 1)))
    fn = int(np.sum((y == 1) & (p == 0)))
    return {
        "macro_ba": float(np.mean(list(per_cohort.values()))),
        "ba_by_cohort": per_cohort,
        "all_cases": classification_metrics(y, p),
        "by_dataset": by_dataset,
        "macro_by_dataset": {
            "accuracy": _mean_defined([r["accuracy"] for r in by_dataset.values()]),
            "supported_f1": _mean_defined([r["supported"]["f1"] for r in by_dataset.values()]),
            "not_supported_f1": _mean_defined(
                [r["not_supported"]["f1"] for r in by_dataset.values()]
            ),
            "auroc": _mean_defined([r["auroc"] for r in by_dataset.values()]),
            "ece_ivap": _mean_defined([r["ivap"]["ece"] for r in by_dataset.values()]),
        },
        "errors_by_cohort": _errors_by_cohort(cohort_index, y, p),
        "auroc_all_cases": _auroc([int(v) for v in y], list(scores)),
        "ivap_all_cases": probability_metrics(list(probabilities), [int(v) for v in y]),
        "false_positive_rate": fp / negatives,
        "false_negative_rate": fn / positives,
    }


def _bootstrap_intervals(
    names: Sequence[str], ba: Any, accuracy: Any, control_position: int
) -> dict[str, dict[str, Any]]:
    """Per candidate: CI95 of macro BA, per-dataset BA and accuracy, per-dataset deltas."""
    macro = ba.mean(axis=2)
    out = {}
    for k, name in enumerate(names):
        row: dict[str, Any] = {
            "macro_ba_ci95": _interval(macro[:, k], 0.05),
            "by_dataset_ci95": {
                cohort: {
                    "balanced_accuracy": _interval(ba[:, k, c], 0.05),
                    "accuracy": _interval(accuracy[:, k, c], 0.05),
                }
                for c, cohort in enumerate(COHORTS)
            },
        }
        if k != control_position:
            row["delta_by_dataset_ci95"] = {
                cohort: _interval(ba[:, k, c] - ba[:, control_position, c], 0.05)
                for c, cohort in enumerate(COHORTS)
            }
        out[name] = row
    return out


def _dev_a(
    records: Sequence[Mapping[str, Any]],
    gold: Mapping[str, int],
    official: Mapping[str, float] | None,
) -> tuple[dict[str, Mapping[str, Any]], dict[str, str], str, dict[str, str], dict[str, Any]]:
    """Index the records, split DEV-A/DEV-B and check the control against the official run."""
    by_id = {record["record_id"]: record for record in records}
    if len(by_id) != len(records):
        raise ValueError("a DEV case appears more than once in the v2 records")
    if set(by_id) != set(gold):
        raise ValueError("v2 records and gold labels must cover the same DEV records")
    all_ids = sorted(by_id)
    cohorts_all = [by_id[i]["cohort"] for i in all_ids]
    if set(cohorts_all) != set(COHORTS):
        raise ValueError("the 11 preregistered cohorts are required")
    split, split_sha256 = split_dev_a_b(all_ids, cohorts_all)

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
    return by_id, split, split_sha256, {i: by_id[i]["cohort"] for i in all_ids}, control_check


def _cohort_index(cohorts: Sequence[str]) -> dict[str, Any]:
    import numpy as np

    return {
        cohort: np.array([k for k, c in enumerate(cohorts) if c == cohort]) for cohort in COHORTS
    }


def evaluate(
    records: Sequence[Mapping[str, Any]],
    gold: Mapping[str, int],
    official: Mapping[str, float] | None,
    cost_packages: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    import numpy as np

    by_id, split, split_sha256, _, control_check = _dev_a(records, gold, official)
    ids = [i for i in sorted(by_id) if split[i] == "DEV-A"]
    cohorts = [by_id[i]["cohort"] for i in ids]
    labels = [gold[i] for i in ids]
    folds, limitations = crossfit_folds(ids, cohorts, labels)
    if limitations:
        raise ValueError("cross-fitting strata below five cases")
    fold_list = [folds[i] for i in ids]

    y = np.array(labels)
    cohort_index = _cohort_index(cohorts)

    predictions: dict[str, Any] = {}
    results: dict[str, Any] = {}
    candidate_scores: dict[str, list[float]] = {}
    for name, spec in CANDIDATES.items():
        if spec.get("stacked"):
            scores, preds, probabilities = stacked_crossfit(
                ids, cohorts, labels, _stack_matrix(by_id, ids)
            )
        else:
            scores = candidate_scores_for(name, by_id, ids)
            preds, _, _ = crossfit_predictions(ids, cohorts, labels, scores)
            probabilities = ivap_fast_crossfit(scores, labels, fold_list)
        candidate_scores[name] = scores
        predictions[name] = np.array(preds)
        results[name] = {"rule": spec["rule"], "relative_cost": spec["cost"]} | candidate_metrics(
            cohort_index, y, predictions[name], scores, probabilities
        )

    names = list(CANDIDATES)
    control_position = names.index(CONTROL)
    ba, accuracy = stratified_bootstrap(
        cohort_index,
        y,
        np.array([predictions[n] for n in names]),
        BOOTSTRAP_REPLICATES,
        BOOTSTRAP_SEED,
    )
    intervals = _bootstrap_intervals(names, ba, accuracy, control_position)
    macro = ba.mean(axis=2)
    control_cohort = results[CONTROL]["ba_by_cohort"]
    comparisons = len(CANDIDATES) - 1
    adjusted_alpha = FAMILY_ALPHA / comparisons
    for k, name in enumerate(names):
        result = results[name]
        result["intervals"] = intervals[name]
        if name == CONTROL:
            continue
        deltas = macro[:, k] - macro[:, control_position]
        drops = {c: result["ba_by_cohort"][c] - control_cohort[c] for c in COHORTS}
        result["paired_vs_control"] = {
            "delta_macro_ba": result["macro_ba"] - results[CONTROL]["macro_ba"],
            "ci95": _interval(deltas, 0.05),
            "ci_bonferroni": _interval(deltas, adjusted_alpha),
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

    frozen = None
    if nominated is not None:
        frozen = {
            name: freeze_candidate(name, by_id, ids, cohorts, labels, candidate_scores[name])
            for name in sorted({CONTROL, nominated})
        }
    control_macro = results[CONTROL]["macro_ba"]
    report = {
        "schema_version": SCHEMA_VERSION,
        "split": "dev",
        "partition": "DEV-A cross-fitted",
        "nature": "exploratory selection on DEV-A; confirmation requires one DEV-B run",
        "dev_a_count": len(ids),
        "split_mapping_sha256": split_sha256,
        "control": CONTROL,
        "control_check": control_check,
        "baseline_reference": {
            "source": BASELINE_SOURCE,
            "reported_macro_ba": BASELINE_DEV_A_MACRO_BA,
            "control_macro_ba": control_macro,
            "abs_diff": abs(control_macro - BASELINE_DEV_A_MACRO_BA),
            "within_reported_rounding": abs(control_macro - BASELINE_DEV_A_MACRO_BA) <= 5e-5,
        },
        "decision_rule": {
            "min_gain": MIN_GAIN,
            "ci_lower_above_zero": "Bonferroni-adjusted interval",
            "family_alpha": FAMILY_ALPHA,
            "comparisons": comparisons,
            "adjusted_interval_level": 1 - adjusted_alpha,
            "max_cohort_drop": MAX_COHORT_DROP,
            "tie_band": TIE_BAND,
            "tie_break": "lower relative cost, then name",
            "bootstrap": {"replicates": BOOTSTRAP_REPLICATES, "seed": BOOTSTRAP_SEED},
        },
        "metric_definitions": METRIC_DEFINITIONS,
        "candidates": results,
        "qualifying": qualifying,
        "nominated_for_dev_b": nominated,
        "frozen_for_dev_b": frozen,
        "frozen_for_dev_b_sha256": sha256_bytes(canonical_json(frozen)) if frozen else None,
        "threshold_policy_analysis": {
            "nature": "analysis T: reported only; never used to nominate",
            "rule": "weight n_c/(n_c+500) on the cohort threshold, the rest on the pooled one",
            "results": threshold_analysis,
        },
        "latency_and_memory": latency_and_memory(cost_packages) if cost_packages else None,
        "instance_level_output_published": False,
    }
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    return report


def preregistration_approved(text: str) -> bool:
    """Accept one explicit dated approval outside Markdown code, quotes and HTML comments."""
    from datetime import date
    import re

    status_lines: list[str] = []
    fence_char: str | None = None
    fence_length = 0
    in_html_comment = False

    for raw_line in text.splitlines():
        # Fenced code blocks: only the same marker, at least the opening length,
        # with no non-whitespace suffix, can close the fence.
        if fence_char is not None:
            closing = re.match(r"^ {0,3}(`+|~+)[ \t]*$", raw_line)
            if closing:
                marker = closing.group(1)
                if marker[0] == fence_char and len(marker) >= fence_length:
                    fence_char = None
                    fence_length = 0
            continue

        opening = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", raw_line)
        if opening:
            marker, info = opening.groups()
            if marker[0] != "`" or "`" not in info:
                fence_char = marker[0]
                fence_length = len(marker)
                continue

        # Indented code is ignored before whitespace normalization. Expand tabs
        # to CommonMark's four-column tab stops; ambiguous indentation fails closed.
        indentation = 0
        for character in raw_line:
            if character == " ":
                indentation += 1
            elif character == "\t":
                indentation += 4 - (indentation % 4)
            else:
                break
        if indentation >= 4:
            continue

        # Remove HTML comments while retaining visible text outside them.
        visible: list[str] = []
        position = 0
        while position < len(raw_line):
            if in_html_comment:
                end = raw_line.find("-->", position)
                if end < 0:
                    position = len(raw_line)
                else:
                    in_html_comment = False
                    position = end + 3
                continue
            start = raw_line.find("<!--", position)
            if start < 0:
                visible.append(raw_line[position:])
                break
            visible.append(raw_line[position:start])
            in_html_comment = True
            position = start + 4

        stripped = "".join(visible).strip()
        if stripped.startswith(">"):
            continue
        # This gate does not attempt to parse raw HTML blocks or autolinks.
        # Reject visible angle-bracket syntax rather than risk reading a status
        # that CommonMark would treat as raw HTML content.
        if "<" in stripped or ">" in stripped:
            return False
        if stripped.startswith("**Estado:**"):
            status_lines.append(stripped)

    # An unclosed fence/comment makes the document ambiguous: fail closed.
    if fence_char is not None or in_html_comment or len(status_lines) != 1:
        return False

    prefix = f"{APPROVAL_LINE} em "
    line = status_lines[0]
    if not line.startswith(prefix) or not line.endswith("."):
        return False
    try:
        date.fromisoformat(line[len(prefix) : -1])
    except ValueError:
        return False
    return True


def _require_approved_preregistration() -> None:
    text = (ROOT / PREREGISTRATION).read_text(encoding="utf-8")
    if not preregistration_approved(text):
        raise SystemExit("preregistration is not approved by the maintainer; refusing to run")


def check_part_coverage(
    packages: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    parts_per_shard: int,
    expected_parts: int,
) -> None:
    """The v2 parts are exactly the declared split of the verified DEV manifest.

    Every manifest shard is split into ``parts_per_shard`` parts, each present once, and
    part ``k`` of a shard holds exactly ``part_of(<manifest cases of the shard>, k, P)``,
    in manifest order. This rules out missing, repeated or swapped parts, any other
    decomposition with the same total (for example 62 x 4 instead of 31 x 8), cases
    outside the manifest and cases counted twice.
    """
    from scripts.benchmarks.phase1b.factcg_v2 import part_of

    body = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if manifest.get("manifest_sha256") != sha256_bytes(canonical_json(body)):
        raise ValueError("DEV manifest digest verification failed")
    shards = {str(shard["shard_id"]): list(shard["record_ids"]) for shard in manifest["shards"]}
    if len(shards) * parts_per_shard != expected_parts:
        raise ValueError(
            f"{len(shards)} manifest shards x {parts_per_shard} parts is not {expected_parts}"
        )
    seen: set[tuple[str, int]] = set()
    for package in packages:
        if int(package["parts"]) != parts_per_shard:
            raise ValueError(f"a v2 part declares {package['parts']} parts per shard")
        if package.get("dataset_revision") != manifest.get("dataset_revision"):
            raise ValueError("a v2 part was produced from another dataset revision")
        shard, part = str(package["shard_id"]), int(package["part"])
        if shard not in shards:
            raise ValueError(f"shard {shard} is not in the DEV manifest")
        if (shard, part) in seen:
            raise ValueError(f"shard {shard} part {part} is present more than once")
        seen.add((shard, part))
        cases = [record["record_id"] for record in package["records"]]
        if cases != part_of(shards[shard], part, parts_per_shard):
            raise ValueError(f"shard {shard} part {part} does not hold its manifest cases")
    missing = len(shards) * parts_per_shard - len(seen)
    if missing:
        raise ValueError(f"{missing} v2 parts are missing")
    ids = [record["record_id"] for package in packages for record in package["records"]]
    if len(ids) != len(set(ids)):
        raise ValueError("a DEV case appears in more than one v2 part")


def load_inputs(
    encrypted_dir: Path,
    gold_labels: Path,
    official_score_cache: Path | None,
    expected_parts: int,
    manifest_path: Path,
    parts_per_shard: int,
) -> tuple[list[dict[str, Any]], dict[str, int], dict[str, float] | None, list[dict[str, Any]]]:
    """Decrypt the v2 parts, the gold labels and the official scores (protected job only)."""
    from scripts.benchmarks.phase1b.encrypt_artifact import decode_key, decrypt_bytes
    from scripts.benchmarks.phase1b.score_cache import (
        decrypt_gold_label_cache,
        decrypt_score_cache,
    )

    score_key = decode_key()
    gold_key = decode_key(os.environ["PHASE1B_GOLD_LABEL_ENCRYPTION_KEY"])
    if score_key == gold_key:
        raise ValueError("gold-label and prediction encryption keys must be distinct")
    paths = sorted(encrypted_dir.glob("*.json"))
    if len(paths) != expected_parts:
        raise ValueError(f"expected {expected_parts} encrypted parts, found {len(paths)}")
    records: list[dict[str, Any]] = []
    costs: list[dict[str, Any]] = []
    packages = []
    for path in paths:
        package = json.loads(decrypt_bytes(json.loads(path.read_text()), key=score_key))
        if package.get("schema_version") != "phase1b-factcg-v2-private-v1":
            raise ValueError("unexpected v2 package schema")
        packages.append(package)
        records.extend(package["records"])
        costs.append({key: value for key, value in package.items() if key != "records"})
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    check_part_coverage(packages, manifest, parts_per_shard, expected_parts)
    labels = decrypt_gold_label_cache(json.loads(gold_labels.read_text()), key=gold_key)
    gold = {row["record_id"]: int(row["gold"] == "SUPPORTED") for row in labels["records"]}
    official = None
    if official_score_cache:
        cache = decrypt_score_cache(json.loads(official_score_cache.read_text()), key=score_key)
        official = {
            row["record_id"]: float(row["score"]) for row in cache["models"]["factcg"]["records"]
        }
    return records, gold, official, costs


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--encrypted-dir", required=True, type=Path)
    parser.add_argument("--gold-labels", required=True, type=Path)
    parser.add_argument("--official-score-cache", type=Path)
    parser.add_argument("--expected-parts", required=True, type=int)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--parts-per-shard", required=True, type=int)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    _require_approved_preregistration()
    records, gold, official, costs = load_inputs(
        args.encrypted_dir,
        args.gold_labels,
        args.official_score_cache,
        args.expected_parts,
        args.manifest,
        args.parts_per_shard,
    )
    report = evaluate(records, gold, official, costs)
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
