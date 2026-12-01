#!/usr/bin/env python3
"""FactCG Next pipeline prototype: decompose, retrieve, rerank, verify, decide (experimental).

Independent of the official FactCG. Each stage is a plain function or an injected
callable so that every component can be removed in an ablation:

1. Claim Analyzer: the claim is split into sentences (``factcg_v2.split_claim``); with
   ``decompose=False`` the claim is verified whole.
2. Evidence Retriever / Ranker: every document sentence gets a relevance score for the
   claim sentence, either lexical (content-word overlap, as v2 C11) or a cross-encoder
   reranker. The ``top_k`` best sentences are kept with ``neighbors`` sentences of
   context on each side, in document order, so that pronouns and coreference keep their
   antecedents.
3. Evidence Reasoner + Contradiction Detector: a verifier returns support and, for
   three-class models, contradiction for (evidence, claim sentence).
4. Aggregator: a claim is supported only if every sentence is (minimum of support) and
   contradicted if any sentence is (maximum of contradiction).
5. Decision with abstention: SUPPORTED, CONTRADICTED or INSUFFICIENT_EVIDENCE from two
   thresholds. The thresholds are parameters, fitted only on development data; the
   pipeline proposes, the AYORAI Judge decides.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

RERANKER = {
    "repo": "cross-encoder/ms-marco-MiniLM-L6-v2",
    "revision": "233902d25c440f23af6f7d6e94d2946bac0bee0a",
    "license": "apache-2.0",
    "max_length": 512,
}

Relevance = Callable[[str, Sequence[str]], list[float]]
Verify = Callable[[str, str], tuple[float, float | None]]


@dataclass(frozen=True)
class PipelineVerdict:
    support: float
    contradiction: float | None
    decision: str
    claim_sentences: int
    evidence_sentences: int


def lexical_relevance(claim: str, sentences: Sequence[str]) -> list[float]:
    """Content-word overlap with the claim (same word rule as the v2 retrieval)."""
    from scripts.benchmarks.phase1b.factcg_v2 import content_words

    target = content_words(claim)
    return [float(len(target & content_words(sentence))) for sentence in sentences]


def select_evidence(
    sentences: Sequence[str], relevance: Sequence[float], *, top_k: int, neighbors: int
) -> list[int]:
    """Indices of the top_k most relevant sentences plus neighbors, in document order.

    Ties keep the earlier sentence, so the selection is deterministic.
    """
    if top_k < 1 or neighbors < 0:
        raise ValueError("top_k must be >= 1 and neighbors >= 0")
    if len(sentences) != len(relevance):
        raise ValueError("one relevance score per sentence is required")
    if any(
        isinstance(score, bool)
        or not isinstance(score, (int, float))
        or not math.isfinite(float(score))
        for score in relevance
    ):
        raise ValueError("relevance scores must be finite numbers")
    best = sorted(range(len(sentences)), key=lambda i: (-relevance[i], i))[:top_k]
    chosen: set[int] = set()
    for i in best:
        chosen.update(
            range(max(0, i - neighbors), min(len(sentences), i + neighbors + 1))
        )
    return sorted(chosen)


def decide(
    support: float,
    contradiction: float | None,
    *,
    support_threshold: float,
    contradiction_threshold: float,
) -> str:
    if (
        isinstance(support, bool)
        or not isinstance(support, (int, float))
        or not math.isfinite(float(support))
        or not 0 <= support <= 1
        or (
            contradiction is not None
            and (
                isinstance(contradiction, bool)
                or not isinstance(contradiction, (int, float))
                or not math.isfinite(float(contradiction))
                or not 0 <= contradiction <= 1
            )
        )
    ):
        raise ValueError("support and contradiction must be finite probabilities")
    if (
        isinstance(support_threshold, bool)
        or not isinstance(support_threshold, (int, float))
        or isinstance(contradiction_threshold, bool)
        or not isinstance(contradiction_threshold, (int, float))
        or not math.isfinite(float(support_threshold))
        or not math.isfinite(float(contradiction_threshold))
        or not 0 <= support_threshold <= 1
        or not 0 <= contradiction_threshold <= 1
    ):
        raise ValueError("decision thresholds must be finite probabilities")
    if (
        contradiction is not None
        and contradiction >= contradiction_threshold
        and contradiction > support
    ):
        return "CONTRADICTED"
    if support >= support_threshold:
        return "SUPPORTED"
    return "INSUFFICIENT_EVIDENCE"


def verify_claim(
    doc: str,
    claim: str,
    *,
    sent_tokenize: Callable[[str], list[str]],
    verify: Verify,
    relevance: Relevance | None = lexical_relevance,
    decompose: bool = True,
    top_k: int = 4,
    neighbors: int = 1,
    support_threshold: float = 0.5,
    contradiction_threshold: float = 0.5,
) -> PipelineVerdict:
    """Run the pipeline; ``relevance=None`` reads the whole document (no retrieval)."""
    from scripts.benchmarks.phase1b.factcg_v2 import split_claim

    sentences = [s.strip() for s in sent_tokenize(doc) if s.strip()]
    parts = split_claim(claim, sent_tokenize=sent_tokenize) if decompose else [claim]
    supports: list[float] = []
    contradictions: list[float] = []
    used = 0
    for part in parts:
        if relevance is None or len(sentences) <= top_k:
            evidence = " ".join(sentences)
            used = max(used, len(sentences))
        else:
            chosen = select_evidence(
                sentences, relevance(part, sentences), top_k=top_k, neighbors=neighbors
            )
            evidence = " ".join(sentences[i] for i in chosen)
            used = max(used, len(chosen))
        support, contradiction = verify(evidence, part)
        if (
            isinstance(support, bool)
            or not isinstance(support, (int, float))
            or not math.isfinite(float(support))
            or not 0 <= support <= 1
        ):
            raise ValueError("verifier support must be a finite probability")
        if contradiction is not None and (
            isinstance(contradiction, bool)
            or not isinstance(contradiction, (int, float))
            or not math.isfinite(float(contradiction))
            or not 0 <= contradiction <= 1
        ):
            raise ValueError(
                "verifier contradiction must be a finite probability or None"
            )
        supports.append(float(support))
        if contradiction is not None:
            contradictions.append(float(contradiction))
    support = min(supports)
    contradiction = max(contradictions) if contradictions else None
    return PipelineVerdict(
        support=support,
        contradiction=contradiction,
        decision=decide(
            support,
            contradiction,
            support_threshold=support_threshold,
            contradiction_threshold=contradiction_threshold,
        ),
        claim_sentences=len(parts),
        evidence_sentences=used,
    )


class CrossEncoderReranker:
    """Pinned MS MARCO cross-encoder: relevance logit of (claim, sentence)."""

    def __init__(self, batch_size: int = 32) -> None:
        import torch
        from huggingface_hub import snapshot_download
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        path = snapshot_download(
            repo_id=RERANKER["repo"],
            revision=RERANKER["revision"],
            allow_patterns=["*.json", "model.safetensors", "vocab.txt"],
        )
        self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            path, local_files_only=True, trust_remote_code=False, torch_dtype=torch.float32
        ).eval()
        self.batch_size = batch_size
        self._torch = torch

    def __call__(self, claim: str, sentences: Sequence[str]) -> list[float]:
        out: list[float] = []
        with self._torch.inference_mode():
            for start in range(0, len(sentences), self.batch_size):
                batch = list(sentences[start : start + self.batch_size])
                encoded = self.tokenizer(
                    [claim] * len(batch),
                    batch,
                    truncation=True,
                    max_length=RERANKER["max_length"],
                    padding=True,
                    return_tensors="pt",
                )
                out.extend(self.model(**encoded).logits[:, 0].float().tolist())
        return out


def nli_verify(verifier: Any, sent_tokenize: Callable[[str], list[str]]) -> Verify:
    """Adapter from ``factcg_next_scorers.NliVerifier`` to the pipeline's verify callable."""

    def verify(evidence: str, claim: str) -> tuple[float, float | None]:
        verdict = verifier.score(evidence, claim, sent_tokenize)
        return verdict.support, verdict.contradiction

    return verify
