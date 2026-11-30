#!/usr/bin/env python3
"""FactCG Next: candidate verifiers behind one interface (experimental, no official effect).

A verifier maps (document, claim) to three numbers in [0, 1]: ``support`` (the document
entails the claim), ``contradiction`` (the document contradicts it; ``None`` for binary
models that cannot tell "contradicted" from "not supported") and the number of document
windows read. The official FactCG and MiniCheck keep their own pinned protocols
(``run_shard.run_inference``); three-class NLI models are wrapped here.

Three-class NLI adapter (DeBERTa-v3 NLI, ModernBERT NLI): the document is split into
sentences (the vendored, pinned NLTK punkt) and packed greedily into windows of at most
``budget`` model tokens, so that a window plus the claim fits the model; a sentence longer
than the budget is its own window and is truncated by the tokenizer. Per window the model
gives P(entailment), P(neutral), P(contradiction); support is the maximum entailment over
windows and contradiction the maximum contradiction (each is "some window says so").

Models are pinned by commit and loaded with ``trust_remote_code=False``; checkpoints with
custom code (for example HHEM) are excluded on purpose.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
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


@dataclass(frozen=True)
class Verdict:
    support: float
    contradiction: float | None
    windows: int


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
    names = {str(name).lower(): int(index) for index, name in id2label.items()}
    if set(names) != set(LABELS):
        raise ValueError(f"expected labels {LABELS}, got {sorted(names)}")
    return {label: names[label] for label in LABELS}


def combine_windows(probabilities: Sequence[Sequence[float]], index: dict[str, int]) -> Verdict:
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

    def __init__(self, name: str, *, batch_size: int = 4) -> None:
        import torch
        from huggingface_hub import snapshot_download
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        spec = NLI_MODELS[name]
        self.name, self.spec, self.batch_size = name, spec, batch_size
        path = snapshot_download(
            repo_id=spec["repo"],
            revision=spec["revision"],
            allow_patterns=["*.json", "*.safetensors", "spm.model", "*.txt"],
        )
        self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            path, local_files_only=True, trust_remote_code=False, torch_dtype=torch.float32
        ).eval()
        self.index = label_indices(self.model.config.id2label)
        self._torch = torch

    def _count(self, text: str) -> int:
        return len(self.tokenizer(text, add_special_tokens=False)["input_ids"])

    def score(self, doc: str, claim: str, sent_tokenize: Callable[[str], list[str]]) -> Verdict:
        windows = pack_sentences(sent_tokenize(doc), self._count, self.spec["budget"])
        rows: list[list[float]] = []
        with self._torch.inference_mode():
            for start in range(0, len(windows), self.batch_size):
                batch = windows[start : start + self.batch_size]
                encoded = self.tokenizer(
                    batch,
                    [claim] * len(batch),
                    truncation="only_first",
                    max_length=self.spec["max_length"],
                    padding=True,
                    return_tensors="pt",
                )
                logits = self.model(**encoded).logits.float()
                rows.extend(self._torch.softmax(logits, dim=-1).tolist())
        return combine_windows(rows, self.index)
