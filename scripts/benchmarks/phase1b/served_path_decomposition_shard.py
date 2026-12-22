#!/usr/bin/env python3
"""Decomposition of the served-path loss with FactCG on one DEV shard's DEV-A records.

Preregistration: docs/benchmarks/PREREG-SERVED-PATH-DECOMPOSITION-DEVA.md (approved
2026-12-21). Runs inside the protected shard job on the decrypted, inference-only DEV
input: no gold label is available here.

Arms (preregistration §2), all with the pinned FactCG revision, threshold 0.5, the
instruction guard on and the ADR-002 Judge of the frozen code:

* **F** (reference): the served ``/v1/check`` with ``ATTRACTOR_STANCE_BACKEND=factcg``;
  the detector is the served ``FactCGStanceDetector`` itself, unchanged;
* **A1**: served reading, rule contradictions do **not** take precedence;
* **A2**: served reading, **no** number guard;
* **A3**: official FactCG windows (``chunk_factcg``, 550 words, whole document), rules and
  number guard on;
* **A4** (implementation control): official windows, no rules, no number guard.

F, A1 and A2 go through the real ASGI application in process (request validation,
passage selection, revalidation and the Judge are the served code); only the detector
object differs, and A1/A2 are variants defined in this script. A3 and A4 skip passage
selection: every window is one evidence item of the same document, then the served
pipeline and Judge decide as for the served passages. The arms share model scores: a
(claim, passage) pair is scored once per record.

DEV-B is excluded **before** any request, so no DEV-B record is read. Responses 422/413
are API refusals of arms F, A1 and A2 (class 0, counted apart); any 5xx, 429 or malformed
response is a technical failure and stops the shard, so no verdict is ever invented.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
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
from scripts.benchmarks.phase1b.served_path_shard import (  # noqa: E402
    APP_ENVIRONMENT,
    REFUSAL_STATUSES,
    TechnicalFailure,
    request_body,
)

SCHEMA_VERSION = "phase1b-served-path-decomposition-private-v1"
SERVED_ARMS = ("F", "A1", "A2")
WINDOW_ARMS = ("A3", "A4")
ARMS = SERVED_ARMS + WINDOW_ARMS
# (rule precedence, number guard) per arm; the instruction guard is always on.
ARM_FLAGS = {
    "F": (True, True),
    "A1": (False, True),
    "A2": (True, False),
    "A3": (True, True),
    "A4": (False, False),
}
FACTCG_CHUNK_WORDS = 550
STUDY_TAG = "study=served-path-decomposition/1"
WINDOW_TIME = datetime(2026, 12, 21, tzinfo=UTC)

Post = Callable[[str, Mapping[str, Any]], tuple[int, Mapping[str, Any]]]


def _folded(text: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", text.casefold())
        if not unicodedata.combining(char)
    )


def instruction_guard_fires(passage: str) -> bool:
    """The instruction guard of ``support_guards_pass`` alone (same regex, same folding)."""
    from ayorai_attractor.verification.factcg_stance import _INSTRUCTION_RE

    return _INSTRUCTION_RE.search(_folded(passage)) is not None


class SharedScores:
    """FactCG scores shared by every arm: one inference per (claim, passage) and record."""

    def __init__(self, backend: Any) -> None:
        self.backend = backend
        self.cache: dict[tuple[str, str], float] = {}
        self.inferences = 0

    def score(self, claim: str, passage: str) -> float:
        key = (claim, passage)
        if key not in self.cache:
            self.cache[key] = float(self.backend.support_score(claim, passage))
            self.inferences += 1
        return self.cache[key]

    def reset(self) -> None:
        """Drop the scores of the previous record (memory stays bounded)."""
        self.cache.clear()


class ArmScorer:
    """The backend one arm sees: same model and provenance, shared scores, pairs recorded."""

    def __init__(self, shared: SharedScores) -> None:
        self.shared = shared
        self.model_id = shared.backend.model_id
        self.revision = shared.backend.revision
        self.provenance_version = shared.backend.provenance_version
        self.pairs: set[tuple[str, str]] = set()

    def support_score(self, claim_text: str, passage_text: str) -> float:
        self.pairs.add((claim_text, passage_text))
        return self.shared.score(claim_text, passage_text)

    def take_instruction_actions(self) -> int:
        """Pairs of the current record where only the instruction guard blocked support."""
        from ayorai_attractor.verification.factcg_stance import FACTCG_SUPPORT_THRESHOLD

        fired = sum(
            1
            for pair in self.pairs
            if self.shared.cache[pair] >= FACTCG_SUPPORT_THRESHOLD
            and instruction_guard_fires(pair[1])
        )
        self.pairs.clear()
        return fired


def study_detector(arm: str, backend: Any) -> Any:
    """The detector of one arm. Arm F is the served class itself, unchanged."""
    from ayorai_attractor.verification.factcg_stance import FactCGStanceDetector

    if arm == "F":
        return FactCGStanceDetector(backend)
    return variant_detector(arm, backend, *ARM_FLAGS[arm])


def variant_detector(arm: str, backend: Any, rule_precedence: bool, number_guard: bool) -> Any:
    """``FactCGStanceDetector.detect`` with rule precedence and/or the number guard off.

    With both on it must equal the served detector edge for edge (tested), which is what
    makes A1/A2 differ from F by exactly one component.
    """
    from ayorai_attractor.verification.factcg_stance import (
        FACTCG_SUPPORT_THRESHOLD,
        FactCGStanceDetector,
        support_guards_pass,
    )
    from ayorai_attractor.verification.stance import (
        ComponentProvenance,
        DetectedStance,
        Stance,
        StanceDetectionResult,
        StanceEdge,
    )

    class StudyArmDetector(FactCGStanceDetector):
        """``FactCGStanceDetector.detect`` with one or more components switched off."""

        def __init__(self) -> None:
            super().__init__(backend)
            self.version = (
                f"{self.version};{STUDY_TAG};arm={arm}"
                f"(rule_precedence={str(rule_precedence).lower()};"
                f"number_guard={str(number_guard).lower()};instruction_guard=true)"
            )

        def detect(self, claims: Sequence[Any], evidence: Sequence[Any]) -> Any:
            import hashlib

            ruled = (
                {
                    (item.edge.claim_id, item.edge.evidence_id): item
                    for item in self.rules.detect(claims, evidence).edges
                }
                if rule_precedence
                else {}
            )
            output = []
            for claim_item in claims:
                claim_text = claim_item.claim.text
                for item in (x for x in evidence if x.claim_id == claim_item.claim.id):
                    rule_edge = ruled.get((claim_item.claim.id, item.id))
                    if rule_edge is not None and rule_edge.edge.stance is Stance.CONTRADICTS:
                        output.append(rule_edge)
                        continue
                    score = self.backend.support_score(claim_text, item.excerpt)
                    guards = (
                        support_guards_pass(claim_text, item.excerpt)
                        if number_guard
                        else not instruction_guard_fires(item.excerpt)
                    )
                    supported = score >= FACTCG_SUPPORT_THRESHOLD and guards
                    stance = Stance.SUPPORTS if supported else Stance.NEUTRAL
                    confidence = score if supported else 1.0 - score
                    digest_in = hashlib.sha256(
                        (claim_text + "\n" + item.excerpt).encode("utf-8")
                    ).hexdigest()
                    digest_out = hashlib.sha256(
                        f"{stance.value}|support_score={score:.12f}".encode()
                    ).hexdigest()
                    output.append(
                        DetectedStance(
                            StanceEdge(
                                id=f"ste_{claim_item.claim.id}_{item.id}",
                                claim_id=claim_item.claim.id,
                                evidence_id=item.id,
                                stance=stance,
                            ),
                            confidence,
                            ComponentProvenance(
                                self.component, self.model, self.version, digest_in, digest_out
                            ),
                        )
                    )
            return StanceDetectionResult(tuple(output))

    return StudyArmDetector()


def official_windows(doc: str) -> list[str]:
    """The official FactCG windows of one document, exactly as the C0 shard builds them."""
    from scripts.benchmarks.phase1b.protocols import chunk_factcg
    from scripts.benchmarks.phase1b.vendor_nltk import sent_tokenize, word_tokenize

    return chunk_factcg(
        doc,
        sent_tokenize=sent_tokenize,
        count_words=lambda sentence: len(word_tokenize(sentence)),
        max_chunk_size=FACTCG_CHUNK_WORDS,
    )


def windows_outcome(claim: str, doc: str, detector: Any) -> dict[str, Any]:
    """Arms A3/A4: every official window is evidence of document ``d``; served Judge.

    Mirrors ``check_documents`` after passage selection: same pipeline, same Judge, same
    verdict mapping (``unverified`` is an abstention). A window is not a contiguous
    substring of the document (sentences are re-joined with newlines), so excerpts are
    not revalidated against the source. Empty windows cannot be evidence; a document with
    no non-empty window is an abstention, counted apart.
    """
    from ayorai_attractor.verification.claim_pipeline import ClaimVerificationPipeline
    from ayorai_attractor.verification.extraction import RetrievedDocument
    from ayorai_attractor.verification.models import Verdict

    windows = [text for text in official_windows(doc) if text]
    if not windows:
        return {"verdict": None, "windows": 0}
    retrieved = [
        RetrievedDocument(
            id=f"d#w{index:05d}",
            content=text,
            source_id="d",
            source_location=f"d#window={index}",
            retrieved_at=WINDOW_TIME,
            start_offset=0,
            end_offset=len(text),
            origin_id="d",
            provenance_complete=False,
        )
        for index, text in enumerate(windows)
    ]
    outcome = ClaimVerificationPipeline(detector).verify([claim], retrieved, sources=None)
    verdict = outcome.verdict.value if isinstance(outcome.verdict, Verdict) else None
    if verdict == Verdict.UNVERIFIED.value:
        verdict = None
    return {"verdict": verdict, "windows": len(windows)}


def served_arm_outcome(arm: str, status: int, body: Mapping[str, Any]) -> dict[str, Any]:
    """Verdict of one served response, or the refusal status; fail on anything else."""
    if status in REFUSAL_STATUSES:
        return {"status_code": status, "verdict": None, "refused": True, "detector": None}
    if status != 200:
        raise TechnicalFailure(f"arm {arm}: HTTP {status}")
    results = body.get("results")
    engine = body.get("engine") or {}
    if not isinstance(results, list) or len(results) != 1:
        raise TechnicalFailure(f"arm {arm}: expected exactly one claim result")
    detector = str(engine.get("stance_detector", ""))
    if not detector.startswith("stance_detector.factcg/"):
        raise TechnicalFailure(f"arm {arm}: unexpected stance detector {detector[:40]!r}")
    if (arm == "F") == (STUDY_TAG in detector):
        raise TechnicalFailure(f"arm {arm}: the response came from the wrong detector")
    return {
        "status_code": 200,
        "verdict": results[0].get("verdict"),
        "refused": False,
        "detector": detector,
    }


def score_records(
    records: Sequence[tuple[str, Mapping[str, Any]]],
    post: Post,
    use_detector: Callable[[Any], None],
    backend: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    shared = SharedScores(backend)
    scorers = {arm: ArmScorer(shared) for arm in ARMS}
    detectors = {arm: study_detector(arm, scorers[arm]) for arm in ARMS}
    latencies: dict[str, list[float]] = {arm: [] for arm in ARMS}
    seen: dict[str, set[str]] = {arm: set() for arm in SERVED_ARMS}
    instruction = {arm: {"pairs": 0, "cases": 0} for arm in ARMS}
    empty_window_documents = 0
    out: list[dict[str, Any]] = []
    for rid, row in records:
        shared.reset()
        entry: dict[str, Any] = {"record_id": rid, "cohort": str(row["dataset"])}
        body = request_body(row)
        for arm in SERVED_ARMS:
            use_detector(detectors[arm])
            tick = time.perf_counter()
            status, payload = post("/v1/check", body)
            latencies[arm].append(time.perf_counter() - tick)
            outcome = served_arm_outcome(arm, status, payload)
            detector = outcome.pop("detector")
            if detector:
                seen[arm].add(detector)
            entry[arm] = outcome
        for arm in WINDOW_ARMS:
            tick = time.perf_counter()
            outcome = windows_outcome(str(row["claim"]), str(row["doc"]), detectors[arm])
            latencies[arm].append(time.perf_counter() - tick)
            if outcome.pop("windows") == 0 and arm == "A3":
                empty_window_documents += 1
            entry[arm] = outcome
        for arm in ARMS:
            fired = scorers[arm].take_instruction_actions()
            instruction[arm]["pairs"] += fired
            instruction[arm]["cases"] += int(fired > 0)
            # Private (encrypted) per-record flag: lets the evaluation say how much of an
            # A4/C0 disagreement comes from the instruction guard, which C0 does not have.
            entry[arm]["instruction_guard_fired"] = fired > 0
        out.append(entry)
    for arm, versions in seen.items():
        if len(versions) > 1:
            raise TechnicalFailure(f"arm {arm}: the stance detector changed during the shard")
    costs: dict[str, Any] = {
        arm: {
            "requests": len(latencies[arm]),
            "latency_seconds": _percentiles(latencies[arm]),
            "stance_detector": (
                next(iter(seen[arm]), None)
                if arm in seen
                else f"{detectors[arm].component}/{detectors[arm].version}"
            ),
            "instruction_guard": instruction[arm],
        }
        for arm in ARMS
    }
    costs["model_inferences"] = shared.inferences
    costs["empty_window_documents"] = empty_window_documents
    return out, costs


def _in_process_client() -> tuple[Post, Callable[[Any], None]]:
    """The real application in process; ``use_detector`` sets the served FactCG detector."""
    for key, value in APP_ENVIRONMENT.items():
        os.environ[key] = value
    os.environ["ATTRACTOR_STANCE_BACKEND"] = "factcg"
    if not os.environ.get("ATTRACTOR_FACTCG_MODEL_DIR"):
        raise SystemExit("ATTRACTOR_FACTCG_MODEL_DIR must point to the verified model files")
    from fastapi.testclient import TestClient

    from ayorai_attractor.api.app import app
    from ayorai_attractor.verification import stance_backend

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

    def use_detector(detector: Any) -> None:
        # The process-wide FactCG detector that ``configured_stance_detector`` returns.
        with stance_backend._lock:
            stance_backend._factcg_detector = detector

    return post, use_detector


def main() -> None:
    from ayorai_attractor.verification.factcg_stance import FactCGBackend
    from scripts.benchmarks.phase1b.common import load_records, sha256_file
    from scripts.benchmarks.phase1b.factcg_v2 import resident_memory_mb
    from scripts.benchmarks.phase1b.run_shard import (
        load_nltk_pin,
        prepare_nltk_runtime,
        select_shard,
    )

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
    # The pinned, hash-verified punkt_tab of the C0 shards (official windows of A3/A4).
    prepare_nltk_runtime(load_nltk_pin(), Path(os.environ["PHASE1B_NLTK_DATA"]))
    post, use_detector = _in_process_client()
    backend = FactCGBackend()
    started = time.perf_counter()
    backend._load()  # load and hash-verify the model once, before timing records
    load_seconds = time.perf_counter() - started
    started = time.perf_counter()
    scored, costs = score_records(kept, post, use_detector, backend)
    costs["model_load_seconds"] = load_seconds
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
                "status": "served_path_decomposition_shard_complete",
                "shard_id": args.shard_id,
                "dev_a_sent": len(kept),
                "dev_b_skipped_unsent": dev_b_skipped,
            }
        )
    )


if __name__ == "__main__":
    main()
