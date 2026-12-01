#!/usr/bin/env python3
"""Statistical helpers of FactCG Research 3.0 (experimental line, no official effect).

Small, dependency-light functions used by the Research 3.0 studies. They never change
the decision rules of earlier preregistrations; they only add what those studies did
not compute:

* ``validate_probabilities`` / ``validate_labels``: refuse NaN, infinities, values
  outside [0, 1] and non-binary labels instead of letting them propagate silently.
* ``holm``: Holm's step-down adjustment (Holm, 1979). It controls the family-wise error
  rate under any dependence, like Bonferroni, and is uniformly at least as powerful.
  Proposed for future multi-comparison studies; never applied retroactively.
* ``one_sided_lower_bound``: the percentile lower bound of paired bootstrap replicates,
  with the same index rule as ``factcg_v2_confirm`` (sorted replicates, index
  ``floor(alpha * B)``).
* ``cohort_heterogeneity``: Cochran's Q and Higgins-Thompson I^2 of per-dataset
  effects, with inverse-variance weights from the bootstrap. Descriptive only: it says
  whether a pooled gain hides datasets that move in opposite directions.
* ``approximate_power``: normal-approximation power of a one-sided test, used to state
  before a study what a given effect and standard error can detect.
* ``binormal_ba_ceiling`` / ``auroc_needed_for_ba``: under equal-variance binormal scores
  (separation d), AUROC = Phi(d / sqrt 2) and the best single threshold gives balanced
  accuracy Phi(d / 2). So the ranking quality of a score bounds what any threshold can
  reach; reaching a balanced accuracy b needs AUROC Phi(sqrt 2 * Phi^-1(b)). It is an
  approximation (real score distributions are not binormal), used to reason about
  ceilings, never to report results.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any


def _finite(values: Sequence[float], name: str) -> list[float]:
    out = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name}: non-numeric value {value!r}")
        if not math.isfinite(float(value)):
            raise ValueError(f"{name}: non-finite value {value!r}")
        out.append(float(value))
    return out


def validate_probabilities(values: Sequence[float], name: str = "probabilities") -> list[float]:
    """Finite values in [0, 1]; anything else is an error, never clipped silently."""
    out = _finite(values, name)
    bad = [v for v in out if v < 0.0 or v > 1.0]
    if bad:
        raise ValueError(f"{name}: {len(bad)} value(s) outside [0, 1], e.g. {bad[0]!r}")
    return out


def validate_labels(values: Sequence[int], name: str = "labels") -> list[int]:
    """Binary labels 0/1 (booleans are refused to catch type mistakes)."""
    out = []
    for value in values:
        if isinstance(value, bool) or value not in (0, 1):
            raise ValueError(f"{name}: labels must be 0 or 1, got {value!r}")
        out.append(int(value))
    return out


def holm(p_values: Mapping[str, float], alpha: float = 0.05) -> dict[str, dict[str, Any]]:
    """Holm step-down: adjusted p-values and rejections at family-wise level ``alpha``.

    Adjusted p of the k-th smallest (1-based) is max over j <= k of
    min(1, (m - j + 1) * p_(j)); hypotheses are rejected while p_(k) <= alpha/(m-k+1).
    Ties are ordered by name so the result does not depend on dict order.
    """
    if not 0 < alpha < 1:
        raise ValueError("alpha must be in (0, 1)")
    values = {name: _finite([p], f"p-value of {name}")[0] for name, p in p_values.items()}
    for name, p in values.items():
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"p-value of {name} outside [0, 1]")
    order = sorted(values, key=lambda n: (values[n], n))
    m = len(order)
    out: dict[str, dict[str, Any]] = {}
    running = 0.0
    still_rejecting = True
    for k, name in enumerate(order):
        running = max(running, min(1.0, (m - k) * values[name]))
        still_rejecting = still_rejecting and values[name] <= alpha / (m - k)
        out[name] = {"p": values[name], "adjusted_p": running, "rejected": still_rejecting}
    return out


def one_sided_lower_bound(replicates: Sequence[float], alpha: float = 0.05) -> float:
    """Percentile lower bound at level 1 - alpha of bootstrap replicates."""
    if not 0 < alpha < 1:
        raise ValueError("alpha must be in (0, 1)")
    ordered = sorted(_finite(replicates, "replicates"))
    if not ordered:
        raise ValueError("no replicates")
    return ordered[int(alpha * len(ordered))]


def bootstrap_p_one_sided(replicates: Sequence[float]) -> float:
    """Share of replicates at or below zero (one-sided bootstrap p for 'effect > 0')."""
    values = _finite(replicates, "replicates")
    if not values:
        raise ValueError("no replicates")
    return (1 + sum(v <= 0 for v in values)) / (1 + len(values))


def cohort_heterogeneity(
    effects: Mapping[str, float], standard_errors: Mapping[str, float]
) -> dict[str, Any]:
    """Cochran's Q and I^2 of per-cohort effects (inverse-variance weights).

    Cohorts whose standard error is zero carry no sampling information (for example a
    dataset where both rules make identical decisions) and are excluded from Q; they
    are listed so the exclusion is visible.
    """
    if set(effects) != set(standard_errors):
        raise ValueError("effects and standard errors must cover the same cohorts")
    used, excluded = {}, []
    for cohort in sorted(effects):
        effect = _finite([effects[cohort]], f"effect of {cohort}")[0]
        se = _finite([standard_errors[cohort]], f"standard error of {cohort}")[0]
        if se < 0:
            raise ValueError(f"negative standard error for {cohort}")
        if se == 0:
            excluded.append(cohort)
            continue
        used[cohort] = (effect, 1.0 / se**2)
    if len(used) < 2:
        return {"q": None, "df": 0, "i2": None, "pooled": None, "excluded": excluded}
    total = sum(w for _, w in used.values())
    pooled = sum(e * w for e, w in used.values()) / total
    q = sum(w * (e - pooled) ** 2 for e, w in used.values())
    df = len(used) - 1
    i2 = max(0.0, (q - df) / q) if q > 0 else 0.0
    return {"q": q, "df": df, "i2": i2, "pooled": pooled, "excluded": excluded}


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _normal_quantile(p: float) -> float:
    """Inverse normal CDF by bisection (no SciPy dependency; 1e-12 accuracy)."""
    if not 0 < p < 1:
        raise ValueError("p must be in (0, 1)")
    low, high = -40.0, 40.0
    for _ in range(200):
        mid = (low + high) / 2
        if _normal_cdf(mid) < p:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def approximate_power(effect: float, standard_error: float, alpha: float = 0.05) -> float:
    """Power of the one-sided test 'effect > 0' at level alpha, normal approximation."""
    effect = _finite([effect], "effect")[0]
    standard_error = _finite([standard_error], "standard error")[0]
    if standard_error <= 0:
        raise ValueError("standard error must be positive")
    if not 0 < alpha < 1:
        raise ValueError("alpha must be in (0, 1)")
    return 1.0 - _normal_cdf(_normal_quantile(1 - alpha) - effect / standard_error)


def binormal_ba_ceiling(auroc: float) -> float:
    """Best single-threshold balanced accuracy for equal-variance binormal scores.

    The rule predicts "supported" above the threshold, so an AUROC at or below 0.5 can do
    no better than the trivial threshold (balanced accuracy 0.5); AUROC 1 gives 1.
    """
    auroc = _finite([auroc], "AUROC")[0]
    if not 0 <= auroc <= 1:
        raise ValueError("AUROC must be in [0, 1]")
    if auroc <= 0.5:
        return 0.5
    if auroc >= 1:
        return 1.0
    separation = math.sqrt(2.0) * _normal_quantile(auroc)
    return _normal_cdf(separation / 2.0)


def auroc_needed_for_ba(balanced_accuracy: float) -> float:
    """AUROC an equal-variance binormal score needs for a given best balanced accuracy."""
    balanced_accuracy = _finite([balanced_accuracy], "balanced accuracy")[0]
    if not 0 < balanced_accuracy < 1:
        raise ValueError("balanced accuracy must be in (0, 1)")
    return _normal_cdf(2.0 * _normal_quantile(balanced_accuracy) / math.sqrt(2.0))


def preregistration_approved(
    text: str, approval_prefix: str = "**Estado:** APROVADO pelo mantenedor"
) -> bool:
    """True only if the document's status line, the first line starting with
    ``**Estado:**``, starts with the approval prefix.

    A substring search is not enough: instructions in the document that quote the
    approval line (for example "replace the status with **Estado:** APROVADO ...")
    would satisfy it while the status is still PROPOSTA.
    """
    for line in text.splitlines():
        if line.startswith("**Estado:**"):
            return line.startswith(approval_prefix)
    return False
