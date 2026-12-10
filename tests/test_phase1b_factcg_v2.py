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
    scores, predictions, calibrated = factcg_v2_eval.stacked_crossfit(
        ids, cohorts, labels, features
    )
    single, _, _ = factcg_v2_eval.stacked_crossfit(ids, cohorts, labels, features[:, :1])
    assert factcg_v2_eval._auroc(labels, scores) > factcg_v2_eval._auroc(labels, single)
    assert set(predictions) <= {0, 1}
    assert all(0 <= value <= 1 for value in calibrated)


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


@pytest.mark.parametrize(
    "document",
    [
        "<!--\n**Estado:** APROVADO pelo mantenedor em 2026-11-29.\n-->\n",
        "```text\n~~~\n**Estado:** APROVADO pelo mantenedor em 2026-11-29.\n```\n",
        "    **Estado:** APROVADO pelo mantenedor em 2026-11-29.\n",
        "\t**Estado:** APROVADO pelo mantenedor em 2026-11-29.\n",
        " \t**Estado:** APROVADO pelo mantenedor em 2026-11-29.\n",
        "> **Estado:** APROVADO pelo mantenedor em 2026-11-29.\n",
        "<div>\\n**Estado:** APROVADO pelo mantenedor em 2026-11-29.\\n</div>\\n",
        "```text\n**Estado:** APROVADO pelo mantenedor em 2026-11-29.\n",
        "<!-- comentário não fechado\n**Estado:** APROVADO pelo mantenedor em 2026-11-29.\n",
    ],
)
def test_preregistration_gate_rejects_non_visible_or_ambiguous_approval(document: str) -> None:
    assert factcg_v2_eval.preregistration_approved(document) is False


def test_evaluation_refuses_without_maintainer_approval(tmp_path: Path, monkeypatch) -> None:
    preregistration = tmp_path / factcg_v2_eval.PREREGISTRATION
    preregistration.parent.mkdir(parents=True, exist_ok=True)
    preregistration.write_text("**Estado:** PROPOSTA.\n", encoding="utf-8")
    monkeypatch.setattr(factcg_v2_eval, "ROOT", tmp_path)
    with pytest.raises(SystemExit, match="refusing to run"):
        factcg_v2_eval._require_approved_preregistration()


def test_evaluation_accepts_approved_preregistration_from_configured_root(
    tmp_path: Path, monkeypatch
) -> None:
    preregistration = tmp_path / factcg_v2_eval.PREREGISTRATION
    preregistration.parent.mkdir(parents=True, exist_ok=True)
    preregistration.write_text(
        "**Estado:** APROVADO pelo mantenedor em 2026-11-29.\n", encoding="utf-8"
    )
    monkeypatch.setattr(factcg_v2_eval, "ROOT", tmp_path)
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
    assert jobs["shard"]["strategy"]["matrix"]["part"] == [str(k) for k in range(8)]
    assert workflow["env"]["PARTS"] == "8"
    assert "--expected-parts 248" in text  # 31 shards x 8 parts
    assert '--parts-per-shard "$PARTS"' in text  # parts checked against the manifest
    evaluate = json.dumps(jobs["evaluate"])
    assert "phase1b-factcg-v2-manifest-encrypted" in evaluate
    assert "manifest_artifact.py decrypt" in evaluate
    assert 'report["latency_and_memory"]["parts"] == 248' in text
    assert jobs["shard"]["strategy"]["max-parallel"] == "20"
    assert jobs["shard"]["timeout-minutes"] == "240"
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


# --- Metrics, cost, DEV-B confirmation (complement authorized for PR #659) -------------

CONFIRM_WORKFLOW = ROOT / ".github/workflows/phase1b-dev-factcg-v2-confirm.yml"


