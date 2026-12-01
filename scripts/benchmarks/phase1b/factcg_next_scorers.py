#!/usr/bin/env python3
"""FactCG Next: candidate verifiers behind one interface (experimental, no official effect).

A verifier maps (document, claim) to three numbers in [0, 1]: ``support`` (the document
entails the claim), ``contradiction`` (the document contradicts it; ``None`` for binary
models that cannot tell "contradicted" from "not supported") and the number of document
windows read. The official FactCG and MiniCheck keep their own pinned protocols
(``run_shard.run_inference``); three-class NLI models are wrapped here.

Three-class NLI adapter (DeBERTa-v3 NLI, ModernBERT NLI): the document is split into
sentences (the vendored, pinned NLTK punkt) and packed greedily into windows. The window
budget is computed per claim (``window_budget``): model limit minus claim tokens minus the
pair's special tokens, capped at ``budget``, so that a window plus the claim fits and the
evidence is never cut silently. Only a single sentence longer than the budget is still
truncated by the tokenizer, and those windows are counted (``truncated_windows``). If the
claim alone leaves less than ``MIN_WINDOW`` tokens, the claim is truncated as well
(``claim_truncated``).

Fixes after the first pilot run (documented in FACTCG-NEXT.md, section 10):
F1 the tokenizer is loaded from the revision's ``tokenizer.json``
(``run_shard.load_pinned_tokenizer``), not rebuilt from ``spm.model`` by transformers 5,
which changed 10 of the 800 pilot texts and produced spurious [UNK] tokens; F2 the fixed
window budget let long claims push the end of the evidence window out of the model input.

Per window the model gives P(entailment), P(neutral), P(contradiction); support is the
maximum entailment over windows and contradiction the maximum contradiction (each is
"some window says so").

Models are pinned by commit and loaded with ``trust_remote_code=False``; checkpoints with
custom code (for example HHEM) are excluded on purpose.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

NLI_MODELS: dict[str, dict[str, Any]] = {
    "deberta-nli": {
        "repo": "MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli",
        "revision": "b3546ea6b0346eb6f8d5d68b13c7dc6d0376b3d7",
        "license": "mit",
        "max_length": 512,
        "budget": 400,
    },
    "modernbert-nli": {
        "repo": "tasksource/ModernBERT-large-nli",
        "revision": "ca476cb923a8637073d4ceb0f19f7fc236e260d4",
        "license": "apache-2.0",
        "max_length": 2048,
        "budget": 1800,
    },
}
LABELS = ("entailment", "neutral", "contradiction")


MIN_WINDOW = 32


@dataclass(frozen=True)
class Verdict:
    support: float
    contradiction: float | None
    windows: int
    truncated_windows: int = 0
    claim_truncated: bool = False


def window_budget(
    max_length: int, claim_tokens: int, special_tokens: int, cap: int
) -> tuple[int, bool]:
    """Tokens left for a window next to this claim, and whether the claim must be cut."""
    if min(max_length, cap) < MIN_WINDOW or claim_tokens < 0 or special_tokens < 0:
        raise ValueError("invalid token limits")
    room = max_length - claim_tokens - special_tokens
    if room < MIN_WINDOW:
        return MIN_WINDOW, True
    return min(cap, room), False


def pack_sentences(
    sentences: Sequence[str], count_tokens: Callable[[str], int], budget: int
) -> list[str]:
    """Greedy, order-preserving packing of sentences into windows of <= budget tokens."""
    if budget < 1:
        raise ValueError("budget must be positive")
    windows: list[str] = []
    current: list[str] = []
    used = 0
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        size = count_tokens(sentence)
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ValueError("token counts must be non-negative integers")
        if current and used + size > budget:
            windows.append(" ".join(current))
            current, used = [], 0
        current.append(sentence)
        used += size
        if used >= budget:  # a long sentence alone: close it immediately
            windows.append(" ".join(current))
            current, used = [], 0
    if current:
        windows.append(" ".join(current))
    return windows or [""]


def label_indices(id2label: dict[Any, str]) -> dict[str, int]:
    """Map the three NLI labels to logit positions; refuse any other label set."""
    if len(id2label) != len(LABELS):
        raise ValueError(f"expected exactly {len(LABELS)} NLI labels")
    try:
        indexed = {int(index): str(name).lower() for index, name in id2label.items()}
    except (TypeError, ValueError) as exc:
        raise ValueError("NLI label indices must be integers") from exc
    if set(indexed) != set(range(len(LABELS))) or set(indexed.values()) != set(LABELS):
        raise ValueError(f"expected indices 0..2 mapped once to {LABELS}")
    return {
        label: next(index for index, name in indexed.items() if name == label)
        for label in LABELS
    }


def combine_windows(
    probabilities: Sequence[Sequence[float]], index: dict[str, int]
) -> Verdict:
    """Max entailment and max contradiction over the windows of one document."""
    if not probabilities:
        raise ValueError("at least one window is required")
    for row in probabilities:
        if len(row) != 3 or any(not 0.0 <= p <= 1.0 for p in row):
            raise ValueError("each window needs three probabilities in [0, 1]")
        if abs(sum(row) - 1.0) > 1e-4:
            raise ValueError("window probabilities must sum to 1")
    return Verdict(
        support=max(row[index["entailment"]] for row in probabilities),
        contradiction=max(row[index["contradiction"]] for row in probabilities),
        windows=len(probabilities),
    )


class NliVerifier:
    """A pinned three-class NLI model applied window by window (CPU, float32)."""

    def __init__(
        self,
        name: str,
        *,
        batch_size: int = 4,
        pinned_tokenizer: bool = True,
        per_claim_budget: bool = True,
    ) -> None:
        """``pinned_tokenizer`` (F1) and ``per_claim_budget`` (F2) exist only so the
        factorial ablation can reproduce the pre-fix behaviour; both default to fixed."""
        import torch
        from huggingface_hub import snapshot_download
        from transformers import AutoModelForSequenceClassification

        from scripts.benchmarks.phase1b.run_shard import load_pinned_tokenizer

        if name not in NLI_MODELS:
            raise ValueError(f"unknown NLI model: {name}")
        if (
            isinstance(batch_size, bool)
            or not isinstance(batch_size, int)
            or batch_size < 1
        ):
            raise ValueError("batch_size must be a positive integer")
        spec = NLI_MODELS[name]
        self.name, self.spec, self.batch_size = name, spec, batch_size
        path = snapshot_download(
            repo_id=spec["repo"],
            revision=spec["revision"],
            allow_patterns=["*.json", "*.safetensors", "spm.model", "*.txt"],
        )
        if pinned_tokenizer:
            self.tokenizer = load_pinned_tokenizer(Path(path))
        else:  # pre-F1 behaviour, ablation only
            from transformers import AutoTokenizer

            self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        self.per_claim_budget = per_claim_budget
        self.model = AutoModelForSequenceClassification.from_pretrained(
            path, local_files_only=True, trust_remote_code=False, torch_dtype=torch.float32
        ).eval()
        self.index = label_indices(self.model.config.id2label)
        self._torch = torch

    def _count(self, text: str) -> int:
        return len(self.tokenizer(text, add_special_tokens=False)["input_ids"])

    def score(self, doc: str, claim: str, sent_tokenize: Callable[[str], list[str]]) -> Verdict:
        special = self.tokenizer.num_special_tokens_to_add(pair=True)
        max_length = self.spec["max_length"]
        if self.per_claim_budget:
            budget, claim_truncated = window_budget(
                max_length, self._count(claim), special, self.spec["budget"]
            )
        else:  # pre-F2 behaviour, ablation only: fixed budget, evidence may be cut
            budget, claim_truncated = self.spec["budget"], False
        windows = pack_sentences(sent_tokenize(doc), self._count, budget)
        truncated = sum(self._count(w) > budget for w in windows)
        rows: list[list[float]] = []
        with self._torch.inference_mode():
            for start in range(0, len(windows), self.batch_size):
                batch = windows[start : start + self.batch_size]
                encoded = self.tokenizer(
                    batch,
                    [claim] * len(batch),
                    truncation="longest_first" if claim_truncated else "only_first",
                    max_length=max_length,
                    padding=True,
                    return_tensors="pt",
                )
                logits = self.model(**encoded).logits.float()
                rows.extend(self._torch.softmax(logits, dim=-1).tolist())
        verdict = combine_windows(rows, self.index)
        return Verdict(
            support=verdict.support,
            contradiction=verdict.contradiction,
            windows=verdict.windows,
            truncated_windows=truncated,
            claim_truncated=claim_truncated,
        )
