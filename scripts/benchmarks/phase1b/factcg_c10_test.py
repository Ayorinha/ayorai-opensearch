#!/usr/bin/env python3
"""FactCG C10 on the official LLM-AggreFact TEST split: one frozen evaluation.

Preregistration: docs/benchmarks/PREREG-FACTCG-C10-TEST.md (must be approved by the
maintainer before any step reads TEST). Frozen parameters:
configs/benchmarks/factcg-c10-test-frozen.json, copied from the H1 report (run
47255554852) and checked against it byte for byte before TEST is opened.

What is fixed before TEST is read:

* the model: the pinned FactCG-DeBERTa-v3-Large weights under the official input protocol
  (``factcg_v2.FactCGScorer``), FP32 on CPU;
* the two readings: C0 (official 550-word windows, max) and C10 (1,000-word windows,
  max), built by ``factcg_v2.window_document`` (overlap 0 reproduces the official
  chunker);
* the per-dataset thresholds of both, fitted on DEV-A only and validated once on DEV-B
  (H1, confirmed); a second, fixed condition uses 0.5 for every dataset;
* the metric (macro balanced accuracy over the 11 datasets, every TEST row counted as
  published) and the single paired comparison C10 - C0.

Nothing is fitted, selected or changed on TEST. Only aggregates leave the protected job.

Steps (each a sub-command, each run in the protected workflow):

``plan``      TEST rows -> manifest of unique inference inputs (doc, claim, dataset),
              inference file without labels, and a row-level label file encrypted with
              the gold-label key (every row keeps its own label, duplicates included).
``score``     one shard part: FactCG scores of every C0 and C10 window, plus cost.
``evaluate``  decrypt parts and labels, apply the frozen thresholds, write the report.
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
import secrets
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS  # noqa: E402
from scripts.benchmarks.phase1b.common import (  # noqa: E402
    MODELS,
    atomic_write_bytes,
    canonical_json,
    load_records,
    sha256_bytes,
    sha256_file,
    stable_record_id,
)

SCHEMA_VERSION = "phase1b-factcg-c10-test-v1"
MANIFEST_SCHEMA = "phase1b-test-manifest-v1"
PREREGISTRATION = Path("docs/benchmarks/PREREG-FACTCG-C10-TEST.md")
APPROVAL_LINE = "**Estado:** APROVADO pelo mantenedor"
FROZEN_CONFIG = Path("configs/benchmarks/factcg-c10-test-frozen.json")
TEST_PIN = Path("configs/benchmarks/llm-aggrefact-pin.json")
# Recorded in the H1 report of run 47255554852 (the source of the frozen thresholds).
H1_REPORT_SHA256 = "a3d4ebea7e6bb7830b952bc4fb67f2f84b2cd44e134d77eaf4f8c2ba33585834"
H1_FROZEN_SHA256 = "53009195d29dc36c456ece6dc397021b8596306d0f6a17c87c14a759b2388df6"
# Measured counts of the pinned TEST file (benchmark of 2026-11-06, run 42276765499).
EXPECTED_ROWS = 29320
EXPECTED_RAGTRUTH_ROWS = 16371
SHARD_SIZE = 1000
SHARD_PREFIX = "test-"
READINGS = {"C0": "w550-o0", "C10": "w1000-o0"}
WINDOWINGS = {"w550-o0": 550, "w1000-o0": 1000}
CONTROL, CANDIDATE = "C0", "C10"
FIXED_THRESHOLD = 0.5
REPLICATES = 10000
SEED = 20261205
ONE_SIDED_ALPHA = 0.05
MAX_COHORT_DROP = 0.03
MIN_CELL = 5
AAD_FIELDS = ("run_id", "split", "kind", "shard_id", "dataset_revision", "code_sha")


# --------------------------------------------------------------------------- gates


def require_approved_preregistration(root: Path = ROOT) -> None:
    from scripts.benchmarks.phase1b.factcg_r3_stats import preregistration_approved

    text = (root / PREREGISTRATION).read_text(encoding="utf-8")
    if not preregistration_approved(text, APPROVAL_LINE):
        raise SystemExit(f"{PREREGISTRATION} is not approved by the maintainer")


def load_frozen(root: Path = ROOT) -> dict[str, Any]:
    config = json.loads((root / FROZEN_CONFIG).read_text(encoding="utf-8"))
    source = config.get("source", {})
    if (
        source.get("report_sha256") != H1_REPORT_SHA256
        or source.get("frozen_parameters_sha256") != H1_FROZEN_SHA256
    ):
        raise SystemExit("frozen configuration does not name the H1 report")
    for name in (CONTROL, CANDIDATE):
        thresholds = config["candidates"][name]["thresholds"]
        if set(thresholds) != set(COHORTS):
            raise SystemExit(f"frozen thresholds of {name} must cover the 11 datasets")
    if config.get("fixed_threshold_condition") != FIXED_THRESHOLD:
        raise SystemExit("fixed-threshold condition differs from the preregistration")
    return config


def verify_against_h1_report(config: Mapping[str, Any], report: Mapping[str, Any]) -> None:
    """The committed thresholds are exactly those the H1 report froze on DEV-A."""
    body = {key: value for key, value in report.items() if key != "report_sha256"}
    if report.get("report_sha256") != sha256_bytes(canonical_json(body)):
        raise SystemExit("H1 report digest verification failed")
    if report["report_sha256"] != H1_REPORT_SHA256:
        raise SystemExit("H1 report is not the recorded one")
    frozen = report["frozen_parameters"]
    if sha256_bytes(canonical_json(frozen)) != H1_FROZEN_SHA256:
        raise SystemExit("H1 frozen parameters digest verification failed")
    if report.get("confirmed") is not True or report.get("candidate") != CANDIDATE:
        raise SystemExit("H1 did not confirm C10; the TEST evaluation is not authorized")
    for name in (CONTROL, CANDIDATE):
        if frozen[name]["thresholds"] != config["candidates"][name]["thresholds"]:
            raise SystemExit(f"committed thresholds of {name} differ from the H1 report")
        if frozen[name]["rule"] != config["candidates"][name]["rule"]:
            raise SystemExit(f"committed rule of {name} differs from the H1 report")


def verify_pin(dataset_path: Path, root: Path = ROOT) -> dict[str, Any]:
    pin = json.loads((root / TEST_PIN).read_text(encoding="utf-8"))
    if pin.get("file") != "data/test-00000-of-00001.parquet":
        raise SystemExit("TEST pin names an unexpected file")
    if (
        dataset_path.stat().st_size != pin["size_bytes"]
        or sha256_file(dataset_path) != pin["sha256"]
    ):
        raise SystemExit("TEST file does not match the maintainer pin")
    return pin


# ---------------------------------------------------------------------- encryption


def decode_key(variable: str) -> bytes:
    raw = os.environ.get(variable)
    if not raw:
        raise RuntimeError(f"{variable} is required")
    key = base64.b64decode(raw, validate=True)
    if len(key) != 32:
        raise ValueError(f"{variable} must decode to 32 bytes")
    return key


def _aad(metadata: Mapping[str, Any]) -> bytes:
    if any(not metadata.get(field) for field in AAD_FIELDS):
        raise ValueError("AAD metadata is incomplete")
    if metadata["split"] != "test":
        raise ValueError("this module encrypts TEST artifacts only")
    return canonical_json({field: metadata[field] for field in AAD_FIELDS})


def encrypt(plaintext: bytes, key: bytes, metadata: Mapping[str, Any]) -> dict[str, Any]:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, _aad(metadata))
    return {
        "schema_version": "phase1b-test-aes256gcm-v1",
        "metadata": {field: metadata[field] for field in AAD_FIELDS},
        "nonce_b64": base64.b64encode(nonce).decode("ascii"),
        "ciphertext_b64": base64.b64encode(ciphertext).decode("ascii"),
    }


def decrypt(envelope: Mapping[str, Any], key: bytes, expected: Mapping[str, Any]) -> bytes:
    """Decrypt only when the envelope's metadata is the expected one (bound by the AAD)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    metadata = envelope["metadata"]
    for field, value in expected.items():
        if metadata.get(field) != value:
            raise ValueError(f"encrypted artifact has unexpected {field}")
    nonce = base64.b64decode(envelope["nonce_b64"], validate=True)
    ciphertext = base64.b64decode(envelope["ciphertext_b64"], validate=True)
    return AESGCM(key).decrypt(nonce, ciphertext, _aad(metadata))


