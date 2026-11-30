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


def crossfit_balanced_accuracy(
    scores: Sequence[float], labels: Sequence[int], folds: int = 5
) -> float:
    """Balanced accuracy of one threshold per fold, chosen on the other folds."""
    order = sorted(range(len(scores)), key=lambda i: (labels[i], i))
    fold = {i: k % folds for k, i in enumerate(order)}
    predictions = [0] * len(scores)
    for f in range(folds):
        train = [i for i in range(len(scores)) if fold[i] != f]
        candidates = sorted({scores[i] for i in train})
        best, best_ba = candidates[0] - 1e-9, -1.0
        for t in [candidates[0] - 1e-9, *candidates]:
            pos = [i for i in train if labels[i] == 1]
            neg = [i for i in train if labels[i] == 0]
            ba = (
                sum(scores[i] > t for i in pos) / len(pos)
                + sum(scores[i] <= t for i in neg) / len(neg)
            ) / 2
            if ba > best_ba:
                best, best_ba = t, ba
        for i in range(len(scores)):
            if fold[i] == f:
                predictions[i] = int(scores[i] > best)
    pos = [i for i in range(len(labels)) if labels[i] == 1]
    neg = [i for i in range(len(labels)) if labels[i] == 0]
    return (
        sum(predictions[i] for i in pos) / len(pos)
        + sum(1 - predictions[i] for i in neg) / len(neg)
    ) / 2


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


def summarize(scores: dict[str, list[float]], labels: list[int], reference: str) -> dict[str, Any]:
    out = {}
    for name, values in scores.items():
        row = {
            "auroc": _auroc(labels, values),
            "balanced_accuracy_crossfit": crossfit_balanced_accuracy(values, labels),
        }
        if name != reference:
            row["auroc_minus_reference_ci95"] = paired_auroc_interval(
                values, scores[reference], labels, REPLICATES, SEED
            )
        out[name] = row
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--per-class", type=int, default=200)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    raw = args.data.read_bytes()
    if hashlib.sha256(raw).hexdigest() != args.sha256:
        raise SystemExit("pilot data does not match the pinned SHA-256")
    import pyarrow.parquet as pq

    from scripts.benchmarks.phase1b.factcg_next_scorers import NliVerifier
    from scripts.benchmarks.phase1b.run_shard import run_inference
    from scripts.benchmarks.phase1b.vendor_nltk import sent_tokenize

    rows = sample(pq.read_table(args.data).to_pylist(), args.per_class, SEED)
    labels = [r["label"] for r in rows]
    selected = [
        (r["id"], {"doc": r["doc"], "claim": r["claim"], "dataset": "DocNLI"}) for r in rows
    ]
    scores: dict[str, list[float]] = {}
    contradiction: dict[str, list[float]] = {}
    seconds: dict[str, float] = {}
    for model_id in ("factcg", "minicheck"):
        started = time.perf_counter()
        scored, _ = run_inference(selected, model_id=model_id)
        by_id = {row["record_id"]: row["score"] for row in scored}
        scores[model_id] = [float(by_id[r["id"]]) for r in rows]
        seconds[model_id] = time.perf_counter() - started
    for name in ("deberta-nli", "modernbert-nli"):
        started = time.perf_counter()
        verifier = NliVerifier(name)
        verdicts = [verifier.score(r["doc"], r["claim"], sent_tokenize) for r in rows]
        scores[name] = [v.support for v in verdicts]
        contradiction[name] = [float(v.contradiction) for v in verdicts]
        seconds[name] = time.perf_counter() - started
    scores["E1-mean-logit"] = [
        1
        / (
            1
            + math.exp(
                -sum(_logit(scores[m][i]) for m in ("factcg", "minicheck", "deberta-nli")) / 3
            )
        )
        for i in range(len(rows))
    ]
    scores["E2-deberta-support-minus-contradiction"] = [
        (scores["deberta-nli"][i] - contradiction["deberta-nli"][i] + 1) / 2
        for i in range(len(rows))
    ]
    report = {
        "schema_version": "factcg-next-pilot-v1",
        "nature": "external proxy on DocNLI; not LLM-AggreFact; selects nothing",
        "data_sha256": args.sha256,
        "sample": {"per_class": args.per_class, "seed": SEED, "n": len(rows)},
        "reference": "factcg",
        "results": summarize(scores, labels, "factcg"),
        "seconds_per_pair": {name: s / len(rows) for name, s in seconds.items()},
        "bootstrap": {"replicates": REPLICATES, "seed": SEED},
        "caveats": [
            "DocNLI is in the training mix of tasksource/ModernBERT-large-nli",
            "some DocNLI premises come from news summarization corpora",
            "CPU float32, 4 threads; latency is indicative only",
        ],
    }
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report["results"], indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
