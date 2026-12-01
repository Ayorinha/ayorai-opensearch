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


def assemble(
    packages: Sequence[Mapping[str, Any]],
    official_cache: Mapping[str, Any],
    manifest: Mapping[str, Any],
) -> tuple[dict[str, dict[str, Any]], list[str], list[str], dict[str, Any]]:
    """Join the DEV-A shard packages with the official FactCG and MiniCheck scores.

    Checks: every manifest shard has exactly one package; all packages share one split
    digest, equal to the split of the full DEV ids of the official cache; the packages
    cover every DEV-A record exactly once and no DEV-B record; cohorts agree; the official
    cache covers the same DEV records as the manifest.
    """
    shard_ids = sorted(shard["shard_id"] for shard in manifest["shards"])
    if sorted(p["shard_id"] for p in packages) != shard_ids:
        raise ValueError("expected exactly one package per manifest shard")
    for package in packages:
        if package.get("schema_version") != "phase1b-factcg-next-private-v1":
            raise ValueError("unexpected FactCG Next package schema")
        if package.get("partition") != "DEV-A only":
            raise ValueError("a package is not DEV-A only")
    models = official_cache["models"]
    for name in ("factcg", "minicheck"):
        if name not in models:
            raise ValueError(f"official score cache has no {name} scores")
    official = {r["record_id"]: r for r in models["factcg"]["records"]}
    minicheck = {r["record_id"]: float(r["score"]) for r in models["minicheck"]["records"]}
    manifest_ids = {rid for shard in manifest["shards"] for rid in shard["record_ids"]}
    if set(official) != manifest_ids or set(minicheck) != manifest_ids:
        raise ValueError("official scores and manifest cover different DEV records")
    all_ids = sorted(official)
    all_cohorts = [str(official[i]["cohort"]) for i in all_ids]
    split, digest = split_dev_a_b(all_ids, all_cohorts)
    if {p["split_mapping_sha256"] for p in packages} != {digest}:
        raise ValueError("a package used a different DEV-A/DEV-B split")
    records: dict[str, dict[str, Any]] = {}
    for package in packages:
        for row in package["records"]:
            rid = row["record_id"]
            if rid in records:
                raise ValueError("a DEV-A record is scored twice")
            if split.get(rid) != "DEV-A":
                raise SystemExit("leakage guard: a package contains a non-DEV-A record")
            if row["cohort"] != official[rid]["cohort"]:
                raise ValueError("cohort mismatch between package and official cache")
            records[rid] = {
                "cohort": row["cohort"],
                "scores": {
                    "factcg": float(official[rid]["score"]),
                    "minicheck": minicheck[rid],
                    "deberta_nli": float(row["deberta_nli"]["support"]),
                    "modernbert_nli": float(row["modernbert_nli"]["support"]),
                },
            }
    expected = {i for i, part in split.items() if part == "DEV-A"}
    if set(records) != expected:
        raise ValueError("packages do not cover every DEV-A record exactly once")
    skipped = sum(int(p["dev_b_skipped_unscored"]) for p in packages)
    if skipped != len(all_ids) - len(expected):
        raise ValueError("DEV-B skip count does not match the split")
    costs: dict[str, Any] = {}
    for key in ("deberta_nli", "modernbert_nli"):
        rows = [p["costs"][key] for p in packages]
        pairs = sum(r["pairs"] for r in rows)
        costs[key] = {
            "revision": rows[0]["revision"],
            "pairs": pairs,
            "mean_latency_seconds": sum(r["latency_seconds"]["mean"] * r["pairs"] for r in rows)
            / pairs,
            "max_p95_latency_seconds": max(r["latency_seconds"]["p95"] for r in rows),
            "max_p99_latency_seconds": max(r["latency_seconds"]["p99"] for r in rows),
            "truncated_windows": sum(r["truncated_windows"] for r in rows),
            "claims_truncated": sum(r["claims_truncated"] for r in rows),
            "max_peak_rss_mb": max(r["peak_rss_mb_so_far"] or 0 for r in rows),
        }
    provenance = {
        "dev_b_skipped_unscored": skipped,
        "packages": len(packages),
        "costs": costs,
    }
    return records, all_ids, all_cohorts, provenance


def main() -> None:
    import argparse
    import json

    from scripts.benchmarks.phase1b.common import atomic_write_bytes
    from scripts.benchmarks.phase1b.encrypt_artifact import decode_key, decrypt_bytes
    from scripts.benchmarks.phase1b.score_cache import (
        decrypt_gold_label_cache,
        decrypt_score_cache,
    )

    parser = argparse.ArgumentParser()
    parser.add_argument("--encrypted-dir", required=True, type=Path)
    parser.add_argument("--gold-labels", required=True, type=Path)
    parser.add_argument("--official-score-cache", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--contamination-report", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    require_approved_preregistration()
    import os

    score_key = decode_key()
    gold_key = decode_key(os.environ["PHASE1B_GOLD_LABEL_ENCRYPTION_KEY"])
    if score_key == gold_key:
        raise ValueError("gold-label and prediction encryption keys must be distinct")
    packages = [
        json.loads(decrypt_bytes(json.loads(path.read_text()), key=score_key))
        for path in sorted(args.encrypted_dir.glob("*.json"))
    ]
    cache = decrypt_score_cache(json.loads(args.official_score_cache.read_text()), key=score_key)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    records, all_ids, all_cohorts, provenance = assemble(packages, cache, manifest)
    labels = decrypt_gold_label_cache(json.loads(args.gold_labels.read_text()), key=gold_key)
    gold = {
        row["record_id"]: int(row["gold"] == "SUPPORTED")
        for row in labels["records"]
        if row["record_id"] in records
    }
    report = evaluate(records, gold, all_ids, all_cohorts)
    report.pop("report_sha256")
    report["provenance"] = provenance
    report["contamination_n0"] = json.loads(args.contamination_report.read_text())
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(args.output, canonical_json(report) + b"\n")
    print(json.dumps({"qualifying": report["qualifying"], "dev_a_count": report["dev_a_count"]}))


if __name__ == "__main__":
    main()