@pytest.mark.parametrize("seed", range(60))
def test_fast_ivap_is_exactly_the_reference_ivap(seed: int) -> None:
    import numpy as np

    from scripts.benchmarks.phase1b.calibration_v2.venn_abers import venn_abers_reference

    rng = np.random.default_rng(seed)
    n = int(rng.integers(1, 120))
    grid = int(rng.integers(2, 25))
    scores = np.round(rng.random(n) * grid) / grid if seed % 2 else rng.random(n)
    labels = (rng.random(n) < scores).astype(int) if seed % 3 else rng.integers(0, 2, n)
    queries = np.concatenate([rng.random(25), scores[:6], [-1.0, 2.0]])
    expected = venn_abers_reference(scores, labels, queries)
    got = factcg_v2_eval.ivap_fast(scores, labels, queries)
    for key in ("p0", "p1", "p"):
        assert np.allclose(got[key], expected[key], rtol=0, atol=1e-12)


def test_classification_metrics_by_hand() -> None:
    labels = [1, 1, 1, 0, 0, 0, 0, 1]
    predictions = [1, 1, 0, 0, 0, 1, 0, 1]  # tp 3, fn 1, fp 1, tn 3
    m = factcg_v2_eval.classification_metrics(labels, predictions)
    assert m["accuracy"] == pytest.approx(6 / 8)
    assert m["supported"] == pytest.approx({"precision": 0.75, "recall": 0.75, "f1": 0.75})
    assert m["not_supported"] == pytest.approx({"precision": 0.75, "recall": 0.75, "f1": 0.75})
    assert m["balanced_accuracy"] == pytest.approx(0.75)
    none = factcg_v2_eval.classification_metrics([1, 0], [0, 0])
    assert none["supported"]["precision"] is None and none["supported"]["recall"] == 0.0


class _TracingScorer(_FakeScorer):
    def score(self, pairs):
        self.last_trace = [
            {"seconds": 0.01 * (1 + len(w) % 3), "tokens": len(w.split()) + 1, "rss_mb": 100.0}
            for w, _ in pairs
        ]
        return super().score(pairs)


def _selected(n: int = 6):
    rng = random.Random(3)
    return [
        (
            f"r{i}",
            {
                "doc": _doc(rng, 12),
                "claim": "A b c d [1]. E f g h." if i % 2 else "One claim.",
                "dataset": "RAGTruth",
            },
        )
        for i in range(n)
    ]


def test_run_records_measures_every_reading() -> None:
    costs: dict = {}
    factcg_v2.run_records(
        _selected(), _TracingScorer(), sent_tokenize=_sents, count_words=_words, costs=costs
    )
    produced = set(costs)
    assert set(factcg_v2.WINDOWINGS) | {"retrieval", "top2_w150", "normalized_w550"} <= produced
    assert "w550-o0+subclaims" in produced
    assert costs["top2_w150"]["pairs"] == 6 and costs["retrieval"]["pairs"] == 6
    assert all(row["model_seconds"] > 0 and row["peak_rss_mb"] == 100.0 for row in costs.values())
    # Every reading a candidate needs is one run_records produces.
    needed = {r for readings in factcg_v2_eval.READINGS.values() for r in readings}
    assert needed <= produced
    assert set(factcg_v2_eval.READINGS) == set(factcg_v2_eval.CANDIDATES)
    stacked = set(factcg_v2_eval.READINGS["C14"])
    for feature in factcg_v2_eval.STACK_FEATURES:
        assert set(factcg_v2_eval.READINGS[feature]) <= stacked
    # A scorer without a trace still counts pairs.
    plain: dict = {}
    factcg_v2.run_records(
        _selected(), _FakeScorer(), sent_tokenize=_sents, count_words=_words, costs=plain
    )
    assert plain["retrieval"]["pairs"] == 6 and plain["retrieval"]["model_seconds"] == 0


def _cost_packages(records):
    costs: dict = {}
    factcg_v2.run_records(
        _selected(), _TracingScorer(), sent_tokenize=_sents, count_words=_words, costs=costs
    )
    half = len(records) // 2
    return [
        {
            "reading_costs": costs,
            "case_count": half,
            "total_seconds": 1.0,
            "model_loaded_rss_mb": 90.0,
            "peak_rss_mb": 120.0,
        },
        {
            "reading_costs": costs,
            "case_count": len(records) - half,
            "total_seconds": 2.0,
            "model_loaded_rss_mb": 95.0,
            "peak_rss_mb": 130.0,
        },
    ]


