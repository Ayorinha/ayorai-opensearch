"""Defects found by the public-contract use case (examples/caso-contrato-publico), detector v17.

Each group pins one root cause with the use case's phrasing, a second phrasing
written for the fix, and guard cases that must keep their previous verdict.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ayorai_attractor.api.app import app
from ayorai_attractor.verification.stance import RuleStanceDetector, _numeric_facts


def _verdict(claim: str, document: str) -> str | None:
    response = TestClient(app).post(
        "/v1/check", json={"claims": [claim], "documents": [{"id": "d0", "text": document}]}
    )
    assert response.status_code == 200
    verdict = response.json()["results"][0]["verdict"]
    assert verdict is None or isinstance(verdict, str)
    return verdict


P, R, U = "partially_supported", "refuted", None


def test_detector_version() -> None:
    assert RuleStanceDetector.version == "17"


# --- D1: a date about another event does not refute -------------------------------------------


@pytest.mark.parametrize(
    ("claim", "document", "expected"),
    [
        # Use case: the session date is not the signature date.
        (
            "O contrato foi assinado em 12 de março de 2026.",
            "Três empresas apresentaram propostas. A sessão foi realizada em 20 de fevereiro "
            "de 2026.",
            U,
        ),
        (
            "A obra foi entregue em 5 de maio de 2025.",
            "A licitação foi homologada em 2 de abril de 2025.",
            U,
        ),
        # Guards: the same event with another date still refutes.
        (
            "O contrato foi assinado em 12 de março de 2026.",
            "O contrato foi assinado em 15 de março de 2026.",
            R,
        ),
        (
            "A obra foi entregue em 5 de maio de 2025.",
            "A obra foi entregue em 9 de junho de 2025.",
            R,
        ),
    ],
)
def test_d1_date_of_another_event(claim: str, document: str, expected: str | None) -> None:
    assert _verdict(claim, document) == expected


# --- D2: a labelled field confirms the amount the claim names --------------------------------


@pytest.mark.parametrize(
    ("claim", "document", "expected"),
    [
        (
            "O valor global do contrato é de R$ 1.850.000,00.",
            "Extrato do Contrato nº 047/2026. Valor global: R$ 1.850.000,00. Prazo de "
            "execução: 240 dias.",
            P,
        ),
        (
            "O valor estimado da contratação é de R$ 320.000,00.",
            "Contratação de serviços de limpeza. Valor estimado: R$ 320.000,00.",
            P,
        ),
        # Guards: another amount under the label never becomes a contradiction,
        # and a value under another label does not confirm.
        (
            "O valor global do contrato é de R$ 1.850.000,00.",
            "Extrato do Contrato nº 047/2026. Valor global: R$ 1.900.000,00.",
            U,
        ),
        (
            "O valor da multa do contrato é de R$ 50.000,00.",
            "Extrato do contrato. Valor global: R$ 50.000,00. Multa: 10% do valor.",
            U,
        ),
    ],
)
def test_d2_labelled_amount(claim: str, document: str, expected: str | None) -> None:
    assert _verdict(claim, document) == expected


# --- D3: a count of companies is compared ----------------------------------------------------


def test_d3_companies_are_a_count_noun() -> None:
    assert ("3", "count:companies", "count:companies") in _numeric_facts(
        "Ata da sessão do Município de Serra Alta. Três empresas apresentaram propostas."
    )


@pytest.mark.parametrize(
    ("claim", "document", "expected"),
    [
        (
            "Cinco empresas apresentaram propostas.",
            "Ata da sessão do Município de Serra Alta. Três empresas apresentaram propostas.",
            R,
        ),
        (
            "Três empresas apresentaram propostas.",
            "Na sessão pública, três empresas apresentaram propostas.",
            P,
        ),
        (
            "4 companies submitted bids.",
            "At the public session, 6 companies submitted bids.",
            R,
        ),
        # Guard: "empresa X" is still an entity, not a count.
        (
            "A empresa Alfa apresentou proposta de R$ 10.000,00.",
            "A empresa Beta apresentou proposta de R$ 12.000,00.",
            U,
        ),
    ],
)
def test_d3_company_counts(claim: str, document: str, expected: str | None) -> None:
    assert _verdict(claim, document) == expected
