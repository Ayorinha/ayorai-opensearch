"""FactCG v2 (inference only): windowing, candidates, evaluation and workflow contract."""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

import pytest
import yaml

from scripts.benchmarks.phase1b import factcg_v2, factcg_v2_eval
from scripts.benchmarks.phase1b.calibration_v2 import split_dev_a_b
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS
from scripts.benchmarks.phase1b.protocols import chunk_factcg

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/phase1b-dev-factcg-v2.yml"


def _sents(text: str) -> list[str]:
    return [part for part in re.split(r"(?<=[.!?])\s+", text) if part]


def _words(sentence: str) -> int:
    return len(sentence.split())


def _doc(rng: random.Random, sentences: int) -> str:
    vocabulary = "alpha beta gamma delta epsilon zeta eta theta iota kappa".split()
    out = []
    for _ in range(sentences):
        length = rng.choice([3, 8, 20, 60, 160, 700])
        out.append(" ".join(rng.choice(vocabulary) for _ in range(length)) + ".")
    return " ".join(out)


@pytest.mark.parametrize("seed", range(40))
def test_overlap_zero_is_the_official_chunker(seed: int) -> None:
    rng = random.Random(seed)
    doc = _doc(rng, rng.randint(0, 30))
    for limit in (150, 300, 550):
        expected = chunk_factcg(doc, sent_tokenize=_sents, count_words=_words, max_chunk_size=limit)
        got = factcg_v2.window_document(
            doc, sent_tokenize=_sents, count_words=_words, max_words=limit, overlap_sentences=0
        )
        assert got == expected


@pytest.mark.parametrize("seed", range(20))
def test_overlapping_windows_respect_the_limit_and_share_a_sentence(seed: int) -> None:
    rng = random.Random(seed)
    doc = _doc(rng, 25)
    windows = factcg_v2.window_document(
        doc, sent_tokenize=_sents, count_words=_words, max_words=150, overlap_sentences=1
    )
    for window in windows:
        sentences = _sents(window.replace("\n", " "))
        assert _words(window.replace("\n", " ")) <= 150 or len(sentences) == 1
    covered = " ".join(w.replace("\n", " ") for w in windows)
    for sentence in _sents(doc):
        assert sentence in covered


def test_claim_splitting_only_for_real_multi_sentence_claims() -> None:
    assert factcg_v2.split_claim("One claim here.", sent_tokenize=_sents) == ["One claim here."]
    assert factcg_v2.split_claim("A b c d. E f g h.", sent_tokenize=_sents) == [
        "A b c d.",
        "E f g h.",
    ]
    assert factcg_v2.split_claim("A b c d. Yes.", sent_tokenize=_sents) == ["A b c d. Yes."]


class _FakeScorer:
    def score(self, pairs):
        return [((len(window) * 7 + len(claim) * 3) % 97) / 100 for window, claim in pairs]


def test_run_records_stores_every_reading_and_candidates_are_probabilities() -> None:
    rng = random.Random(3)
    selected = [
        (
            f"r{i}",
            {
                "doc": _doc(rng, 12),
                "claim": "A b c d [1]. E f g h." if i % 2 else "One claim.",
                "dataset": "RAGTruth",
            },
        )
        for i in range(6)
    ]
    out = factcg_v2.run_records(selected, _FakeScorer(), sent_tokenize=_sents, count_words=_words)
    assert [r["record_id"] for r in out] == [s[0] for s in selected]
    for i, record in enumerate(out):
        assert set(record["variants"]) == set(factcg_v2.WINDOWINGS)
        assert bool(record["variants"]["w550-o0"]["subclaims"]) == bool(i % 2)
        assert 0 <= record["top2_w150"] <= 1
        assert 0 <= record["retrieval"] <= 1
        # The citation marker is removed only where present.
        assert (record["normalized_w550"] is not None) == bool(i % 2)
        for spec in factcg_v2_eval.CANDIDATES.values():
            if spec["fn"] is not None:
                assert 0 <= spec["fn"](record) <= 1
    assert set(factcg_v2_eval.CANDIDATES) == {f"C{i}" for i in range(16)}


