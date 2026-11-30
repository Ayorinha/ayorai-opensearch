#!/usr/bin/env python3
"""Calibration and uncertainty tools of FactCG Research 3.0 (experimental).

Post-hoc maps from a score s in [0, 1] to a probability, all fitted by maximum
likelihood on a calibration partition only (never on the data they are evaluated on):

* ``fit_temperature``: p = sigmoid(logit(s) / T), one parameter (Guo et al., 2017).
* ``fit_platt``: p = sigmoid(a * logit(s) + b) (Platt, 1999, on the logit of the score).
* ``fit_beta``: p = sigmoid(a * ln s - c * ln(1 - s) + b) (Kull, Silva Filho & Flach,
  2017). Contains the identity (a = c = 1, b = 0) and Platt-on-logit (a = c).

All three are monotone non-decreasing in s when the slope parameters are non-negative,
so they change calibration, not the ranking (AUROC is unchanged); a better ECE says
nothing about discrimination. Fitting is Newton-Raphson on the penalized log-likelihood
(small L2 on the slopes for numerical stability), deterministic, NumPy only.

Uncertainty and abstention:

* ``reliability_curve``: equal-mass bins (mean predicted, observed frequency, count).
* ``risk_coverage``: selective classification (Geifman & El-Yaniv, 2017): sort cases by
  a confidence, abstain on the least confident, and report the error (and balanced
  accuracy) of the cases kept, at each coverage.
* ``ivap_interval_width``: p1 - p0 of IVAP (Vovk et al., 2015): a wide interval means
  the calibration data say little about this score region, a natural "insufficient
  evidence" signal for abstention.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

EPS = 1e-6
L2 = 1e-6


def _clean(scores: Sequence[float], labels: Sequence[int] | None = None) -> tuple[Any, Any]:
    import numpy as np

    s = np.asarray(scores, dtype=float)
    if s.ndim != 1 or s.size == 0:
        raise ValueError("scores must be a non-empty one-dimensional sequence")
    if not np.all(np.isfinite(s)) or np.any((s < 0) | (s > 1)):
        raise ValueError("scores must be finite and in [0, 1]")
    if labels is None:
        return s, None
    y = np.asarray(labels)
    if y.shape != s.shape:
        raise ValueError("scores and labels must have the same length")
    if not np.all((y == 0) | (y == 1)):
        raise ValueError("labels must be 0 or 1")
    return s, y.astype(float)


def _features(name: str, s: Any) -> Any:
    import numpy as np

    c = np.clip(s, EPS, 1 - EPS)
    if name == "temperature":
        return np.log(c / (1 - c))[:, None]
    if name == "platt":
        return np.column_stack([np.log(c / (1 - c)), np.ones_like(c)])
    if name == "beta":
        return np.column_stack([np.log(c), -np.log(1 - c), np.ones_like(c)])
    raise ValueError(name)


def _newton(x: Any, y: Any, penalized: Any) -> Any:
    """Penalized logistic regression by Newton-Raphson; ``x`` holds any intercept column."""
    import numpy as np

    w = np.zeros(x.shape[1])
    w[0] = 1.0  # start at the identity map where it is defined
    for _ in range(100):
        z = np.clip(x @ w, -500, 500)
        p = 1 / (1 + np.exp(-z))
        gradient = x.T @ (p - y) + L2 * penalized * w
        hessian = (x * (p * (1 - p))[:, None]).T @ x + np.diag(L2 * penalized + 1e-12)
        step = np.linalg.solve(hessian, gradient)
        w -= step
        if np.max(np.abs(step)) < 1e-10:
            break
    return w


def fit(name: str, scores: Sequence[float], labels: Sequence[int]) -> dict[str, Any]:
    import numpy as np

    s, y = _clean(scores, labels)
    if y.min() == y.max():
        raise ValueError("calibration needs both classes")
    x = _features(name, s)
    # Slopes are lightly penalized, intercepts are not.
    penalized = np.array({"temperature": [1.0], "platt": [1.0, 0.0], "beta": [1.0, 1.0, 0.0]}[name])
    w = _newton(x, y, penalized)
    return {"method": name, "weights": [float(v) for v in w]}


def apply(model: dict[str, Any], scores: Sequence[float]) -> list[float]:
    import numpy as np

    s, _ = _clean(scores)
    z = _features(model["method"], s) @ np.asarray(model["weights"], dtype=float)
    return [float(v) for v in 1 / (1 + np.exp(-np.clip(z, -500, 500)))]


def fit_temperature(scores: Sequence[float], labels: Sequence[int]) -> dict[str, Any]:
    model = fit("temperature", scores, labels)
    model["temperature"] = 1.0 / model["weights"][0] if model["weights"][0] else math.inf
    return model


def fit_platt(scores: Sequence[float], labels: Sequence[int]) -> dict[str, Any]:
    return fit("platt", scores, labels)


def fit_beta(scores: Sequence[float], labels: Sequence[int]) -> dict[str, Any]:
    return fit("beta", scores, labels)


def proper_scores(probabilities: Sequence[float], labels: Sequence[int]) -> dict[str, float]:
    """Brier score and log loss (probabilities clipped to [1e-6, 1 - 1e-6] for the log)."""
    import numpy as np

    p, y = _clean(probabilities, labels)
    c = np.clip(p, EPS, 1 - EPS)
    return {
        "brier_score": float(np.mean((p - y) ** 2)),
        "log_loss": float(-np.mean(y * np.log(c) + (1 - y) * np.log(1 - c))),
    }


def reliability_curve(
    probabilities: Sequence[float], labels: Sequence[int], bins: int = 15
) -> dict[str, Any]:
    """Equal-mass bins in probability order; ECE is the count-weighted |gap|."""
    import numpy as np

    if bins < 1:
        raise ValueError("bins must be at least 1")
    p, y = _clean(probabilities, labels)
    order = np.argsort(p, kind="stable")
    rows = []
    for chunk in np.array_split(order, min(bins, p.size)):
        if chunk.size == 0:
            continue
        rows.append(
            {
                "mean_predicted": float(p[chunk].mean()),
                "observed": float(y[chunk].mean()),
                "count": int(chunk.size),
            }
        )
    ece = sum(r["count"] * abs(r["mean_predicted"] - r["observed"]) for r in rows) / p.size
    return {"bins": rows, "ece": float(ece)}


def risk_coverage(
    confidences: Sequence[float],
    predictions: Sequence[int],
    labels: Sequence[int],
    coverages: Sequence[float] = (1.0, 0.95, 0.9, 0.8, 0.7, 0.5),
) -> list[dict[str, Any]]:
    """Keep the most confident cases at each coverage; ties broken by original order."""
    import numpy as np

    conf = np.asarray(confidences, dtype=float)
    pred = np.asarray(predictions)
    y = np.asarray(labels)
    if not (conf.shape == pred.shape == y.shape) or conf.size == 0:
        raise ValueError("confidences, predictions and labels must be non-empty and aligned")
    if not np.all(np.isfinite(conf)):
        raise ValueError("confidences must be finite")
    order = np.argsort(-conf, kind="stable")
    rows = []
    for coverage in coverages:
        if not 0 < coverage <= 1:
            raise ValueError("coverage must be in (0, 1]")
        kept = order[: max(1, int(math.floor(coverage * conf.size + 1e-9)))]
        yk, pk = y[kept], pred[kept]
        pos, neg = yk == 1, yk == 0
        tpr = float(np.mean(pk[pos] == 1)) if pos.any() else None
        tnr = float(np.mean(pk[neg] == 0)) if neg.any() else None
        rows.append(
            {
                "coverage": coverage,
                "kept": int(kept.size),
                "risk": float(np.mean(pk != yk)),
                "balanced_accuracy": None if tpr is None or tnr is None else (tpr + tnr) / 2,
            }
        )
    return rows


def ivap_interval_width(
    calibration_scores: Sequence[float],
    calibration_labels: Sequence[int],
    query_scores: Sequence[float],
) -> list[float]:
    from scripts.benchmarks.phase1b.factcg_v2_eval import ivap_fast

    out = ivap_fast(calibration_scores, calibration_labels, query_scores)
    return [float(v) for v in out["p1"] - out["p0"]]
