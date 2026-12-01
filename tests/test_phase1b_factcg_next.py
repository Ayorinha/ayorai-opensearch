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


# --- pilot analysis helpers -----------------------------------------------------------------


def test_confusion_and_balanced_accuracy_by_hand() -> None:
    labels = [1, 1, 1, 0, 0]
    predictions = [1, 0, 1, 1, 0]
    assert pilot.confusion(predictions, labels) == {"tp": 2, "fn": 1, "fp": 1, "tn": 1}
    assert pilot.balanced_accuracy(predictions, labels) == pytest.approx((2 / 3 + 1 / 2) / 2)


def test_mcnemar_exact_by_hand() -> None:
    a = [True] * 10 + [False] * 2
    b = [False] * 10 + [True] * 2
    out = pilot.mcnemar_exact(a, b)
    assert (out["only_a"], out["only_b"]) == (10, 2)
    # Two-sided exact binomial with n = 12, k = 2: 2 * (1 + 12 + 66) / 4096.
    assert out["p_value"] == pytest.approx(2 * 79 / 4096)
    assert pilot.mcnemar_exact([True, False], [True, False])["p_value"] == 1.0


def test_spearman_handles_ties_and_extremes() -> None:
    assert pilot.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert pilot.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert pilot.spearman([1, 1, 1], [1, 2, 3]) == 0.0


def test_analyze_reports_errors_overlap_and_ensembles() -> None:
    rng = random.Random(11)
    rows = [
        {"id": f"r{i}", "doc": "word " * (50 if i % 2 else 500), "label": int(i < 60)}
        for i in range(120)
    ]
    runs = {}
    for k, model in enumerate(pilot.MODELS):
        support = {
            r["id"]: min(1.0, max(0.0, 0.5 * r["label"] + 0.5 * rng.random() + 0.01 * k))
            for r in rows
        }
        contradiction = (
            {r["id"]: 1 - support[r["id"]] for r in rows} if model.endswith("nli") else None
        )
        runs[model] = {
            "support": support,
            "contradiction": contradiction,
            "seconds": 12.0,
            "peak_rss_mb": 100.0,
            "windows_per_pair": 1.5,
        }
    out = pilot.analyze(rows, runs)
    results = out["results"]
    assert set(pilot.MODELS) < set(results)
    assert any(name.startswith("E2") for name in results)
    for name, row in results.items():
        c = row["confusion"]
        assert c["tp"] + c["fn"] + c["fp"] + c["tn"] == len(rows)
        if name != "factcg":
            errors = row["errors"]
            assert (
                errors["shared_with_factcg"] + errors["factcg_errors_corrected"]
                == results["factcg"]["confusion"]["fp"] + results["factcg"]["confusion"]["fn"]
            )
            assert 0 <= row["mcnemar_vs_factcg"]["p_value"] <= 1
    assert 0 <= out["oracle_any_of_four_correct_share"] <= 1
    assert out["cost"]["factcg"]["seconds_per_pair"] == pytest.approx(0.1)


# --- pipeline prototype -------------------------------------------------------------------------

from scripts.benchmarks.phase1b import factcg_next_pipeline as pipe  # noqa: E402


def _sents(text: str) -> list[str]:
    return [s.strip() + "." for s in text.split(".") if s.strip()]


def test_evidence_selection_keeps_neighbors_in_document_order() -> None:
    sentences = [f"s{i}" for i in range(10)]
    relevance = [0, 0, 5, 0, 0, 0, 0, 9, 0, 0]
    assert pipe.select_evidence(sentences, relevance, top_k=2, neighbors=1) == [1, 2, 3, 6, 7, 8]
    assert pipe.select_evidence(sentences, relevance, top_k=1, neighbors=0) == [7]
    assert pipe.select_evidence(sentences, [0] * 10, top_k=2, neighbors=0) == [
        0,
        1,
    ]  # ties: earliest
    for bad in ({"top_k": 0, "neighbors": 0}, {"top_k": 1, "neighbors": -1}):
        with pytest.raises(ValueError):
            pipe.select_evidence(sentences, relevance, **bad)
    with pytest.raises(ValueError):
        pipe.select_evidence(sentences, [1.0], top_k=1, neighbors=0)


def test_decision_has_three_outcomes_and_abstains() -> None:
    kw = {"support_threshold": 0.5, "contradiction_threshold": 0.5}
    assert pipe.decide(0.9, 0.05, **kw) == "SUPPORTED"
    assert pipe.decide(0.1, 0.8, **kw) == "CONTRADICTED"
    assert pipe.decide(0.2, 0.2, **kw) == "INSUFFICIENT_EVIDENCE"
    assert pipe.decide(0.2, None, **kw) == "INSUFFICIENT_EVIDENCE"
    assert pipe.decide(0.6, 0.55, **kw) == "SUPPORTED"  # contradiction must also beat support
    with pytest.raises(ValueError):
        pipe.decide(1.2, 0.1, **kw)