def test_claim_normalization_and_lexical_retrieval() -> None:
    assert factcg_v2.normalize_claim("Works [1]. Safe [2, 3] [4-6].") == "Works. Safe."
    assert factcg_v2.normalize_claim("No marker here.") == "No marker here."
    doc = " ".join(
        f"Sentence {i} about dogs and parks." if i % 5 == 0 else f"Sentence {i} about cats."
        for i in range(30)
    )
    evidence = factcg_v2.retrieve_evidence(doc, "dogs parks", sent_tokenize=_sents)
    lines = evidence.split("\n")
    assert len(lines) == factcg_v2.RETRIEVAL_SENTENCES
    assert all("dogs" in line for line in lines if "about dogs" in line)
    assert sum("dogs" in line for line in lines) == 6
    assert lines == sorted(lines, key=lambda line: int(line.split()[1]))  # document order
    short = "One. Two."
    assert factcg_v2.retrieve_evidence(short, "x", sent_tokenize=_sents) == "One.\nTwo."


def test_stacking_is_nested_and_learns_a_combination() -> None:
    import numpy as np

    rng = random.Random(5)
    ids, cohorts, labels, rows = [], [], [], []
    for cohort in COHORTS:
        for k in range(150):
            label = int(k % 3 != 0)
            a = 0.6 * label + rng.gauss(0, 0.5)
            b = 0.6 * label + rng.gauss(0, 0.5)
            ids.append(f"{cohort}-{k}")
            cohorts.append(cohort)
            labels.append(label)
            rows.append([a, b])
    features = np.array(rows)
    scores, predictions = factcg_v2_eval.stacked_crossfit(ids, cohorts, labels, features)
    single, _ = factcg_v2_eval.stacked_crossfit(ids, cohorts, labels, features[:, :1])
    assert factcg_v2_eval._auroc(labels, scores) > factcg_v2_eval._auroc(labels, single)
    assert set(predictions) <= {0, 1}


def test_top2_text_keeps_document_order() -> None:
    assert factcg_v2.top2_text(["a", "b", "c"], [0.1, 0.9, 0.5]) == "b\nc"
    assert factcg_v2.top2_text(["only"], [0.3]) == "only"


def _synthetic(per_cohort: int = 120, seed: int = 11):
    rng = random.Random(seed)
    records, gold, official = [], {}, {}
    for cohort in COHORTS:
        for k in range(per_cohort):
            rid = f"{cohort}-{k:04d}"
            label = int(k % 3 != 0)
            base = min(max(0.25 * label + 0.75 * rng.random(), 0.0), 1.0)
            good = min(max(0.45 * label + 0.55 * rng.random(), 0.0), 1.0)
            variants = {
                "w550-o0": {"claim": [base, base * 0.5], "subclaims": []},
                "w300-o1": {"claim": [good], "subclaims": []},
                "w150-o1": {"claim": [good, good * 0.9], "subclaims": []},
                "w1000-o0": {"claim": [base], "subclaims": []},
            }
            records.append(
                {
                    "record_id": rid,
                    "cohort": cohort,
                    "variants": variants,
                    "top2_w150": good,
                    "retrieval": good,
                    "normalized_w550": None,
                }
            )
            gold[rid] = label
            official[rid] = base
    return records, gold, official


def test_evaluate_reproduces_the_control_and_finds_a_real_gain() -> None:
    records, gold, official = _synthetic()
    report = factcg_v2_eval.evaluate(records, gold, official)
    assert report["control_check"]["matches_official"] is True
    assert report["nominated_for_dev_b"] in report["qualifying"]
    assert report["candidates"]["C3"]["macro_ba"] <= 1.0
    assert "C14" in report["candidates"] and "C15" in report["candidates"]
    rule = report["decision_rule"]
    assert rule["comparisons"] == 15 and rule["family_alpha"] == 0.05
    assert rule["adjusted_interval_level"] == pytest.approx(1 - 0.05 / 15)
    for name, result in report["candidates"].items():
        if name == "C0":
            continue
        pair = result["paired_vs_control"]
        # The Bonferroni interval contains the unadjusted 95% one and decides qualification.
        assert pair["ci_bonferroni"][0] <= pair["ci95"][0] <= pair["ci95"][1]
        assert pair["ci95"][1] <= pair["ci_bonferroni"][1]
        if result["qualifies"]:
            assert pair["ci_bonferroni"][0] > 0
    for result in report["candidates"].values():
        errors = result["errors_by_cohort"]
        assert set(errors) == set(COHORTS)
        for row in errors.values():
            for field in ("false_positive", "false_negative"):
                assert isinstance(row[field], str) or row[field] >= 5
    analysis = report["threshold_policy_analysis"]
    assert "C0" in analysis["results"] and analysis["nature"].startswith("analysis T")
    serialized = json.dumps(report)
    assert "record_id" not in serialized and "records" not in serialized
    assert "-0001" not in serialized


