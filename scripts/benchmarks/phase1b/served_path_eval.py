#!/usr/bin/env python3
"""Served path of ``/v1/check`` with FactCG on DEV-A: evaluation (aggregate only).

Preregistration: docs/benchmarks/PREREG-SERVED-PATH-FACTCG-DEVA.md (approved 2026-12-18).
Descriptive estimate on DEV-A, never confirmatory; DEV-B and TEST are not read.

Arms, all fixed before execution:

* R: served path with ``ATTRACTOR_STANCE_BACKEND=rules`` (default);
* F: served path with ``ATTRACTOR_STANCE_BACKEND=factcg``;
* C0: isolated FactCG, official protocol, fixed threshold 0.5, from the official score
  cache of the baseline full DEV run (no new inference).

Verdict mapping (preregistration §4): ``verified``, ``supported`` and
``partially_supported`` are class 1; ``refuted``, ``conflicting``, abstention and any API
refusal (422/413) are class 0. C0 is class 1 when its score is at least 0.5.

Primary metric: macro balanced accuracy over the 11 datasets. Single primary comparison:
delta = BA(F) - BA(R); paired bootstrap stratified by dataset, 10,000 replicates, seed
20261218. "F superior to R" if and only if the one-sided 95% lower bound of delta is
above zero. Lexical-waiver safeguard (§6): an alert for maintainer review when the lower
bound of the specificity drop (R minus F) exceeds 10 points; it changes nothing by itself.
"""

from __future__ import annotations

import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b.calibration_v2 import split_dev_a_b  # noqa: E402
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS  # noqa: E402
from scripts.benchmarks.phase1b.common import canonical_json, sha256_bytes  # noqa: E402
from scripts.benchmarks.phase1b.factcg_r3_stats import preregistration_approved  # noqa: E402

SCHEMA_VERSION = "phase1b-served-path-factcg-dev-a-v1"
PACKAGE_SCHEMA = "phase1b-served-path-private-v1"
PREREGISTRATION = Path("docs/benchmarks/PREREG-SERVED-PATH-FACTCG-DEVA.md")
APPROVAL_LINE = "**Estado:** APROVADO pelo mantenedor"
SEED = 20261218
REPLICATES = 10000
C0_THRESHOLD = 0.5
SPECIFICITY_ALERT = 0.10
POSITIVE_VERDICTS = frozenset({"verified", "supported", "partially_supported"})
ARMS = ("R", "F", "C0")
SERVED_ARMS = ("R", "F")
# Tree of the served code at the frozen commit (main da3498cf, 2026-12-18): the workflow
# refuses to run if `git rev-parse HEAD:src/ayorai_attractor` differs.
FROZEN_SERVED_TREE = {"src/ayorai_attractor": "6b5cfdd19526bfb4a76ca9c804ad3118a0c335a2"}


def require_approved_preregistration(root: Path = ROOT) -> None:
    text = (root / PREREGISTRATION).read_text(encoding="utf-8")
    if not preregistration_approved(text, APPROVAL_LINE):
        raise SystemExit(f"{PREREGISTRATION} is not approved by the maintainer")


def require_frozen_served_code(trees: Mapping[str, str]) -> None:
    """``trees``: path -> git tree id at the commit being run."""
    for path, expected in FROZEN_SERVED_TREE.items():
        if trees.get(path) != expected:
            raise SystemExit(f"served code changed since the frozen commit: {path}")


def served_class(outcome: Mapping[str, Any]) -> int:
    if outcome.get("refused"):
        return 0
    return int(outcome.get("verdict") in POSITIVE_VERDICTS)