def test_pipeline_retrieves_the_relevant_sentence_and_decomposes_the_claim() -> None:
    doc = (
        "Paris is in France. Cats are mammals. The sky is blue. "
        "Water boils at 100 degrees. Tokyo is in Japan."
    )
    seen = []

    def verify(evidence: str, claim: str):
        seen.append((evidence, claim))
        supported = all(word.strip(".").lower() in evidence.lower() for word in claim.split()[:1])
        return (0.9 if supported else 0.1), (0.05 if supported else 0.3)

    verdict = pipe.verify_claim(
        doc,
        "Tokyo is in Japan. Paris is in Germany.",
        sent_tokenize=_sents,
        verify=verify,
        top_k=1,
        neighbors=0,
    )
    assert verdict.claim_sentences == 2
    assert [claim for _, claim in seen] == ["Tokyo is in Japan.", "Paris is in Germany."]
    assert seen[0][0] == "Tokyo is in Japan."  # only the retrieved sentence is read
    assert verdict.evidence_sentences == 1


def test_pipeline_minimum_over_claim_sentences_and_whole_document_mode() -> None:
    doc = "A b c. D e f. G h i. J k l. M n o."
    scores = iter([(0.9, 0.0), (0.2, 0.7)])
    verdict = pipe.verify_claim(
        doc,
        "A b c here. M n o here.",
        sent_tokenize=_sents,
        verify=lambda e, c: next(scores),
        top_k=1,
    )
    assert (verdict.support, verdict.contradiction, verdict.decision) == (0.2, 0.7, "CONTRADICTED")
    whole = pipe.verify_claim(
        doc,
        "A b c.",
        sent_tokenize=_sents,
        verify=lambda e, c: (len(e) / 100, None),
        relevance=None,
    )
    assert whole.evidence_sentences == 5 and whole.contradiction is None
    no_split = pipe.verify_claim(
        doc,
        "A b c here. M n o here.",
        sent_tokenize=_sents,
        verify=lambda e, c: (0.6, 0.1),
        decompose=False,
    )
    assert no_split.claim_sentences == 1


def test_reranker_is_pinned_and_licensed() -> None:
    assert len(pipe.RERANKER["revision"]) == 40 and pipe.RERANKER["license"] == "apache-2.0"


# --- regression tests for the fixes after the first pilot run (F1, F2) -------------------------

import inspect  # noqa: E402


def test_f1_nli_tokenizer_is_loaded_from_the_pinned_tokenizer_json() -> None:
    """F1: AutoTokenizer rebuilt DeBERTa-v3 from spm.model under transformers 5 and changed
    10 of the 800 pilot texts (spurious [UNK]); the pinned tokenizer.json must be used."""
    source = inspect.getsource(scorers.NliVerifier.__init__)
    assert "load_pinned_tokenizer" in source
    defaults = inspect.signature(scorers.NliVerifier.__init__).parameters
    # Both fixes are on by default; the pre-fix paths exist only for the factorial ablation.
    assert defaults["pinned_tokenizer"].default is True
    assert defaults["per_claim_budget"].default is True
    assert source.index("if pinned_tokenizer:") < source.index("AutoTokenizer")


def test_factorial_variants_cover_the_four_conditions_and_fixed_is_the_default() -> None:
    assert pilot.VARIANTS == {
        "fixed": {"pinned_tokenizer": True, "per_claim_budget": True},
        "only-f1": {"pinned_tokenizer": True, "per_claim_budget": False},
        "only-f2": {"pinned_tokenizer": False, "per_claim_budget": True},
        "none": {"pinned_tokenizer": False, "per_claim_budget": False},
    }
    assert inspect.signature(pilot.score_model).parameters["variant"].default == "fixed"


@pytest.mark.parametrize(
    ("max_length", "claim", "special", "cap", "expected"),
    [
        (512, 50, 3, 400, (400, False)),  # short claim: the cap applies
        (512, 140, 3, 400, (369, False)),  # F2: long claim shrinks the window, no cut
        (512, 477, 3, 400, (32, False)),  # exactly the minimum window
        (512, 478, 3, 400, (32, True)),  # claim too long: it is truncated too
        (2048, 227, 3, 1800, (1800, False)),
    ],
)
def test_f2_window_budget_leaves_room_for_the_claim(
    max_length, claim, special, cap, expected
) -> None:
    budget, claim_cut = scorers.window_budget(max_length, claim, special, cap)
    assert (budget, claim_cut) == expected
    if not claim_cut:
        assert budget + claim + special <= max_length  # the evidence window always fits


