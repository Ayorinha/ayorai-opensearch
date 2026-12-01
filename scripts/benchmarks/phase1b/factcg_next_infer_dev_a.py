#!/usr/bin/env python3
"""Score DEV-A only with one pinned FactCG Next NLI model.

The input is the inference-only DEV artifact: record_id, doc, claim and dataset. Gold
labels are neither accepted nor loaded. DEV-B records are used only to reconstruct the
frozen partition and are never passed to the model. The output contains aggregate
provenance plus per-record scores, and must be encrypted before artifact upload.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b.calibration_v2 import split_dev_a_b  # noqa: E402
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS  # noqa: E402
from scripts.benchmarks.phase1b.common import (  # noqa: E402
    MANIFEST_SCHEMA_VERSION,
    RECORD_ID_METHOD,
    atomic_write_bytes,
    canonical_json,
    sha256_bytes,
)
from scripts.benchmarks.phase1b.factcg_next_scorers import NLI_MODELS, NliVerifier  # noqa: E402


def score_dev_a(
    rows: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    *,
    model: str,
    source_run_id: str,
    code_sha: str,
    verifier: Any,
    sent_tokenize: Callable[[str], list[str]],
) -> dict[str, Any]:
    """Validate full DEV identity coverage, then invoke the model on DEV-A records only."""
    if model not in NLI_MODELS:
        raise ValueError("model is not a preregistered FactCG Next NLI model")
    if not source_run_id or not source_run_id.isdigit():
        raise ValueError("source_run_id must be numeric")
    if (
        manifest.get("split") != "dev"
        or manifest.get("schema_version") != MANIFEST_SCHEMA_VERSION
        or manifest.get("record_id_method") != RECORD_ID_METHOD
    ):
        raise ValueError("only the pinned DEV inference manifest is accepted")
    body = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if manifest.get("manifest_sha256") != sha256_bytes(canonical_json(body)):
        raise ValueError("DEV manifest digest verification failed")

    ordered = sorted(rows, key=lambda row: str(row.get("record_id", "")))
    ids: list[str] = []
    cohorts: list[str] = []
    indexed: dict[str, Mapping[str, Any]] = {}
    for row in ordered:
        if set(row) != {"record_id", "doc", "claim", "dataset"}:
            raise ValueError("inference rows must contain only record_id, doc, claim and dataset")
        record_id = row["record_id"]
        cohort = row["dataset"]
        if not isinstance(record_id, str) or not record_id:
            raise ValueError("record_id must be a non-empty string")
        if not isinstance(cohort, str) or cohort not in COHORTS:
            raise ValueError("DEV cohort is outside the preregistered datasets")
        if not isinstance(row["doc"], str) or not isinstance(row["claim"], str):
            raise ValueError("document and claim must be strings")
        if record_id in indexed:
            raise ValueError("duplicate DEV record_id")
        ids.append(record_id)
        cohorts.append(cohort)
        indexed[record_id] = row

    manifest_ids = [
        str(record_id)
        for shard in manifest.get("shards", [])
        for record_id in shard.get("record_ids", [])
    ]
    if (
        len(ids) != manifest.get("sample_count")
        or len(manifest_ids) != manifest.get("sample_count")
        or len(set(manifest_ids)) != len(manifest_ids)
        or set(ids) != set(manifest_ids)
    ):
        raise ValueError("inference rows do not cover the DEV manifest exactly once")
    if set(cohorts) != set(COHORTS):
        raise ValueError("the 11 preregistered datasets are required")

    split, split_sha256 = split_dev_a_b(ids, cohorts)
    selected_ids = [record_id for record_id in ids if split[record_id] == "DEV-A"]
    if not selected_ids:
        raise ValueError("DEV-A partition is empty")

    started = time.perf_counter()
    output_records: list[dict[str, Any]] = []
    total_windows = truncated_windows = claims_truncated = 0
    for record_id in selected_ids:
        row = indexed[record_id]
        verdict = verifier.score(str(row["doc"]), str(row["claim"]), sent_tokenize)
        if (
            not math.isfinite(float(verdict.support))
            or not 0.0 <= float(verdict.support) <= 1.0
            or verdict.contradiction is None
            or not math.isfinite(float(verdict.contradiction))
            or not 0.0 <= float(verdict.contradiction) <= 1.0
        ):
            raise ValueError("NLI verifier returned invalid probabilities")
        output_records.append(
            {
                "record_id": record_id,
                "cohort": str(row["dataset"]),
                "support": float(verdict.support),
                "contradiction": float(verdict.contradiction),
                "windows": int(verdict.windows),
                "truncated_windows": int(verdict.truncated_windows),
                "claim_truncated": bool(verdict.claim_truncated),
            }
        )
        total_windows += int(verdict.windows)
        truncated_windows += int(verdict.truncated_windows)
        claims_truncated += int(verdict.claim_truncated)

    return {
        "schema_version": "phase1b-factcg-next-nli-dev-a-v1",
        "split": "dev",
        "partition": "DEV-A only",
        "model": model,
        "model_repo": NLI_MODELS[model]["repo"],
        "model_revision": NLI_MODELS[model]["revision"],
        "dataset_revision": manifest["dataset_revision"],
        "source_run_id": source_run_id,
        "source_code_sha": str(manifest["code_sha"]),
        "code_sha": code_sha,
        "dataset_sha256": str(manifest["dataset_sha256"]),
        "model_id": model,
        "shard_id": model,
        "document_count": len(output_records),
        "split_mapping_sha256": split_sha256,
        "all_dev_ids": ids,
        "all_dev_cohorts": cohorts,
        "dev_a_count": len(output_records),
        "record_count": len(output_records),
        "operational": {
            "elapsed_seconds": time.perf_counter() - started,
            "total_windows": total_windows,
            "truncated_windows": truncated_windows,
            "claims_truncated": claims_truncated,
        },
        "records": output_records,
        "instance_level_output_published": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset-path", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--model", required=True, choices=tuple(NLI_MODELS))
    parser.add_argument("--source-run-id", required=True)
    parser.add_argument("--code-sha", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--nltk-data-dir", required=True, type=Path)
    args = parser.parse_args()

    from scripts.benchmarks.phase1b.factcg_next_dev_eval import require_approved_preregistration

    require_approved_preregistration()

    from scripts.benchmarks.phase1b.common import load_records
    from scripts.benchmarks.phase1b.run_shard import load_nltk_pin, prepare_nltk_runtime
    from scripts.benchmarks.phase1b.vendor_nltk import sent_tokenize

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    rows = load_records(args.dataset_path)
    prepare_nltk_runtime(load_nltk_pin(), args.nltk_data_dir)
    verifier = NliVerifier(args.model, pinned_tokenizer=True, per_claim_budget=True)
    smoke = verifier.score(
        "A protected workflow performs a model loading smoke test.",
        "The workflow checks that the model loads and returns probabilities.",
        sent_tokenize,
    )
    if (
        not math.isfinite(float(smoke.support))
        or not 0.0 <= float(smoke.support) <= 1.0
        or smoke.contradiction is None
        or not math.isfinite(float(smoke.contradiction))
        or not 0.0 <= float(smoke.contradiction) <= 1.0
    ):
        raise ValueError("NLI model smoke test returned invalid probabilities")
    package = score_dev_a(
        rows,
        manifest,
        model=args.model,
        source_run_id=args.source_run_id,
        code_sha=args.code_sha,
        verifier=verifier,
        sent_tokenize=sent_tokenize,
    )
    atomic_write_bytes(args.output, canonical_json(package) + b"\n")
    print(
        json.dumps(
            {
                "status": "scored",
                "partition": "DEV-A only",
                "model": args.model,
                "record_count": package["record_count"],
                "synthetic_runtime_smoke_test": "passed",
                "score_sha256": sha256_bytes(canonical_json(package)),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
