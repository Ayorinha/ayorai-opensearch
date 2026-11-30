"""Research 3.0: aggregation rules, calibration maps, abstention, ceilings and study D1."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pytest
import yaml

from scripts.benchmarks.phase1b import factcg_r3_aggregation as agg
from scripts.benchmarks.phase1b import factcg_r3_calibration as cal
from scripts.benchmarks.phase1b import factcg_r3_dev, factcg_r3_stats
from scripts.benchmarks.phase1b.calibration_v2 import split_dev_a_b
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS
from scripts.benchmarks.phase1b.factcg_v2 import window_document
from scripts.benchmarks.phase1b.protocols import chunk_factcg

ROOT = Path(__file__).resolve().parents[1]
RULES = [
    agg.max_rule,
    agg.noisy_or,
    agg.mean_top_k,
    agg.lse_mean,
    agg.max_logit_size_corrected,
]


def _sample(rng: random.Random) -> list[float]:
    return [rng.random() for _ in range(rng.randint(1, 9))]


# --- aggregation: properties ------------------------------------------------------------


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("seed", range(25))
def test_rules_are_permutation_invariant_bounded_and_monotone(rule, seed) -> None:
    rng = random.Random(seed)
    values = _sample(rng)
    shuffled = values[:]
    rng.shuffle(shuffled)
    out = rule(values)
    assert out == pytest.approx(rule(shuffled), abs=1e-12)
    assert 0.0 <= out <= 1.0
    k = rng.randrange(len(values))
    raised = values[:]
    raised[k] = min(1.0, raised[k] + 0.2)
    assert rule(raised) >= out - 1e-12  # more support never lowers the score


@pytest.mark.parametrize("rule", [agg.max_rule, agg.mean_top_k, agg.lse_mean])
def test_a_single_window_is_returned_unchanged(rule) -> None:
    assert rule([0.37]) == pytest.approx(0.37, abs=1e-9)


def test_correction_and_noisy_or_on_a_single_window() -> None:
    assert agg.max_logit_size_corrected([0.37]) == pytest.approx(0.37, abs=1e-9)  # log 1 = 0
    assert agg.noisy_or([0.37]) == pytest.approx(0.37)


@pytest.mark.parametrize("seed", range(25))
def test_lse_mean_lies_between_the_mean_and_the_max_of_the_logits(seed) -> None:
    values = _sample(random.Random(seed))
    logits = [math.log(p / (1 - p)) for p in [min(max(v, 1e-6), 1 - 1e-6) for v in values]]
    out = agg.lse_mean(values)
    mean = 1 / (1 + math.exp(-sum(logits) / len(logits)))
    assert mean - 1e-9 <= out <= max(values) + 1e-9
    assert agg.lse_mean(values, tau=1e-3) == pytest.approx(max(values), abs=1e-3)


def test_duplication_behaviour_is_the_documented_one() -> None:
    values = [0.9, 0.2, 0.4]
    doubled = values * 2
    assert agg.max_rule(doubled) == agg.max_rule(values)
    assert agg.lse_mean(doubled) == pytest.approx(agg.lse_mean(values))  # uniform duplication
    assert agg.noisy_or(doubled) > agg.noisy_or(values)  # counts duplicates twice
    assert agg.max_logit_size_corrected(doubled) < agg.max_logit_size_corrected(values)


def test_size_correction_overcorrects_under_a_uniform_null() -> None:
    """Documented finding: max grows with n; max logit - log n falls with n instead.

    Null: every window score uniform on [0, 0.2], independent of the label. The union
    bound argument holds for tail probabilities, not for the score itself, so dividing
    the odds by n reverses the bias rather than removing it. R4/R5 of D1 are therefore
    hypotheses to measure, not corrections known to work.
    """
    rng = random.Random(7)

    def mean_score(rule, n):
        return sum(rule([rng.random() * 0.2 for _ in range(n)]) for _ in range(4000)) / 4000

    grow_max = mean_score(agg.max_rule, 8) - mean_score(agg.max_rule, 1)
    change_corrected = mean_score(agg.max_logit_size_corrected, 8) - mean_score(
        agg.max_logit_size_corrected, 1
    )
    grow_lse = mean_score(agg.lse_mean, 8) - mean_score(agg.lse_mean, 1)
    assert grow_max > 0.05
    assert change_corrected < -0.03  # reversed, not removed
    assert abs(grow_lse) < grow_max / 2  # the n-normalized smooth max moves much less


@pytest.mark.parametrize(
    "bad", [[], [float("nan")], [float("inf")], [-0.1], [1.1], ["0.5"], [True]]
)
@pytest.mark.parametrize("rule", RULES)
def test_rules_refuse_invalid_scores(rule, bad) -> None:
    with pytest.raises(ValueError):
        rule(bad)


def test_rule_parameters_are_validated() -> None:
    with pytest.raises(ValueError):
        agg.mean_top_k([0.5], k=0)
    for tau in (0, -1, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            agg.lse_mean([0.5], tau=tau)


def test_extreme_probabilities_stay_finite() -> None:
    for rule in RULES:
        assert math.isfinite(rule([0.0, 1.0, 1.0, 0.0]))
        assert math.isfinite(rule([0.0] * 50))


# --- segmentation findings ----------------------------------------------------------------


def _st(text: str) -> list[str]:
    return [s for s in text.split("|") if s]


def _cw(text: str) -> int:
    return len(text.split())


def test_official_chunker_emits_an_empty_window_when_the_first_sentence_is_too_long() -> None:
    """Documented finding: an empty chunk precedes a first sentence over the limit."""
    doc = "a b c d e f|g h"
    official = chunk_factcg(doc, sent_tokenize=_st, count_words=_cw, max_chunk_size=3)
    assert official == ["", "a b c d e f", "g h"]
    v2 = window_document(doc, sent_tokenize=_st, count_words=_cw, max_words=3, overlap_sentences=0)
    assert v2 == official  # v2 reproduces it byte for byte, by design
    # A long sentence later in the document does not create an empty window.
    later = chunk_factcg(
        "x y|a b c d e f|g h", sent_tokenize=_st, count_words=_cw, max_chunk_size=3
    )
    assert "" not in later


def test_unique_nonempty_drops_empty_and_duplicate_windows() -> None:
    windows = ["", "a  b", "a b", "c"]
    assert agg.unique_nonempty(windows, [0.99, 0.2, 0.8, 0.4]) == [0.2, 0.4]
    assert agg.unique_nonempty(["", " "], [0.3, 0.6]) == [0.3]
    with pytest.raises(ValueError):
        agg.unique_nonempty(["a"], [0.1, 0.2])


# --- calibration and abstention ---------------------------------------------------------------


def _calibration_data(n=4000, temperature=2.0, seed=3):
    rng = random.Random(seed)
    scores, labels = [], []
    for _ in range(n):
        z = rng.gauss(0, 2)
        true_p = 1 / (1 + math.exp(-z))
        labels.append(int(rng.random() < true_p))
        scores.append(1 / (1 + math.exp(-z * temperature)))  # overconfident by 2x
    return scores, labels


def test_temperature_recovers_a_known_overconfidence() -> None:
    scores, labels = _calibration_data()
    model = cal.fit_temperature(scores, labels)
    assert model["temperature"] == pytest.approx(2.0, rel=0.12)


def test_calibration_maps_improve_log_loss_and_keep_the_ranking() -> None:
    scores, labels = _calibration_data()
    raw = cal.proper_scores(scores, labels)["log_loss"]
    for fit in (cal.fit_temperature, cal.fit_platt, cal.fit_beta):
        model = fit(scores, labels)
        probabilities = cal.apply(model, scores)
        assert cal.proper_scores(probabilities, labels)["log_loss"] < raw
        order = sorted(range(len(scores)), key=lambda i: scores[i])
        mapped = [probabilities[i] for i in order]
        assert all(b >= a - 1e-12 for a, b in zip(mapped, mapped[1:], strict=False))  # monotone


def test_beta_calibration_contains_the_identity() -> None:
    rng = random.Random(9)
    scores = [min(max(rng.random(), 0.02), 0.98) for _ in range(6000)]
    labels = [int(rng.random() < s) for s in scores]  # already calibrated
    probabilities = cal.apply(cal.fit_beta(scores, labels), scores)
    assert max(abs(p - s) for p, s in zip(probabilities, scores, strict=True)) < 0.05


def test_calibration_refuses_invalid_input() -> None:
    for scores, labels in (([0.2, float("nan")], [0, 1]), ([0.2, 1.2], [0, 1]), ([0.2], [0, 1])):
        with pytest.raises(ValueError):
            cal.fit_platt(scores, labels)
    with pytest.raises(ValueError, match="both classes"):
        cal.fit_platt([0.2, 0.3], [1, 1])
    with pytest.raises(ValueError):
        cal.fit_beta([0.2, 0.3], [0, 2])


def test_reliability_curve_and_ece_by_hand() -> None:
    curve = cal.reliability_curve([0.1, 0.1, 0.9, 0.9], [0, 1, 1, 1], bins=2)
    assert [b["count"] for b in curve["bins"]] == [2, 2]
    assert curve["ece"] == pytest.approx((2 * 0.4 + 2 * 0.1) / 4)
    assert cal.reliability_curve([0.5], [1], bins=15)["bins"][0]["count"] == 1


def test_risk_coverage_keeps_the_most_confident_cases() -> None:
    confidences = [0.9, 0.1, 0.8, 0.2]
    predictions = [1, 1, 0, 0]
    labels = [1, 0, 0, 1]
    rows = cal.risk_coverage(confidences, predictions, labels, coverages=(1.0, 0.5))
    assert rows[0] == {"coverage": 1.0, "kept": 4, "risk": 0.5, "balanced_accuracy": 0.5}
    assert rows[1]["kept"] == 2 and rows[1]["risk"] == 0.0
    with pytest.raises(ValueError):
        cal.risk_coverage([0.1], [1], [1], coverages=(0.0,))
    with pytest.raises(ValueError):
        cal.risk_coverage([float("nan")], [1], [1])


def test_ivap_interval_is_wider_where_calibration_data_are_scarce() -> None:
    rng = random.Random(4)
    scores = [rng.random() * 0.5 for _ in range(400)] + [0.95]
    labels = [int(rng.random() < s) for s in scores]
    narrow, wide = cal.ivap_interval_width(scores, labels, [0.25, 0.99])
    assert 0 <= narrow < wide


# --- ceilings -------------------------------------------------------------------------------


def test_binormal_ceiling_and_its_inverse() -> None:
    assert factcg_r3_stats.binormal_ba_ceiling(0.5 + 1e-12) == pytest.approx(0.5, abs=1e-6)
    for target in (0.6, 0.75, 0.82, 0.9):
        auroc = factcg_r3_stats.auroc_needed_for_ba(target)
        assert factcg_r3_stats.binormal_ba_ceiling(auroc) == pytest.approx(target, abs=1e-9)
    # Monte-Carlo check of the closed form for d = 1.
    rng = random.Random(1)
    neg = [rng.gauss(0, 1) for _ in range(20000)]
    pos = [rng.gauss(1, 1) for _ in range(20000)]
    best = max(
        (sum(p > t for p in pos) / len(pos) + sum(n <= t for n in neg) / len(neg)) / 2
        for t in [i / 50 for i in range(-50, 100)]
    )
    auroc = 0.5 * (1 + math.erf((1 / math.sqrt(2)) / math.sqrt(2)))
    assert factcg_r3_stats.binormal_ba_ceiling(auroc) == pytest.approx(best, abs=0.01)
    assert factcg_r3_stats.binormal_ba_ceiling(0.3) == 0.5  # one-directional threshold
    assert factcg_r3_stats.binormal_ba_ceiling(1.0) == 1.0
    for bad in (-0.1, 1.1, float("nan")):
        with pytest.raises(ValueError):
            factcg_r3_stats.binormal_ba_ceiling(bad)


# --- study D1 -------------------------------------------------------------------------------


def _records(per_cohort=60, seed=8):
    rng = random.Random(seed)
    records, gold, official = [], {}, {}
    for cohort in COHORTS:
        for k in range(per_cohort):
            rid = f"{cohort}-{k:04d}"
            label = int(k % 3 != 0)
            n = rng.randint(1, 6)
            w550 = [min(max(0.3 * label + 0.7 * rng.random(), 0.0), 1.0) for _ in range(n)]
            w1000 = [max(w550[: max(1, n // 2)])] + ([max(w550[n // 2 :])] if n > 1 else [])
            records.append(
                {
                    "record_id": rid,
                    "cohort": cohort,
                    "variants": {
                        "w550-o0": {"claim": w550, "subclaims": []},
                        "w300-o1": {"claim": w550, "subclaims": []},
                        "w150-o1": {"claim": w550, "subclaims": []},
                        "w1000-o0": {"claim": w1000, "subclaims": []},
                    },
                }
            )
            gold[rid] = label
            official[rid] = max(w550)
    return records, gold, official


@pytest.fixture(scope="module")
def d1():
    records, gold, official = _records()
    return records, gold, official, factcg_r3_dev.develop(records, gold, official, replicates=400)


def test_d1_reports_both_threshold_policies_ceilings_calibration_and_abstention(d1) -> None:
    records, _, _, report = d1
    assert set(report["results"]) == set(factcg_r3_dev.RULES)
    for row in report["results"].values():
        for policy in ("per_dataset", "pooled"):
            assert 0 <= row[policy]["macro_ba"] <= 1
            lo, hi = row[policy]["macro_ba_ci95"]
            assert lo <= hi
        assert set(row["auroc_by_dataset"]) == set(COHORTS)
        assert 0.5 <= row["binormal_ba_ceiling_macro"] <= 1
    for policy in ("per_dataset", "pooled"):
        rows = report["comparisons_vs_control"][policy]
        assert set(rows) == set(factcg_r3_dev.RULES) - {"R0"}
        for row in rows.values():
            assert row["bootstrap_p_one_sided"] <= row["holm_adjusted_p"] <= 1
    assert set(report["calibration_of_control"]) == {"ivap", "raw", "temperature", "platt", "beta"}
    curve = report["selective_prediction_of_control"]["curve"]
    assert curve[0]["coverage"] == 1.0 and curve[-1]["kept"] < curve[0]["kept"]
    serialized = json.dumps(report)
    assert "record_id" not in serialized and "-0001" not in serialized
    assert report["dev_a_count"] < len(records)


def test_d1_never_reads_dev_b(d1) -> None:
    records, gold, official, report = d1
    ordered = sorted(records, key=lambda r: r["record_id"])
    split, _ = split_dev_a_b([r["record_id"] for r in ordered], [r["cohort"] for r in ordered])
    changed = json.loads(json.dumps(records))
    flipped_gold = dict(gold)
    for record in changed:
        if split[record["record_id"]] == "DEV-B":
            record["variants"]["w1000-o0"]["claim"] = [0.123]
            flipped_gold[record["record_id"]] = 1 - gold[record["record_id"]]
    again = factcg_r3_dev.develop(changed, flipped_gold, None, replicates=400)
    assert again["results"] == report["results"]


def test_d1_refuses_a_control_that_does_not_reproduce_the_official_scores(d1) -> None:
    records, gold, official, _ = d1
    bad = dict(official)
    bad[next(iter(bad))] += 0.01
    with pytest.raises(SystemExit):
        factcg_r3_dev.develop(records, gold, bad, replicates=50)


def test_d1_is_deterministic() -> None:
    records, gold, official = _records(per_cohort=60, seed=2)
    first = factcg_r3_dev.develop(records, gold, official, replicates=100)
    assert factcg_r3_dev.develop(records, gold, official, replicates=100) == first


def test_pooled_threshold_is_one_threshold_for_all_datasets() -> None:
    from scripts.benchmarks.phase1b.calibration_v2 import crossfit_folds

    records, gold, _ = _records(per_cohort=30, seed=5)
    by_id = {r["record_id"]: r for r in records}
    ids = sorted(gold)
    cohorts = [by_id[i]["cohort"] for i in ids]
    labels = [gold[i] for i in ids]
    scores = [max(by_id[i]["variants"]["w550-o0"]["claim"]) for i in ids]
    predictions = factcg_r3_dev.pooled_crossfit_predictions(ids, cohorts, labels, scores)
    folds, _ = crossfit_folds(ids, cohorts, labels)
    for fold in set(folds.values()):
        members = [k for k, i in enumerate(ids) if folds[i] == fold]
        positive = [scores[k] for k in members if predictions[k] == 1]
        negative = [scores[k] for k in members if predictions[k] == 0]
        # One cut per fold, whatever the dataset: every positive scores above every negative.
        if positive and negative:
            assert min(positive) > max(negative)


def test_d1_workflow_contract() -> None:
    text = (ROOT / ".github/workflows/phase1b-dev-factcg-r3-d1.yml").read_text(encoding="utf-8")
    workflow = yaml.load(text, Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_dispatch"}
    job = workflow["jobs"]["develop"]
    assert job["environment"] == "international-benchmark-maintainer-approval"
    assert "refs/heads/main" in job["if"]
    assert "factcg_r3_dev.py" in text and "actions/download-artifact" not in text
    assert "factcg_r3_confirm" not in text  # development never confirms
    assert 'git diff --exit-code "$v2_sha" HEAD' in text
    assert "split: test" not in text.lower() and "--split test" not in text.lower()