def test_f2_window_budget_refuses_invalid_limits() -> None:
    for args in ((16, 1, 3, 400), (512, -1, 3, 400), (512, 1, -3, 400), (512, 1, 3, 8)):
        with pytest.raises(ValueError):
            scorers.window_budget(*args)


def test_f2_score_uses_the_per_claim_budget_and_counts_truncation() -> None:
    source = inspect.getsource(scorers.NliVerifier.score)
    assert (
        "window_budget(" in source
        and 'self.spec["budget"])' not in source.split("window_budget(")[0]
    )
    assert "truncated_windows=" in source and "num_special_tokens_to_add(pair=True)" in source


def test_verdict_defaults_keep_the_old_contract() -> None:
    verdict = scorers.Verdict(support=0.5, contradiction=None, windows=1)
    assert verdict.truncated_windows == 0 and verdict.claim_truncated is False


# --- before/after comparison ---------------------------------------------------------------------

from scripts.benchmarks.phase1b import factcg_next_compare as compare  # noqa: E402


def _run(scores: dict[str, float]) -> dict:
    return {"support": scores}


def test_comparison_of_identical_runs_shows_no_change() -> None:
    rng = random.Random(2)
    rows = [{"id": f"r{i}", "label": int(i < 50)} for i in range(100)]
    scores = {r["id"]: 0.4 * r["label"] + 0.6 * rng.random() for r in rows}
    out = compare.compare_model(rows, _run(scores), _run(dict(scores)), 200)
    assert out["scores_changed"] == 0 and out["max_abs_score_change"] == 0
    assert out["changed_pairs"] == [] and out["refit_flips_with_unchanged_score"] == 0
    for policy in out["policies"].values():
        assert policy["paired_bootstrap_ci95_after_minus_before"] == {
            "balanced_accuracy": [0.0, 0.0],
            "auroc": [0.0, 0.0],
        }
        for row in policy["predictions"].values():
            assert row["corrected"] == row["worsened"] == 0
        assert all(v["absolute_points"] == 0 for v in policy["change"].values())


def test_comparison_counts_corrected_and_worsened_predictions() -> None:
    rows = [{"id": f"r{i}", "label": int(i < 50)} for i in range(100)]
    noisy = {r["id"]: (0.9 if r["label"] else 0.1) if int(r["id"][1:]) % 4 else 0.5 for r in rows}
    clean = {r["id"]: 0.9 if r["label"] else 0.1 for r in rows}
    out = compare.compare_model(rows, _run(noisy), _run(clean), 200)
    policy = out["policies"]["fixed_0_5"]
    assert policy["after"]["balanced_accuracy"] == 1.0
    flips = policy["predictions"].values()
    assert sum(v["corrected"] + v["worsened"] + v["unchanged"] for v in flips) == 100
    assert sum(v["worsened"] for v in flips) == 0
    assert policy["change"]["balanced_accuracy"]["absolute_points"] >= 0
    assert out["scores_changed"] == 25 and len(out["changed_pairs"]) == 25


def test_frozen_thresholds_attribute_every_flip_to_a_score_change() -> None:
    """Regression test for the comparison flaw: refitted thresholds flip unchanged pairs."""
    rng = random.Random(9)
    rows = [{"id": f"r{i}", "label": int(i < 100)} for i in range(200)]
    before = {r["id"]: min(1.0, max(0.0, 0.3 * r["label"] + 0.7 * rng.random())) for r in rows}
    after = dict(before)
    for key in list(after)[:5]:
        after[key] = 1 - after[key]  # five real score changes
    out = compare.compare_model(rows, _run(before), _run(after), 100)
    frozen = out["policies"]["frozen_before"]["predictions"]
    flips = sum(v["corrected"] + v["worsened"] for v in frozen.values())
    assert flips <= out["scores_changed"] == 5


# --- robustness properties of the pipeline (fake verifier, deterministic) ----------------------


def _keyword_verifier(evidence: str, claim: str):
    """Support if the claim's first word is in the evidence; contradiction if 'not' is."""
    key = claim.split()[0].strip(".").lower()
    support = 0.9 if key in evidence.lower() else 0.1
    contradiction = 0.8 if f"{key} not" in evidence.lower() else 0.05
    return support, contradiction


@pytest.mark.parametrize("seed", range(10))
def test_claim_sentence_order_does_not_change_the_verdict(seed: int) -> None:
    doc = "Alpha is red. Beta is blue. Gamma is green. Delta is gold. Omega is grey."
    parts = ["Alpha is red.", "Gamma is green.", "Zeta is pink."]
    random.Random(seed).shuffle(parts)
    verdict = pipe.verify_claim(
        doc, " ".join(parts), sent_tokenize=_sents, verify=_keyword_verifier, top_k=1
    )
    assert (verdict.support, verdict.decision) == (0.1, "INSUFFICIENT_EVIDENCE")  # Zeta is missing


