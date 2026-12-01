#!/usr/bin/env python3
"""FactCG Next pilot: candidate verifiers on a public, non-benchmark set (CPU, reproducible).

Purpose: check that the candidate verifiers run under the project's pinned stack and
compare their ability to rank supported above unsupported claims (AUROC) on documents
that are not part of LLM-AggreFact. It is an external proxy: it does not estimate
LLM-AggreFact performance and selects nothing for the benchmark.

Data: a pinned DocNLI test parquet (tasksource/doc-nli, BSD), verified by SHA-256; a
seeded, class-stratified sample (``--per-class`` of each label). DocNLI is not in
LLM-AggreFact; caveats (DocNLI is in the training mix of the ModernBERT NLI checkpoint;
some DocNLI premises come from news summarization corpora) are reported with the result.

Verifiers: FactCG and MiniCheck through ``run_shard.run_inference`` (their pinned
official protocols), and two three-class NLI models through
``factcg_next_scorers.NliVerifier``. Fixed combinations, no fitting: E1 is the mean logit
of FactCG, MiniCheck and DeBERTa-NLI support; E2 is DeBERTa-NLI support minus
contradiction. Metrics: AUROC with a paired bootstrap interval of the difference to
FactCG, and balanced accuracy with a single threshold chosen by 5-fold cross-fitting.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b.factcg_v2_eval import _auroc  # noqa: E402

SEED = 20261203
REPLICATES = 2000


def sample(rows: Sequence[dict[str, Any]], per_class: int, seed: int) -> list[dict[str, Any]]:
    """Seeded, class-stratified sample; the order of the output is deterministic."""
    by_label: dict[str, list[int]] = {}
    for i, row in enumerate(rows):
        by_label.setdefault(str(row["label"]), []).append(i)
    if set(by_label) != {"entailment", "not_entailment"}:
        raise ValueError(f"unexpected labels {sorted(by_label)}")
    rng = random.Random(seed)
    chosen = []
    for label in sorted(by_label):
        if len(by_label[label]) < per_class:
            raise ValueError(f"not enough {label} rows")
        chosen += rng.sample(by_label[label], per_class)
    return [
        {
            "id": f"docnli-{i}",
            "doc": rows[i]["premise"],
            "claim": rows[i]["hypothesis"],
            "label": int(rows[i]["label"] == "entailment"),
        }
        for i in sorted(chosen)
    ]


def _logit(p: float) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def crossfit_thresholds(
    scores: Sequence[float], labels: Sequence[int], folds: int = 5
) -> tuple[list[int], list[float]]:
    """Fold of every pair and, per fold, the threshold maximizing BA on the other folds."""
    order = sorted(range(len(scores)), key=lambda i: (labels[i], i))
    fold = [0] * len(scores)
    for k, i in enumerate(order):
        fold[i] = k % folds
    thresholds = []
    for f in range(folds):
        train = [i for i in range(len(scores)) if fold[i] != f]
        pos = [i for i in train if labels[i] == 1]
        neg = [i for i in train if labels[i] == 0]
        candidates = sorted({scores[i] for i in train})
        best, best_ba = candidates[0] - 1e-9, -1.0
        for t in [candidates[0] - 1e-9, *candidates]:
            ba = (
                sum(scores[i] > t for i in pos) / len(pos)
                + sum(scores[i] <= t for i in neg) / len(neg)
            ) / 2
            if ba > best_ba:
                best, best_ba = t, ba
        thresholds.append(best)
    return fold, thresholds


def apply_thresholds(
    scores: Sequence[float], fold: Sequence[int], thresholds: Sequence[float]
) -> list[int]:
    return [int(s > thresholds[f]) for s, f in zip(scores, fold, strict=True)]


def crossfit_predictions(
    scores: Sequence[float], labels: Sequence[int], folds: int = 5
) -> list[int]:
    """One threshold per fold, chosen to maximize balanced accuracy on the other folds."""
    fold, thresholds = crossfit_thresholds(scores, labels, folds)
    return apply_thresholds(scores, fold, thresholds)


def balanced_accuracy(predictions: Sequence[int], labels: Sequence[int]) -> float:
    pos = [i for i in range(len(labels)) if labels[i] == 1]
    neg = [i for i in range(len(labels)) if labels[i] == 0]
    return (
        sum(predictions[i] for i in pos) / len(pos)
        + sum(1 - predictions[i] for i in neg) / len(neg)
    ) / 2


def crossfit_balanced_accuracy(
    scores: Sequence[float], labels: Sequence[int], folds: int = 5
) -> float:
    return balanced_accuracy(crossfit_predictions(scores, labels, folds), labels)


def confusion(predictions: Sequence[int], labels: Sequence[int]) -> dict[str, int]:
    pairs = list(zip(labels, predictions, strict=True))
    return {
        "tp": sum(y == 1 and p == 1 for y, p in pairs),
        "fn": sum(y == 1 and p == 0 for y, p in pairs),
        "fp": sum(y == 0 and p == 1 for y, p in pairs),
        "tn": sum(y == 0 and p == 0 for y, p in pairs),
    }


def mcnemar_exact(a_correct: Sequence[bool], b_correct: Sequence[bool]) -> dict[str, Any]:
    """Exact two-sided McNemar test on paired correctness (binomial on discordant pairs)."""
    only_a = sum(a and not b for a, b in zip(a_correct, b_correct, strict=True))
    only_b = sum(b and not a for a, b in zip(a_correct, b_correct, strict=True))
    n = only_a + only_b
    if n == 0:
        return {"only_a": 0, "only_b": 0, "p_value": 1.0}
    k = min(only_a, only_b)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return {"only_a": only_a, "only_b": only_b, "p_value": min(1.0, 2 * tail)}


def spearman(a: Sequence[float], b: Sequence[float]) -> float:
    """Spearman rank correlation with average ranks for ties."""

    def ranks(values: Sequence[float]) -> list[float]:
        order = sorted(range(len(values)), key=lambda i: values[i])
        out = [0.0] * len(values)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
                j += 1
            for k in range(i, j + 1):
                out[order[k]] = (i + j) / 2
            i = j + 1
        return out

    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb, strict=True))
    va = math.sqrt(sum((x - ma) ** 2 for x in ra))
    vb = math.sqrt(sum((y - mb) ** 2 for y in rb))
    return cov / (va * vb) if va and vb else 0.0


def paired_auroc_interval(
    a: Sequence[float], b: Sequence[float], labels: Sequence[int], replicates: int, seed: int
) -> list[float]:
    """Percentile 95% interval of AUROC(a) - AUROC(b), stratified by class."""
    rng = random.Random(seed)
    pos = [i for i, y in enumerate(labels) if y == 1]
    neg = [i for i, y in enumerate(labels) if y == 0]
    diffs = []
    for _ in range(replicates):
        idx = [rng.choice(pos) for _ in pos] + [rng.choice(neg) for _ in neg]
        y = [labels[i] for i in idx]
        diffs.append(_auroc(y, [a[i] for i in idx]) - _auroc(y, [b[i] for i in idx]))
    diffs.sort()
    return [diffs[int(0.025 * replicates)], diffs[int(0.975 * replicates) - 1]]


MODELS = ("factcg", "minicheck", "deberta-nli", "modernbert-nli")
REFERENCE = "factcg"


def ensembles(
    scores: dict[str, list[float]], contradiction: dict[str, list[float]]
) -> dict[str, list[float]]:
    """Fixed combinations decided before the pilot ran; nothing is fitted."""
    n = len(scores[REFERENCE])

    def mean_logit(members: Sequence[str]) -> list[float]:
        return [
            1 / (1 + math.exp(-sum(_logit(scores[m][i]) for m in members) / len(members)))
            for i in range(n)
        ]

    out = {
        "E1-mean-logit-factcg-minicheck-deberta": mean_logit(
            ("factcg", "minicheck", "deberta-nli")
        ),
        "E3-mean-logit-all-four": mean_logit(MODELS),
    }
    if "deberta-nli" in contradiction:
        out["E2-deberta-support-minus-contradiction"] = [
            (scores["deberta-nli"][i] - contradiction["deberta-nli"][i] + 1) / 2 for i in range(n)
        ]
    return out


def analyze(rows: list[dict[str, Any]], runs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    from scripts.benchmarks.phase1b.factcg_v2_eval import classification_metrics

    labels = [r["label"] for r in rows]
    ids = [r["id"] for r in rows]
    scores = {m: [runs[m]["support"][i] for i in ids] for m in MODELS}
    contradiction = {
        m: [runs[m]["contradiction"][i] for i in ids]
        for m in MODELS
        if runs[m].get("contradiction")
    }
    all_scores = scores | ensembles(scores, contradiction)
    predictions = {
        name: crossfit_predictions(values, labels) for name, values in all_scores.items()
    }
    correct = {
        name: [p == y for p, y in zip(predictions[name], labels, strict=True)]
        for name in predictions
    }
    long_doc = [len(r["doc"].split()) > 400 for r in rows]
    results = {}
    for name, values in all_scores.items():
        row = classification_metrics(labels, predictions[name]) | {
            "auroc": _auroc(labels, values),
            "confusion": confusion(predictions[name], labels),
            "auroc_by_document_length": {
                "le_400_words": _auroc(
                    [y for y, d in zip(labels, long_doc, strict=True) if not d],
                    [s for s, d in zip(values, long_doc, strict=True) if not d],
                ),
                "gt_400_words": _auroc(
                    [y for y, d in zip(labels, long_doc, strict=True) if d],
                    [s for s, d in zip(values, long_doc, strict=True) if d],
                ),
            },
        }
        if name != REFERENCE:
            row["auroc_minus_factcg_ci95"] = paired_auroc_interval(
                values, all_scores[REFERENCE], labels, REPLICATES, SEED
            )
            row["mcnemar_vs_factcg"] = mcnemar_exact(correct[name], correct[REFERENCE])
            row["spearman_with_factcg"] = spearman(values, all_scores[REFERENCE])
            ref_errors = [i for i, ok in enumerate(correct[REFERENCE]) if not ok]
            own_errors = [i for i, ok in enumerate(correct[name]) if not ok]
            both = set(ref_errors) & set(own_errors)
            row["errors"] = {
                "own": len(own_errors),
                "shared_with_factcg": len(both),
                "factcg_errors_corrected": len(ref_errors) - len(both),
                "jaccard_with_factcg": len(both) / len(set(ref_errors) | set(own_errors))
                if ref_errors or own_errors
                else 0.0,
            }
        results[name] = row
    any_correct = [any(correct[m][i] for m in MODELS) for i in range(len(rows))]
    return {
        "results": results,
        "all_four_wrong": sum(not ok for ok in any_correct),
        "oracle_any_of_four_correct_share": sum(any_correct) / len(rows),
        "long_documents_gt_400_words": sum(long_doc),
        "cost": {
            m: {
                "seconds_per_pair": runs[m]["seconds"] / len(rows),
                "peak_rss_mb": runs[m]["peak_rss_mb"],
                "windows_per_pair": runs[m].get("windows_per_pair"),
            }
            for m in MODELS
        },
    }


def _load_rows(data: Path, sha256: str, per_class: int) -> list[dict[str, Any]]:
    raw = data.read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise SystemExit("pilot data does not match the pinned SHA-256")
    import pyarrow.parquet as pq

    return sample(pq.read_table(data).to_pylist(), per_class, SEED)


VARIANTS = {
    "fixed": {"pinned_tokenizer": True, "per_claim_budget": True},
    "only-f1": {"pinned_tokenizer": True, "per_claim_budget": False},
    "only-f2": {"pinned_tokenizer": False, "per_claim_budget": True},
    "none": {"pinned_tokenizer": False, "per_claim_budget": False},
}


def score_model(rows: list[dict[str, Any]], model: str, variant: str = "fixed") -> dict[str, Any]:
    """Score every pair with one model; run one model per process for its peak memory."""
    from scripts.benchmarks.phase1b.factcg_v2 import resident_memory_mb

    started = time.perf_counter()
    out: dict[str, Any] = {"model": model}
    if model in ("factcg", "minicheck"):
        from scripts.benchmarks.phase1b.common import MODELS as PINNED
        from scripts.benchmarks.phase1b.run_shard import run_inference

        selected = [
            (r["id"], {"doc": r["doc"], "claim": r["claim"], "dataset": "DocNLI"}) for r in rows
        ]
        scored, operational = run_inference(selected, model_id=model)
        out["support"] = {row["record_id"]: float(row["score"]) for row in scored}
        out["contradiction"] = None
        out["windows_per_pair"] = operational["block_count"] / len(rows)
        out["revision"] = PINNED[model]["revision"]
    else:
        import os

        from scripts.benchmarks.phase1b.factcg_next_scorers import NLI_MODELS, NliVerifier
        from scripts.benchmarks.phase1b.run_shard import load_nltk_pin, prepare_nltk_runtime
        from scripts.benchmarks.phase1b.vendor_nltk import sent_tokenize

        prepare_nltk_runtime(load_nltk_pin(), Path(os.environ["PHASE1B_NLTK_DATA"]))
        fixes = VARIANTS[variant]
        verifier = NliVerifier(model, **fixes)
        out["variant"] = {"name": variant, **fixes}
        verdicts = {}
        latencies = []
        for r in rows:
            tick = time.perf_counter()
            verdicts[r["id"]] = verifier.score(r["doc"], r["claim"], sent_tokenize)
            latencies.append(time.perf_counter() - tick)
        ordered = sorted(latencies)
        out["latency_seconds"] = {
            "mean": sum(ordered) / len(ordered),
            "p50": ordered[len(ordered) // 2],
            "p95": ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))],
            "p99": ordered[min(len(ordered) - 1, int(0.99 * len(ordered)))],
        }
        out["support"] = {i: v.support for i, v in verdicts.items()}
        out["contradiction"] = {i: float(v.contradiction) for i, v in verdicts.items()}
        out["windows_per_pair"] = sum(v.windows for v in verdicts.values()) / len(rows)
        out["truncated_windows"] = sum(v.truncated_windows for v in verdicts.values())
        out["claims_truncated"] = sum(v.claim_truncated for v in verdicts.values())
        out["revision"] = NLI_MODELS[model]["revision"]
    out["seconds"] = time.perf_counter() - started
    out["peak_rss_mb"] = resident_memory_mb("VmHWM")
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("score", "analyze"))
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--per-class", type=int, default=200)
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--variant", choices=tuple(VARIANTS), default="fixed")
    parser.add_argument("--workdir", required=True, type=Path)
    args = parser.parse_args()
    rows = _load_rows(args.data, args.sha256, args.per_class)
    args.workdir.mkdir(parents=True, exist_ok=True)
    if args.command == "score":
        if not args.model:
            raise SystemExit("--model is required for score")
        if args.variant != "fixed" and args.model not in ("deberta-nli", "modernbert-nli"):
            raise SystemExit("F1/F2 variants apply to the three-class NLI adapter only")
        result = score_model(rows, args.model, args.variant)
        (args.workdir / f"scores-{args.model}.json").write_text(json.dumps(result, sort_keys=True))
        print(json.dumps({"model": args.model, "seconds": result["seconds"]}))
        return
    runs = {m: json.loads((args.workdir / f"scores-{m}.json").read_text()) for m in MODELS}
    report = {
        "schema_version": "factcg-next-pilot-v2",
        "nature": "external proxy on DocNLI; not LLM-AggreFact; selects nothing",
        "data_sha256": args.sha256,
        "sample": {"per_class": args.per_class, "seed": SEED, "n": len(rows)},
        "revisions": {m: runs[m]["revision"] for m in MODELS},
        "bootstrap": {"replicates": REPLICATES, "seed": SEED},
        "threshold": "one per fold, 5-fold cross-fitted on the pilot sample",
    } | analyze(rows, runs)
    (args.workdir / "pilot-report.json").write_text(json.dumps(report, indent=1, sort_keys=True))
    print(
        json.dumps({k: report[k] for k in ("all_four_wrong", "oracle_any_of_four_correct_share")})
    )


if __name__ == "__main__":
    main()
