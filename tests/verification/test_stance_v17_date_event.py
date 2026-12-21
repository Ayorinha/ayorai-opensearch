"""D1 of the public-contract use case (examples/caso-contrato-publico), detector v17.

The date of another event in the passage refuted a true claim. The fix only
removes contradictions: the same event with another date still refutes.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ayorai_attractor.api.app import app
from ayorai_attractor.verification.stance import RuleStanceDetector, _date_same_proposition


def _verdict(claim: str, document: str) -> str | None:
    response = TestClient(app).post(
        "/v1/check", json={"claims": [claim], "documents": [{"id": "d0", "text": document}]}
    )
    assert response.status_code == 200
    verdict = response.json()["results"][0]["verdict"]
    assert verdict is None or isinstance(verdict, str)
    return verdict


P, R, U = "partially_supported", "refuted", None


def test_detector_version_includes_d1() -> None:
    assert int(RuleStanceDetector.version) >= 17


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
        (
            "The contract was signed on March 12, 2026.",
            "The public session was held on February 20, 2026.",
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
        (
            "O AG-001 foi corrigido em produção em 2026-03-10.",
            "O AG-001 foi corrigido em produção em 2026-03-12.",
            R,
        ),
        # Guard: the same date still supports.
        (
            "O contrato foi assinado em 12 de março de 2026.",
            "O contrato foi assinado em 12 de março de 2026, na sede da prefeitura.",
            P,
        ),
    ],
)
def test_d1_date_of_another_event(claim: str, document: str, expected: str | None) -> None:
    assert _verdict(claim, document) == expected


def test_function_words_years_and_months_are_not_a_shared_event() -> None:
    claim = {"contrato", "foi", "assinado", "março", "2026"}
    assert not _date_same_proposition(claim, {"sessão", "foi", "realizada", "fevereiro", "2026"})
    assert _date_same_proposition(claim, {"contrato", "assinado", "março", "2026"})
    assert not _date_same_proposition({"foi", "2026", "março"}, {"foi", "2026", "março"})
