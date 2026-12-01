#!/usr/bin/env python3
"""FactCG Next, studies N7 and N8 on DEV-A (approved preregistration; execution remains gated).

Preregistration: docs/benchmarks/PREREG-FACTCG-NEXT-N7-N8-DEVA.md. The approval records
the fixed method only; execution still requires a reviewed protected workflow, a separate
dispatch and approval in the maintainer Environment. Experimental line: no effect on the
official FactCG.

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
    MANIFEST_SCHEMA_VERSION,
    RECORD_ID_METHOD,
    atomic_write_bytes,
    canonical_json,
    sha256_bytes,
)
from scripts.benchmarks.phase1b.error_analysis import crossfit_predictions  # noqa: E402
from scripts.benchmarks.phase1b.factcg_next_scorers import NLI_MODELS  # noqa: E402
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


def validate_probabilities(values: Sequence[float], name: str = "probabilities") -> list[float]:
    out: list[float] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must contain numeric probabilities")
        number = float(value)
        if not math.isfinite(number) or not 0.0 <= number <= 1.0:
            raise ValueError(f"{name} must contain finite values in [0, 1]")
        out.append(number)
    return out


def bootstrap_p_one_sided(replicates: Sequence[float]) -> float:
    values = [float(value) for value in replicates]
    if not values or any(not math.isfinite(value) for value in values):
        raise ValueError("bootstrap replicates must be non-empty and finite")
    return (1 + sum(value <= 0 for value in values)) / (1 + len(values))


def holm(p_values: Mapping[str, float], alpha: float = 0.05) -> dict[str, dict[str, Any]]:
    if not 0 < alpha < 1:
        raise ValueError("alpha must be in (0, 1)")
    values = {name: float(value) for name, value in p_values.items()}
    if any(not math.isfinite(value) or not 0 <= value <= 1 for value in values.values()):
        raise ValueError("p-values must be finite and in [0, 1]")
    order = sorted(values, key=lambda name: (values[name], name))
    result: dict[str, dict[str, Any]] = {}
    adjusted = 0.0
    reject = True
    total = len(order)
    for index, name in enumerate(order):
        adjusted = max(adjusted, min(1.0, (total - index) * values[name]))
        reject = reject and values[name] <= alpha / (total - index)
        result[name] = {"p": values[name], "adjusted_p": adjusted, "rejected": reject}
    return result


def preregistration_approved(text: str, approval_prefix: str = APPROVAL_LINE) -> bool:
    from datetime import date

    states: list[str] = []
    in_fence = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("```") or line.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence or line.startswith(">"):
            continue
        if line.startswith("**Estado:**"):
            states.append(line)
    if len(states) != 1:
        return False
    prefix = approval_prefix + " em "
    line = states[0]
    if not line.startswith(prefix) or not line.endswith("."):
        return False
    try:
        date.fromisoformat(line[len(prefix) : -1])
    except ValueError:
        return False
    return True


def pooled_crossfit_predictions(
    ids: Sequence[str], cohorts: Sequence[str], labels: Sequence[int], scores: Sequence[float]
) -> list[int]:
    """Same Calibration V2 folds, with one pooled threshold fitted outside each fold."""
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


def evaluate_protected_artifacts(
    manifest: Mapping[str, Any],
    score_cache_envelope: Mapping[str, Any],
    gold_cache_envelope: Mapping[str, Any],
    nli_envelopes: Mapping[str, Mapping[str, Any]],
    n0_report: Mapping[str, Any],
    *,
    source_run_id: str,
    workflow_run_id: str,
    workflow_code_sha: str,
    score_key: bytes,
    gold_key: bytes,
    replicates: int = REPLICATES,
) -> dict[str, Any]:
    """Join DEV-A-only scores and labels in memory after the N0 screen has completed."""
    from scripts.benchmarks.phase1b.encrypt_artifact import decrypt_bytes
    from scripts.benchmarks.phase1b.score_cache import (
        decrypt_gold_label_cache,
        decrypt_score_cache,
    )

    if score_key == gold_key:
        raise ValueError("gold-label and score-cache encryption keys must be distinct")
    manifest_body = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if manifest.get("manifest_sha256") != sha256_bytes(canonical_json(manifest_body)):
        raise ValueError("DEV manifest digest verification failed")
    if (
        manifest.get("split") != "dev"
        or manifest.get("schema_version") != MANIFEST_SCHEMA_VERSION
        or manifest.get("record_id_method") != RECORD_ID_METHOD
    ):
        raise ValueError("only current inference-only DEV artifacts are accepted")

    score_metadata = score_cache_envelope.get("metadata") or {}
    gold_metadata = gold_cache_envelope.get("metadata") or {}
    if score_metadata != {
        "run_id": source_run_id,
        "split": "dev",
        "model_revision": "multi-model-score-cache",
        "shard_id": "dev-score-cache",
        "dataset_revision": manifest["dataset_revision"],
        "code_sha": manifest["code_sha"],
    }:
        raise ValueError("baseline score-cache envelope provenance mismatch")
    if gold_metadata != {
        "run_id": source_run_id,
        "split": "dev",
        "model_revision": "gold-labels",
        "shard_id": "dev-gold-labels",
        "dataset_revision": manifest["dataset_revision"],
        "code_sha": manifest["code_sha"],
    }:
        raise ValueError("gold-label envelope provenance mismatch")
    cache = decrypt_score_cache(dict(score_cache_envelope), key=score_key)
    labels = decrypt_gold_label_cache(dict(gold_cache_envelope), key=gold_key)
    for name, payload in (("score cache", cache), ("gold-label cache", labels)):
        if (
            str(payload.get("source_run_id")) != source_run_id
            or payload.get("manifest_sha256") != manifest.get("manifest_sha256")
            or payload.get("record_count") != manifest.get("sample_count")
        ):
            raise ValueError(f"{name} does not match the pinned DEV source run and manifest")
    if cache.get("source_code_sha") != manifest.get("code_sha"):
        raise ValueError("baseline score cache source code SHA does not match the manifest")
    if not {"factcg", "minicheck"}.issubset(cache.get("models", {})):
        raise ValueError("baseline cache must contain FactCG and MiniCheck scores")

    model_packages: dict[str, dict[str, Any]] = {}
    provenance: dict[str, dict[str, str]] = {}
    for model in ("deberta-nli", "modernbert-nli"):
        if model not in nli_envelopes:
            raise ValueError(f"missing encrypted NLI artifact for {model}")
        envelope = dict(nli_envelopes[model])
        metadata = envelope.get("metadata") or {}
        spec = NLI_MODELS[model]
        expected_metadata = {
            "run_id": workflow_run_id,
            "split": "dev",
            "model_revision": spec["revision"],
            "shard_id": model,
            "dataset_revision": manifest["dataset_revision"],
            "code_sha": workflow_code_sha,
        }
        if metadata != expected_metadata:
            raise ValueError(f"encrypted NLI provenance mismatch for {model}")
        private = json.loads(decrypt_bytes(envelope, key=score_key))
        if (
            private.get("schema_version") != "phase1b-factcg-next-nli-dev-a-v1"
            or private.get("split") != "dev"
            or private.get("partition") != "DEV-A only"
            or private.get("model") != model
            or private.get("model_repo") != spec["repo"]
            or private.get("model_id") != model
            or private.get("shard_id") != model
            or private.get("model_revision") != spec["revision"]
            or private.get("dataset_revision") != manifest["dataset_revision"]
            or private.get("dataset_sha256") != manifest.get("dataset_sha256")
            or private.get("source_run_id") != source_run_id
            or private.get("source_code_sha") != manifest.get("code_sha")
            or private.get("code_sha") != workflow_code_sha
            or private.get("document_count") != private.get("dev_a_count")
            or private.get("record_count") != private.get("dev_a_count")
            or private.get("instance_level_output_published") is not False
        ):
            raise ValueError(f"private NLI package provenance mismatch for {model}")
        model_packages[model] = private
        provenance[model] = {
            "repo": spec["repo"],
            "revision": spec["revision"],
        }

    first = model_packages["deberta-nli"]
    second = model_packages["modernbert-nli"]
    all_ids = list(first["all_dev_ids"])
    all_cohorts = list(first["all_dev_cohorts"])
    manifest_ids = [
        str(record_id)
        for shard in manifest.get("shards", [])
        for record_id in shard.get("record_ids", [])
    ]
    if (
        set(all_ids) != set(manifest_ids)
        or len(manifest_ids) != manifest.get("sample_count")
        or all_ids != list(second["all_dev_ids"])
        or all_cohorts != list(second["all_dev_cohorts"])
        or len(all_ids) != manifest.get("sample_count")
        or len(set(all_ids)) != len(all_ids)
    ):
        raise ValueError("NLI model outputs disagree on the full DEV identity manifest")
    split, split_sha = split_dev_a_b(all_ids, all_cohorts)
    if (
        first.get("split_mapping_sha256") != split_sha
        or second.get("split_mapping_sha256") != split_sha
    ):
        raise ValueError("NLI outputs do not match the frozen DEV-A/DEV-B partition")

    expected_dev_a = {record_id for record_id, part in split.items() if part == "DEV-A"}
    nli_rows: dict[str, dict[str, dict[str, Any]]] = {}
    cohort_by_id = dict(zip(all_ids, all_cohorts, strict=True))
    for model, package in model_packages.items():
        rows = package.get("records")
        if not isinstance(rows, list):
            raise ValueError(f"NLI records are missing for {model}")
        expected_fields = {
            "record_id",
            "cohort",
            "support",
            "contradiction",
            "windows",
            "truncated_windows",
            "claim_truncated",
        }
        if any(not isinstance(row, dict) or set(row) != expected_fields for row in rows):
            raise ValueError(f"{model} output contains unexpected NLI record fields")
        indexed = {row["record_id"]: row for row in rows}
        if len(indexed) != len(rows) or set(indexed) != expected_dev_a:
            raise ValueError(f"{model} output must cover DEV-A exactly once and no DEV-B")
        if any(
            indexed[record_id].get("cohort") != cohort_by_id[record_id] for record_id in indexed
        ):
            raise ValueError(f"{model} output cohort does not match the DEV manifest")
        nli_rows[model] = indexed

    baseline: dict[str, dict[str, float]] = {}
    for model in ("factcg", "minicheck"):
        selected = [
            row for row in cache["models"][model]["records"] if row["record_id"] in expected_dev_a
        ]
        if any(row["cohort"] != cohort_by_id[row["record_id"]] for row in selected):
            raise ValueError(f"baseline {model} cohort does not match the DEV manifest")
        baseline[model] = {row["record_id"]: float(row["score"]) for row in selected}
        if set(baseline[model]) != expected_dev_a:
            raise ValueError(f"baseline {model} cache does not cover DEV-A exactly")

    label_by_id = {
        row["record_id"]: row for row in labels["records"] if row["record_id"] in expected_dev_a
    }
    if set(label_by_id) != expected_dev_a:
        raise ValueError("gold-label cache does not cover DEV-A exactly")
    records: dict[str, dict[str, Any]] = {}
    for record_id in sorted(expected_dev_a):
        cohort = cohort_by_id[record_id]
        if label_by_id[record_id]["cohort"] != cohort:
            raise ValueError("gold-label cohort does not match DEV manifest")
        scores = {
            "factcg": baseline["factcg"][record_id],
            "minicheck": baseline["minicheck"][record_id],
            "deberta_nli": float(nli_rows["deberta-nli"][record_id]["support"]),
            "modernbert_nli": float(nli_rows["modernbert-nli"][record_id]["support"]),
        }
        records[record_id] = {"cohort": cohort, "scores": scores}
    gold = {
        record_id: int(label_by_id[record_id]["gold"] == "SUPPORTED")
        for record_id in expected_dev_a
    }

    from scripts.benchmarks.phase1b.factcg_next_n0 import (
        DOCNLI_REPO,
        DOCNLI_REVISION,
        DOCNLI_TRAIN_EXAMPLES,
    )

    training_source = n0_report.get("training_source") or {}
    if (
        training_source.get("repo") != DOCNLI_REPO
        or training_source.get("revision") != DOCNLI_REVISION
        or training_source.get("split") != "train"
        or training_source.get("model_training_snapshot_disclosed") is not False
        or "does not disclose the exact checkpoint training commit"
        not in str(training_source.get("snapshot_status", "")).lower()
        or training_source.get("examples") != DOCNLI_TRAIN_EXAMPLES
        or not isinstance(training_source.get("unique_premises"), int)
        or training_source.get("unique_premises", 0) <= 0
        or not isinstance(training_source.get("premise_ngram_count"), int)
        or training_source.get("premise_ngram_count", 0) <= 0
        or not isinstance(training_source.get("files"), list)
        or len(training_source["files"]) != 4
    ):
        raise ValueError("N0 report does not use the pinned DocNLI training snapshot")
    if (
        n0_report.get("schema_version") != "phase1b-factcg-next-n0-docnli-overlap-v1"
        or n0_report.get("source_run_id") != source_run_id
        or n0_report.get("source_code_sha") != manifest.get("code_sha")
        or n0_report.get("dataset_revision") != manifest.get("dataset_revision")
        or n0_report.get("split_mapping_sha256") != split_sha
        or n0_report.get("partition") != "DEV-A only"
        or n0_report.get("instance_level_output_published") is not False
    ):
        raise ValueError("N0 contamination report is missing or does not match DEV-A")
    n0_body = {key: value for key, value in n0_report.items() if key != "report_sha256"}
    if n0_report.get("report_sha256") != sha256_bytes(canonical_json(n0_body)):
        raise ValueError("N0 contamination report digest verification failed")

    report = evaluate(records, gold, all_ids, all_cohorts, replicates=replicates)
    report["source_run_id"] = source_run_id
    report["source_manifest_sha256"] = manifest["manifest_sha256"]
    report["nli_provenance"] = provenance
    report["contamination_n0"] = dict(n0_report)
    report["report_sha256"] = sha256_bytes(
        canonical_json({key: value for key, value in report.items() if key != "report_sha256"})
    )
    serialized = json.dumps(report, sort_keys=True)
    if (
        "record_id" in serialized
        or '"records"' in serialized
        or '"gold"' in serialized
        or "instance_level_output_published" not in serialized
    ):
        raise ValueError("evaluation report contains instance-level or label data")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--score-cache", required=True, type=Path)
    parser.add_argument("--gold-label-cache", required=True, type=Path)
    parser.add_argument("--nli-dir", required=True, type=Path)
    parser.add_argument("--n0-report", required=True, type=Path)
    parser.add_argument("--source-run-id", required=True)
    parser.add_argument("--workflow-run-id", required=True)
    parser.add_argument("--workflow-code-sha", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    require_approved_preregistration()
    from scripts.benchmarks.phase1b.encrypt_artifact import decode_key

    score_key = decode_key()
    gold_key = decode_key(os.environ.get("PHASE1B_GOLD_LABEL_ENCRYPTION_KEY"))
    envelopes = {
        "deberta-nli": json.loads((args.nli_dir / "deberta-nli.json").read_text(encoding="utf-8")),
        "modernbert-nli": json.loads(
            (args.nli_dir / "modernbert-nli.json").read_text(encoding="utf-8")
        ),
    }
    report = evaluate_protected_artifacts(
        json.loads(args.manifest.read_text(encoding="utf-8")),
        json.loads(args.score_cache.read_text(encoding="utf-8")),
        json.loads(args.gold_label_cache.read_text(encoding="utf-8")),
        envelopes,
        json.loads(args.n0_report.read_text(encoding="utf-8")),
        source_run_id=args.source_run_id,
        workflow_run_id=args.workflow_run_id,
        workflow_code_sha=args.workflow_code_sha,
        score_key=score_key,
        gold_key=gold_key,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(args.output, canonical_json(report) + b"\\n")
    print(
        json.dumps(
            {
                "status": "evaluated",
                "partition": "DEV-A only",
                "qualifying": report["qualifying"],
                "report_sha256": report["report_sha256"],
                "instance_level_output_published": False,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