def test_duplicated_and_irrelevant_evidence_do_not_change_a_supported_verdict() -> None:
    base = "Alpha is red. Beta is blue."
    noisy = base + " Alpha is red. " + " ".join(f"Filler{i} words here." for i in range(30))
    for doc in (base, noisy):
        verdict = pipe.verify_claim(
            doc, "Alpha is red.", sent_tokenize=_sents, verify=_keyword_verifier
        )
        assert verdict.decision == "SUPPORTED"


def test_contradicting_evidence_is_reported_as_contradiction() -> None:
    doc = "Alpha not red at all. Beta is blue. Gamma is green. Delta is gold. Omega is grey."
    verdict = pipe.verify_claim(
        doc, "Alpha is red.", sent_tokenize=_sents, verify=lambda e, c: (0.2, 0.9)
    )
    assert verdict.decision == "CONTRADICTED"


def test_empty_document_and_multilingual_text_are_handled() -> None:
    verdict = pipe.verify_claim(
        "", "Alpha is red.", sent_tokenize=_sents, verify=lambda e, c: (0.1, 0.1)
    )
    assert verdict.decision == "INSUFFICIENT_EVIDENCE" and verdict.evidence_sentences == 0
    pt = "A água ferve a 100 graus. São Paulo fica no Brasil. 東京は日本にある."
    scores = pipe.lexical_relevance("São Paulo fica no Brasil", _sents(pt))
    assert scores.index(max(scores)) == 1
    assert contamination.shingles("Ação é ação!", n=1) == contamination.shingles("ação É AÇÃO", n=1)


def test_failing_verifier_raises_instead_of_returning_a_score() -> None:
    def broken(evidence, claim):
        raise RuntimeError("model failed")

    with pytest.raises(RuntimeError, match="model failed"):
        pipe.verify_claim("Alpha is red.", "Alpha is red.", sent_tokenize=_sents, verify=broken)
    with pytest.raises(ValueError):
        pipe.verify_claim(
            "Alpha is red.", "Alpha.", sent_tokenize=_sents, verify=lambda e, c: (float("nan"), 0.1)
        )


# --- numeric integrity and NLI label mapping -----------------------------------------------------


def test_pipeline_rejects_non_finite_verifier_and_retrieval_scores() -> None:
    with pytest.raises(ValueError, match="finite probability"):
        pipe.verify_claim(
            "Alpha is red.",
            "Alpha is red.",
            sent_tokenize=_sents,
            verify=lambda evidence, claim: (float("nan"), 0.1),
        )
    with pytest.raises(ValueError, match="finite probability"):
        pipe.verify_claim(
            "Alpha is red.",
            "Alpha is red.",
            sent_tokenize=_sents,
            verify=lambda evidence, claim: (0.9, float("inf")),
        )
    with pytest.raises(ValueError, match="relevance scores must be finite"):
        pipe.select_evidence(["a", "b"], [0.1, float("nan")], top_k=1, neighbors=0)


def test_pipeline_rejects_boolean_and_non_numeric_scores() -> None:
    with pytest.raises(ValueError, match="finite numbers"):
        pipe.select_evidence(["a"], [True], top_k=1, neighbors=0)
    with pytest.raises(ValueError, match="finite probabilities"):
        pipe.decide(True, 0.1, support_threshold=0.5, contradiction_threshold=0.5)
    with pytest.raises(ValueError, match="finite probabilities"):
        pipe.decide(0.8, "0.1", support_threshold=0.5, contradiction_threshold=0.5)


def test_pipeline_rejects_invalid_decision_thresholds() -> None:
    with pytest.raises(ValueError, match="decision thresholds"):
        pipe.decide(0.8, 0.1, support_threshold=float("nan"), contradiction_threshold=0.5)
    with pytest.raises(ValueError, match="decision thresholds"):
        pipe.decide(0.8, 0.1, support_threshold=0.5, contradiction_threshold=1.1)


def test_nli_label_mapping_rejects_duplicate_or_non_contiguous_indices() -> None:
    with pytest.raises(ValueError):
        scorers.label_indices(
            {0: "entailment", 1: "neutral", 2: "neutral", 3: "contradiction"}
        )
    with pytest.raises(ValueError):
        scorers.label_indices({1: "entailment", 2: "neutral", 3: "contradiction"})
    assert scorers.label_indices(
        {2: "contradiction", 0: "entailment", 1: "neutral"}
    ) == {
        "entailment": 0,
        "neutral": 1,
        "contradiction": 2,
    }


def test_sentence_packer_rejects_invalid_token_counts() -> None:
    with pytest.raises(ValueError, match="token counts"):
        scorers.pack_sentences(["sentence"], lambda _: -1, 10)
    with pytest.raises(ValueError, match="token counts"):
        scorers.pack_sentences(["sentence"], lambda _: 1.5, 10)