@pytest.fixture(scope="module")
def full_report():
    records, gold, official = _synthetic()
    report = factcg_v2_eval.evaluate(records, gold, official, _cost_packages(records))
    return records, gold, official, report


def test_report_has_every_requested_metric(full_report) -> None:
    _, _, _, report = full_report
    for name, result in report["candidates"].items():
        all_cases = result["all_cases"]
        assert 0 <= all_cases["accuracy"] <= 1
        for side in ("supported", "not_supported"):
            assert set(all_cases[side]) == {"precision", "recall", "f1"}
        assert 0 <= result["ivap_all_cases"]["ece"] <= 1
        assert set(result["by_dataset"]) == set(COHORTS)
        for cohort, row in result["by_dataset"].items():
            assert row["balanced_accuracy"] == pytest.approx(result["ba_by_cohort"][cohort])
            assert 0 <= row["ivap"]["ece"] <= 1 and row["auroc"] is not None
            ci = result["intervals"]["by_dataset_ci95"][cohort]
            assert ci["balanced_accuracy"][0] <= ci["balanced_accuracy"][1]
            assert ci["accuracy"][0] <= ci["accuracy"][1]
        low, high = result["intervals"]["macro_ba_ci95"]
        assert low <= result["macro_ba"] <= high
        assert result["macro_by_dataset"]["ece_ivap"] is not None
        if name != "C0":
            assert set(result["intervals"]["delta_by_dataset_ci95"]) == set(COHORTS)
    assert report["baseline_reference"]["reported_macro_ba"] == 0.7562
    assert set(report["metric_definitions"]) >= {"accuracy", "ece_ivap", "intervals"}


def test_report_has_latency_and_memory_per_reading_and_candidate(full_report) -> None:
    records, _, _, report = full_report
    cost = report["latency_and_memory"]
    assert cost["parts"] == 2 and cost["cases"] == len(records)
    assert cost["process_peak_rss_mb_max"] == 130.0 and cost["model_loaded_rss_mb_max"] == 95.0
    assert set(cost["by_candidate"]) == set(factcg_v2_eval.CANDIDATES)
    control = cost["by_candidate"]["C0"]
    assert control["measured_cost_relative_to_control"] == pytest.approx(1.0)
    assert cost["by_candidate"]["C14"]["model_ms_per_case"] > control["model_ms_per_case"]
    assert all(row["peak_rss_mb"] == 100.0 for row in cost["by_reading"].values())
    serialized = json.dumps(report)
    assert "record_id" not in serialized and "records" not in serialized


def test_frozen_parameters_only_for_a_nominee(full_report) -> None:
    from scripts.benchmarks.phase1b.common import canonical_json, sha256_bytes

    _, _, _, report = full_report
    nominee = report["nominated_for_dev_b"]
    assert nominee is not None
    frozen = report["frozen_for_dev_b"]
    assert set(frozen) == {"C0", nominee}
    assert report["frozen_for_dev_b_sha256"] == sha256_bytes(canonical_json(frozen))
    for row in frozen.values():
        assert set(row["thresholds"]) == set(COHORTS)


