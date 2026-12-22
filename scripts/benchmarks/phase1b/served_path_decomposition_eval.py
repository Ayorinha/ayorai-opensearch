#!/usr/bin/env python3
"""Decomposition of the served-path loss with FactCG on DEV-A: evaluation (aggregate only).

Preregistration: docs/benchmarks/PREREG-SERVED-PATH-DECOMPOSITION-DEVA.md (approved
2026-12-21). Descriptive decomposition on DEV-A, never confirmatory: no arm is chosen,
nothing is tuned. DEV-B and TEST are not read.

Arms F, A1, A2, A3 and A4 come from the shard packages; C0 (isolated FactCG, threshold
0.5) is the official score cache of the baseline full DEV run, joined without new
inference. Verdict mapping (preregistration §4): ``verified``, ``supported`` and
``partially_supported`` are class 1; ``refuted``, ``conflicting``, abstention and any API
refusal are class 0.

Implementation control (§2): A4 must reproduce C0. With the official cache, if the binary
decision of A4 differs from C0's in more than 0.5% of the records of any dataset, the
report carries only the divergence, no decomposition. Without the cache (it expires on
2026-12-29), A4's BA per dataset must be within 0.1 point of C0's published BA.

Reported (§5): BA, sensitivity, specificity, false support and abstention per arm (macro,
95% CI); delta_k = BA(Ak) - BA(F) for k = 1, 2, 3 and the specificity difference to F,
with 95% CI; BA per dataset; the interaction (loss F - C0 not explained by the sum of the
deltas, no CI); decision flips per component; instruction-guard actions. Paired bootstrap
stratified by dataset, 10,000 replicates, seed 20261221. False-support alert when the
lower bound of an arm's specificity drop relative to F exceeds 10 points. No adoption
rule.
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
from scripts.benchmarks.phase1b.served_path_decomposition_shard import (  # noqa: E402
    ARMS,
)
from scripts.benchmarks.phase1b.served_path_decomposition_shard import (  # noqa: E402
    SCHEMA_VERSION as PACKAGE_SCHEMA,
)
from scripts.benchmarks.phase1b.served_path_eval import (  # noqa: E402
    POSITIVE_VERDICTS,
    _bootstrap,
    _interval,
    _rates,
)

SCHEMA_VERSION = "phase1b-served-path-decomposition-dev-a-v1"
PREREGISTRATION = Path("docs/benchmarks/PREREG-SERVED-PATH-DECOMPOSITION-DEVA.md")
APPROVAL_LINE = "**Estado:** APROVADO pelo mantenedor"
SEED = 20261221
REPLICATES = 10000
C0_THRESHOLD = 0.5
SPECIFICITY_ALERT = 0.10
CONTROL_MAX_DISAGREEMENT = 0.005
CONTROL_PUBLISHED_TOLERANCE_POINTS = 0.1
# Preregistration §3: the split of the served-path run 50525928892.
PREREGISTERED_SPLIT_SHA256 = "dedfaf3dde07720b8f88692668c8c14bedf02a48e9ad6e614a9fdbce48939f69"
# Tree of the served code at the frozen commit (main 24816163, 2026-12-21, rule detector
# v20): the workflow refuses to run if `git rev-parse HEAD:src/ayorai_attractor` differs.
FROZEN_SERVED_TREE = {"src/ayorai_attractor": "93edf1ffd93a009c6fea89f0727fad849e23d96d"}
# C0 BA per dataset, in points, as published in docs/benchmarks/RESULTADO-SERVED-PATH-
# FACTCG-DEVA.md (run 50525928892). Used only when the official cache has expired.
PUBLISHED_C0_BA_POINTS = {
    "AggreFact-CNN": 62.67,
    "AggreFact-XSum": 71.78,
    "ClaimVerify": 76.19,
    "ExpertQA": 56.11,
    "FactCheck-GPT": 71.56,
    "Lfqa": 86.05,
    "RAGTruth": 79.65,
    "Reveal": 90.51,
    "TofuEval-MediaS": 69.68,
    "TofuEval-MeetB": 76.32,
    "Wice": 75.05,
}
COMPONENTS = {"A1": "rule_precedence", "A2": "number_guard", "A3": "document_reading"}


def require_approved_preregistration(root: Path = ROOT) -> None:
    text = (root / PREREGISTRATION).read_text(encoding="utf-8")
    if not preregistration_approved(text, APPROVAL_LINE):
        raise SystemExit(f"{PREREGISTRATION} is not approved by the maintainer")


def require_frozen_served_code(trees: Mapping[str, str]) -> None:
    """``trees``: path -> git tree id at the commit being run."""
    for path, expected in FROZEN_SERVED_TREE.items():
        if trees.get(path) != expected:
            raise SystemExit(f"served code changed since the frozen commit: {path}")


def arm_class(outcome: Mapping[str, Any]) -> int:
    if outcome.get("refused"):
        return 0
    return int(outcome.get("verdict") in POSITIVE_VERDICTS)


def assemble(
    packages: Sequence[Mapping[str, Any]],
    dev_cohorts: Mapping[str, str],
    manifest: Mapping[str, Any],
    official_cache: Mapping[str, Any] | None,
    *,
    expected_split: str | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Join the DEV-A shard packages (and, when available, the official C0 scores).

    ``dev_cohorts``: record id -> dataset for every DEV record (no label), used to
    recompute the DEV-A/DEV-B split. Checks: one package per manifest shard; the
    preregistered split digest; every DEV-A record exactly once and no DEV-B record;
    cohorts agree; one stance detector per arm across all packages.
    """
    shard_ids = sorted(shard["shard_id"] for shard in manifest["shards"])
    if sorted(p["shard_id"] for p in packages) != shard_ids:
        raise ValueError("expected exactly one package per manifest shard")
    for package in packages:
        if package.get("schema_version") != PACKAGE_SCHEMA:
            raise ValueError("unexpected decomposition package schema")
        if package.get("partition") != "DEV-A only":
            raise ValueError("a package is not DEV-A only")
    manifest_ids = {rid for shard in manifest["shards"] for rid in shard["record_ids"]}
    if set(dev_cohorts) != manifest_ids:
        raise ValueError("DEV cohorts and manifest cover different DEV records")
    all_ids = sorted(dev_cohorts)
    split, digest = split_dev_a_b(all_ids, [dev_cohorts[i] for i in all_ids])
    if digest != (expected_split or PREREGISTERED_SPLIT_SHA256):
        raise SystemExit("the DEV-A/DEV-B split differs from the preregistered split")
    if {p["split_mapping_sha256"] for p in packages} != {digest}:
        raise ValueError("a package used a different DEV-A/DEV-B split")
    official: dict[str, Any] | None = None
    if official_cache is not None:
        if "factcg" not in official_cache.get("models", {}):
            raise ValueError("official score cache has no factcg scores")
        official = {r["record_id"]: r for r in official_cache["models"]["factcg"]["records"]}
        if set(official) != manifest_ids:
            raise ValueError("official scores and manifest cover different DEV records")
    records: dict[str, dict[str, Any]] = {}
    for package in packages:
        for row in package["records"]:
            rid = row["record_id"]
            if rid in records:
                raise ValueError("a DEV-A record is served twice")
            if split.get(rid) != "DEV-A":
                raise SystemExit("leakage guard: a package contains a non-DEV-A record")
            if row["cohort"] != dev_cohorts[rid]:
                raise ValueError("cohort mismatch between package and DEV cohorts")
            entry: dict[str, Any] = {"cohort": row["cohort"]}
            entry.update({arm: dict(row[arm]) for arm in ARMS})
            if official is not None:
                if official[rid]["cohort"] != row["cohort"]:
                    raise ValueError("cohort mismatch between package and official cache")
                entry["c0_score"] = float(official[rid]["score"])
            records[rid] = entry
    expected = {i for i, part in split.items() if part == "DEV-A"}
    if set(records) != expected:
        raise ValueError("packages do not cover every DEV-A record exactly once")
    skipped = sum(int(p["dev_b_skipped_unsent"]) for p in packages)
    if skipped != len(all_ids) - len(expected):
        raise ValueError("DEV-B skip count does not match the split")
    detectors = {}
    for arm in ARMS:
        seen = {p["costs"][arm]["stance_detector"] for p in packages} - {None}
        if len(seen) != 1:
            raise ValueError(f"arm {arm}: expected one stance detector across packages")
        detectors[arm] = seen.pop()
    costs: dict[str, Any] = {"stance_detector": detectors}
    for arm in ARMS:
        rows = [p["costs"][arm] for p in packages]
        requests = sum(r["requests"] for r in rows)
        costs[arm] = {
            "requests": requests,
            "mean_latency_seconds": sum(r["latency_seconds"]["mean"] * r["requests"] for r in rows)
            / max(requests, 1),
            "max_shard_p50_latency_seconds": max(r["latency_seconds"]["p50"] for r in rows),
            "max_shard_p95_latency_seconds": max(r["latency_seconds"]["p95"] for r in rows),
        }
    costs["model_inferences"] = sum(int(p["costs"]["model_inferences"]) for p in packages)
    costs["empty_window_documents"] = sum(
        int(p["costs"]["empty_window_documents"]) for p in packages
    )
    costs["max_model_load_seconds"] = max(p["costs"]["model_load_seconds"] for p in packages)
    costs["max_peak_rss_mb"] = max(p["costs"]["peak_rss_mb"] or 0 for p in packages)
    instruction = {
        arm: {
            key: sum(int(p["costs"][arm]["instruction_guard"][key]) for p in packages)
            for key in ("pairs", "cases")
        }
        for arm in ARMS
    }
    provenance = {
        "packages": len(packages),
        "dev_b_skipped_unsent": skipped,
        "split_mapping_sha256": digest,
        "c0_source": "official_score_cache" if official is not None else "published_aggregates",
        "costs": costs,
        "instruction_guard_actions": instruction,
    }
    return records, provenance


