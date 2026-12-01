#!/usr/bin/env python3
"""Window-score aggregation rules of FactCG Research 3.0 (experimental, no official effect).

FactCG scores a claim against each window of the document and the official rule keeps
the maximum support probability. Every rule here is a fixed function of those per-window
probabilities, so it can be evaluated on the stored v2 scores without new inference.

Notation: p_i in [0, 1] is the support probability of window i (i = 1..n) and
l_i = logit(p_i). Properties that each rule satisfies are checked in
``tests/test_phase1b_factcg_r3_aggregation.py``.

* ``max_rule``: max p_i. "Some window supports the claim." Permutation invariant and
  invariant to duplicated windows, but non-decreasing in n: under a null where every
  window independently exceeds t with probability q, P(max > t) = 1 - (1 - q)^n.
* ``noisy_or``: 1 - prod(1 - p_i). Assumes windows are independent pieces of evidence,
  so a duplicated window counts twice (not duplicate-robust) and the score grows with n
  even faster than the maximum. Kept as a reference, not as a recommendation.
* ``mean_top_k``: mean of the k largest p_i (k = min(k, n)); between max (k = 1) and the
  mean. Less sensitive to one spurious window.
* ``lse_mean``: tau * log(mean(exp(l_i / tau))), returned as a probability. A smooth
  maximum on logits normalized by n: equals max l_i as tau -> 0 and mean l_i as
  tau -> infinity, and a uniform duplication of all windows leaves it unchanged.
* ``max_logit_size_corrected``: sigmoid(max l_i - log n). Union-bound (Bonferroni-type)
  correction of the maximum in odds space: when p is small, odds ~ p and the tail of the
  maximum of n null windows is ~ n times that of one window, so dividing the odds by n
  puts documents with different window counts on the same null scale. The argument
  holds for tail probabilities, not for the scores themselves: in a uniform null
  simulation (tests) it overcorrects, so the corrected score falls with n. It is a
  hypothesis to measure, not a correction known to work.
* ``unique_nonempty``: drops windows whose text is empty or an exact duplicate (after
  whitespace normalization) before aggregation; needs the window texts, so it applies to
  new inference runs only.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

EPS = 1e-6


def _probabilities(values: Sequence[float]) -> list[float]:
    if len(values) == 0:
        raise ValueError("at least one window score is required")
    out = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"non-numeric window score {value!r}")
        value = float(value)
        if not math.isfinite(value) or not 0.0 <= value <= 1.0:
            raise ValueError(f"window score outside [0, 1]: {value!r}")
        out.append(value)
    return out


def _logit(p: float) -> float:
    p = min(max(p, EPS), 1 - EPS)
    return math.log(p / (1 - p))


def _sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def max_rule(values: Sequence[float]) -> float:
    return max(_probabilities(values))


def noisy_or(values: Sequence[float]) -> float:
    product = 1.0
    for p in _probabilities(values):
        product *= 1.0 - p
    return 1.0 - product


def mean_top_k(values: Sequence[float], k: int = 2) -> float:
    if k < 1:
        raise ValueError("k must be at least 1")
    best = sorted(_probabilities(values), reverse=True)[:k]
    return sum(best) / len(best)


def lse_mean(values: Sequence[float], tau: float = 1.0) -> float:
    if not math.isfinite(tau) or tau <= 0:
        raise ValueError("tau must be a positive finite number")
    logits = [_logit(p) / tau for p in _probabilities(values)]
    top = max(logits)
    value = top + math.log(sum(math.exp(x - top) for x in logits) / len(logits))
    return _sigmoid(tau * value)


def max_logit_size_corrected(values: Sequence[float]) -> float:
    scores = _probabilities(values)
    return _sigmoid(max(_logit(p) for p in scores) - math.log(len(scores)))


def unique_nonempty(windows: Sequence[str], scores: Sequence[float]) -> list[float]:
    """Scores of the first occurrence of each non-empty window text.

    An empty window appears when the first sentence of a document is longer than the
    window limit (the official chunker appends the empty chunk before it). If every
    window is empty, the single empty score is kept so that the case still has a score.
    """
    if len(windows) != len(scores):
        raise ValueError("windows and scores must have the same length")
    values = _probabilities(scores)
    seen: set[str] = set()
    kept = []
    for text, score in zip(windows, values, strict=True):
        key = " ".join(text.split())
        if not key or key in seen:
            continue
        seen.add(key)
        kept.append(score)
    return kept or values[:1]