def _renominate(report, records, gold, nominee):
    """A DEV-A report whose nominee is replaced (to exercise another candidate's path)."""
    import copy

    from scripts.benchmarks.phase1b.common import canonical_json, sha256_bytes

    by_id = {r["record_id"]: r for r in records}
    ids = sorted(by_id)
    split, _ = split_dev_a_b(ids, [by_id[i]["cohort"] for i in ids])
    ids_a = [i for i in ids if split[i] == "DEV-A"]
    cohorts_a = [by_id[i]["cohort"] for i in ids_a]
    labels_a = [gold[i] for i in ids_a]
    out = copy.deepcopy(report)
    out["nominated_for_dev_b"] = nominee
    frozen = {}
    for name in sorted({"C0", nominee}):
        base = {"candidate": name}
        scores = factcg_v2_eval.calibration_scores_for(base, by_id, ids_a, cohorts_a, labels_a)
        frozen[name] = factcg_v2_eval.freeze_candidate(
            name, by_id, ids_a, cohorts_a, labels_a, scores
        )
    out["frozen_for_dev_b"] = frozen
    out["frozen_for_dev_b_sha256"] = sha256_bytes(canonical_json(frozen))
    out.pop("report_sha256")
    out["report_sha256"] = sha256_bytes(canonical_json(out))
    return json.loads(json.dumps(out))


def test_confirmation_applies_frozen_dev_a_parameters_to_dev_b(full_report) -> None:
    from scripts.benchmarks.phase1b import factcg_v2_confirm

    records, gold, official, report = full_report
    report = json.loads(json.dumps(report))
    out = factcg_v2_confirm.confirm(records, gold, official, report)
    nominee = report["nominated_for_dev_b"]
    assert out["candidate"] == nominee and set(out["results"]) == {"C0", nominee}
    for name in out["results"]:
        assert (
            out["results"][name]["frozen_thresholds"]
            == report["frozen_for_dev_b"][name]["thresholds"]
        )
        assert out["frozen_parameter_check"][name]["max_abs_diff"] <= 1e-9
    pair = out["paired_vs_control"]
    assert out["confirmed"] == (
        pair["one_sided_lower_95"] > 0 and pair["worst_cohort_change"] >= -0.03
    )
    assert pair["ci95"][0] <= pair["one_sided_lower_95"]
    assert out["dev_b_count"] + report["dev_a_count"] == len(records)
    serialized = json.dumps(out)
    assert "record_id" not in serialized and "records" not in serialized


def test_confirmation_of_the_stacked_candidate_uses_frozen_coefficients(full_report) -> None:
    from scripts.benchmarks.phase1b import factcg_v2_confirm

    records, gold, official, report = full_report
    stacked = _renominate(report, records, gold, "C14")
    assert len(stacked["frozen_for_dev_b"]["C14"]["stack_weights"]) == 10
    out = factcg_v2_confirm.confirm(records, gold, official, stacked)
    assert out["candidate"] == "C14" and 0 <= out["results"]["C14"]["macro_ba"] <= 1


def test_dev_b_labels_and_scores_never_change_the_frozen_parameters(full_report) -> None:
    import copy

    from scripts.benchmarks.phase1b import factcg_v2_confirm

    records, gold, official, report = full_report
    report = json.loads(json.dumps(report))
    ids = sorted(r["record_id"] for r in records)
    by_id = {r["record_id"]: r for r in records}
    split, _ = split_dev_a_b(ids, [by_id[i]["cohort"] for i in ids])
    flipped = {i: (1 - v if split[i] == "DEV-B" else v) for i, v in gold.items()}
    changed = copy.deepcopy(records)
    for record in changed:
        if split[record["record_id"]] == "DEV-B":
            record["retrieval"] = 1 - record["retrieval"]
            record["top2_w150"] = 1 - record["top2_w150"]
    out = factcg_v2_confirm.confirm(changed, flipped, official, report)
    for name, row in out["results"].items():
        assert row["frozen_thresholds"] == report["frozen_for_dev_b"][name]["thresholds"]