def assemble(
    packages: Sequence[Mapping[str, Any]],
    official_cache: Mapping[str, Any],
    manifest: Mapping[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Join the DEV-A shard packages with the official FactCG scores (arm C0).

    Checks: one package per manifest shard; one split digest, equal to the split of the
    full DEV ids of the official cache; every DEV-A record exactly once and no DEV-B
    record; cohorts agree; one stance detector per arm across all packages.
    """
    shard_ids = sorted(shard["shard_id"] for shard in manifest["shards"])
    if sorted(p["shard_id"] for p in packages) != shard_ids:
        raise ValueError("expected exactly one package per manifest shard")
    for package in packages:
        if package.get("schema_version") != PACKAGE_SCHEMA:
            raise ValueError("unexpected served-path package schema")
        if package.get("partition") != "DEV-A only":
            raise ValueError("a package is not DEV-A only")
    if "factcg" not in official_cache.get("models", {}):
        raise ValueError("official score cache has no factcg scores")
    official = {r["record_id"]: r for r in official_cache["models"]["factcg"]["records"]}
    manifest_ids = {rid for shard in manifest["shards"] for rid in shard["record_ids"]}
    if set(official) != manifest_ids:
        raise ValueError("official scores and manifest cover different DEV records")
    all_ids = sorted(official)
    split, digest = split_dev_a_b(all_ids, [str(official[i]["cohort"]) for i in all_ids])
    if {p["split_mapping_sha256"] for p in packages} != {digest}:
        raise ValueError("a package used a different DEV-A/DEV-B split")
    records: dict[str, dict[str, Any]] = {}
    for package in packages:
        for row in package["records"]:
            rid = row["record_id"]
            if rid in records:
                raise ValueError("a DEV-A record is served twice")
            if split.get(rid) != "DEV-A":
                raise SystemExit("leakage guard: a package contains a non-DEV-A record")
            if row["cohort"] != official[rid]["cohort"]:
                raise ValueError("cohort mismatch between package and official cache")
            records[rid] = {
                "cohort": row["cohort"],
                "R": dict(row["R"]),
                "F": dict(row["F"]),
                "c0_score": float(official[rid]["score"]),
            }
    expected = {i for i, part in split.items() if part == "DEV-A"}
    if set(records) != expected:
        raise ValueError("packages do not cover every DEV-A record exactly once")
    skipped = sum(int(p["dev_b_skipped_unsent"]) for p in packages)
    if skipped != len(all_ids) - len(expected):
        raise ValueError("DEV-B skip count does not match the split")
    detectors = {}
    for arm in SERVED_ARMS:
        seen = {p["costs"][arm]["stance_detector"] for p in packages} - {None}
        if len(seen) != 1:
            raise ValueError(f"arm {arm}: expected one stance detector across packages")
        detectors[arm] = seen.pop()
    costs: dict[str, Any] = {"stance_detector": detectors}
    for arm in SERVED_ARMS:
        rows = [p["costs"][arm] for p in packages]
        requests = sum(r["requests"] for r in rows)
        costs[arm] = {
            "requests": requests,
            "mean_latency_seconds": sum(r["latency_seconds"]["mean"] * r["requests"] for r in rows)
            / max(requests, 1),
            "max_shard_p50_latency_seconds": max(r["latency_seconds"]["p50"] for r in rows),
            "max_shard_p95_latency_seconds": max(r["latency_seconds"]["p95"] for r in rows),
        }
    costs["F"]["max_model_load_seconds"] = max(
        p["costs"]["F"]["model_load_seconds"] for p in packages
    )
    costs["max_peak_rss_mb"] = max(p["costs"]["peak_rss_mb"] or 0 for p in packages)
    provenance = {
        "packages": len(packages),
        "dev_b_skipped_unsent": skipped,
        "split_mapping_sha256": digest,
        "costs": costs,
    }
    return records, provenance


def _rates(y: Any, pred: Any) -> tuple[float, float]:
    import numpy as np

    positives = y == 1
    negatives = ~positives
    sensitivity = float(np.mean(pred[positives] == 1)) if positives.any() else float("nan")
    specificity = float(np.mean(pred[negatives] == 0)) if negatives.any() else float("nan")
    return sensitivity, specificity


def _bootstrap(
    cohort_index: Mapping[str, Any], y: Any, predictions: Any, replicates: int, seed: int
) -> tuple[Any, Any, Any]:
    """Paired bootstrap stratified by dataset.

    Returns macro BA, macro sensitivity and macro specificity, each ``[replicates, arms]``.
    Every arm uses the same resampled indices in a replicate (paired).
    """
    import numpy as np

    rng = np.random.Generator(np.random.PCG64(seed))
    arms = predictions.shape[0]
    sens = np.zeros((replicates, arms, len(cohort_index)))
    spec = np.zeros((replicates, arms, len(cohort_index)))
    chunk = 500
    for c, (_, idx) in enumerate(sorted(cohort_index.items())):
        yc = y[idx]
        pc = predictions[:, idx]
        n = len(idx)
        for start in range(0, replicates, chunk):
            stop = min(start + chunk, replicates)
            draw = rng.integers(0, n, size=(stop - start, n))
            ys = yc[draw]
            pos = (ys == 1).sum(axis=1)
            neg = n - pos
            if (pos == 0).any() or (neg == 0).any():
                raise ValueError("a bootstrap replicate has a dataset with a single class")
            for a in range(arms):
                ps = pc[a][draw]
                sens[start:stop, a, c] = ((ps == 1) & (ys == 1)).sum(axis=1) / pos
                spec[start:stop, a, c] = ((ps == 0) & (ys == 0)).sum(axis=1) / neg
    ba = (sens + spec) / 2
    return ba.mean(axis=2), sens.mean(axis=2), spec.mean(axis=2)


def _interval(values: Any) -> dict[str, float]:
    import numpy as np

    return {
        "lower_2_5": float(np.quantile(values, 0.025)),
        "upper_97_5": float(np.quantile(values, 0.975)),
        "lower_one_sided_95": float(np.quantile(values, 0.05)),
    }


def evaluate(
    records: Mapping[str, Mapping[str, Any]],
    gold: Mapping[str, int],
    *,
    replicates: int = REPLICATES,
    seed: int = SEED,
) -> dict[str, Any]:
    import numpy as np

    ids = sorted(records)
    if set(gold) != set(ids):
        raise ValueError("gold labels must cover exactly the DEV-A records")
    cohorts = [str(records[i]["cohort"]) for i in ids]
    if set(cohorts) != set(COHORTS):
        raise ValueError("the 11 preregistered datasets are required")
    y = np.array([int(gold[i]) for i in ids])
    predictions = np.array(
        [
            [served_class(records[i]["R"]) for i in ids],
            [served_class(records[i]["F"]) for i in ids],
            [int(float(records[i]["c0_score"]) >= C0_THRESHOLD) for i in ids],
        ]
    )
    index = {c: np.array([k for k, name in enumerate(cohorts) if name == c]) for c in COHORTS}

    arms: dict[str, Any] = {}
    for a, arm in enumerate(ARMS):
        by_cohort = {}
        for c in COHORTS:
            sensitivity, specificity = _rates(y[index[c]], predictions[a][index[c]])
            by_cohort[c] = {
                "ba": (sensitivity + specificity) / 2,
                "sensitivity": sensitivity,
                "specificity": specificity,
                "n": int(len(index[c])),
            }
        arms[arm] = {
            "macro_ba": float(np.mean([v["ba"] for v in by_cohort.values()])),
            "macro_sensitivity": float(np.mean([v["sensitivity"] for v in by_cohort.values()])),
            "macro_specificity": float(np.mean([v["specificity"] for v in by_cohort.values()])),
            "by_cohort": by_cohort,
        }
    for arm in SERVED_ARMS:
        outcomes = [records[i][arm] for i in ids]
        refused = [o for o in outcomes if o.get("refused")]
        abstained = [o for o in outcomes if not o.get("refused") and o.get("verdict") is None]
        refuted_on_supported = sum(
            1
            for i, o in zip(ids, outcomes, strict=True)
            if gold[i] == 1 and o.get("verdict") == "refuted"
        )
        arms[arm]["abstention_rate"] = len(abstained) / len(ids)
        arms[arm]["false_refuted_rate_on_class_1"] = refuted_on_supported / max(int(y.sum()), 1)
        arms[arm]["refused_requests"] = len(refused)
        arms[arm]["refused_by_cohort"] = {
            c: sum(1 for k in index[c] if outcomes[k].get("refused")) for c in COHORTS
        }
        # Answered requests by verdict; an abstention (verdict null) is counted as "null".
        answered = [
            "null" if o.get("verdict") is None else str(o["verdict"])
            for o in outcomes
            if not o.get("refused")
        ]
        arms[arm]["verdicts"] = {v: answered.count(v) for v in sorted(set(answered))}
    for arm in ARMS:
        arms[arm]["false_support_rate_macro"] = 1 - arms[arm]["macro_specificity"]

    macro_ba, _, macro_spec = _bootstrap(index, y, predictions, replicates, seed)
    r, f, c0 = 0, 1, 2
    for a, arm in enumerate(ARMS):
        arms[arm]["macro_ba_ci95"] = _interval(macro_ba[:, a])
    delta_fr = macro_ba[:, f] - macro_ba[:, r]
    delta_fc0 = macro_ba[:, f] - macro_ba[:, c0]
    spec_drop = macro_spec[:, r] - macro_spec[:, f]
    primary = {
        "delta_macro_ba_F_minus_R": arms["F"]["macro_ba"] - arms["R"]["macro_ba"],
        "interval": _interval(delta_fr),
    }
    primary["F_superior_to_R"] = primary["interval"]["lower_one_sided_95"] > 0
    safeguard = {
        "specificity_drop_R_minus_F": arms["R"]["macro_specificity"]
        - arms["F"]["macro_specificity"],
        "interval": _interval(spec_drop),
        "alert_threshold": SPECIFICITY_ALERT,
    }
    # The drop's lower bound is its 5th percentile (one-sided 95%).
    safeguard["false_support_alert"] = (
        safeguard["interval"]["lower_one_sided_95"] > SPECIFICITY_ALERT
    )
    report = {
        "schema_version": SCHEMA_VERSION,
        "split": "dev",
        "partition": "DEV-A",
        "nature": "descriptive estimate on DEV-A (reused, nothing selected or tuned); "
        "not confirmatory; not a TEST result",
        "dev_a_count": len(ids),
        "class_1_count": int(y.sum()),
        "arms": arms,
        "primary_comparison": primary,
        "served_path_cost_vs_isolated_model": {
            "delta_macro_ba_F_minus_C0": arms["F"]["macro_ba"] - arms["C0"]["macro_ba"],
            "interval": _interval(delta_fc0),
        },
        "lexical_waiver_safeguard": safeguard,
        "rule": {
            "verdict_mapping_class_1": sorted(POSITIVE_VERDICTS),
            "c0_threshold": C0_THRESHOLD,
            "bootstrap": {
                "replicates": replicates,
                "seed": seed,
                "stratified_by": "dataset",
                "paired": True,
            },
        },
        "instance_level_output_published": False,
    }
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    return report


def main() -> None:
    import argparse
    import json
    import os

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
    parser.add_argument("--served-tree", required=True, help="git tree id of src/ayorai_attractor")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    require_approved_preregistration()
    require_frozen_served_code({"src/ayorai_attractor": args.served_tree})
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
    records, provenance = assemble(packages, cache, manifest)
    labels = decrypt_gold_label_cache(json.loads(args.gold_labels.read_text()), key=gold_key)
    gold = {
        row["record_id"]: int(row["gold"] == "SUPPORTED")
        for row in labels["records"]
        if row["record_id"] in records
    }
    report = evaluate(records, gold)
    report.pop("report_sha256")
    provenance["served_tree"] = args.served_tree
    report["provenance"] = provenance
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(args.output, canonical_json(report) + b"\n")
    # Workflow logs of this repository are public: print no result, only completion.
    print(json.dumps({"status": "served_path_evaluation_complete"}))


if __name__ == "__main__":
    main()
