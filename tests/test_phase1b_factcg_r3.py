"""FactCG Research 3.0: statistics helpers and the H1 confirmatory test (C10 vs C0, DEV-B)."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pytest
import yaml

from scripts.benchmarks.phase1b import factcg_r3_confirm, factcg_r3_stats, factcg_v2_eval
from scripts.benchmarks.phase1b.calibration_v2.aggregate import COHORTS
from scripts.benchmarks.phase1b.calibration_v2.splits import split_dev_a_b
from scripts.benchmarks.phase1b.common import canonical_json, sha256_bytes

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/phase1b-dev-factcg-r3-h1.yml"
PREREG = ROOT / "docs/benchmarks/PREREG-FACTCG-R3-H1-DEVB.md"
REPLICATES = 2000


# --- statistics helpers -----------------------------------------------------------------


@pytest.mark.parametrize(
    "bad", [float("nan"), float("inf"), -float("inf"), -0.01, 1.01, "0.5", True]
)
def test_probabilities_refuse_invalid_values(bad) -> None:
    with pytest.raises(ValueError):
        factcg_r3_stats.validate_probabilities([0.2, bad])


def test_probabilities_and_labels_accept_valid_values() -> None:
    assert factcg_r3_stats.validate_probabilities([0, 1, 0.5]) == [0.0, 1.0, 0.5]
    assert factcg_r3_stats.validate_labels([0, 1, 1]) == [0, 1, 1]
    for bad in (2, -1, True, 0.5):
        with pytest.raises(ValueError):
            factcg_r3_stats.validate_labels([0, bad])


def test_holm_matches_the_textbook_example() -> None:
    # m = 4: thresholds 0.0125, 0.0167, 0.025, 0.05.
    out = factcg_r3_stats.holm({"a": 0.010, "b": 0.040, "c": 0.030, "d": 0.005})
    assert [out[k]["rejected"] for k in "dacb"] == [True, True, False, False]
    assert out["d"]["adjusted_p"] == pytest.approx(0.020)
    assert out["a"]["adjusted_p"] == pytest.approx(0.030)
    assert out["c"]["adjusted_p"] == pytest.approx(0.060)
    assert out["b"]["adjusted_p"] == pytest.approx(0.060)  # monotone


@pytest.mark.parametrize("seed", range(30))
def test_holm_rejects_everything_bonferroni_rejects(seed: int) -> None:
    rng = random.Random(seed)
    p = {f"h{i}": rng.random() ** 3 for i in range(rng.randint(1, 15))}
    out = factcg_r3_stats.holm(p)
    for name, value in p.items():
        if value <= 0.05 / len(p):
            assert out[name]["rejected"]
        assert value <= out[name]["adjusted_p"] <= 1


def test_holm_refuses_invalid_inputs() -> None:
    for bad in ({"a": float("nan")}, {"a": 1.5}, {"a": -0.1}):
        with pytest.raises(ValueError):
            factcg_r3_stats.holm(bad)
    with pytest.raises(ValueError):
        factcg_r3_stats.holm({"a": 0.1}, alpha=0)


def test_one_sided_lower_bound_uses_the_v2_index_rule() -> None:
    replicates = [k / 100 for k in range(100)]
    random.Random(1).shuffle(replicates)
    assert factcg_r3_stats.one_sided_lower_bound(replicates, 0.05) == 0.05
    with pytest.raises(ValueError):
        factcg_r3_stats.one_sided_lower_bound([])
    with pytest.raises(ValueError):
        factcg_r3_stats.one_sided_lower_bound([0.1, float("nan")])


def test_bootstrap_p_is_the_share_at_or_below_zero() -> None:
    assert factcg_r3_stats.bootstrap_p_one_sided([1.0] * 99) == pytest.approx(1 / 100)
    assert factcg_r3_stats.bootstrap_p_one_sided([-1.0] * 99) == pytest.approx(1.0)


def test_heterogeneity_is_zero_for_identical_effects_and_matches_a_hand_computation() -> None:
    same = factcg_r3_stats.cohort_heterogeneity({"a": 0.01, "b": 0.01}, {"a": 0.1, "b": 0.2})
    assert same["q"] == pytest.approx(0.0) and same["i2"] == 0.0
    out = factcg_r3_stats.cohort_heterogeneity(
        {"a": 0.0, "b": 0.1, "c": -0.1, "d": 0.05}, {"a": 0.01, "b": 0.01, "c": 0.01, "d": 0.0}
    )
    # d has no sampling variance: excluded, and listed. Pooled mean 0, Q = (0.1^2+0.1^2)/1e-4.
    assert out["excluded"] == ["d"] and out["df"] == 2
    assert out["pooled"] == pytest.approx(0.0, abs=1e-12)
    assert out["q"] == pytest.approx(200.0)
    assert out["i2"] == pytest.approx((200 - 2) / 200)
    assert factcg_r3_stats.cohort_heterogeneity({"a": 1.0}, {"a": 0.1})["q"] is None
    with pytest.raises(ValueError):
        factcg_r3_stats.cohort_heterogeneity({"a": 1.0}, {"b": 0.1})
    with pytest.raises(ValueError):
        factcg_r3_stats.cohort_heterogeneity({"a": 1.0, "b": 0.0}, {"a": -0.1, "b": 0.1})


def test_power_approximation() -> None:
    assert factcg_r3_stats._normal_quantile(0.95) == pytest.approx(1.6448536269514722, abs=1e-9)
    assert factcg_r3_stats.approximate_power(0.0, 0.01) == pytest.approx(0.05, abs=1e-9)
    low = factcg_r3_stats.approximate_power(0.005, 0.004)
    high = factcg_r3_stats.approximate_power(0.010, 0.004)
    assert 0.05 < low < high < 1
    expected = 1 - 0.5 * (1 + math.erf((1.6448536269514722 - 2.5) / math.sqrt(2)))
    assert high == pytest.approx(expected, abs=1e-9)
    for bad in ((0.01, 0.0), (0.01, -1.0), (float("nan"), 0.1)):
        with pytest.raises(ValueError):
            factcg_r3_stats.approximate_power(*bad)


# --- H1 confirmatory test ---------------------------------------------------------------


def _synthetic(per_cohort: int = 120, seed: int = 5, effect: float = 0.45):
    """C10 (1,000-word windows) carries more signal than C0; other readings are noise."""
    rng = random.Random(seed)
    records, gold, official = [], {}, {}
    for cohort in COHORTS:
        for k in range(per_cohort):
            rid = f"{cohort}-{k:04d}"
            label = int(k % 3 != 0)
            base = min(max(0.25 * label + 0.75 * rng.random(), 0.0), 1.0)
            long = min(max(effect * label + (1 - effect) * rng.random(), 0.0), 1.0)
            noise = rng.random()
            records.append(
                {
                    "record_id": rid,
                    "cohort": cohort,
                    "variants": {
                        "w550-o0": {"claim": [base, base * 0.5], "subclaims": []},
                        "w300-o1": {"claim": [noise], "subclaims": []},
                        "w150-o1": {"claim": [noise], "subclaims": []},
                        "w1000-o0": {"claim": [long], "subclaims": []},
                    },
                    "top2_w150": noise,
                    "retrieval": noise,
                    "normalized_w550": None,
                }
            )
            gold[rid] = label
            official[rid] = base
    return records, gold, official


def _no_nominee(report: dict) -> dict:
    """The recorded situation: a DEV-A report that nominated nothing (resealed for tests)."""
    out = json.loads(json.dumps(report))
    out["qualifying"], out["nominated_for_dev_b"] = [], None
    out["frozen_for_dev_b"], out["frozen_for_dev_b_sha256"] = None, None
    body = {k: v for k, v in out.items() if k != "report_sha256"}
    out["report_sha256"] = sha256_bytes(canonical_json(body))
    return out


@pytest.fixture(scope="module")
def setting():
    records, gold, official = _synthetic()
    report = _no_nominee(factcg_v2_eval.evaluate(records, gold, official))
    return records, gold, official, report


def _confirm(records, gold, official, report):
    return factcg_r3_confirm.confirm(
        records,
        gold,
        official,
        report,
        expected_report_sha256=report["report_sha256"],
        replicates=REPLICATES,
    )


def _split(records):
    ordered = sorted(records, key=lambda r: r["record_id"])
    split, _ = split_dev_a_b([r["record_id"] for r in ordered], [r["cohort"] for r in ordered])
    return split


def test_h1_fits_on_dev_a_tests_on_dev_b_and_applies_the_preregistered_rule(setting) -> None:
    records, gold, official, report = setting
    out = _confirm(records, gold, official, report)
    assert out["candidate"] == "C10" and out["control"] == "C0"
    assert set(out["results"]) == {"C0", "C10"}
    assert out["dev_b_count"] + report["dev_a_count"] == len(records)
    for name in ("C0", "C10"):
        assert out["dev_a_reproduction_check"][name]["max_abs_diff"] <= 1e-12
    pair = out["paired_vs_control"]
    assert out["confirmed"] == (
        pair["one_sided_lower_95"] > 0 and pair["worst_cohort_change"] >= -0.03
    )
    assert out["practically_relevant"] == (out["confirmed"] and pair["delta_macro_ba"] >= 0.005)
    assert pair["ci95"][0] <= pair["one_sided_lower_95"] <= pair["ci95"][1]
    assert out["confirmed"] is True  # the synthetic C10 is genuinely better
    assert out["decision_rule"]["comparisons"] == 1
    assert out["decision_rule"]["bootstrap"]["seed"] == 20261201
    assert set(pair["heterogeneity"]) >= {"q", "df", "i2", "pooled", "excluded", "nature"}
    serialized = json.dumps(out)
    assert "record_id" not in serialized and "records" not in serialized
    assert "-0001" not in serialized


def test_h1_does_not_confirm_a_candidate_without_signal() -> None:
    records, gold, official = _synthetic(effect=0.25)  # C10 distributed like C0
    report = _no_nominee(factcg_v2_eval.evaluate(records, gold, official))
    out = _confirm(records, gold, official, report)
    assert out["confirmed"] is False
    assert out["practically_relevant"] is False


def test_dev_b_never_changes_the_parameters(setting) -> None:
    records, gold, official, report = setting
    first = _confirm(records, gold, official, report)
    split = _split(records)
    flipped = json.loads(json.dumps(records))
    for record in flipped:
        if split[record["record_id"]] == "DEV-B":
            score = record["variants"]["w1000-o0"]["claim"][0]
            record["variants"]["w1000-o0"]["claim"] = [1 - score]
    second = _confirm(flipped, gold, official, report)
    assert second["frozen_parameters_sha256"] == first["frozen_parameters_sha256"]
    assert (
        second["paired_vs_control"]["delta_macro_ba"]
        != first["paired_vs_control"]["delta_macro_ba"]
    )


def test_h1_is_deterministic(setting) -> None:
    records, gold, official, report = setting
    assert (
        _confirm(records, gold, official, report)["report_sha256"]
        == _confirm(records, gold, official, report)["report_sha256"]
    )


def test_h1_refuses_dev_a_inputs_that_do_not_reproduce_the_report(setting) -> None:
    records, gold, official, report = setting
    split = _split(records)
    tampered = json.loads(json.dumps(records))
    for record in tampered:
        if split[record["record_id"]] == "DEV-A":
            record["variants"]["w1000-o0"]["claim"] = [0.5]
    with pytest.raises(SystemExit, match="does not reproduce"):
        _confirm(tampered, gold, official, report)


def test_h1_refuses_altered_foreign_or_nominating_reports(setting) -> None:
    records, gold, official, report = setting
    altered = json.loads(json.dumps(report))
    altered["dev_a_count"] += 1
    with pytest.raises(SystemExit, match="digest"):
        _confirm(records, gold, official, altered)
    with pytest.raises(SystemExit, match="digest"):  # valid seal, but not the recorded report
        factcg_r3_confirm.confirm(records, gold, official, report, replicates=REPLICATES)
    nominating = json.loads(json.dumps(report))
    nominating["nominated_for_dev_b"] = "C10"
    body = {k: v for k, v in nominating.items() if k != "report_sha256"}
    nominating["report_sha256"] = sha256_bytes(canonical_json(body))
    with pytest.raises(SystemExit, match="own DEV-B confirmation"):
        _confirm(records, gold, official, nominating)
    other_split = json.loads(json.dumps(report))
    other_split["split_mapping_sha256"] = "0" * 64
    body = {k: v for k, v in other_split.items() if k != "report_sha256"}
    other_split["report_sha256"] = sha256_bytes(canonical_json(body))
    with pytest.raises(SystemExit, match="split differs"):
        _confirm(records, gold, official, other_split)


def test_h1_refuses_when_the_control_does_not_match_the_official_scores(setting) -> None:
    records, gold, official, report = setting
    changed = dict(official)
    changed[next(iter(changed))] += 0.01
    with pytest.raises(SystemExit):
        _confirm(records, gold, changed, report)


def test_h1_pins_the_recorded_dev_a_report() -> None:
    assert factcg_r3_confirm.DEV_A_REPORT_SHA256 == (
        "49d4d4689f3312dc3606e13cc4eccf93ecfbde16ef06c0f9fd10eb365a501352"
    )


def test_h1_refuses_without_maintainer_approval(tmp_path) -> None:
    text = PREREG.read_text(encoding="utf-8")
    assert text.splitlines()[2].startswith("**Estado:** APROVADO pelo mantenedor em 2026-12-03")
    factcg_r3_confirm.require_approved_preregistration()  # approved on 2026-12-03
    # Strict: a document still in PROPOSTA that quotes the approval line in its
    # instructions must be refused (a substring check would have accepted it).
    proposed = tmp_path / factcg_r3_confirm.PREREGISTRATION
    proposed.parent.mkdir(parents=True)
    proposed.write_text(
        "**Estado:** PROPOSTA\n\nTroque por `**Estado:** APROVADO pelo mantenedor em X`.\n",
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="not approved"):
        factcg_r3_confirm.require_approved_preregistration(tmp_path)


def test_preregistration_fixes_the_decision_before_dev_b() -> None:
    text = PREREG.read_text(encoding="utf-8")
    for fixed in ("C10", "C0", "DEV-B", "20261201", "10.000", "3 pontos", "uma única"):
        assert fixed in text, fixed


def test_h1_workflow_contract() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    workflow = yaml.load(text, Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_dispatch"}
    assert set(workflow["jobs"]) == {"confirm"}
    job = workflow["jobs"]["confirm"]
    assert job["environment"] == "international-benchmark-maintainer-approval"
    assert "refs/heads/main" in job["if"]
    assert workflow["on"]["workflow_dispatch"]["inputs"]["confirmation"]["options"] == [
        "factcg-r3-h1-dev-b"
    ]
    assert "phase1b-dev-factcg-r3-h1.yml/runs?status=success" in text  # runs once
    assert "phase1b-dev-factcg-v2-confirm.yml/runs?per_page=1" in text  # DEV-B untouched
    assert 'git diff --exit-code "$v2_sha" HEAD' in text
    assert 'git diff --exit-code "$eval_sha" HEAD' in text
    for path in (
        "scripts/benchmarks/phase1b/factcg_v2.py",
        "scripts/benchmarks/phase1b/factcg_v2_eval.py",
        "docs/benchmarks/PREREG-FACTCG-V2-INFERENCE.md",
    ):
        assert path in text
    assert "actions/download-artifact" not in text
    assert "--expected-parts 248" in text and "--parts-per-shard 8" in text
    assert '--run-id "$RUN_ID" --code-sha "$V2_SHA"' in text
    assert "split: test" not in text.lower() and "--split test" not in text.lower()
    assert "run_shard.py \\\n" not in text.split("git diff")[0]  # no new inference
    secrets = set(__import__("re").findall(r"secrets\.([A-Z0-9_]+)", text))
    assert secrets == {"PHASE1B_ARTIFACT_ENCRYPTION_KEY", "PHASE1B_GOLD_LABEL_ENCRYPTION_KEY"}


def test_preregistration_gate_reads_the_status_line_only() -> None:
    from scripts.benchmarks.phase1b.factcg_r3_stats import preregistration_approved

    proposed = (
        "# T\n\n**Estado:** PROPOSTA.\n\nTroque por `**Estado:** APROVADO pelo mantenedor em X`.\n"
    )
    approved = "# T\n\n**Estado:** APROVADO pelo mantenedor em 2026-12-02.\n"
    quoted_first = "Exemplo: **Estado:** APROVADO pelo mantenedor\n**Estado:** PROPOSTA\n"
    assert preregistration_approved(proposed) is False
    assert preregistration_approved(approved) is True
    assert preregistration_approved(quoted_first) is False  # only a line that starts with it counts
    assert preregistration_approved("no status line") is False
    # Both studies are approved: N7/N8 on 2026-12-01, H1 on 2026-12-03.
    for doc in ("PREREG-FACTCG-R3-H1-DEVB.md", "PREREG-FACTCG-NEXT-N7-N8-DEVA.md"):
        text = (ROOT / "docs/benchmarks" / doc).read_text(encoding="utf-8")
        assert preregistration_approved(text) is True
