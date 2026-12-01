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
- ``w150-o1``: 150 words, same one-sentence overlap;
- ``w1000-o0``: 1,000 words without overlap (the official max_length of 2,048 tokens
  holds them; the official chunker uses about a third of it).

Also stored: the score of the eight sentences sharing the most content words with the
claim (lexical retrieval, no extra model) and, when removing citation markers changes
the claim, the official-window scores of the normalized claim.

Cost of each reading: the scorer records, for every scored pair, its share of the batch
wall time (batches are sorted by length, so pairs in a batch have similar length), its
input tokens and the process resident memory after the batch. ``run_records`` sums them
per reading; the evaluation turns them into latency and memory per candidate.

The control must reproduce the official FactCG scores (checked in CI on synthetic text
and in the DEV evaluation against the official score cache).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections.abc import Callable, Mapping, Sequence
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
    "w1000-o0": {"max_words": 1000, "overlap_sentences": 0},
}
CONTROL = "w550-o0"
TOP2_SOURCE = "w150-o1"
# A claim is split only when it has more than one sentence of at least this many words.
MIN_SUBCLAIM_WORDS = 3
# Lexical evidence retrieval: sentences sharing the most content words with the claim.
RETRIEVAL_SENTENCES = 8
MIN_CONTENT_WORD = 3
_WORD = re.compile(r"[^\W_]+", re.UNICODE)
# Citation markers such as "[1]", "[2, 3]" or "[4-6]" that the model was not trained on.
_CITATION = re.compile(r"\s*\[\d+(?:\s*[,;\-\u2013]\s*\d+)*\]")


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


def content_words(text: str) -> set[str]:
    return {w.lower() for w in _WORD.findall(text) if len(w) >= MIN_CONTENT_WORD}


def retrieve_evidence(doc: str, claim: str, *, sent_tokenize: Callable[[str], list[str]]) -> str:
    """The ``RETRIEVAL_SENTENCES`` document sentences sharing the most content words with
    the claim, in document order (ties keep the earlier sentence). No model is used."""
    sentences = [s for s in sent_tokenize(doc) if s.strip()]
    if len(sentences) <= RETRIEVAL_SENTENCES:
        return "\n".join(sentences)
    target = content_words(claim)
    overlap = [len(target & content_words(sentence)) for sentence in sentences]
    chosen = sorted(range(len(sentences)), key=lambda i: (-overlap[i], i))[:RETRIEVAL_SENTENCES]
    return "\n".join(sentences[i] for i in sorted(chosen))


