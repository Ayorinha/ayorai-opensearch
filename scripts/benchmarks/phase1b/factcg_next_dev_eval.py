#!/usr/bin/env python3
"""FactCG Next, studies N7 and N8 on DEV-A (proposed; runs only after maintainer approval).

Preregistration: docs/benchmarks/PREREG-FACTCG-NEXT-N7-N8-DEVA.md (status PROPOSTA until
the maintainer approves it). Experimental line: no effect on the official FactCG.

Candidates (fixed before any DEV-A score of the new models exists):

* C0: official FactCG score (control), from the official score cache of the baseline run;
* N7: fixed, unweighted combination: sigmoid of the mean logit of C0, MiniCheck (the
  project's pinned MiniCheck protocol, same cache) and DeBERTa-NLI support
  (``factcg_next_scorers``, fixes F1/F2 on). Nothing is fitted;
* N8: ModernBERT-NLI support (long-context three-class NLI, same adapter).

Protocol, identical to the FactCG v2 DEV-A evaluation where it applies: DEV-A only;
per-dataset thresholds by the Calibration V2 Layer 1 rule, 5-fold cross-fitted; paired,
cohort-stratified bootstrap (10,000 replicates, seed 20261204). Decision per comparison
(N7 vs C0, N8 vs C0): observed macro-BA gain >= 0.5 point, Holm-adjusted one-sided
bootstrap p < 0.05 over the two comparisons, and no dataset losing more than 3 points.
A qualifying candidate is only nominated for a later confirmation on data no analysis
has used; nothing is confirmed on DEV-A.

Reported, never used to decide: single (pooled) threshold BA, macro AUROC (threshold
free), per-dataset results, IVAP calibration, and the bootstrap interval of the gain
with thresholds held fixed (it does not include threshold-estimation variance; see the
statistical audit, item A1).

Leakage controls: the input must contain DEV-A records only (a DEV-B record is a hard
error, so DEV-B scores can never be computed or read here); gold labels of DEV-B are not
used; TEST is not read.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b.calibration_v2 import crossfit_folds, split_dev_a_b  # noqa: E402
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS  # noqa: E402
from scripts.benchmarks.phase1b.common import canonical_json, sha256_bytes  # noqa: E402
from scripts.benchmarks.phase1b.error_analysis import crossfit_predictions  # noqa: E402
from scripts.benchmarks.phase1b.factcg_r3_dev import pooled_crossfit_predictions  # noqa: E402
from scripts.benchmarks.phase1b.factcg_r3_stats import (  # noqa: E402
    bootstrap_p_one_sided,
    holm,
    preregistration_approved,
    validate_probabilities,
)
from scripts.benchmarks.phase1b.factcg_v2_eval import (  # noqa: E402
    _auroc,
    _cohort_ba,
    _cohort_index,
    _interval,
    candidate_metrics,
    ivap_fast_crossfit,
    stratified_bootstrap,
)

SCHEMA_VERSION = "phase1b-factcg-next-n7-n8-v1"
PREREGISTRATION = Path("docs/benchmarks/PREREG-FACTCG-NEXT-N7-N8-DEVA.md")
APPROVAL_LINE = "**Estado:** APROVADO pelo mantenedor"
SEED = 20261204
REPLICATES = 10000
MIN_GAIN = 0.005
MAX_COHORT_DROP = 0.03
FAMILY_ALPHA = 0.05
EPS = 1e-6
CONTROL = "C0"
INPUT_SCORES = ("factcg", "minicheck", "deberta_nli", "modernbert_nli")


def _logit(p: float) -> float:
    p = min(max(p, EPS), 1 - EPS)
    return math.log(p / (1 - p))


def candidate_scores(scores: Mapping[str, float]) -> dict[str, float]:
    """The three preregistered candidates of one record (fixed functions, no fitting)."""
    values = validate_probabilities([scores[k] for k in INPUT_SCORES], "input scores")
    factcg, minicheck, deberta, modernbert = values
    mean_logit = (_logit(factcg) + _logit(minicheck) + _logit(deberta)) / 3
    return {"C0": factcg, "N7": 1 / (1 + math.exp(-mean_logit)), "N8": modernbert}


def require_approved_preregistration(root: Path = ROOT) -> None:
    text = (root / PREREGISTRATION).read_text(encoding="utf-8")
    if not preregistration_approved(text, APPROVAL_LINE):
        raise SystemExit(f"{PREREGISTRATION} is not approved by the maintainer")


def dev_a_only(
    records: Mapping[str, Mapping[str, Any]],
    all_dev_ids: Sequence[str],
    all_dev_cohorts: Sequence[str],
) -> tuple[list[str], str]:
    """DEV-A ids of the input; any DEV-B record in the input is a leakage error."""
    split, split_sha256 = split_dev_a_b(list(all_dev_ids), list(all_dev_cohorts))
    unknown = set(records) - set(split)
    if unknown:
        raise ValueError(f"{len(unknown)} input record(s) are not DEV records")
    dev_b = [i for i in records if split[i] != "DEV-A"]
    if dev_b:
        raise SystemExit(f"leakage guard: {len(dev_b)} DEV-B record(s) in the input")
    expected = {i for i, part in split.items() if part == "DEV-A"}
    if set(records) != expected:
        raise ValueError("the input must cover every DEV-A record exactly once")
    return sorted(records), split_sha256


def evaluate(
    records: Mapping[str, Mapping[str, Any]],
    gold: Mapping[str, int],
    all_dev_ids: Sequence[str],
    all_dev_cohorts: Sequence[str],
    *,
    replicates: int = REPLICATES,
) -> dict[str, Any]:
    """``records``: DEV-A record id -> {"cohort", "scores": {factcg, minicheck, ...}}."""
    import numpy as np

    ids, split_sha256 = dev_a_only(records, all_dev_ids, all_dev_cohorts)
    cohorts = [records[i]["cohort"] for i in ids]
    labels = [int(gold[i]) for i in ids]
    if set(cohorts) != set(COHORTS):
        raise ValueError("the 11 preregistered datasets are required")
    folds, limitations = crossfit_folds(ids, cohorts, labels)
    if limitations:
        raise ValueError("cross-fitting strata below five cases")
    fold_list = [folds[i] for i in ids]
    per_record = [candidate_scores(records[i]["scores"]) for i in ids]
    names = ["C0", "N7", "N8"]
    scores = {n: [row[n] for row in per_record] for n in names}
    y = np.array(labels)
    index = _cohort_index(cohorts)

    results: dict[str, Any] = {}
    predictions = {}
    pooled = {}
    for name in names:
        preds, _, _ = crossfit_predictions(ids, cohorts, labels, scores[name])
        predictions[name] = np.array(preds)
        probabilities = ivap_fast_crossfit(scores[name], labels, fold_list)
        results[name] = candidate_metrics(index, y, predictions[name], scores[name], probabilities)
        pooled[name] = np.array(pooled_crossfit_predictions(ids, cohorts, labels, scores[name]))
        pooled_ba = _cohort_ba(index, y, pooled[name])
        results[name]["pooled_threshold_macro_ba"] = float(np.mean(list(pooled_ba.values())))
        aurocs = [
            _auroc([labels[k] for k in index[c]], [scores[name][k] for k in index[c]])
            for c in COHORTS
        ]
        defined = [a for a in aurocs if a is not None]
        results[name]["auroc_macro"] = sum(defined) / len(defined) if defined else None

    ba, _ = stratified_bootstrap(
        index, y, np.array([predictions[n] for n in names]), replicates, SEED
    )
    macro = ba.mean(axis=2)
    p_values, comparisons = {}, {}
    for k, name in enumerate(names):
        results[name]["macro_ba_ci95"] = _interval(macro[:, k], 0.05)
        if name == CONTROL:
            continue
        deltas = macro[:, k] - macro[:, 0]
        changes = {
            c: results[name]["ba_by_cohort"][c] - results[CONTROL]["ba_by_cohort"][c]
            for c in COHORTS
        }
        p_values[name] = bootstrap_p_one_sided(deltas.tolist())
        comparisons[name] = {
            "delta_macro_ba": results[name]["macro_ba"] - results[CONTROL]["macro_ba"],
            "ci95_thresholds_fixed": _interval(deltas, 0.05),
            "worst_cohort_change": min(changes.values()),
            "cohort_changes": changes,
            "delta_auroc_macro": results[name]["auroc_macro"] - results[CONTROL]["auroc_macro"],
            "delta_pooled_threshold_macro_ba": results[name]["pooled_threshold_macro_ba"]
            - results[CONTROL]["pooled_threshold_macro_ba"],
        }
    adjusted = holm(p_values, FAMILY_ALPHA)
    for name, row in comparisons.items():
        row["bootstrap_p_one_sided"] = adjusted[name]["p"]
        row["holm_adjusted_p"] = adjusted[name]["adjusted_p"]
        row["qualifies"] = (
            row["delta_macro_ba"] >= MIN_GAIN
            and adjusted[name]["rejected"]
            and row["worst_cohort_change"] >= -MAX_COHORT_DROP
        )
    qualifying = sorted(n for n, r in comparisons.items() if r["qualifies"])
    report = {
        "schema_version": SCHEMA_VERSION,
        "split": "dev",
        "partition": "DEV-A cross-fitted",
        "nature": "exploratory selection on DEV-A (reused); nominates, never confirms",
        "dev_a_count": len(ids),
        "split_mapping_sha256": split_sha256,
        "candidates": {
            "C0": "official FactCG (control)",
            "N7": "sigmoid(mean logit of FactCG, MiniCheck, DeBERTa-NLI support), unweighted",
            "N8": "ModernBERT-NLI support",
        },
        "decision_rule": {
            "min_gain": MIN_GAIN,
            "multiplicity": "Holm over 2 comparisons, family alpha 0.05, one-sided bootstrap p",
            "max_cohort_drop": MAX_COHORT_DROP,
            "bootstrap": {"replicates": replicates, "seed": SEED},
        },
        "results": results,
        "comparisons_vs_control": comparisons,
        "qualifying": qualifying,
        "instance_level_output_published": False,
    }
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    return report