# ---------------------------------------------------------------------------- plan


def plan(
    rows: Sequence[Mapping[str, Any]],
    *,
    dataset_sha256: str,
    dataset_revision: str,
    code_sha: str,
    expected_rows: int = EXPECTED_ROWS,
    expected_ragtruth: int = EXPECTED_RAGTRUTH_ROWS,
    shard_size: int = SHARD_SIZE,
) -> tuple[dict[str, Any], list[dict[str, str]], list[dict[str, Any]]]:
    """Manifest, unique inference inputs and row-level labels of the TEST split.

    The model is deterministic, so rows with the same (doc, claim, dataset) are scored
    once; every row keeps its own label for the evaluation, as published. Copies whose
    labels disagree are counted (counts only) for the sensitivity analysis.
    """
    if len(rows) != expected_rows:
        raise SystemExit("TEST row count differs from the measured count")
    required = {"doc", "claim", "label", "dataset"}
    inputs: dict[str, dict[str, str]] = {}
    labels: list[dict[str, Any]] = []
    for row in rows:
        if not required.issubset(row):
            raise SystemExit("TEST rows do not match the LLM-AggreFact schema")
        if str(row["label"]) not in {"0", "1"}:
            raise SystemExit("TEST label is outside the frozen binary mapping")
        if str(row["dataset"]) not in COHORTS:
            raise SystemExit("TEST row has an unknown dataset")
        if not str(row["doc"]).strip() or not str(row["claim"]).strip():
            raise SystemExit("TEST row has an empty document or claim")
        record = {
            "doc": str(row["doc"]),
            "claim": str(row["claim"]),
            "dataset": str(row["dataset"]),
        }
        record_id = stable_record_id(record)
        inputs.setdefault(record_id, {"record_id": record_id, **record})
        labels.append(
            {"record_id": record_id, "cohort": record["dataset"], "label": int(row["label"])}
        )
    row_counts = Counter(row["cohort"] for row in labels)
    if row_counts["RAGTruth"] != expected_ragtruth:
        raise SystemExit("RAGTruth row count differs from the measured count")
    by_id: dict[str, set[int]] = {}
    copies: Counter[str] = Counter()
    for row in labels:
        by_id.setdefault(row["record_id"], set()).add(row["label"])
        copies[row["record_id"]] += 1
    ids = sorted(inputs)
    shards = []
    for offset in range(0, len(ids), shard_size):
        chunk = ids[offset : offset + shard_size]
        shards.append(
            {
                "shard_id": f"{SHARD_PREFIX}{offset // shard_size:04d}",
                "count": len(chunk),
                "record_ids": chunk,
                "record_ids_sha256": sha256_bytes(canonical_json(chunk)),
            }
        )
    inference = [inputs[i] for i in ids]
    manifest: dict[str, Any] = {
        "schema_version": MANIFEST_SCHEMA,
        "split": "test",
        "dataset": "lytang/LLM-AggreFact",
        "dataset_revision": dataset_revision,
        "dataset_sha256": dataset_sha256,
        "code_sha": code_sha,
        "row_count": len(labels),
        "row_counts_by_dataset": dict(sorted(row_counts.items())),
        "unique_inputs": len(ids),
        "identity_stats": {
            "repeated_identities": sum(1 for c in copies.values() if c > 1),
            "extra_rows": sum(c - 1 for c in copies.values()),
            "conflicting_identities": sum(1 for v in by_id.values() if len(v) > 1),
        },
        "inference_sha256": sha256_bytes(
            b"".join(canonical_json(row) + b"\n" for row in inference)
        ),
        "shards": shards,
    }
    manifest["manifest_sha256"] = sha256_bytes(canonical_json(manifest))
    return manifest, inference, labels