def normalize_claim(claim: str) -> str:
    """Remove citation markers and collapse whitespace; text is otherwise unchanged."""
    cleaned = _CITATION.sub("", claim)
    cleaned = re.sub(r"\s+([.,;:!?])", r"\1", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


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
    normalized = normalize_claim(claim)
    return {
        "windows": windows,
        "subclaims": split_claim(claim, sent_tokenize=sent_tokenize),
        "retrieval": retrieve_evidence(doc, claim, sent_tokenize=sent_tokenize) or "",
        "normalized_claim": normalized if normalized and normalized != claim else None,
    }


def resident_memory_mb(field: str = "VmRSS") -> float | None:
    """Resident memory of this process in MiB (Linux /proc), or None where unavailable.

    ``VmRSS`` is the current resident set; ``VmHWM`` its peak since the process started.
    """
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith(f"{field}:"):
                return int(line.split()[1]) / 1024
    except OSError:
        return None
    return None


def summarize_costs(
    reading_of: Sequence[str], trace: Sequence[Mapping[str, Any]] | None
) -> dict[str, dict[str, Any]]:
    """Pairs, model seconds, input tokens and peak resident memory per reading."""
    out: dict[str, dict[str, Any]] = {}
    for index, reading in enumerate(reading_of):
        row = out.setdefault(
            reading,
            {
                "pairs": 0,
                "model_seconds": 0.0,
                "input_tokens_total": 0,
                "input_tokens_max": 0,
                "peak_rss_mb": None,
            },
        )
        row["pairs"] += 1
        step = trace[index] if trace else {}
        row["model_seconds"] += float(step.get("seconds", 0.0))
        row["input_tokens_total"] += int(step.get("tokens", 0))
        row["input_tokens_max"] = max(row["input_tokens_max"], int(step.get("tokens", 0)))
        rss = step.get("rss_mb")
        if rss is not None:
            row["peak_rss_mb"] = rss if row["peak_rss_mb"] is None else max(row["peak_rss_mb"], rss)
    return out


def merge_costs(
    total: dict[str, dict[str, Any]], part: Mapping[str, Mapping[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Add one batch of per-reading costs into a running total (in place)."""
    for reading, row in part.items():
        if reading not in total:
            total[reading] = dict(row)
            continue
        current = total[reading]
        for key in ("pairs", "model_seconds", "input_tokens_total"):
            current[key] += row[key]
        current["input_tokens_max"] = max(current["input_tokens_max"], row["input_tokens_max"])
        peaks = [v for v in (current["peak_rss_mb"], row["peak_rss_mb"]) if v is not None]
        current["peak_rss_mb"] = max(peaks) if peaks else None
    return total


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
        self.loaded_rss_mb = resident_memory_mb()
        self.last_trace: list[dict[str, Any]] = []

    def score(self, pairs: Sequence[tuple[str, str]]) -> list[float]:
        """Score (window, claim) pairs, batching by length like the official runner."""
        order = sorted(range(len(pairs)), key=lambda i: (len(pairs[i][0]) + len(pairs[i][1]), i))
        scores = [0.0] * len(pairs)
        trace: list[dict[str, Any]] = [{} for _ in pairs]
        with self.torch.inference_mode():
            for offset in range(0, len(order), self.batch_size):
                batch = order[offset : offset + self.batch_size]
                started = time.perf_counter()
                inputs = self.encode(
                    self.tokenizer,
                    self.protocol,
                    [pairs[i][0] for i in batch],
                    [pairs[i][1] for i in batch],
                )
                logits = self.model(**inputs).logits
                probabilities = self.torch.softmax(logits.float(), dim=-1)[:, self.support_id]
                values = probabilities.tolist()
                seconds = (time.perf_counter() - started) / len(batch)
                rss = resident_memory_mb()
                tokens = inputs["attention_mask"].sum(dim=1).tolist()
                for index, value, count in zip(batch, values, tokens, strict=True):
                    scores[index] = float(value)
                    trace[index] = {"seconds": seconds, "tokens": int(count), "rss_mb": rss}
        self.last_trace = trace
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
    costs: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Per-record window scores for every windowing, claim sentence and the top-2 read.

    When ``costs`` is given, the per-reading cost of this call is added to it (see
    ``summarize_costs``). Readings: each windowing for the claim, ``<windowing>+subclaims``
    for the sentences of multi-sentence claims, ``retrieval``, ``normalized_w550`` and
    ``top2_w150``.
    """
    plans = []
    pairs: list[tuple[str, str]] = []
    reading_of: list[str] = []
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
                reading = name if claim_index == 0 else f"{name}+subclaims"
                reading_of.extend([reading] * len(windows))
        slots[("retrieval", 0)] = [len(pairs)]
        pairs.append((plan["retrieval"], claims[0]))
        reading_of.append("retrieval")
        if plan["normalized_claim"] is not None:
            official = plan["windows"][CONTROL]
            slots[("normalized", 0)] = list(range(len(pairs), len(pairs) + len(official)))
            pairs.extend((window, plan["normalized_claim"]) for window in official)
            reading_of.extend(["normalized_w550"] * len(official))
        plans.append((record_id, row, plan, claims, slots))
    flat = scorer.score(pairs)
    if costs is not None:
        merge_costs(costs, summarize_costs(reading_of, getattr(scorer, "last_trace", None)))

    second: list[tuple[str, str]] = []
    results = []
    for record_id, row, plan, claims, slots in plans:
        variants = {}
        for name in WINDOWINGS:
            per_claim = [[flat[i] for i in slots[(name, c)]] for c in range(len(claims))]
            variants[name] = {"claim": per_claim[0], "subclaims": per_claim[1:]}
        source = plan["windows"][TOP2_SOURCE]
        second.append((top2_text(source, variants[TOP2_SOURCE]["claim"]), claims[0]))
        normalized = slots.get(("normalized", 0))
        results.append(
            {
                "record_id": record_id,
                "cohort": str(row["dataset"]),
                "variants": variants,
                "retrieval": flat[slots[("retrieval", 0)][0]],
                "normalized_w550": [flat[i] for i in normalized] if normalized else None,
            }
        )
    for result, value in zip(results, scorer.score(second), strict=True):
        result["top2_w150"] = value
    if costs is not None:
        merge_costs(
            costs,
            summarize_costs(["top2_w150"] * len(second), getattr(scorer, "last_trace", None)),
        )
    return results


def part_of(selected: Sequence[Any], part: int, parts: int) -> list[Any]:
    """Cases ``part``, ``part + parts``, ``part + 2 * parts``... of a shard, in manifest order.

    For a fixed ``parts`` the slices of ``part = 0..parts-1`` cover every case of the shard
    exactly once.
    """
    if not 0 <= part < parts:
        raise ValueError("part must be in [0, parts)")
    return list(selected[part::parts])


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
    selected = part_of(selected, args.part, args.parts)
    sent_tokenize, count_words = _nltk()
    scorer = FactCGScorer()
    costs: dict[str, dict[str, Any]] = {}
    started = time.perf_counter()
    records = run_records(
        selected, scorer, sent_tokenize=sent_tokenize, count_words=count_words, costs=costs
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
        "case_count": len(records),
        "reading_costs": costs,
        "model_loaded_rss_mb": scorer.loaded_rss_mb,
        "peak_rss_mb": resident_memory_mb("VmHWM"),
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
