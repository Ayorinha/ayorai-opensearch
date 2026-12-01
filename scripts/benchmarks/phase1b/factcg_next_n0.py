#!/usr/bin/env python3
"""Run the preregistered DocNLI 13-gram overlap screen on DEV-A only.

The public DocNLI training snapshot is pinned by commit. The report contains aggregate
counts and provenance only; it never writes evaluation text, claims, record IDs or hashes.
Gold labels are not loaded or required.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Iterable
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
    canonical_json,
    load_records,
    sha256_bytes,
    sha256_file,
)
from scripts.benchmarks.phase1b.factcg_next_contamination import overlap_report, shingles  # noqa: E402

DOCNLI_REPO = "tasksource/doc-nli"
DOCNLI_REVISION = "9b32389b6e21e232b8114f259f762f91fb486aff"
DOCNLI_TRAIN_EXAMPLES = 861708
NGRAM_SIZE = 13
MIN_SHARED = 1


def build_docnli_training_index(
    parquet_paths: Iterable[Path],
) -> tuple[set[str], int, int, list[dict[str, str]]]:
    """Index unique DocNLI train premises, streaming Parquet batches."""
    import pyarrow.parquet as pq

    seen: set[str] = set()
    index: set[str] = set()
    examples = 0
    files: list[dict[str, str]] = []
    for path in sorted(parquet_paths):
        files.append({"name": path.name, "sha256": sha256_file(path)})
        parquet = pq.ParquetFile(path)
        for batch in parquet.iter_batches(columns=["premise"], batch_size=4096):
            for premise in batch.column(0).to_pylist():
                examples += 1
                if not isinstance(premise, str) or not premise or premise in seen:
                    continue
                seen.add(premise)
                index.update(shingles(premise, NGRAM_SIZE))
    if not examples or not seen or not index:
        raise ValueError("pinned DocNLI train split is empty or malformed")
    return index, examples, len(seen), files


def build_n0_report(
    rows: list[dict[str, Any]],
    manifest: dict[str, Any],
    training_index: set[str],
    *,
    training_examples: int,
    unique_training_premises: int,
    training_files: list[dict[str, str]],
    source_run_id: str,
) -> dict[str, Any]:
    """Validate complete DEV identity coverage and compare only DEV-A documents."""
    if (
        manifest.get("split") != "dev"
        or manifest.get("schema_version") != MANIFEST_SCHEMA_VERSION
        or manifest.get("record_id_method") != RECORD_ID_METHOD
    ):
        raise ValueError("N0 accepts only the pinned inference-only DEV manifest")
    body = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if manifest.get("manifest_sha256") != sha256_bytes(canonical_json(body)):
        raise ValueError("DEV manifest digest verification failed")

    ordered = sorted(rows, key=lambda row: str(row.get("record_id", "")))
    ids: list[str] = []
    cohorts: list[str] = []
    indexed: dict[str, dict[str, Any]] = {}
    for row in ordered:
        if set(row) != {"record_id", "doc", "claim", "dataset"}:
            raise ValueError("inference rows must contain only record_id, doc, claim and dataset")
        record_id, cohort = row["record_id"], row["dataset"]
        if not isinstance(record_id, str) or not record_id:
            raise ValueError("record_id must be a non-empty string")
        if not isinstance(cohort, str) or cohort not in COHORTS:
            raise ValueError("DEV cohort is outside the preregistered datasets")
        if not isinstance(row["doc"], str) or not isinstance(row["claim"], str):
            raise ValueError("document and claim must be strings")
        if record_id in indexed:
            raise ValueError("duplicate DEV record_id")
        indexed[record_id] = row
        ids.append(record_id)
        cohorts.append(cohort)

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
    evaluation: dict[str, list[str]] = defaultdict(list)
    for record_id in ids:
        if split[record_id] == "DEV-A":
            evaluation[str(indexed[record_id]["dataset"])].append(str(indexed[record_id]["doc"]))
    report = overlap_report(
        evaluation,
        training_index,
        n=NGRAM_SIZE,
        min_shared=MIN_SHARED,
    )
    result = {
        "schema_version": "phase1b-factcg-next-n0-docnli-overlap-v1",
        "split": "dev",
        "partition": "DEV-A only",
        "source_run_id": source_run_id,
        "source_code_sha": str(manifest["code_sha"]),
        "dataset_revision": str(manifest["dataset_revision"]),
        "split_mapping_sha256": split_sha256,
        "evaluation_text": "document only; claims are not included",
        "training_source": {
            "repo": DOCNLI_REPO,
            "revision": DOCNLI_REVISION,
            "snapshot_status": (
                "reproducible public dataset snapshot; the model card identifies DocNLI as "
                "training data but does not disclose the exact checkpoint training commit"
            ),
            "model_training_snapshot_disclosed": False,
            "split": "train",
            "examples": training_examples,
            "unique_premises": unique_training_premises,
            "premise_ngram_count": len(training_index),
            "files": training_files,
        },
        "method": {
            "normalization": "lowercase Unicode words; underscores excluded",
            "n": NGRAM_SIZE,
            "min_shared": MIN_SHARED,
            "flag_rule": "at least one shared 13-gram; shorter texts compared as a whole",
            "exclusions": "none; overlap is reported as an interpretation caveat only",
            "interpretation_limit": (
                "this screen measures overlap against the pinned public snapshot; it is not "
                "proof that the exact training snapshot or every training example is known"
            ),
        },
        "overlap": report,
        "instance_level_output_published": False,
    }
    result["report_sha256"] = sha256_bytes(canonical_json(result))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset-path", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--dataset-dir", type=Path)
    parser.add_argument("--source-run-id", required=True)
    args = parser.parse_args()

    from scripts.benchmarks.phase1b.factcg_next_dev_eval import require_approved_preregistration

    require_approved_preregistration()

    from huggingface_hub import snapshot_download

    dataset_dir = args.dataset_dir or Path(
        snapshot_download(
            repo_id=DOCNLI_REPO,
            repo_type="dataset",
            revision=DOCNLI_REVISION,
            allow_patterns=["data/train-*.parquet"],
        )
    )
    parquet_paths = sorted((dataset_dir / "data").glob("train-*.parquet"))
    if len(parquet_paths) != 4:
        raise ValueError("pinned DocNLI train split must contain exactly four Parquet shards")
    training_index, examples, unique_premises, files = build_docnli_training_index(parquet_paths)
    if examples != DOCNLI_TRAIN_EXAMPLES:
        raise ValueError(
            f"pinned DocNLI train split has {examples} rows; expected {DOCNLI_TRAIN_EXAMPLES}"
        )
    result = build_n0_report(
        load_records(args.dataset_path),
        json.loads(args.manifest.read_text(encoding="utf-8")),
        training_index,
        training_examples=examples,
        unique_training_premises=unique_premises,
        training_files=files,
        source_run_id=args.source_run_id,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(canonical_json(result) + b"\n")
    print(
        json.dumps(
            {
                "status": "complete",
                "partition": "DEV-A only",
                "dev_a_count": sum(x["texts"] for x in result["overlap"]["groups"].values()),
                "report_sha256": result["report_sha256"],
                "instance_level_output_published": False,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