def test_confirmation_refuses_altered_or_empty_dev_a_reports(full_report) -> None:
    from scripts.benchmarks.phase1b import factcg_v2_confirm
    from scripts.benchmarks.phase1b.common import canonical_json, sha256_bytes

    records, gold, official, report = full_report
    nominee = report["nominated_for_dev_b"]

    def resealed(mutate):
        out = json.loads(json.dumps(report))
        mutate(out)
        if out.get("frozen_for_dev_b"):
            out["frozen_for_dev_b_sha256"] = sha256_bytes(canonical_json(out["frozen_for_dev_b"]))
        out.pop("report_sha256")
        out["report_sha256"] = sha256_bytes(canonical_json(out))
        return out

    tampered = json.loads(json.dumps(report))
    tampered["frozen_for_dev_b"][nominee]["thresholds"]["RAGTruth"] += 0.01
    with pytest.raises(SystemExit, match="digest"):
        factcg_v2_confirm.confirm(records, gold, official, tampered)

    def shift(out):
        out["frozen_for_dev_b"][nominee]["thresholds"]["RAGTruth"] += 0.01

    with pytest.raises(SystemExit, match="do not match the frozen"):
        factcg_v2_confirm.confirm(records, gold, official, resealed(shift))

    def empty(out):
        out["nominated_for_dev_b"] = None
        out["frozen_for_dev_b"] = None
        out["frozen_for_dev_b_sha256"] = None

    with pytest.raises(SystemExit, match="nothing to confirm"):
        factcg_v2_confirm.confirm(records, gold, official, resealed(empty))

    def other_nominee(out):
        out["nominated_for_dev_b"] = "C2" if nominee != "C2" else "C1"

    with pytest.raises(SystemExit, match="exactly the control and the nominee"):
        factcg_v2_confirm.confirm(records, gold, official, resealed(other_nominee))

    def other_split(out):
        out["split_mapping_sha256"] = "0" * 64

    with pytest.raises(SystemExit, match="split differs"):
        factcg_v2_confirm.confirm(records, gold, official, resealed(other_split))


def test_confirmation_workflow_contract() -> None:
    text = CONFIRM_WORKFLOW.read_text(encoding="utf-8")
    workflow = yaml.load(text, Loader=yaml.BaseLoader)
    assert set(workflow["jobs"]) == {"confirm"}
    job = workflow["jobs"]["confirm"]
    assert job["environment"] == "international-benchmark-maintainer-approval"
    assert "refs/heads/main" in job["if"]
    assert workflow["on"]["workflow_dispatch"]["inputs"]["confirmation"]["options"] == [
        "factcg-v2-dev-b"
    ]
    assert set(workflow["on"]) == {"workflow_dispatch"}
    assert "--require-hashes" in text
    assert "--expected-parts 248" in text
    assert "--parts-per-shard 8" in text and "phase1b-factcg-v2-manifest-encrypted" in text
    assert "manifest_artifact.py decrypt" in text and '--code-sha "$V2_SHA"' in text
    assert "status=success" in text  # runs once
    assert 'git diff --exit-code "$v2_sha" HEAD' in text  # no change after DEV-A
    for path in (
        "scripts/benchmarks/phase1b/factcg_v2_eval.py",
        "scripts/benchmarks/phase1b/factcg_v2_confirm.py",
        "docs/benchmarks/PREREG-FACTCG-V2-INFERENCE.md",
    ):
        assert path in text
    assert 'report["control_check"]["matches_official"] is True' in text
    assert "split: test" not in text.lower() and "--split test" not in text.lower()
    assert "factcg_v2.py \\\n" not in text.split("git diff")[0]  # no new inference
    assert "fetch_dev.py" not in text and "run_shard" not in text.split("git diff")[0]


def test_confirmation_refuses_without_maintainer_approval(monkeypatch, tmp_path) -> None:
    from scripts.benchmarks.phase1b import factcg_v2_confirm

    text = (ROOT / factcg_v2_eval.PREREGISTRATION).read_text(encoding="utf-8")
    if factcg_v2_eval.APPROVAL_LINE in text:
        pytest.skip("preregistration approved")
    missing = str(tmp_path / "missing.json")
    argv = ["confirm", "--encrypted-dir", str(tmp_path), "--gold-labels", missing]
    argv += ["--official-score-cache", missing, "--dev-a-report", missing]
    argv += ["--expected-parts", "248", "--manifest", missing, "--parts-per-shard", "8"]
    argv += ["--output", str(tmp_path / "out.json")]
    monkeypatch.setattr("sys.argv", argv)
    with pytest.raises(SystemExit, match="not approved"):
        factcg_v2_confirm.main()


