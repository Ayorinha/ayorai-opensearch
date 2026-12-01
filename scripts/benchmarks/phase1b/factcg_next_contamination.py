#!/usr/bin/env python3
"""Overlap check between a candidate training set and evaluation texts (FactCG Next).

Before any model is trained or fine-tuned for FactCG Next, its training data must be
shown not to contain the benchmark's documents or claims. Several public training sets
are derived from the same sources as LLM-AggreFact (for example AttributionBench includes
ExpertQA; RAGTruth has its own train split), so a name check is not enough.

Method: lowercase, keep word characters, split into words and hash every contiguous
n-gram (default 13 words, the length used for contamination checks in large-scale LM
evaluations) with SHA-256 truncated to 16 hex digits. An evaluation text is flagged when
at least ``min_shared`` of its n-grams occur in the training index, and texts shorter
than n words are compared as a whole. Only hashes and counts leave the function; no
text is stored in the report, so it can run inside the protected job on encrypted
benchmark data and publish aggregates only.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def shingles(text: str, n: int = 13) -> set[str]:
    if n < 1:
        raise ValueError("n must be positive")
    words = [w.lower() for w in _WORD.findall(text)]
    if not words:
        return set()
    if len(words) < n:
        grams = [" ".join(words)]
    else:
        grams = [" ".join(words[i : i + n]) for i in range(len(words) - n + 1)]
    return {hashlib.sha256(g.encode("utf-8")).hexdigest()[:16] for g in grams}


def build_index(texts: Iterable[str], n: int = 13) -> set[str]:
    index: set[str] = set()
    for text in texts:
        index |= shingles(text, n)
    return index


def overlap_report(
    evaluation: Mapping[str, Sequence[str]],
    training_index: set[str],
    *,
    n: int = 13,
    min_shared: int = 1,
) -> dict[str, Any]:
    """Per group (e.g. dataset): how many evaluation texts share n-grams with training."""
    if min_shared < 1:
        raise ValueError("min_shared must be positive")
    out: dict[str, Any] = {}
    for group in sorted(evaluation):
        flagged = 0
        texts = evaluation[group]
        for text in texts:
            grams = shingles(text, n)
            if grams and len(grams & training_index) >= min_shared:
                flagged += 1
        out[group] = {
            "texts": len(texts),
            "flagged": flagged,
            "share": flagged / len(texts) if texts else None,
        }
    return {"n": n, "min_shared": min_shared, "groups": out}
