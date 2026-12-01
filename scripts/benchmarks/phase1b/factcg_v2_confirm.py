#!/usr/bin/env python3
"""Single DEV-B confirmation of the FactCG v2 candidate nominated on DEV-A.

Preregistration: docs/benchmarks/PREREG-FACTCG-V2-INFERENCE.md, section 6.

Nothing is fitted, tuned or selected on DEV-B. The candidate is the one the DEV-A
report nominated; its thresholds (and, for the stacked candidate, its coefficients) are
read from the DEV-A report, where they were frozen on the whole of DEV-A. This job
re-derives them from the same encrypted DEV-A inputs and stops if they differ, so the
report and the inputs are proven to be the ones of the DEV-A evaluation. The IVAP
calibrator used for the ECE is fitted on DEV-A only and applied to DEV-B.

Confirmation rule (fixed before DEV-A was run): on DEV-B, with the same paired,
cohort-stratified bootstrap (10,000 replicates, fixed seed), the one-sided 95% lower
bound of the macro balanced-accuracy gain over the control is above zero, and no
dataset loses more than 3 points. One comparison, so no multiplicity correction.
TEST is not read.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b import factcg_v2_eval  # noqa: E402
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS  # noqa: E402
from scripts.benchmarks.phase1b.common import (  # noqa: E402
    atomic_write_bytes,
    canonical_json,
    sha256_bytes,
)
from scripts.benchmarks.phase1b.factcg_v2_eval import (  # noqa: E402
    BOOTSTRAP_REPLICATES,
    BOOTSTRAP_SEED,
    CONTROL,
    MAX_COHORT_DROP,
    METRIC_DEFINITIONS,
    _bootstrap_intervals,
    _cohort_index,
    _dev_a,
    _interval,
    _require_approved_preregistration,
    calibration_scores_for,
    candidate_metrics,
    candidate_scores_for,
    freeze_candidate,
    ivap_fast,
    load_inputs,
    stratified_bootstrap,
)

SCHEMA_VERSION = "phase1b-factcg-v2-confirm-v1"
ONE_SIDED_ALPHA = 0.05
# Re-derived DEV-A parameters must equal the frozen ones up to floating-point noise.
FROZEN_TOLERANCE = 1e-9


def _verify_dev_a_report(report: Mapping[str, Any]) -> None:
    body = {key: value for key, value in report.items() if key != "report_sha256"}
    if report.get("report_sha256") != sha256_bytes(canonical_json(body)):
        raise SystemExit("DEV-A report digest verification failed")
    if report.get("schema_version") != factcg_v2_eval.SCHEMA_VERSION:
        raise SystemExit("unexpected DEV-A report schema")
    if report.get("partition") != "DEV-A cross-fitted":
        raise SystemExit("the input is not a DEV-A evaluation report")
    if report.get("control_check", {}).get("matches_official") is not True:
        raise SystemExit("the DEV-A report did not reproduce the official FactCG scores")
    if report.get("nominated_for_dev_b") is None:
        raise SystemExit("no candidate was nominated on DEV-A; there is nothing to confirm")
    frozen = report.get("frozen_for_dev_b")
    if not frozen or report.get("frozen_for_dev_b_sha256") != sha256_bytes(canonical_json(frozen)):
        raise SystemExit("frozen DEV-A parameters are missing or altered")
    if set(frozen) != {CONTROL, report["nominated_for_dev_b"]}:
        raise SystemExit("frozen parameters must cover exactly the control and the nominee")


def _max_parameter_diff(a: Mapping[str, Any], b: Mapping[str, Any]) -> float:
    if set(a["thresholds"]) != set(b["thresholds"]):
        return float("inf")
    diffs = [abs(a["thresholds"][c] - b["thresholds"][c]) for c in a["thresholds"]]
    if (a["stack_weights"] is None) != (b["stack_weights"] is None):
        return float("inf")
    if a["stack_weights"] is not None:
        if len(a["stack_weights"]) != len(b["stack_weights"]):
            return float("inf")
        diffs += [abs(x - y) for x, y in zip(a["stack_weights"], b["stack_weights"], strict=True)]
    return max(diffs)


def confirm(
    records: Sequence[Mapping[str, Any]],
    gold: Mapping[str, int],
    official: Mapping[str, float] | None,
    dev_a_report: Mapping[str, Any],
) -> dict[str, Any]:
    import numpy as np

    _verify_dev_a_report(dev_a_report)
    by_id, split, split_sha256, _, control_check = _dev_a(records, gold, official)
    if split_sha256 != dev_a_report["split_mapping_sha256"]:
        raise SystemExit("DEV-A/DEV-B split differs from the DEV-A evaluation")
    nominee = dev_a_report["nominated_for_dev_b"]
    frozen = dev_a_report["frozen_for_dev_b"]

    ids_a = [i for i in sorted(by_id) if split[i] == "DEV-A"]
    cohorts_a = [by_id[i]["cohort"] for i in ids_a]
    labels_a = [gold[i] for i in ids_a]
    ids_b = [i for i in sorted(by_id) if split[i] == "DEV-B"]
    cohorts_b = [by_id[i]["cohort"] for i in ids_b]
    labels_b = [gold[i] for i in ids_b]

    names = sorted({CONTROL, nominee}, key=lambda n: (n != CONTROL, n))
    integrity: dict[str, Any] = {}
    calibration: dict[str, list[float]] = {}
    for name in names:
        calibration[name] = calibration_scores_for(frozen[name], by_id, ids_a, cohorts_a, labels_a)
        rederived = freeze_candidate(name, by_id, ids_a, cohorts_a, labels_a, calibration[name])
        diff = _max_parameter_diff(frozen[name], rederived)
        integrity[name] = {"max_abs_diff": diff, "tolerance": FROZEN_TOLERANCE}
        if not diff <= FROZEN_TOLERANCE:
            raise SystemExit(f"DEV-A parameters of {name} do not match the frozen ones")

    y = np.array(labels_b)
    cohort_index = _cohort_index(cohorts_b)
    results: dict[str, Any] = {}
    predictions = {}
    for name in names:
        thresholds = frozen[name]["thresholds"]
        scores = candidate_scores_for(name, by_id, ids_b, frozen[name])
        predictions[name] = np.array(
            [int(score > thresholds[c]) for score, c in zip(scores, cohorts_b, strict=True)]
        )
        probabilities = ivap_fast(calibration[name], labels_a, scores)["p"]
        results[name] = {
            "rule": frozen[name]["rule"],
            "frozen_thresholds": thresholds,
        } | candidate_metrics(
            cohort_index, y, predictions[name], scores, [float(v) for v in probabilities]
        )

    ba, accuracy = stratified_bootstrap(
        cohort_index,
        y,
        np.array([predictions[n] for n in names]),
        BOOTSTRAP_REPLICATES,
        BOOTSTRAP_SEED,
    )
    intervals = _bootstrap_intervals(names, ba, accuracy, names.index(CONTROL))
    for name in names:
        results[name]["intervals"] = intervals[name]
    macro = ba.mean(axis=2)
    deltas = np.sort(macro[:, names.index(nominee)] - macro[:, names.index(CONTROL)])
    lower = float(deltas[int(ONE_SIDED_ALPHA * BOOTSTRAP_REPLICATES)])
    changes = {
        c: results[nominee]["ba_by_cohort"][c] - results[CONTROL]["ba_by_cohort"][c]
        for c in COHORTS
    }
    comparison = {
        "delta_macro_ba": results[nominee]["macro_ba"] - results[CONTROL]["macro_ba"],
        "one_sided_lower_95": lower,
        "ci95": _interval(deltas, 0.05),
        "worst_cohort_change": min(changes.values()),
        "cohort_changes": changes,
    }
    confirmed = lower > 0 and comparison["worst_cohort_change"] >= -MAX_COHORT_DROP
    report = {
        "schema_version": SCHEMA_VERSION,
        "split": "dev",
        "partition": "DEV-B, parameters frozen on DEV-A",
        "nature": "single preregistered confirmation; nothing fitted or selected on DEV-B",
        "dev_b_count": len(ids_b),
        "split_mapping_sha256": split_sha256,
        "dev_a_report_sha256": dev_a_report["report_sha256"],
        "frozen_for_dev_b_sha256": dev_a_report["frozen_for_dev_b_sha256"],
        "frozen_parameter_check": integrity,
        "control": CONTROL,
        "candidate": nominee,
        "control_check": control_check,
        "confirmation_rule": {
            "one_sided_lower_bound_above_zero": 1 - ONE_SIDED_ALPHA,
            "max_cohort_drop": MAX_COHORT_DROP,
            "comparisons": 1,
            "bootstrap": {"replicates": BOOTSTRAP_REPLICATES, "seed": BOOTSTRAP_SEED},
        },
        "metric_definitions": METRIC_DEFINITIONS,
        "results": results,
        "paired_vs_control": comparison,
        "confirmed": confirmed,
        "instance_level_output_published": False,
    }
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--encrypted-dir", required=True, type=Path)
    parser.add_argument("--gold-labels", required=True, type=Path)
    parser.add_argument("--official-score-cache", required=True, type=Path)
    parser.add_argument("--dev-a-report", required=True, type=Path)
    parser.add_argument("--expected-parts", required=True, type=int)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--parts-per-shard", required=True, type=int)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    _require_approved_preregistration()
    dev_a_report = json.loads(args.dev_a_report.read_text(encoding="utf-8"))
    _verify_dev_a_report(dev_a_report)
    records, gold, official, _ = load_inputs(
        args.encrypted_dir,
        args.gold_labels,
        args.official_score_cache,
        args.expected_parts,
        args.manifest,
        args.parts_per_shard,
    )
    report = confirm(records, gold, official, dev_a_report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(args.output, canonical_json(report) + b"\n")
    print(
        json.dumps(
            {
                "candidate": report["candidate"],
                "confirmed": report["confirmed"],
                "one_sided_lower_95": report["paired_vs_control"]["one_sided_lower_95"],
                "instance_level_output_published": False,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