# --- Eight parts per shard (248 jobs) ---------------------------------------------------

SHARDS = 31
PARTS = 8


def _shard_sizes() -> list[int]:
    return [1000] * (SHARDS - 1) + [365]  # DEC-034: 30,365 identities, last shard 365


def test_eight_parts_fit_the_matrix_and_cover_the_dev_identities() -> None:
    assert SHARDS * PARTS == 248 <= 256  # GitHub Actions limit of jobs per matrix
    assert sum(_shard_sizes()) == 30365
    for size in (*set(_shard_sizes()), 1, 7, 8, 9):
        cases = [f"case-{i}" for i in range(size)]
        slices = [factcg_v2.part_of(cases, k, PARTS) for k in range(PARTS)]
        flat = [case for part in slices for case in part]
        assert sorted(flat) == sorted(cases)  # no omission
        assert len(flat) == len(set(flat)) == size  # no duplication
        assert max(map(len, slices)) - min(map(len, slices)) <= 1  # balanced
        # Same cases as the four-part split, only regrouped.
        four = [c for k in range(4) for c in factcg_v2.part_of(cases, k, 4)]
        assert sorted(four) == sorted(flat)
    with pytest.raises(ValueError):
        factcg_v2.part_of([1, 2], PARTS, PARTS)


def test_the_runner_slices_the_shard_with_part_of() -> None:
    source = (ROOT / "scripts/benchmarks/phase1b/factcg_v2.py").read_text(encoding="utf-8")
    assert "selected = part_of(selected, args.part, args.parts)" in source
    assert "[args.part :: args.parts]" not in source


def _manifest(records, shard_size: int = 120):
    """A digest-sealed DEV manifest: record ids in shards of ``shard_size``."""
    from scripts.benchmarks.phase1b.common import canonical_json, sha256_bytes

    ids = sorted(r["record_id"] for r in records)
    shards = [
        {"shard_id": f"dev-{n:04d}", "record_ids": ids[i : i + shard_size]}
        for n, i in enumerate(range(0, len(ids), shard_size))
    ]
    body = {"dataset_revision": "rev-1", "shards": shards}
    return body | {"manifest_sha256": sha256_bytes(canonical_json(body))}


def _packages(records, manifest, parts: int):
    """Fake v2 packages for ``manifest``, every shard split in ``parts`` parts."""
    by_id = {r["record_id"]: r for r in records}
    return [
        {
            "shard_id": shard["shard_id"],
            "part": part,
            "parts": parts,
            "dataset_revision": manifest["dataset_revision"],
            "records": [by_id[i] for i in factcg_v2.part_of(shard["record_ids"], part, parts)],
        }
        for shard in manifest["shards"]
        for part in range(parts)
    ]


def test_part_coverage_accepts_exactly_the_manifest_split() -> None:
    records, _, _ = _synthetic()
    manifest = _manifest(records)
    shards = len(manifest["shards"])
    assert shards > 1
    factcg_v2_eval.check_part_coverage(
        _packages(records, manifest, PARTS), manifest, PARTS, shards * PARTS
    )


def test_part_coverage_refuses_another_decomposition_with_the_same_total() -> None:
    records, _, _ = _synthetic()
    manifest = _manifest(records)
    shards = len(manifest["shards"])
    total = shards * PARTS
    # Twice as many shards in 4 parts (the "62 x 4" of 31 x 8), and one part per case group.
    doubled = _manifest(records, shard_size=60)
    assert len(doubled["shards"]) * 4 == total
    with pytest.raises(ValueError, match="parts per shard"):
        factcg_v2_eval.check_part_coverage(_packages(records, doubled, 4), manifest, PARTS, total)
    with pytest.raises(ValueError, match="parts per shard"):
        factcg_v2_eval.check_part_coverage(_packages(records, manifest, 1), manifest, PARTS, total)
    # Same total, but the packages relabelled with 8 parts over the wrong shards.
    relabelled = _packages(records, doubled, 4)
    for package in relabelled:
        package["parts"] = PARTS
    with pytest.raises(ValueError):
        factcg_v2_eval.check_part_coverage(relabelled, manifest, PARTS, total)
    # The expected total must match the manifest and the parts per shard.
    with pytest.raises(ValueError, match="is not"):
        factcg_v2_eval.check_part_coverage(
            _packages(records, manifest, PARTS), manifest, PARTS, shards * 4
        )