def _by_cohort(y: Any, pred: Any, index: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    out = {}
    for c in COHORTS:
        sensitivity, specificity = _rates(y[index[c]], pred[index[c]])
        out[c] = {
            "ba": (sensitivity + specificity) / 2,
            "sensitivity": sensitivity,
            "specificity": specificity,
            "n": int(len(index[c])),
        }
    return out


def implementation_control(
    a4: Any, c0: Any | None, y: Any, index: Mapping[str, Any], guard: Any | None = None
) -> dict[str, Any]:
    """A4 must reproduce C0 (preregistration §2 and §6).

    ``guard``: per-record flag, the instruction guard fired in A4. C0 has no such guard,
    so the share of the disagreement in those records is reported apart, as information;
    it does not change the preregistered pass rule.
    """
    import numpy as np

    if c0 is not None:
        differs = a4 != c0
        rates = {c: float(np.mean(differs[index[c]])) for c in COHORTS}
        control: dict[str, Any] = {
            "mode": "case_by_case_against_official_cache",
            "max_disagreement_allowed": CONTROL_MAX_DISAGREEMENT,
            "disagreement_by_cohort": rates,
            "passed": all(rate <= CONTROL_MAX_DISAGREEMENT for rate in rates.values()),
        }
        if guard is not None:
            control["informational_disagreement_by_cohort_outside_instruction_guard"] = {
                c: float(np.mean(differs[index[c]] & ~guard[index[c]])) for c in COHORTS
            }
            control["informational_instruction_guard_cases_by_cohort"] = {
                c: int(guard[index[c]].sum()) for c in COHORTS
            }
        return control
    a4_ba = {c: 100 * v["ba"] for c, v in _by_cohort(y, a4, index).items()}
    gaps = {c: abs(a4_ba[c] - PUBLISHED_C0_BA_POINTS[c]) for c in COHORTS}
    return {
        "mode": "per_dataset_ba_against_published_c0",
        "tolerance_points": CONTROL_PUBLISHED_TOLERANCE_POINTS,
        "abs_gap_points_by_cohort": gaps,
        # 1e-9 absorbs float noise; the published BA is rounded to 0.01 point.
        "passed": all(gap <= CONTROL_PUBLISHED_TOLERANCE_POINTS + 1e-9 for gap in gaps.values()),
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
    has_c0 = all("c0_score" in records[i] for i in ids)
    y = np.array([int(gold[i]) for i in ids])
    index = {c: np.array([k for k, name in enumerate(cohorts) if name == c]) for c in COHORTS}
    predictions = {arm: np.array([arm_class(records[i][arm]) for i in ids]) for arm in ARMS}
    c0 = (
        np.array([int(float(records[i]["c0_score"]) >= C0_THRESHOLD) for i in ids])
        if has_c0
        else None
    )
    guard = np.array([bool(records[i]["A4"].get("instruction_guard_fired")) for i in ids])
    control = implementation_control(predictions["A4"], c0, y, index, guard)
    base = {
        "schema_version": SCHEMA_VERSION,
        "split": "dev",
        "partition": "DEV-A",
        "nature": "descriptive decomposition on DEV-A (reused, nothing selected or tuned); "
        "not confirmatory; not a TEST result",
        "dev_a_count": len(ids),
        "class_1_count": int(y.sum()),
        "implementation_control": control,
        "instance_level_output_published": False,
    }
    if not control["passed"]:
        # Preregistration §2: stop before any decomposition; report only the divergence.
        base["decomposition_reported"] = False
        base["report_sha256"] = sha256_bytes(canonical_json(base))
        return base

    names = list(ARMS) + (["C0"] if c0 is not None else [])
    matrix = np.array([predictions[a] for a in ARMS] + ([c0] if c0 is not None else []))
    arms: dict[str, Any] = {}
    for a, arm in enumerate(names):
        by_cohort = _by_cohort(y, matrix[a], index)
        arms[arm] = {
            "macro_ba": float(np.mean([v["ba"] for v in by_cohort.values()])),
            "macro_sensitivity": float(np.mean([v["sensitivity"] for v in by_cohort.values()])),
            "macro_specificity": float(np.mean([v["specificity"] for v in by_cohort.values()])),
            "by_cohort": by_cohort,
        }
        arms[arm]["false_support_rate_macro"] = 1 - arms[arm]["macro_specificity"]
    for arm in ARMS:
        outcomes = [records[i][arm] for i in ids]
        abstained = [o for o in outcomes if not o.get("refused") and o.get("verdict") is None]
        arms[arm]["abstention_rate"] = len(abstained) / len(ids)
        arms[arm]["refused_requests"] = sum(1 for o in outcomes if o.get("refused"))
        answered = [
            "null" if o.get("verdict") is None else str(o["verdict"])
            for o in outcomes
            if not o.get("refused")
        ]
        arms[arm]["verdicts"] = {v: answered.count(v) for v in sorted(set(answered))}
        abstention_by_cohort = []
        for c in COHORTS:
            rows = [outcomes[k] for k in index[c]]
            abstention_by_cohort.append(
                sum(1 for o in rows if not o.get("refused") and o.get("verdict") is None)
                / len(rows)
            )
        arms[arm]["abstention_rate_macro"] = float(np.mean(abstention_by_cohort))

    macro_ba, macro_sens, macro_spec = _bootstrap(index, y, matrix, replicates, seed)
    # Abstention is not a function of the label: its interval comes from the same paired,
    # stratified resampling of records, computed here on the abstention indicator.
    abstain = np.array(
        [
            [
                int(not records[i][arm].get("refused") and records[i][arm].get("verdict") is None)
                for i in ids
            ]
            for arm in ARMS
        ]
    )
    abstain_macro = _stratified_mean_bootstrap(index, abstain, replicates, seed)
    f = names.index("F")
    for a, arm in enumerate(names):
        arms[arm]["macro_ba_ci95"] = _interval(macro_ba[:, a])
        arms[arm]["macro_sensitivity_ci95"] = _interval(macro_sens[:, a])
        arms[arm]["macro_specificity_ci95"] = _interval(macro_spec[:, a])
        arms[arm]["false_support_rate_macro_ci95"] = _interval(1 - macro_spec[:, a])
        if arm in ARMS:
            arms[arm]["abstention_rate_macro_ci95"] = _interval(abstain_macro[:, ARMS.index(arm)])
    decomposition: dict[str, Any] = {}
    for arm, component in COMPONENTS.items():
        a = names.index(arm)
        drop = macro_spec[:, f] - macro_spec[:, a]
        flips_down = int(np.sum((predictions["F"] == 1) & (predictions[arm] == 0)))
        flips_up = int(np.sum((predictions["F"] == 0) & (predictions[arm] == 1)))
        decomposition[arm] = {
            "component_changed": component,
            "delta_macro_ba_vs_F": arms[arm]["macro_ba"] - arms["F"]["macro_ba"],
            "interval": _interval(macro_ba[:, a] - macro_ba[:, f]),
            "specificity_difference_vs_F": arms[arm]["macro_specificity"]
            - arms["F"]["macro_specificity"],
            "specificity_difference_interval": _interval(macro_spec[:, a] - macro_spec[:, f]),
            "decision_flips": {"from_1_to_0": flips_down, "from_0_to_1": flips_up},
            "false_support_alert": _interval(drop)["lower_one_sided_95"] > SPECIFICITY_ALERT,
        }
    a4 = names.index("A4")
    a4_drop = macro_spec[:, f] - macro_spec[:, a4]
    control_arm = {
        "delta_macro_ba_vs_F": arms["A4"]["macro_ba"] - arms["F"]["macro_ba"],
        "interval": _interval(macro_ba[:, a4] - macro_ba[:, f]),
        "false_support_alert": _interval(a4_drop)["lower_one_sided_95"] > SPECIFICITY_ALERT,
    }
    explained = sum(v["delta_macro_ba_vs_F"] for v in decomposition.values())
    reference = (
        arms["C0"]["macro_ba"]
        if "C0" in arms
        else float(np.mean([PUBLISHED_C0_BA_POINTS[c] / 100 for c in COHORTS]))
    )
    loss = reference - arms["F"]["macro_ba"]
    report = dict(base)
    report.update(
        {
            "decomposition_reported": True,
            "arms": arms,
            "decomposition": decomposition,
            "control_arm_A4": control_arm,
            "served_path_loss": {
                "c0_minus_F_macro_ba": loss,
                "sum_of_deltas": explained,
                "interaction_unexplained": loss - explained,
                "c0_reference": "official_score_cache" if "C0" in arms else "published_macro",
            },
            "rule": {
                "verdict_mapping_class_1": sorted(POSITIVE_VERDICTS),
                "c0_threshold": C0_THRESHOLD,
                "specificity_alert_points": SPECIFICITY_ALERT,
                "bootstrap": {
                    "replicates": replicates,
                    "seed": seed,
                    "stratified_by": "dataset",
                    "paired": True,
                },
                "adoption_rule": None,
            },
        }
    )
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    return report


def _stratified_mean_bootstrap(
    index: Mapping[str, Any], values: Any, replicates: int, seed: int
) -> Any:
    """Macro mean of a per-record indicator, ``[replicates, arms]``, paired and stratified."""
    import numpy as np

    rng = np.random.Generator(np.random.PCG64(seed + 1))
    arms = values.shape[0]
    out = np.zeros((replicates, arms, len(index)))
    for c, (_, idx) in enumerate(sorted(index.items())):
        draw = rng.integers(0, len(idx), size=(replicates, len(idx)))
        for a in range(arms):
            out[:, a, c] = values[a][idx][draw].mean(axis=1)
    return out.mean(axis=2)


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
    parser.add_argument(
        "--official-score-cache",
        type=Path,
        help="official C0 score cache; omit only after it expired (published C0 control)",
    )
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
    cache = (
        decrypt_score_cache(json.loads(args.official_score_cache.read_text()), key=score_key)
        if args.official_score_cache is not None
        else None
    )
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    labels = decrypt_gold_label_cache(json.loads(args.gold_labels.read_text()), key=gold_key)
    # Cohorts only (no label) for the split and the coverage checks.
    dev_cohorts = {row["record_id"]: str(row["cohort"]) for row in labels["records"]}
    records, provenance = assemble(packages, dev_cohorts, manifest, cache)
    gold = {
        row["record_id"]: int(row["gold"] == "SUPPORTED")
        for row in labels["records"]
        if row["record_id"] in records
    }
    report = evaluate(records, gold, replicates=REPLICATES)
    report.pop("report_sha256")
    provenance["served_tree"] = args.served_tree
    report["provenance"] = provenance
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(args.output, canonical_json(report) + b"\n")
    # Workflow logs of this repository are public: print no result, only completion.
    print(json.dumps({"status": "served_path_decomposition_evaluation_complete"}))


if __name__ == "__main__":
    main()
