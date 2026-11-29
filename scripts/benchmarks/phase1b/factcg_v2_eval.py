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

from scripts.benchmarks.phase1b.calibration_v2 import split_dev_a_b  # noqa: E402
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS  # noqa: E402
from scripts.benchmarks.phase1b.common import (  # noqa: E402
    atomic_write_bytes,
    canonical_json,
    sha256_bytes,
)
from scripts.benchmarks.phase1b.error_analysis import crossfit_predictions  # noqa: E402

SCHEMA_VERSION = "phase1b-factcg-v2-eval-v1"
PREREGISTRATION = Path("docs/benchmarks/PREREG-FACTCG-V2-INFERENCE.md")
APPROVAL_LINE = "**Estado:** APROVADO pelo mantenedor"
CONTROL = "C0"
EPS = 1e-6
BOOTSTRAP_REPLICATES = 2000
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
}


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
    for name, spec in CANDIDATES.items():
        scores = [spec["fn"](by_id[i]) for i in ids]
        preds, _, _ = crossfit_predictions(ids, cohorts, labels, scores)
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
            "auroc_all_cases": _auroc(labels, scores),
            "false_positive_rate": fp / negatives,
            "false_negative_rate": fn / positives,
        }

    control_cohort = results[CONTROL]["ba_by_cohort"]
    for name, result in results.items():
        if name == CONTROL:
            continue
        deltas = []
        for sample in samples:
            a = _cohort_ba(cohort_index, y, predictions[name], sample)
            b = _cohort_ba(cohort_index, y, predictions[CONTROL], sample)
            deltas.append(float(np.mean(list(a.values())) - np.mean(list(b.values()))))
        deltas.sort()
        drops = {c: result["ba_by_cohort"][c] - control_cohort[c] for c in COHORTS}
        result["paired_vs_control"] = {
            "delta_macro_ba": result["macro_ba"] - results[CONTROL]["macro_ba"],
            "ci95": [
                deltas[int(0.025 * BOOTSTRAP_REPLICATES)],
                deltas[int(0.975 * BOOTSTRAP_REPLICATES) - 1],
            ],
            "worst_cohort_change": min(drops.values()),
            "cohort_changes": drops,
        }
        result["qualifies"] = (
            result["paired_vs_control"]["delta_macro_ba"] >= MIN_GAIN
            and result["paired_vs_control"]["ci95"][0] > 0
            and result["paired_vs_control"]["worst_cohort_change"] >= -MAX_COHORT_DROP
        )

    qualifying = [n for n, r in results.items() if r.get("qualifies")]
    nominated = None
    if qualifying:
        best = max(results[n]["macro_ba"] for n in qualifying)
        tied = [n for n in qualifying if best - results[n]["macro_ba"] < TIE_BAND]
        nominated = min(tied, key=lambda n: (results[n]["relative_cost"], n))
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
            "ci95_lower_above_zero": True,
            "max_cohort_drop": MAX_COHORT_DROP,
            "tie_band": TIE_BAND,
            "tie_break": "lower relative cost, then name",
            "bootstrap": {"replicates": BOOTSTRAP_REPLICATES, "seed": BOOTSTRAP_SEED},
        },
        "candidates": results,
        "qualifying": qualifying,
        "nominated_for_dev_b": nominated,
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