def test_part_coverage_refuses_gaps_duplicates_swaps_and_foreign_cases() -> None:
    import copy

    records, _, _ = _synthetic()
    manifest = _manifest(records)
    packages = _packages(records, manifest, PARTS)
    total = len(manifest["shards"]) * PARTS

    def refused(candidate, match, sealed=manifest):
        with pytest.raises(ValueError, match=match):
            factcg_v2_eval.check_part_coverage(candidate, sealed, PARTS, total)

    refused(packages[1:], "missing")
    refused(packages + packages[:1], "more than once")
    swapped = copy.deepcopy(packages)
    swapped[0]["records"], swapped[1]["records"] = swapped[1]["records"], swapped[0]["records"]
    refused(swapped, "manifest cases")
    dropped = copy.deepcopy(packages)
    dropped[0]["records"] = dropped[0]["records"][1:]
    refused(dropped, "manifest cases")
    extra = copy.deepcopy(packages)
    extra[1]["records"] = extra[1]["records"] + extra[0]["records"][:1]
    refused(extra, "manifest cases")
    foreign = copy.deepcopy(packages)
    foreign[0]["shard_id"] = "dev-9999"
    refused(foreign, "not in the DEV manifest")
    revision = copy.deepcopy(packages)
    revision[0]["dataset_revision"] = "rev-2"
    refused(revision, "dataset revision")
    tampered = copy.deepcopy(manifest)
    tampered["shards"][0]["record_ids"] = tampered["shards"][0]["record_ids"][1:]
    refused(packages, "digest", tampered)


def test_evaluation_refuses_a_case_counted_twice() -> None:
    records, gold, official = _synthetic()
    with pytest.raises(ValueError, match="more than once"):
        factcg_v2_eval.evaluate(records + records[:1], gold, official)


def test_eight_parts_aggregate_exactly_like_four_parts() -> None:
    records, gold, official = _synthetic()
    reports = {}
    manifest = _manifest(records)
    for parts in (4, PARTS):
        packages = _packages(records, manifest, parts)
        factcg_v2_eval.check_part_coverage(
            packages, manifest, parts, len(manifest["shards"]) * parts
        )
        joined = [record for package in packages for record in package["records"]]
        assert len(joined) == len(records)
        reports[parts] = factcg_v2_eval.evaluate(joined, gold, official)
    assert reports[4]["report_sha256"] == reports[PARTS]["report_sha256"]


# --- Evaluation of a completed run (recovery after the rate-limited download) ----------

EVALUATE_WORKFLOW = ROOT / ".github/workflows/phase1b-dev-factcg-v2-evaluate.yml"


def _eval_invocation(text: str) -> str:
    start = text.index("python scripts/benchmarks/phase1b/factcg_v2_eval.py")
    end = text.index("--output /tmp/phase1b-output/phase1b-factcg-v2-eval.json", start)
    return " ".join(text[start:end].split())


def _report_assertions(text: str) -> set[str]:
    return {line.strip() for line in text.splitlines() if line.strip().startswith("assert report")}


def test_recovery_evaluation_runs_the_same_evaluation_as_the_v2_workflow() -> None:
    original = WORKFLOW.read_text(encoding="utf-8")
    text = EVALUATE_WORKFLOW.read_text(encoding="utf-8")
    assert _eval_invocation(text) == _eval_invocation(original)
    assert _report_assertions(original) <= _report_assertions(text)
    workflow = yaml.load(text, Loader=yaml.BaseLoader)
    assert workflow["env"]["PARTS"] == yaml.load(original, Loader=yaml.BaseLoader)["env"]["PARTS"]


