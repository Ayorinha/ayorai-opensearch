#!/usr/bin/env python3
"""CI smoke test of the FactCG Next inference points with the real pinned models.

Synthetic text only (the same generator as ``inference_equivalence`` plus a few fixed
pairs): no benchmark data, no secrets. It fails unless, for each three-class NLI model
(DeBERTa-NLI, ModernBERT-NLI):

1. the tokenizer is the revision's pinned ``tokenizer.json`` (fix F1);
2. every window plus the claim fits ``max_length`` unless the window is a single
   sentence longer than the budget, and that case is counted (fix F2), including for a
   claim long enough to shrink the budget and one too long to leave the minimum window;
3. every verdict is a probability (support and contradiction in [0, 1], finite);
4. scoring is deterministic (two runs give identical results) and independent of the
   batch size within 1e-5;
5. trivial entailment and contradiction pairs are recognized (sanity, not accuracy);
6. an empty document yields a valid verdict;

and unless the evidence pipeline runs end to end with the real verifier, with lexical
retrieval and with the pinned cross-encoder reranker (which must rank the relevant
sentence first on a trivial query). Prints a JSON summary with timings.
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b import factcg_next_pipeline as pipe  # noqa: E402
from scripts.benchmarks.phase1b import factcg_next_scorers as scorers  # noqa: E402
from scripts.benchmarks.phase1b.inference_equivalence import records  # noqa: E402

BATCH_TOLERANCE = 1e-5
SANITY = [
    ("The cat is sitting on the mat in the kitchen.", "A cat is on a mat.", "entailment"),
    ("The cat is sitting on the mat in the kitchen.", "No cat is on the mat.", "contradiction"),
]


def _fail(message: str) -> None:
    raise SystemExit(f"FactCG Next smoke failed: {message}")


def _valid(verdict: scorers.Verdict) -> None:
    values = [verdict.support] + (
        [verdict.contradiction] if verdict.contradiction is not None else []
    )
    if not all(math.isfinite(v) and 0.0 <= v <= 1.0 for v in values):
        _fail(f"verdict is not a probability: {verdict}")
    if verdict.windows < 1 or verdict.truncated_windows < 0:
        _fail(f"invalid window counts: {verdict}")


def _check_windows(verifier: scorers.NliVerifier, doc: str, claim: str, sent_tokenize) -> int:
    """Recompute the windows and check the F2 contract; return the truncated count."""
    special = verifier.tokenizer.num_special_tokens_to_add(pair=True)
    max_length = verifier.spec["max_length"]
    claim_tokens = verifier._count(claim)
    budget, claim_cut = scorers.window_budget(
        max_length, claim_tokens, special, verifier.spec["budget"]
    )
    windows = scorers.pack_sentences(sent_tokenize(doc), verifier._count, budget)
    truncated = 0
    for window in windows:
        size = verifier._count(window)
        if size > budget:
            truncated += 1
            if len(sent_tokenize(window)) > 1 and size > budget:
                _fail("a multi-sentence window exceeds the budget")
        elif not claim_cut and size + claim_tokens + special > max_length:
            _fail("a window plus the claim exceeds max_length")
    return truncated


def check_model(name: str, sent_tokenize, selected) -> dict:
    from transformers import PreTrainedTokenizerFast

    started = time.perf_counter()
    verifier = scorers.NliVerifier(name, batch_size=4)
    load_seconds = time.perf_counter() - started
    if not isinstance(verifier.tokenizer, PreTrainedTokenizerFast) or type(
        verifier.tokenizer
    ).__name__.startswith("DebertaV2"):
        _fail(
            f"{name}: tokenizer is not the pinned tokenizer.json "
            f"({type(verifier.tokenizer).__name__})"
        )
    single = scorers.NliVerifier(name, batch_size=1)

    long_claim = " ".join(["The committee approved the annual budget after a long debate."] * 30)
    too_long_claim = " ".join(["word"] * (verifier.spec["max_length"] + 50))
    pairs = [(row["doc"], row["claim"]) for _, row in selected]
    pairs += [
        (pairs[0][0] * 6, long_claim),
        (pairs[0][0], too_long_claim),
        ("", "Anything at all."),
    ]

    max_batch_diff = 0.0
    truncated_total = 0
    started = time.perf_counter()
    for doc, claim in pairs:
        first = verifier.score(doc, claim, sent_tokenize)
        second = verifier.score(doc, claim, sent_tokenize)
        _valid(first)
        if first != second:
            _fail(f"{name}: scoring is not deterministic")
        batch_one = single.score(doc, claim, sent_tokenize)
        max_batch_diff = max(
            max_batch_diff,
            abs(first.support - batch_one.support),
            abs((first.contradiction or 0) - (batch_one.contradiction or 0)),
        )
        recomputed = _check_windows(verifier, doc, claim, sent_tokenize)
        if recomputed != first.truncated_windows:
            _fail(f"{name}: truncated_windows {first.truncated_windows} != recomputed {recomputed}")
        truncated_total += first.truncated_windows
    if max_batch_diff > BATCH_TOLERANCE:
        _fail(f"{name}: batch size changes scores by {max_batch_diff}")
    too_long = verifier.score(pairs[0][0], too_long_claim, sent_tokenize)
    if not too_long.claim_truncated:
        _fail(f"{name}: an over-long claim was not reported as truncated")
    sanity = {}
    for doc, claim, expected in SANITY:
        verdict = verifier.score(doc, claim, sent_tokenize)
        value = verdict.support if expected == "entailment" else verdict.contradiction
        sanity[expected] = value
        if value is None or value <= 0.5:
            _fail(f"{name}: trivial {expected} pair not recognized ({verdict})")
    return {
        "load_seconds": round(load_seconds, 1),
        "pairs": len(pairs),
        "seconds_per_scoring": round((time.perf_counter() - started) / (3 * len(pairs)), 3),
        "max_batch_size_diff": max_batch_diff,
        "truncated_windows": truncated_total,
        "sanity": sanity,
        "revision": verifier.spec["revision"],
    }


def check_pipeline(sent_tokenize) -> dict:
    reranker = pipe.CrossEncoderReranker()
    sentences = [
        "The museum opened in 1998 in the old harbor district.",
        "Bananas are rich in potassium.",
        "Its first director was Maria Lopes, a marine biologist.",
        "The weather in July is usually dry.",
    ]
    scores = reranker("Who was the museum's first director?", sentences)
    if not all(math.isfinite(s) for s in scores) or scores.index(max(scores)) != 2:
        _fail(f"reranker did not rank the relevant sentence first: {scores}")
    verify = pipe.nli_verify(scorers.NliVerifier("deberta-nli"), sent_tokenize)
    doc = " ".join(sentences * 3)
    out = {}
    for label, relevance in (
        ("lexical", pipe.lexical_relevance),
        ("reranker", reranker),
        ("whole", None),
    ):
        verdict = pipe.verify_claim(
            doc,
            "The museum opened in 1998. Its first director was Maria Lopes.",
            sent_tokenize=sent_tokenize,
            verify=verify,
            relevance=relevance,
        )
        if verdict.decision not in {"SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"}:
            _fail(f"invalid decision {verdict.decision}")
        if not 0 <= verdict.support <= 1:
            _fail("pipeline support is not a probability")
        out[label] = {"decision": verdict.decision, "claim_sentences": verdict.claim_sentences}
    if out["lexical"]["claim_sentences"] != 2:
        _fail("claim decomposition did not split the two-sentence claim")
    return {"reranker_revision": pipe.RERANKER["revision"], "pipeline": out}


def main() -> None:
    from scripts.benchmarks.phase1b.run_shard import load_nltk_pin, prepare_nltk_runtime
    from scripts.benchmarks.phase1b.vendor_nltk import sent_tokenize

    data_dir = os.environ.get("PHASE1B_NLTK_DATA")
    if not data_dir:
        _fail("PHASE1B_NLTK_DATA must point to the verified punkt_tab directory")
    prepare_nltk_runtime(load_nltk_pin(), Path(data_dir))
    selected = records()
    summary = {name: check_model(name, sent_tokenize, selected) for name in scorers.NLI_MODELS}
    summary["pipeline"] = check_pipeline(sent_tokenize)
    print(json.dumps(summary, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
