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
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

# Run as a script (the N7/N8 workflow does), the repository root must be importable.
ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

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


def overlap_by_stream(
    evaluation: Mapping[str, Sequence[str]],
    training_texts: Iterable[str],
    *,
    n: int = 13,
    stride: int = 10,
    min_shared: int = 1,
) -> dict[str, Any]:
    """Same report as ``overlap_report`` for a training corpus too large to index.

    The evaluation n-grams are indexed (small); the training corpus is streamed and every
    ``stride``-th n-gram of each training text is looked up. A copied document shares
    hundreds of n-grams, so sampling the training side keeps the detection of copies while
    bounding the work; isolated short overlaps can be missed (stated in the report).
    Two passes: collect the evaluation n-grams that occur in training, then count, per
    evaluation text, how many of its n-grams are in that set.
    """
    if stride < 1 or min_shared < 1:
        raise ValueError("stride and min_shared must be positive")
    index: set[str] = set()
    for texts in evaluation.values():
        for text in texts:
            index |= shingles(text, n)
    hit: set[str] = set()
    streamed = 0
    for text in training_texts:
        streamed += 1
        words = [w.lower() for w in _WORD.findall(text)]
        if len(words) < n:
            grams = [" ".join(words)] if words else []
        else:
            grams = [" ".join(words[i : i + n]) for i in range(0, len(words) - n + 1, stride)]
        for gram in grams:
            digest = hashlib.sha256(gram.encode("utf-8")).hexdigest()[:16]
            if digest in index:
                hit.add(digest)
    report = overlap_report(evaluation, hit, n=n, min_shared=min_shared)
    report |= {"training_texts_streamed": streamed, "training_stride": stride}
    return report


# N0 of the N7/N8 preregistration: DocNLI train (in the ModernBERT-NLI training mix)
# against the DEV-A documents. Pinned dataset revision and per-file SHA-256.
DOCNLI = {
    "repo": "tasksource/doc-nli",
    "revision": "9b32389b6e21e232b8114f259f762f91fb486aff",
    "train_files": {
        "data/train-00000-of-00004-9ff39ffbff374ac6.parquet": (
            "231e4530c913a455630933da0a37a183107f183ab64d6715ba9a1ea1aa0e11b4"
        ),
        "data/train-00001-of-00004-0f7b457e874053e1.parquet": (
            "a773e33d80a0f49c87424f274d5bc63d3c45c5d2036b370d2cd319071dd863db"
        ),
        "data/train-00002-of-00004-0a22f1270cd5e1df.parquet": (
            "bb922343d1646efc3455e0640c5ff12915838c5641129418ed11182e5d72e076"
        ),
        "data/train-00003-of-00004-47316e7b9a9bafe4.parquet": (
            "b3607336f6b8b8eee277715f33f7261ef9bc236d0b51d1b087c4d655f9468644"
        ),
    },
}


def dev_a_documents(rows: Sequence[Mapping[str, Any]]) -> dict[str, list[str]]:
    """Unique DEV-A documents per dataset (many claims share one document)."""
    from scripts.benchmarks.phase1b.calibration_v2 import split_dev_a_b

    by_id = {str(row["record_id"]): row for row in rows}
    ids = sorted(by_id)
    split, _ = split_dev_a_b(ids, [str(by_id[i]["dataset"]) for i in ids])
    groups: dict[str, set[str]] = {}
    for rid in ids:
        if split[rid] == "DEV-A":
            groups.setdefault(str(by_id[rid]["dataset"]), set()).add(str(by_id[rid]["doc"]))
    return {group: sorted(docs) for group, docs in sorted(groups.items())}


def main() -> None:
    import argparse
    import json

    from scripts.benchmarks.phase1b.common import atomic_write_bytes, canonical_json, load_records

    parser = argparse.ArgumentParser(description="N0: DocNLI train vs DEV-A documents")
    parser.add_argument("--dataset-path", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    import pyarrow.parquet as pq
    from huggingface_hub import hf_hub_download

    def premises():
        for name, expected in DOCNLI["train_files"].items():
            path = Path(
                hf_hub_download(
                    DOCNLI["repo"], name, repo_type="dataset", revision=DOCNLI["revision"]
                )
            )
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise SystemExit(f"DocNLI file {name} does not match its pinned SHA-256")
            table = pq.read_table(path, columns=["premise"])
            for batch in table.to_batches(max_chunksize=20000):
                yield from (str(v) for v in batch.column(0).to_pylist())

    evaluation = dev_a_documents(load_records(args.dataset_path))
    report = overlap_by_stream(evaluation, premises())
    report |= {
        "study": "N0 of PREREG-FACTCG-NEXT-N7-N8-DEVA",
        "training_source": DOCNLI,
        "evaluation": "unique DEV-A documents per dataset; no labels read",
        "note": (
            "sampled training n-grams: copied documents are detected, "
            "isolated short overlaps may be missed"
        ),
    }
    atomic_write_bytes(args.output, canonical_json(report) + b"\n")
    print(json.dumps({g: v["flagged"] for g, v in report["groups"].items()}))


if __name__ == "__main__":
    main()