def test_recovery_evaluation_workflow_contract() -> None:
    text = EVALUATE_WORKFLOW.read_text(encoding="utf-8")
    workflow = yaml.load(text, Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_dispatch"}
    assert set(workflow["jobs"]) == {"evaluate"}
    job = workflow["jobs"]["evaluate"]
    assert job["environment"] == "international-benchmark-maintainer-approval"
    assert "refs/heads/main" in job["if"]
    inputs = workflow["on"]["workflow_dispatch"]["inputs"]
    assert inputs["confirmation"]["options"] == ["factcg-v2-dev-a-evaluation"]
    # Evaluated once per run: the title names the run and earlier successes are refused.
    assert workflow["run-name"] == "FactCG v2 DEV-A evaluation of run ${{ inputs.v2_run_id }}"
    assert "status=success" in text and 'grep -Fxq "FactCG v2 DEV-A evaluation of run' in text
    # Only a run whose plan and 248 shards succeeded and whose evaluation made no report.
    assert "len(shards) == 248" in text and 'evaluate[0]["conclusion"] != "success"' in text
    assert "artifacts?name=phase1b-factcg-v2-eval" in text
    # Code identical to the run that produced the scores.
    assert 'git diff --exit-code "$v2_sha" HEAD' in text
    for path in (
        "docs/benchmarks/PREREG-FACTCG-V2-INFERENCE.md",
        "scripts/benchmarks/phase1b/factcg_v2.py",
        "scripts/benchmarks/phase1b/factcg_v2_eval.py",
        ".github/workflows/phase1b-dev-factcg-v2.yml",
    ):
        assert path in text.split('git diff --exit-code "$v2_sha" HEAD')[1]
    assert '--run-id "$RUN_ID" --code-sha "$V2_SHA"' in text
    # No parallel download through the REST API, no inference, no TEST.
    assert "actions/download-artifact" not in text
    assert "--prefix phase1b-factcg-v2-encrypted- --expect 248" in text
    assert "run_shard" not in text.split("git diff")[0] and "fetch_dev.py" not in text
    assert "split: test" not in text.lower() and "--split test" not in text.lower()
    assert "--require-hashes" in text


def test_recovery_evaluation_reads_only_the_verified_runs() -> None:
    text = EVALUATE_WORKFLOW.read_text(encoding="utf-8")
    run_ids = set(re.findall(r'run_artifacts\.py --run-id "(\$[A-Z0-9_]+)"', text))
    assert run_ids == {"$V2_RUN_ID", "$BASELINE_RUN_ID"}
    secrets = set(re.findall(r"secrets\.([A-Z0-9_]+)", text))
    assert secrets == {"PHASE1B_ARTIFACT_ENCRYPTION_KEY", "PHASE1B_GOLD_LABEL_ENCRYPTION_KEY"}


def test_confirmation_accepts_the_report_of_the_recovery_evaluation() -> None:
    text = CONFIRM_WORKFLOW.read_text(encoding="utf-8")
    workflow = yaml.load(text, Loader=yaml.BaseLoader)
    inputs = workflow["on"]["workflow_dispatch"]["inputs"]
    assert inputs["eval_run_id"]["required"] == "false"
    assert ".github/workflows/phase1b-dev-factcg-v2-evaluate.yml" in text
    assert 'evaluation["display_title"] == title' in text
    assert 'git diff --exit-code "$report_sha" HEAD' in text
    assert "actions/download-artifact" not in text
    run_ids = set(re.findall(r'run_artifacts\.py --run-id "(\$[A-Z0-9_]+)"', text))
    assert run_ids == {"$V2_RUN_ID", "$REPORT_RUN_ID", "$BASELINE_RUN_ID"}
    assert "--name phase1b-factcg-v2-eval --expect 1" in text
