#!/usr/bin/env python3
"""FactCG v2 (inference only): the same pinned FactCG weights, read differently.

Diagnosis (error-analysis-v1, DEV-A, run 46221303217): 77% of FactCG errors are false
negatives, concentrated in long RAGTruth documents; false positives dominate MediaS,
CNN and ClaimVerify; 35% of errors sit within 0.15 of the threshold.

This runner keeps the model, revision, tokenizer, instruction template, max_length and
truncation of the official protocol, and changes only how the document is windowed and
how window scores are combined. For every record it stores the per-window scores of
three windowings, the score of the two best short windows read together, and the same
per-window scores for each sentence of a multi-sentence claim. Candidate rules are then
computed offline (``factcg_v2_eval``) without running the model again.

Windowings (sentences from the vendored nltk 3.9.4 segmentation, words counted with its
word_tokenize, exactly like the official chunker):

- ``w550-o0``: official FactCG chunking (550 words, no overlap); the control;
- ``w300-o1``: 300 words, each window repeats the previous window's last sentence;
- ``w150-o1``: 150 words, same one-sentence overlap.

The control must reproduce the official FactCG scores (checked in CI on synthetic text
and in the DEV evaluation against the official score cache).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b.common import (  # noqa: E402
    MODELS,
    atomic_write_bytes,
    canonical_json,
    sha256_bytes,
    sha256_file,
)
from scripts.benchmarks.phase1b.protocols import (  # noqa: E402
    assert_all_fp32,
    get_protocol,
)

SCHEMA_VERSION = "phase1b-factcg-v2-private-v1"
MODEL_ID = "factcg"
WINDOWINGS: dict[str, dict[str, int]] = {
    "w550-o0": {"max_words": 550, "overlap_sentences": 0},
    "w300-o1": {"max_words": 300, "overlap_sentences": 1},
    "w150-o1": {"max_words": 150, "overlap_sentences": 1},
}
CONTROL = "w550-o0"
TOP2_SOURCE = "w150-o1"
# A claim is split only when it has more than one sentence of at least this many words.
MIN_SUBCLAIM_WORDS = 3


def window_document(
    src: str,
    *,
    sent_tokenize: Callable[[str], list[str]],
    count_words: Callable[[str], int],
    max_words: int,
    overlap_sentences: int,
) -> list[str]:
    """Sentence windows of at most ``max_words`` words, optionally overlapping.

    With ``overlap_sentences=0`` this is the official FactCG chunker
    (``protocols.chunk_factcg``), including its handling of a sentence longer than the
    limit and of an empty document.
    """
    if overlap_sentences < 0:
        raise ValueError("overlap_sentences must be non-negative")
    # The chunk string is built exactly like the official loop (incremental join and
    # strip), so that overlap 0 reproduces it byte for byte.
    chunks: list[str] = []
    chunk = ""
    chunk_size = 0
    window: list[str] = []
    for sentence in sent_tokenize(src):
        token_count = count_words(sentence)
        if chunk_size + token_count <= max_words:
            chunk = "\n".join([chunk, sentence]).strip("\n")
            chunk_size += token_count
            window.append(sentence)
            continue
        chunks.append(chunk.strip("\n"))
        carried = window[-overlap_sentences:] if overlap_sentences else []
        carried_size = sum(count_words(item) for item in carried)
        if carried and carried_size + token_count > max_words:
            carried, carried_size = [], 0
        if carried:
            chunk = ""
            for item in [*carried, sentence]:
                chunk = "\n".join([chunk, item]).strip("\n")
        else:
            chunk = sentence
        chunk_size = carried_size + token_count
        window = [*carried, sentence]
    if chunk_size > 0:
        chunks.append(chunk.replace(" \n ", "\n").strip("\n").strip())
    return chunks


def split_claim(claim: str, *, sent_tokenize: Callable[[str], list[str]]) -> list[str]:
    """Sentences of a multi-sentence claim; a single-sentence claim is returned as is."""
    sentences = [sentence.strip() for sentence in sent_tokenize(claim) if sentence.strip()]
    if len(sentences) > 1 and all(
        len(sentence.split()) >= MIN_SUBCLAIM_WORDS for sentence in sentences
    ):
        return sentences
    return [claim]


def plan_record(
    doc: str,
    claim: str,
    *,
    sent_tokenize: Callable[[str], list[str]],
    count_words: Callable[[str], int],
) -> dict[str, Any]:
    """Windows of every windowing and the claim sentences of one record (no model)."""
    windows = {
        name: window_document(doc, sent_tokenize=sent_tokenize, count_words=count_words, **settings)
        or [""]
        for name, settings in WINDOWINGS.items()
    }
    return {"windows": windows, "subclaims": split_claim(claim, sent_tokenize=sent_tokenize)}


class FactCGScorer:
    """Pinned FactCG weights under the official input protocol; returns P(support)."""

    def __init__(self, batch_size: int = 4) -> None:
        import torch
        from huggingface_hub import snapshot_download
        from transformers import AutoConfig, AutoModelForSequenceClassification

        from scripts.benchmarks.phase1b.run_shard import _encode, load_pinned_tokenizer

        self.torch = torch
        self.encode = _encode
        self.protocol = get_protocol(MODEL_ID)
        spec = MODELS[MODEL_ID]
        model_dir = Path(snapshot_download(repo_id=spec["repo"], revision=spec["revision"]))
        self.tokenizer = load_pinned_tokenizer(model_dir)
        # Official FactCG sets pad_token = eos_token (factcg/inference.py:195).
        self.tokenizer.pad_token = self.tokenizer.eos_token
        config = AutoConfig.from_pretrained(
            str(model_dir), local_files_only=True, num_labels=self.protocol["num_labels"]
        )
        self.model = AutoModelForSequenceClassification.from_pretrained(
            str(model_dir),
            config=config,
            local_files_only=True,
            trust_remote_code=False,
            torch_dtype=torch.float32,
        )
        self.model.eval()
        assert_all_fp32((p.dtype for p in self.model.parameters()), torch.float32)
        self.support_id = self.protocol["support_index"]
        self.batch_size = batch_size

    def score(self, pairs: Sequence[tuple[str, str]]) -> list[float]:
        """Score (window, claim) pairs, batching by length like the official runner."""
        order = sorted(range(len(pairs)), key=lambda i: (len(pairs[i][0]) + len(pairs[i][1]), i))
        scores = [0.0] * len(pairs)
        with self.torch.inference_mode():
            for offset in range(0, len(order), self.batch_size):
                batch = order[offset : offset + self.batch_size]
                inputs = self.encode(
                    self.tokenizer,
                    self.protocol,
                    [pairs[i][0] for i in batch],
                    [pairs[i][1] for i in batch],
                )
                logits = self.model(**inputs).logits
                probabilities = self.torch.softmax(logits.float(), dim=-1)[:, self.support_id]
                for index, value in zip(batch, probabilities.tolist(), strict=True):
                    scores[index] = float(value)
        return scores


def top2_text(windows: Sequence[str], scores: Sequence[float]) -> str:
    """The two highest-scoring windows, in document order, read as one passage."""
    if len(windows) < 2:
        return windows[0]
    best = sorted(sorted(range(len(scores)), key=lambda i: (-scores[i], i))[:2])
    return "\n".join(windows[i] for i in best)


def run_records(
    selected: Sequence[tuple[str, dict[str, Any]]],
    scorer: Any,
    *,
    sent_tokenize: Callable[[str], list[str]],
    count_words: Callable[[str], int],
) -> list[dict[str, Any]]:
    """Per-record window scores for every windowing, claim sentence and the top-2 read."""
    plans = []
    pairs: list[tuple[str, str]] = []
    for record_id, row in selected:
        plan = plan_record(
            str(row["doc"]),
            str(row["claim"]),
            sent_tokenize=sent_tokenize,
            count_words=count_words,
        )
        claims = [str(row["claim"])]
        if len(plan["subclaims"]) > 1:
            claims += plan["subclaims"]
        slots: dict[tuple[str, int], list[int]] = {}
        for name, windows in plan["windows"].items():
            for claim_index, text in enumerate(claims):
                slots[(name, claim_index)] = list(range(len(pairs), len(pairs) + len(windows)))
                pairs.extend((window, text) for window in windows)
        plans.append((record_id, row, plan, claims, slots))
    flat = scorer.score(pairs)

    second: list[tuple[str, str]] = []
    results = []
    for record_id, row, plan, claims, slots in plans:
        variants = {}
        for name in WINDOWINGS:
            per_claim = [[flat[i] for i in slots[(name, c)]] for c in range(len(claims))]
            variants[name] = {"claim": per_claim[0], "subclaims": per_claim[1:]}
        source = plan["windows"][TOP2_SOURCE]
        second.append((top2_text(source, variants[TOP2_SOURCE]["claim"]), claims[0]))
        results.append(
            {"record_id": record_id, "cohort": str(row["dataset"]), "variants": variants}
        )
    for result, value in zip(results, scorer.score(second), strict=True):
        result["top2_w150"] = value
    return results


def _nltk() -> tuple[Callable[[str], list[str]], Callable[[str], int]]:
    from scripts.benchmarks.phase1b.nltk_resources import load_pin, prepare_runtime
    from scripts.benchmarks.phase1b.vendor_nltk import sent_tokenize, word_tokenize

    data_dir = os.environ.get("PHASE1B_NLTK_DATA")
    if not data_dir:
        raise RuntimeError("PHASE1B_NLTK_DATA must point to the verified punkt_tab directory")
    prepare_runtime(load_pin(), Path(data_dir))
    return sent_tokenize, lambda sentence: len(word_tokenize(sentence))


def main() -> None:
    from scripts.benchmarks.phase1b.run_shard import load_records, select_shard

    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-path", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--shard-id", required=True)
    parser.add_argument("--part", type=int, required=True)
    parser.add_argument("--parts", type=int, required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not 0 <= args.part < args.parts:
        raise ValueError("part must be in [0, parts)")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    body = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if manifest.get("manifest_sha256") != sha256_bytes(canonical_json(body)):
        raise ValueError("DEV manifest digest verification failed")
    if sha256_file(args.dataset_path) != manifest.get("inference_dataset_sha256"):
        raise ValueError("inference-only DEV dataset SHA-256 does not match the manifest")
    selected = select_shard(manifest, load_records(args.dataset_path), args.shard_id)
    selected = selected[args.part :: args.parts]
    sent_tokenize, count_words = _nltk()
    started = time.perf_counter()
    records = run_records(
        selected, FactCGScorer(), sent_tokenize=sent_tokenize, count_words=count_words
    )
    package = {
        "schema_version": SCHEMA_VERSION,
        "split": "dev",
        "shard_id": args.shard_id,
        "part": args.part,
        "parts": args.parts,
        "model_id": MODEL_ID,
        "model_revision": MODELS[MODEL_ID]["revision"],
        "dataset_revision": manifest["dataset_revision"],
        "code_sha": manifest["code_sha"],
        "windowings": WINDOWINGS,
        "total_seconds": time.perf_counter() - started,
        "records": records,
    }
    atomic_write_bytes(
        args.output, json.dumps(package, sort_keys=True, separators=(",", ":")).encode()
    )
    print(
        json.dumps(
            {
                "status": "factcg_v2_part_complete",
                "shard_id": args.shard_id,
                "part": args.part,
                "record_count": len(records),
            }
        )
    )


if __name__ == "__main__":
    main()
