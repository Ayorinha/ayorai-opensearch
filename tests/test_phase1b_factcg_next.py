"""FactCG Next: verifier adapters, contamination check and pilot statistics (no model needed)."""

from __future__ import annotations

import random

import pytest

from scripts.benchmarks.phase1b import (
    factcg_next_contamination as contamination,
)
from scripts.benchmarks.phase1b import (
    factcg_next_pilot as pilot,
)
from scripts.benchmarks.phase1b import (
    factcg_next_scorers as scorers,
)

# --- window packing and NLI outputs ----------------------------------------------------------


def _count(text: str) -> int:
    return len(text.split())


def test_packing_keeps_order_respects_the_budget_and_isolates_long_sentences() -> None:
    sentences = ["a b", "c d e", "f", "g h i j k l m", "n o"]
    windows = scorers.pack_sentences(sentences, _count, budget=4)
    assert windows == ["a b", "c d e f", "g h i j k l m", "n o"]
    assert " ".join(windows).split() == " ".join(sentences).split()  # nothing lost or reordered
    for window in windows:
        assert _count(window) <= 4 or len(window.split()) == 7  # only the long sentence exceeds


@pytest.mark.parametrize("seed", range(30))
def test_packing_never_loses_or_duplicates_text(seed: int) -> None:
    rng = random.Random(seed)
    sentences = [
        " ".join(f"w{rng.randint(0, 99)}" for _ in range(rng.randint(1, 9)))
        for _ in range(rng.randint(0, 12))
    ]
    budget = rng.randint(1, 15)
    windows = scorers.pack_sentences(sentences, _count, budget)
    assert " ".join(windows).split() == " ".join(sentences).split()
    for window in windows:
        assert (
            _count(window) <= budget or len(scorers.pack_sentences([window], _count, budget)) == 1
        )


def test_packing_edge_cases() -> None:
    assert scorers.pack_sentences([], _count, 5) == [""]
    assert scorers.pack_sentences(["  ", ""], _count, 5) == [""]
    with pytest.raises(ValueError):
        scorers.pack_sentences(["a"], _count, 0)


def test_label_indices_accept_only_the_three_nli_labels() -> None:
    assert scorers.label_indices({0: "ENTAILMENT", 1: "neutral", 2: "contradiction"}) == {
        "entailment": 0,
        "neutral": 1,
        "contradiction": 2,
    }
    assert (
        scorers.label_indices({"2": "entailment", "0": "neutral", "1": "contradiction"})[
            "entailment"
        ]
        == 2
    )
    for bad in ({0: "entailment", 1: "not_entailment"}, {0: "yes", 1: "no", 2: "maybe"}):
        with pytest.raises(ValueError):
            scorers.label_indices(bad)


def test_windows_combine_to_max_support_and_max_contradiction() -> None:
    index = {"entailment": 0, "neutral": 1, "contradiction": 2}
    verdict = scorers.combine_windows([[0.1, 0.2, 0.7], [0.8, 0.15, 0.05]], index)
    assert verdict == scorers.Verdict(support=0.8, contradiction=0.7, windows=2)
    for bad in (
        [],
        [[0.5, 0.5]],
        [[0.5, 0.6, -0.1]],
        [[0.2, 0.2, 0.2]],
        [[float("nan"), 0.5, 0.5]],
    ):
        with pytest.raises(ValueError):
            scorers.combine_windows(bad, index)


def test_candidate_models_are_pinned_and_licensed() -> None:
    for spec in scorers.NLI_MODELS.values():
        assert len(spec["revision"]) == 40 and int(spec["revision"], 16) >= 0
        assert spec["license"] in {"mit", "apache-2.0"}
        assert spec["budget"] < spec["max_length"]


# --- contamination ---------------------------------------------------------------------------


def test_shingles_are_normalized_and_hashed() -> None:
    a = contamination.shingles("The Cat, sat on the MAT!", n=3)
    b = contamination.shingles("the cat sat on the mat", n=3)
    assert a == b and len(a) == 4
    assert all(len(h) == 16 for h in a)
    assert contamination.shingles("", n=3) == set()
    assert len(contamination.shingles("short text", n=13)) == 1  # compared as a whole
    with pytest.raises(ValueError):
        contamination.shingles("x", n=0)


def test_overlap_report_flags_copied_text_and_never_leaks_it() -> None:
    train = ["alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi"]
    index = contamination.build_index(train, n=5)
    report = contamination.overlap_report(
        {
            "ExpertQA": [
                "... gamma delta epsilon zeta eta and something else entirely",
                "unrelated",
            ],
            "Other": ["completely different words here for sure today"],
        },
        index,
        n=5,
    )
    assert report["groups"]["ExpertQA"] == {"texts": 2, "flagged": 1, "share": 0.5}
    assert report["groups"]["Other"]["flagged"] == 0
    assert "gamma" not in str(report)
    with pytest.raises(ValueError):
        contamination.overlap_report({}, index, min_shared=0)


# --- pilot statistics --------------------------------------------------------------------------


def _rows(n_pos: int, n_neg: int) -> list[dict]:
    return [
        {"premise": f"p{i}", "hypothesis": f"h{i}", "label": "entailment"} for i in range(n_pos)
    ] + [
        {"premise": f"q{i}", "hypothesis": f"k{i}", "label": "not_entailment"} for i in range(n_neg)
    ]


def test_sample_is_stratified_seeded_and_deterministic() -> None:
    rows = _rows(50, 300)
    first = pilot.sample(rows, 20, 7)
    assert first == pilot.sample(rows, 20, 7)
    assert sum(r["label"] for r in first) == 20 and len(first) == 40
    assert first != pilot.sample(rows, 20, 8)
    with pytest.raises(ValueError):
        pilot.sample(rows, 60, 7)
    with pytest.raises(ValueError):
        pilot.sample([{"premise": "a", "hypothesis": "b", "label": "neutral"}], 1, 7)


def test_crossfit_balanced_accuracy_on_separable_and_random_scores() -> None:
    labels = [1] * 50 + [0] * 50
    assert pilot.crossfit_balanced_accuracy([0.9] * 50 + [0.1] * 50, labels) == 1.0
    rng = random.Random(3)
    noise = [rng.random() for _ in labels]
    assert 0.3 < pilot.crossfit_balanced_accuracy(noise, labels) < 0.7


def test_paired_auroc_interval_contains_zero_for_identical_scores_and_excludes_it_otherwise() -> (
    None
):
    rng = random.Random(5)
    labels = [1] * 80 + [0] * 80
    good = [0.6 * y + 0.4 * rng.random() for y in labels]
    noise = [rng.random() for _ in labels]
    assert pilot.paired_auroc_interval(good, good, labels, 300, 1) == [0.0, 0.0]
    low, high = pilot.paired_auroc_interval(good, noise, labels, 300, 1)
    assert 0 < low <= high
