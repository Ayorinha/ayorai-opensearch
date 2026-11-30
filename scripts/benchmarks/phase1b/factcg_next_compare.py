#!/usr/bin/env python3
"""Compare two runs of the FactCG Next pilot on the same pairs (before and after fixes).

Inputs are two pilot work directories with ``scores-<model>.json`` files for the same
pinned sample. For each model: accuracy, balanced accuracy, macro precision, macro recall,
macro F1, per-class F1 and AUROC before and after, the absolute and relative change,
how many predictions were corrected, worsened or unchanged (per class), the exact
McNemar test on paired correctness, and paired bootstrap 95% intervals (class-stratified,
same seed) of the change in balanced accuracy and AUROC. Three threshold policies are
reported, because re-fitting thresholds on each run turns tiny score changes into
prediction flips (observed: 14 of 15 flips of the first comparison came from pairs whose
score did not change):

* ``refit``: thresholds cross-fitted inside each run (the pilot's own procedure);
* ``frozen_before``: the before-run's per-fold thresholds applied to both runs, so every
  flip is caused by a score change;
* ``fixed_0_5``: one threshold of 0.5 for both runs.
Also: the largest absolute score change and how many pairs changed score at all, which
separates a real effect from floating-point noise.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b import factcg_next_pilot as pilot  # noqa: E402
from scripts.benchmarks.phase1b.factcg_v2_eval import _auroc, classification_metrics  # noqa: E402

SCORE_TOLERANCE = 1e-6


def _metrics(
    labels: Sequence[int], scores: Sequence[float], predictions: Sequence[int]
) -> dict[str, Any]:
    m = classification_metrics(labels, predictions)
    sup, ns = m["supported"], m["not_supported"]
    precisions = [v for v in (sup["precision"], ns["precision"]) if v is not None]
    return {
        "accuracy": m["accuracy"],
        "balanced_accuracy": m["balanced_accuracy"],
        "macro_precision": sum(precisions) / len(precisions) if precisions else None,
        "macro_recall": (sup["recall"] + ns["recall"]) / 2,
        "macro_f1": m["macro_f1"],
        "f1_supported": sup["f1"],
        "f1_not_supported": ns["f1"],
        "auroc": _auroc(list(labels), list(scores)),
        "confusion": pilot.confusion(predictions, labels),
    }


def paired_bootstrap(
    labels: Sequence[int],
    before: tuple[Sequence[float], Sequence[int]],
    after: tuple[Sequence[float], Sequence[int]],
    replicates: int,
    seed: int,
) -> dict[str, list[float]]:
    """Class-stratified paired bootstrap of the change in BA and in AUROC."""
    rng = random.Random(seed)
    pos = [i for i, y in enumerate(labels) if y == 1]
    neg = [i for i, y in enumerate(labels) if y == 0]
    d_ba, d_auc = [], []
    for _ in range(replicates):
        idx = [rng.choice(pos) for _ in pos] + [rng.choice(neg) for _ in neg]
        y = [labels[i] for i in idx]
        d_ba.append(
            pilot.balanced_accuracy([after[1][i] for i in idx], y)
            - pilot.balanced_accuracy([before[1][i] for i in idx], y)
        )
        d_auc.append(_auroc(y, [after[0][i] for i in idx]) - _auroc(y, [before[0][i] for i in idx]))
    out = {}
    for name, values in (("balanced_accuracy", d_ba), ("auroc", d_auc)):
        values.sort()
        out[name] = [values[int(0.025 * replicates)], values[int(0.975 * replicates) - 1]]
    return out


def _policy(
    labels: Sequence[int],
    s0: Sequence[float],
    s1: Sequence[float],
    p0: Sequence[int],
    p1: Sequence[int],
    replicates: int,
) -> dict[str, Any]:
    m0, m1 = _metrics(labels, s0, p0), _metrics(labels, s1, p1)
    change = {}
    for key, v0 in m0.items():
        if key == "confusion" or v0 is None or m1[key] is None:
            continue
        change[key] = {
            "absolute_points": 100 * (m1[key] - v0),
            "relative_percent": 100 * (m1[key] - v0) / v0 if v0 else None,
        }
    ok0 = [p == y for p, y in zip(p0, labels, strict=True)]
    ok1 = [p == y for p, y in zip(p1, labels, strict=True)]
    flips = {}
    for cls in (0, 1):
        members = [k for k, y in enumerate(labels) if y == cls]
        flips[f"label_{cls}"] = {
            "corrected": sum(ok1[k] and not ok0[k] for k in members),
            "worsened": sum(ok0[k] and not ok1[k] for k in members),
            "unchanged": sum(ok0[k] == ok1[k] for k in members),
        }
    return {
        "before": m0,
        "after": m1,
        "change": change,
        "predictions": flips,
        "mcnemar_after_vs_before": pilot.mcnemar_exact(ok1, ok0),
        "paired_bootstrap_ci95_after_minus_before": paired_bootstrap(
            labels, (s0, p0), (s1, p1), replicates, pilot.SEED
        ),
    }


def compare_model(
    rows: Sequence[dict[str, Any]], before: dict[str, Any], after: dict[str, Any], replicates: int
) -> dict[str, Any]:
    ids = [r["id"] for r in rows]
    labels = [r["label"] for r in rows]
    s0 = [before["support"][i] for i in ids]
    s1 = [after["support"][i] for i in ids]
    fold, frozen = pilot.crossfit_thresholds(s0, labels)
    policies = {
        "refit": (pilot.crossfit_predictions(s0, labels), pilot.crossfit_predictions(s1, labels)),
        "frozen_before": (
            pilot.apply_thresholds(s0, fold, frozen),
            pilot.apply_thresholds(s1, fold, frozen),
        ),
        "fixed_0_5": ([int(s > 0.5) for s in s0], [int(s > 0.5) for s in s1]),
    }
    diffs = [abs(a - b) for a, b in zip(s0, s1, strict=True)]
    changed = [d > SCORE_TOLERANCE for d in diffs]
    out: dict[str, Any] = {
        "policies": {
            name: _policy(labels, s0, s1, p0, p1, replicates) for name, (p0, p1) in policies.items()
        },
        "scores_changed": sum(changed),
        "max_abs_score_change": max(diffs),
        "changed_pairs": [
            {"id": ids[k], "label": labels[k], "before": s0[k], "after": s1[k]}
            for k in range(len(ids))
            if changed[k]
        ],
    }
    refit0, refit1 = policies["refit"]
    out["refit_flips_with_unchanged_score"] = sum(
        a != b and not c for a, b, c in zip(refit0, refit1, changed, strict=True)
    )
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--per-class", type=int, default=200)
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--after", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    rows = pilot._load_rows(args.data, args.sha256, args.per_class)
    report = {"schema_version": "factcg-next-compare-v1", "n": len(rows), "models": {}}
    for model in pilot.MODELS:
        before = json.loads((args.before / f"scores-{model}.json").read_text())
        after = json.loads((args.after / f"scores-{model}.json").read_text())
        report["models"][model] = compare_model(rows, before, after, pilot.REPLICATES)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=1, sort_keys=True))
    print(json.dumps({m: r["scores_changed"] for m, r in report["models"].items()}))


if __name__ == "__main__":
    main()
