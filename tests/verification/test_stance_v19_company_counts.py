"""D3 of the public-contract use case (examples/caso-contrato-publico), detector v19.

"Cinco empresas" against "Três empresas" ended in abstention. Number words were
already read ("três" is 3); the number was not a count of companies, so nothing
was compared. "empresas"/"companies" are now count nouns.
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
ATA = "Ata da sessão do Município de Serra Alta. Três empresas apresentaram propostas."


def test_detector_version_includes_d3() -> None:
    assert int(RuleStanceDetector.version) >= 19


def test_number_words_were_already_read_and_now_count_companies() -> None:
    assert ("5", "count:companies", "count:companies") in _numeric_facts(
        "Cinco empresas apresentaram propostas."
    )
    assert ("3", "count:companies", "count:companies") in _numeric_facts(ATA)


@pytest.mark.parametrize(
    ("claim", "document", "expected"),
    [
        ("Cinco empresas apresentaram propostas.", ATA, R),
        ("5 empresas apresentaram propostas.", ATA, R),
        ("Três empresas apresentaram propostas.", ATA, P),
        ("4 companies submitted bids.", "At the public session, 6 companies submitted bids.", R),
        # Guards: "empresa X" is still an entity, and a count of other things is
        # not a count of companies.
        (
            "A empresa Alfa apresentou proposta de R$ 10.000,00.",
            "A empresa Beta apresentou proposta de R$ 12.000,00.",
            U,
        ),
        (
            "Cinco empresas apresentaram propostas.",
            "Ata da sessão. Três funcionários acompanharam a abertura das propostas.",
            U,
        ),
    ],
)
def test_d3_company_counts(claim: str, document: str, expected: str | None) -> None:
    assert _verdict(claim, document) == expected
