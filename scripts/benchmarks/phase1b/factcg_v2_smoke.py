#!/usr/bin/env python3
"""CI check for FactCG v2 on synthetic text (no DEV data, no secrets).

The control windowing of ``factcg_v2`` must reproduce the official shard scores
(``run_shard.run_inference``), every candidate rule must evaluate to a probability and
every reading must have a measured cost.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b import factcg_v2, factcg_v2_eval  # noqa: E402
from scripts.benchmarks.phase1b.inference_equivalence import records  # noqa: E402
from scripts.benchmarks.phase1b.run_shard import run_inference  # noqa: E402

TOLERANCE = 1e-5


def main() -> None:
    selected = records()
    official, _ = run_inference(selected, model_id="factcg")
    official_scores = {row["record_id"]: row["score"] for row in official}
    sent_tokenize, count_words = factcg_v2._nltk()
    costs: dict = {}
    v2 = factcg_v2.run_records(
        selected,
        factcg_v2.FactCGScorer(),
        sent_tokenize=sent_tokenize,
        count_words=count_words,
        costs=costs,
    )
    for reading, row in costs.items():
        if row["pairs"] < 1 or row["model_seconds"] <= 0 or row["input_tokens_max"] < 1:
            raise SystemExit(f"reading {reading} has no measured cost")
    for reading in (*factcg_v2.WINDOWINGS, "retrieval", "top2_w150"):
        if reading not in costs:
            raise SystemExit(f"reading {reading} was not measured")
    control = factcg_v2_eval.CANDIDATES[factcg_v2_eval.CONTROL]["fn"]
    diff = max(abs(control(r) - official_scores[r["record_id"]]) for r in v2)
    for record in v2:
        for name, spec in factcg_v2_eval.CANDIDATES.items():
            if spec["fn"] is None:
                continue
            value = spec["fn"](record)
            if not 0.0 <= value <= 1.0:
                raise SystemExit(f"candidate {name} is not a probability")
    split = sum(bool(r["variants"]["w550-o0"]["subclaims"]) for r in v2)
    summary = {
        "records": len(v2),
        "control_max_abs_diff": diff,
        "split_claims": split,
        "model_ms_per_pair": {
            reading: round(1000 * row["model_seconds"] / row["pairs"], 1)
            for reading, row in sorted(costs.items())
        },
    }
    print(json.dumps(summary))
    if diff > TOLERANCE:
        raise SystemExit("FactCG v2 control does not reproduce the official scores")


if __name__ == "__main__":
    main()
