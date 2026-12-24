#!/usr/bin/env python3
"""Score equivalence of the Phase 1b inference stack across dependency versions (P4-01).

Runs ``run_shard.run_inference`` (the exact shard code: protocols, chunking, batching,
pinned model revisions) for mDeBERTa, MiniCheck and FactCG on deterministic synthetic
document/claim pairs and writes every score. Run it under two environments (for example
the historical transformers 4.55.4 lock and a candidate lock) and compare the two
reports with ``--compare``.

No benchmark data is used (no DEV, no TEST): documents are built from the fixed corpus of
``nltk_equivalence`` (hand-written edge cases and seeded synthetic text), and claims are
sentences of the document, perturbed sentences, or sentences of another document.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b import nltk_equivalence  # noqa: E402

SEED = 20261128
DOCUMENTS = 30
MODELS = ("mdeberta", "minicheck", "factcg")
# Float32 noise bound for "same scores"; decisions at 0.5 must not change at all.
MAX_ABS_DIFF = 1e-5
# The CI matrix starts its jobs at once and anonymous Hub requests are rate limited
# (HTTP 429); the Hub client's own retries give up in under a minute. Prefetching with
# a longer, jittered backoff spreads the jobs out; scoring then reads the cache offline.
PREFETCH_ATTEMPTS = 6
PREFETCH_BASE_DELAY = 30.0
_JITTER = random.SystemRandom()


def records() -> list[tuple[str, dict[str, Any]]]:
    rng = random.Random(SEED)
    pool = [text for _, text in nltk_equivalence.corpus("fixed") if len(text.split()) >= 4]
    rows: list[tuple[str, dict[str, Any]]] = []
    for index in range(DOCUMENTS):
        # Short, medium and long documents, so that every chunking path is exercised.
        size = (1, 5, 20)[index % 3]
        sentences = [rng.choice(pool) for _ in range(size)]
        doc = " ".join(sentences)
        other = rng.choice(pool)
        words = rng.choice(sentences).split()
        rng.shuffle(words)
        claims = {
            "in-doc": rng.choice(sentences),
            "perturbed": " ".join(words),
            "unrelated": other,
        }
        for kind, claim in claims.items():
            rid = hashlib.sha256(f"{index}:{kind}".encode()).hexdigest()
            rows.append((rid, {"doc": doc, "claim": claim, "dataset": f"synthetic-{kind}"}))
    return rows


def _permanent_hub_error(error: BaseException) -> bool:
    """Missing or gated repositories and revisions do not get better by waiting."""
    try:
        from huggingface_hub.errors import (
            GatedRepoError,
            RepositoryNotFoundError,
            RevisionNotFoundError,
        )
    except ImportError:  # pragma: no cover - every pinned environment has them
        return False
    return isinstance(error, (GatedRepoError, RepositoryNotFoundError, RevisionNotFoundError))


def prefetch(
    models: tuple[str, ...] = MODELS,
    *,
    attempts: int = PREFETCH_ATTEMPTS,
    base_delay: float = PREFETCH_BASE_DELAY,
    download: Callable[..., Any] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    jitter: Callable[[], float] = _JITTER.random,
) -> None:
    """Download the pinned revisions of ``models`` into the Hub cache.

    Fetches the same full snapshots ``run_shard.run_inference`` loads, so scoring can
    run with ``HF_HUB_OFFLINE=1``. Transient failures are retried after
    ``base_delay * 2**attempt``, scaled by a random factor in [0.5, 1) so parallel jobs
    do not retry in step; permanent ones (missing or gated repository or revision) and
    the last failure are raised.
    """
    from scripts.benchmarks.phase1b.common import MODELS as SPECS

    if download is None:
        from huggingface_hub import snapshot_download as download
    for model_id in models:
        spec = SPECS[model_id]
        for attempt in range(attempts):
            try:
                download(repo_id=spec["repo"], revision=spec["revision"])
                break
            except Exception as error:
                if _permanent_hub_error(error) or attempt == attempts - 1:
                    raise
                delay = base_delay * 2**attempt * (0.5 + jitter() / 2)
                print(
                    f"prefetch {model_id}: {type(error).__name__}; retry in {delay:.0f}s",
                    file=sys.stderr,
                    flush=True,
                )
                sleep(delay)


def run(models: tuple[str, ...] = MODELS) -> dict[str, Any]:
    import torch
    import transformers

    from scripts.benchmarks.phase1b.run_shard import run_inference

    selected = records()
    report: dict[str, Any] = {
        "versions": {"torch": torch.__version__, "transformers": transformers.__version__},
        "records": len(selected),
        "records_sha256": hashlib.sha256(
            json.dumps(selected, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest(),
        "models": {},
    }
    for model_id in models:
        scored, operational = run_inference(selected, model_id=model_id)
        report["models"][model_id] = {
            "scores": {row["record_id"]: row["score"] for row in scored},
            "block_count": operational["block_count"],
            "token_count_by_unit": operational["token_count_by_unit"],
            "truncation_count": operational["truncation_count"],
        }
    return report


def merge(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """Join per-model reports of one environment (run in parallel CI jobs)."""
    merged = {key: value for key, value in reports[0].items() if key != "models"}
    merged["models"] = {}
    for report in reports:
        if report["records_sha256"] != merged["records_sha256"]:
            raise SystemExit("per-model reports were run on different records")
        if report["versions"] != merged["versions"]:
            raise SystemExit("per-model reports come from different environments")
        merged["models"].update(report["models"])
    return merged


def compare(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    if first["records_sha256"] != second["records_sha256"]:
        raise SystemExit("the two reports were run on different records")
    result: dict[str, Any] = {"versions": [first["versions"], second["versions"]], "models": {}}
    for model_id in MODELS:
        a, b = first["models"][model_id], second["models"][model_id]
        diffs = [abs(a["scores"][rid] - b["scores"][rid]) for rid in a["scores"]]
        flips = sum(
            1 for rid in a["scores"] if (a["scores"][rid] >= 0.5) != (b["scores"][rid] >= 0.5)
        )
        same_chunks = (
            a["block_count"] == b["block_count"]
            and a["token_count_by_unit"] == b["token_count_by_unit"]
            and a["truncation_count"] == b["truncation_count"]
        )
        result["models"][model_id] = {
            "max_abs_diff": max(diffs),
            "decision_flips_at_0_5": flips,
            "same_chunking": same_chunks,
            "records_over_bound": sum(1 for d in diffs if d > MAX_ABS_DIFF),
            "chunking": {
                key: [a[key], b[key]]
                for key in ("block_count", "token_count_by_unit", "truncation_count")
                if a[key] != b[key]
            },
            "equivalent": max(diffs) <= MAX_ABS_DIFF and flips == 0 and same_chunks,
        }
    result["equivalent"] = all(m["equivalent"] for m in result["models"].values())
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--compare", nargs=2, type=Path, metavar=("BASELINE", "CANDIDATE"))
    parser.add_argument("--model", choices=MODELS, action="append")
    parser.add_argument("--merge", nargs="+", type=Path, metavar="REPORT")
    parser.add_argument(
        "--prefetch", action="store_true", help="only download the pinned model revisions"
    )
    args = parser.parse_args()
    if args.prefetch:
        prefetch(tuple(args.model) if args.model else MODELS)
        return
    if args.merge:
        if not args.output:
            parser.error("--output is required with --merge")
        reports = [json.loads(p.read_text(encoding="utf-8")) for p in args.merge]
        args.output.write_text(json.dumps(merge(reports)) + "\n", encoding="utf-8")
        return
    if args.compare:
        first, second = (json.loads(p.read_text(encoding="utf-8")) for p in args.compare)
        result = compare(first, second)
        print(json.dumps(result, indent=2))
        if args.output:
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        raise SystemExit(0 if result["equivalent"] else 1)
    if not args.output:
        parser.error("--output is required unless --compare is given")
    report = run(tuple(args.model) if args.model else MODELS)
    args.output.write_text(json.dumps(report) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "models"}, indent=2))


if __name__ == "__main__":
    main()
