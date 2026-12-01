#!/usr/bin/env python3
"""FactCG Next N7/N8: score one DEV shard's DEV-A records with the two NLI models.

Preregistration: docs/benchmarks/PREREG-FACTCG-NEXT-N7-N8-DEVA.md. Runs inside the
protected shard job on the decrypted, inference-only DEV input (no gold labels here).

DEV-B is excluded **before** inference: the DEV-A/DEV-B split is computed from every DEV
record id and dataset of the inference input (the fixed Calibration V2 split), and only
the shard's DEV-A records are scored, so no DEV-B score is ever computed. The package
records how many DEV-B records of the shard were skipped and the split digest, which the
evaluation checks.

Models (pinned revisions, ``trust_remote_code=False``, fixes F1-F3): DeBERTa-NLI and
ModernBERT-NLI, loaded one after the other to bound memory. Per record and model: support,
contradiction, windows, truncated windows and whether the claim was truncated; per model:
load time, latency percentiles and peak memory.
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b.calibration_v2 import split_dev_a_b  # noqa: E402
from scripts.benchmarks.phase1b.common import (  # noqa: E402
    atomic_write_bytes,
    canonical_json,
    sha256_bytes,
)

SCHEMA_VERSION = "phase1b-factcg-next-private-v1"
MODEL_KEYS = {"deberta-nli": "deberta_nli", "modernbert-nli": "modernbert_nli"}


def dev_a_selection(
    all_rows: Sequence[Mapping[str, Any]], selected: Sequence[tuple[str, Mapping[str, Any]]]
) -> tuple[list[tuple[str, Mapping[str, Any]]], int, str]:
    """Keep the DEV-A records of a shard; return them, the DEV-B count and the split digest.

    The split is computed over every DEV record of the inference input, exactly as the
    evaluation computes it, so a shard can never classify a record differently.
    """
    by_id = {str(row["record_id"]): row for row in all_rows}
    if len(by_id) != len(all_rows):
        raise ValueError("duplicate record_id in the inference input")
    ids = sorted(by_id)
    split, digest = split_dev_a_b(ids, [str(by_id[i]["dataset"]) for i in ids])
    kept = [(rid, row) for rid, row in selected if split[rid] == "DEV-A"]
    return kept, len(selected) - len(kept), digest


def _percentiles(values: Sequence[float]) -> dict[str, float]:
    ordered = sorted(values)
    if not ordered:
        return {"mean": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0}
    pick = lambda q: ordered[min(len(ordered) - 1, int(q * len(ordered)))]  # noqa: E731
    return {
        "mean": sum(ordered) / len(ordered),
        "p50": pick(0.5),
        "p95": pick(0.95),
        "p99": pick(0.99),
    }


def score_records(
    records: Sequence[tuple[str, Mapping[str, Any]]], sent_tokenize: Any
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    from scripts.benchmarks.phase1b.factcg_next_scorers import NLI_MODELS, NliVerifier
    from scripts.benchmarks.phase1b.factcg_v2 import resident_memory_mb

    out: dict[str, dict[str, Any]] = {
        rid: {"record_id": rid, "cohort": str(row["dataset"])} for rid, row in records
    }
    costs: dict[str, Any] = {}
    for model, key in MODEL_KEYS.items():
        started = time.perf_counter()
        verifier = NliVerifier(model)
        load_seconds = time.perf_counter() - started
        latencies = []
        for rid, row in records:
            tick = time.perf_counter()
            verdict = verifier.score(str(row["doc"]), str(row["claim"]), sent_tokenize)
            latencies.append(time.perf_counter() - tick)
            out[rid][key] = {
                "support": verdict.support,
                "contradiction": verdict.contradiction,
                "windows": verdict.windows,
                "truncated_windows": verdict.truncated_windows,
                "claim_truncated": verdict.claim_truncated,
            }
        costs[key] = {
            "revision": NLI_MODELS[model]["revision"],
            "load_seconds": load_seconds,
            "latency_seconds": _percentiles(latencies),
            "pairs": len(records),
            "truncated_windows": sum(out[r][key]["truncated_windows"] for r, _ in records),
            "claims_truncated": sum(out[r][key]["claim_truncated"] for r, _ in records),
            "peak_rss_mb_so_far": resident_memory_mb("VmHWM"),
        }
        del verifier
        gc.collect()
    return out, costs


def main() -> None:
    from scripts.benchmarks.phase1b.common import load_records, sha256_file
    from scripts.benchmarks.phase1b.run_shard import (
        load_nltk_pin,
        prepare_nltk_runtime,
        select_shard,
    )
    from scripts.benchmarks.phase1b.vendor_nltk import sent_tokenize

    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-path", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--shard-id", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    body = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if manifest.get("manifest_sha256") != sha256_bytes(canonical_json(body)):
        raise ValueError("DEV manifest digest verification failed")
    if sha256_file(args.dataset_path) != manifest.get("inference_dataset_sha256"):
        raise ValueError("inference-only DEV dataset SHA-256 does not match the manifest")
    all_rows = load_records(args.dataset_path)
    selected = select_shard(manifest, all_rows, args.shard_id)
    kept, dev_b_skipped, split_digest = dev_a_selection(all_rows, selected)
    prepare_nltk_runtime(load_nltk_pin(), Path(os.environ["PHASE1B_NLTK_DATA"]))
    started = time.perf_counter()
    scored, costs = score_records(kept, sent_tokenize)
    package = {
        "schema_version": SCHEMA_VERSION,
        "split": "dev",
        "partition": "DEV-A only",
        "shard_id": args.shard_id,
        "dataset_revision": manifest["dataset_revision"],
        "code_sha": manifest["code_sha"],
        "split_mapping_sha256": split_digest,
        "dev_a_count": len(kept),
        "dev_b_skipped_unscored": dev_b_skipped,
        "total_seconds": time.perf_counter() - started,
        "costs": costs,
        "records": [scored[rid] for rid, _ in kept],
    }
    atomic_write_bytes(
        args.output, json.dumps(package, sort_keys=True, separators=(",", ":")).encode()
    )
    print(
        json.dumps(
            {
                "status": "factcg_next_shard_complete",
                "shard_id": args.shard_id,
                "dev_a_scored": len(kept),
                "dev_b_skipped_unscored": dev_b_skipped,
            }
        )
    )


if __name__ == "__main__":
    main()