def test_evaluate_stops_when_the_control_does_not_match_the_official_scores() -> None:
    records, gold, official = _synthetic()
    official[next(iter(official))] += 0.01
    with pytest.raises(SystemExit):
        factcg_v2_eval.evaluate(records, gold, official)


def test_evaluate_never_reads_dev_b() -> None:
    records, gold, official = _synthetic()
    first = factcg_v2_eval.evaluate(records, gold, None)
    ids = sorted(r["record_id"] for r in records)
    split, _ = split_dev_a_b(
        ids, [r["cohort"] for r in sorted(records, key=lambda r: r["record_id"])]
    )
    for record in records:
        if split[record["record_id"]] == "DEV-B":
            record["top2_w150"] = 1 - record["top2_w150"]
    assert factcg_v2_eval.evaluate(records, gold, None)["report_sha256"] == first["report_sha256"]


def test_evaluation_refuses_without_maintainer_approval() -> None:
    text = (ROOT / factcg_v2_eval.PREREGISTRATION).read_text(encoding="utf-8")
    if factcg_v2_eval.APPROVAL_LINE not in text:
        with pytest.raises(SystemExit):
            factcg_v2_eval._require_approved_preregistration()


def test_workflow_contract() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    workflow = yaml.load(text, Loader=yaml.BaseLoader)
    jobs = workflow["jobs"]
    assert set(jobs) == {"plan", "shard", "evaluate"}
    for job in jobs.values():
        assert job["environment"] == "international-benchmark-maintainer-approval"
        assert "refs/heads/main" in job["if"]
    shard = json.dumps(jobs["shard"])
    assert "PHASE1B_GOLD_LABEL_ENCRYPTION_KEY" not in shard  # shards never see gold
    assert "--require-hashes" in shard
    assert jobs["shard"]["strategy"]["matrix"]["part"] == ["0", "1", "2", "3"]
    assert workflow["env"]["PARTS"] == "4"
    assert "--expected-parts 124" in text  # 31 shards x 4 parts
    assert 'report["control_check"]["matches_official"] is True' in text
    assert "split: test" not in text.lower() and "--split test" not in text.lower()
    assert workflow["on"]["workflow_dispatch"]["inputs"]["confirmation"]["options"] == [
        "factcg-v2-dev-a"
    ]


def test_consensus_candidate_is_the_minimum_of_the_550_and_1000_word_readings() -> None:
    rule = factcg_v2_eval.CANDIDATES["C15"]
    record = {
        "variants": {
            "w550-o0": {"claim": [0.2, 0.9], "subclaims": []},
            "w300-o1": {"claim": [0.5], "subclaims": []},
            "w150-o1": {"claim": [0.5], "subclaims": []},
            "w1000-o0": {"claim": [0.6], "subclaims": []},
        }
    }
    assert rule["fn"](record) == 0.6  # min(max 550 = 0.9, max 1000 = 0.6)
    record["variants"]["w1000-o0"]["claim"] = [0.95]
    assert rule["fn"](record) == 0.9
    assert "consensus" in rule["rule"] and rule.get("stacked") is None
    # C15 is not a feature of the stacked candidate (fixed before results).
    assert "C15" not in factcg_v2_eval.STACK_FEATURES


def test_a_gain_significant_only_without_correction_does_not_qualify() -> None:
    import numpy as np

    records, gold, official = _synthetic()
    report = factcg_v2_eval.evaluate(records, gold, None)
    for name, result in report["candidates"].items():
        if name == "C0":
            continue
        pair = result["paired_vs_control"]
        if pair["ci95"][0] > 0 >= pair["ci_bonferroni"][0]:
            assert result["qualifies"] is False
    assert np.isfinite(report["candidates"]["C1"]["paired_vs_control"]["ci_bonferroni"][0])