def verify_manifest(manifest: Mapping[str, Any]) -> None:
    body = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if manifest.get("manifest_sha256") != sha256_bytes(canonical_json(body)):
        raise SystemExit("TEST manifest digest verification failed")
    if manifest.get("schema_version") != MANIFEST_SCHEMA or manifest.get("split") != "test":
        raise SystemExit("not a TEST manifest of this study")


# --------------------------------------------------------------------------- score


def part_of(items: Sequence[Any], part: int, parts: int) -> list[Any]:
    if not 0 <= part < parts:
        raise ValueError("part must be in [0, parts)")
    return list(items[part::parts])


def score_records(
    selected: Sequence[Mapping[str, str]],
    scorer: Any,
    *,
    sent_tokenize: Callable[[str], list[str]],
    count_words: Callable[[str], int],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Scores of every C0 and C10 window of each record, and the cost of each reading."""
    from scripts.benchmarks.phase1b.factcg_v2 import summarize_costs, window_document

    pairs: list[tuple[str, str]] = []
    reading_of: list[str] = []
    slots = []
    for row in selected:
        spans = {}
        for name, max_words in WINDOWINGS.items():
            windows = window_document(
                row["doc"],
                sent_tokenize=sent_tokenize,
                count_words=count_words,
                max_words=max_words,
                overlap_sentences=0,
            ) or [""]
            spans[name] = (len(pairs), len(pairs) + len(windows))
            pairs.extend((window, row["claim"]) for window in windows)
            reading_of.extend([name] * len(windows))
        slots.append(spans)
    flat = scorer.score(pairs)
    costs = summarize_costs(reading_of, getattr(scorer, "last_trace", None))
    records = []
    for row, spans in zip(selected, slots, strict=True):
        record = {"record_id": row["record_id"], "cohort": row["dataset"]}
        for name, (start, end) in spans.items():
            record[name] = [float(v) for v in flat[start:end]]
        records.append(record)
    return records, costs


# ------------------------------------------------------------------------ evaluate


def _auroc(labels: Sequence[int], scores: Sequence[float]) -> float | None:
    from scripts.benchmarks.phase1b.factcg_v2_eval import _auroc as auroc

    return auroc(list(labels), list(scores))


def _condition(
    name: str,
    thresholds: Mapping[str, float],
    scores: Any,
    labels: Any,
    cohorts: Sequence[str],
    index: Mapping[str, Any],
) -> tuple[dict[str, Any], Any]:
    import numpy as np

    from scripts.benchmarks.phase1b.factcg_v2_eval import classification_metrics

    cutoffs = np.array([thresholds[c] for c in cohorts])
    predictions = (scores > cutoffs).astype(int)
    per_dataset = {}
    for cohort, idx in index.items():
        y, p = labels[idx], predictions[idx]
        row = classification_metrics(y, p)
        row["auroc"] = _auroc([int(v) for v in y], [float(v) for v in scores[idx]])
        fp = int(np.sum((y == 0) & (p == 1)))
        fn = int(np.sum((y == 1) & (p == 0)))
        row["false_positive"] = fp if fp >= MIN_CELL else f"<{MIN_CELL}"
        row["false_negative"] = fn if fn >= MIN_CELL else f"<{MIN_CELL}"
        per_dataset[cohort] = row
    ba = {c: per_dataset[c]["balanced_accuracy"] for c in COHORTS}
    result = {
        "candidate": name,
        "thresholds": dict(thresholds),
        "macro_ba": float(np.mean(list(ba.values()))),
        "ba_by_dataset": ba,
        "macro_accuracy": float(np.mean([per_dataset[c]["accuracy"] for c in COHORTS])),
        "macro_auroc": float(np.mean([per_dataset[c]["auroc"] for c in COHORTS])),
        "all_rows": classification_metrics(labels, predictions),
        "by_dataset": per_dataset,
    }
    return result, predictions


def _bootstrap(index: Mapping[str, Any], labels: Any, matrix: Any) -> Any:
    """Macro BA per replicate and candidate on paired, dataset-stratified resamples."""
    import numpy as np

    rng = np.random.default_rng(SEED)
    out = np.empty((REPLICATES, matrix.shape[0], len(index)))
    for r in range(REPLICATES):
        for c, idx in enumerate(index.values()):
            sample = idx[rng.integers(0, len(idx), len(idx))]
            y = labels[sample]
            p = matrix[:, sample]
            positive = y == 1
            tpr = p[:, positive].mean(axis=1) if positive.any() else np.nan
            tnr = 1 - p[:, ~positive].mean(axis=1) if (~positive).any() else np.nan
            out[r, :, c] = (tpr + tnr) / 2
    if not np.all(np.isfinite(out)):
        raise SystemExit("a bootstrap resample lost a class; the interval is not estimable")
    return out


def _interval(values: Any) -> list[float]:
    import numpy as np

    ordered = np.sort(np.asarray(values, dtype=float))
    n = len(ordered)
    return [float(ordered[int(0.025 * n)]), float(ordered[int(0.975 * n) - 1])]


def _analysis(
    rows: Sequence[Mapping[str, Any]],
    scores: Mapping[str, Mapping[str, float]],
    config: Mapping[str, Any],
    *,
    with_bootstrap: bool,
) -> dict[str, Any]:
    import numpy as np

    from scripts.benchmarks.phase1b.factcg_r3_stats import (
        bootstrap_p_one_sided,
        one_sided_lower_bound,
    )

    cohorts = [row["cohort"] for row in rows]
    labels = np.array([row["label"] for row in rows])
    index = {c: np.array([k for k, v in enumerate(cohorts) if v == c]) for c in COHORTS}
    if any(len(idx) == 0 for idx in index.values()):
        raise SystemExit("every one of the 11 datasets must be present")
    out: dict[str, Any] = {"rows": len(rows)}
    conditions = {
        "per_dataset_dev_a_thresholds": {
            n: config["candidates"][n]["thresholds"] for n in (CONTROL, CANDIDATE)
        },
        "fixed_threshold_0_5": {
            n: {c: FIXED_THRESHOLD for c in COHORTS} for n in (CONTROL, CANDIDATE)
        },
    }
    for condition, by_name in conditions.items():
        results, predictions = {}, {}
        for name in (CONTROL, CANDIDATE):
            values = np.array([scores[name][row["record_id"]] for row in rows])
            results[name], predictions[name] = _condition(
                name, by_name[name], values, labels, cohorts, index
            )
        changes = {
            c: results[CANDIDATE]["ba_by_dataset"][c] - results[CONTROL]["ba_by_dataset"][c]
            for c in COHORTS
        }
        entry: dict[str, Any] = {
            "results": results,
            "delta_macro_ba": results[CANDIDATE]["macro_ba"] - results[CONTROL]["macro_ba"],
            "dataset_changes": changes,
            "worst_dataset_change": min(changes.values()),
        }
        if with_bootstrap:
            macro = _bootstrap(
                index, labels, np.array([predictions[CONTROL], predictions[CANDIDATE]])
            ).mean(axis=2)
            deltas = macro[:, 1] - macro[:, 0]
            entry["macro_ba_ci95"] = {
                CONTROL: _interval(macro[:, 0]),
                CANDIDATE: _interval(macro[:, 1]),
            }
            entry["delta_ci95"] = _interval(deltas)
            entry["delta_one_sided_lower_95"] = one_sided_lower_bound(
                deltas.tolist(), ONE_SIDED_ALPHA
            )
            entry["delta_bootstrap_p_one_sided"] = bootstrap_p_one_sided(deltas.tolist())
        out[condition] = entry
    return out


def evaluate(
    records: Sequence[Mapping[str, Any]],
    label_rows: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    config: Mapping[str, Any],
    costs: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    verify_manifest(manifest)
    by_id = {record["record_id"]: record for record in records}
    if len(by_id) != len(records):
        raise SystemExit("a TEST input was scored more than once")
    expected = {rid for shard in manifest["shards"] for rid in shard["record_ids"]}
    if set(by_id) != expected:
        raise SystemExit("scored inputs do not cover the TEST manifest exactly")
    if len(label_rows) != manifest["row_count"] or {r["record_id"] for r in label_rows} != expected:
        raise SystemExit("labels do not cover the TEST rows of the manifest")
    scores: dict[str, dict[str, float]] = {}
    for name, reading in READINGS.items():
        scores[name] = {}
        for rid, record in by_id.items():
            values = record[reading]
            if not values or not all(math.isfinite(v) and 0 <= v <= 1 for v in values):
                raise SystemExit("a stored window score is not a probability")
            scores[name][rid] = max(values)
    rows = [
        {"record_id": r["record_id"], "cohort": r["cohort"], "label": int(r["label"])}
        for r in label_rows
    ]
    primary = _analysis(rows, scores, config, with_bootstrap=True)
    entry = primary["per_dataset_dev_a_thresholds"]
    confirmed = (
        entry["delta_one_sided_lower_95"] > 0 and entry["worst_dataset_change"] >= -MAX_COHORT_DROP
    )
    # Sensitivity: DEC-034 option A applied to TEST (one row per identity, label
    # conflicts excluded). Reported only; never used to decide.
    groups: dict[str, list[Mapping[str, Any]]] = {}
    for row in rows:
        groups.setdefault(row["record_id"], []).append(row)
    deduplicated = [
        copies[0] for copies in groups.values() if len({c["label"] for c in copies}) == 1
    ]
    deduplicated.sort(key=lambda r: r["record_id"])
    sensitivity = _analysis(deduplicated, scores, config, with_bootstrap=False)
    report = {
        "schema_version": SCHEMA_VERSION,
        "study": "FactCG C10 on the official LLM-AggreFact TEST",
        "split": "test",
        "nature": (
            "single preregistered evaluation on TEST; thresholds fitted on DEV-A only and "
            "frozen before TEST was read; nothing fitted or selected on TEST"
        ),
        "dataset": {
            "revision": manifest["dataset_revision"],
            "sha256": manifest["dataset_sha256"],
            "rows": manifest["row_count"],
            "unique_inputs": manifest["unique_inputs"],
            "identity_stats": manifest["identity_stats"],
        },
        "manifest_sha256": manifest["manifest_sha256"],
        "model": {"repo": MODELS["factcg"]["repo"], "revision": MODELS["factcg"]["revision"]},
        "frozen_configuration_sha256": sha256_bytes(canonical_json(config)),
        "frozen_source": config["source"],
        "readings": {"C0": "official 550-word windows, max", "C10": "1,000-word windows, max"},
        "primary": {
            "metric": "macro balanced accuracy over the 11 datasets, all TEST rows",
            "condition": "per_dataset_dev_a_thresholds",
            "candidate": CANDIDATE,
            "macro_ba": entry["results"][CANDIDATE]["macro_ba"],
            "macro_ba_ci95": entry["macro_ba_ci95"][CANDIDATE],
        },
        "decision_rule": {
            "comparison": "C10 - C0, macro BA, per-dataset DEV-A thresholds",
            "one_sided_lower_bound_above_zero": 1 - ONE_SIDED_ALPHA,
            "max_dataset_drop": MAX_COHORT_DROP,
            "comparisons": 1,
            "bootstrap": {"replicates": REPLICATES, "seed": SEED, "stratified_by": "dataset"},
        },
        "c10_better_than_c0_confirmed": confirmed,
        "all_rows": primary,
        "sensitivity_dec034_dedup": sensitivity,
        "cost": summarize_cost(costs),
        "instance_level_output_published": False,
    }
    report["report_sha256"] = sha256_bytes(canonical_json(report))
    return report


def summarize_cost(packages: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    """Model time, model passes and memory per case of each reading, over all parts."""
    if not packages:
        return None
    from scripts.benchmarks.phase1b.factcg_v2 import merge_costs

    total: dict[str, dict[str, Any]] = {}
    cases = 0
    for package in packages:
        merge_costs(total, package["reading_costs"])
        cases += int(package["case_count"])
    out = {"cases": cases, "hardware": "GitHub-hosted ubuntu-24.04 runner, CPU, FP32"}
    for name, reading in READINGS.items():
        row = total[reading]
        out[name] = {
            "model_seconds_per_case": row["model_seconds"] / cases,
            "pairs_per_case": row["pairs"] / cases,
            "input_tokens_per_case": row["input_tokens_total"] / cases,
            "input_tokens_max": row["input_tokens_max"],
            "peak_rss_mb": row["peak_rss_mb"],
        }
    control = out[CONTROL]["model_seconds_per_case"]
    out["c10_relative_model_time"] = (
        out[CANDIDATE]["model_seconds_per_case"] / control if control > 0 else None
    )
    peaks = [p.get("peak_rss_mb") for p in packages if p.get("peak_rss_mb") is not None]
    out["process_peak_rss_mb_max"] = max(peaks) if peaks else None
    return out


# ---------------------------------------------------------------------------- CLI


def _metadata(run_id: str, kind: str, shard_id: str, manifest: Mapping[str, Any]) -> dict[str, str]:
    return {
        "run_id": run_id,
        "split": "test",
        "kind": kind,
        "shard_id": shard_id,
        "dataset_revision": str(manifest["dataset_revision"]),
        "code_sha": str(manifest["code_sha"]),
    }


def _write_envelope(path: Path, payload: bytes, key: bytes, metadata: Mapping[str, Any]) -> None:
    atomic_write_bytes(path, canonical_json(encrypt(payload, key, metadata)))


def _read_envelope(path: Path, key: bytes, expected: Mapping[str, Any]) -> bytes:
    return decrypt(json.loads(path.read_text(encoding="utf-8")), key, expected)


def _nltk() -> tuple[Callable[[str], list[str]], Callable[[str], int]]:
    from scripts.benchmarks.phase1b.factcg_v2 import _nltk as load

    return load()


def cmd_plan(args: argparse.Namespace) -> None:
    require_approved_preregistration()
    config = load_frozen()
    verify_against_h1_report(config, json.loads(args.h1_report.read_text(encoding="utf-8")))
    pin = verify_pin(args.dataset_path)
    score_key = decode_key("PHASE1B_ARTIFACT_ENCRYPTION_KEY")
    gold_key = decode_key("PHASE1B_GOLD_LABEL_ENCRYPTION_KEY")
    if score_key == gold_key:
        raise SystemExit("score and gold-label keys must be distinct")
    manifest, inference, labels = plan(
        load_records(args.dataset_path),
        dataset_sha256=pin["sha256"],
        dataset_revision=pin["revision"],
        code_sha=args.code_sha,
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    meta = lambda kind: _metadata(args.run_id, kind, "all", manifest)  # noqa: E731
    _write_envelope(
        args.out_dir / "manifest.json.aesgcm", canonical_json(manifest), score_key, meta("manifest")
    )
    payload = b"".join(canonical_json(row) + b"\n" for row in inference)
    _write_envelope(args.out_dir / "inference.jsonl.aesgcm", payload, score_key, meta("inference"))
    gold_dir = args.gold_dir
    gold_dir.mkdir(parents=True, exist_ok=True)
    _write_envelope(
        gold_dir / "labels.json.aesgcm", canonical_json(labels), gold_key, meta("labels")
    )
    shard_ids = [shard["shard_id"] for shard in manifest["shards"]]
    atomic_write_bytes(args.out_dir / "shard_ids.json", json.dumps(shard_ids).encode())
    print(
        json.dumps(
            {
                "status": "test_plan_ready",
                "rows": manifest["row_count"],
                "unique_inputs": manifest["unique_inputs"],
                "shards": len(shard_ids),
                "identity_stats": manifest["identity_stats"],
            },
            sort_keys=True,
        )
    )


def cmd_score(args: argparse.Namespace) -> None:
    require_approved_preregistration()
    key = decode_key("PHASE1B_ARTIFACT_ENCRYPTION_KEY")
    expected = {"run_id": args.run_id, "split": "test", "shard_id": "all"}
    manifest = json.loads(
        _read_envelope(args.plan_dir / "manifest.json.aesgcm", key, expected | {"kind": "manifest"})
    )
    verify_manifest(manifest)
    if manifest["code_sha"] != args.code_sha:
        raise SystemExit("manifest was built by different code")
    raw = _read_envelope(
        args.plan_dir / "inference.jsonl.aesgcm", key, expected | {"kind": "inference"}
    )
    if sha256_bytes(raw) != manifest["inference_sha256"]:
        raise SystemExit("inference input does not match the manifest")
    rows = {row["record_id"]: row for row in map(json.loads, raw.decode("utf-8").splitlines())}
    shard = next((s for s in manifest["shards"] if s["shard_id"] == args.shard_id), None)
    if shard is None:
        raise SystemExit("shard is absent from the manifest")
    selected = []
    for rid in part_of(shard["record_ids"], args.part, args.parts):
        row = rows[rid]
        if stable_record_id(row) != rid:
            raise SystemExit("inference input does not match its record ID")
        selected.append(row)
    from scripts.benchmarks.phase1b.factcg_v2 import FactCGScorer, resident_memory_mb

    sent_tokenize, count_words = _nltk()
    scorer = FactCGScorer()
    started = time.perf_counter()
    records, costs = score_records(
        selected, scorer, sent_tokenize=sent_tokenize, count_words=count_words
    )
    package = {
        "schema_version": SCHEMA_VERSION + "-part",
        "shard_id": args.shard_id,
        "part": args.part,
        "parts": args.parts,
        "model_revision": MODELS["factcg"]["revision"],
        "case_count": len(records),
        "total_seconds": time.perf_counter() - started,
        "reading_costs": costs,
        "peak_rss_mb": resident_memory_mb("VmHWM"),
        "records": records,
    }
    _write_envelope(
        args.output,
        canonical_json(package),
        key,
        _metadata(args.run_id, f"scores-p{args.part}", args.shard_id, manifest),
    )
    print(
        json.dumps(
            {
                "status": "test_part_scored",
                "shard_id": args.shard_id,
                "part": args.part,
                "cases": len(records),
            }
        )
    )


def cmd_evaluate(args: argparse.Namespace) -> None:
    require_approved_preregistration()
    config = load_frozen()
    verify_against_h1_report(config, json.loads(args.h1_report.read_text(encoding="utf-8")))
    key = decode_key("PHASE1B_ARTIFACT_ENCRYPTION_KEY")
    gold_key = decode_key("PHASE1B_GOLD_LABEL_ENCRYPTION_KEY")
    expected = {"run_id": args.run_id, "split": "test", "shard_id": "all"}
    manifest = json.loads(
        _read_envelope(args.plan_dir / "manifest.json.aesgcm", key, expected | {"kind": "manifest"})
    )
    verify_manifest(manifest)
    if manifest["code_sha"] != args.code_sha:
        raise SystemExit("manifest was built by different code")
    labels = json.loads(
        _read_envelope(
            args.gold_dir / "labels.json.aesgcm", gold_key, expected | {"kind": "labels"}
        )
    )
    records: list[dict[str, Any]] = []
    costs: list[dict[str, Any]] = []
    seen = set()
    for shard in manifest["shards"]:
        for part in range(args.parts):
            path = args.parts_dir / f"{shard['shard_id']}-p{part}.json.aesgcm"
            package = json.loads(
                _read_envelope(
                    path,
                    key,
                    {
                        "run_id": args.run_id,
                        "split": "test",
                        "shard_id": shard["shard_id"],
                        "kind": f"scores-p{part}",
                    },
                )
            )
            if (package["shard_id"], package["part"], package["parts"]) != (
                shard["shard_id"],
                part,
                args.parts,
            ):
                raise SystemExit("a score part does not match its file name")
            if package["model_revision"] != MODELS["factcg"]["revision"]:
                raise SystemExit("a score part used other weights")
            expected_ids = part_of(shard["record_ids"], part, args.parts)
            if [r["record_id"] for r in package["records"]] != expected_ids:
                raise SystemExit("a score part does not hold its manifest cases")
            seen.add((shard["shard_id"], part))
            records.extend(package["records"])
            costs.append(package)
    if len(seen) != len(manifest["shards"]) * args.parts:
        raise SystemExit("score parts are missing")
    report = evaluate(records, labels, manifest, config, costs)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(args.output, canonical_json(report) + b"\n")
    print(
        json.dumps(
            {
                "status": "test_evaluated",
                "rows": report["dataset"]["rows"],
                "instance_level_output_published": False,
            }
        )
    )


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--dataset-path", required=True, type=Path)
    p.add_argument("--h1-report", required=True, type=Path)
    p.add_argument("--out-dir", required=True, type=Path)
    p.add_argument("--gold-dir", required=True, type=Path)
    p.add_argument("--run-id", required=True)
    p.add_argument("--code-sha", required=True)
    p.set_defaults(func=cmd_plan)
    s = sub.add_parser("score")
    s.add_argument("--plan-dir", required=True, type=Path)
    s.add_argument("--shard-id", required=True)
    s.add_argument("--part", required=True, type=int)
    s.add_argument("--parts", required=True, type=int)
    s.add_argument("--output", required=True, type=Path)
    s.add_argument("--run-id", required=True)
    s.add_argument("--code-sha", required=True)
    s.set_defaults(func=cmd_score)
    e = sub.add_parser("evaluate")
    e.add_argument("--plan-dir", required=True, type=Path)
    e.add_argument("--gold-dir", required=True, type=Path)
    e.add_argument("--parts-dir", required=True, type=Path)
    e.add_argument("--parts", required=True, type=int)
    e.add_argument("--h1-report", required=True, type=Path)
    e.add_argument("--output", required=True, type=Path)
    e.add_argument("--run-id", required=True)
    e.add_argument("--code-sha", required=True)
    e.set_defaults(func=cmd_evaluate)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
