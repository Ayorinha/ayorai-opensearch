#!/usr/bin/env python3
"""Served path of ``/v1/check`` on one DEV shard's DEV-A records (rules and FactCG).

Preregistration: docs/benchmarks/PREREG-SERVED-PATH-FACTCG-DEVA.md (approved 2026-12-18).
Runs inside the protected shard job on the decrypted, inference-only DEV input: no gold
label is available here.

Fidelity: each record is sent to the real ASGI application in process
(``ayorai_attractor.api.app``), so request validation, passage selection, the rule stance
detector, FactCG and the ADR-002 Judge are exactly the served code. The job installs the
dependencies of ``docker/Dockerfile.factcg`` and the pinned model files, verified by their
SHA-256. Arm R uses ``ATTRACTOR_STANCE_BACKEND=rules`` and arm F ``factcg``; both are read
per request, so one process serves both arms with the same code.

DEV-B is excluded **before** any request (the fixed Calibration V2 split over every DEV
record), so no DEV-B record is ever sent. Responses 422/413 are API refusals and are kept
(the preregistration maps them to "not supported"); any 5xx or 429 is a technical failure
and stops the shard, so no verdict is ever invented.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b.common import (  # noqa: E402
    atomic_write_bytes,
    canonical_json,
    sha256_bytes,
)
from scripts.benchmarks.phase1b.factcg_next_shard import (  # noqa: E402
    _percentiles,
    dev_a_selection,
)

SCHEMA_VERSION = "phase1b-served-path-private-v1"
ARMS = {"R": "rules", "F": "factcg"}
EXPECTED_DETECTORS = {"R": "stance_detector.conservative/", "F": "stance_detector.factcg/"}
REFUSAL_STATUSES = frozenset({413, 422})
# Environment of the served application inside the shard: authentication off (in-process
# client, no network), rate limiting out of the way, audit trail in /tmp, and the
# per-request log lines silenced (the workflow logs of this repository are public, and a
# line per request would expose per-record status codes).
APP_ENVIRONMENT = {
    "ATTRACTOR_AUTH_MODE": "off",
    "ATTRACTOR_LOG_LEVEL": "CRITICAL",
    "ATTRACTOR_RATE_LIMIT_REQUESTS": "1000000000",
    "ATTRACTOR_RATE_LIMIT_WINDOW_SECONDS": "1",
    "ATTRACTOR_AUDIT_DB": "/tmp/phase1b-served-path-audit.sqlite3",
}

Post = Callable[[str, Mapping[str, Any]], tuple[int, Mapping[str, Any]]]


class TechnicalFailure(RuntimeError):
    """The served path could not answer (5xx, 429 or a malformed response)."""


def request_body(row: Mapping[str, Any]) -> dict[str, Any]:
    """One DEV record as a ``/v1/check`` request: one claim, one client-supplied document."""
    return {"claims": [str(row["claim"])], "documents": [{"id": "d", "text": str(row["doc"])}]}


def served_outcome(arm: str, status: int, body: Mapping[str, Any]) -> dict[str, Any]:
    """Verdict of one response, or the refusal status; fail on anything else."""
    if status in REFUSAL_STATUSES:
        return {"status_code": status, "verdict": None, "refused": True, "detector": None}
    if status != 200:
        raise TechnicalFailure(f"arm {arm}: HTTP {status}")
    results = body.get("results")
    engine = body.get("engine") or {}
    if not isinstance(results, list) or len(results) != 1:
        raise TechnicalFailure(f"arm {arm}: expected exactly one claim result")
    detector = str(engine.get("stance_detector", ""))
    if not detector.startswith(EXPECTED_DETECTORS[arm]):
        raise TechnicalFailure(f"arm {arm}: unexpected stance detector {detector[:40]!r}")
    verdict = results[0].get("verdict")
    return {"status_code": 200, "verdict": verdict, "refused": False, "detector": detector}


def score_records(
    records: Sequence[tuple[str, Mapping[str, Any]]],
    post: Post,
    set_backend: Callable[[str], None],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    out: list[dict[str, Any]] = []
    latencies: dict[str, list[float]] = {arm: [] for arm in ARMS}
    detectors: dict[str, set[str]] = {arm: set() for arm in ARMS}
    for rid, row in records:
        body = request_body(row)
        entry: dict[str, Any] = {"record_id": rid, "cohort": str(row["dataset"])}
        for arm, backend in ARMS.items():
            set_backend(backend)
            tick = time.perf_counter()
            status, payload = post("/v1/check", body)
            latencies[arm].append(time.perf_counter() - tick)
            outcome = served_outcome(arm, status, payload)
            if outcome["detector"]:
                detectors[arm].add(outcome.pop("detector"))
            else:
                outcome.pop("detector")
            entry[arm] = outcome
        out.append(entry)
    for arm, seen in detectors.items():
        if len(seen) > 1:
            raise TechnicalFailure(f"arm {arm}: the stance detector changed during the shard")
    costs = {
        arm: {
            "requests": len(latencies[arm]),
            "latency_seconds": _percentiles(latencies[arm]),
            "stance_detector": next(iter(detectors[arm]), None),
        }
        for arm in ARMS
    }
    return out, costs


def _in_process_client() -> tuple[Post, Callable[[str], None], float]:
    """The real application in process; returns (post, set_backend, model_load_seconds)."""
    for key, value in APP_ENVIRONMENT.items():
        os.environ[key] = value
    if not os.environ.get("ATTRACTOR_FACTCG_MODEL_DIR"):
        raise SystemExit("ATTRACTOR_FACTCG_MODEL_DIR must point to the verified model files")
    from fastapi.testclient import TestClient

    from ayorai_attractor.api.app import app

    # A server exception becomes HTTP 500 (a technical failure), never a traceback that
    # could carry request content into the public log.
    client = TestClient(app, raise_server_exceptions=False)
    client.__enter__()  # run the lifespan (configuration checks) once

    def post(path: str, body: Mapping[str, Any]) -> tuple[int, Mapping[str, Any]]:
        response = client.post(path, json=body)
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        return response.status_code, payload

    def set_backend(name: str) -> None:
        os.environ["ATTRACTOR_STANCE_BACKEND"] = name

    # Load (and hash-verify) the model once, on a synthetic request, before timing records.
    set_backend("factcg")
    started = time.perf_counter()
    status, payload = post(
        "/v1/check",
        {"claims": ["Atlas has 120 employees."], "documents": [{"id": "d", "text": "Atlas."}]},
    )
    served_outcome("F", status, payload)
    return post, set_backend, time.perf_counter() - started


def main() -> None:
    from scripts.benchmarks.phase1b.common import load_records, sha256_file
    from scripts.benchmarks.phase1b.factcg_v2 import resident_memory_mb
    from scripts.benchmarks.phase1b.run_shard import select_shard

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
    post, set_backend, load_seconds = _in_process_client()
    started = time.perf_counter()
    scored, costs = score_records(kept, post, set_backend)
    costs["F"]["model_load_seconds"] = load_seconds
    costs["peak_rss_mb"] = resident_memory_mb("VmHWM")
    package = {
        "schema_version": SCHEMA_VERSION,
        "split": "dev",
        "partition": "DEV-A only",
        "shard_id": args.shard_id,
        "dataset_revision": manifest["dataset_revision"],
        "code_sha": manifest["code_sha"],
        "split_mapping_sha256": split_digest,
        "dev_a_count": len(kept),
        "dev_b_skipped_unsent": dev_b_skipped,
        "total_seconds": time.perf_counter() - started,
        "costs": costs,
        "records": scored,
    }
    atomic_write_bytes(
        args.output, json.dumps(package, sort_keys=True, separators=(",", ":")).encode()
    )
    print(
        json.dumps(
            {
                "status": "served_path_shard_complete",
                "shard_id": args.shard_id,
                "dev_a_sent": len(kept),
                "dev_b_skipped_unsent": dev_b_skipped,
            }
        )
    )


if __name__ == "__main__":
    main()
