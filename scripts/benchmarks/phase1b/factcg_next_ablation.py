#!/usr/bin/env python3
"""FactCG Next ablation on the external pilot sample (DocNLI; not LLM-AggreFact).

Same pinned sample as ``factcg_next_pilot`` (same data hash, seed and size). One verifier
(DeBERTa-v3 NLI, three classes) is held fixed and pipeline components are switched on
one at a time, so each row isolates one contribution:

* A0 whole document in token windows (the pilot's ``deberta-nli`` reading);
* A1 lexical retrieval (top-4 sentences, 1 neighbor), claim verified whole;
* A2 A1 + claim decomposition (minimum over claim sentences);
* A3 cross-encoder reranker instead of lexical retrieval, claim whole;
* A4 A3 + claim decomposition.

Reported per variant: AUROC with the paired bootstrap interval of the difference to A0,
cross-fitted balanced accuracy, seconds per pair, and the three-way decision mix at the
fixed thresholds 0.5/0.5 (a description, not a tuned operating point).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmarks.phase1b import factcg_next_pilot as pilot  # noqa: E402
from scripts.benchmarks.phase1b.factcg_v2_eval import _auroc  # noqa: E402

VARIANTS = {
    "A1-lexical": {"retrieval": "lexical", "decompose": False},
    "A2-lexical-decomposed": {"retrieval": "lexical", "decompose": True},
    "A3-reranker": {"retrieval": "reranker", "decompose": False},
    "A4-reranker-decomposed": {"retrieval": "reranker", "decompose": True},
}


def main() -> None:
    import os

    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--per-class", type=int, default=200)
    parser.add_argument("--workdir", required=True, type=Path)
    args = parser.parse_args()
    from scripts.benchmarks.phase1b import factcg_next_pipeline as pipe
    from scripts.benchmarks.phase1b.factcg_next_scorers import NliVerifier
    from scripts.benchmarks.phase1b.run_shard import load_nltk_pin, prepare_nltk_runtime
    from scripts.benchmarks.phase1b.vendor_nltk import sent_tokenize

    prepare_nltk_runtime(load_nltk_pin(), Path(os.environ["PHASE1B_NLTK_DATA"]))
    rows = pilot._load_rows(args.data, args.sha256, args.per_class)
    labels = [r["label"] for r in rows]
    base = json.loads((args.workdir / "scores-deberta-nli.json").read_text())
    reference = [base["support"][r["id"]] for r in rows]
    verify = pipe.nli_verify(NliVerifier("deberta-nli"), sent_tokenize)
    reranker = pipe.CrossEncoderReranker()
    results = {
        "A0-whole-document": {
            "auroc": _auroc(labels, reference),
            "balanced_accuracy_crossfit": pilot.crossfit_balanced_accuracy(reference, labels),
            "seconds_per_pair": base["seconds"] / len(rows),
        }
    }
    for name, spec in VARIANTS.items():
        relevance = pipe.lexical_relevance if spec["retrieval"] == "lexical" else reranker
        started = time.perf_counter()
        verdicts = [
            pipe.verify_claim(
                r["doc"],
                r["claim"],
                sent_tokenize=sent_tokenize,
                verify=verify,
                relevance=relevance,
                decompose=spec["decompose"],
            )
            for r in rows
        ]
        seconds = time.perf_counter() - started
        support = [v.support for v in verdicts]
        decisions = [v.decision for v in verdicts]
        results[name] = {
            "auroc": _auroc(labels, support),
            "auroc_minus_a0_ci95": pilot.paired_auroc_interval(
                support, reference, labels, pilot.REPLICATES, pilot.SEED
            ),
            "balanced_accuracy_crossfit": pilot.crossfit_balanced_accuracy(support, labels),
            "seconds_per_pair": seconds / len(rows),
            "decisions_at_0_5": {
                label: {
                    d: sum(
                        1 for x, y in zip(decisions, labels, strict=True) if x == d and y == label
                    )
                    for d in sorted(set(decisions))
                }
                for label in (0, 1)
            },
            "mean_claim_sentences": sum(v.claim_sentences for v in verdicts) / len(rows),
            "mean_evidence_sentences": sum(v.evidence_sentences for v in verdicts) / len(rows),
        }
        print(json.dumps({name: results[name]["auroc"]}))
    report = {
        "schema_version": "factcg-next-ablation-v1",
        "nature": "external proxy on DocNLI; one verifier held fixed; selects nothing",
        "verifier": "deberta-nli",
        "reranker": pipe.RERANKER,
        "data_sha256": args.sha256,
        "sample": {"per_class": args.per_class, "seed": pilot.SEED, "n": len(rows)},
        "results": results,
    }
    (args.workdir / "ablation-report.json").write_text(json.dumps(report, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
