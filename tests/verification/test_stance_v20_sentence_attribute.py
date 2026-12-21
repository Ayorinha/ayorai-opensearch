"""R2, detector v20: a number takes its attribute from its own sentence.

Before v20 the attribute of a number could come from the previous sentence: in
"A receita subiu bastante. 12 lojas foram abertas." the 12 (stores) was read as
revenue and refuted "A receita foi de 40.". A sentence that opens with a pronoun
("Ela", "It", "isso") still continues the previous one when the number has no
noun of its own after it ("Ela chegou a 12."), so true contradictions split
across two sentences are kept. Demonstratives ("This report", "Essa lei") and a
number with its own noun ("They opened 12 stores") do not continue it.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ayorai_attractor.api.app import app
from ayorai_attractor.verification.stance import (
    RuleStanceDetector,
    _fact_tokens,
    _numeric_facts,
    _sentence_bounds,
)

P, R, U = "partially_supported", "refuted", None


def _verdict(claim: str, document: str) -> str | None:
    response = TestClient(app).post(
        "/v1/check", json={"claims": [claim], "documents": [{"id": "d0", "text": document}]}
    )
    assert response.status_code == 200
    verdict = response.json()["results"][0]["verdict"]
    assert verdict is None or isinstance(verdict, str)
    return verdict


def test_detector_version_includes_r2() -> None:
    assert int(RuleStanceDetector.version) >= 20


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("O índice foi alto. 5 unidades vendidas.", ("5", "scalar", "unknown")),
        ("A receita caiu. 40 lojas fecharam.", ("40", "scalar", "unknown")),
        ("A receita foi de 40 milhões.", ("40", "scaled:million", "revenue")),
    ],
)
def test_attribute_does_not_cross_a_sentence_end(text: str, expected: tuple[str, str, str]) -> None:
    assert expected in _numeric_facts(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Conforme o art. 5 da lei.", ("5", "scalar", "art")),
        ("Dr. Silva atendeu 12 pacientes.", ("12", "scalar", "atendeu")),
    ],
)
def test_abbreviations_do_not_end_a_sentence(text: str, expected: tuple[str, str, str]) -> None:
    assert expected in _numeric_facts(text)


@pytest.mark.parametrize(
    "text",
    [
        "A receita subiu. Ela chegou a 12.",
        "Conforme o art. 5, a pena é de 3 anos. O réu recorreu.",
        "Valor global: R$ 1.850.000,00. Prazo de 12 meses.",
        "Revenue rose. It reached 12 million dollars in 2025!",
        "",
    ],
)
def test_sentence_tokens_equal_the_whole_text_tokens(text: str) -> None:
    # None would mean a fallback to whole-text lookup; every range ends inside the text.
    bounds = _sentence_bounds(text)
    assert bounds is not None
    size = len(_fact_tokens(text))
    assert all(0 <= previous <= start <= end <= size for start, end, previous in bounds)


@pytest.mark.parametrize(
    ("claim", "document"),
    [
        ("A receita foi de 40.", "A receita subiu bastante. 12 lojas foram abertas."),
        ("A receita foi de 40.", "Foi divulgada a receita. 12 lojas foram abertas no ano."),
        ("O lucro foi 7.", "O relatório comenta o lucro. 3 diretores saíram."),
        ("The revenue was 40.", "The report discusses revenue. 12 stores opened."),
    ],
)
def test_number_of_another_sentence_no_longer_refutes(claim: str, document: str) -> None:
    assert _verdict(claim, document) is U


@pytest.mark.parametrize(
    ("claim", "document", "expected"),
    [
        ("A receita foi de 40.", "A receita foi de 12.", R),
        ("A receita foi de 40.", "A receita subiu. Ela chegou a 12.", R),
        ("The revenue was 40.", "Revenue rose. It reached 12.", R),
        ("Conforme o art. 5, a pena é de 3 anos.", "Conforme o art. 5, a pena é de 4 anos.", R),
        (
            "A receita foi de 40.",
            "A receita foi de 40. A receita subiu. 12 lojas foram abertas.",
            P,
        ),
    ],
)
def test_guard_cases_keep_their_verdict(claim: str, document: str, expected: str) -> None:
    assert _verdict(claim, document) == expected


@pytest.mark.parametrize(
    ("claim", "document"),
    [
        ("The revenue was 40.", "Revenue fell. This report lists 12 stores."),
        ("The revenue was 40.", "Revenue fell. That law affects 12 stores."),
        ("The revenue was 40.", "Revenue fell. These stores were 12."),
        ("The revenue was 40.", "Revenue fell. They opened 12 stores."),
        ("A receita foi de 40.", "A receita caiu. Este relatório lista 12 lojas."),
        ("A receita foi de 40.", "A receita caiu. Essa lei afeta 12 lojas."),
        ("A receita foi de 40.", "A receita caiu. Eles abriram 12 lojas."),
    ],
)
def test_demonstratives_and_numbers_with_their_own_noun_do_not_continue(
    claim: str, document: str
) -> None:
    assert _verdict(claim, document) is U


def test_pronoun_continuation_keeps_scaled_money_contradictions() -> None:
    assert (
        _verdict(
            "A receita foi de 40 milhões de reais.",
            "A receita subiu. Ela chegou a 12 milhões de reais.",
        )
        == R
    )
