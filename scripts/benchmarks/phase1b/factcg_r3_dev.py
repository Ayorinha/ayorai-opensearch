#!/usr/bin/env python3
"""FactCG Research 3.0, development study D1 on DEV-A only (exploratory, aggregate-only).

Evaluates fixed window-aggregation rules (``factcg_r3_aggregation``) and post-hoc
calibration maps (``factcg_r3_calibration``) on the per-window FactCG scores the v2
inference run already stored. No new inference, no training, no DEV-B, no TEST.

Nature: development on DEV-A, which earlier analyses have already seen. Nothing here
selects or confirms a candidate; any rule worth confirming needs its own preregistered
study on data no analysis has used. Comparisons with the control are reported with
bootstrap intervals and Holm-adjusted one-sided p-values, so that the number of rules
tried is visible.

Rules (fixed in code before any D1 result exists): see ``RULES``. Each is evaluated under
two threshold policies, both 5-fold cross-fitted on DEV-A with the Calibration V2 folds:

* ``per_dataset``: one threshold per dataset (the v2 protocol). It assumes the dataset
  of a new claim is known, which is not true for claims never seen before;
* ``pooled``: one threshold for every dataset, the deployable setting.

Also reported: AUROC per dataset and macro, the binormal balanced-accuracy ceiling of
each dataset given its AUROC (best single threshold under equal-variance binormal
scores), calibration of the control by IVAP, temperature, Platt and beta maps
(cross-fitted), and the risk-coverage curve of the control when it abstains on the
cases whose IVAP interval is widest.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b import factcg_r3_aggregation as agg  # noqa: E402
from scripts.benchmarks.phase1b import factcg_r3_calibration as cal  # noqa: E402
from scripts.benchmarks.phase1b.calibration import calibrate_by_cohort  # noqa: E402
from scripts.benchmarks.phase1b.calibration_v2 import crossfit_folds  # noqa: E402
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS  # noqa: E402
from scripts.benchmarks.phase1b.common import (  # noqa: E402
    atomic_write_bytes,
    canonical_json,
    sha256_bytes,
)
from scripts.benchmarks.phase1b.error_analysis import crossfit_predictions  # noqa: E402
from scripts.benchmarks.phase1b.factcg_r3_stats import (  # noqa: E402
    binormal_ba_ceiling,
    bootstrap_p_one_sided,
    holm,
)
from scripts.benchmarks.phase1b.factcg_v2_eval import (  # noqa: E402
    _auroc,
    _cohort_ba,
    _cohort_index,
    _dev_a,
    _interval,
    ivap_fast,
    ivap_fast_crossfit,
    load_inputs,
    stratified_bootstrap,
)

SCHEMA_VERSION = "phase1b-factcg-r3-d1-v1"
PREREGISTRATION_NOTE = "docs/benchmarks/research3/FACTCG-RESEARCH-3.0.md, section 9"
SEED = 20261202
REPLICATES = 10000
CONTROL = "R0"
MAX_COHORT_DROP = 0.03


def _w(name: str) -> Callable[[Mapping[str, Any]], list[float]]:
    return lambda record: record["variants"][name]["claim"]


W550, W1000 = _w("w550-o0"), _w("w1000-o0")

# Fixed before any D1 result. R0 is the official rule, R1 is C10 of v2 (reference).
RULES: dict[str, dict[str, Any]] = {
    "R0": {"rule": "max, 550-word windows (official)", "fn": lambda r: agg.max_rule(W550(r))},
    "R1": {"rule": "max, 1,000-word windows (v2 C10)", "fn": lambda r: agg.max_rule(W1000(r))},
    "R2": {"rule": "LSE-mean of logits, tau 1, 550", "fn": lambda r: agg.lse_mean(W550(r))},
    "R3": {"rule": "LSE-mean of logits, tau 1, 1,000", "fn": lambda r: agg.lse_mean(W1000(r))},
    "R4": {
        "rule": "max logit - log n, 550",
        "fn": lambda r: agg.max_logit_size_corrected(W550(r)),
    },
    "R5": {
        "rule": "max logit - log n, 1,000",
        "fn": lambda r: agg.max_logit_size_corrected(W1000(r)),
    },
    "R6": {"rule": "mean of top-2, 1,000", "fn": lambda r: agg.mean_top_k(W1000(r), 2)},
    "R7": {"rule": "noisy-OR, 550 (reference)", "fn": lambda r: agg.noisy_or(W550(r))},
}


def pooled_crossfit_predictions(
    ids: Sequence[str], cohorts: Sequence[str], labels: Sequence[int], scores: Sequence[float]
) -> list[int]:
    """Same folds as Calibration V2 Layer 1, one threshold fitted on all datasets."""
    folds, limitations = crossfit_folds(ids, cohorts, labels)
    if limitations:
        raise ValueError("cross-fitting strata below five cases")
    predictions = [0] * len(ids)
    for fold in sorted(set(folds.values())):
        train = [i for i, record_id in enumerate(ids) if folds[record_id] != fold]
        threshold = calibrate_by_cohort(
            [scores[i] for i in train], [labels[i] for i in train], ["ALL"] * len(train)
        )["ALL"]
        for i, record_id in enumerate(ids):
            if folds[record_id] == fold:
                predictions[i] = int(scores[i] > threshold)
    return predictions


def _comparisons(
    names: Sequence[str], ba: Any, results: Mapping[str, Any], policy: str
) -> dict[str, Any]:
    macro = ba.mean(axis=2)
    control = names.index(CONTROL)
    out, p_values = {}, {}
    for k, name in enumerate(names):
        if name == CONTROL:
            continue
        deltas = macro[:, k] - macro[:, control]
        changes = {
            c: results[name][policy]["ba_by_cohort"][c]
            - results[CONTROL][policy]["ba_by_cohort"][c]
            for c in COHORTS
        }
        p_values[name] = bootstrap_p_one_sided(deltas.tolist())
        out[name] = {
            "delta_macro_ba": results[name][policy]["macro_ba"]
            - results[CONTROL][policy]["macro_ba"],
            "ci95": _interval(deltas, 0.05),
            "worst_cohort_change": min(changes.values()),
            "regression_flag": min(changes.values()) < -MAX_COHORT_DROP,
            "cohort_changes": changes,
        }
    for name, row in holm(p_values).items():
        out[name]["bootstrap_p_one_sided"] = row["p"]
        out[name]["holm_adjusted_p"] = row["adjusted_p"]
    return out


def _calibration_study(scores: Sequence[float], labels: Sequence[int], folds: Sequence[int]) -> Any:
    """Cross-fitted comparison of calibration maps for one score (the control)."""
    import numpy as np

    s = np.asarray(scores, dtype=float)
    y = np.asarray(labels)
    folds_arr = np.asarray(folds)
    out = {}
    ivap = ivap_fast_crossfit(list(s), list(y), list(folds_arr))
    curves = {"ivap": ivap, "raw": list(s)}
    for method in ("temperature", "platt", "beta"):
        probabilities = np.empty_like(s)
        for fold in sorted(set(folds_arr.tolist())):
            train, test = folds_arr != fold, folds_arr == fold
            model = cal.fit(method, s[train].tolist(), y[train].tolist())
            probabilities[test] = cal.apply(model, s[test].tolist())
        curves[method] = probabilities.tolist()
    for method, probabilities in curves.items():
        curve = cal.reliability_curve(probabilities, list(y))
        out[method] = cal.proper_scores(probabilities, list(y)) | {
            "ece_equal_mass_15": curve["ece"],
            "reliability": curve["bins"],
        }
    return out


def develop(
    records: Sequence[Mapping[str, Any]],
    gold: Mapping[str, int],
    official: Mapping[str, float] | None,
    *,
    replicates: int = REPLICATES,
) -> dict[str, Any]:
    import numpy as np

    by_id, split, split_sha256, _, control_check = _dev_a(records, gold, official)
    ids = [i for i in sorted(by_id) if split[i] == "DEV-A"]  # DEV-B is never used below
    cohorts = [by_id[i]["cohort"] for i in ids]
    labels = [gold[i] for i in ids]
    folds, _ = crossfit_folds(ids, cohorts, labels)
    fold_list = [folds[i] for i in ids]
    y = np.array(labels)
    index = _cohort_index(cohorts)

    names = list(RULES)
    scores = {name: [float(RULES[name]["fn"](by_id[i])) for i in ids] for name in names}
    if official is not None:
        diff = max(abs(scores[CONTROL][k] - official[i]) for k, i in enumerate(ids))
        if diff > 1e-4:
            raise SystemExit("R0 does not reproduce the official FactCG scores")

    predictions: dict[str, dict[str, Any]] = {"per_dataset": {}, "pooled": {}}
    results: dict[str, Any] = {}
    for name in names:
        per_dataset, _, _ = crossfit_predictions(ids, cohorts, labels, scores[name])
        pooled = pooled_crossfit_predictions(ids, cohorts, labels, scores[name])
        auroc = {
            c: _auroc([labels[k] for k in index[c]], [scores[name][k] for k in index[c]])
            for c in COHORTS
        }
        row: dict[str, Any] = {"rule": RULES[name]["rule"], "auroc_by_dataset": auroc}
        row["auroc_macro"] = float(np.mean([v for v in auroc.values() if v is not None]))
        row["binormal_ba_ceiling_by_dataset"] = {
            c: None if v is None else binormal_ba_ceiling(v) for c, v in auroc.items()
        }
        row["binormal_ba_ceiling_macro"] = float(
            np.mean([v for v in row["binormal_ba_ceiling_by_dataset"].values() if v is not None])
        )
        for policy, preds in (("per_dataset", per_dataset), ("pooled", pooled)):
            predictions[policy][name] = np.array(preds)
            per_cohort = _cohort_ba(index, y, predictions[policy][name])
            row[policy] = {
                "macro_ba": float(np.mean(list(per_cohort.values()))),
                "ba_by_cohort": per_cohort,
                "accuracy": float(np.mean(predictions[policy][name] == y)),
            }
        results[name] = row

    comparisons = {}
    for policy in ("per_dataset", "pooled"):
        ba, _ = stratified_bootstrap(
            index, y, np.array([predictions[policy][n] for n in names]), replicates, SEED
        )
        for k, name in enumerate(names):
            results[name][policy]["macro_ba_ci95"] = _interval(ba.mean(axis=2)[:, k], 0.05)
        comparisons[policy] = _comparisons(names, ba, results, policy)

    # Abstention: the control abstains where its cross-fitted IVAP interval is widest.
    control = np.asarray(scores[CONTROL])
    width = np.empty_like(control)
    for fold in sorted(set(fold_list)):
        train = np.asarray(fold_list) != fold
        interval = ivap_fast(control[train], y[train], control[~train])
        width[~train] = interval["p1"] - interval["p0"]
    selective = cal.risk_coverage(
        (-width).tolist(), predictions["per_dataset"][CONTROL].tolist(), labels
    )

    report = {
        "schema_version": SCHEMA_VERSION,
        "study": "FactCG Research 3.0, D1 (development, DEV-A only)",
        "split": "dev",
        "partition": "DEV-A cross-fitted",
        "nature": "exploratory development; selects and confirms nothing",
        "design_note": PREREGISTRATION_NOTE,
        "dev_a_count": len(ids),
        "split_mapping_sha256": split_sha256,
        "control": CONTROL,
        "control_check": control_check,
        "rules": {name: RULES[name]["rule"] for name in names},
        "bootstrap": {"replicates": replicates, "seed": SEED},
        "multiplicity": "Holm over the rules compared with the control, per threshold policy",
        "results": results,
        "comparisons_vs_control": comparisons,
        "calibration_of_control": _calibration_study(scores[CONTROL], labels, fold_list),
        "selective_prediction_of_control": {
            "confidence": "minus the cross-fitted IVAP interval width",
            "curve": selective,
        },
        "instance_level_output_published": False,
    }
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--encrypted-dir", required=True, type=Path)
    parser.add_argument("--gold-labels", required=True, type=Path)
    parser.add_argument("--official-score-cache", required=True, type=Path)
    parser.add_argument("--expected-parts", required=True, type=int)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--parts-per-shard", required=True, type=int)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    records, gold, official, _ = load_inputs(
        args.encrypted_dir,
        args.gold_labels,
        args.official_score_cache,
        args.expected_parts,
        args.manifest,
        args.parts_per_shard,
    )
    report = develop(records, gold, official)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(args.output, canonical_json(report) + b"\n")
    print(json.dumps({"dev_a_count": report["dev_a_count"], "rules": len(RULES)}))


if __name__ == "__main__":
    main()
